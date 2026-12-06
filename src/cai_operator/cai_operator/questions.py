"""The 25 operator questions of the M6 eval, each with an answer key read off the TRACE (M6).

Keys never use ground truth, and they are written apart from tools.py on purpose (a key that called
the tool would only test that the tool agrees with itself). Kinds of key:

  ('all', [tokens])    the answer must contain every token (ids, numbers, road names)
  ('any', [tokens])    the answer must contain at least one (for "none" style answers)
  ('yesno', bool)      the answer must start with "Yes" or "No" accordingly
  ('memory', pred)     the answer must cite at least one past mission m*, and every cited one
                       must satisfy pred(meta) (pred reads memory metadata, also from traces)
  None                 no key for this run (for example, nothing satisfies a memory question)

21 questions are about this mission (Q1-Q21, the first 10 are the M5 questions, now with keys for
all of them), 4 need the memory of past missions (Q22-Q25).
"""
import re
from typing import Dict, List, Optional

from cai_operator.facts import OBS_NAME, ROUTES, _f, numbers_in

_BYTES = re.compile(r'(\d+) bytes on the link')  # from the mission line (link counters)
NONE_WORDS = ['none', 'None', 'no road', 'No road', 'neither', 'Neither', 'all ', 'All ']


def _ev(f, kind, route=None):
    return [e['raw'] for e in f['events'].values() if e['event'] == kind
            and (route is None or e['route_id'] == route)]


def _asked(f):
    return bool(_ev(f, 'request_sent'))


def _reply_in_time(f):
    out = False
    for q in _ev(f, 'request_sent'):
        out |= any(r.get('request_id') == q['request_id'] and r['t'] <= q['deadline_s']
                   for r in _ev(f, 'report_received'))
    return out


def _lost(f):
    got = {r['report_id'] for r in _ev(f, 'report_received')}
    return [c['report_id'] for c in _ev(f, 'capture') if c['report_id'] not in got]


def _latest(f, route):
    r = _ev(f, 'report_received', route)
    return r[-1] if r else None


def _first(f, kind):
    r = _ev(f, kind)
    return r[0] if r else None


def _all_or_none(tokens):
    return ('all', tokens) if tokens else ('any', NONE_WORDS)


def _disagree(f):
    for c in _ev(f, 'rover_confirmed'):
        for r in _ev(f, 'report_received', c['route_id']):
            said = OBS_NAME.get(r['observation'])
            if said in ('clear', 'blocked') and said != c['status']:
                return True
    return False


def _status_key(route):
    def key(f, mem=None):
        lab = f['labels'][route]
        return ('all', [lab['label']] + ([lab['by']] if lab.get('by') else []))
    return key


def _memory_key(pred_of_run):
    """pred_of_run(f) -> pred(meta). No key if no past mission satisfies it."""
    def key(f, mem=None):
        pred = pred_of_run(f)
        if mem is None or not any(pred(d['meta']) for d in mem.docs):
            return None
        return ('memory', pred)
    return key


def _k(fn):
    """Wrap a key that does not need memory."""
    return lambda f, mem=None: fn(f)


QUESTIONS = [
    # ---- the 10 M5 questions, now all keyed
    ('Which road did the rover drive first, and why?',
     _k(lambda f: ('all', [_first(f, 'route_chosen')['route_id']]) if _first(f, 'route_chosen')
        else None)),
    ('Did the rover ask the drone for evidence at junction J? Why or why not?',
     _k(lambda f: ('yesno', _asked(f)))),
    ('If the rover asked the drone, did the reply arrive before the rover decided?',
     _k(lambda f: ('yesno', _reply_in_time(f)) if _asked(f) else ('yesno', False))),
    ('Which drone reports never reached the rover?', _k(lambda f: _all_or_none(_lost(f)))),
    ('What was the most recent drone report about route_a that the rover received?',
     _k(lambda f: ('all', [_latest(f, 'route_a')['report_id']]) if _latest(f, 'route_a')
        else ('any', NONE_WORDS))),
    ('What was the most recent drone report about route_b that the rover received?',
     _k(lambda f: ('all', [_latest(f, 'route_b')['report_id']]) if _latest(f, 'route_b')
        else ('any', NONE_WORDS))),
    ('Was any road confirmed by a drone report only?',
     _k(lambda f: ('yesno', any(f['labels'][r].get('by') == 'drone' for r in ROUTES)))),
    ('Which roads are unresolved?',
     _k(lambda f: _all_or_none([r for r in ROUTES if f['labels'][r]['label'] == 'unresolved']))),
    ('Did the rover reach pump station P?', _k(lambda f: ('yesno', f['mission']['reached_p']))),
    ('Did any drone report disagree with what the rover found by driving?',
     _k(lambda f: ('yesno', _disagree(f)))),
    # ---- 11 more about this mission
    ('Why did the rover decide as it did at junction J? Give the numbers it compared.',
     _k(lambda f: ('all', numbers_in(_first(f, 'junction')['why'])) if _first(f, 'junction')
        else None)),
    ('How sure was the rover that its candidate road was clear at junction J?',
     _k(lambda f: ('all', [_f(_first(f, 'junction')['inputs']['p_clear'])])
        if _first(f, 'junction') else None)),
    ('At what time did the rover decide at junction J?',
     _k(lambda f: ('all', [_f(_first(f, 'junction')['t'])]) if _first(f, 'junction') else None)),
    ('What was the confidence of the most recent route_b report the rover received?',
     _k(lambda f: ('all', [_f(_latest(f, 'route_b')['confidence'], 3)])
        if _latest(f, 'route_b') else None)),
    ('How many drone report messages did the rover receive in total?',
     _k(lambda f: ('all', [str(len(_ev(f, 'report_received')))]))),
    ('How many bytes went over the radio link in total?',
     _k(lambda f: ('all', _BYTES.findall(f['mission']['text'])))),
    ('What is the final status of route_a, and who decided it?', _status_key('route_a')),
    ('What is the final status of route_b, and who decided it?', _status_key('route_b')),
    ('Which roads did the rover confirm by driving them?',
     _k(lambda f: _all_or_none([c['route_id'] for c in _ev(f, 'rover_confirmed')]))),
    ('When did the mission end?', _k(lambda f: ('all', [_f(f['mission']['mission_time_s'])]))),
    ('Was any drone report lost on the radio link?', _k(lambda f: ('yesno', bool(_lost(f))))),
    # ---- 4 that need the memory of past missions
    ('Find a past mission on this link that ended with the same road statuses as this one. '
     'Which mission was it?',
     _memory_key(lambda f: (lambda m, link=f['mission']['link'], lab={
         r: f'{f["labels"][r]["label"]}/{f["labels"][r].get("by")}' for r in ROUTES}:
         m['link'] == link and m['labels'] == lab))),
    ('Find a past mission on this link where the rover asked the drone for evidence. '
     'Did the reply arrive in time?',
     _memory_key(lambda f: (lambda m, link=f['mission']['link']: m['link'] == link
                            and m['asked']))),
    ('Find a past mission on this link that ended with an unresolved road. Which road?',
     _memory_key(lambda f: (lambda m, link=f['mission']['link']: m['link'] == link
                            and bool(m['unresolved'])))),
    ('Find a past mission where drone reports were lost on the link. How many were lost?',
     _memory_key(lambda f: (lambda m: m['lost'] > 0))),
]


def key_hit(answer: Dict, key, observations: List[Dict]) -> Optional[bool]:
    """Did the shown answer {'evidence', 'answer'} satisfy the key? None = no key."""
    if key is None:
        return None
    kind, val = key
    text = answer['answer']
    if kind == 'all':
        return all(t in text for t in val)
    if kind == 'any':
        return any(t in text for t in val)
    if kind == 'yesno':
        return text.strip().lower().startswith('yes' if val else 'no')
    if kind == 'memory':
        mem = {o['id']: o['meta'] for o in observations if o['kind'] == 'memory'}
        cited = [mem[i] for i in answer['evidence'] if i in mem]
        return bool(cited) and all(val(m) for m in cited)
    raise ValueError(kind)


def retrieval_precision(key, observations: List[Dict]) -> Optional[float]:
    """For memory questions: share of retrieved past missions that satisfy the key."""
    if key is None or key[0] != 'memory':
        return None
    hits = [o['meta'] for o in observations if o['kind'] == 'memory']
    return sum(key[1](m) for m in hits) / len(hits) if hits else 0.0
