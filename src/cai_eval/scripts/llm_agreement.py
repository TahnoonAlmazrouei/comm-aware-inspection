#!/usr/bin/env python3
"""How do the LLM's requests compare with the value-of-evidence rule, decision by decision? (M4)

    ros2 run cai_eval llm_agreement.py ~/cai_runs/m4 ~/cai_runs/m4_v2

Reads the JSON traces written by run_experiments.py (same seed -> same inputs at J for every
method). Prints, per link: how often the LLM and the rule agree, where they differ, and, when the
LLM wrote "loss_now ~X s; ask_cost ~Y s" (prompt m4-v2), how often its decision follows its own
numbers (asks when X > Y, does not ask when X <= Y). No ground truth is read.
"""
import glob
import json
import os
import re
import sys

NUMS = re.compile(r'loss_now\s*~?\s*([0-9]*\.?[0-9]+).*?ask_cost\s*~?\s*([0-9]*\.?[0-9]+)')


def junction(path):
    with open(path) as f:
        run = json.load(f)
    return next(e for e in run['trace'] if e['event'] == 'junction')


def report(run_dir, variant='finish_the_job'):
    print(f'## {run_dir} ({variant})\n')
    print('| Link | Decisions | Agree | LLM asks, rule not | Rule asks, LLM not '
          '| Reason has numbers | Decision follows own numbers |')
    print('|---|---|---|---|---|---|---|')
    for link in ('good', 'degraded', 'blackout'):
        llm_dir = os.path.join(run_dir, 'traces', variant, 'llm', link)
        if not os.path.isdir(llm_dir):
            continue
        n = agree = llm_only = rule_only = with_nums = consistent = 0
        for path in sorted(glob.glob(os.path.join(llm_dir, 'seed_*.json'))):
            rule_path = path.replace(f'{os.sep}llm{os.sep}', f'{os.sep}value_of_evidence{os.sep}')
            a, b = junction(path), junction(rule_path)
            n += 1
            agree += a['request'] == b['request']
            llm_only += a['request'] and not b['request']
            rule_only += b['request'] and not a['request']
            m = NUMS.search(a.get('llm_answer', {}).get('reason', ''))
            if m:
                with_nums += 1
                consistent += a['request'] == (float(m.group(1)) > float(m.group(2)))
        nums = f'{consistent}/{with_nums}' if with_nums else '—'
        print(f'| {link} | {n} | {agree} | {llm_only} | {rule_only} | {with_nums} | {nums} |')
    print()


if __name__ == '__main__':
    for d in sys.argv[1:] or [os.path.expanduser('~/cai_runs/m4')]:
        report(os.path.expanduser(d))
