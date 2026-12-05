#!/usr/bin/env python3
"""Operator agent over many finished runs: how often is the LLM report usable as written? (M5)

    ros2 run cai_operator operator_eval.py --traces ~/cai_runs/m4/traces --per-link 3    # quick look
    ros2 run cai_operator operator_eval.py --traces ~/cai_runs/m4/traces --per-link 20   # the table

Takes the first N seeds per link from traces/<variant>/<method>/<link>/, writes every report to
<out>/reports/<method>/<link>/seed_N.{md,json}, and the table to <out>/operator_results.md + .csv.
Rows: 'template' (no LLM, the baseline) and 'llm' (agent: write, check, one repair, fallback).
Labels on the table: inputs are simulated traces; LLM latency is measured on this machine.
"""
import argparse
import csv
import json
import os
import statistics
import sys

from cai_operator.agent import PROMPT_VERSION, default_writer, render_markdown, write_report
from cai_operator.facts import build_facts, load_run
from cai_operator.report_check import check_report
from cai_operator.runs import pick, seed_of

LINKS = ['good', 'degraded', 'blackout']
RULES = ['R1', 'R2', 'R3', 'R4', 'R5', 'R6']


def summarize(link, arm, results):
    n = len(results)
    first = [r['attempts'][0]['problems'] if r['attempts'] else None for r in results]
    row = {'link': link, 'arm': arm, 'reports': n,
           'shown_passed_check': sum(not r['problems'] for r in results),
           'llm_first_try': sum(r['source'] == 'llm' for r in results),
           'llm_repaired': sum(r['source'] == 'llm_repaired' for r in results),
           'template_fallback': sum(r['source'] == 'template_fallback' for r in results),
           'llm_errors': sum(bool(r['llm_error']) for r in results),
           'unresolved_roads': sum(x['status'] == 'unresolved' for r in results
                                   for x in r['report']['routes'].values())}
    for rule in RULES:   # first-try problems by rule: what the LLM gets wrong before repair
        row[f'first_try_{rule}'] = sum(1 for p in first if p for q in p if q.startswith(rule))
    lat = [a['latency_s'] for r in results for a in r['attempts']]
    row['latency_median_s'] = round(statistics.median(lat), 2) if lat else None
    row['latency_max_s'] = round(max(lat), 2) if lat else None
    row['cached_attempts'] = sum(a['cached'] for r in results for a in r['attempts'])
    return row


def markdown(rows, args, model):
    lines = [
        '### Operator report agent (M5)', '',
        f'Inputs: **simulated** run traces (fast loop, synthetic observations), variant '
        f'`{args.variant}`, rover method `{args.method}`, first {args.per_link} seeds per link. '
        f'LLM `{model}`, prompt `{PROMPT_VERSION}`; latency **measured** on this machine '
        f'(wall clock per attempt, cached attempts keep their first latency).', '',
        '"Passed check": the report shown to the operator passed every checker rule. '
        '"First-try problems" count problems in the LLM\'s first answer, before repair.', '',
        '| Link | Arm | Reports | Passed check | LLM first try | Repaired | Fallback (errors) '
        '| First-try problems R1-R6 | Median / max latency (s) |',
        '|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        probs = ' / '.join(str(r[f'first_try_{k}']) for k in RULES)
        lat = ('-' if r['latency_median_s'] is None
               else f'{r["latency_median_s"]} / {r["latency_max_s"]}')
        lines.append(f'| {r["link"]} | {r["arm"]} | {r["reports"]} | {r["shown_passed_check"]} '
                     f'| {r["llm_first_try"]} | {r["llm_repaired"]} '
                     f'| {r["template_fallback"]} ({r["llm_errors"]}) | {probs} | {lat} |')
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--traces', default=os.path.expanduser('~/cai_runs/m4/traces'))
    ap.add_argument('--variant', default='finish_the_job')
    ap.add_argument('--method', default='value_of_evidence',
                    help='which rover method\'s runs to report on')
    ap.add_argument('--links', nargs='+', default=LINKS)
    ap.add_argument('--per-link', type=int, default=20)
    ap.add_argument('--arms', nargs='+', default=['template', 'llm'], choices=['template', 'llm'])
    ap.add_argument('--out', default=os.path.expanduser('~/cai_runs/m5'))
    a = ap.parse_args(argv)
    a.traces = os.path.expanduser(a.traces)

    writer, model = None, '-'
    if 'llm' in a.arms:
        writer = default_writer()
        ok, detail = writer.client.healthy()
        if not ok:
            sys.exit(f'LLM server not ready at {writer.client.s.url} ({detail}). '
                     f'Start llama-server or use --arms template.')
        model = writer.model
    rows = []
    for link in a.links:
        files = pick(a.traces, a.variant, a.method, link, a.per_link)
        if not files:
            sys.exit(f'No runs in {os.path.join(a.traces, a.variant, a.method, link)}')
        for arm in a.arms:
            results = []
            for i, path in enumerate(files, 1):
                facts = build_facts(load_run(path))
                res = write_report(facts, writer if arm == 'llm' else None, check_report)
                results.append(res)
                d = os.path.join(a.out, 'reports', arm, link)
                os.makedirs(d, exist_ok=True)
                stem = os.path.join(d, f'seed_{seed_of(path)}')
                with open(stem + '.md', 'w') as f:
                    f.write(render_markdown(facts, res, f'Operator report ({arm}), {path}'))
                with open(stem + '.json', 'w') as f:
                    json.dump(res, f, indent=1)
                if arm == 'llm':
                    print(f'{link} {i}/{len(files)} seed {seed_of(path)}: {res["source"]} '
                          f'{res["latency_s"]} s', flush=True)
            rows.append(summarize(link, arm, results))
    md = markdown(rows, a, model)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'operator_results.md'), 'w') as f:
        f.write(md)
    with open(os.path.join(a.out, 'operator_results.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(md)
    print(f'Wrote {a.out}/operator_results.md, .csv and reports/')


if __name__ == '__main__':
    main()
