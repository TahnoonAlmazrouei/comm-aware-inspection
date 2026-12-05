"""Tools of the operator agent: turn one finished run into numbered, citable facts (M5).

Input: one run JSON as run_experiments.py writes it (traces/<variant>/<method>/<link>/seed_N.json).
It holds what each robot logged (trace), the rover's final report and link counters. It does NOT
hold the true debris layout; this module never computes it either (mission.md rule).

Every trace event gets an id e0, e1, ... and ONE line of plain text. The LLM sees only these lines,
the checker only accepts numbers that appear in them, and the report cites them. One text, three
users: that is what makes a citation checkable.
"""
import json
import re
from typing import Dict, List

from cai_rover.evidence_store import OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN, OBS_UNKNOWN

ROUTES = ('route_a', 'route_b')
OBS_NAME = {OBS_UNKNOWN: 'unknown', OBS_CLEAR: 'clear', OBS_BLOCKED: 'blocked',
            OBS_UNCERTAIN: 'uncertain'}
CONFIRM_CONFIDENCE = 0.9   # RoverConfig.confirm_confidence: drone-only evidence counts from here

# Ids contain digits that are not measurements: drone_1/5, rover_1/1, e12, route names.
_ID = re.compile(r'\b[A-Za-z]+_\d+/\d+\b|\b[A-Za-z]+_\d+\b|\be\d+\b')
_NUM = re.compile(r'-?\d+(?:\.\d+)?')


def numbers_in(text: str) -> List[str]:
    """Numbers written in `text`, as strings, ignoring the digits inside ids.

    numbers_in('rover_1 received drone_1/5 at t=67.73: blocked, confidence 0.9 (e12)')
    -> ['67.73', '0.9']
    """
    return _NUM.findall(_ID.sub(' ', text))


def _f(x, nd=2) -> str:
    """Short number: 67.730 -> 67.73, 5.0 -> 5."""
    return f'{round(float(x), nd):g}'


def describe_event(e: Dict) -> str:
    """One plain line per trace event. Unknown events fall back to compact JSON."""
    k, who, t = e['event'], e['who'], _f(e['t'])
    if k == 'capture':
        s = (f'{who} captured {e["report_id"]} over {e["route_id"]} at t={t}: sees '
             f'{OBS_NAME.get(e["observation"], "unknown")}, confidence {_f(e["confidence"], 3)}')
        return s + (f' (focused look answering {e["answers"]})' if e.get('answers') else '')
    if k == 'report_received':
        s = (f'{who} received {e["report_id"]} about {e["route_id"]} at t={t}: '
             f'{OBS_NAME.get(e["observation"], "unknown")}, confidence {_f(e["confidence"], 3)}, '
             f'captured t={_f(e["capture_time_s"])}, store outcome {e["outcome"]}')
        if e.get('request_id'):
            s += f', reply to {e["request_id"]}'
        return s + (', arrived after the reply deadline' if e.get('late') else '')
    if k == 'junction':
        x = e['inputs']
        return (f'{who} at junction J at t={t}, method {e["method"]}: candidate {x["route_id"]} '
                f'with belief clear {_f(x["p_clear"])}, other road {_f(x["p_clear_other"])}; '
                f'asks the drone: {"yes" if e["request"] else "no"} ({e["why"]})')
    if k == 'request_sent':
        return (f'{who} sent request {e["request_id"]} about {e["route_id"]} at t={t}, '
                f'waits for a reply until t={_f(e["deadline_s"])}')
    if k == 'reply_timeout':
        return f'{who}: no reply to {e["request_id"]} by t={t}, decides without it'
    if k == 'route_chosen':
        b = e.get('beliefs', {})
        return (f'{who} chose to drive {e["route_id"]} at t={t} ({e["trigger"]}; '
                f'{e["move"]} the candidate {e["candidate"]}; belief clear route_a '
                f'{_f(b.get("route_a", 0.5))}, route_b {_f(b.get("route_b", 0.5))})')
    if k == 'rover_confirmed':
        return f'{who} confirmed {e["route_id"]} {e["status"]} by driving it, at t={t}'
    if k == 'inspect_from_p':
        return f'{who} at pump station P at t={t}, drives back along {e["route_id"]} to inspect it'
    if k == 'back_at_junction':
        return f'{who} back at junction J at t={t}, next tries {e["next_route"]}'
    rest = {a: b for a, b in e.items() if a not in ('t', 'who', 'event')}
    return f'{who} {k} at t={t}: {json.dumps(rest, sort_keys=True)}'


def event_route(e: Dict) -> str:
    """Which road an event is about, or 'mission' if none."""
    if e['event'] == 'junction':
        return e['inputs']['route_id']
    if e['event'] == 'back_at_junction':
        return e['next_route']
    return e.get('route_id') if e.get('route_id') in ROUTES else 'mission'


def mission_text(run: Dict) -> str:
    st = run.get('link_stats', {})

    def link(name):
        s = st.get(name, {})
        return f'{s.get("messages_sent", 0)} sent, {s.get("deliveries", 0)} delivered'
    total = sum(s.get('bytes_on_link', 0) for s in st.values())
    return (f'Mission with link profile {run["link"]}, rover method {run["method"]}: deadline '
            f't={_f(run["deadline_s"])}, mission ended t={_f(run["mission_time_s"])}, rover '
            f'{"reached" if run["reached_p"] else "did not reach"} pump station P. Radio: '
            f'drone reports {link("report")}; evidence requests {link("request")}; replies '
            f'{link("reply")}; {total} bytes on the link in total.')


def build_facts(run: Dict) -> Dict:
    """Everything the agent may know about one run.

    events:       {'e0': {'t', 'who', 'event', 'route_id', 'text', 'raw'}, ...} in time order
    route_events: {'route_a': [ids], 'route_b': [ids], 'mission': [ids]}
    labels:       the rover's final report (decided by rules, ADR-0009 option A)
    mission:      {'text', 'link', 'method', 'deadline_s', ...}
    """
    events, by_route = {}, {r: [] for r in ROUTES + ('mission',)}
    for e in run['trace']:
        if e['event'] == 'final_report':      # the label itself is not evidence for the label
            continue
        eid = f'e{len(events)}'
        r = event_route(e)
        events[eid] = {'t': e['t'], 'who': e['who'], 'event': e['event'], 'route_id': r,
                       'text': describe_event(e), 'raw': e}
        by_route[r].append(eid)
    return {
        'run_label': run.get('label', ''),
        'mission': {'text': mission_text(run), 'link': run['link'], 'method': run['method'],
                    'deadline_s': run['deadline_s'], 'mission_time_s': run['mission_time_s'],
                    'reached_p': run['reached_p'], 'variant': run.get('variant', '')},
        'routes': list(ROUTES),
        'events': events,
        'route_events': by_route,
        'labels': {r: dict(run['final_report'][r]) for r in ROUTES},
    }


def load_run(path: str) -> Dict:
    with open(path) as f:
        return json.load(f)
