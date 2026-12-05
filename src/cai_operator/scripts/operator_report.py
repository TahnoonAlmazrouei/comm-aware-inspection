#!/usr/bin/env python3
"""Write the operator report for ONE finished run (M5).

    ros2 run cai_operator operator_report.py --run ~/cai_runs/m4/traces/finish_the_job/llm/degraded/seed_114.json
    ros2 run cai_operator operator_report.py --run <trace.json> --template      # no LLM
    ros2 run cai_operator operator_report.py --run <trace.json> --show-prompt   # see what the LLM sees

Prints the Markdown report; --out also saves it (.md) and the full result with every attempt
(.json). LLM settings: same environment variables as M4 (CAI_LLM_URL, ...), see agent.py.
"""
import argparse
import json
import os
import sys

from cai_operator.agent import (build_messages, default_writer, render_markdown, write_report)
from cai_operator.facts import build_facts, load_run
from cai_operator.report_check import check_report
from cai_operator.report_schema import build_schema


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--run', required=True, help='one run JSON written by run_experiments.py')
    ap.add_argument('--template', action='store_true', help='template report, no LLM')
    ap.add_argument('--show-prompt', action='store_true', help='print the LLM messages and exit')
    ap.add_argument('--out', help='save <out>.md and <out>.json')
    a = ap.parse_args(argv)
    facts = build_facts(load_run(os.path.expanduser(a.run)))
    if a.show_prompt:
        for m in build_messages(facts, build_schema(facts)):
            print(f'----- {m["role"]} -----\n{m["content"]}\n')
        return
    writer = None
    if not a.template:
        writer = default_writer()
        ok, detail = writer.client.healthy()
        if not ok:
            sys.exit(f'LLM server not ready at {writer.client.s.url} ({detail}). '
                     f'Start llama-server (docs/lessons/m4-llm-guide.md) or use --template.')
    result = write_report(facts, writer, check_report)
    md = render_markdown(facts, result)
    print(md)
    if a.out:
        out = os.path.expanduser(a.out)
        os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
        with open(out + '.md', 'w') as f:
            f.write(md)
        with open(out + '.json', 'w') as f:
            json.dump(result, f, indent=1)
        print(f'Wrote {out}.md and {out}.json')


if __name__ == '__main__':
    main()
