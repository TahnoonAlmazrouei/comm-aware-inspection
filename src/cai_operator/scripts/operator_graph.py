#!/usr/bin/env python3
"""Operator agents (LangGraph): the report and the 10 checked questions for ONE run (M5 step 2).

    ros2 run cai_operator operator_graph.py --mermaid                       # print the graph
    ros2 run cai_operator operator_graph.py --run <trace.json>              # report + 10 questions
    ros2 run cai_operator operator_graph.py --run <trace.json> --ask "Why did the rover not ask the drone?"
    ros2 run cai_operator operator_graph.py --run <trace.json> --template   # no LLM

Saves <out>.md and <out>.json with every attempt when --out is given.
"""
import argparse
import json
import os
import sys

from cai_operator.agent import default_writer, render_markdown
from cai_operator.facts import build_facts, load_run
from cai_operator.graph import QUESTIONS, build_graph, key_hit, run_graph
from cai_operator.report_check import check_report


def answer_md(facts, r, key=None):
    out = r['output']
    lines = [f'**Q: {r["request"]}**', '', out['answer'], '']
    lines += [f'- {i}: {facts["events"][i]["text"]}' for i in out['evidence']]
    hit = key_hit(out['answer'], key)
    lines += ['', f'*{r["source"]}, {len(r["attempts"])} attempt(s), checker: '
                  f'{"passed" if not r["problems"] else "; ".join(r["problems"])}'
                  f'{"" if hit is None else ", trace key " + ("found" if hit else "MISSING: " + ", ".join(key))}*', '']
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--run')
    ap.add_argument('--ask', help='one question instead of report + the 10 questions')
    ap.add_argument('--template', action='store_true')
    ap.add_argument('--mermaid', action='store_true', help='print the graph as Mermaid and exit')
    ap.add_argument('--out')
    a = ap.parse_args(argv)
    writer = None
    if not a.template and not a.mermaid:
        writer = default_writer()
        ok, detail = writer.client.healthy()
        if not ok:
            sys.exit(f'LLM server not ready at {writer.client.s.url} ({detail}); or use --template.')
    graph = build_graph(writer, check_report)
    if a.mermaid:
        print(graph.get_graph().draw_mermaid())
        return
    if not a.run:
        sys.exit('--run is required')
    facts = build_facts(load_run(os.path.expanduser(a.run)))
    results, md = [], []
    if a.ask:
        r = run_graph(graph, facts, a.ask)
        results.append(r)
        md.append(answer_md(facts, r))
    else:
        r = run_graph(graph, facts, 'report')
        results.append(r)
        md.append(render_markdown(facts, {'report': r['output'], 'source': r['source'],
                                          'attempts': r['attempts'], 'problems': r['problems'],
                                          'llm_error': r['llm_error']}))
        md.append('## Operator questions\n')
        for q, key_fn in QUESTIONS:
            r = run_graph(graph, facts, q)
            r['key'] = key_fn(facts) if key_fn else None
            r['key_hit'] = key_hit(r['output']['answer'], r['key'])
            results.append(r)
            md.append(answer_md(facts, r, r['key']))
            print(f'{q[:60]:60s} {r["source"]:18s} {r["latency_s"]} s', file=sys.stderr)
    text = '\n'.join(md)
    print(text)
    if a.out:
        out = os.path.expanduser(a.out)
        os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
        with open(out + '.md', 'w') as f:
            f.write(text)
        with open(out + '.json', 'w') as f:
            json.dump(results, f, indent=1)
        print(f'Wrote {out}.md and {out}.json', file=sys.stderr)


if __name__ == '__main__':
    main()
