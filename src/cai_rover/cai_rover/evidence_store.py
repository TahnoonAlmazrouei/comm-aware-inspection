"""What the rover currently believes about each route, and why (ADR-0004).

Plain Python, no ROS: the ROS node and the M3 fast loop both call the same code.
Times are simulation seconds. The store never reads ground truth; it only sees messages.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional, Set

# Same numbers as cai_interfaces/msg/RouteReport.msg
OBS_UNKNOWN, OBS_CLEAR, OBS_BLOCKED, OBS_UNCERTAIN = 0, 1, 2, 3


@dataclass(frozen=True)
class Evidence:
    """One RouteReport as the rover received it (directly or inside an EvidenceReply)."""

    report_id: str          # "<source>/<sequence>"
    source: str
    sequence: int
    route_id: str
    observation: int        # OBS_*
    confidence: float       # [0, 1]
    capture_time_s: float   # header.stamp of the report: when it was SEEN, not sent
    received_time_s: float  # when the rover got it (logged in the trace, never used to rank)


class Outcome(Enum):
    STORED = 'stored'              # became the current evidence for its route
    DUPLICATE = 'duplicate'        # report_id seen before: ignored
    NOT_NEWER = 'not_newer'        # older capture, or same capture and not more confident
    STALE = 'stale'                # already expired when it arrived


@dataclass(frozen=True)
class OfferResult:
    outcome: Outcome
    late: bool = False   # arrived after the request's deadline (logged; still stored if fresh)
    gap: int = 0         # sequence numbers skipped from this source (logged only)


class EvidenceStore:
    """Keeps at most one piece of evidence per route.

    Rules (ADR-0004): ignore repeated report_ids; newer capture wins; equal capture -> higher
    confidence wins, ties keep the existing one; expiry is decided here from capture time and a
    validity window per observation type, never carried in the message.
    """

    def __init__(self, validity_s: Dict[int, float]):
        for obs, window in validity_s.items():
            if window < 0:
                raise ValueError(f'validity window for observation {obs} must be >= 0')
        self._validity_s = dict(validity_s)
        self._current: Dict[str, Evidence] = {}
        self._seen: Set[str] = set()
        self._last_seq: Dict[str, int] = {}

    def is_expired(self, ev: Evidence, now_s: float) -> bool:
        window = self._validity_s.get(ev.observation, 0.0)  # unknown type: expires at once
        return now_s - ev.capture_time_s > window

    def offer(self, ev: Evidence, now_s: float,
              deadline_s: Optional[float] = None) -> OfferResult:
        late = deadline_s is not None and now_s > deadline_s
        if ev.report_id in self._seen:
            return OfferResult(Outcome.DUPLICATE, late)
        self._seen.add(ev.report_id)

        gap = 0
        last = self._last_seq.get(ev.source)
        if last is not None and ev.sequence > last + 1:
            gap = ev.sequence - last - 1
        if last is None or ev.sequence > last:
            self._last_seq[ev.source] = ev.sequence

        if self.is_expired(ev, now_s):
            return OfferResult(Outcome.STALE, late, gap)

        old = self._current.get(ev.route_id)
        if old is not None and not self._expired_or_beaten(old, ev, now_s):
            return OfferResult(Outcome.NOT_NEWER, late, gap)
        self._current[ev.route_id] = ev
        return OfferResult(Outcome.STORED, late, gap)

    def current(self, route_id: str, now_s: float) -> Optional[Evidence]:
        """Fresh evidence for the route, or None (missing or expired means unresolved)."""
        ev = self._current.get(route_id)
        if ev is None or self.is_expired(ev, now_s):
            return None
        return ev

    def _expired_or_beaten(self, old: Evidence, new: Evidence, now_s: float) -> bool:
        if self.is_expired(old, now_s):
            return True
        if new.capture_time_s != old.capture_time_s:
            return new.capture_time_s > old.capture_time_s
        return new.confidence > old.confidence
