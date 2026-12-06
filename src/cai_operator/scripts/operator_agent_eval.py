#!/usr/bin/env python3
"""The 25-question eval of the operator agents (M6): M5 analyst vs M6 investigator.

    # no GPU needed: the tools-only baseline
    ros2 run cai_operator operator_agent_eval.py --arms tools_only --per-link 20
    # with llama-server running (Falcon-H1, see docs/lessons/m4-llm-guide.md)
    ros2 run cai_operator operator_agent_eval.py --per-link 4
    ros2 run cai_operator operator_agent_eval.py --arms m6_agent m6_team --per-link 4   # shorter

Arms (same runs, same 25 questions, same checker):
  m5_analyst   M5: all events in one prompt, no tools, no memory
  tools_only   no LLM: keyword router picks tools, the first tool's sentence is the answer
  m6_rules     keyword router picks tools, the LLM writes the answer
  m6_agent     one LLM agent picks tools and memory searches (agent loop), then writes the answer
  m6_team      multi-agent: an LLM supervisor hands the question to a trace_analyst agent (trace
               tools) and/or a historian agent (FAISS memory), each with its own LLM planner;
               then the writer agent answers. Same checker.

Inputs are SIMULATED run traces (fast loop, synthetic observations) of held-out seeds (>= 100);
the memory holds seeds 0-99. Keys are read off the trace (questions.py), never ground truth.
Latency is measured. Writes <out>/agent_eval.md (with a per-question table), agent_eval.csv and every
answer to <out>/answers/<arm>/<link>/seed_N.json.
"""
import argparse
import csv
import json
import os
import statistics
import sys
from collections import defaultdict

from cai_operator.facts import build_facts, load_run
from cai_operator.graph import (CANNOT, INVESTIGATOR_PROMPT_VERSION, PLANNER_PROMPT_VERSION,
                                build_graph, run_graph)
from cai_operator.questions import QUESTIONS, key_hit, retrieval_precision
from cai_operator.report_check import check_report
from cai_operator.runs import pick, seed_of

LINKS = ['good', 'degraded', 'blackout']
ARMS = ['m5_analyst', 'tools_only', 'm6_rules', 'm6_agent', 'm6_team']
PLANNER = {'m5_analyst': None, 'tools_only': 'rules', 'm6_rules': 'rules', 'm6_agent': 'llm',
           'm6_team': 'llm'}


def make_graphs(arms, writer, memory):
    return {a: build_graph(None if a == 'tools_only' else writer, check_report,
                           planner=PLANNER[a], memory=None if a == 'm5_analyst' else memory,
                           team=a == 'm6_team')
            for a in arms}


def score(r, key):
    r['key'] = None if key is None else [key[0], key[1] if key[0] != 'memory' else 'pred']
    r['key_hit'] = key_hit(r['output'], key, r['observations'])
    r['retrieval_precision'] = retrieval_precision(key, r['observations'])
    r['memory_q'] = key is not None and key[0] == 'memory'
    for o in r['observations']:
        o.pop('meta', None)          # keep the answer files small
    return r


def summarize(arm, link, res):
    keyed = [r for r in res if r['key'] is not None]
    mem = [r for r in res if r['memory_q']]
    prec = [r['retrieval_precision'] for r in mem if r['retrieval_precision'] is not None]
    lat = [r['latency_s'] for r in res]
    tools = [sum(1 for p in r['plan_log'] if p['action'] != 'answer' and p['by'] != 'limit'
                 and p.get('agent') != 'supervisor') for r in res]
    src = defaultdict(int)
    for r in res:
        src[r['source']] += 1
    return {
        'arm': arm, 'link': link, 'questions': len(res),
        'keyed': len(keyed), 'key_hits': sum(bool(r['key_hit']) for r in keyed),
        'memory_keyed': len(mem), 'memory_hits': sum(bool(r['key_hit']) for r in mem),
        'retrieval_precision': round(statistics.mean(prec), 2) if prec else None,
        'grounded': sum(not r['problems'] for r in res),
        'llm_first_try': src['llm'], 'llm_repaired': src['llm_repaired'],
        'fallback': src['template_fallback'] + src['tools_fallback'],
        'trace_does_not_say': sum(r['output']['answer'].strip() == CANNOT for r in res),
        'tool_calls_mean': round(statistics.mean(tools), 2),
        'planner_llm_errors': sum(1 for r in res for p in r['plan_log']
                                  if p['by'] == 'rules_after_llm_error'),
        'planner_repeats': sum(1 for r in res for p in r['plan_log'] if p.get('repeat')),
        'llm_calls_mean': round(statistics.mean(r['llm_calls'] for r in res), 2),
        'latency_median_s': round(statistics.median(lat), 2),
    }


def table(rows, title):
    head = ['arm', 'link', 'key_hits', 'memory_hits', 'retrieval_precision', 'grounded',
            'fallback', 'trace_does_not_say', 'tool_calls_mean', 'llm_calls_mean',
            'latency_median_s']
    lines = [title, '', '| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for r in rows:
        cells = [r['arm'], r['link'], f'{r["key_hits"]}/{r["keyed"]}',
                 f'{r["memory_hits"]}/{r["memory_keyed"]}', r['retrieval_precision'],
                 f'{r["grounded"]}/{r["questions"]}', r['fallback'], r['trace_does_not_say'],
                 r['tool_calls_mean'], r['llm_calls_mean'], r['latency_median_s']]
        lines.append('| ' + ' | '.join(str(c) for c in cells) + ' |')
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--traces', default=os.path.expanduser('~/cai_runs/m6/traces'))
    ap.add_argument('--memory', default=os.path.expanduser('~/cai_runs/m6/memory'))
    ap.add_argument('--variant', default='finish_the_job')
    ap.add_argument('--method', default='value_of_evidence')
    ap.add_argument('--links', nargs='+', default=LINKS)
    ap.add_argument('--arms', nargs='+', default=ARMS, choices=ARMS)
    ap.add_argument('--per-link', type=int, default=4)
    ap.add_argument('--first-seed', type=int, default=100, help='held-out seeds start here')
    ap.add_argument('--out', default=os.path.expanduser('~/cai_runs/m6'))
    a = ap.parse_args(argv)

    from cai_operator.memory import MissionMemory
    if not os.path.exists(os.path.join(a.memory, 'meta.json')):
        sys.exit(f'No memory at {a.memory}. Run: ros2 run cai_operator operator_memory.py build')
    memory = MissionMemory.load(a.memory)
    writer = None
    if any(arm != 'tools_only' for arm in a.arms):
        from cai_operator.agent import default_writer
        writer = default_writer()
        ok, detail = writer.client.healthy()
        if not ok:
            sys.exit(f'LLM server not ready at {writer.client.s.url} ({detail}). '
                     f'Use --arms tools_only to run without it.')
    graphs = make_graphs(a.arms, writer, memory)

    rows, per_q = [], defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for link in a.links:
        files = [p for p in pick(os.path.expanduser(a.traces), a.variant, a.method, link, 10 ** 6)
                 if seed_of(p) >= a.first_seed][:a.per_link]
        if not files:
            sys.exit(f'No held-out runs for link {link} in {a.traces}')
        for arm in a.arms:
            res = []
            for path in files:
                facts = build_facts(load_run(path))
                per_run = []
                for qi, (q, key_fn) in enumerate(QUESTIONS):
                    r = score(run_graph(graphs[arm], facts, q), key_fn(facts, memory))
                    r['q'] = qi + 1
                    if r['key'] is not None:
                        per_q[qi + 1][arm][0] += bool(r['key_hit'])
                        per_q[qi + 1][arm][1] += 1
                    per_run.append(r)
                d = os.path.join(a.out, 'answers', arm, link)
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, f'seed_{seed_of(path)}.json'), 'w') as f:
                    json.dump(per_run, f, indent=1)
                hits = sum(bool(r['key_hit']) for r in per_run)
                print(f'{arm:11s} {link:9s} seed {seed_of(path)}: {hits}/'
                      f'{sum(r["key"] is not None for r in per_run)} key hits', flush=True)
                res += per_run
            rows.append(summarize(arm, link, res))

    pooled = []
    for arm in a.arms:
        rs = [r for r in rows if r['arm'] == arm]
        p = {k: sum(r[k] for r in rs) for k in ('questions', 'keyed', 'key_hits', 'memory_keyed',
                                                'memory_hits', 'grounded', 'fallback',
                                                'trace_does_not_say')}
        prec = [r['retrieval_precision'] for r in rs if r['retrieval_precision'] is not None]
        p.update(arm=arm, link='all', retrieval_precision=round(statistics.mean(prec), 2)
                 if prec else None,
                 tool_calls_mean=round(statistics.mean(r['tool_calls_mean'] for r in rs), 2),
                 llm_calls_mean=round(statistics.mean(r['llm_calls_mean'] for r in rs), 2),
                 latency_median_s=round(statistics.median(r['latency_median_s'] for r in rs), 2))
        pooled.append(p)

    model = writer.model if writer else 'none'
    md = [f'### Operator agents, 25 questions (M6)', '',
          f'Inputs: **simulated** run traces (fast loop, synthetic observations), method '
          f'`{a.method}`, held-out seeds from {a.first_seed}, {a.per_link} runs per link. '
          f'Memory: {len(memory.docs)} past missions (seeds 0-99), embedder '
          f'`{memory.embedder.name}`, FAISS IndexFlatIP. LLM `{model}`, prompts '
          f'`{PLANNER_PROMPT_VERSION}` / `{INVESTIGATOR_PROMPT_VERSION}`, latency **measured** '
          f'per question (all LLM calls). Keys are read off the trace (questions.py), never '
          f'ground truth.', '',
          table(pooled, '**All links**'), '', table(rows, '**Per link**'), '',
          '**Per question (key hits / keyed)**', '',
          '| Q | ' + ' | '.join(a.arms) + ' |', '|---|' + '---|' * len(a.arms)]
    for qi in sorted(per_q):
        md.append(f'| {qi} | ' + ' | '.join(f'{per_q[qi][arm][0]}/{per_q[qi][arm][1]}'
                                             for arm in a.arms) + ' |')
    text = '\n'.join(md) + '\n'
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'agent_eval.md'), 'w') as f:
        f.write(text)
    with open(os.path.join(a.out, 'agent_eval.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(text)


if __name__ == '__main__':
    main()
