"""M6 FAISS memory of past missions. Skipped if faiss is not installed
(pip install --user --break-system-packages faiss-cpu "numpy<2"; CI installs it)."""
import json
import os

import numpy as np
import pytest

pytest.importorskip('faiss')

from cai_operator.facts import build_facts  # noqa: E402
from cai_operator.memory import HashEmbedder, MissionMemory, mission_doc, situation  # noqa: E402

DATA = os.path.join(os.path.dirname(__file__), 'data')
RUNS = ['rover_rover', 'blackout_timeout', 'drone_label', 'unresolved']


def facts(name):
    with open(os.path.join(DATA, f'run_{name}.json')) as f:
        return build_facts(json.load(f))


def memory():
    mem = MissionMemory(HashEmbedder())
    mem.add([mission_doc(facts(n), seed) for seed, n in enumerate(RUNS)])
    return mem


def test_hash_embedder_is_deterministic_and_unit_length():
    e = HashEmbedder()
    a, b = e.encode(['route_a unresolved', 'route_a unresolved'])
    assert np.allclose(a, b) and np.isclose(np.linalg.norm(a), 1.0)


def test_mission_doc_says_absent_things_without_the_search_word():
    """A doc must not contain 'unresolved' or 'lost' when nothing was unresolved or lost:
    a word search for them would find it (measured: top-3 precision 0.33 -> 1.0)."""
    d = mission_doc(facts('drone_label'), 7)
    assert 'unresolved' not in d['text'] and 'lost' not in d['text']
    assert d['meta']['unresolved'] == [] and d['meta']['lost'] == 0
    u = mission_doc(facts('unresolved'), 3)
    assert 'Unresolved road: route_a' in u['text'] and u['meta']['unresolved'] == ['route_a']
    assert 'seed 3' in u['text'] and not u['meta']['asked']


def test_search_finds_the_matching_mission_first():
    hit = memory().search('a past mission with an unresolved road', k=1)[0]
    assert hit['meta']['seed'] == 3 and hit['score'] > 0


def test_search_filters_on_metadata_after_the_vector_search():
    hits = memory().search('evidence request reply', k=3, where=lambda m: not m['asked'])
    assert [h['meta']['seed'] for h in hits] == [3]


def test_situation_matches_its_own_doc_best():
    mem = memory()
    for seed, n in enumerate(RUNS):
        assert mem.search(situation(facts(n)), k=1)[0]['meta']['seed'] == seed


def test_save_and_load_give_the_same_answers(tmp_path):
    mem = memory()
    mem.save(str(tmp_path))
    back = MissionMemory.load(str(tmp_path))
    q = 'drone reports lost on the link'
    assert [h['meta']['seed'] for h in back.search(q, 4)] == \
        [h['meta']['seed'] for h in mem.search(q, 4)]
    assert json.load(open(tmp_path / 'meta.json')) == {'embedder': 'hash-512', 'count': 4}
