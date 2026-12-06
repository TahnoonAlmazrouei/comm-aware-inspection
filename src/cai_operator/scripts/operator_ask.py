#!/usr/bin/env python3
"""Ask the M6 investigator agent about one run, and watch the graph work node by node.

    ros2 run cai_operator operator_ask.py ~/cai_runs/m6/traces/finish_the_job/value_of_evidence/blackout/seed_104.json \
        "Which drone reports never reached the rover?" "Find a past mission on this link like this one."
    ros2 run cai_operator operator_ask.py RUN.json --no-llm "Did the rover ask the drone?"
    ros2 run cai_operator operator_ask.py --mermaid > docs/m6-graph.md      # draw the graph

All questions share one conversation (MemorySaver checkpointer, thread = the run file), so a
follow-up question sees the earlier answers. Each line printed is one node finishing
(graph.stream, stream_mode='updates').
"""
import argparse
import os
import sys

from cai_operator.facts import build_facts, load_run
from cai_operator.graph import build_graph
from cai_operator.report_check import check_report


def show(node, update, printed):
    """printed: how many plan_log entries were already shown (the log is the whole question's)."""
    if 'plan_log' in update and node in ('supervisor', 'trace_analyst', 'historian'):
        for p in update['plan_log'][printed[0]:]:
            what = p['action']
            if what == 'past_missions':
                what += f' ({p["scope"]}, {p["match"]})'
            elif p.get('route_id', 'any') != 'any':
                what += f' ({p["route_id"]})'
            if p['agent'] != 'supervisor' and what == 'answer':
                what = 'done, back to the supervisor'
            print(f'  {p["agent"]:13s} -> {what}  [{p["by"]}]')
        printed[0] = len(update['plan_log'])
        for o in update.get('observations', []):
            print(f'  {"":13s}    {o["id"]}: {o["text"][:140]}')
        return
    if node == 'plan':
        p = update['plan']
        extra = (f' ({p["scope"]}, {p["match"]})' if p['action'] == 'past_missions' else
                 f' ({p["route_id"]})' if p['route_id'] != 'any' else '')
        print(f'  plan     -> {p["action"]}{extra}  [{update["plan_log"][-1]["by"]}]')
    elif node in ('tools', 'recall'):
        for o in update['observations']:
            print(f'  {node:8s} {o["id"]}: {o["text"][:150]}')
    elif node == 'check':
        print(f'  check    {update["problems"] or "passed"}')
    elif node in ('llm_write', 'repair', 'fallback'):
        print(f'  {node}' + (f' ({update["source"]})' if update and 'source' in update else ''))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('run', nargs='?')
    ap.add_argument('questions', nargs='*')
    ap.add_argument('--planner', choices=['llm', 'rules'], default='llm')
    ap.add_argument('--no-llm', action='store_true', help='tools-only baseline, no server needed')
    ap.add_argument('--team', action='store_true',
                    help='multi-agent: supervisor + trace_analyst + historian + writer')
    ap.add_argument('--memory', default=os.path.expanduser('~/cai_runs/m6/memory'))
    ap.add_argument('--mermaid', action='store_true', help='print the graph as Mermaid and exit')
    a = ap.parse_args(argv)
    from langgraph.checkpoint.memory import MemorySaver

    if a.mermaid:
        from cai_operator.memory import HashEmbedder, MissionMemory
        mem = MissionMemory(HashEmbedder()) if a.team else None   # empty memory: draws historian
        g = build_graph(None, check_report, planner='llm', memory=mem, team=a.team)
        print('```mermaid\n' + g.get_graph().draw_mermaid() + '```')
        if a.team:
            print('\nSubgraph of each specialist (trace_analyst shown; historian has recall):\n')
            sub = g.builder.nodes['trace_analyst'].runnable.func.subgraph \
                if hasattr(g.builder.nodes['trace_analyst'].runnable, 'func') else None
            if sub is not None:
                print('```mermaid\n' + sub.get_graph().draw_mermaid() + '```')
        return
    if not a.run or not a.questions:
        ap.error('give a run file and at least one question')
    memory = None
    if os.path.exists(os.path.join(a.memory, 'meta.json')):
        from cai_operator.memory import MissionMemory
        memory = MissionMemory.load(a.memory)
    else:
        print(f'(no memory at {a.memory}: past_missions will say so)', file=sys.stderr)
    writer = None
    if not a.no_llm:
        from cai_operator.agent import default_writer
        writer = default_writer()
        ok, detail = writer.client.healthy()
        if not ok:
            sys.exit(f'LLM server not ready at {writer.client.s.url} ({detail}). Try --no-llm.')
    planner = 'rules' if a.no_llm else a.planner
    graph = build_graph(writer, check_report, planner=planner, memory=memory,
                        checkpointer=MemorySaver(), team=a.team)
    facts = build_facts(load_run(a.run))
    config = {'configurable': {'thread_id': os.path.abspath(a.run)}}
    print(facts['mission']['text'])
    for q in a.questions:
        print(f'\nQ: {q}')
        printed = [0]
        for step in graph.stream({'facts': facts, 'request': q}, config, stream_mode='updates'):
            for node, update in step.items():
                show(node, update or {}, printed)
        s = graph.get_state(config).values
        print(f'A: {s["output"]["answer"]}  {s["output"]["evidence"]}')
        print(f'   source {s["source"]}, {s["latency_s"]} s')


if __name__ == '__main__':
    main()
