"""Run-folder writer: world gets debris, ground truth is byte-identical per seed."""
import os
import xml.etree.ElementTree as ET

from cai_bringup.debris import place_debris
from cai_bringup.scenario import ground_truth_json, world_with_debris, write_run

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = open(os.path.join(PKG, 'worlds', 'facility_base.sdf')).read()


def model_names(sdf):
    return [m.get('name') for m in ET.fromstring(sdf).iter('model')]


def first_seed_with(a_blocked, b_blocked):
    return next(s for s in range(100)
                if place_debris(s)['routes']['route_a']['blocked'] == a_blocked
                and place_debris(s)['routes']['route_b']['blocked'] == b_blocked)


def test_base_world_has_no_debris():
    assert not any(n.startswith('debris') for n in model_names(BASE))


def test_world_gets_one_model_per_blocked_route():
    seed = first_seed_with(True, False)
    names = model_names(world_with_debris(BASE, place_debris(seed)))
    assert [n for n in names if n.startswith('debris')] == ['debris_route_a_0']


def test_debris_has_collision_and_visual():
    # Lidar needs collision (and geometry); the drone camera needs visual.
    world = ET.fromstring(world_with_debris(BASE, place_debris(first_seed_with(True, True))))
    for m in world.iter('model'):
        if m.get('name').startswith('debris'):
            assert m.find('link/collision') is not None and m.find('link/visual') is not None


def test_ground_truth_file_is_byte_identical_per_seed(tmp_path):
    p1 = write_run(place_debris(7), BASE, str(tmp_path / 'one'))['ground_truth']
    p2 = write_run(place_debris(7), BASE, str(tmp_path / 'two'))['ground_truth']
    assert open(p1, 'rb').read() == open(p2, 'rb').read()
    assert p1.endswith(os.path.join('seed_7', 'ground_truth.json'))
