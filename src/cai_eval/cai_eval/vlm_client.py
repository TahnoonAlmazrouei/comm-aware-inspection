"""M7: ask a local VLM "is this road blocked?" and read P(yes) from its token probabilities.

Zero-shot, no fine-tuning (ADR-0011). Server: llama-server with a Qwen3-VL GGUF + mmproj,
OpenAI-compatible /v1/chat/completions. One output token, temperature 0, top_logprobs 20:
    p_raw = P("yes") / (P("yes") + P("no"))      summed over case / leading-space variants
That number is the RAW confidence; calibration.py maps it to a probability we can trust.
If the reply has no usable logprobs, the answer is counted as a fallback (p_raw = 0.5).

This is the drone's perception: it sees only pixels. It never reads labels or the run folder.
"""
import base64
import hashlib
import io
import json
import math
import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

PROMPT = (
    'This is a top-down image from a drone over a facility after a storm. A road corridor runs '
    'left to right through the middle of the image, between an outer wall and a building. '
    'Is the corridor blocked: is there debris lying across the full width of the road, so that '
    'a small ground robot could not drive past it? Small objects at the edge of the road do not '
    'block it. Answer with one word: yes or no.')
PROMPT_VERSION = 'v1'
YES = {'yes'}
NO = {'no'}


@dataclass
class VlmSettings:
    url: str = 'http://127.0.0.1:8081/v1'
    model: str = 'qwen3-vl-4b-instruct-q4_k_m'
    timeout_s: float = 60.0
    top_logprobs: int = 20

    @classmethod
    def from_env(cls) -> 'VlmSettings':
        d = cls()
        return cls(url=os.environ.get('CAI_VLM_URL', d.url).rstrip('/'),
                   model=os.environ.get('CAI_VLM_MODEL', d.model),
                   timeout_s=float(os.environ.get('CAI_VLM_TIMEOUT_S', d.timeout_s)))


def png_bytes(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


def payload(png: bytes, s: VlmSettings, prompt: str = PROMPT) -> Dict:
    url = 'data:image/png;base64,' + base64.b64encode(png).decode()
    return {
        'model': s.model, 'temperature': 0.0, 'seed': 0, 'max_tokens': 1,
        'logprobs': True, 'top_logprobs': s.top_logprobs, 'cache_prompt': False,
        'messages': [{'role': 'user', 'content': [
            {'type': 'image_url', 'image_url': {'url': url}},
            {'type': 'text', 'text': prompt}]}],
    }


def p_yes_from_reply(reply: Dict) -> Tuple[Optional[float], str, str]:
    """(p_raw or None, answer text, why). None means: no yes/no token in the top logprobs."""
    try:
        choice = reply['choices'][0]
        text = (choice.get('message') or {}).get('content') or ''
        top = choice['logprobs']['content'][0]['top_logprobs']
    except (KeyError, IndexError, TypeError):
        return None, '', 'no logprobs in reply'
    py = sum(math.exp(t['logprob']) for t in top if t['token'].strip().lower() in YES)
    pn = sum(math.exp(t['logprob']) for t in top if t['token'].strip().lower() in NO)
    if py + pn <= 0.0:
        return None, text, 'neither yes nor no in top logprobs'
    return py / (py + pn), text, f'p_yes={py:.4f} p_no={pn:.4f}'


class VlmError(RuntimeError):
    pass


class VlmClient:
    def __init__(self, s: VlmSettings):
        self.s = s

    def ask(self, png: bytes) -> Dict:
        body = json.dumps(payload(png, self.s)).encode()
        req = urllib.request.Request(self.s.url + '/chat/completions', data=body,
                                     headers={'Content-Type': 'application/json'})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.s.timeout_s) as r:
                reply = json.loads(r.read())
        except (socket.timeout, TimeoutError, urllib.error.URLError, ValueError) as e:
            raise VlmError(str(e))
        latency = time.perf_counter() - t0
        p, text, why = p_yes_from_reply(reply)
        return {'p_raw': 0.5 if p is None else round(p, 6), 'fallback': p is None,
                'answer': text.strip()[:20], 'why': why, 'latency_s': round(latency, 3)}

    def healthy(self) -> Tuple[bool, str]:
        base = self.s.url[:-3] if self.s.url.endswith('/v1') else self.s.url
        try:
            with urllib.request.urlopen(base + '/health', timeout=3) as r:
                return r.status == 200, r.read().decode()[:200]
        except Exception as e:  # noqa: BLE001
            return False, str(e)


def cache_key(png: bytes, s: VlmSettings) -> str:
    h = hashlib.sha256(png)
    h.update(f'|{PROMPT_VERSION}|{PROMPT}|{s.model}'.encode())
    return h.hexdigest()[:24]
