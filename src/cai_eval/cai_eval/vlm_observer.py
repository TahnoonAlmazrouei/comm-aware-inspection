"""M7: the drone's observer in the fast loop, backed by real VLM answers on Gazebo frames.

Same interface as fixture.DroneFixture: survey(route) and focused(route) -> (observation,
confidence). The VLM ran offline once per frame (vlm_observe.py); vlm_calibrate.py wrote a table of
raw P(blocked) plus the calibration map fitted on seeds 0-99. Here we only look answers up, so the
fast loop stays fast and every method sees exactly the same drone answers.

  p = calibrated P(blocked);  confidence = max(p, 1 - p), clipped to [0.5, 0.99] like the fixture
  confidence < UNCERTAIN_BELOW  -> OBS_UNCERTAIN  ("I can't tell")
  else p >= 0.5 -> OBS_BLOCKED, otherwise OBS_CLEAR
  VLM fallback (no yes/no token) -> OBS_UNCERTAIN, 0.5

The k-th survey pass of a route uses frame k (pass 4+ reuses frames: the mission has at most 4).
No ground truth here: the table holds only answers.
"""
import json
from typing import Dict, Optional, Tuple

from cai_eval.calibration import Calibrator
from cai_eval.fixture import OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN

UNCERTAIN_BELOW = 0.6
LABEL = 'simulated (Gazebo renders + synthetic haze, zero-shot VLM observer, calibrated)'


def key(seed: int, route: str, kind: str, k: int) -> str:
    return f'{seed}/{route}/{kind}/{k}'


class VlmTable:
    """Raw answers + calibration map, as written by vlm_calibrate.py."""

    def __init__(self, entries: Dict[str, Dict], calibrator: Calibrator, meta: Optional[Dict] = None):
        self.entries = entries
        self.cal = calibrator
        self.meta = meta or {}
        self.passes = {'survey': 1 + max((int(k.split('/')[3]) for k in entries if '/survey/' in k),
                                         default=0),
                       'focused': 1 + max((int(k.split('/')[3]) for k in entries if '/focused/' in k),
                                          default=0)}

    @classmethod
    def load(cls, path: str) -> 'VlmTable':
        with open(path) as f:
            d = json.load(f)
        return cls(d['entries'], Calibrator.from_dict(d['calibrator']), d.get('meta'))

    def seeds(self):
        return sorted({int(k.split('/')[0]) for k in self.entries})

    def p_blocked(self, seed: int, route: str, kind: str, k: int) -> Optional[float]:
        e = self.entries.get(key(seed, route, kind, k % self.passes[kind]))
        if e is None or e.get('fallback'):
            return None
        return float(self.cal.apply([e['p_raw']])[0])


def to_report(p: Optional[float]) -> Tuple[int, float]:
    if p is None:
        return OBS_UNCERTAIN, 0.5
    conf = round(max(0.5, min(0.99, max(p, 1 - p))), 3)
    if conf < UNCERTAIN_BELOW:
        return OBS_UNCERTAIN, conf
    return (OBS_BLOCKED if p >= 0.5 else OBS_CLEAR), conf


class VlmObserver:
    def __init__(self, seed: int, table: VlmTable):
        self.seed, self.table = seed, table
        self.n = {'survey': {}, 'focused': {}}

    def _next(self, kind, route):
        k = self.n[kind].get(route, 0)
        self.n[kind][route] = k + 1
        return to_report(self.table.p_blocked(self.seed, route, kind, k))

    def survey(self, route):
        return self._next('survey', route)

    def focused(self, route):
        return self._next('focused', route)
