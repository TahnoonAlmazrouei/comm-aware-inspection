"""Fast loop: repeatable, fair between methods, and the rover only ever gets messages."""
import inspect
import json

import pytest

from cai_eval import mission
from cai_eval.evaluate import score
from cai_eval.fixture import DroneFixture
from cai_eval.mission import run_mission
from cai_eval.run_experiments import METHODS, run_all
from cai_rover.decision import RoverBrain

SEEDS = range(100, 110)


@pytest.mark.parametrize('link', ['good', 'degraded', 'blackout'])
def test_same_seed_same_run(link):
    assert run_mission(101, link, 'value_of_evidence') == run_mission(101, link,
                                                                     'value_of_evidence')


def test_trace_is_plain_json():
    json.dumps(run_mission(102, 'degraded', 'always_request'))


@pytest.mark.parametrize('seed', SEEDS)
def test_drone_survey_reports_are_identical_for_every_method(seed):
    def survey(m):
        # report_id differs (replies share the drone's sequence); content and time must not.
        return [(e['t'], e['route_id'], e['observation'], e['confidence'])
                for e in run_mission(seed, 'degraded', m)['trace']
                if e['event'] == 'capture' and e['answers'] is None]
    first = survey(METHODS[0])
    for m in METHODS[1:]:
        assert survey(m) == first


def test_compact_only_sends_no_request_bytes():
    for seed in SEEDS:
        s = score(run_mission(seed, 'good', 'compact_only'))
        assert s['requests'] == 0 and s['request_bytes'] == 0


def test_blackout_over_the_junction_means_no_reply_arrives():
    for seed in SEEDS:
        s = score(run_mission(seed, 'blackout', 'always_request'))
        assert s['requests'] == 1 and s['replies_in_time'] == 0


@pytest.mark.parametrize('method', METHODS)
def test_every_route_gets_exactly_one_label(method):
    for seed in SEEDS:
        s = score(run_mission(seed, 'degraded', method))
        assert s['correct'] + s['incorrect'] + s['unresolved'] == 2


def test_the_rover_brain_is_never_handed_the_truth():
    params = inspect.signature(RoverBrain.__init__).parameters
    assert set(params) == {'self', 'method', 'link', 'cfg', 'name'}
    src = inspect.getsource(mission.run_mission)
    assert 'RoverBrain(method, LinkBelief(' in src


def test_focused_replies_do_not_shift_survey_draws():
    a, b = DroneFixture(5, {'route_a': True, 'route_b': False}), \
        DroneFixture(5, {'route_a': True, 'route_b': False})
    b.focused('route_a')
    assert [a.survey('route_a') for _ in range(5)] == [b.survey('route_a') for _ in range(5)]


def test_run_all_gives_one_row_per_method_and_link():
    rows = run_all(range(100, 103))  # default variant: finish_the_job
    assert len(rows) == len(METHODS) * 3


def test_finish_the_job_deadline_comes_from_road_lengths():
    from cai_eval.mission import VARIANTS
    assert VARIANTS['finish_the_job']['deadline_s'] == pytest.approx(28 + 41.3 + 37.3, abs=0.1)


@pytest.mark.parametrize('variant', ['finish_the_job', 'original'])
def test_both_variants_run(variant):
    run = run_mission(103, 'good', 'value_of_evidence', variant=variant)
    assert run['variant'] == variant and len(run['final_report']) == 2


def test_rover_that_reaches_p_early_inspects_the_other_route():
    # Over many seeds, finishing the job can only add rover confirmations.
    def by_rover(variant):
        return sum(score(run_mission(s, 'good', 'compact_only', variant=variant))
                   ['correct_by_rover'] for s in range(100, 140))
    assert by_rover('finish_the_job') > by_rover('original')
