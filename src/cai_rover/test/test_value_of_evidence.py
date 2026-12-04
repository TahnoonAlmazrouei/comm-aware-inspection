"""Tests for the value-of-evidence rule (spec: docs/lessons/m3-voe-spec.md).

Run one step at a time:  python3 -m pytest test/test_value_of_evidence.py -k step1 -v
Worked example used throughout: blocked_entry 40 s, needless_detour 15 s, drone accuracy 0.9.
"""
import pytest

from cai_rover.evidence_store import OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN, OBS_UNKNOWN, Evidence
from cai_rover.value_of_evidence import (
    DETOUR, GO, Costs, RequestOffer, act_now, belief_clear, loss_after_reply, posterior_clear,
    request_cost_s, should_request, value_of_evidence)

COSTS = Costs(blocked_entry_s=40.0, needless_detour_s=15.0)


def ev(obs, conf):
    return Evidence('drone_1/1', 'drone_1', 1, 'route_a', obs, conf, 10.0, 10.2)


def offer(p_reply=1.0, accuracy=0.9, wait_s=2.0, nbytes=200, s_per_byte=0.001):
    return RequestOffer(accuracy=accuracy, p_reply=p_reply, wait_s=wait_s, bytes=nbytes,
                        seconds_per_byte=s_per_byte)


# ------------------------------------------------------------ step 1: belief
def test_step1_clear_report_gives_its_confidence():
    assert belief_clear(ev(OBS_CLEAR, 0.8)) == pytest.approx(0.8)


def test_step1_blocked_report_gives_one_minus_confidence():
    assert belief_clear(ev(OBS_BLOCKED, 0.8)) == pytest.approx(0.2)


@pytest.mark.parametrize('obs', [OBS_UNCERTAIN, OBS_UNKNOWN])
def test_step1_uncertain_or_unknown_is_a_coin_flip(obs):
    assert belief_clear(ev(obs, 0.9)) == pytest.approx(0.5)


def test_step1_no_evidence_is_a_coin_flip():
    # Missing or expired evidence: EvidenceStore.current() returned None.
    assert belief_clear(None) == pytest.approx(0.5)


# ------------------------------------------------------------ step 2: act now
def test_step2_unsure_rover_detours_because_a_blocked_entry_costs_more():
    assert act_now(0.5, COSTS) == (DETOUR, pytest.approx(7.5))  # go 20 s vs detour 7.5 s


def test_step2_confident_rover_goes():
    assert act_now(0.95, COSTS) == (GO, pytest.approx(2.0))  # go 2 s vs detour 14.25 s


def test_step2_tie_goes():
    # blocked_entry 30, needless_detour 10, p 0.75: go 0.25*30 = 7.5 = detour 0.75*10
    assert act_now(0.75, Costs(30.0, 10.0)) == (GO, pytest.approx(7.5))


# ------------------------------------------------------------ step 3: after a reply
def test_step3_says_clear_raises_belief():
    assert posterior_clear(0.5, True, 0.9) == pytest.approx(0.9)


def test_step3_says_blocked_lowers_belief():
    assert posterior_clear(0.5, False, 0.9) == pytest.approx(0.1)


def test_step3_bayes_with_a_strong_prior():
    # 0.95*0.1 / (0.95*0.1 + 0.05*0.9) = 0.095 / 0.14
    assert posterior_clear(0.95, False, 0.9) == pytest.approx(0.095 / 0.14)


def test_step3_useless_drone_changes_nothing():
    assert posterior_clear(0.7, True, 0.5) == pytest.approx(0.7)
    assert posterior_clear(0.7, False, 0.5) == pytest.approx(0.7)


def test_step3_impossible_reply_keeps_belief():
    # Certain it is clear, perfect drone, reply says blocked: probability 0, no division by zero.
    assert posterior_clear(1.0, False, 1.0) == pytest.approx(1.0)


def test_step3_loss_after_reply_worked_example():
    # says clear (P 0.5) -> p 0.9 -> GO, loss 4.0; says blocked (P 0.5) -> p 0.1 -> DETOUR, 1.5
    assert loss_after_reply(0.5, 0.9, COSTS) == pytest.approx(2.75)


def test_step3_loss_after_reply_strong_prior():
    assert loss_after_reply(0.95, 0.9, COSTS) == pytest.approx(1.625)  # 0.86*0.233 + 0.14*10.18


# ------------------------------------------------------------ step 4: the rule
def test_step4_value_with_a_perfect_link():
    assert value_of_evidence(0.5, offer(p_reply=1.0), COSTS) == pytest.approx(4.75)


def test_step4_value_shrinks_when_the_reply_may_be_lost():
    # degraded link: request and reply each survive with 0.85
    assert value_of_evidence(0.5, offer(p_reply=0.85 ** 2), COSTS) == pytest.approx(4.75 * 0.7225)


def test_step4_value_is_zero_if_no_reply_can_arrive():
    assert value_of_evidence(0.5, offer(p_reply=0.0), COSTS) == pytest.approx(0.0)


def test_step4_value_is_zero_for_a_useless_drone():
    assert value_of_evidence(0.5, offer(accuracy=0.5), COSTS) == pytest.approx(0.0)


@pytest.mark.parametrize('p', [0.0, 0.1, 0.27, 0.5, 0.8, 0.99, 1.0])
def test_step4_evidence_never_has_negative_value(p):
    assert value_of_evidence(p, offer(), COSTS) >= -1e-9


def test_step4_request_cost():
    assert request_cost_s(offer(wait_s=2.0, nbytes=200, s_per_byte=0.001)) == pytest.approx(2.2)


def test_step4_unsure_rover_asks():
    assert should_request(0.5, offer(), COSTS) is True  # 4.75 > 2.2


def test_step4_confident_rover_does_not_ask():
    assert should_request(0.95, offer(), COSTS) is False  # 0.375 < 2.2


def test_step4_long_wait_is_not_worth_it():
    assert should_request(0.5, offer(wait_s=10.0), COSTS) is False  # 4.75 < 10.2


def test_step4_free_but_useless_request_does_not_ask():
    # value 0, cost 0: "strictly greater" means no request
    assert should_request(0.5, offer(p_reply=0.0, wait_s=0.0, nbytes=0), COSTS) is False
