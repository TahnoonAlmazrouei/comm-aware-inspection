"""Synthetic drone observations (ADR-0005): the true route status passed through a noise model.

This is the "world" side: it may use the truth. The rover only ever receives its output.
Labelled "synthetic fixture" in every result. Numbers below are assumptions, not measurements.

Per seed and route, a visibility v in [0.2, 1] (smoke, dust, shadows) is drawn once.
Survey pass (drone flying its loop):
  P(uncertain)           = 0.5 * (1 - v)
  P(wrong | not uncert.) = 0.05 + 0.30 * (1 - v)
  confidence             = 1 - P(wrong) + N(0, 0.05), clipped to [0.5, 0.99]
                           (calibrated on average, but not per report)
Focused reply (drone answers a request with a close look): P(wrong) = 0.05, never uncertain,
  confidence = 0.95 + N(0, 0.03), clipped to [0.5, 0.99].
"""
import random

OBS_CLEAR, OBS_BLOCKED, OBS_UNCERTAIN = 1, 2, 3
VIS_RANGE = (0.2, 1.0)
FOCUSED_WRONG = 0.05


def visibility(seed: int, routes=('route_a', 'route_b')) -> dict:
    """Per-route visibility v in [0.2, 1]. M7: the VLM frames get haze from the same v."""
    vis_rng = random.Random(seed * 1000 + 1)
    return {r: vis_rng.uniform(*VIS_RANGE) for r in sorted(routes)}


def _clip(x, lo=0.5, hi=0.99):
    return max(lo, min(hi, x))


class DroneFixture:
    def __init__(self, seed: int, truth_blocked: dict):
        self.truth = dict(truth_blocked)            # route_id -> bool
        self.visibility = visibility(seed, self.truth)
        # Separate streams: survey reports stay identical whatever the method requests.
        self.survey_rng = random.Random(seed * 1000 + 2)
        self.focus_rng = random.Random(seed * 1000 + 3)

    def _obs(self, route, wrong):
        blocked = self.truth[route] != wrong
        return OBS_BLOCKED if blocked else OBS_CLEAR

    def survey(self, route):
        rng, v = self.survey_rng, self.visibility[route]
        p_unc = 0.5 * (1 - v)
        p_wrong = 0.05 + 0.30 * (1 - v)
        # Always draw the same number of values, so one route never shifts another's draws.
        u_unc, u_wrong, noise = rng.random(), rng.random(), rng.gauss(0.0, 0.05)
        if u_unc < p_unc:
            return OBS_UNCERTAIN, round(_clip(0.5 + noise), 3)
        return self._obs(route, u_wrong < p_wrong), round(_clip(1 - p_wrong + noise), 3)

    def focused(self, route):
        rng = self.focus_rng
        u_wrong, noise = rng.random(), rng.gauss(0.0, 0.03)
        return self._obs(route, u_wrong < FOCUSED_WRONG), round(_clip(0.95 + noise), 3)
