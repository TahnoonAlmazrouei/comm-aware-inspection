"""Turn one debris layout into the files of one run.

    <runs_dir>/seed_<N>/ground_truth.json   evaluator ONLY (byte-identical per seed)
    <runs_dir>/seed_<N>/world.sdf           Gazebo only (the simulator is "reality")

Robot nodes are never given this folder's path.
"""
import json
import os
import xml.etree.ElementTree as ET


def ground_truth(layout: dict) -> dict:
    """What the evaluator compares against: clear/blocked per route + debris."""
    return {
        'seed': layout['seed'],
        'routes': {
            r: {'status': 'blocked' if v['blocked'] else 'clear', 'debris': v['debris']}
            for r, v in layout['routes'].items()
        },
    }


def ground_truth_json(layout: dict) -> str:
    # sort_keys + fixed indent + no timestamps => same seed, same bytes.
    return json.dumps(ground_truth(layout), sort_keys=True, indent=2) + '\n'


def debris_model_sdf(name: str, d: dict) -> str:
    sx, sy, sz = d['size']
    box = f'<box><size>{sx} {sy} {sz}</size></box>'
    # Both collision (lidar + physics feel it) and visual (camera sees it).
    return (
        f'    <model name="{name}">\n'
        f'      <static>true</static>\n'
        f'      <pose>{d["x"]} {d["y"]} {sz / 2} 0 0 {d["yaw"]}</pose>\n'
        f'      <link name="link">\n'
        f'        <collision name="c"><geometry>{box}</geometry></collision>\n'
        f'        <visual name="v"><geometry>{box}</geometry>\n'
        f'          <material><ambient>0.35 0.2 0.1 1</ambient>'
        f'<diffuse>0.35 0.2 0.1 1</diffuse></material></visual>\n'
        f'      </link>\n'
        f'    </model>\n'
    )


def world_with_debris(base_sdf: str, layout: dict) -> str:
    """Insert one static model per debris item just before </world>."""
    models = ''.join(
        debris_model_sdf(f'debris_{route}_{i}', d)
        for route in sorted(layout['routes'])
        for i, d in enumerate(layout['routes'][route]['debris'])
    )
    marker = '  </world>'
    assert base_sdf.count(marker) == 1, 'base world must contain exactly one </world>'
    out = base_sdf.replace(marker, models + marker)
    ET.fromstring(out)  # fail early on invalid XML
    return out


def write_run(layout: dict, base_sdf: str, runs_dir: str) -> dict:
    """Write runs_dir/seed_<N>/. Same seed overwrites the same folder."""
    run_dir = os.path.join(runs_dir, f'seed_{layout["seed"]}')
    os.makedirs(run_dir, exist_ok=True)
    paths = {'ground_truth': os.path.join(run_dir, 'ground_truth.json'),
             'world': os.path.join(run_dir, 'world.sdf')}
    with open(paths['ground_truth'], 'w') as f:
        f.write(ground_truth_json(layout))
    with open(paths['world'], 'w') as f:
        f.write(world_with_debris(base_sdf, layout))
    return paths
