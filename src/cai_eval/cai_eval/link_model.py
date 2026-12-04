"""Python port of the C++ FaultModel rules (cai_link_relay/src/fault_model.cpp) for the fast loop.

Same rules, same order: blackout -> drop -> bandwidth lane -> base delay + jitter -> duplicate.
It is NOT bit-identical to the C++ relay: Python's random.Random is a different generator from
std::mt19937_64, so the same seed gives different (but equally distributed) losses.
The Gazebo demo run uses the real C++ relay.
"""
import random
from dataclasses import dataclass, field
from typing import List, Tuple



@dataclass
class LinkProfile:
    name: str = 'ideal'
    base_delay_s: float = 0.0
    jitter_s: float = 0.0
    drop_prob: float = 0.0
    duplicate_prob: float = 0.0
    bandwidth_bps: float = 0.0
    blackouts: List[Tuple[float, float]] = field(default_factory=list)


# Values copied from cai_link_relay/config/link_*.yaml (ADR-0006: assumed, not measured).
# The blackout window is placed over the rover's junction decision (rover reaches J at 28 s).
PROFILES = {
    'good': LinkProfile('good', 0.02, 0.01, 0.0, 0.0, 1_000_000.0),
    'degraded': LinkProfile('degraded', 0.2, 0.3, 0.15, 0.05, 64_000.0),
    'blackout': LinkProfile('blackout', 0.2, 0.3, 0.15, 0.05, 64_000.0, [(26.0, 60.0)]),
}


class LinkModel:
    def __init__(self, profile: LinkProfile, seed: int):
        self.p = profile
        self.rng = random.Random(seed)
        self.link_free_at_s = 0.0
        self.stats = {'messages_sent': 0, 'messages_dropped': 0, 'messages_duplicated': 0,
                      'deliveries': 0, 'bytes_sent': 0, 'bytes_on_link': 0}

    def in_blackout(self, t: float) -> bool:
        return any(a <= t < b for a, b in self.p.blackouts)

    def schedule(self, send_s: float, nbytes: int) -> List[float]:
        """Delivery times of each copy; empty means lost."""
        s = self.stats
        s['messages_sent'] += 1
        s['bytes_sent'] += nbytes
        if self.in_blackout(send_s) or self.rng.random() < self.p.drop_prob:
            s['messages_dropped'] += 1
            return []
        tx = nbytes * 8 / self.p.bandwidth_bps if self.p.bandwidth_bps > 0 else 0.0
        start = max(send_s, self.link_free_at_s)
        self.link_free_at_s = start + tx
        out = [start + tx + self.p.base_delay_s + self.rng.uniform(0.0, self.p.jitter_s)]
        if self.rng.random() < self.p.duplicate_prob:
            out.append(start + tx + self.p.base_delay_s + self.rng.uniform(0.0, self.p.jitter_s))
            s['messages_duplicated'] += 1
        s['deliveries'] += len(out)
        s['bytes_on_link'] += nbytes * len(out)
        return out
