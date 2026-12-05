"""Tests for YOUR checker (spec: docs/lessons/m5-checker-spec.md). They fail until you write it.

    cd ~/cai_ws/src/cai_operator && PYTHONPATH=.:../cai_rover python3 -m pytest -q test/test_report_check.py

Fixtures are real fast-loop runs (simulated, synthetic observations), saved in test/data/.
Event ids below are the ones build_facts gives them (print facts['events'] to see the text).
"""
import copy
import json
import os

import pytest

from cai_operator.agent import template_report
from cai_operator.facts import build_facts
from cai_operator.report_check import check_report

DATA = os.path.join(os.path.dirname(__file__), 'data')
RUNS = ['rover_rover', 'drone_label', 'unresolved', 'blackout_timeout']


def facts(name):
    with open(os.path.join(DATA, f'run_{name}.json')) as f:
        return build_facts(json.load(f))


def report(**routes):
    """A minimal valid report; override one road with route_a={...}."""
    base = {
        # rover_rover run: route_a blocked by rover (e18), route_b clear by rover (e15)
        'route_a': {'status': 'blocked', 'evidence': ['e18'],
                    'why': 'The rover drove it and found it blocked at t=89.92.'},
        'route_b': {'status': 'clear', 'evidence': ['e15'],
                    'why': 'The rover drove it to the pump station.'},
    }
    base.update(routes)
    return {'routes': base, 'summary': 'The rover asked the drone once and got the reply.'}


def codes(problems):
    return sorted({p.split(' ')[0] for p in problems})


@pytest.fixture
def rr():
    return facts('rover_rover')


# ------------------------------------------------------------------ a good report passes
@pytest.mark.parametrize('name', RUNS)
def test_template_report_passes_on_every_fixture(name):
    f = facts(name)
    assert check_report(template_report(f), f) == []


def test_minimal_good_report_passes(rr):
    t = rr['events']['e18']['text']
    assert '89.92' in t, t          # the number used in report() really is in the event
    assert check_report(report(), rr) == []


def test_checker_changes_nothing(rr):
    rep = report()
    rep_copy, facts_copy = copy.deepcopy(rep), copy.deepcopy(rr)
    check_report(rep, rr)
    assert rep == rep_copy and rr == facts_copy


# ------------------------------------------------------------------ R1, R2: shape and status
def test_r1_missing_road(rr):
    rep = report()
    del rep['routes']['route_b']
    assert codes(check_report(rep, rr)) == ['R1']


def test_r1_extra_road(rr):
    rep = report(route_c={'status': 'clear', 'evidence': [], 'why': 'Made up road.'})
    assert 'R1' in codes(check_report(rep, rr))


def test_r2_status_differs_from_the_rules(rr):
    rep = report(route_b={'status': 'unresolved', 'evidence': ['e15'],
                          'why': 'Not sure about this road.'})
    assert codes(check_report(rep, rr)) == ['R2']


# ------------------------------------------------------------------ R3: citations exist, right road
def test_r3_cited_id_does_not_exist(rr):
    rep = report(route_b={'status': 'clear', 'evidence': ['e15', 'e99'],
                          'why': 'The rover drove it to the pump station.'})
    assert codes(check_report(rep, rr)) == ['R3']


def test_r3_cited_event_is_about_the_other_road(rr):
    # e3 is a report about route_b; citing it for route_a is a wrong citation.
    rep = report(route_a={'status': 'blocked', 'evidence': ['e18', 'e3'],
                          'why': 'The rover drove it and found it blocked at t=89.92.'})
    assert codes(check_report(rep, rr)) == ['R3']


def test_problem_names_the_road_and_the_id(rr):
    rep = report(route_b={'status': 'clear', 'evidence': ['e15', 'e99'],
                          'why': 'The rover drove it to the pump station.'})
    (p,) = check_report(rep, rr)
    assert p.startswith('R3 route_b') and 'e99' in p


# ------------------------------------------------------------------ R4: support
def test_r4_blocked_citing_only_a_drone_capture_is_not_supported(rr):
    # e19: the DRONE captured route_a blocked. A capture is not something the rover received.
    rep = report(route_a={'status': 'blocked', 'evidence': ['e19'],
                          'why': 'The drone saw it blocked.'})
    assert codes(check_report(rep, rr)) == ['R4']


def test_r4_low_confidence_received_report_is_not_support(rr):
    # e20: rover received route_a blocked, confidence 0.742 < 0.9
    rep = report(route_a={'status': 'blocked', 'evidence': ['e20'],
                          'why': 'A drone report said blocked.'})
    assert codes(check_report(rep, rr)) == ['R4']


def test_r4_report_that_says_the_opposite_is_not_support(rr):
    # e12: rover received route_b BLOCKED (0.84); it cannot support route_b clear.
    rep = report(route_b={'status': 'clear', 'evidence': ['e12'],
                          'why': 'A drone report about it arrived.'})
    assert codes(check_report(rep, rr)) == ['R4']


def test_r4_confident_received_drone_report_supports_a_drone_label():
    f = facts('drone_label')       # route_b blocked by drone (drone_1/7 = e18, 0.931)
    rep = template_report(f)
    rep['routes']['route_b'] = {'status': 'blocked', 'evidence': ['e18'],
                                'why': 'Drone report drone_1/7 said blocked, confidence 0.931.'}
    assert check_report(rep, f) == []


def test_r4_rover_confirmation_of_the_opposite_is_not_support(rr):
    # e15: rover confirmed route_b CLEAR; it cannot support route_b blocked (also R2 then).
    rep = report(route_b={'status': 'blocked', 'evidence': ['e15'],
                          'why': 'The rover drove it to the pump station.'})
    assert codes(check_report(rep, rr)) == ['R2', 'R4']


def test_r4_unresolved_needs_no_support():
    f = facts('unresolved')        # route_a unresolved
    rep = template_report(f)
    rep['routes']['route_a'] = {'status': 'unresolved', 'evidence': [],
                                'why': 'No confident, fresh evidence reached the rover.'}
    assert check_report(rep, f) == []


# ------------------------------------------------------------------ R5, R6: numbers
def test_r5_invented_number(rr):
    rep = report(route_a={'status': 'blocked', 'evidence': ['e18'],
                          'why': 'The rover found debris 3.2 m into the road at t=89.92.'})
    p = check_report(rep, rr)
    assert codes(p) == ['R5'] and '3.2' in p[0]


def test_r5_number_from_an_event_that_is_not_cited(rr):
    # 0.742 is in e20, which this road does not cite.
    rep = report(route_a={'status': 'blocked', 'evidence': ['e18'],
                          'why': 'Blocked at t=89.92; the last drone look said 0.742.'})
    assert codes(check_report(rep, rr)) == ['R5']


def test_r5_number_from_the_mission_text_is_fine(rr):
    assert '106.6' in rr['mission']['text']
    rep = report(route_b={'status': 'clear', 'evidence': ['e15'],
                          'why': 'Confirmed clear well before the deadline t=106.6.'})
    assert check_report(rep, rr) == []


def test_r5_same_value_written_differently_is_fine():
    f = facts('drone_label')       # e18 text has confidence 0.931
    rep = template_report(f)
    rep['routes']['route_b'] = {'status': 'blocked', 'evidence': ['e18'],
                                'why': 'Drone report said blocked with confidence 0.9310.'}
    assert check_report(rep, f) == []


def test_r5_ids_are_not_numbers(rr):
    rep = report(route_b={'status': 'clear', 'evidence': ['e15'],
                          'why': 'rover_1 drove it after drone_1/3 (e7 in the trace) said clear.'})
    assert check_report(rep, rr) == []


def test_r6_invented_number_in_summary(rr):
    rep = report()
    rep['summary'] = 'The rover saved 12 seconds by asking the drone.'
    p = check_report(rep, rr)
    assert codes(p) == ['R6'] and p[0].startswith('R6 summary')


def test_r6_summary_may_use_any_event_number(rr):
    rep = report()
    rep['summary'] = 'The drone reply arrived at t=29.68, before the deadline t=106.6.'
    assert '29.68' in rr['events']['e7']['text']     # an event no road cites
    assert check_report(rep, rr) == []


# ------------------------------------------------------------------ all problems, not the first
def test_reports_every_problem_not_just_the_first(rr):
    rep = report(route_a={'status': 'clear', 'evidence': ['e99'], 'why': 'Saw 4321 cones.'})
    rep['summary'] = 'Took 1234 s.'
    assert codes(check_report(rep, rr)) == ['R2', 'R3', 'R4', 'R5', 'R6']
