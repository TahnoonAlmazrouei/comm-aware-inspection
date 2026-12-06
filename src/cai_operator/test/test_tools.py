"""M6 tools and the 25 question keys, on the four recorded runs in test/data (no LLM, no FAISS)."""
import json
import os

import pytest

from cai_operator.facts import build_facts, numbers_in
from cai_operator.graph import check_answer
from cai_operator.questions import QUESTIONS, key_hit
from cai_operator.tools import TOOLS, call_tool, tool_menu

DATA = os.path.join(os.path.dirname(__file__), 'data')
RUNS = ['rover_rover', 'blackout_timeout', 'drone_label', 'unresolved']


def facts(name):
    with open(os.path.join(DATA, f'run_{name}.json')) as f:
        return build_facts(json.load(f))


@pytest.mark.parametrize('run', RUNS)
@pytest.mark.parametrize('tool', list(TOOLS))
def test_every_tool_result_is_citable_and_grounded(run, tool):
    f = facts(run)
    r = call_tool(tool, f)
    assert set(r['cites']) <= set(f['events'])
    # The answer adds no number the result text does not hold ...
    assert set(numbers_in(r['answer'])) <= set(numbers_in(r['text']))
    # ... so citing the tool result passes the same checker the LLM must pass.
    assert check_answer({'evidence': ['t0'], 'answer': r['answer']}, f, {'t0': r['text']}) == []


def test_lost_reports_finds_the_capture_that_never_arrived():
    r = call_tool('lost_reports', facts('rover_rover'))
    assert r['answer'].startswith('Yes') and 'drone_1/7' in r['answer']
    assert call_tool('lost_reports', facts('drone_label'))['answer'].startswith('No')


def test_evidence_request_tells_in_time_from_timeout():
    assert call_tool('evidence_request', facts('rover_rover'))['answer'].startswith('Yes')
    late = call_tool('evidence_request', facts('blackout_timeout'))['answer']
    assert late.startswith('No reply arrived in time')
    assert call_tool('evidence_request', facts('unresolved'))['answer'].startswith('No: ')


def test_road_status_names_who_decided():
    r = call_tool('road_status', facts('drone_label'), 'route_b')
    assert 'blocked' in r['text'] and 'drone_1/7 alone' in r['text'] and 'route_a' not in r['text']
    assert 'unresolved' in call_tool('road_status', facts('unresolved'), 'route_a')['text']


def test_tool_menu_lists_memory_only_when_there_is_memory():
    assert 'past_missions' in tool_menu(True) and 'past_missions' not in tool_menu(False)


# ------------------------------------------------------------------ the 25 questions
def test_25_questions_21_about_this_mission_4_about_past_ones():
    assert len(QUESTIONS) == 25
    f = facts('rover_rover')
    kinds = [k(f, None) for _, k in QUESTIONS]
    assert all(k is not None for k in kinds[:21])        # every mission question has a key
    assert kinds[21:] == [None] * 4                       # memory keys need a memory


def test_keys_are_written_apart_from_the_tools():
    src = open(os.path.join(os.path.dirname(__file__), '..', 'cai_operator', 'questions.py')).read()
    assert 'cai_operator.tools' not in src and 'cai_operator.graph' not in src


def test_keys_read_off_the_trace():
    f = facts('rover_rover')
    k = {q: fn(f, None) for q, fn in QUESTIONS}
    assert k['Which drone reports never reached the rover?'] == ('all', ['drone_1/7'])
    assert k['Did the rover ask the drone for evidence at junction J? Why or why not?'] == \
        ('yesno', True)
    assert k['How many bytes went over the radio link in total?'] == ('all', ['850'])
    assert k['What is the final status of route_a, and who decided it?'] == \
        ('all', ['blocked', 'rover'])
    u = {q: fn(facts('unresolved'), None) for q, fn in QUESTIONS}
    assert u['Why did the rover decide as it did at junction J? Give the numbers it compared.'] \
        == ('all', ['1.07', '1.30'])
    assert u['Which roads are unresolved?'] == ('all', ['route_a'])


def test_key_hit_kinds():
    a = {'evidence': ['m0'], 'answer': 'Yes, seed 12.'}
    assert key_hit(a, ('yesno', True), []) is True
    assert key_hit(a, ('yesno', False), []) is False
    assert key_hit(a, ('all', ['seed', '12']), []) is True
    assert key_hit(a, ('any', ['none', '12']), []) is True
    obs = [{'id': 'm0', 'kind': 'memory', 'meta': {'link': 'good'}}]
    assert key_hit(a, ('memory', lambda m: m['link'] == 'good'), obs) is True
    assert key_hit(a, ('memory', lambda m: m['link'] == 'blackout'), obs) is False
    assert key_hit({'evidence': [], 'answer': 'x'}, ('memory', lambda m: True), obs) is False
    assert key_hit(a, None, []) is None
