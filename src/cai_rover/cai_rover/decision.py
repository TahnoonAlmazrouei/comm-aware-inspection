"""The rover's decisions at junction J (M3). Plain Python, no ROS.

The ROS node and the fast loop both drive this class, so every method in the results table runs
the same code. The rover only knows: the public road map (lengths below), the nominal link
profile, and the messages in its EvidenceStore. It never sees the true state of a route.

One mission, as the rover sees it:
  1. Reports arrive at any time            -> on_report()
  2. Rover reaches J                       -> at_junction(): ask the drone or not (the METHOD)
  3. Reply arrives, or the wait times out  -> choose_route(): GO the candidate or DETOUR
  4. Driving confirms what the rover saw   -> add_finding()
  5. Deadline                              -> final_report(): clear / blocked / unresolved
"""
from dataclasses import asdict, dataclass
from typing import Callable, Dict, List, Optional

from cai_rover.evidence_store import (
    OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN, Evidence, EvidenceStore)
from cai_rover.value_of_evidence import (
    Costs, RequestOffer, act_now, belief_clear, request_cost_s, should_request,
    value_of_evidence)

ROUTES = ('route_a', 'route_b')


@dataclass(frozen=True)
class RoverConfig:
    """Rover-side assumptions. Every number here is a stated assumption, not a measurement."""

    speed_mps: float = 0.5           # scripted rover speed (rover_path_node.py)
    entry_leg_m: float = 4.32        # J -> corridor entry (routes.py)
    corridor_m: float = 12.0         # corridor length (routes.py)
    exit_leg_m: float = 4.32         # corridor exit -> P (routes.py)
    stop_distance_m: float = 1.0     # lidar stop distance (rover_path_node.py)
    reply_accuracy: float = 0.9      # what the rover ASSUMES a focused drone reply is worth
    drone_response_s: float = 1.0    # drone turns a request into a reply
    request_bytes: int = 90
    reply_bytes: int = 160
    seconds_per_byte: float = 0.001  # comm budget exchange rate: 1 kB "costs" 1 s
    threshold: float = 0.8           # fixed-threshold baseline
    confirm_confidence: float = 0.9  # drone-only evidence counts as confirmed at or above this
    validity_s: Optional[Dict[int, float]] = None  # per observation type (ADR-0004)

    def validity(self) -> Dict[int, float]:
        return self.validity_s or {OBS_CLEAR: 60.0, OBS_BLOCKED: 120.0, OBS_UNCERTAIN: 30.0}

    def route_length_m(self) -> float:
        return self.entry_leg_m + self.corridor_m + self.exit_leg_m

    def blocked_entry_s(self) -> float:
        """Expected time lost driving into a blocked route: to the debris and back.

        The rover does not know where debris is, so it assumes the middle of the corridor.
        """
        one_way = self.entry_leg_m + self.corridor_m / 2 - self.stop_distance_m
        return 2 * one_way / self.speed_mps


@dataclass(frozen=True)
class LinkBelief:
    """What the rover assumes about the link, from the NOMINAL profile (it cannot see blackouts)."""

    name: str
    base_delay_s: float
    jitter_s: float
    drop_prob: float
    bandwidth_bps: float

    def one_way_s(self, nbytes: int, worst: bool = False) -> float:
        tx = nbytes * 8 / self.bandwidth_bps if self.bandwidth_bps > 0 else 0.0
        return self.base_delay_s + (self.jitter_s if worst else self.jitter_s / 2) + tx


@dataclass(frozen=True)
class RequestInputs:
    """Everything a method may look at when deciding whether to ask. Also the LLM's input (M4)."""

    now_s: float
    route_id: str                # candidate route: the one the rover would try first
    observation: Optional[int]   # current evidence for it, None if missing or expired
    confidence: Optional[float]
    age_s: Optional[float]
    p_clear: float               # belief that the candidate is clear
    p_clear_other: float         # belief that the other route is clear
    link: str
    p_reply: float
    expected_wait_s: float
    timeout_s: float
    bytes: int
    costs: Costs
    offer: RequestOffer


# A method answers one question: request evidence now or not, and why (for the trace).
Method = Callable[[RequestInputs, RoverConfig], Dict]


def never_request(x: RequestInputs, cfg: RoverConfig) -> Dict:
    return {'request': False, 'why': 'compact alerts only: never requests'}


def fixed_threshold(x: RequestInputs, cfg: RoverConfig) -> Dict:
    if x.observation not in (OBS_CLEAR, OBS_BLOCKED):
        return {'request': True, 'why': 'no usable evidence for the candidate route'}
    if x.confidence < cfg.threshold:
        return {'request': True, 'why': f'confidence {x.confidence:.2f} < {cfg.threshold}'}
    return {'request': False, 'why': f'confidence {x.confidence:.2f} >= {cfg.threshold}'}


def value_rule(x: RequestInputs, cfg: RoverConfig) -> Dict:
    voe = value_of_evidence(x.p_clear, x.offer, x.costs)
    cost = request_cost_s(x.offer)
    ask = should_request(x.p_clear, x.offer, x.costs)
    return {'request': ask, 'value_s': round(voe, 3), 'cost_s': round(cost, 3),
            'why': f'value {voe:.2f} s {">" if ask else "<="} cost {cost:.2f} s'}


def always_request(x: RequestInputs, cfg: RoverConfig) -> Dict:
    return {'request': True, 'why': 'always requests (upper bound on bytes)'}


def llm(x: RequestInputs, cfg: RoverConfig) -> Dict:
    """M4: a local LLM decides; schema + fallback in llm_schema.py, client in llm_arm.py."""
    from cai_rover.llm_arm import llm_decide   # imported on first use: no LLM code otherwise
    return llm_decide(x, cfg)


METHODS: Dict[str, Method] = {
    'compact_only': never_request,
    'fixed_threshold': fixed_threshold,
    'value_of_evidence': value_rule,
    'always_request': always_request,
    'llm': llm,
}


class RoverBrain:
    """Decision state of one rover for one mission. Appends every step to self.trace."""

    def __init__(self, method: str, link: LinkBelief, cfg: RoverConfig = RoverConfig(),
                 name: str = 'rover_1'):
        if method not in METHODS:
            raise ValueError(f'unknown method {method!r}; known: {sorted(METHODS)}')
        self.method, self.link, self.cfg, self.name = method, link, cfg, name
        self.store = EvidenceStore(cfg.validity())
        self.trace: List[Dict] = []
        self.findings: Dict[str, Dict] = {}   # what the rover itself confirmed by driving
        self.pending_request: Optional[Dict] = None
        self._req_seq = 0

    # ------------------------------------------------------------------ messages
    def on_report(self, ev: Evidence, now_s: float, deadline_s: Optional[float] = None,
                  request_id: str = '') -> str:
        res = self.store.offer(ev, now_s, deadline_s)
        self.log(now_s, 'report_received', report_id=ev.report_id, route_id=ev.route_id,
                 observation=ev.observation, confidence=round(ev.confidence, 3),
                 capture_time_s=round(ev.capture_time_s, 3), outcome=res.outcome.value,
                 late=res.late, gap=res.gap, request_id=request_id)
        answered = (self.pending_request is not None
                    and request_id == self.pending_request['request_id'])
        return 'answered' if answered else res.outcome.value

    # ------------------------------------------------------------------ junction
    def beliefs(self, now_s: float) -> Dict[str, float]:
        return {r: belief_clear(self.store.current(r, now_s)) for r in ROUTES}

    def candidate(self, now_s: float) -> str:
        p = self.beliefs(now_s)
        return 'route_a' if p['route_a'] >= p['route_b'] else 'route_b'

    def request_inputs(self, now_s: float) -> RequestInputs:
        p = self.beliefs(now_s)
        cand = self.candidate(now_s)
        other = [r for r in ROUTES if r != cand][0]
        ev = self.store.current(cand, now_s)
        p_one = 1.0 - self.link.drop_prob
        rtt = (self.link.one_way_s(self.cfg.request_bytes)
               + self.cfg.drone_response_s + self.link.one_way_s(self.cfg.reply_bytes))
        timeout = (self.link.one_way_s(self.cfg.request_bytes, worst=True)
                   + self.cfg.drone_response_s
                   + self.link.one_way_s(self.cfg.reply_bytes, worst=True) + 1.0)
        p_reply = p_one * p_one
        wait = p_reply * rtt + (1 - p_reply) * timeout
        nbytes = self.cfg.request_bytes + self.cfg.reply_bytes
        costs = self.costs(p[other])
        offer = RequestOffer(accuracy=self.cfg.reply_accuracy, p_reply=p_reply, wait_s=wait,
                             bytes=nbytes, seconds_per_byte=self.cfg.seconds_per_byte)
        return RequestInputs(
            now_s=now_s, route_id=cand,
            observation=None if ev is None else ev.observation,
            confidence=None if ev is None else ev.confidence,
            age_s=None if ev is None else now_s - ev.capture_time_s,
            p_clear=p[cand], p_clear_other=p[other], link=self.link.name, p_reply=p_reply,
            expected_wait_s=wait, timeout_s=timeout, bytes=nbytes, costs=costs, offer=offer)

    def costs(self, p_other_clear: float) -> Costs:
        """Regret of each wrong move about the candidate, compared with knowing its true state.

        Both routes are equally long, and the rover tries the other route after a blocked one.
        GO into a blocked candidate: it loses B = blocked_entry_s, unless the other route is
          blocked too (then it would have lost B there anyway): regret P(other clear) * B.
        DETOUR although the candidate was clear: it loses B if the other route is blocked:
          regret P(other blocked) * B.
        With these, act_now() picks the route more likely to be clear, as it should.
        """
        b = self.cfg.blocked_entry_s()
        return Costs(blocked_entry_s=p_other_clear * b,
                     needless_detour_s=(1.0 - p_other_clear) * b)

    def at_junction(self, now_s: float) -> Optional[Dict]:
        """Ask the method. Returns the request to send, or None to decide right away."""
        x = self.request_inputs(now_s)
        verdict = METHODS[self.method](x, self.cfg)
        return self.apply_junction_decision(x, verdict, self.method)

    def apply_junction_decision(self, x: RequestInputs, verdict: Dict,
                                method_label: str) -> Optional[Dict]:
        """Apply and record a policy verdict from these junction inputs."""
        now_s = x.now_s
        inputs = asdict(x)
        inputs['costs'] = asdict(x.costs)
        inputs.pop('offer')
        self.log(now_s, 'junction', method=method_label, inputs=_rounded(inputs), **verdict)
        if not verdict['request']:
            return None
        self._req_seq += 1
        req = {'request_id': f'{self.name}/{self._req_seq}', 'requester': self.name,
               'sequence': self._req_seq, 'route_id': x.route_id,
               'about_report_id': '' if x.observation is None else
               self.store.current(x.route_id, now_s).report_id,
               'kind': 'compact_update', 'sent_s': now_s,
               'deadline_s': now_s + x.timeout_s, 'bytes': self.cfg.request_bytes}
        self.pending_request = req
        self.log(now_s, 'request_sent', **req)
        return req

    def choose_route(self, now_s: float, why: str) -> str:
        """GO the candidate or DETOUR to the other, from whatever evidence is fresh now."""
        p = self.beliefs(now_s)
        cand = self.candidate(now_s)
        other = [r for r in ROUTES if r != cand][0]
        move, loss = act_now(p[cand], self.costs(p[other]))
        route = cand if move == 'go' else other
        self.log(now_s, 'route_chosen', trigger=why, candidate=cand, move=move,
                 expected_loss_s=round(loss, 3), route_id=route,
                 beliefs={k: round(v, 3) for k, v in p.items()})
        self.pending_request = None
        return route

    # ------------------------------------------------------------------ results
    def add_finding(self, now_s: float, route_id: str, status: str) -> None:
        self.findings[route_id] = {'status': status, 'time_s': round(now_s, 3)}
        self.log(now_s, 'rover_confirmed', route_id=route_id, status=status)

    def final_report(self, now_s: float) -> Dict[str, Dict]:
        """One label per route: the rover's own finding, else confident fresh drone evidence."""
        out = {}
        for r in ROUTES:
            if r in self.findings:
                out[r] = {'label': self.findings[r]['status'], 'by': 'rover',
                          'evidence': f'{self.name} drove it'}
                continue
            ev = self.store.current(r, now_s)
            if (ev is not None and ev.observation in (OBS_CLEAR, OBS_BLOCKED)
                    and ev.confidence >= self.cfg.confirm_confidence):
                out[r] = {'label': 'clear' if ev.observation == OBS_CLEAR else 'blocked',
                          'by': 'drone', 'evidence': ev.report_id}
            else:
                out[r] = {'label': 'unresolved', 'by': None,
                          'evidence': None if ev is None else ev.report_id}
        self.log(now_s, 'final_report', report=out)
        return out

    def log(self, now_s: float, event: str, **fields) -> None:
        self.trace.append({'t': round(now_s, 3), 'who': self.name, 'event': event, **fields})


def _rounded(d):
    if isinstance(d, dict):
        return {k: _rounded(v) for k, v in d.items()}
    if isinstance(d, float):
        return round(d, 4)
    return d
