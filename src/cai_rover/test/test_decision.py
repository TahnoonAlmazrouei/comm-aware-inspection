"""Rover decision logic (M3). No ROS, no world: only messages go in."""
import pytest

from cai_rover.decision import (
    METHODS, LinkBelief, RoverBrain, RoverConfig, fixed_threshold)
from cai_rover.evidence_store import OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN, Evidence
from cai_rover.value_of_evidence import act_now, should_request

GOOD = LinkBelief('good', 0.02, 0.01, 0.0, 1_000_000.0)
DEGRADED = LinkBelief('degraded', 0.2, 0.3, 0.15, 64_000.0)
_seq = iter(range(1, 10_000))


def ev(route, obs, conf, capture=10.0):
    n = next(_seq)
    return Evidence(f'drone_1/{n}', 'drone_1', n, route, obs, conf, capture, capture + 0.1)


def brain(method='value_of_evidence', link=GOOD, **reports):
    b = RoverBrain(method, link)
    for route, (obs, conf) in reports.items():
        b.on_report(ev(route, obs, conf), now_s=10.2)
    return b


def test_unknown_method_is_refused():
    with pytest.raises(ValueError):
        RoverBrain('magic', GOOD)


def test_candidate_is_the_route_more_likely_clear_tie_route_a():
    assert brain(route_a=(OBS_CLEAR, 0.6), route_b=(OBS_CLEAR, 0.9)).candidate(12.0) == 'route_b'
    assert brain().candidate(12.0) == 'route_a'


@pytest.mark.parametrize('pa,pb', [(0.6, 0.4), (0.9, 0.2), (0.55, 0.5), (0.3, 0.1)])
def test_costs_make_act_now_go_on_the_more_likely_clear_route(pa, pb):
    b = brain()
    move, _ = act_now(pa, b.costs(pb))
    assert move == 'go'


def test_compact_only_never_requests_and_always_request_always_does():
    assert brain('compact_only').at_junction(28.0) is None
    req = brain('always_request', route_a=(OBS_CLEAR, 0.99)).at_junction(28.0)
    assert req is not None and req['request_id'] == 'rover_1/1'
    assert req['deadline_s'] > 28.0


def test_fixed_threshold():
    cfg = RoverConfig()
    x = brain('fixed_threshold').request_inputs(28.0)          # no evidence at all
    assert fixed_threshold(x, cfg)['request'] is True
    x = brain('fixed_threshold', route_a=(OBS_CLEAR, 0.7)).request_inputs(28.0)
    assert fixed_threshold(x, cfg)['request'] is True
    x = brain('fixed_threshold', route_a=(OBS_CLEAR, 0.85)).request_inputs(28.0)
    assert fixed_threshold(x, cfg)['request'] is False
    x = brain('fixed_threshold', route_a=(OBS_UNCERTAIN, 0.95)).request_inputs(28.0)
    assert fixed_threshold(x, cfg)['request'] is True


@pytest.mark.parametrize('link', [GOOD, DEGRADED])
@pytest.mark.parametrize('conf', [0.55, 0.7, 0.85, 0.97])
def test_value_method_is_exactly_your_rule(link, conf):
    b = brain('value_of_evidence', link, route_a=(OBS_CLEAR, conf), route_b=(OBS_CLEAR, 0.5))
    x = b.request_inputs(28.0)
    verdict = METHODS['value_of_evidence'](x, b.cfg)
    assert verdict['request'] == should_request(x.p_clear, x.offer, x.costs)


def test_degraded_link_makes_a_reply_less_likely_and_slower():
    g = brain(link=GOOD).request_inputs(28.0)
    d = brain(link=DEGRADED).request_inputs(28.0)
    assert d.p_reply < g.p_reply and d.expected_wait_s > g.expected_wait_s


def test_reply_changes_the_route():
    b = brain(route_a=(OBS_CLEAR, 0.7), route_b=(OBS_CLEAR, 0.6))
    req = b.at_junction(28.0) or {'request_id': 'none'}
    reply = ev('route_a', OBS_BLOCKED, 0.95, capture=29.0)
    b.on_report(reply, 29.2, deadline_s=31.0, request_id=req['request_id'])
    assert b.choose_route(29.2, 'reply received') == 'route_b'


def test_final_report_rover_finding_beats_drone():
    b = brain(route_a=(OBS_BLOCKED, 0.95))
    b.add_finding(60.0, 'route_a', 'clear')
    assert b.final_report(60.0)['route_a'] == {
        'label': 'clear', 'by': 'rover', 'evidence': 'rover_1 drove it'}


def test_final_report_needs_confident_fresh_drone_evidence():
    b = RoverBrain('compact_only', GOOD)
    b.on_report(ev('route_a', OBS_BLOCKED, 0.95, capture=100.0), 100.1)
    b.on_report(ev('route_b', OBS_CLEAR, 0.8, capture=100.0), 100.1)
    rep = b.final_report(110.0)
    assert rep['route_a']['label'] == 'blocked' and rep['route_a']['by'] == 'drone'
    assert rep['route_b']['label'] == 'unresolved'          # 0.8 < confirm_confidence 0.9
    assert b.final_report(300.0)['route_a']['label'] == 'unresolved'   # expired


def test_every_step_is_traced():
    b = brain('always_request', route_a=(OBS_CLEAR, 0.7))
    b.at_junction(28.0)
    b.choose_route(30.0, 'reply timeout')
    events = [e['event'] for e in b.trace]
    assert events == ['report_received', 'junction', 'request_sent', 'route_chosen']
    assert 'why' in b.trace[1] and 'inputs' in b.trace[1]
