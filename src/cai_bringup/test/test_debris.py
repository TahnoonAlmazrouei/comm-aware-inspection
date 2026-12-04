"""Spec for place_debris(). Pure Python: runs with pytest, no ROS needed."""
import json
import random

from cai_bringup.debris import (BARRIER_SIZE, CORRIDOR_CENTRE_Y, DEBRIS_X_RANGE,
                                ROUTES, place_debris)


def as_json(layout):
    # The same serialisation ground_truth.json will use.
    return json.dumps(layout, sort_keys=True)


def test_same_seed_gives_identical_layout():
    assert as_json(place_debris(7)) == as_json(place_debris(7))


def test_global_random_does_not_change_layout():
    # Why: if place_debris used the shared global generator, any other code
    # drawing a number first would silently change the world for seed 7.
    first = as_json(place_debris(7))
    random.seed(12345)
    random.random()
    assert as_json(place_debris(7)) == first


def test_seeds_give_different_layouts():
    layouts = {as_json(place_debris(s)) for s in range(100)}
    assert len(layouts) >= 90   # x positions are continuous, so nearly all differ


def test_each_route_blocked_about_half_the_time():
    counts = {r: 0 for r in ROUTES}
    for s in range(1000):
        for r in ROUTES:
            counts[r] += place_debris(s)['routes'][r]['blocked']
    for r in ROUTES:
        assert 400 <= counts[r] <= 600, f'{r} blocked in {counts[r]} of 1000 seeds'


def test_both_open_and_both_blocked_occur():
    # The mission needs every case: neither, one, or both routes blocked.
    cases = set()
    for s in range(200):
        routes = place_debris(s)['routes']
        cases.add(tuple(routes[r]['blocked'] for r in ROUTES))
    assert cases == {(False, False), (False, True), (True, False), (True, True)}


def test_layout_shape_and_geometry():
    for s in range(200):
        layout = place_debris(s)
        assert layout['seed'] == s
        assert set(layout['routes']) == set(ROUTES)
        for r in ROUTES:
            route = layout['routes'][r]
            # blocked <=> exactly one barrier; open <=> no debris at all
            assert len(route['debris']) == (1 if route['blocked'] else 0)
            for d in route['debris']:
                assert DEBRIS_X_RANGE[0] <= d['x'] <= DEBRIS_X_RANGE[1]
                assert d['y'] == CORRIDOR_CENTRE_Y[r]
                assert d['yaw'] == 0.0
                assert d['size'] == BARRIER_SIZE


def test_floats_rounded_to_two_decimals():
    for s in range(200):
        for route in place_debris(s)['routes'].values():
            for d in route['debris']:
                assert d['x'] == round(d['x'], 2)


def test_does_not_touch_global_random_state():
    # Why: calling random.seed(seed) on the global generator would reset the
    # random numbers of every other module in the same process.
    before = random.getstate()
    place_debris(7)
    assert random.getstate() == before
