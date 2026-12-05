r"""Operator agents as a LangGraph graph (M5 step 2).

Two LLM agents behind one router, each guarded by a checker:

    START -> router --'report'----> reporter_prepare --+
                    \--question---> analyst_prepare ---+--> llm_write --ok--> check --pass--> finish -> END
                                                       ^        |error          |problems
                                                       |        v               v
                                                       +---- repair <--(1st time)--+
                                                               fallback <--(after repair, or error)
                                                                  |
                                                                finish -> END

- reporter: the operator report of agent.py (rules label, LLM explains, ADR-0009), checked by
  YOUR check_report.
- analyst: answers one operator question about the run, citing events, checked by check_answer
  below (cited ids exist, every number is in a cited event or the mission line).
- router: plain code, not an LLM. Route by code whenever the choice is known; an LLM router adds
  latency and a new way to fail for no gain here.

Why a graph and not the while-loop in agent.write_report? Same behaviour, but the control flow is
data: you can print it (draw_mermaid), test each node alone, add an agent as one node + one edge,
and later (M8) add memory/checkpointing that LangGraph provides per node.
"""
import json
from typing import Dict, List, Optional, TypedDict

from cai_rover.llm_arm import LLMError

from cai_operator.agent import REPAIR_PROMPT, build_messages, template_report
from cai_operator.facts import numbers_in
from cai_operator.report_schema import build_schema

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


def check_answer(ans: Dict, facts: Dict) -> List[str]:
    """Checker for the analyst. Same idea as your R3/R5, for one free answer."""
    problems, ev = [], facts['events']
    cited = [i for i in ans['evidence'] if i in ev]
    for i in ans['evidence']:
        if i not in ev:
            problems.append(f'A1 answer: cites {i}, which does not exist')
    if ans['answer'].strip() != CANNOT and not cited:
        problems.append('A2 answer: makes a claim but cites no event')
    have = {float(n) for t in [facts['mission']['text']] + [ev[i]['text'] for i in cited]
            for n in numbers_in(t)}
    for n in numbers_in(ans['answer']):
        if float(n) not in have:
            problems.append(f'A3 answer: number {n} is not in the cited events')
    return problems


class OpsState(TypedDict, total=False):
    facts: Dict
    request: str            # 'report', or a question in plain words
    agent: str              # 'reporter' | 'analyst'
    schema: Dict
    messages: List[Dict]
    draft: Dict
    problems: List[str]
    attempts: List[Dict]
    llm_error: Optional[str]
    latency_s: float
    source: str             # llm | llm_repaired | template | template_fallback
    output: Dict            # the report or {'evidence', 'answer'} shown to the operator


def build_graph(writer, check_report, max_repairs: int = 1):
    """writer: agent.ReportWriter (or None = template/CANNOT only); check_report: YOUR checker."""
    from langgraph.graph import END, START, StateGraph

    def router(s: OpsState) -> Dict:
        return {'agent': 'reporter' if s['request'] == 'report' else 'analyst',
                'attempts': [], 'llm_error': None, 'latency_s': 0.0, 'problems': []}

    def reporter_prepare(s: OpsState) -> Dict:
        schema = build_schema(s['facts'])
        return {'schema': schema, 'messages': build_messages(s['facts'], schema)}

    def analyst_prepare(s: OpsState) -> Dict:
        schema = answer_schema(s['facts'])
        return {'schema': schema,
                'messages': analyst_messages(s['facts'], s['request'], schema)}

    def llm_write(s: OpsState) -> Dict:
        if writer is None:
            return {'llm_error': 'no_writer'}
        version = writer.prompt_version
        if s['agent'] == 'analyst':
            writer.prompt_version = ANALYST_PROMPT_VERSION   # separate cache keys
        try:
            obj, latency, cached = writer.ask(s['messages'], s['schema'])
        except LLMError as e:
            return {'llm_error': e.kind}
        finally:
            writer.prompt_version = version
        return {'draft': obj, 'latency_s': s['latency_s'] + latency,
                'attempts': s['attempts'] + [{'draft': obj, 'latency_s': round(latency, 3),
                                              'cached': cached}]}

    def check(s: OpsState) -> Dict:
        fn = check_report if s['agent'] == 'reporter' else check_answer
        problems = fn(s['draft'], s['facts'])
        attempts = [dict(a) for a in s['attempts']]
        attempts[-1]['problems'] = problems
        return {'problems': problems, 'attempts': attempts}

    def repair(s: OpsState) -> Dict:
        return {'messages': s['messages'] + [
            {'role': 'assistant', 'content': json.dumps(s['draft'])},
            {'role': 'user', 'content': REPAIR_PROMPT.replace(
                '{problems}', '\n'.join(f'- {p}' for p in s['problems']))}]}

    def fallback(s: OpsState) -> Dict:
        if s['agent'] == 'reporter':
            out = template_report(s['facts'])
            problems = check_report(out, s['facts'])
        else:
            out, problems = {'evidence': [], 'answer': CANNOT}, []
        src = 'template' if s.get('llm_error') == 'no_writer' else 'template_fallback'
        return {'output': out, 'problems': problems, 'source': src}

    def finish(s: OpsState) -> Dict:
        if s.get('source'):
            return {'latency_s': round(s['latency_s'], 3)}
        return {'output': s['draft'], 'latency_s': round(s['latency_s'], 3),
                'source': 'llm' if len(s['attempts']) == 1 else 'llm_repaired'}

    def after_write(s: OpsState) -> str:
        return 'fallback' if s.get('llm_error') else 'check'

    def after_check(s: OpsState) -> str:
        if not s['problems']:
            return 'finish'
        return 'repair' if len(s['attempts']) <= max_repairs else 'fallback'

    g = StateGraph(OpsState)
    for name, fn in [('router', router), ('reporter_prepare', reporter_prepare),
                     ('analyst_prepare', analyst_prepare), ('llm_write', llm_write),
                     ('check', check), ('repair', repair), ('fallback', fallback),
                     ('finish', finish)]:
        g.add_node(name, fn)
    g.add_edge(START, 'router')
    g.add_conditional_edges('router', lambda s: s['agent'],
                            {'reporter': 'reporter_prepare', 'analyst': 'analyst_prepare'})
    g.add_edge('reporter_prepare', 'llm_write')
    g.add_edge('analyst_prepare', 'llm_write')
    g.add_conditional_edges('llm_write', after_write, {'check': 'check', 'fallback': 'fallback'})
    g.add_conditional_edges('check', after_check,
                            {'finish': 'finish', 'repair': 'repair', 'fallback': 'fallback'})
    g.add_edge('repair', 'llm_write')
    g.add_edge('fallback', 'finish')
    g.add_edge('finish', END)
    return g.compile()


def run_graph(graph, facts: Dict, request: str) -> Dict:
    """One request through the graph. Returns the same shape as agent.write_report plus 'kind'."""
    s = graph.invoke({'facts': facts, 'request': request})
    return {'kind': 'report' if s['agent'] == 'reporter' else 'answer',
            'request': request, 'source': s['source'], 'output': s['output'],
            'problems': s['problems'], 'attempts': s['attempts'],
            'llm_error': s.get('llm_error'), 'latency_s': s['latency_s']}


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
