"""M7 capture world: seeded clutter, cameras over each corridor, debris unchanged."""
import math
import os
import xml.etree.ElementTree as ET

from cai_bringup.capture import (CLUTTER_EDGE_OFFSET, CLUTTER_SIZE, capture_world, place_clutter,
                                 view_pose)
from cai_bringup.debris import CORRIDOR_WIDTH, DEBRIS_X_RANGE, ROUTES, place_debris

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = open(os.path.join(PKG, 'worlds', 'facility_base.sdf')).read()


def test_clutter_is_seeded_and_separate_from_debris():
    assert place_clutter(7) == place_clutter(7)
    assert any(place_clutter(s) != place_clutter(7) for s in range(8, 20))
    before = place_debris(7)
    place_clutter(7)
    assert place_debris(7) == before


def test_clutter_never_closes_the_corridor():
    free = CORRIDOR_WIDTH / 2 - (CLUTTER_EDGE_OFFSET + CLUTTER_SIZE[1] * math.sqrt(2) / 2)
    assert free >= -0.2  # crate edge reaches the wall at most; the other side stays open
    for s in range(200):
        for r, items in place_clutter(s).items():
            for c in items:
                lateral = abs(c['y'] - {'route_a': 4.2, 'route_b': -4.2}[r])
                assert lateral - CLUTTER_SIZE[1] * math.sqrt(2) / 2 > 0.4


def test_view_covers_every_debris_position():
    hfov, width_px, height_px = 1.2, 640, 480
    for r in ROUTES:
        x, y, z, yaw = view_pose(r)
        half_long = z * math.tan(hfov / 2)          # yaw 90 deg: corridor along the long side
        assert x - half_long <= DEBRIS_X_RANGE[0] - 0.3
        assert x + half_long >= DEBRIS_X_RANGE[1] + 0.3
        half_short = half_long * height_px / width_px
        assert half_short >= CORRIDOR_WIDTH / 2


def test_capture_world_has_two_saving_cameras_and_parses(tmp_path):
    sdf = capture_world(BASE, place_debris(3), place_clutter(3), str(tmp_path))
    root = ET.fromstring(sdf)
    cams = [s for s in root.iter('sensor') if s.get('name', '').startswith('cam_')]
    assert sorted(c.get('name') for c in cams) == ['cam_route_a', 'cam_route_b']
    for c in cams:
        save = c.find('camera/save')
        assert save.get('enabled') == 'true'
        assert save.find('path').text.startswith(str(tmp_path))
        assert 'blocked' not in save.find('path').text and 'clear' not in save.find('path').text
