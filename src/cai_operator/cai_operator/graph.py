r"""Operator agents as one LangGraph graph (M5 reporter + analyst, M6 investigator).

    START -> router --'report'--------------> reporter_prepare -----+
                    \--question, planner=None--> analyst_prepare ---+
                     \--question, planner set--> plan <------+      |
                                                  |  |  \    |      |
                                          tools <-+  |   recall     |       (agent loop, at most
                                            |        |   (FAISS)    |        MAX_STEPS calls)
                                            +--------+--> investigator_prepare
                                                                    |
                         +------------------------------------------+
                         v
                     llm_write --ok--> check --pass--> finish -> END
                      ^   |error         |problems
                      |   v              v
                      +- repair <-(1st time)
                         fallback <-(after repair, or error) -> finish

- reporter (M5): the operator report of agent.py (rules label, LLM explains, ADR-0009), checked by
  YOUR check_report.
- analyst (M5): answers one question from all events in one prompt, checked by check_answer.
- investigator (M6, ADR-0010): a tool-using agent. `plan` asks the LLM (JSON-schema constrained)
  for the next action: one of the code tools in tools.py, `past_missions` (FAISS memory of earlier
  missions, memory.py), or `answer`. `tools`/`recall` append their result to `observations`
  (a reducer field) and loop back to `plan`. Then the answer is written from the tool results,
  memory hits and events, and goes through the SAME checker/repair/fallback guard. The fallback
  answer is the first tool's own sentence: with no LLM at all (writer=None) this is the
  "tools only" baseline.
- router and the loop limit are plain code. The LLM chooses, code executes and checks.
- A checkpointer (MemorySaver) keeps `history` per thread_id: follow-up questions see earlier Q/A.
"""
import json
import operator
from typing import Annotated, Dict, List, Optional, Tuple, TypedDict

from cai_rover.llm_arm import LLMError

from cai_operator.agent import REPAIR_PROMPT, build_messages, template_report
from cai_operator.facts import numbers_in
from cai_operator.memory import situation
from cai_operator.report_schema import build_schema
from cai_operator.tools import ANY, MEMORY_TOOL, TOOLS, call_tool, tool_menu

ANALYST_PROMPT_VERSION = 'm5-analyst-v1'
ANSWER_MAX = 300
CANNOT = 'The trace does not say.'

ANALYST_SYSTEM = """You answer an operator's question about one finished post-storm inspection \
mission (one drone, one rover, roads route_a and route_b from junction J to pump station P). \
You get the mission line and numbered trace events (e0, e1, ...): the ONLY facts you may use.
- evidence: the ids of the events your answer is based on (1 to 5).
- answer: one to three plain sentences. Every number must appear in an event you cite or in the \
mission line (copy it exactly). If the events do not answer the question, cite nothing and \
answer exactly: "The trace does not say."
Answer with one JSON object matching this JSON Schema, nothing else:
{schema}"""


def answer_schema(facts: Dict) -> Dict:
    return {
        'type': 'object', 'additionalProperties': False, 'required': ['evidence', 'answer'],
        'properties': {
            'evidence': {'type': 'array', 'items': {'enum': list(facts['events'])},
                         'minItems': 0, 'maxItems': 5},
            'answer': {'type': 'string', 'minLength': 5, 'maxLength': ANSWER_MAX},
        },
    }


def analyst_messages(facts: Dict, question: str, schema: Dict) -> List[Dict]:
    lines = [facts['mission']['text'], '', 'Events:']
    lines += [f'{i}: {e["text"]}' for i, e in facts['events'].items()]
    lines += ['', f'Question: {question}']
    return [{'role': 'system', 'content': ANALYST_SYSTEM.replace('{schema}', json.dumps(schema))},
            {'role': 'user', 'content': '\n'.join(lines)}]


def check_answer(ans: Dict, facts: Dict, extra: Optional[Dict[str, str]] = None) -> List[str]:
    """Checker for the analyst (M5) and the investigator (M6). Same idea as your R3/R5.

    extra: citable items besides the trace events, id -> text (M6 tool results t*, memory m*).
    They are computed by code from traces, so citing them is as good as citing an event.
    """
    problems, ev = [], facts['events']
    items = {i: e['text'] for i, e in ev.items()}
    items.update(extra or {})
    cited = [i for i in ans['evidence'] if i in items]
    for i in ans['evidence']:
        if i not in items:
            problems.append(f'A1 answer: cites {i}, which does not exist')
    if ans['answer'].strip() != CANNOT and not cited:
        problems.append('A2 answer: makes a claim but cites no event')
    have = {float(n) for t in [facts['mission']['text']] + [items[i] for i in cited]
            for n in numbers_in(t)}
    for n in numbers_in(ans['answer']):
        if float(n) not in have:
            problems.append(f'A3 answer: number {n} is not in the cited events')
    return problems


# ================================================================== M6: the investigator agent
PLANNER_PROMPT_VERSION = 'm6-planner-v1'
INVESTIGATOR_PROMPT_VERSION = 'm6-investigator-v1'
MAX_STEPS = 3            # tool or memory calls per question, then the agent must answer
MEMORY_K = 3             # past missions per memory call

PLANNER_SYSTEM = """You plan how to answer an operator's question about one finished post-storm \
inspection mission (one drone, one rover, roads route_a and route_b from junction J to pump \
station P). Tools compute exact facts from this mission's trace:
{menu}
Pick the ONE next tool to call, or "answer" when the results so far answer the question. \
route_id is the road the tool should look at ("any" = both). scope and match are used by \
past_missions only: scope same_link keeps missions on this mission's link; match like_this_mission \
searches for missions similar to this one, question_only searches by the question's words. \
Never repeat a call that is already in the results. Questions about past or other missions need \
past_missions.
Answer with one JSON object matching this JSON Schema, nothing else:
{schema}"""

SUPERVISOR_PROMPT_VERSION = 'm6-supervisor-v1'
SUPERVISOR_SYSTEM = """You lead a small team that answers an operator's question about one \
finished post-storm inspection mission (one drone, one rover, roads route_a and route_b from \
junction J to pump station P). The team:
- trace_analyst: calls tools that compute exact facts from THIS mission's trace (road status, the \
junction decision, evidence requests and replies, drone reports, lost reports, what the rover \
drove, disagreements, radio link counters).
{historian}- writer: writes the final answer from the results so far, citing them.
Pick who works next. Each member works at most once per question. Pick writer as soon as the \
results answer the question.
Answer with one JSON object matching this JSON Schema, nothing else:
{schema}"""
HISTORIAN_LINE = ("- historian: searches the memory of PAST missions (other seeds, never this one) "
                  "for missions that match the question.\n")
MEMORY_WORDS = ('past mission', 'previous mission', 'other mission')

INVESTIGATOR_SYSTEM = """You answer an operator's question about one finished post-storm \
inspection mission (one drone, one rover, roads route_a and route_b from junction J to pump \
station P). You get the mission line, tool results (t0, t1, ...: exact facts computed by code from \
this mission's trace), past missions from memory (m0, m1, ...: OTHER missions, never this one), \
the numbered trace events (e0, e1, ...) and earlier questions of this conversation. They are the \
ONLY facts you may use.
- evidence: the ids your answer is based on (1 to 6). Prefer tool results. For a question about \
past missions, cite the m ids of the missions you name.
- answer: one to three plain sentences. Start the answer to a yes/no question with "Yes" or "No". \
Every number must appear in an item you cite or in the mission line (copy it exactly). If nothing \
answers the question, cite nothing and answer exactly: "The trace does not say."
Answer with one JSON object matching this JSON Schema, nothing else:
{schema}"""


def plan_schema(with_memory: bool, actions: Optional[List[str]] = None) -> Dict:
    if actions is None:
        actions = list(TOOLS) + ([MEMORY_TOOL] if with_memory else [])
    actions = list(actions) + ['answer']
    return {'type': 'object', 'additionalProperties': False,
            'required': ['action', 'route_id', 'scope', 'match'],
            'properties': {'action': {'enum': actions},
                           'route_id': {'enum': ['route_a', 'route_b', ANY]},
                           'scope': {'enum': ['same_link', 'any_link']},
                           'match': {'enum': ['question_only', 'like_this_mission']}}}


def _obs_lines(observations: List[Dict], kind: str) -> List[str]:
    return [f'{o["id"]}: {o["text"]}' for o in observations if o['kind'] == kind]


def planner_messages(facts, question, observations, schema, with_memory,
                     actions: Optional[List[str]] = None) -> List[Dict]:
    done = [f'{o["id"]} = {o["call"]}: {o["text"]}' for o in observations]
    lines = [facts['mission']['text'], '', f'Question: {question}', '', 'Results so far:']
    lines += done or ['(none yet)']
    system = PLANNER_SYSTEM.replace('{menu}', tool_menu(with_memory, actions)).replace(
        '{schema}', json.dumps(schema))
    return [{'role': 'system', 'content': system}, {'role': 'user', 'content': '\n'.join(lines)}]


def investigator_schema(facts, observations) -> Dict:
    ids = list(facts['events']) + [o['id'] for o in observations]
    return {'type': 'object', 'additionalProperties': False, 'required': ['evidence', 'answer'],
            'properties': {
                'evidence': {'type': 'array', 'items': {'enum': ids}, 'minItems': 0, 'maxItems': 6},
                'answer': {'type': 'string', 'minLength': 2, 'maxLength': ANSWER_MAX}}}


def investigator_messages(facts, question, observations, history, schema) -> List[Dict]:
    lines = [facts['mission']['text']]
    if history:
        lines += ['', 'Earlier in this conversation:']
        lines += [f'Q: {h["q"]}\nA: {h["a"]}' for h in history[-3:]]
    lines += ['', 'Tool results:'] + (_obs_lines(observations, 'tool') or ['(none)'])
    mem = _obs_lines(observations, 'memory')
    if mem:
        lines += ['', 'Past missions from memory:'] + mem
    lines += ['', 'Events:'] + [f'{i}: {e["text"]}' for i, e in facts['events'].items()]
    lines += ['', f'Question: {question}']
    return [{'role': 'system',
             'content': INVESTIGATOR_SYSTEM.replace('{schema}', json.dumps(schema))},
            {'role': 'user', 'content': '\n'.join(lines)}]


# Keyword router: the planner that needs no LLM. Also the planner's fallback when the LLM fails.
# Order matters: the first match is the tool whose answer the no-LLM baseline shows.
_RULES = [
    (('past mission', 'previous mission', 'other mission'), MEMORY_TOOL),
    (('never reach', 'lost'), 'lost_reports'),
    (('disagree', 'contradict'), 'report_disagreements'),
    (('reply', 'request', 'ask'), 'evidence_request'),
    (('junction', 'first', 'belie', 'candidate'), 'junction_decision'),
    (('status', 'unresolved', 'decided', 'confirmed by a drone'), 'road_status'),
    (('report',), 'drone_reports'),
    (('drive', 'drove', 'driving', 'pump station', 'reach', 'mission end'), 'rover_drives'),
    (('byte', 'radio', 'message'), 'link_stats'),
]


def rules_plan(question: str, done: List[Tuple], allowed: Optional[List[str]] = None) -> Dict:
    q = question.lower()
    route = next((r for r in ('route_a', 'route_b') if r in q), ANY)
    scope = 'same_link' if 'this link' in q else 'any_link'
    match = 'like_this_mission' if ('same' in q or 'like this' in q) else 'question_only'
    for words, tool in _RULES:
        plan = {'action': tool, 'route_id': route, 'scope': scope, 'match': match}
        if (allowed is None or tool in allowed) and any(w in q for w in words) \
                and _call_key(plan) not in done:
            return plan
    return {'action': 'answer', 'route_id': route, 'scope': scope, 'match': match}


def _call_key(plan: Dict) -> Tuple:
    if plan['action'] == MEMORY_TOOL:
        return (plan['action'], plan['scope'], plan['match'])
    return (plan['action'], plan['route_id'] if TOOLS[plan['action']]['route'] else ANY)


def tools_answer(observations: List[Dict]) -> Dict:
    """No-LLM answer: the first call's own sentence (a tool's answer, or the top memory hit)."""
    if not observations:
        return {'evidence': [], 'answer': CANNOT}
    o = observations[0]
    if o['kind'] == 'memory':
        return {'evidence': [o['id']], 'answer': 'A similar past mission: ' + o['text']}
    return {'evidence': [o['id']] if o['answer'] != CANNOT else [], 'answer': o['answer']}


# ------------------------------------------------------------------ state
def merge_observations(old: Optional[List[Dict]], new: Optional[List[Dict]]) -> List[Dict]:
    """Reducer: nodes RETURN only their new observations, LangGraph appends them.
    None resets the list (the router does that at the start of every request)."""
    return [] if new is None else (old or []) + new


class OpsState(TypedDict, total=False):
    facts: Dict
    request: str            # 'report', or a question in plain words
    agent: str              # 'reporter' | 'analyst' | 'investigator'
    schema: Dict
    messages: List[Dict]
    draft: Dict
    problems: List[str]
    attempts: List[Dict]
    llm_error: Optional[str]
    latency_s: float
    source: Optional[str]   # llm | llm_repaired | template | template_fallback | tools_only | tools_fallback
    output: Optional[Dict]  # the report or {'evidence', 'answer'} shown to the operator
    # M6 investigator
    observations: Annotated[List[Dict], merge_observations]   # tool results t*, memory hits m*
    plan: Dict              # the planner's latest choice
    plan_log: List[Dict]    # every choice, who made it, latency
    history: Annotated[List[Dict], operator.add]   # Q/A of this conversation (checkpointer)


def build_graph(writer, check_report, max_repairs: int = 1, planner: Optional[str] = None,
                memory=None, max_steps: int = MAX_STEPS, checkpointer=None, team: bool = False):
    """writer: agent.ReportWriter (or None = no LLM); check_report: YOUR checker.

    planner: None   questions go to the M5 analyst (all events in one prompt, no tools);
             'llm'  M6 investigator, the LLM chooses tools (falls back to rules on LLM error);
             'rules' M6 investigator, the keyword router chooses tools.
    memory: memory.MissionMemory or None. checkpointer: e.g. MemorySaver() for follow-up questions.
    team:   False  one investigator agent plans over all tools and memory (plan <-> tools/recall);
            True   a supervisor agent hands the question to specialist agents, each its own
                   compiled subgraph with its own planner and tools: trace_analyst (8 trace tools)
                   and historian (FAISS memory); then the writer agent answers behind the checker.
    """
    from langgraph.graph import END, START, StateGraph

    with_memory = memory is not None
    versions = {'analyst': ANALYST_PROMPT_VERSION, 'investigator': INVESTIGATOR_PROMPT_VERSION}

    def router(s: OpsState) -> Dict:
        agent = ('reporter' if s['request'] == 'report' else
                 'analyst' if planner is None else 'investigator')
        return {'agent': agent, 'attempts': [], 'llm_error': None, 'latency_s': 0.0,
                'problems': [], 'source': None, 'output': None, 'draft': None,
                'observations': None, 'plan_log': []}

    def reporter_prepare(s: OpsState) -> Dict:
        schema = build_schema(s['facts'])
        return {'schema': schema, 'messages': build_messages(s['facts'], schema)}

    def analyst_prepare(s: OpsState) -> Dict:
        schema = answer_schema(s['facts'])
        return {'schema': schema,
                'messages': analyst_messages(s['facts'], s['request'], schema)}

    # ---- M6: plan -> (tools | recall) -> plan ... -> investigator_prepare
    def make_plan(agent: str, actions: List[str], limit: int):
        """A planner node restricted to `actions`. agent names it in plan_log (one agent's calls
        and step limit are counted apart from another's)."""
        def plan(s: OpsState) -> Dict:
            mine = [p for p in s['plan_log'] if p.get('agent') == agent]
            done = [_call_key(p) for p in mine if p['action'] not in ('answer',)]
            entry = {'agent': agent, 'by': planner, 'latency_s': 0.0}
            if len(done) >= limit:
                choice = {'action': 'answer', 'route_id': ANY, 'scope': 'any_link',
                          'match': 'question_only'}
                entry['by'] = 'limit'
            elif planner == 'llm' and writer is not None:
                schema = plan_schema(with_memory, actions)
                msgs = planner_messages(s['facts'], s['request'], s['observations'], schema,
                                        with_memory, actions)
                choice, entry = _ask(msgs, schema, PLANNER_PROMPT_VERSION, entry,
                                     lambda: rules_plan(s['request'], done, actions))
                if choice['action'] != 'answer' and _call_key(choice) in done:
                    entry['repeat'] = _call_key(choice)    # loop guard: a repeat means "answer"
                    choice = {**choice, 'action': 'answer'}
            else:
                choice = rules_plan(s['request'], done, actions)
                entry['by'] = 'rules'
            entry.update(choice)
            return {'plan': choice, 'plan_log': s['plan_log'] + [entry],
                    'latency_s': s['latency_s'] + entry['latency_s']}
        return plan

    def _ask(msgs, schema, version, entry, rules):
        """One structured LLM call; on LLMError use the rules' choice and say so in the log."""
        old = writer.prompt_version
        writer.prompt_version = version
        try:
            choice, latency, cached = writer.ask(msgs, schema)
            entry.update(latency_s=round(latency, 3), cached=cached)
        except LLMError as e:
            choice = rules()
            entry.update(by='rules_after_llm_error', error=e.kind)
        finally:
            writer.prompt_version = old
        return choice, entry

    all_actions = list(TOOLS) + ([MEMORY_TOOL] if with_memory else [])
    plan = make_plan('investigator', all_actions, max_steps)

    def tools(s: OpsState) -> Dict:
        p = s['plan']
        res = call_tool(p['action'], s['facts'], p['route_id'])
        n = sum(o['kind'] == 'tool' for o in s['observations'])
        call = p['action'] + (f'({p["route_id"]})' if TOOLS[p['action']]['route'] else '()')
        return {'observations': [{'id': f't{n}', 'kind': 'tool', 'call': call, **res}]}

    def recall(s: OpsState) -> Dict:
        p, f = s['plan'], s['facts']
        n = sum(o['kind'] == 'memory' for o in s['observations'])
        call = f'{MEMORY_TOOL}({p["scope"]}, {p["match"]})'
        if memory is None:
            return {'observations': [{'id': f't{n}', 'kind': 'tool', 'call': call,
                                      'text': 'Memory of past missions is not available.',
                                      'answer': CANNOT, 'cites': []}]}
        # Measured on held-out runs: the question's words find "a mission where X happened";
        # adding this mission's description only helps "a mission like this one" (ADR-0010).
        query = s['request'] + (' ' + situation(f) if p['match'] == 'like_this_mission' else '')
        link = f['mission']['link']
        where = (lambda m: m['link'] == link) if p['scope'] == 'same_link' else None
        hits = memory.search(query, k=MEMORY_K, where=where)
        return {'observations': [{'id': f'm{n + k}', 'kind': 'memory', 'call': call,
                                  'text': h['text'], 'meta': h['meta'], 'score': h['score'],
                                  'cites': []} for k, h in enumerate(hits)]}

    # ---- M6 team: supervisor -> (trace_analyst | historian) -> supervisor ... -> writer
    def specialist(name: str, actions: List[str], limit: int, act_name: str, act):
        """One specialist agent = its own compiled StateGraph: plan <-> act, until 'answer'
        (here: "I am done, back to the supervisor"). Called from a wrapper node, which returns
        only what is NEW, because the parent's reducer would otherwise append the whole list
        again."""
        sg = StateGraph(OpsState)
        sg.add_node('plan', make_plan(name, actions, limit))
        sg.add_node(act_name, act)
        sg.add_edge(START, 'plan')
        sg.add_conditional_edges('plan', lambda s: END if s['plan']['action'] == 'answer'
                                 else act_name, {act_name: act_name, END: END})
        sg.add_edge(act_name, 'plan')
        sub = sg.compile()

        def node(s: OpsState) -> Dict:
            out = sub.invoke({k: s[k] for k in ('facts', 'request', 'observations', 'plan_log',
                                                 'latency_s', 'agent')})
            return {'observations': out['observations'][len(s['observations']):],
                    'plan_log': out['plan_log'], 'latency_s': out['latency_s']}
        node.subgraph = sub
        return node

    members = ['trace_analyst'] + (['historian'] if with_memory else [])

    def supervisor(s: OpsState) -> Dict:
        visited = [p['action'] for p in s['plan_log'] if p.get('agent') == 'supervisor']
        entry = {'agent': 'supervisor', 'by': planner, 'latency_s': 0.0}
        q = s['request'].lower()
        wanted = ((['historian'] if with_memory and any(w in q for w in MEMORY_WORDS) else [])
                  + (['trace_analyst'] if rules_plan(q, [], list(TOOLS))['action'] != 'answer'
                     else []))
        rules = lambda: next((m for m in wanted if m not in visited), 'writer')  # noqa: E731
        if len(visited) >= len(members):
            nxt, entry['by'] = 'writer', 'limit'
        elif planner == 'llm' and writer is not None:
            schema = {'type': 'object', 'additionalProperties': False, 'required': ['next'],
                      'properties': {'next': {'enum': members + ['writer']}}}
            done = [f'{o["id"]} = {o["call"]}: {o["text"]}' for o in s['observations']]
            lines = [s['facts']['mission']['text'], '', f'Question: {s["request"]}', '',
                     'Already worked: ' + (', '.join(visited) or 'nobody'), 'Results so far:']
            system = SUPERVISOR_SYSTEM.replace(
                '{historian}', HISTORIAN_LINE if with_memory else '').replace(
                '{schema}', json.dumps(schema))
            msgs = [{'role': 'system', 'content': system},
                    {'role': 'user', 'content': '\n'.join(lines + (done or ['(none yet)']))}]
            choice, entry = _ask(msgs, schema, SUPERVISOR_PROMPT_VERSION, entry,
                                 lambda: {'next': rules()})
            nxt = choice['next']
            if nxt in visited:
                entry['repeat'], nxt = nxt, 'writer'          # each member works once
        else:
            nxt, entry['by'] = rules(), 'rules'
        entry['action'] = nxt
        return {'plan_log': s['plan_log'] + [entry],
                'latency_s': s['latency_s'] + entry['latency_s']}

    def investigator_prepare(s: OpsState) -> Dict:
        schema = investigator_schema(s['facts'], s['observations'])
        return {'schema': schema,
                'messages': investigator_messages(s['facts'], s['request'], s['observations'],
                                                  s.get('history') or [], schema)}

    # ---- shared guard: write -> check -> repair (once) -> fallback
    def llm_write(s: OpsState) -> Dict:
        if writer is None:
            return {'llm_error': 'no_writer'}
        version = writer.prompt_version
        writer.prompt_version = versions.get(s['agent'], version)   # separate cache keys
        try:
            obj, latency, cached = writer.ask(s['messages'], s['schema'])
        except LLMError as e:
            return {'llm_error': e.kind}
        finally:
            writer.prompt_version = version
        return {'draft': obj, 'latency_s': s['latency_s'] + latency,
                'attempts': s['attempts'] + [{'draft': obj, 'latency_s': round(latency, 3),
                                              'cached': cached}]}

    def _extra(s):
        return {o['id']: o['text'] for o in s.get('observations') or []}

    def check(s: OpsState) -> Dict:
        if s['agent'] == 'reporter':
            problems = check_report(s['draft'], s['facts'])
        else:
            problems = check_answer(s['draft'], s['facts'], _extra(s))
        attempts = [dict(a) for a in s['attempts']]
        attempts[-1]['problems'] = problems
        return {'problems': problems, 'attempts': attempts}

    def repair(s: OpsState) -> Dict:
        return {'messages': s['messages'] + [
            {'role': 'assistant', 'content': json.dumps(s['draft'])},
            {'role': 'user', 'content': REPAIR_PROMPT.replace(
                '{problems}', '\n'.join(f'- {p}' for p in s['problems']))}]}

    def fallback(s: OpsState) -> Dict:
        no_llm = s.get('llm_error') == 'no_writer'
        if s['agent'] == 'reporter':
            out = template_report(s['facts'])
            return {'output': out, 'problems': check_report(out, s['facts']),
                    'source': 'template' if no_llm else 'template_fallback'}
        if s['agent'] == 'investigator' and s['observations']:
            out = tools_answer(s['observations'])
            return {'output': out, 'problems': check_answer(out, s['facts'], _extra(s)),
                    'source': 'tools_only' if no_llm else 'tools_fallback'}
        return {'output': {'evidence': [], 'answer': CANNOT}, 'problems': [],
                'source': 'template' if no_llm else 'template_fallback'}

    def finish(s: OpsState) -> Dict:
        out = {'latency_s': round(s['latency_s'], 3)}
        if not s.get('source'):
            out.update(output=s['draft'],
                       source='llm' if len(s['attempts']) == 1 else 'llm_repaired')
        if s['agent'] == 'investigator':
            answer = (out.get('output') or s['output'])['answer']
            out['history'] = [{'q': s['request'], 'a': answer}]
        return out

    # ---- conditional edges: plain functions of the state
    def after_router(s: OpsState) -> str:
        return s['agent']

    def after_plan(s: OpsState) -> str:
        a = s['plan']['action']
        return 'answer' if a == 'answer' else 'recall' if a == MEMORY_TOOL else 'tools'

    def after_write(s: OpsState) -> str:
        return 'fallback' if s.get('llm_error') else 'check'

    def after_check(s: OpsState) -> str:
        if not s['problems']:
            return 'finish'
        return 'repair' if len(s['attempts']) <= max_repairs else 'fallback'

    g = StateGraph(OpsState)
    for name, fn in [('router', router), ('reporter_prepare', reporter_prepare),
                     ('analyst_prepare', analyst_prepare),
                     ('investigator_prepare', investigator_prepare),
                     ('llm_write', llm_write), ('check', check), ('repair', repair),
                     ('fallback', fallback), ('finish', finish)]:
        g.add_node(name, fn)
    g.add_edge(START, 'router')
    first = 'supervisor' if team else 'plan'
    g.add_conditional_edges('router', after_router,
                            {'reporter': 'reporter_prepare', 'analyst': 'analyst_prepare',
                             'investigator': first})
    if team:
        g.add_node('supervisor', supervisor)
        g.add_node('trace_analyst', specialist('trace_analyst', list(TOOLS), max_steps,
                                               'tools', tools))
        if with_memory:
            g.add_node('historian', specialist('historian', [MEMORY_TOOL], 2, 'recall', recall))
        g.add_conditional_edges('supervisor', lambda s: s['plan_log'][-1]['action'],
                                {**{m: m for m in members}, 'writer': 'investigator_prepare'})
        for m in members:
            g.add_edge(m, 'supervisor')             # specialists report back to the supervisor
    else:
        g.add_node('plan', plan)
        g.add_node('tools', tools)
        g.add_node('recall', recall)
        g.add_conditional_edges('plan', after_plan, {'tools': 'tools', 'recall': 'recall',
                                                     'answer': 'investigator_prepare'})
        g.add_edge('tools', 'plan')                 # the agent loop: act, observe, plan again
        g.add_edge('recall', 'plan')
    for prep in ('reporter_prepare', 'analyst_prepare', 'investigator_prepare'):
        g.add_edge(prep, 'llm_write')
    g.add_conditional_edges('llm_write', after_write, {'check': 'check', 'fallback': 'fallback'})
    g.add_conditional_edges('check', after_check,
                            {'finish': 'finish', 'repair': 'repair', 'fallback': 'fallback'})
    g.add_edge('repair', 'llm_write')
    g.add_edge('fallback', 'finish')
    g.add_edge('finish', END)
    return g.compile(checkpointer=checkpointer)


def run_graph(graph, facts: Dict, request: str, thread_id: Optional[str] = None) -> Dict:
    """One request through the graph. Returns the same shape as agent.write_report plus 'kind'.

    thread_id: with a checkpointer, requests with the same id share one conversation (history).
    """
    config = {'configurable': {'thread_id': thread_id}} if thread_id else None
    s = graph.invoke({'facts': facts, 'request': request}, config)
    kind = 'report' if s['agent'] == 'reporter' else 'answer'
    return {'kind': kind, 'agent': s['agent'], 'request': request, 'source': s['source'],
            'output': s['output'], 'problems': s['problems'], 'attempts': s['attempts'],
            'llm_error': s.get('llm_error'), 'latency_s': s['latency_s'],
            'observations': s.get('observations') or [], 'plan_log': s.get('plan_log') or [],
            'llm_calls': len(s['attempts']) + sum(1 for p in s.get('plan_log') or []
                                                  if p['by'] == 'llm')}


# ------------------------------------------------------------------ the 10 checked questions
def _last(facts, kind, route=None):
    hits = [e for e in facts['events'].values() if e['event'] == kind
            and (route is None or e['route_id'] == route)]
    return hits[-1]['raw'] if hits else None


def _first(facts, kind):
    hits = [e for e in facts['events'].values() if e['event'] == kind]
    return hits[0]['raw'] if hits else None


def _lost_reports(facts):
    got = {e['raw']['report_id'] for e in facts['events'].values()
           if e['event'] == 'report_received'}
    return [e['raw']['report_id'] for e in facts['events'].values()
            if e['event'] == 'capture' and e['raw']['report_id'] not in got]


def _key_first_route(f):
    e = _first(f, 'route_chosen')
    return [e['route_id']] if e else None


def _key_latest(route):
    def key(f):
        e = _last(f, 'report_received', route)
        return [e['report_id']] if e else None
    return key


def _key_drone_label(f):
    ids = [lab['evidence'] for lab in f['labels'].values() if lab['by'] == 'drone']
    return ids or None


# (question, key): key(facts) -> strings the answer must contain, computed from the TRACE (never
# ground truth); None = no automatic key, judged by the checker and by reading.
QUESTIONS = [
    ('Which road did the rover drive first, and why?', _key_first_route),
    ('Did the rover ask the drone for evidence at junction J? Why or why not?', None),
    ('If the rover asked the drone, did the reply arrive before the rover decided?', None),
    ('Which drone reports never reached the rover?',
     lambda f: _lost_reports(f) or None),
    ('What was the most recent drone report about route_a that the rover received?',
     _key_latest('route_a')),
    ('What was the most recent drone report about route_b that the rover received?',
     _key_latest('route_b')),
    ('Was any road confirmed by a drone report only? Which report?', _key_drone_label),
    ('Which roads are unresolved, and what would resolve them?', None),
    ('When did the rover reach the pump station P?', None),
    ('Did any drone report disagree with what the rover found by driving?', None),
]


def key_hit(answer: str, key) -> Optional[bool]:
    return None if key is None else all(k in answer for k in key)
