"""M7: turn the VLM's raw P(blocked) into a probability that means what it says.

A raw P(yes) of 0.9 from a zero-shot VLM is not "right 9 times in 10". The rover's decision rules
(fixed threshold, value of evidence, LLM arm) treat confidence as a probability, so we fit a map
raw -> calibrated on CALIBRATION seeds (0-99) and report it on HELD-OUT seeds (100+).

Maps (all monotone, so they never change which answer the VLM gave, only how sure it is):
  none         p
  temperature  sigmoid(logit(p) / T)               1 parameter, keeps 0.5 at 0.5
  platt        sigmoid(a * logit(p) + b)            2 parameters, can fix a yes/no bias
  isotonic     pool-adjacent-violators step map     free shape, needs more data
The method is chosen by 5-fold cross-validation over calibration seeds (Brier score), so the
held-out seeds are never used to choose.

Metrics: ECE (top-label, 10 equal-width bins), Brier, NLL, accuracy.
"""
import math
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Sequence

import numpy as np

EPS = 1e-4
METHODS = ('none', 'temperature', 'platt', 'isotonic')


def _arr(p):
    return np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)


def logit(p):
    p = _arr(p)
    return np.log(p / (1 - p))


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(np.asarray(z, dtype=float), -50.0, 50.0)))


# ---------------------------------------------------------------- metrics
def reliability(p_blocked: Sequence[float], y_blocked: Sequence[int], bins: int = 10) -> List[Dict]:
    """Top-label reliability: confidence = max(p, 1-p), correct = (p >= 0.5) == y."""
    p, y = np.asarray(p_blocked, float), np.asarray(y_blocked, int)
    conf = np.maximum(p, 1 - p)
    correct = ((p >= 0.5).astype(int) == y).astype(float)
    # confidence lives in [0.5, 1]: equal-width bins over that range
    edges = np.linspace(0.5, 1.0, bins + 1)
    idx = np.clip(np.digitize(conf, edges[1:-1]), 0, bins - 1)
    rows = []
    for b in range(bins):
        m = idx == b
        rows.append({'lo': round(float(edges[b]), 3), 'hi': round(float(edges[b + 1]), 3),
                     'n': int(m.sum()),
                     'confidence': float(conf[m].mean()) if m.any() else None,
                     'accuracy': float(correct[m].mean()) if m.any() else None})
    return rows


def ece(p_blocked, y_blocked, bins: int = 10) -> float:
    rows = reliability(p_blocked, y_blocked, bins)
    n = sum(r['n'] for r in rows)
    return float(sum(r['n'] * abs(r['accuracy'] - r['confidence'])
                     for r in rows if r['n']) / max(n, 1))


def brier(p_blocked, y_blocked) -> float:
    p, y = np.asarray(p_blocked, float), np.asarray(y_blocked, float)
    return float(np.mean((p - y) ** 2))


def nll(p_blocked, y_blocked) -> float:
    p, y = _arr(p_blocked), np.asarray(y_blocked, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def accuracy(p_blocked, y_blocked) -> float:
    p, y = np.asarray(p_blocked, float), np.asarray(y_blocked, int)
    return float(np.mean((p >= 0.5).astype(int) == y))


def summary(p_blocked, y_blocked) -> Dict:
    return {'n': len(p_blocked), 'accuracy': round(accuracy(p_blocked, y_blocked), 4),
            'ece': round(ece(p_blocked, y_blocked), 4), 'brier': round(brier(p_blocked, y_blocked), 4),
            'nll': round(nll(p_blocked, y_blocked), 4)}


# ---------------------------------------------------------------- fitting
def fit_temperature(p_raw, y) -> float:
    z, y = logit(p_raw), np.asarray(y, float)
    grid = np.exp(np.linspace(math.log(0.05), math.log(50.0), 400))
    losses = [nll(sigmoid(z / t), y) for t in grid]
    return float(grid[int(np.argmin(losses))])


def fit_platt(p_raw, y, iters: int = 50, l2: float = 1e-3):
    """Logistic regression on logit(p_raw), Newton steps, tiny L2 so separable data stays finite."""
    z, y = logit(p_raw), np.asarray(y, float)
    X = np.stack([z, np.ones_like(z)], axis=1)
    w = np.array([1.0, 0.0])
    for _ in range(iters):
        p = sigmoid(X @ w)
        g = X.T @ (p - y) + l2 * w
        H = X.T @ (X * (p * (1 - p))[:, None]) + l2 * np.eye(2)
        step = np.linalg.solve(H, g)
        w = w - step
        if np.max(np.abs(step)) < 1e-8:
            break
    return float(w[0]), float(w[1])


def fit_isotonic(p_raw, y):
    """Pool adjacent violators. Returns (x_knots, y_values), both increasing."""
    order = np.argsort(p_raw, kind='stable')
    x, t = np.asarray(p_raw, float)[order], np.asarray(y, float)[order]
    blocks = []                                  # [sum_y, count, x_min, x_max]
    for xi, yi in zip(x, t):
        blocks.append([yi, 1.0, xi, xi])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] >= blocks[-1][0] / blocks[-1][1]:
            s, c, lo, hi = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += c
            blocks[-1][3] = hi
    xs, ys = [], []
    for s, c, lo, hi in blocks:
        xs += [lo, hi]
        ys += [s / c, s / c]
    return xs, ys


@dataclass
class Calibrator:
    method: str = 'none'
    params: Dict = field(default_factory=dict)

    def apply(self, p_raw):
        p = _arr(p_raw)
        if self.method == 'none':
            out = p
        elif self.method == 'temperature':
            out = sigmoid(logit(p) / self.params['T'])
        elif self.method == 'platt':
            out = sigmoid(self.params['a'] * logit(p) + self.params['b'])
        elif self.method == 'isotonic':
            out = np.interp(p, self.params['x'], self.params['y'])
        else:
            raise ValueError(self.method)
        return np.clip(out, 0.01, 0.99)

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict) -> 'Calibrator':
        return cls(d['method'], d.get('params', {}))


def fit(method: str, p_raw, y) -> Calibrator:
    if method == 'none':
        return Calibrator('none')
    if method == 'temperature':
        return Calibrator('temperature', {'T': round(fit_temperature(p_raw, y), 5)})
    if method == 'platt':
        a, b = fit_platt(p_raw, y)
        return Calibrator('platt', {'a': round(a, 5), 'b': round(b, 5)})
    if method == 'isotonic':
        xs, ys = fit_isotonic(p_raw, y)
        return Calibrator('isotonic', {'x': [round(v, 6) for v in xs],
                                       'y': [round(v, 6) for v in ys]})
    raise ValueError(method)


def cross_validate(p_raw, y, groups, folds: int = 5) -> Dict[str, float]:
    """Mean held-out-fold Brier per method; folds split by seed so passes of one seed stay together."""
    p_raw, y, groups = np.asarray(p_raw, float), np.asarray(y, int), np.asarray(groups)
    uniq = np.unique(groups)
    fold_of = {g: i % folds for i, g in enumerate(uniq)}
    f = np.array([fold_of[g] for g in groups])
    out = {}
    for m in METHODS:
        scores = []
        for i in range(folds):
            tr, te = f != i, f == i
            if te.sum() == 0 or len(np.unique(y[tr])) < 2:
                continue
            scores.append(brier(fit(m, p_raw[tr], y[tr]).apply(p_raw[te]), y[te]))
        out[m] = round(float(np.mean(scores)), 5) if scores else float('inf')
    return out


def choose(p_raw, y, groups) -> (Calibrator, Dict[str, float]):
    cv = cross_validate(p_raw, y, groups)
    best = min(METHODS, key=lambda m: (cv[m], METHODS.index(m)))   # tie: simpler method
    return fit(best, p_raw, y), cv
