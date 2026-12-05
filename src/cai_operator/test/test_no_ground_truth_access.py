"""The operator agent must have no way to reach ground truth (mission.md rule).

It reads finished traces only. The evaluator (cai_eval) may compare with truth; this package may
not import it, nor the debris layout that truth is computed from.
"""
import os

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORBIDDEN = ['ground_truth', 'cai_eval', 'place_debris', 'cai_bringup.debris',
             'cai_bringup.scenario', 'evaluate']


def test_operator_package_never_mentions_ground_truth():
    files = [os.path.join(PKG, d, n) for d in ('cai_operator', 'scripts')
             if os.path.isdir(os.path.join(PKG, d))
             for n in os.listdir(os.path.join(PKG, d)) if n.endswith('.py')]
    assert any(f.endswith('agent.py') for f in files)
    for path in files:
        name = os.path.basename(path)
        code = [line for line in open(path) if not line.strip().startswith('#')]
        code_only = ''.join(''.join(code).split('"""')[0::2])  # docstrings may state the rule
        for word in FORBIDDEN:
            assert word not in code_only, f'{name} mentions {word!r}'
