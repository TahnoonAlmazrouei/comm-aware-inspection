#!/usr/bin/env python3
"""Ask the LLM arm about ONE junction situation and show every step (M4 debugging tool).

    ros2 run cai_rover llm_probe.py --obs clear --conf 0.6 --link degraded
    ros2 run cai_rover llm_probe.py --obs none --link good --no-cache

Prints: the prompt, the raw answer, whether it passed your schema, the verdict, and what the
value-of-evidence rule would say for the same inputs. Needs llama-server (m4-llm-guide.md).
"""
import argparse
import json
import os
import time

from cai_rover.decision import METHODS, LinkBelief, RoverBrain, RoverConfig
from cai_rover.evidence_store import OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN, Evidence

# Nominal link beliefs (ADR-0006 values, as the rover assumes them).
LINKS = {'good': LinkBelief('good', 0.02, 0.01, 0.0, 1_000_000.0),
         'degraded': LinkBelief('degraded', 0.2, 0.3, 0.15, 64_000.0),
         'blackout': LinkBelief('blackout', 0.2, 0.3, 0.15, 64_000.0)}
OBS = {'clear': OBS_CLEAR, 'blocked': OBS_BLOCKED, 'uncertain': OBS_UNCERTAIN}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--obs', choices=['clear', 'blocked', 'uncertain', 'none'], default='clear',
                    help='latest drone report for route_a (route_b gets none)')
    ap.add_argument('--conf', type=float, default=0.6)
    ap.add_argument('--age', type=float, default=10.0, help='report age at J, seconds')
    ap.add_argument('--link', choices=sorted(LINKS), default='degraded')
    ap.add_argument('--no-cache', action='store_true', help='always ask the server')
    a = ap.parse_args()
    if a.no_cache:
        os.environ['CAI_LLM_CACHE'] = ''
    from cai_rover.llm_arm import LLMError, build_messages, default_arm

    now = 28.0
    b = RoverBrain('llm', LINKS[a.link])
    if a.obs != 'none':
        cap = now - a.age
        b.on_report(Evidence('drone_1/1', 'drone_1', 1, 'route_a', OBS[a.obs], a.conf, cap,
                             cap + 0.1), cap + 0.1)
    x = b.request_inputs(now)
    arm = default_arm()
    print(f'== server {arm.client.s.url}  model {arm.model}')
    print(f'== prompt version {arm.prompt_version}')
    for m in build_messages(x, arm.schema, arm.prompt_version):
        print(f'== {m["role"]}\n{m["content"]}')
    t0 = time.perf_counter()
    try:
        obj, latency, cached, text = arm.ask(x)
        print(f'== raw answer ({"cache" if cached else f"{time.perf_counter() - t0:.2f} s"})\n'
              f'{text}\n== schema: PASS')
    except LLMError as e:
        print(f'== schema/transport: FAIL ({e.kind}) {e.detail}')
    v = arm(x, RoverConfig())
    print('== LLM arm verdict:', json.dumps({k: v[k] for k in ('request', 'why', 'llm_fallback')}))
    print('== value_of_evidence would say:', json.dumps(METHODS['value_of_evidence'](x, RoverConfig())))


if __name__ == '__main__':
    main()
