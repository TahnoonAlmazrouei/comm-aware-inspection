#!/usr/bin/env python3
"""Build (or query) the FAISS memory of past missions (M6).

    ros2 run cai_operator operator_memory.py build --traces ~/cai_runs/m6/traces
    ros2 run cai_operator operator_memory.py query "a blackout mission with an unresolved road"

build: one document per run file of seeds FIRST..LAST (default 0-99, the tuning seeds; the eval
uses held-out seeds from 100), every method and link of one variant. Writes
<out>/missions.faiss, missions.jsonl, meta.json.
"""
import argparse
import glob
import os
import sys

from cai_operator.facts import build_facts, load_run
from cai_operator.memory import MissionMemory, make_embedder, mission_doc
from cai_operator.runs import seed_of

DEFAULT_OUT = os.path.expanduser('~/cai_runs/m6/memory')


def build(a):
    files = glob.glob(os.path.join(os.path.expanduser(a.traces), a.variant, '*', '*',
                                   'seed_*.json'))
    files = sorted((p for p in files if a.first <= seed_of(p) <= a.last),
                   key=lambda p: (p.split(os.sep)[-3], p.split(os.sep)[-2], seed_of(p)))
    if not files:
        sys.exit(f'No run files for seeds {a.first}-{a.last} under {a.traces}/{a.variant}. '
                 f'Write them first with run_experiments.py --first-seed 0 --seeds 120 '
                 f'--out ~/cai_runs/m6 (see docs/lessons/m6-summary.md).')
    docs = [mission_doc(build_facts(load_run(p)), seed_of(p)) for p in files]
    mem = MissionMemory(make_embedder(a.embedder))
    mem.add(docs)
    mem.save(a.out)
    print(f'{len(docs)} past missions (seeds {a.first}-{a.last}) indexed with '
          f'{mem.embedder.name} -> {a.out}')


def query(a):
    mem = MissionMemory.load(a.out)
    for h in mem.search(a.text, k=a.k):
        print(f'{h["score"]:.3f}  {h["text"]}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('--traces', default=os.path.expanduser('~/cai_runs/m6/traces'))
    b.add_argument('--variant', default='finish_the_job')
    b.add_argument('--first', type=int, default=0)
    b.add_argument('--last', type=int, default=99)
    b.add_argument('--embedder', choices=['hash', 'minilm'], default='hash')
    b.add_argument('--out', default=DEFAULT_OUT)
    q = sub.add_parser('query')
    q.add_argument('text')
    q.add_argument('-k', type=int, default=3)
    q.add_argument('--out', default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    build(a) if a.cmd == 'build' else query(a)


if __name__ == '__main__':
    main()
