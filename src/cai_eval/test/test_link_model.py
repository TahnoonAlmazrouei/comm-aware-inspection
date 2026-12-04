"""The Python link model follows the same rules as the C++ FaultModel tests."""
import pytest

from cai_eval.link_model import PROFILES, LinkModel, LinkProfile


def test_ideal_link_delivers_once_at_send_time():
    link = LinkModel(LinkProfile(), seed=1)
    assert link.schedule(5.0, 100) == [5.0]


def test_blackout_loses_messages_sent_inside_the_window_only():
    link = LinkModel(LinkProfile(blackouts=[(10.0, 20.0)]), seed=1)
    assert link.schedule(9.99, 10) == [9.99]
    assert link.schedule(10.0, 10) == []
    assert link.schedule(19.99, 10) == []
    assert link.schedule(20.0, 10) == [20.0]


def test_drop_rate_matches_profile():
    link = LinkModel(LinkProfile(drop_prob=0.15), seed=3)
    lost = sum(not link.schedule(float(i), 10) for i in range(20_000))
    assert lost / 20_000 == pytest.approx(0.15, abs=0.01)


def test_bandwidth_sends_one_message_at_a_time():
    link = LinkModel(LinkProfile(bandwidth_bps=8000.0), seed=1)   # 1000 bytes = 1 s
    assert link.schedule(0.0, 1000) == [pytest.approx(1.0)]
    assert link.schedule(0.0, 1000) == [pytest.approx(2.0)]


def test_same_seed_same_schedule():
    a, b = LinkModel(PROFILES['degraded'], 7), LinkModel(PROFILES['degraded'], 7)
    assert [a.schedule(i * 0.5, 100) for i in range(500)] == \
           [b.schedule(i * 0.5, 100) for i in range(500)]


def test_bytes_on_link_counts_duplicates_not_drops():
    link = LinkModel(PROFILES['degraded'], 11)
    out = [link.schedule(i * 1.0, 100) for i in range(2000)]
    s = link.stats
    assert s['deliveries'] == sum(len(o) for o in out)
    assert s['bytes_on_link'] == 100 * s['deliveries']
    assert s['messages_sent'] - s['messages_dropped'] + s['messages_duplicated'] == s['deliveries']
