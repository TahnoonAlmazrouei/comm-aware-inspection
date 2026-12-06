#!/usr/bin/env python3
"""M7: run the zero-shot VLM on every drone frame once, offline, and store raw P(blocked).

    ros2 run cai_eval vlm_observe.py --frames ~/cai_runs/m7/frames --seeds 0 200 \
        --out ~/cai_runs/m7/vlm_obs.jsonl

Per seed and route: 4 survey passes (haze from the fixture's visibility v, fresh draw per pass)
and 2 focused looks (no haze). One JSON line per frame. Resumable: frames already in --out are
skipped. Needs llama-server with a Qwen3-VL GGUF (docs/lessons/m7-guide.md). Reads only PNGs.
"""
import argparse
import json
import os
import statistics
import sys

from PIL import Image

from cai_eval.degrade import focused_frame, survey_frame
from cai_eval.fixture import visibility
from cai_eval.vlm_client import (PROMPT_VERSION, VlmClient, VlmError, VlmSettings, cache_key,
                                 png_bytes)

ROUTES = ('route_a', 'route_b')
SURVEY_PASSES = 4      # route_a is captured 4 times before the 106.6 s deadline (ADR-0007)
FOCUSED_LOOKS = 2


def frames_for(clean, seed, route, v):
    """(kind, k, make_image): images are made lazily, so a resumed run skips the work."""
    for k in range(SURVEY_PASSES):
        yield 'survey', k, lambda k=k: survey_frame(clean, seed, route, k, v)
    for k in range(FOCUSED_LOOKS):
        yield 'focused', k, lambda k=k: focused_frame(clean, seed, route, k)


def ident(row):
    return (row['seed'], row['route'], row['kind'], row['k'], row['model'], row['prompt'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--frames', default=os.path.expanduser('~/cai_runs/m7/frames'))
    ap.add_argument('--seeds', nargs=2, type=int, default=[0, 200], metavar=('FIRST', 'END'))
    ap.add_argument('--out', default=os.path.expanduser('~/cai_runs/m7/vlm_obs.jsonl'))
    ap.add_argument('--save-examples', type=int, default=3,
                    help='also save the degraded frames of the first N seeds (for the README)')
    a = ap.parse_args(argv)
    s = VlmSettings.from_env()
    client = VlmClient(s)
    ok, detail = client.healthy()
    if not ok:
        sys.exit(f'VLM server not ready at {s.url} ({detail}). See docs/lessons/m7-guide.md.')
    out = os.path.expanduser(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    done = set()
    if os.path.exists(out):
        with open(out) as f:
            done = {ident(json.loads(line)) for line in f if line.strip()}
    frames_dir = os.path.expanduser(a.frames)
    ex_dir = os.path.join(os.path.dirname(out), 'examples')
    lat, n_new, n_fb = [], 0, 0
    with open(out, 'a') as f:
        for seed in range(*a.seeds):
            vis = visibility(seed, ROUTES)
            for route in ROUTES:
                path = os.path.join(frames_dir, f'seed_{seed}', f'{route}.png')
                if not os.path.exists(path):
                    sys.exit(f'missing frame {path}: run capture_frames.py first')
                clean = Image.open(path).convert('RGB')
                for kind, k, make in frames_for(clean, seed, route, vis[route]):
                    meta = {'seed': seed, 'route': route, 'kind': kind, 'k': k,
                            'model': s.model, 'prompt': PROMPT_VERSION}
                    if ident(meta) in done:
                        continue
                    img = make()
                    png = png_bytes(img)
                    if a.save_examples and seed - a.seeds[0] < a.save_examples:
                        os.makedirs(ex_dir, exist_ok=True)
                        img.save(os.path.join(ex_dir, f'seed_{seed}_{route}_{kind}_{k}.png'))
                    try:
                        r = client.ask(png)
                    except VlmError as e:
                        sys.exit(f'seed {seed} {route} {kind} {k}: {e}')
                    row = {**meta, 'visibility': round(vis[route], 4),
                           'png_sha': cache_key(png, s), **r}
                    f.write(json.dumps(row, sort_keys=True) + '\n')
                    f.flush()
                    done.add(ident(meta))
                    lat.append(r['latency_s'])
                    n_new += 1
                    n_fb += r['fallback']
            if lat:
                print(f'seed {seed}: {n_new} new frames, {n_fb} fallbacks, '
                      f'median {statistics.median(lat):.2f} s/frame', flush=True)
    print(f'{n_new} new answers -> {out}')


if __name__ == '__main__':
    main()
