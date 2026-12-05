"""The checker (M5): decides whether an operator report may be shown.

Spec: docs/lessons/m5-checker-spec.md. Tests: test/test_report_check.py.
Plain Python, no ROS, no network, no LLM. agent.py and graph.py import check_report only.

check_report(report, facts) -> list of problems; an EMPTY list means the report passes.
Each problem is one string '<rule> <where>: <what>', e.g.
    'R3 route_a: cites e40, which is not an event about route_a'

Rules: R1 roads, R2 status, R3 citations exist and are about the road, R4 a cited event supports
clear/blocked, R5 numbers in a road's why are in its cited events (or the mission line), R6
numbers in the summary are in the mission line or any event.

Design answers (spec questions):
- A citation that fails R3 does NOT count towards R4: a wrong citation must never "support" a label.
- R5 allows numbers from the mission line: the deadline is useful context in a why.
- What it does NOT catch: meaning. "The rover skipped the drone because the link was down"
  passes R1-R6 on a good-link run that cites the junction event, though the trace says the
  rule found the request not worth it. Numbers and ids are checked; reasons are not.
"""
from typing import Dict, List

from cai_rover.evidence_store import OBS_BLOCKED, OBS_CLEAR

from cai_operator.facts import CONFIRM_CONFIDENCE, numbers_in

WANTED_OBS = {'clear': OBS_CLEAR, 'blocked': OBS_BLOCKED}


def supports(event: Dict, status: str) -> bool:
    """R4: does this ONE event show that the road is `status`?"""
    raw = event['raw']
    if event['event'] == 'rover_confirmed':            # the rover drove it and saw it
        return raw['status'] == status
    if event['event'] == 'report_received':            # the rover got a confident drone report
        return (raw['outcome'] == 'stored'
                and raw['observation'] == WANTED_OBS[status]
                and raw['confidence'] >= CONFIRM_CONFIDENCE)
    return False                                       # captures, decisions, ... never support


def ungrounded(text: str, sources: List[str]) -> List[str]:
    """R5/R6: numbers in `text` that appear in none of `sources` (compared by value)."""
    allowed = {float(n) for s in sources for n in numbers_in(s)}
    return [n for n in numbers_in(text) if float(n) not in allowed]


def check_report(report: Dict, facts: Dict) -> List[str]:
    problems: List[str] = []
    routes = report.get('routes', {})
    events = facts['events']
    mission = facts['mission']['text']

    # R1: exactly the roads of this mission
    for r in facts['routes']:
        if r not in routes:
            problems.append(f'R1 {r}: missing from the report')
    for r in routes:
        if r not in facts['routes']:
            problems.append(f'R1 {r}: not a road of this mission')

    for r in facts['routes']:
        if r not in routes:
            continue
        entry = routes[r]
        status = entry['status']

        # R2: the status is the rules' label, never the LLM's opinion
        label = facts['labels'][r]['label']
        if status != label:
            problems.append(f'R2 {r}: status {status}, but the rules decided {label}')

        # R3: every citation exists and is about this road
        valid = []
        for eid in entry['evidence']:
            if eid not in events:
                problems.append(f'R3 {r}: cites {eid}, which does not exist')
            elif events[eid]['route_id'] != r:
                problems.append(f'R3 {r}: cites {eid}, which is not an event about {r}')
            else:
                valid.append(eid)

        # R4: clear/blocked needs at least one valid citation that supports it
        if status in WANTED_OBS and not any(supports(events[e], status) for e in valid):
            problems.append(f'R4 {r}: {status}, but no cited event supports it '
                            f'(needs rover_confirmed or a received report >= {CONFIRM_CONFIDENCE})')

        # R5: numbers in why come from the cited events or the mission line
        for n in ungrounded(entry['why'], [events[e]['text'] for e in valid] + [mission]):
            problems.append(f'R5 {r}: number {n} in why is not in the cited events')

    # R6: numbers in the summary come from the mission line or any event
    for n in ungrounded(report.get('summary', ''), [mission] + [e['text'] for e in events.values()]):
        problems.append(f'R6 summary: number {n} is not in the facts')

    return problems
