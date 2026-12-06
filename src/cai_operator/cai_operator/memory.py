"""Long-term memory of the operator agent: past missions in a FAISS vector index (M6).

    run JSON (seeds 0-99, every method and link) --mission_doc--> one line of text + metadata
                                                 --Embedder-->    unit vector
                                                 --FAISS IndexFlatIP--> cosine search

Why a vector index and not a SQL table? The operator asks in words ("a mission like this one",
"where the reply came too late"). Similarity search finds near matches without a query language.
The index stores past TRACES only (what the robots logged), never ground truth.

Why seeds 0-99? The results tables use held-out seeds from 100. Memory comes from the tuning
seeds, so a question about seed 104 never retrieves seed 104 itself.

Embedders:
  hash   (default) feature-hashed words and word pairs, no download, deterministic. The documents
         are templated text, so word overlap is a good similarity measure (ADR-0010).
  minilm sentence-transformers/all-MiniLM-L6-v2, if that package is installed. Optional.
"""
import hashlib
import json
import os
import re
from typing import Callable, Dict, List, Optional

import numpy as np

from cai_operator.facts import ROUTES, _f
from cai_operator.tools import lost_report_ids, requests

_WORD = re.compile(r'[a-z_]+|\d+(?:\.\d+)?')


# ------------------------------------------------------------------ documents
def mission_doc(facts: Dict, seed: int) -> Dict:
    """One past mission as text (what the LLM reads and cites) + metadata (what tests check)."""
    m, lab = facts['mission'], facts['labels']
    reqs = requests(facts)
    asked = bool(reqs)
    in_time = any(q['in_time'] for q in reqs)
    lost = lost_report_ids(facts)
    roads = '; '.join(
        f'{r} {lab[r]["label"]}' + (f' by {lab[r]["by"]}' if lab[r].get('by') else '')
        for r in ROUTES)
    ask = ('asked the drone for evidence and the reply arrived in time' if asked and in_time else
           'asked the drone for evidence but no reply arrived in time' if asked else
           'did not ask the drone for evidence')
    unresolved = [r for r in ROUTES if lab[r]['label'] == 'unresolved']
    # Wording matters for retrieval: "No road unresolved" would match a search for "unresolved",
    # so absent things are said with other words ("every report arrived", "all roads resolved").
    lost_txt = (f'{len(lost)} drone report(s) lost on the link.' if lost else
                'Every drone report arrived.')
    unres_txt = ('Unresolved road: ' + ', '.join(unresolved) + '.' if unresolved else
                 'All roads resolved.')
    text = (f'Past mission seed {seed}, link {m["link"]}, method {m["method"]}: {roads}. '
            f'The rover {ask}. {lost_txt} {unres_txt} '
            f'Rover {"reached" if m["reached_p"] else "did not reach"} pump station P; mission '
            f'ended t={_f(m["mission_time_s"])}.')
    meta = {'seed': seed, 'link': m['link'], 'method': m['method'],
            'labels': {r: f'{lab[r]["label"]}/{lab[r].get("by")}' for r in ROUTES},
            'asked': asked, 'reply_in_time': in_time, 'lost': len(lost),
            'unresolved': unresolved, 'reached_p': m['reached_p']}
    return {'text': text, 'meta': meta}


def situation(facts: Dict) -> str:
    """The current mission in the same words as mission_doc, used to build the search query."""
    d = mission_doc(facts, seed=-1)['text']
    return d.split(': ', 1)[1]


# ------------------------------------------------------------------ embedders
class HashEmbedder:
    """Bag of words + word pairs, hashed into `dim` buckets, L2-normalised. No model, no download."""

    name = 'hash-512'

    def __init__(self, dim: int = 512):
        self.dim = dim

    def _bucket(self, tok: str) -> int:
        return int.from_bytes(hashlib.md5(tok.encode()).digest()[:4], 'little') % self.dim

    def encode(self, texts: List[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype='float32')
        for row, t in enumerate(texts):
            words = _WORD.findall(t.lower())
            for tok in words + [a + ' ' + b for a, b in zip(words, words[1:])]:
                out[row, self._bucket(tok)] += 1.0
        norm = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.maximum(norm, 1e-9)


class MiniLMEmbedder:
    name = 'all-MiniLM-L6-v2'

    def __init__(self):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')

    def encode(self, texts: List[str]) -> np.ndarray:
        return self.model.encode(texts, normalize_embeddings=True).astype('float32')


def make_embedder(name: str):
    return MiniLMEmbedder() if name == 'minilm' else HashEmbedder()


# ------------------------------------------------------------------ the index
class MissionMemory:
    """FAISS inner-product index over unit vectors = cosine similarity, plus the documents."""

    def __init__(self, embedder=None):
        import faiss
        self.faiss, self.embedder = faiss, embedder or HashEmbedder()
        self.docs: List[Dict] = []
        self.index = None

    def add(self, docs: List[Dict]) -> None:
        vecs = self.embedder.encode([d['text'] for d in docs])
        if self.index is None:
            self.index = self.faiss.IndexFlatIP(vecs.shape[1])
        self.index.add(vecs)
        self.docs += docs

    def search(self, query: str, k: int = 3,
               where: Optional[Callable[[Dict], bool]] = None) -> List[Dict]:
        """Top-k documents by cosine similarity. `where` filters on metadata AFTER the vector
        search (over-fetch, then filter), the usual way to combine FAISS with metadata."""
        if not self.docs:
            return []
        fetch = len(self.docs) if where else k
        scores, idx = self.index.search(self.embedder.encode([query]), fetch)
        out = []
        for s, i in zip(scores[0], idx[0]):
            if i < 0:
                continue
            d = self.docs[i]
            if where is None or where(d['meta']):
                out.append({**d, 'score': round(float(s), 4)})
            if len(out) == k:
                break
        return out

    def save(self, folder: str) -> None:
        os.makedirs(folder, exist_ok=True)
        self.faiss.write_index(self.index, os.path.join(folder, 'missions.faiss'))
        with open(os.path.join(folder, 'missions.jsonl'), 'w') as f:
            for d in self.docs:
                f.write(json.dumps(d) + '\n')
        with open(os.path.join(folder, 'meta.json'), 'w') as f:
            json.dump({'embedder': self.embedder.name, 'count': len(self.docs)}, f)

    @classmethod
    def load(cls, folder: str) -> 'MissionMemory':
        with open(os.path.join(folder, 'meta.json')) as f:
            meta = json.load(f)
        emb = MiniLMEmbedder() if meta['embedder'] == MiniLMEmbedder.name else HashEmbedder()
        mem = cls(emb)
        mem.index = mem.faiss.read_index(os.path.join(folder, 'missions.faiss'))
        with open(os.path.join(folder, 'missions.jsonl')) as f:
            mem.docs = [json.loads(line) for line in f if line.strip()]
        return mem
