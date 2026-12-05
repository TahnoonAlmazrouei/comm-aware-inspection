"""LangGraph operator agents (M5 step 2) with a fake LLM. Skipped if langgraph is not installed
(pip install --user --break-system-packages langgraph; CI installs it)."""
import json
import os

import pytest

pytest.importorskip('langgraph')

from cai_rover.llm_arm import AnswerCache, LLMError  # noqa: E402

from cai_operator.agent import ReportWriter, template_report, write_report  # noqa: E402
from cai_operator.facts import build_facts  # noqa: E402
from cai_operator.graph import (CANNOT, QUESTIONS, build_graph, check_answer,  # noqa: E402
                                key_hit, run_graph)

DATA = os.path.join(os.path.dirname(__file__), 'data')


def facts(name='rover_rover'):
    with open(os.path.join(DATA, f'run_{name}.json')) as f:
        return build_facts(json.load(f))


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def complete(self, messages, schema):
        self.calls.append(messages)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, str) else json.dumps(a)


def writer(*answers):
    return ReportWriter(FakeClient(*answers), AnswerCache(''), model='fake')


def stub_check(rep, f):
    return [f'R5 {r}: BAD' for r, x in rep['routes'].items() if 'BAD' in x['why']]


def good(f, word=''):
    rep = template_report(f)
    rep['routes']['route_a']['why'] += word
    return rep


# ------------------------------------------------------------------ reporter = write_report
@pytest.mark.parametrize('answers,source', [
    (lambda f: [good(f)], 'llm'),
    (lambda f: [good(f, ' BAD'), good(f)], 'llm_repaired'),
    (lambda f: [good(f, ' BAD'), good(f, ' BAD')], 'template_fallback'),
    (lambda f: [LLMError('timeout')], 'template_fallback'),
])
def test_reporter_graph_behaves_like_the_loop(answers, source):
    f = facts()
    loop = write_report(f, writer(*answers(f)), stub_check)
    g = run_graph(build_graph(writer(*answers(f)), stub_check), f, 'report')
    assert g['kind'] == 'report' and g['source'] == loop['source'] == source
    assert g['output'] == loop['report'] and g['problems'] == loop['problems']
    assert len(g['attempts']) == len(loop['attempts'])


def test_reporter_without_llm_is_the_template():
    f = facts()
    g = run_graph(build_graph(None, stub_check), f, 'report')
    assert g['source'] == 'template' and g['output'] == template_report(f)


def test_repair_message_carries_the_problems():
    f = facts()
    w = writer(good(f, ' BAD'), good(f))
    run_graph(build_graph(w, stub_check), f, 'report')
    assert 'R5 route_a: BAD' in w.client.calls[1][-1]['content']


# ------------------------------------------------------------------ analyst
Q = 'Which road did the rover drive first, and why?'


def test_analyst_answer_with_citations_passes():
    f = facts()     # e8: rover chose route_b at t=29.68
    ans = {'evidence': ['e8', 'e7'], 'answer': 'route_b, at t=29.68, after the drone reply said clear.'}
    g = run_graph(build_graph(writer(ans), stub_check), f, Q)
    assert g['kind'] == 'answer' and g['source'] == 'llm' and g['output'] == ans


def test_analyst_invented_number_is_repaired():
    f = facts()
    bad = {'evidence': ['e8'], 'answer': 'route_b, about 30.5 s into the mission.'}
    fixed = {'evidence': ['e8'], 'answer': 'route_b, at t=29.68.'}
    g = run_graph(build_graph(writer(bad, fixed), stub_check), f, Q)
    assert g['source'] == 'llm_repaired'
    assert g['attempts'][0]['problems'][0].startswith('A3')


def test_analyst_failure_says_it_cannot_answer():
    f = facts()
    g = run_graph(build_graph(writer('{"evidence": ["e999"], "answer": "x"}'), stub_check), f, Q)
    assert g['source'] == 'template_fallback' and g['output']['answer'] == CANNOT
    assert g['llm_error'] == 'schema_invalid'


def test_check_answer_rules():
    f = facts()
    assert check_answer({'evidence': [], 'answer': CANNOT}, f) == []
    assert [p[:2] for p in check_answer({'evidence': [], 'answer': 'route_b.'}, f)] == ['A2']
    assert [p[:2] for p in check_answer({'evidence': ['e8'], 'answer': 'at t=12.5'}, f)] == ['A3']
    assert check_answer({'evidence': ['e8'], 'answer': 'deadline t=106.6'}, f) == []


# ------------------------------------------------------------------ graph shape and questions
def test_graph_has_the_two_agents_and_the_guard():
    m = build_graph(None, stub_check).get_graph().draw_mermaid()
    for node in ('router', 'reporter_prepare', 'analyst_prepare', 'llm_write', 'check',
                 'repair', 'fallback', 'finish'):
        assert node in m


def test_ten_questions_with_keys_from_the_trace():
    f = facts()
    assert len(QUESTIONS) == 10
    keys = {q: k(f) for q, k in QUESTIONS if k}
    assert keys[Q] == ['route_b']
    assert keys['Which drone reports never reached the rover?'] == ['drone_1/7']
    assert keys['What was the most recent drone report about route_a that the rover '
                'received?'] == ['drone_1/8']
    assert key_hit('It was drone_1/8.', ['drone_1/8']) is True
    assert key_hit('anything', None) is None
