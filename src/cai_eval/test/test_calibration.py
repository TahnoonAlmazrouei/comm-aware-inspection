"""M7 calibration: metrics and the four maps on data with a known answer."""
import numpy as np

from cai_eval import calibration as C


def synth(n=4000, T=3.0, bias=0.0, seed=0):
    """True P(blocked) q; the 'VLM' reports sigmoid(T*logit(q) + bias): overconfident if T > 1."""
    rng = np.random.default_rng(seed)
    q = rng.uniform(0.02, 0.98, n)
    y = (rng.uniform(size=n) < q).astype(int)
    raw = C.sigmoid(T * C.logit(q) + bias)
    return raw, y, np.arange(n) // 4


def test_perfectly_calibrated_has_small_ece():
    raw, y, _ = synth(T=1.0)
    assert C.ece(raw, y) < 0.03


def test_overconfident_has_large_ece_and_temperature_fixes_it():
    raw, y, _ = synth(T=3.0)
    assert C.ece(raw, y) > 0.1
    T = C.fit_temperature(raw, y)
    assert 2.4 < T < 3.6
    cal = C.fit('temperature', raw, y)
    assert C.ece(cal.apply(raw), y) < 0.03
    assert C.brier(cal.apply(raw), y) < C.brier(raw, y)


def test_platt_fixes_a_yes_bias():
    raw, y, _ = synth(T=1.0, bias=1.5)
    a, b = C.fit_platt(raw, y)
    assert abs(a - 1.0) < 0.2 and abs(b + 1.5) < 0.3


def test_isotonic_is_monotone_and_never_flips_order():
    raw, y, _ = synth(T=2.0)
    cal = C.fit('isotonic', raw, y)
    xs = np.linspace(0, 1, 101)
    out = cal.apply(xs)
    assert np.all(np.diff(out) >= -1e-12)


def test_cross_validation_rejects_no_calibration_when_overconfident():
    raw, y, g = synth(T=4.0)
    cal, cv = C.choose(raw, y, g)
    assert cal.method != 'none' and cv['none'] > cv[cal.method]


def test_round_trip():
    raw, y, _ = synth()
    for m in C.METHODS:
        cal = C.fit(m, raw, y)
        again = C.Calibrator.from_dict(cal.to_dict())
        assert np.allclose(cal.apply(raw[:50]), again.apply(raw[:50]))


def test_reliability_bins_count_everything():
    raw, y, _ = synth(n=500)
    assert sum(r['n'] for r in C.reliability(raw, y)) == 500
