"""Rover code must have no way to reach ground truth (mission.md rule)."""
import os

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORBIDDEN = ['ground_truth', 'evaluator', 'cai_bringup.debris', 'cai_bringup.scenario',
             'runs_dir', 'run_dir']


def test_rover_package_never_mentions_ground_truth():
    files = [os.path.join(PKG, d, n) for d in ('cai_rover', 'scripts')
             if os.path.isdir(os.path.join(PKG, d))
             for n in os.listdir(os.path.join(PKG, d)) if n.endswith('.py')]
    assert any(f.endswith('rover_decision_node.py') for f in files)
    for path in files:
        name = os.path.basename(path)
        code = [l for l in open(path)
                if not l.strip().startswith('#')]
        text = ''.join(code).split('"""')
        code_only = ''.join(text[0::2])  # drop docstrings, which may state the rule
        for word in FORBIDDEN:
            assert word not in code_only, f'{name} mentions {word!r}'
