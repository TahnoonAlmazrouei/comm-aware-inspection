"""Evidence store rules from ADR-0004. Times are simulation seconds."""
import pytest

from cai_rover.evidence_store import (
    OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN, Evidence, EvidenceStore, Outcome)

VALIDITY = {OBS_CLEAR: 60.0, OBS_BLOCKED: 120.0, OBS_UNCERTAIN: 30.0}


def ev(seq, capture, obs=OBS_CLEAR, conf=0.8, route='route_a', source='drone_1', received=None):
    return Evidence(f'{source}/{seq}', source, seq, route, obs, conf, capture,
                    capture if received is None else received)


def test_duplicate_report_id_is_ignored():
    store = EvidenceStore(VALIDITY)
    assert store.offer(ev(1, 10.0), now_s=10.5).outcome is Outcome.STORED
    assert store.offer(ev(1, 10.0), now_s=11.0).outcome is Outcome.DUPLICATE


def test_duplicate_is_ignored_even_if_it_was_rejected_the_first_time():
    store = EvidenceStore(VALIDITY)
    store.offer(ev(2, 20.0), now_s=20.0)
    assert store.offer(ev(1, 10.0), now_s=21.0).outcome is Outcome.NOT_NEWER
    assert store.offer(ev(1, 10.0), now_s=22.0).outcome is Outcome.DUPLICATE


def test_newer_capture_replaces_older():
    store = EvidenceStore(VALIDITY)
    store.offer(ev(1, 10.0, OBS_CLEAR), now_s=10.0)
    assert store.offer(ev(2, 15.0, OBS_BLOCKED), now_s=15.0).outcome is Outcome.STORED
    assert store.current('route_a', now_s=16.0).observation == OBS_BLOCKED


def test_old_reply_arriving_late_does_not_overwrite_newer_evidence():
    # Out-of-order delivery: capture 15 arrives first, capture 10 arrives after (jitter).
    store = EvidenceStore(VALIDITY)
    store.offer(ev(2, 15.0, OBS_BLOCKED), now_s=15.2)
    assert store.offer(ev(1, 10.0, OBS_CLEAR), now_s=16.0).outcome is Outcome.NOT_NEWER
    assert store.current('route_a', now_s=16.0).report_id == 'drone_1/2'


def test_equal_capture_higher_confidence_wins_and_ties_keep_existing():
    store = EvidenceStore(VALIDITY)
    store.offer(ev(1, 10.0, conf=0.6), now_s=10.0)
    assert store.offer(ev(2, 10.0, conf=0.9), now_s=10.1).outcome is Outcome.STORED
    assert store.offer(ev(3, 10.0, conf=0.9), now_s=10.2).outcome is Outcome.NOT_NEWER
    assert store.current('route_a', now_s=10.2).report_id == 'drone_1/2'


def test_evidence_expires_by_capture_time_and_observation_type():
    store = EvidenceStore(VALIDITY)
    store.offer(ev(1, 0.0, OBS_UNCERTAIN), now_s=0.0)
    assert store.current('route_a', now_s=30.0) is not None   # exactly at the window: fresh
    assert store.current('route_a', now_s=30.01) is None      # missing or expired = unresolved


def test_stale_on_arrival_is_not_stored():
    store = EvidenceStore(VALIDITY)
    assert store.offer(ev(1, 0.0, OBS_CLEAR), now_s=61.0).outcome is Outcome.STALE
    assert store.current('route_a', now_s=61.0) is None


def test_expired_evidence_counts_as_none():
    # Uncertain report (capture 10) expires at 40; a blocked report captured EARLIER (5) is still
    # fresh until 125, so once the newer one has expired the older fresh one takes its place.
    store = EvidenceStore(VALIDITY)
    store.offer(ev(2, 10.0, OBS_UNCERTAIN), now_s=10.0)
    assert store.offer(ev(1, 5.0, OBS_BLOCKED), now_s=20.0).outcome is Outcome.NOT_NEWER
    assert store.offer(ev(3, 5.0, OBS_BLOCKED, source='drone_2'), now_s=45.0).outcome \
        is Outcome.STORED


def test_late_reply_is_flagged_but_still_stored_if_fresh():
    store = EvidenceStore(VALIDITY)
    result = store.offer(ev(1, 50.0), now_s=55.0, deadline_s=52.0)
    assert result.outcome is Outcome.STORED and result.late


def test_sequence_gap_is_reported_not_acted_on():
    store = EvidenceStore(VALIDITY)
    store.offer(ev(1, 1.0), now_s=1.0)
    result = store.offer(ev(4, 4.0), now_s=4.0)
    assert result.gap == 2 and result.outcome is Outcome.STORED


def test_routes_are_independent():
    store = EvidenceStore(VALIDITY)
    store.offer(ev(1, 1.0, route='route_a'), now_s=1.0)
    store.offer(ev(2, 2.0, OBS_BLOCKED, route='route_b'), now_s=2.0)
    assert store.current('route_a', 2.0).observation == OBS_CLEAR
    assert store.current('route_b', 2.0).observation == OBS_BLOCKED


def test_unknown_route_is_unresolved():
    assert EvidenceStore(VALIDITY).current('route_c', now_s=0.0) is None


def test_negative_validity_is_rejected():
    with pytest.raises(ValueError):
        EvidenceStore({OBS_CLEAR: -1.0})
