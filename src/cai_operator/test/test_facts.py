"""Facts (the agent's tools): numbered events, one text per event, no ground truth."""
import json
import os

import pytest

from cai_operator.facts import ROUTES, build_facts, describe_event, numbers_in

DATA = os.path.join(os.path.dirname(__file__), 'data')
RUNS = ['rover_rover', 'drone_label', 'unresolved', 'blackout_timeout']


def load(name):
    with open(os.path.join(DATA, f'run_{name}.json')) as f:
        return json.load(f)


@pytest.mark.parametrize('name', RUNS)
def test_every_event_but_the_final_report_gets_one_id_in_time_order(name):
    run = load(name)
    f = build_facts(run)
    n = sum(1 for e in run['trace'] if e['event'] != 'final_report')
    assert list(f['events']) == [f'e{i}' for i in range(n)]
    ts = [e['t'] for e in f['events'].values()]
    assert ts == sorted(ts)
    assert all(e['event'] != 'final_report' for e in f['events'].values())


@pytest.mark.parametrize('name', RUNS)
def test_route_groups_cover_every_event_once(name):
    f = build_facts(load(name))
    ids = [i for g in f['route_events'].values() for i in g]
    assert sorted(ids) == sorted(f['events'])
    for r in ROUTES:
        assert all(f['events'][i]['route_id'] == r for i in f['route_events'][r])


@pytest.mark.parametrize('name', RUNS)
def test_labels_are_the_rovers_final_report(name):
    run = load(name)
    assert build_facts(run)['labels'] == run['final_report']


def test_text_is_plain_and_has_no_raw_json_for_known_events():
    f = build_facts(load('blackout_timeout'))
    for e in f['events'].values():
        assert '{' not in e['text'], e['text']
    kinds = {e['event'] for e in f['events'].values()}
    assert {'capture', 'report_received', 'junction', 'request_sent', 'reply_timeout',
            'route_chosen', 'rover_confirmed', 'inspect_from_p'} <= kinds


def test_unknown_event_still_described():
    t = describe_event({'t': 1.0, 'who': 'rover_1', 'event': 'new_thing', 'x': 2})
    assert 'new_thing' in t and '"x": 2' in t


def test_numbers_in_skips_ids():
    text = 'rover_1 received drone_1/5 about route_a at t=67.73: blocked, confidence 0.9 (e12)'
    assert numbers_in(text) == ['67.73', '0.9']


def test_numbers_in_keeps_negative_and_integers():
    assert numbers_in('value -0.5 s, 850 bytes') == ['-0.5', '850']


def test_facts_hold_no_truth_fields():
    f = json.dumps(build_facts(load('rover_rover')))
    for word in ('ground_truth', 'debris', '"truth"', 'blocked_true'):
        assert word not in f
