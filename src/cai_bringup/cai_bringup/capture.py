"""M7: build a capture world that renders one top-down drone view per route (ADR-0011).

This is the WORLD side, like scenario.py: it takes the seeded debris layout and adds
  - non-blocking clutter (small crates at the corridor edges, a separate random stream),
    so a "clear" route is not just an empty strip;
  - two static cameras, one above the middle of each corridor, that save PNGs to disk.

The drone's camera pose is a pure function of the route (no truth). Frames are written to
<out>/seed_<N>/<route>/ with no label in the path; labels stay in ground_truth.json.
"""
import random
import xml.etree.ElementTree as ET

from cai_bringup.debris import CORRIDOR_CENTRE_Y, ROUTES
from cai_bringup.drone_path import ALTITUDE
from cai_bringup.scenario import debris_model_sdf

# Middle of the corridor (x 1..13). Yaw 90 deg puts the corridor along the image's long side:
# hfov 1.2 rad at 8 m covers 10.9 m of corridor (x 1.6..12.4), so all debris x in [3, 11] fits.
VIEW_X = 7.0
VIEW_YAW = 1.5708
CLUTTER_X_RANGE = (2.0, 12.0)
CLUTTER_EDGE_OFFSET = 1.3           # m from the corridor centre: leaves >= 1.5 m to drive past
CLUTTER_SIZE = [0.6, 0.6, 0.4]
CLUTTER_MAX_PER_ROUTE = 2


def view_pose(route: str):
    """(x, y, z, yaw) of the survey camera for this route. Same for every seed."""
    return (VIEW_X, CORRIDOR_CENTRE_Y[route], ALTITUDE, VIEW_YAW)


def place_clutter(seed: int) -> dict:
    """Seeded non-blocking crates per route. Own stream: never shifts the debris draws."""
    rng = random.Random(seed * 1000 + 7)
    out = {}
    for route in ROUTES:
        n = rng.randint(0, CLUTTER_MAX_PER_ROUTE)
        items = []
        for _ in range(n):
            side = rng.choice((-1, 1))
            items.append({'x': round(rng.uniform(*CLUTTER_X_RANGE), 2),
                          'y': round(CORRIDOR_CENTRE_Y[route] + side * CLUTTER_EDGE_OFFSET, 2),
                          'yaw': round(rng.uniform(0.0, 1.57), 2),
                          'size': list(CLUTTER_SIZE)})
        out[route] = items
    return out


def camera_model_sdf(route: str, save_dir: str, update_rate: float = 5.0) -> str:
    x, y, z, yaw = view_pose(route)
    # Same intrinsics as the drone camera in facility_base.sdf; <save> writes PNGs to save_dir.
    return (
        f'    <model name="capture_cam_{route}">\n'
        f'      <static>true</static>\n'
        f'      <pose>{x} {y} {z} 0 0 {yaw}</pose>\n'
        f'      <link name="link">\n'
        f'        <sensor name="cam_{route}" type="camera">\n'
        f'          <pose>0 0 -0.1 0 1.5708 0</pose>\n'
        f'          <always_on>true</always_on>\n'
        f'          <update_rate>{update_rate}</update_rate>\n'
        f'          <camera>\n'
        f'            <horizontal_fov>1.2</horizontal_fov>\n'
        f'            <image><width>640</width><height>480</height>'
        f'<format>R8G8B8</format></image>\n'
        f'            <clip><near>0.1</near><far>50</far></clip>\n'
        f'            <save enabled="true"><path>{save_dir}/{route}</path></save>\n'
        f'          </camera>\n'
        f'        </sensor>\n'
        f'      </link>\n'
        f'    </model>\n')


def clutter_model_sdf(name: str, c: dict) -> str:
    # Same look as debris (brown box) on purpose: the observer must judge "spans the road".
    return debris_model_sdf(name, c)


def capture_world(base_sdf: str, layout: dict, clutter: dict, save_dir: str) -> str:
    """Base world + debris + clutter + one saving camera per route."""
    models = ''.join(
        debris_model_sdf(f'debris_{r}_{i}', d)
        for r in sorted(layout['routes']) for i, d in enumerate(layout['routes'][r]['debris']))
    models += ''.join(clutter_model_sdf(f'clutter_{r}_{i}', c)
                      for r in sorted(clutter) for i, c in enumerate(clutter[r]))
    models += ''.join(camera_model_sdf(r, save_dir) for r in ROUTES)
    marker = '  </world>'
    assert base_sdf.count(marker) == 1, 'base world must contain exactly one </world>'
    out = base_sdf.replace(marker, models + marker)
    ET.fromstring(out)
    return out
