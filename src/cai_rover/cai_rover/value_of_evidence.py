"""Value-of-evidence rule: should the rover ask the drone for more evidence before deciding at J?

YOUR PIECE (M3). Spec: docs/lessons/m3-voe-spec.md. Tests: test/test_value_of_evidence.py.
Plain Python, no ROS: the decision node and the fast loop both call these functions.

Everything is measured in SECONDS of mission time ("loss" = time the rover wastes).
The rover only uses what it has received; it never sees the true state of a route.
"""
from dataclasses import dataclass
from typing import Optional, Tuple

from cai_rover.evidence_store import OBS_BLOCKED, OBS_CLEAR, Evidence

GO = 'go'          # drive (and so inspect) the route in question
DETOUR = 'detour'  # take the other route instead


@dataclass(frozen=True)
class Costs:
    """Time lost by a wrong move at J."""

    blocked_entry_s: float    # drove into the route and it was blocked: reach debris, back out, detour
    needless_detour_s: float  # detoured, but the route was clear: the longer way round


@dataclass(frozen=True)
class RequestOffer:
    """What a request for evidence would give and cost, as the rover expects it."""

    accuracy: float           # P(the reply's observation is correct), 0.5..1
    p_reply: float            # P(the reply arrives before the decision deadline), 0..1
    wait_s: float             # time the rover waits at J for the reply
    bytes: int                # request + reply bytes on the link
    seconds_per_byte: float   # exchange rate: how many seconds one byte "costs"


# ---------------------------------------------------------------- step 1
def belief_clear(ev: Optional[Evidence]) -> float:
    """P(route is clear) from the rover's current evidence.

    CLEAR with confidence c   -> c
    BLOCKED with confidence c -> 1 - c
    anything else, or None    -> 0.5   (no usable evidence: a coin flip)
    """
    if ev is None:                    # no message at all
        return 0.5
    if ev.observation == OBS_CLEAR:   # drone says clear
        return ev.confidence
    if ev.observation == OBS_BLOCKED: # drone says blocked
        return 1.0 - ev.confidence
    return 0.5                        # "uncertain" or "unknown"


# ---------------------------------------------------------------- step 2
def act_now(p_clear: float, costs: Costs) -> Tuple[str, float]:
    """Best move without more evidence, and its expected loss in seconds.

    loss(GO)     = (1 - p_clear) * blocked_entry_s
    loss(DETOUR) = p_clear * needless_detour_s
    Return (GO, loss) or (DETOUR, loss) for the smaller loss. A tie returns GO.
    """
    loss_go = (1.0 - p_clear) * costs.blocked_entry_s
    loss_detour = p_clear * costs.needless_detour_s
    if loss_go <= loss_detour:        # "<=" so a tie means GO
        return GO, loss_go
    return DETOUR, loss_detour


# ---------------------------------------------------------------- step 3
def posterior_clear(p_clear: float, says_clear: bool, accuracy: float) -> float:
    """Bayes: P(route clear | the drone's reply says clear / says blocked).

    If the reply is impossible under the belief (its probability is 0), return p_clear unchanged.
    """
    if says_clear:
        top = p_clear * accuracy                      # clear AND drone says clear
        bottom = top + (1.0 - p_clear) * (1.0 - accuracy)   # + blocked AND drone wrongly says clear
    else:
        top = p_clear * (1.0 - accuracy)              # clear AND drone wrongly says blocked
        bottom = top + (1.0 - p_clear) * accuracy     # + blocked AND drone says blocked
    if bottom == 0.0:                                 # impossible answer: don't divide by zero
        return p_clear
    return top / bottom

def loss_after_reply(p_clear: float, accuracy: float, costs: Costs) -> float:
    """Expected loss if a reply arrives, BEFORE knowing what it will say.

    Sum over the two possible replies: P(reply) * loss of the best move after that reply.
    """
    p_says_clear = p_clear * accuracy + (1.0 - p_clear) * (1.0 - accuracy)
    p_says_blocked = 1.0 - p_says_clear
    _, loss_if_clear = act_now(posterior_clear(p_clear, True, accuracy), costs)
    _, loss_if_blocked = act_now(posterior_clear(p_clear, False, accuracy), costs)
    return p_says_clear * loss_if_clear + p_says_blocked * loss_if_blocked

# ---------------------------------------------------------------- step 4
def value_of_evidence(p_clear: float, offer: RequestOffer, costs: Costs) -> float:
    """Expected seconds saved by asking (benefit only, costs not subtracted).

    = p_reply * (loss of acting now - loss after a reply)
    """
    _, loss_now = act_now(p_clear, costs)
    saved = loss_now - loss_after_reply(p_clear, offer.accuracy, costs)
    return offer.p_reply * saved

def request_cost_s(offer: RequestOffer) -> float:
    """What asking costs, in seconds: wait_s + bytes * seconds_per_byte."""
    return offer.wait_s + offer.bytes * offer.seconds_per_byte

def should_request(p_clear: float, offer: RequestOffer, costs: Costs) -> bool:
    """The rule: request only if value_of_evidence > request_cost_s (strictly)."""
    return value_of_evidence(p_clear, offer, costs) > request_cost_s(offer)