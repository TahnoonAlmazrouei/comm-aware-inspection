"""Finding run files written by run_experiments.py: traces/<variant>/<method>/<link>/seed_N.json."""
import glob
import os
import re


def seed_of(path: str) -> int:
    return int(re.search(r'seed_(\d+)\.json$', path).group(1))


def pick(traces: str, variant: str, method: str, link: str, n: int):
    """The first n seeds (lowest numbers) for one cell."""
    files = glob.glob(os.path.join(traces, variant, method, link, 'seed_*.json'))
    return sorted(files, key=seed_of)[:n]
