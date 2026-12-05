"""Agent loop (M5) with a fake LLM: no GPU, no server. Uses a stub checker, so these pass
whatever is in report_check.py."""
import copy
import json
import os

import pytest
from jsonschema import Draft202012Validator

from cai_rover.llm_arm import AnswerCache, LLMError

from cai_operator.agent import (ReportWriter, build_messages, render_markdown, template_report,
                                user_message, write_report)
from cai_operator.facts import build_facts
from cai_operator.report_schema import build_schema

DATA = os.path.join(os.path.dirname(__file__), 'data')
RUNS = ['rover_rover', 'drone_label', 'unresolved', 'blackout_timeout']


def facts(name='rover_rover'):
    with open(os.path.join(DATA, f'run_{name}.json')) as f:
        return build_facts(json.load(f))


class FakeClient:
    """Returns queued answers in order; an Exception in the queue is raised."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def complete(self, messages, schema):
        self.calls.append(copy.deepcopy(messages))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, str) else json.dumps(a)


def writer(*answers, cache_path=''):
    return ReportWriter(FakeClient(*answers), AnswerCache(cache_path), model='fake')


def stub_check(bad_word='BAD'):
    """Problem if a why contains bad_word: stands in for the real checker."""
    def check(rep, f):
        return [f'R5 {r}: contains {bad_word}' for r, x in rep['routes'].items()
                if bad_word in x['why']]
    return check


def good(f, word=''):
    rep = template_report(f)
    rep['routes']['route_a']['why'] += word
    return rep


# ------------------------------------------------------------------ schema
@pytest.mark.parametrize('name', RUNS)
def test_schema_is_valid_and_template_matches_it(name):
    f = facts(name)
    s = build_schema(f)
    Draft202012Validator.check_schema(s)
    assert list(Draft202012Validator(s).iter_errors(template_report(f))) == []


def test_schema_fixes_status_and_limits_citations_to_the_road():
    f = facts()
    r = build_schema(f)['properties']['routes']['properties']
    assert r['route_a']['properties']['status'] == {'const': 'blocked'}
    assert r['route_a']['properties']['evidence']['items']['enum'] == f['route_events']['route_a']
    assert r['route_a']['properties']['evidence']['minItems'] == 1


def test_schema_rejects_a_citation_from_the_other_road():
    f = facts()
    rep = template_report(f)
    rep['routes']['route_a']['evidence'] = [f['route_events']['route_b'][0]]
    assert list(Draft202012Validator(build_schema(f)).iter_errors(rep))


def test_schema_uses_only_keywords_llama_cpp_converts():
    allowed = {'type', 'properties', 'required', 'additionalProperties', 'enum', 'const',
               'minLength', 'maxLength', 'items', 'minItems', 'maxItems'}

    def keys(s):
        if isinstance(s, dict):
            for k, v in s.items():
                if k != 'properties':
                    yield k
                    yield from keys(v)
                else:
                    for sub in v.values():
                        yield from keys(sub)
    assert set(keys(build_schema(facts()))) <= allowed


# ------------------------------------------------------------------ prompt
def test_prompt_lists_every_event_and_the_labels():
    f = facts()
    u = user_message(f)
    for i, e in f['events'].items():
        assert f'{i}: {e["text"]}' in u
    assert '- route_a: blocked by rover' in u


# ------------------------------------------------------------------ loop
def test_good_first_answer_is_used():
    f = facts()
    w = writer(good(f))
    out = write_report(f, w, stub_check())
    assert out['source'] == 'llm' and out['problems'] == [] and len(out['attempts']) == 1


def test_one_repair_with_the_problems_sent_back():
    f = facts()
    w = writer(good(f, ' BAD'), good(f))
    out = write_report(f, w, stub_check())
    assert out['source'] == 'llm_repaired' and len(out['attempts']) == 2
    repair = w.client.calls[1]
    assert repair[-2]['role'] == 'assistant' and 'BAD' in repair[-2]['content']
    assert repair[-1]['role'] == 'user' and 'R5 route_a: contains BAD' in repair[-1]['content']


def test_still_bad_after_repair_falls_back_to_template():
    f = facts()
    out = write_report(f, writer(good(f, ' BAD'), good(f, ' BAD')), stub_check())
    assert out['source'] == 'template_fallback'
    assert out['report'] == template_report(f) and out['problems'] == []
    assert [a['problems'] != [] for a in out['attempts']] == [True, True]


@pytest.mark.parametrize('answer,kind', [
    (LLMError('timeout', 'slow'), 'timeout'),
    ('not json at all', 'not_json'),
    ({'routes': {}, 'summary': 'too short'}, 'schema_invalid'),
])
def test_llm_failure_falls_back_and_is_labelled(answer, kind):
    f = facts()
    out = write_report(f, writer(answer), stub_check())
    assert out['source'] == 'template_fallback' and out['llm_error'] == kind


def test_no_writer_means_template_method():
    f = facts()
    out = write_report(f, None, stub_check())
    assert out['source'] == 'template' and out['attempts'] == []


def test_cache_makes_the_second_run_free(tmp_path):
    f = facts()
    path = str(tmp_path / 'c.jsonl')
    write_report(f, writer(good(f), cache_path=path), stub_check())
    w2 = writer(cache_path=path)            # empty queue: any call would fail
    out = write_report(f, w2, stub_check())
    assert out['source'] == 'llm' and out['attempts'][0]['cached'] and w2.client.calls == []


def test_messages_carry_the_schema():
    f = facts()
    s = build_schema(f)
    assert json.dumps(s) in build_messages(f, s)[0]['content']


# ------------------------------------------------------------------ rendering
def test_markdown_shows_labels_citations_and_how_it_was_written():
    f = facts()
    out = write_report(f, None, stub_check())
    md = render_markdown(f, out)
    assert '| route_a | **blocked** | rover |' in md
    assert '[e18]' in md and f['events']['e18']['text'] in md
    assert 'simulated' in md and 'Written by: template' in md and 'Checker: passed' in md
