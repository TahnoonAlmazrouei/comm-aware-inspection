"""Run every method x link x seed in the fast loop and write the results table.

    ros2 run cai_eval run_experiments.py --seeds 20 --out ~/cai_runs/m3

Writes <out>/traces/<variant>/<method>/<link>/seed_<N>.json, results.csv and results.md.
Seeds start at 100: seeds 0-99 are kept for tuning/training later (M6), so the table is held out.
Both mission variants are always run and both tables are written (ADR-0007).

M4: add the LLM arm with `--methods compact_only fixed_threshold value_of_evidence always_request llm`
(needs llama-server running, see docs/lessons/m4-llm-guide.md). It is not in the default list, so
CI and quick runs need no GPU. With llm, a second table reports calls, fallbacks and latency.
"""
import argparse
import csv
import json
import os
import statistics
import sys

from cai_eval.evaluate import score
from cai_eval.mission import VARIANTS, run_mission

FIXTURE_TABLE_LABEL = 'simulated (fast loop, synthetic observations, robot motion scripted)'
VLM_TABLE_LABEL = ('simulated (fast loop; drone answers from a zero-shot VLM on Gazebo renders '
                   '+ synthetic haze, calibrated on seeds 0-99; robot motion scripted)')

METHODS = ['compact_only', 'fixed_threshold', 'value_of_evidence', 'always_request']
ALL_METHODS = METHODS + ['llm']
LINKS = ['good', 'degraded', 'blackout']
FIRST_SEED = 100


def run_all(seeds, methods=METHODS, links=LINKS, out=None, variant='finish_the_job',
            observer=None, policies=None):
    policies = policies or {}
    rows, per_seed = [], {}
    for link in links:
        for method in methods:
            scores = []
            for seed in seeds:
                run = run_mission(seed, link, method, variant=variant, observer=observer,
                                  policy=policies.get(method))
                s = score(run)
                scores.append(s)
                per_seed[(method, link, seed)] = s
                if out:
                    d = os.path.join(out, 'traces', variant, method, link)
                    os.makedirs(d, exist_ok=True)
                    with open(os.path.join(d, f'seed_{seed}.json'), 'w') as f:
                        json.dump(run, f, indent=1, sort_keys=True)
            row = aggregate(method, link, scores, seeds, per_seed)
            row['variant'] = variant
            rows.append(row)
    return rows


def aggregate(method, link, scores, seeds, per_seed):
    n = len(scores)
    tot = lambda k: sum(s[k] for s in scores)  # noqa: E731
    row = {'link': link, 'method': method, 'runs': n, 'routes': 2 * n,
           'correct': tot('correct'), 'incorrect': tot('incorrect'),
           'unresolved': tot('unresolved'),
           'requests': tot('requests'), 'replies_in_time': tot('replies_in_time'),
           'bytes_mean': round(tot('bytes') / n, 1),
           'request_bytes_mean': round(tot('request_bytes') / n, 1),
           'mission_time_mean_s': round(tot('mission_time_s') / n, 1),
           'reached_p': tot('reached_p'),
           'choice_mattered': tot('choice_mattered'),
           'first_choice_right': tot('first_choice_right'),
           'llm_calls': tot('llm_calls'), 'llm_fallbacks': tot('llm_fallbacks')}
    lat = sorted(x for s in scores for x in s['llm_latencies_s'])
    if lat:
        row['llm_latency_median_s'] = round(statistics.median(lat), 3)
        row['llm_latency_max_s'] = round(lat[-1], 3)
    base = [per_seed.get(('compact_only', link, s)) for s in seeds]
    if method != 'compact_only' and all(base):
        diffs = [a['correct'] - b['correct'] for a, b in zip(scores, base)]
        row['vs_compact_better'] = sum(d > 0 for d in diffs)
        row['vs_compact_same'] = sum(d == 0 for d in diffs)
        row['vs_compact_worse'] = sum(d < 0 for d in diffs)
    return row


def markdown(rows, n_seeds, variant, label=FIXTURE_TABLE_LABEL):
    head = ('| Link | Method | Correct | Incorrect | Unresolved | Requests (replied in time) '
            '| First choice right | Bytes/run (requests) | Mission time (s) | Reached P '
            '| Seeds better/same/worse than compact |')
    v = VARIANTS[variant]
    lines = [
        f'### Mission variant `{variant}` (deadline {v["deadline_s"]} s, '
        f'inspect after P: {v["inspect_after_p"]})', '',
        f'Results: **{label}**. '
        f'Link values are assumed stress settings (ADR-0006). {n_seeds} held-out seeds per cell, '
        f'{2 * n_seeds} route labels per cell. "First choice right": runs where exactly one '
        f'route was blocked and the rover drove the clear one first.', '', head,
        '|' + '---|' * 11]
    for r in rows:
        cmp = ('—' if 'vs_compact_better' not in r else
               f'{r["vs_compact_better"]}/{r["vs_compact_same"]}/{r["vs_compact_worse"]}')
        lines.append(
            f'| {r["link"]} | {r["method"]} | {r["correct"]}/{r["routes"]} | {r["incorrect"]} '
            f'| {r["unresolved"]} | {r["requests"]} ({r["replies_in_time"]}) '
            f'| {r["first_choice_right"]}/{r["choice_mattered"]} '
            f'| {r["bytes_mean"]:.0f} ({r["request_bytes_mean"]:.0f}) '
            f'| {r["mission_time_mean_s"]} | {r["reached_p"]}/{r["runs"]} | {cmp} |')
    return '\n'.join(lines) + '\n'


def llm_markdown(rows):
    """How often the LLM answer was actually used, and how long it took (M4)."""
    rows = [r for r in rows if r['method'] == 'llm']
    if not rows:
        return ''
    from cai_rover.llm_arm import default_arm
    arm = default_arm()
    lines = ['#### LLM arm health', '',
             f'Model `{arm.model}`, prompt `{arm.prompt_version}`, served by llama-server.', '',
             'Latency is wall-clock time of one answer on this machine (measured), for answers '
             'computed in this run or earlier runs (cache). It is NOT added to mission time.', '',
             '| Variant | Link | Decisions | LLM answer used | Fallbacks | Median latency (s) '
             '| Max latency (s) |', '|---|---|---|---|---|---|---|']
    for r in rows:
        lines.append(
            f'| {r["variant"]} | {r["link"]} | {r["llm_calls"]} '
            f'| {r["llm_calls"] - r["llm_fallbacks"]} | {r["llm_fallbacks"]} '
            f'| {r.get("llm_latency_median_s", "—")} | {r.get("llm_latency_max_s", "—")} |')
    return '\n'.join(lines) + '\n'


def check_llm_server():
    """Refuse to start if the server is down: otherwise the 'llm' row is just the fallback."""
    from cai_rover.llm_arm import HttpClient, Settings
    s = Settings.from_env()
    ok, detail = HttpClient(s).healthy()
    if not ok:
        sys.exit(f'LLM server not ready at {s.url} ({detail}). Start llama-server first '
                 f'(docs/lessons/m4-llm-guide.md), or leave llm out of --methods.')
    print(f'LLM server ready at {s.url}: {detail}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--seeds', type=int, default=200)
    ap.add_argument('--first-seed', type=int, default=FIRST_SEED)
    ap.add_argument('--out', default=os.path.expanduser('~/cai_runs/m3'))
    ap.add_argument('--methods', nargs='+', default=METHODS, choices=ALL_METHODS)
    ap.add_argument('--links', nargs='+', default=LINKS)
    ap.add_argument('--observer', choices=['fixture', 'vlm'], default='fixture',
                    help='M7: vlm = drone answers from vlm_table.json (vlm_calibrate.py)')
    ap.add_argument('--vlm-table', default=os.path.expanduser('~/cai_runs/m7/vlm_table.json'))
    a = ap.parse_args(argv)
    seeds = list(range(a.first_seed, a.first_seed + a.seeds))
    observer, label = None, FIXTURE_TABLE_LABEL
    if a.observer == 'vlm':
        from cai_eval.vlm_observer import VlmTable
        observer, label = VlmTable.load(a.vlm_table), VLM_TABLE_LABEL
        missing = sorted(set(seeds) - set(observer.seeds()))
        if missing:
            sys.exit(f'{a.vlm_table} has no VLM answers for seeds {missing[:5]}... '
                     f'(run capture_frames.py and vlm_observe.py for them)')
        if min(seeds) < observer.meta.get('calibration_seeds', [0, 100])[1]:
            print('WARNING: some seeds were used to fit the calibration: not held out.')
    if 'llm' in a.methods:
        check_llm_server()
    rows, md = [], ''
    for variant in VARIANTS:
        r = run_all(seeds, a.methods, a.links, a.out, variant, observer)
        for row in r:
            row['observer'] = a.observer
        rows += r
        md += markdown(r, len(seeds), variant, label) + '\n'
        if llm_markdown(r):
            md += llm_markdown(r) + '\n'
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'results.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r}))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(a.out, 'results.md'), 'w') as f:
        f.write(md)
    print(md)
    print(f'Wrote {a.out}/results.md, results.csv and traces/')


if __name__ == '__main__':
    main()
