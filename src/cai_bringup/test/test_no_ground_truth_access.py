"""Robot-side code must have no way to reach ground truth (mission.md rule)."""
import os

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROBOT_SIDE = ['scripts/rover_path_node.py', 'scripts/drone_path_node.py',
              'cai_bringup/routes.py', 'cai_bringup/drone_path.py']
FORBIDDEN = ['ground_truth', 'evaluator', 'cai_bringup.debris', 'cai_bringup.scenario',
             'runs_dir', 'run_dir']


def code_lines(path):
    # Ignore comments and docstrings that merely mention the rule.
    out, in_doc = [], False
    for line in open(os.path.join(PKG, path)):
        s = line.strip()
        if s.startswith('"""'):
            in_doc = not (in_doc or s.count('"""') == 2)
            continue
        if in_doc or s.startswith('#'):
            continue
        out.append(s)
    return '\n'.join(out)


def test_robot_code_never_mentions_ground_truth_or_run_folder():
    for path in ROBOT_SIDE:
        code = code_lines(path)
        for word in FORBIDDEN:
            assert word not in code, f'{path} mentions {word!r}'


def test_launch_gives_rover_only_the_route_name():
    launch = open(os.path.join(PKG, 'launch', 'facility.launch.py')).read()
    block = launch[launch.index("executable='rover_path_node.py'"):]
    block = block[:block.index('))')]
    assert "'route': route" in block and 'paths' not in block and 'runs_dir' not in block
