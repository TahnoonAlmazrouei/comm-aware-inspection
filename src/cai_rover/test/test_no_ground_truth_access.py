"""Rover code must have no way to reach ground truth (mission.md rule)."""
import os

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORBIDDEN = ['ground_truth', 'evaluator', 'cai_bringup.debris', 'cai_bringup.scenario',
             'runs_dir', 'run_dir']


def test_rover_package_never_mentions_ground_truth():
    src = os.path.join(PKG, 'cai_rover')
    for name in os.listdir(src):
        if not name.endswith('.py'):
            continue
        code = [l for l in open(os.path.join(src, name))
                if not l.strip().startswith('#')]
        text = ''.join(code).split('"""')
        code_only = ''.join(text[0::2])  # drop docstrings, which may state the rule
        for word in FORBIDDEN:
            assert word not in code_only, f'{name} mentions {word!r}'
