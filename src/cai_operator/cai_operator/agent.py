"""Operator report agent (M5): facts -> LLM writes -> checker -> one repair -> template fallback.

    run JSON --facts.build_facts--> numbered events (e0, e1, ...), labels from the rover's rules
             --LLM (schema per run)--> {'routes': {...status, evidence ids, why}, 'summary'}
             --report_check--> [] : show it                       source = 'llm'
                               problems: send them back once      source = 'llm_repaired'
                               still problems / LLM error:        source = 'template_fallback'

The template report is also a method of its own (source = 'template'): the baseline the LLM
has to beat on readability, since on correctness it passes by construction.
The LLM client, cache and error kinds are the M4 ones (cai_rover/llm_arm.py).
"""
import json
import os
import time
from typing import Callable, Dict, List, Optional, Tuple

from cai_rover.llm_arm import AnswerCache, HttpClient, LLMError, Settings

from cai_operator.facts import OBS_NAME, _f
from cai_operator.report_schema import build_schema

PROMPT_VERSION = 'm5-v1'

SYSTEM_PROMPT = """You write the after-action report for the human operator of a post-storm \
inspection. One drone surveyed two roads (route_a, route_b) from junction J to pump station P; \
one ground rover drove them. The radio link between them can be slow, lossy or down.

You get the mission line and numbered trace events (e0, e1, ...). They are the ONLY facts you may \
use. The status of each road is already decided by the rover's rules; do not change it:
- clear / blocked "by rover": the rover drove the road and saw it.
- clear / blocked "by drone": the rover received a drone report with confidence 0.9 or more that \
was still fresh at the deadline; the rover did not drive the road.
- unresolved: neither. Missing or expired evidence is unresolved, never a guess.

For each road:
- evidence: cite the events that show why. For clear or blocked, cite the event where the rover \
confirmed it or received the deciding drone report.
- why: one or two plain sentences for a non-expert. Every number you write must appear in an \
event you cite (copy it exactly). Never claim what is really on a road beyond the events.
summary: one or two sentences: the link, whether the rover asked the drone for evidence and if \
the answer came, and what the operator should do next (for example re-inspect unresolved roads).

Answer with one JSON object matching this JSON Schema, nothing else:
{schema}"""

REPAIR_PROMPT = """A checker compared your report with the events and found these problems:
{problems}
Write the whole report again as one JSON object, fixing every problem. Same rules as before."""


def user_message(facts: Dict) -> str:
    lines = [facts['mission']['text'], '', 'Status to report (decided by the rover\'s rules):']
    for r in facts['routes']:
        lab = facts['labels'][r]
        by = f' by {lab["by"]}' if lab.get('by') else ''
        lines.append(f'- {r}: {lab["label"]}{by}')
    for group in facts['routes'] + ['mission']:
        title = f'Events about {group}:' if group != 'mission' else 'Other events:'
        lines += ['', title] + [f'{i}: {facts["events"][i]["text"]}'
                                for i in facts['route_events'][group]]
        if not facts['route_events'][group]:
            lines.append('(none)')
    return '\n'.join(lines)


def build_messages(facts: Dict, schema: Dict) -> List[Dict]:
    return [{'role': 'system', 'content': SYSTEM_PROMPT.replace('{schema}', json.dumps(schema))},
            {'role': 'user', 'content': user_message(facts)}]


# ---------------------------------------------------------------- template baseline
def _support_id(facts: Dict, route: str) -> Optional[str]:
    """The event behind the rules' label, read off the final report (not the checker's rules)."""
    lab, ids = facts['labels'][route], facts['route_events'][route]
    ev = facts['events']
    if lab['by'] == 'rover':
        hits = [i for i in ids if ev[i]['event'] == 'rover_confirmed']
    else:
        hits = [i for i in ids if ev[i]['event'] == 'report_received'
                and ev[i]['raw']['report_id'] == lab.get('evidence')
                and ev[i]['raw']['outcome'] == 'stored']
        if not hits and lab['label'] == 'unresolved':   # latest received report, as context
            hits = [i for i in ids if ev[i]['event'] == 'report_received']
    return hits[-1] if hits else None


def template_report(facts: Dict) -> Dict:
    """Deterministic report: same schema, every sentence filled from the cited event."""
    routes = {}
    for r in facts['routes']:
        lab, i = facts['labels'][r], _support_id(facts, r)
        raw = facts['events'][i]['raw'] if i else None
        if lab['label'] != 'unresolved' and lab['by'] == 'rover':
            why = f'The rover drove {r} and saw it {lab["label"]} at t={_f(raw["t"])}.'
        elif lab['label'] != 'unresolved':
            why = (f'The rover did not drive {r}; drone report {raw["report_id"]} said '
                   f'{lab["label"]} with confidence {_f(raw["confidence"], 3)}.')
        elif raw is not None:
            why = (f'No rover inspection and no confident, fresh drone report by the deadline. '
                   f'Latest report {raw["report_id"]} said '
                   f'{OBS_NAME.get(raw["observation"], "unknown")} with confidence '
                   f'{_f(raw["confidence"], 3)}.')
        else:
            why = 'No rover inspection and no drone report reached the rover by the deadline.'
        routes[r] = {'status': lab['label'], 'evidence': [i] if i else [], 'why': why}
    m = facts['mission']
    asked = any(facts['events'][i]['event'] == 'request_sent' for i in facts['events'])
    answered = any(e['event'] == 'report_received' and e['raw'].get('request_id')
                   for e in facts['events'].values())
    ask = ('asked the drone for evidence and got the reply' if asked and answered else
           'asked the drone for evidence but got no reply in time' if asked else
           'did not ask the drone for evidence')
    todo = [r for r in facts['routes'] if facts['labels'][r]['label'] == 'unresolved']
    nxt = (f' Re-inspect {" and ".join(todo)}.' if todo else ' No road needs re-inspection.')
    summary = f'Link profile {m["link"]}: the rover {ask}.{nxt}'
    return {'routes': routes, 'summary': summary}


# ---------------------------------------------------------------- LLM writer
class ReportWriter:
    """Asks the LLM for a report. Same client/cache as M4; validated against the run's schema."""

    def __init__(self, client, cache: AnswerCache, model: str = 'local',
                 prompt_version: str = PROMPT_VERSION):
        self.client, self.cache, self.model, self.prompt_version = (
            client, cache, model, prompt_version)

    def ask(self, messages: List[Dict], schema: Dict) -> Tuple[Dict, float, bool]:
        from jsonschema import Draft202012Validator
        key = AnswerCache.key(self.model, messages, schema, self.prompt_version)
        hit = self.cache.get(key)
        if hit is not None:
            text, latency, cached = hit['text'], hit['latency_s'], True
        else:
            t0 = time.perf_counter()
            text = self.client.complete(messages, schema)
            latency, cached = time.perf_counter() - t0, False
        try:
            obj = json.loads(text)
        except (TypeError, ValueError):
            raise LLMError('not_json', repr(str(text)[:200]))
        errors = list(Draft202012Validator(schema).iter_errors(obj))
        if errors:
            raise LLMError('schema_invalid', errors[0].message[:200])
        if not cached:
            self.cache.put(key, text, latency, self.prompt_version)
        return obj, latency, cached


def write_report(facts: Dict, writer: Optional[ReportWriter], check: Callable,
                 max_repairs: int = 1) -> Dict:
    """The agent loop. Returns the report shown to the operator and how it was obtained."""
    out = {'source': 'template', 'attempts': [], 'llm_error': None, 'latency_s': 0.0}
    if writer is not None:
        schema = build_schema(facts)
        messages = build_messages(facts, schema)
        for attempt in range(1 + max_repairs):
            try:
                obj, latency, cached = writer.ask(messages, schema)
            except LLMError as e:
                out['llm_error'] = e.kind
                break
            problems = check(obj, facts)
            out['latency_s'] += latency
            out['attempts'].append({'report': obj, 'problems': problems,
                                    'latency_s': round(latency, 3), 'cached': cached})
            if not problems:
                out.update(source='llm' if attempt == 0 else 'llm_repaired', report=obj,
                           problems=[])
                out['latency_s'] = round(out['latency_s'], 3)
                return out
            messages = messages + [
                {'role': 'assistant', 'content': json.dumps(obj)},
                {'role': 'user', 'content': REPAIR_PROMPT.replace(
                    '{problems}', '\n'.join(f'- {p}' for p in problems))}]
        out['source'] = 'template_fallback'
    rep = template_report(facts)
    out.update(report=rep, problems=check(rep, facts), latency_s=round(out['latency_s'], 3))
    return out


def default_writer() -> ReportWriter:
    """From the same environment variables as M4 (CAI_LLM_URL, CAI_LLM_MODEL, ...).

    A report is ~10x longer than a junction answer: more tokens and a longer timeout.
    Separate cache file, so M4 and M5 answers never mix.
    """
    s = Settings.from_env()
    s.max_tokens = int(os.environ.get('CAI_OPERATOR_MAX_TOKENS', 700))
    s.timeout_s = float(os.environ.get('CAI_OPERATOR_TIMEOUT_S', 90))
    s.cache_path = os.path.expanduser(os.environ.get(
        'CAI_OPERATOR_CACHE', '~/.cache/cai_llm/operator_answers.jsonl'))
    client = HttpClient(s)
    if 'CAI_LLM_MODEL' not in os.environ:
        s.model = client.served_model() or s.model
    return ReportWriter(client, AnswerCache(s.cache_path), model=s.model)


# ---------------------------------------------------------------- rendering
def render_markdown(facts: Dict, result: Dict, title: str = 'Operator report') -> str:
    rep, m = result['report'], facts['mission']
    lines = [f'# {title}', '',
             f'*{facts["run_label"]}.* Link `{m["link"]}`, rover method `{m["method"]}`, '
             f'deadline t={_f(m["deadline_s"])} s.', '',
             '| Road | Status | Decided by | Why |', '|---|---|---|---|']
    for r in facts['routes']:
        x, lab = rep['routes'][r], facts['labels'][r]
        cites = ' '.join(f'[{i}]' for i in x['evidence'])
        lines.append(f'| {r} | **{x["status"]}** | {lab.get("by") or "-"} | {x["why"]} {cites} |')
    lines += ['', f'**Summary.** {rep["summary"]}', '', '### Evidence cited', '']
    cited = sorted({i for r in facts['routes'] for i in rep['routes'][r]['evidence']},
                   key=lambda i: int(i[1:]))
    lines += [f'- **{i}** {facts["events"][i]["text"]}' for i in cited] or ['- none']
    check = ('passed' if not result['problems'] else
             'FAILED: ' + '; '.join(result['problems']))
    n = len(result['attempts'])
    lines += ['', f'*Written by: {result["source"]} ({n} LLM attempt{"s" if n != 1 else ""}'
                  f'{", error " + result["llm_error"] if result["llm_error"] else ""}). '
                  f'Checker: {check}.*', '']
    return '\n'.join(lines)
