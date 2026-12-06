"""M6 investigator agent (LangGraph tool loop + memory + checkpointer) with a fake LLM.
Skipped if langgraph or faiss is not installed (CI installs both)."""
import json
import os

import pytest

pytest.importorskip('langgraph')
pytest.importorskip('faiss')

from cai_rover.llm_arm import AnswerCache, LLMError  # noqa: E402

from cai_operator.agent import ReportWriter  # noqa: E402
from cai_operator.facts import build_facts  # noqa: E402
from cai_operator.graph import CANNOT, build_graph, rules_plan, run_graph  # noqa: E402
from cai_operator.memory import HashEmbedder, MissionMemory, mission_doc  # noqa: E402

DATA = os.path.join(os.path.dirname(__file__), 'data')
LOST = 'Which drone reports never reached the rover?'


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


def plan(action, route_id='any', scope='any_link', match='question_only'):
    return {'action': action, 'route_id': route_id, 'scope': scope, 'match': match}


def memory():
    mem = MissionMemory(HashEmbedder())
    mem.add([mission_doc(facts(n), s) for s, n in enumerate(
        ['rover_rover', 'blackout_timeout', 'drone_label', 'unresolved'])])
    return mem


def no_check(rep, f):
    return []


# ------------------------------------------------------------------ the agent loop
def test_llm_picks_a_tool_then_answers_citing_it():
    w = writer(plan('lost_reports'), plan('answer'),
               {'evidence': ['t0'], 'answer': 'Only drone_1/7, captured at t=83.'})
    r = run_graph(build_graph(w, no_check, planner='llm'), facts(), LOST)
    assert r['agent'] == 'investigator' and r['source'] == 'llm' and r['problems'] == []
    assert [o['id'] for o in r['observations']] == ['t0']
    assert [p['action'] for p in r['plan_log']] == ['lost_reports', 'answer']
    assert r['llm_calls'] == 3
    # the planner saw the tool result before it chose to answer
    assert 't0 = lost_reports(): Yes: 1 drone report' in w.client.calls[1][-1]['content']


def test_a_repeated_call_is_turned_into_answer():
    w = writer(plan('lost_reports'), plan('lost_reports'),
               {'evidence': ['t0'], 'answer': 'drone_1/7.'})
    r = run_graph(build_graph(w, no_check, planner='llm'), facts(), LOST)
    assert r['plan_log'][1]['repeat'] == ('lost_reports', 'any')
    assert len(r['observations']) == 1 and r['source'] == 'llm'


def test_the_step_limit_forces_an_answer():
    w = writer(plan('lost_reports'), plan('link_stats'), plan('drone_reports', 'route_a'),
               {'evidence': ['t0'], 'answer': 'drone_1/7.'})
    r = run_graph(build_graph(w, no_check, planner='llm', max_steps=2), facts(), LOST)
    assert [p['by'] for p in r['plan_log']] == ['llm', 'llm', 'limit']
    assert len(r['observations']) == 2


def test_planner_error_falls_back_to_the_keyword_router():
    w = writer(LLMError('timeout'), plan('answer'), {'evidence': ['t0'], 'answer': 'drone_1/7.'})
    r = run_graph(build_graph(w, no_check, planner='llm'), facts(), LOST)
    assert r['plan_log'][0]['by'] == 'rules_after_llm_error'
    assert r['observations'][0]['call'] == 'lost_reports()'


def test_invented_number_is_repaired_then_falls_back_to_the_tool_answer():
    bad = {'evidence': ['t0'], 'answer': 'drone_1/7, at t=84.5.'}
    w = writer(plan('lost_reports'), plan('answer'), bad, bad)
    r = run_graph(build_graph(w, no_check, planner='llm'), facts(), LOST)
    assert r['attempts'][0]['problems'][0].startswith('A3')
    assert r['source'] == 'tools_fallback' and r['problems'] == []
    assert r['output']['answer'].startswith('Yes: 1 drone report') and r['output']['evidence'] == ['t0']


def test_tools_only_baseline_needs_no_llm():
    r = run_graph(build_graph(None, no_check, planner='rules'), facts(), LOST)
    assert r['source'] == 'tools_only' and 'drone_1/7' in r['output']['answer']
    assert r['problems'] == [] and r['llm_calls'] == 0 and r['latency_s'] == 0


def test_no_tool_and_no_llm_says_it_cannot_answer():
    r = run_graph(build_graph(None, no_check, planner='rules'), facts(), 'Hello?')
    assert r['output']['answer'] == CANNOT


# ------------------------------------------------------------------ memory
def test_recall_adds_past_missions_the_answer_can_cite():
    q = 'Find a past mission that ended with an unresolved road. Which road?'
    w = writer(plan('past_missions'), plan('answer'),
               {'evidence': ['m0'], 'answer': 'Past mission seed 3: route_a was unresolved.'})
    r = run_graph(build_graph(w, no_check, planner='llm', memory=memory()), facts(), q)
    mem = [o for o in r['observations'] if o['kind'] == 'memory']
    assert [o['id'] for o in mem] == ['m0', 'm1', 'm2'] and mem[0]['meta']['seed'] == 3
    assert r['source'] == 'llm' and r['problems'] == []
    assert 'Past missions from memory:' in w.client.calls[2][-1]['content']


def test_same_link_scope_keeps_only_this_link():
    w = writer(plan('past_missions', scope='same_link'), plan('answer'),
               {'evidence': [], 'answer': CANNOT})
    r = run_graph(build_graph(w, no_check, planner='llm', memory=memory()),
                  facts('blackout_timeout'), 'Find a past mission on this link.')
    assert {o['meta']['link'] for o in r['observations']} == {'blackout'}


def test_without_memory_past_missions_is_not_offered():
    r = run_graph(build_graph(None, no_check, planner='rules'), facts(),
                  'Find a past mission like this one.')
    assert r['observations'] == [] and r['output']['answer'] == CANNOT


def test_rules_planner_reads_scope_and_match_from_the_words():
    p = rules_plan('Find a past mission on this link with the same road statuses.', [])
    assert (p['action'], p['scope'], p['match']) == ('past_missions', 'same_link',
                                                     'like_this_mission')
    assert rules_plan('Which road did the rover drive first?', [])['action'] == 'junction_decision'


# ------------------------------------------------------------------ conversation memory
def test_checkpointer_keeps_the_conversation_per_thread():
    from langgraph.checkpoint.memory import MemorySaver
    a1 = {'evidence': ['t0'], 'answer': 'drone_1/7.'}
    w = writer(plan('lost_reports'), plan('answer'), a1,
               plan('answer'), {'evidence': [], 'answer': CANNOT})
    g = build_graph(w, no_check, planner='llm', checkpointer=MemorySaver())
    run_graph(g, facts(), LOST, thread_id='seed_104')
    r2 = run_graph(g, facts(), 'And why was it lost?', thread_id='seed_104')
    assert r2['observations'] == [] and r2['source'] == 'llm'     # reset between questions
    assert 'Q: ' + LOST + '\nA: drone_1/7.' in w.client.calls[-1][-1]['content']
    state = g.get_state({'configurable': {'thread_id': 'seed_104'}}).values
    assert [h['q'] for h in state['history']] == [LOST, 'And why was it lost?']


def test_graph_shape():
    m = build_graph(None, no_check, planner='llm').get_graph().draw_mermaid()
    for node in ('router', 'plan', 'tools', 'recall', 'investigator_prepare', 'llm_write',
                 'check', 'repair', 'fallback', 'finish', 'analyst_prepare'):
        assert node in m


# ------------------------------------------------------------------ multi-agent team
def sup(nxt):
    return {'next': nxt}


def test_team_supervisor_hands_off_to_the_trace_analyst_then_the_writer():
    w = writer(sup('trace_analyst'), plan('lost_reports'), plan('answer'), sup('writer'),
               {'evidence': ['t0'], 'answer': 'drone_1/7.'})
    r = run_graph(build_graph(w, no_check, planner='llm', memory=memory(), team=True), facts(), LOST)
    assert [(p['agent'], p['action']) for p in r['plan_log']] == [
        ('supervisor', 'trace_analyst'), ('trace_analyst', 'lost_reports'),
        ('trace_analyst', 'answer'), ('supervisor', 'writer')]
    assert [o['id'] for o in r['observations']] == ['t0']          # no duplicates from the subgraph
    assert r['source'] == 'llm' and r['llm_calls'] == 5
    # the supervisor saw the analyst's result before it chose the writer
    assert 't0 = lost_reports()' in w.client.calls[3][-1]['content']


def test_team_historian_then_trace_analyst():
    q = 'Find a past mission that ended with the same road statuses as this one.'
    w = writer(sup('historian'), plan('past_missions', match='like_this_mission'), plan('answer'),
               sup('trace_analyst'), plan('road_status'), plan('answer'),
               # no supervisor call here: both members worked, so code sends it to the writer
               {'evidence': ['m0', 't0'], 'answer': 'Past mission seed 0 ended the same way.'})
    r = run_graph(build_graph(w, no_check, planner='llm', memory=memory(), team=True), facts(), q)
    assert [o['id'] for o in r['observations']] == ['m0', 'm1', 'm2', 't0']
    assert r['observations'][0]['meta']['seed'] == 0 and r['source'] == 'llm'
    assert r['plan_log'][-1] == {'agent': 'supervisor', 'by': 'limit', 'latency_s': 0.0,
                                 'action': 'writer'}


def test_team_members_only_see_their_own_tools():
    from cai_operator.graph import plan_schema
    from cai_operator.tools import TOOLS
    assert 'past_missions' not in plan_schema(True, list(TOOLS))['properties']['action']['enum']
    # the trace analyst asking for memory is a schema error -> its rules take over
    w = writer(sup('trace_analyst'), plan('past_missions'), plan('answer'), sup('writer'),
               {'evidence': ['t0'], 'answer': 'drone_1/7.'})
    r = run_graph(build_graph(w, no_check, planner='llm', memory=memory(), team=True), facts(), LOST)
    ta = [p for p in r['plan_log'] if p['agent'] == 'trace_analyst']
    assert ta[0]['by'] == 'rules_after_llm_error' and ta[0]['action'] == 'lost_reports'


def test_team_supervisor_cannot_send_the_same_member_twice():
    w = writer(sup('trace_analyst'), plan('answer'), sup('trace_analyst'),
               {'evidence': [], 'answer': CANNOT})
    r = run_graph(build_graph(w, no_check, planner='llm', memory=memory(), team=True), facts(),
                  LOST)
    assert r['plan_log'][-1]['repeat'] == 'trace_analyst'
    assert r['plan_log'][-1]['action'] == 'writer'


def test_team_without_llm_gives_the_same_answer_as_one_agent():
    for q in (LOST, 'Find a past mission on this link that ended with an unresolved road.'):
        one = run_graph(build_graph(None, no_check, planner='rules', memory=memory()), facts(), q)
        team = run_graph(build_graph(None, no_check, planner='rules', memory=memory(), team=True),
                         facts(), q)
        assert team['output'] == one['output'] and team['source'] == 'tools_only'


def test_team_graph_shape():
    m = build_graph(None, no_check, planner='llm', memory=memory(), team=True).get_graph() \
        .draw_mermaid()
    for node in ('supervisor', 'trace_analyst', 'historian', 'investigator_prepare', 'check'):
        assert node in m
    assert 'plan(' not in m.replace('analyst_prepare', '')    # the single-agent loop is not there
