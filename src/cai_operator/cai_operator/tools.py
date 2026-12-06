"""Tools of the M6 investigator agent: small, exact questions answered by code over one run's facts.

Why tools? In M5 the analyst saw every event but had to do the counting, set differences and
look-ups itself. It got 35 of 54 keyed answers right and said "The trace does not say" 24 times.
A tool does that arithmetic in code and returns one citable result. The LLM only chooses
which tool to call and words the answer.

Every tool:
  - reads `facts` only (facts.build_facts: the trace, never ground truth);
  - returns {'text': one line with every number it states, 'cites': [event ids], 'answer': a
    plain sentence that could be shown to the operator as is (the no-LLM baseline)};
  - is pure and deterministic, so it is unit-tested like any function.

The registry TOOLS is what the planner LLM sees: name, one-line description, which arguments.
"""
from typing import Dict, List, Optional

from cai_operator.facts import OBS_NAME, ROUTES, _f

ANY = 'any'


def _ev(facts, kind=None, route=None) -> List[str]:
    """Event ids in time order, filtered by event kind and road."""
    return [i for i, e in facts['events'].items()
            if (kind is None or e['event'] == kind)
            and (route in (None, ANY) or e['route_id'] == route)]


def _raw(facts, i):
    return facts['events'][i]['raw']


def _result(text: str, cites: List[str], answer: Optional[str] = None) -> Dict:
    return {'text': text, 'cites': cites, 'answer': answer or text}


def _routes(route):
    return list(ROUTES) if route in (None, ANY) else [route]


def requests(facts) -> List[Dict]:
    """Every evidence request with its reply (if any) and whether the reply was in time."""
    out = []
    for i in _ev(facts, 'request_sent'):
        req = _raw(facts, i)
        rid = req['request_id']
        replies = [j for j in _ev(facts, 'report_received') if _raw(facts, j).get('request_id') == rid]
        timeouts = [j for j in _ev(facts, 'reply_timeout') if _raw(facts, j)['request_id'] == rid]
        in_time = [j for j in replies if _raw(facts, j)['t'] <= req['deadline_s']]
        out.append({'id': i, 'request_id': rid, 'route_id': req['route_id'], 'replies': replies,
                    'in_time': bool(in_time), 'timeouts': timeouts,
                    'deadline_s': req['deadline_s'], 't': req['t']})
    return out


def lost_report_ids(facts) -> List[str]:
    got = {_raw(facts, j)['report_id'] for j in _ev(facts, 'report_received')}
    return [i for i in _ev(facts, 'capture') if _raw(facts, i)['report_id'] not in got]


def disagreements(facts) -> List[Dict]:
    """Received drone reports (clear/blocked) that contradict what the rover found by driving."""
    out = []
    for c in _ev(facts, 'rover_confirmed'):
        found = _raw(facts, c)
        for j in _ev(facts, 'report_received', found['route_id']):
            r = _raw(facts, j)
            said = OBS_NAME.get(r['observation'])
            if said in ('clear', 'blocked') and said != found['status']:
                out.append({'report': j, 'rover': c, 'route_id': found['route_id'],
                            'said': said, 'found': found['status']})
    return out


# ------------------------------------------------------------------ tools
def road_status(facts, route_id=ANY, **_) -> Dict:
    parts, cites = [], []
    for r in _routes(route_id):
        lab = facts['labels'][r]
        if lab['label'] == 'unresolved':
            parts.append(f'{r} is unresolved (no rover inspection and no confident, fresh drone '
                         f'report by the deadline)')
            continue
        if lab['by'] == 'rover':
            hits = _ev(facts, 'rover_confirmed', r)
            parts.append(f'{r} is {lab["label"]}, confirmed by the rover driving it')
        else:
            hits = [j for j in _ev(facts, 'report_received', r)
                    if _raw(facts, j)['report_id'] == lab.get('evidence')]
            parts.append(f'{r} is {lab["label"]}, confirmed by drone report {lab.get("evidence")} '
                         f'alone (the rover did not drive it)')
        cites += hits[-1:]
    text = 'Final status: ' + '; '.join(parts) + '.'
    return _result(text, cites)


def junction_decision(facts, **_) -> Dict:
    js = _ev(facts, 'junction')
    if not js:
        return _result('The rover never logged a decision at junction J.', [])
    i = js[0]
    e = _raw(facts, i)
    x = e['inputs']
    ch = _ev(facts, 'route_chosen')
    text = (f'At junction J at t={_f(e["t"])} the rover (method {e["method"]}) looked at candidate '
            f'{x["route_id"]} with belief clear {_f(x["p_clear"])} (other road '
            f'{_f(x["p_clear_other"])}) and {"asked" if e["request"] else "did not ask"} the drone '
            f'for evidence because {e["why"]}.')
    cites = [i]
    if ch:
        c = _raw(facts, ch[0])
        text += f' It then chose to drive {c["route_id"]} at t={_f(c["t"])}.'
        cites.append(ch[0])
    return _result(text, cites)


def evidence_request(facts, **_) -> Dict:
    reqs = requests(facts)
    if not reqs:
        js = _ev(facts, 'junction')[:1]
        return _result('No: the rover sent no evidence request to the drone in this mission.', js)
    parts, cites = [], []
    for q in reqs:
        cites.append(q['id'])
        if q['in_time']:
            j = [r for r in q['replies'] if _raw(facts, r)['t'] <= q['deadline_s']][0]
            parts.append(f'request {q["request_id"]} about {q["route_id"]} sent at t={_f(q["t"])} '
                         f'was answered in time by {_raw(facts, j)["report_id"]} at '
                         f't={_f(_raw(facts, j)["t"])} (deadline t={_f(q["deadline_s"])})')
            cites.append(j)
        else:
            parts.append(f'request {q["request_id"]} about {q["route_id"]} sent at t={_f(q["t"])} '
                         f'got no reply by its deadline t={_f(q["deadline_s"])}')
            cites += q['timeouts'][:1]
    yes = 'Yes' if any(q['in_time'] for q in reqs) else 'No reply arrived in time'
    text = f'The rover asked the drone {len(reqs)} time(s): ' + '; '.join(parts) + '.'
    return _result(text, cites, f'{yes}. ' + text)


def drone_reports(facts, route_id=ANY, **_) -> Dict:
    parts, cites = [], []
    for r in _routes(route_id):
        got = _ev(facts, 'report_received', r)
        if not got:
            parts.append(f'{r}: the rover received no drone report')
            continue
        last = _raw(facts, got[-1])
        parts.append(f'{r}: the rover received {len(got)} report event(s); the most recent was '
                     f'{last["report_id"]} at t={_f(last["t"])} saying '
                     f'{OBS_NAME.get(last["observation"], "unknown")} with confidence '
                     f'{_f(last["confidence"], 3)}')
        cites.append(got[-1])
    total = len(_ev(facts, 'report_received'))
    text = (f'The rover received {total} drone report event(s) in total. ' + '; '.join(parts) + '.')
    return _result(text, cites)


def lost_reports(facts, **_) -> Dict:
    lost = lost_report_ids(facts)
    if not lost:
        caps = len(_ev(facts, 'capture'))
        return _result(f'No report was lost: all {caps} drone reports that were captured reached '
                       f'the rover.', [])
    names = [f'{_raw(facts, i)["report_id"]} ({_raw(facts, i)["route_id"]}, captured '
             f't={_f(_raw(facts, i)["t"])})' for i in lost]
    return _result(f'Yes: {len(lost)} drone report(s) never reached the rover: '
                   + ', '.join(names) + '.', lost)


def rover_drives(facts, **_) -> Dict:
    conf = _ev(facts, 'rover_confirmed')
    m = facts['mission']
    if conf:
        parts = [f'{_raw(facts, i)["route_id"]} {_raw(facts, i)["status"]} at t={_f(_raw(facts, i)["t"])}'
                 for i in conf]
        text = 'The rover confirmed by driving: ' + ', '.join(parts) + '.'
    else:
        text = 'The rover confirmed no road by driving.'
    p = _ev(facts, 'inspect_from_p')
    if m['reached_p']:
        text += ' It reached pump station P' + (
            f' (at P at t={_f(_raw(facts, p[0])["t"])})' if p else '') + '.'
    else:
        text += ' It did not reach pump station P.'
    text += f' The mission ended at t={_f(m["mission_time_s"])}, deadline t={_f(m["deadline_s"])}.'
    return _result(text, conf + p[:1])


def report_disagreements(facts, **_) -> Dict:
    d = disagreements(facts)
    if not d:
        return _result('No: no drone report the rover received contradicts what the rover found '
                       'by driving.', _ev(facts, 'rover_confirmed'))
    parts = [f'{_raw(facts, x["report"])["report_id"]} said {x["route_id"]} {x["said"]} but the '
             f'rover found it {x["found"]}' for x in d]
    cites = sorted({c for x in d for c in (x['report'], x['rover'])}, key=lambda i: int(i[1:]))
    return _result('Yes: ' + '; '.join(parts) + '.', cites)


def link_stats(facts, **_) -> Dict:
    return _result('Radio link: ' + facts['mission']['text'].split('Radio: ', 1)[-1], [])


# name -> (function, description for the planner, uses route_id?)
TOOLS: Dict[str, Dict] = {
    'road_status': {'fn': road_status, 'route': True,
                    'desc': 'final status of a road (clear/blocked/unresolved) and who decided it'},
    'junction_decision': {'fn': junction_decision, 'route': False,
                          'desc': 'what the rover believed at junction J, whether it asked the '
                                  'drone and why, which road it chose'},
    'evidence_request': {'fn': evidence_request, 'route': False,
                         'desc': 'evidence requests the rover sent and whether each reply '
                                 'arrived before its deadline'},
    'drone_reports': {'fn': drone_reports, 'route': True,
                      'desc': 'drone reports the rover received: count, most recent id, '
                              'observation and confidence'},
    'lost_reports': {'fn': lost_reports, 'route': False,
                     'desc': 'drone reports captured but never received by the rover'},
    'rover_drives': {'fn': rover_drives, 'route': False,
                     'desc': 'roads the rover confirmed by driving, when, whether it reached '
                             'pump station P, mission end time'},
    'report_disagreements': {'fn': report_disagreements, 'route': False,
                             'desc': 'drone reports that contradict what the rover found by driving'},
    'link_stats': {'fn': link_stats, 'route': False,
                   'desc': 'radio messages sent and delivered, bytes on the link'},
}
MEMORY_TOOL = 'past_missions'
MEMORY_DESC = ('search the memory of past missions (other seeds) for missions that match, '
               'and say what happened in them')


def call_tool(name: str, facts: Dict, route_id: str = ANY) -> Dict:
    t = TOOLS[name]
    return t['fn'](facts, route_id=route_id if t['route'] else ANY)


def tool_menu(with_memory: bool, actions=None) -> str:
    """The tools the planner may call, one per line. actions: limit to these names."""
    lines = [f'- {n}{"(route_id)" if t["route"] else ""}: {t["desc"]}' for n, t in TOOLS.items()
             if actions is None or n in actions]
    if with_memory and (actions is None or MEMORY_TOOL in actions):
        lines.append(f'- {MEMORY_TOOL}(scope, match): {MEMORY_DESC}')
    return '\n'.join(lines)


