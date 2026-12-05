#!/usr/bin/env python3
"""The 10 checked questions over many runs (M5 step 2, LangGraph analyst agent).

    ros2 run cai_operator operator_qa_eval.py --traces ~/cai_runs/m4/traces --per-link 2   # quick
    ros2 run cai_operator operator_qa_eval.py --traces ~/cai_runs/m4/traces --per-link 5   # table

"Checked" means two things, both from the TRACE (never ground truth):
  checker  every cited id exists, every number is in a cited event (check_answer)
  key      for 5 of the 10 questions the right answer must contain a token read off the trace
           (first road chosen, latest report ids, lost report ids, drone-confirmed report id)
Writes <out>/qa_results.md + .csv and every answer to <out>/qa/<link>/seed_N.json.
"""
import argparse
import csv
import json
import os
import statistics
import sys

from cai_operator.agent import default_writer
from cai_operator.facts import build_facts, load_run
from cai_operator.graph import ANALYST_PROMPT_VERSION, QUESTIONS, build_graph, run_graph
from cai_operator.report_check import check_report
from cai_operator.runs import pick, seed_of

LINKS = ['good', 'degraded', 'blackout']


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--traces', default=os.path.expanduser('~/cai_runs/m4/traces'))
    ap.add_argument('--variant', default='finish_the_job')
    ap.add_argument('--method', default='value_of_evidence')
    ap.add_argument('--links', nargs='+', default=LINKS)
    ap.add_argument('--per-link', type=int, default=5)
    ap.add_argument('--out', default=os.path.expanduser('~/cai_runs/m5'))
    a = ap.parse_args(argv)
    writer = default_writer()
    ok, detail = writer.client.healthy()
    if not ok:
        sys.exit(f'LLM server not ready at {writer.client.s.url} ({detail}).')
    graph = build_graph(writer, check_report)
    rows = []
    for link in a.links:
        files = pick(os.path.expanduser(a.traces), a.variant, a.method, link, a.per_link)
        if not files:
            sys.exit(f'No runs for link {link} in {a.traces}')
        res = []
        for path in files:
            facts = build_facts(load_run(path))
            per_run = []
            for q, key_fn in QUESTIONS:
                r = run_graph(graph, facts, q)
                r['key'] = key_fn(facts) if key_fn else None
                r['key_hit'] = None if r['key'] is None else all(
                    k in r['output']['answer'] for k in r['key'])
                per_run.append(r)
            d = os.path.join(a.out, 'qa', link)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, f'seed_{seed_of(path)}.json'), 'w') as f:
                json.dump(per_run, f, indent=1)
            print(f'{link} seed {seed_of(path)}: '
                  f'{sum(r["source"] in ("llm", "llm_repaired") for r in per_run)}/10 answered',
                  flush=True)
            res += per_run
        keyed = [r for r in res if r['key'] is not None]
        lat = [x['latency_s'] for r in res for x in r['attempts']]
        first = [r['attempts'][0].get('problems', []) for r in res if r['attempts']]
        rows.append({
            'link': link, 'questions': len(res),
            'answered_first_try': sum(r['source'] == 'llm' for r in res),
            'answered_after_repair': sum(r['source'] == 'llm_repaired' for r in res),
            'fallback_cannot_answer': sum(r['source'] == 'template_fallback' for r in res),
            'said_trace_does_not_say': sum(r['output']['answer'].strip().startswith('The trace does not say')
                                           and r['source'] != 'template_fallback' for r in res),
            'keyed': len(keyed), 'key_hits': sum(bool(r['key_hit']) for r in keyed),
            'first_try_A1_A3': ' / '.join(str(sum(1 for p in first for x in p if x.startswith(c)))
                                          for c in ('A1', 'A2', 'A3')),
            'latency_median_s': round(statistics.median(lat), 2) if lat else None})
    lines = ['### Operator questions (M5, LangGraph analyst agent)', '',
             f'Inputs: **simulated** run traces, method `{a.method}`, {a.per_link} runs per link x '
             f'10 questions. LLM `{writer.model}`, prompt `{ANALYST_PROMPT_VERSION}`, latency '
             f'**measured**. Key = token read off the trace that a right answer must contain '
             f'(5 of 10 questions; not ground truth).', '',
             '| Link | Questions | First try | After repair | Fallback | "Trace does not say" '
             '| Key hits / keyed | First-try problems A1/A2/A3 | Median latency (s) |',
             '|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        lines.append(f'| {r["link"]} | {r["questions"]} | {r["answered_first_try"]} '
                     f'| {r["answered_after_repair"]} | {r["fallback_cannot_answer"]} '
                     f'| {r["said_trace_does_not_say"]} | {r["key_hits"]}/{r["keyed"]} '
                     f'| {r["first_try_A1_A3"]} | {r["latency_median_s"]} |')
    md = '\n'.join(lines) + '\n'
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'qa_results.md'), 'w') as f:
        f.write(md)
    with open(os.path.join(a.out, 'qa_results.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(md)


if __name__ == '__main__':
    main()
