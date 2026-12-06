#!/usr/bin/env python3
"""M7: fit the VLM calibration on seeds 0-99, report it on held-out seeds, write the table.

    ros2 run cai_eval vlm_calibrate.py --obs ~/cai_runs/m7/vlm_obs.jsonl --out ~/cai_runs/m7

Evaluator side: reads labels from the seeded layout (cai_bringup.debris), like evaluate.py.
Writes:
  vlm_table.json    raw answers + chosen calibration map (what the fast loop's observer reads;
                    no labels inside)
  calibration.md    accuracy / ECE / Brier / NLL: fixture vs VLM raw vs VLM calibrated, per kind,
                    calibration seeds and held-out seeds; report-level accuracy and "uncertain" rate
  reliability.png   reliability diagram on held-out seeds
"""
import argparse
import json
import os
import sys
from collections import defaultdict

import numpy as np

from cai_bringup.debris import place_debris
from cai_eval import calibration as C
from cai_eval.fixture import OBS_BLOCKED, OBS_CLEAR, DroneFixture
from cai_eval.vlm_observer import LABEL, UNCERTAIN_BELOW, key, to_report

ROUTES = ('route_a', 'route_b')
COLORS = {'fixture': '#257de0', 'vlm_raw': '#f47230', 'vlm_cal': '#00b894'}


def labels(seeds):
    return {s: {r: int(place_debris(s)['routes'][r]['blocked']) for r in ROUTES} for s in seeds}


def fixture_p(seeds, truth, passes):
    """Fixture answers for the same frames, as P(blocked). Survey order follows the mission."""
    out = {}
    for s in seeds:
        fx = DroneFixture(s, {r: bool(truth[s][r]) for r in ROUTES})
        for k in range(passes['survey']):
            for r in ROUTES:
                out[key(s, r, 'survey', k)] = to_p(*fx.survey(r))
        for k in range(passes['focused']):
            for r in ROUTES:
                out[key(s, r, 'focused', k)] = to_p(*fx.focused(r))
    return out


def to_p(obs, conf):
    return conf if obs == OBS_BLOCKED else (1 - conf if obs == OBS_CLEAR else 0.5)


def report_stats(ps, ys):
    """What the rover would receive: share of 'uncertain' reports, accuracy of the rest."""
    reps = [to_report(p) for p in ps]
    sure = [(o, y) for (o, _), y in zip(reps, ys) if o in (OBS_BLOCKED, OBS_CLEAR)]
    acc = (sum((o == OBS_BLOCKED) == bool(y) for o, y in sure) / len(sure)) if sure else float('nan')
    return {'uncertain_rate': round(1 - len(sure) / max(len(ps), 1), 3),
            'sure_accuracy': round(acc, 4)}


def table_rows(name, ps, ys):
    m = C.summary(ps, ys)
    m.update(report_stats(ps, ys))
    return (f'| {name} | {m["n"]} | {m["accuracy"]:.3f} | {m["ece"]:.3f} | {m["brier"]:.3f} '
            f'| {m["nll"]:.3f} | {m["uncertain_rate"]:.2f} | {m["sure_accuracy"]:.3f} |'), m


def plot(path, curves):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('matplotlib not installed: skipping reliability.png')
        return
    fig, ax = plt.subplots(figsize=(5.2, 5.0), dpi=150)
    ax.plot([0.5, 1], [0.5, 1], color='#9c9c9c', lw=1, ls='--', label='perfect calibration')
    for name, (ps, ys) in curves.items():
        rows = [r for r in C.reliability(ps, ys) if r['n']]
        ax.plot([r['confidence'] for r in rows], [r['accuracy'] for r in rows], marker='o',
                ms=5, lw=2, color=COLORS[name],
                label=f'{name.replace("_", " ")} (ECE {C.ece(ps, ys):.3f})')
    ax.set_xlim(0.48, 1.01)
    ax.set_ylim(0.0, 1.02)
    ax.set_xlabel('stated confidence (top label)', color='#191919')
    ax.set_ylabel('fraction correct', color='#191919')
    ax.set_title('Drone observer reliability, held-out seeds', fontsize=11, color='#191919')
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    ax.grid(color='#efefef', lw=0.8)
    ax.legend(frameon=False, fontsize=8, loc='lower right')
    fig.text(0.01, 0.005, 'simulated: Gazebo renders + synthetic haze; fixture = synthetic',
             fontsize=6.5, color='#666666')
    fig.tight_layout()
    fig.savefig(path)
    print(f'wrote {path}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--obs', default=os.path.expanduser('~/cai_runs/m7/vlm_obs.jsonl'))
    ap.add_argument('--out', default=os.path.expanduser('~/cai_runs/m7'))
    ap.add_argument('--calib-seeds', nargs=2, type=int, default=[0, 100])
    a = ap.parse_args(argv)

    rows = [json.loads(line) for line in open(os.path.expanduser(a.obs)) if line.strip()]
    if not rows:
        sys.exit('no VLM answers: run vlm_observe.py first')
    models = {r['model'] for r in rows}
    entries = {key(r['seed'], r['route'], r['kind'], r['k']):
               {'p_raw': r['p_raw'], 'fallback': r['fallback']} for r in rows}
    seeds = sorted({r['seed'] for r in rows})
    lo, hi = a.calib_seeds
    cal_seeds = [s for s in seeds if lo <= s < hi]
    test_seeds = [s for s in seeds if not lo <= s < hi]
    truth = labels(seeds)
    passes = {kd: 1 + max(r['k'] for r in rows if r['kind'] == kd) for kd in ('survey', 'focused')}
    fx = fixture_p(seeds, truth, passes)

    def collect(ss, kinds=('survey', 'focused')):
        ks, raw, ys, groups = [], [], [], []
        for k, e in entries.items():
            s, r, kd, _ = k.split('/')
            if int(s) in ss and kd in kinds and not e['fallback']:
                ks.append(k)
                raw.append(e['p_raw'])
                ys.append(truth[int(s)][r])
                groups.append(int(s))
        return ks, np.array(raw), np.array(ys), np.array(groups)

    _, raw_c, y_c, g_c = collect(set(cal_seeds))
    if len(set(y_c)) < 2:
        sys.exit('calibration seeds need both clear and blocked routes')
    cal, cv = C.choose(raw_c, y_c, g_c)
    print(f'calibration: {cal.method} {cal.params if cal.method != "isotonic" else ""} '
          f'(5-fold CV Brier {cv})')

    n_fb = sum(e['fallback'] for e in entries.values())
    md = ['# M7 drone observer calibration', '',
          f'Label: **{LABEL}**. Model: {", ".join(sorted(models))}. Frames: {len(entries)} '
          f'({n_fb} VLM fallbacks, counted as "uncertain"). Calibration seeds {lo}-{hi - 1} '
          f'({len(cal_seeds)}), held-out seeds {test_seeds[0] if test_seeds else "-"}-'
          f'{test_seeds[-1] if test_seeds else "-"} ({len(test_seeds)}).', '',
          f'Calibration map chosen by 5-fold CV over calibration seeds (Brier): **{cal.method}** '
          f'{"" if cal.method == "isotonic" else cal.params}. CV Brier: '
          + ', '.join(f'{m} {v}' for m, v in cv.items()) + '.', '',
          f'"Uncertain" = calibrated confidence < {UNCERTAIN_BELOW} (the rover gets '
          f'OBS_UNCERTAIN). "Sure acc." = accuracy of the remaining clear/blocked reports.', '']
    summary = {'calibrator': cal.to_dict(), 'cv_brier': cv}
    curves = {}
    for split, ss in (('calibration', cal_seeds), ('held-out', test_seeds)):
        if not ss:
            continue
        for kinds in (('survey',), ('focused',), ('survey', 'focused')):
            ks, raw, ys, _ = collect(set(ss), kinds)
            if not len(ks):
                continue
            calp = cal.apply(raw)
            fxp = np.array([fx[k] for k in ks])
            md += [f'### {split} seeds, {"+".join(kinds)} frames', '',
                   '| Observer | Frames | Accuracy | ECE | Brier | NLL | Uncertain | Sure acc. |',
                   '|---|---|---|---|---|---|---|---|']
            for name, ps in (('fixture (synthetic)', fxp), ('VLM raw', raw),
                             ('VLM calibrated', calp)):
                line, m = table_rows(name, ps, ys)
                md.append(line)
                summary[f'{split}/{"+".join(kinds)}/{name}'] = m
            md.append('')
            if split == 'held-out' and kinds == ('survey', 'focused'):
                curves = {'fixture': (fxp, ys), 'vlm_raw': (raw, ys), 'vlm_cal': (calp, ys)}
    # Accuracy by visibility (held-out survey frames): where does haze hurt the VLM?
    ks, raw, ys, _ = collect(set(test_seeds or cal_seeds), ('survey',))
    vis = {key(r['seed'], r['route'], r['kind'], r['k']): r['visibility'] for r in rows}
    md += ['### Survey accuracy by visibility (held-out)', '',
           '| Visibility | Frames | VLM accuracy | Fixture accuracy |', '|---|---|---|---|']
    calp = cal.apply(raw)
    by = defaultdict(list)
    for k, p, y in zip(ks, calp, ys):
        v = vis[k]
        b = '0.2-0.47' if v < 0.47 else ('0.47-0.73' if v < 0.73 else '0.73-1.0')
        by[b].append((p, y, fx[k]))
    for b in sorted(by):
        xs = by[b]
        md.append(f'| {b} | {len(xs)} | {np.mean([(p >= .5) == y for p, y, _ in xs]):.3f} '
                  f'| {np.mean([(f >= .5) == y for _, y, f in xs]):.3f} |')
    md.append('')

    os.makedirs(a.out, exist_ok=True)
    table = {'meta': {'label': LABEL, 'models': sorted(models), 'calibration_seeds': [lo, hi],
                      'cv_brier': cv},
             'calibrator': cal.to_dict(), 'entries': entries}
    with open(os.path.join(a.out, 'vlm_table.json'), 'w') as f:
        json.dump(table, f, sort_keys=True)
    with open(os.path.join(a.out, 'calibration.md'), 'w') as f:
        f.write('\n'.join(md) + '\n')
    with open(os.path.join(a.out, 'calibration_summary.json'), 'w') as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    if curves:
        plot(os.path.join(a.out, 'reliability.png'), curves)
    print('\n'.join(md))
    print(f'wrote {a.out}/vlm_table.json, calibration.md, calibration_summary.json')


if __name__ == '__main__':
    main()
