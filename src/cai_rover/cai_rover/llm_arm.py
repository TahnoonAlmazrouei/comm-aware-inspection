"""LLM arm (M4): a local LLM decides only "request evidence or not" at junction J.

Same RequestInputs as every other method, same RoverBrain, same fast loop. The LLM never sees the
true state of a route, and it never drives: the rover's route choice after the reply is the same
code for all methods.

    RequestInputs --prompt--> llama-server (OpenAI-compatible, JSON schema -> grammar)
                  <--JSON---  {"request": ..., "reason": ..., <your fields>}
    validate with llm_schema.DECISION_SCHEMA  -> ok: use it
                                              -> not ok: llm_schema.fallback(), counted

Settings (environment variables, so the fast loop and the ROS node read the same ones):
  CAI_LLM_URL        base URL of the OpenAI-compatible API   default http://127.0.0.1:8080/v1
  CAI_LLM_MODEL      model name (cache key)                  default: asked from GET /v1/models
  CAI_LLM_TIMEOUT_S  give up on one answer after this        default 10
  CAI_LLM_CACHE      JSONL answer cache ('' = no cache)      default ~/.cache/cai_llm/answers.jsonl
  CAI_LLM_PROMPT     prompt version (PROMPTS below)          default m4-v1

The cache makes runs repeatable: the same prompt, model and schema always get the stored answer,
so a rerun of the table gives identical numbers and costs no GPU time.
"""
import hashlib
import json
import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from cai_rover.evidence_store import OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN

# Prompt versions are part of the cache key. Never edit a version's text after a full run used it:
# add a new version instead (ADR-0008 rule 2). Choose one with CAI_LLM_PROMPT (default m4-v1).
PROMPT_VERSION = 'm4-v1'
OBS_NAMES = {OBS_CLEAR: 'clear', OBS_BLOCKED: 'blocked', OBS_UNCERTAIN: 'uncertain'}

SYSTEM_PROMPT = """You are the decision module of a ground rover inspecting service roads after a storm.
The rover is at junction J. Two equally long roads lead to the pump station: the CANDIDATE road
(the one the rover will drive first unless it learns otherwise) and the OTHER road.
A drone surveyed both roads from the air; its reports can be wrong or ambiguous.

Your only decision: should the rover REQUEST a focused look at the candidate road from the drone
before choosing a road?
- Requesting costs time: the rover waits at J (expected_wait_s, at most timeout_s) and the
  request + reply use the radio link (bytes; each byte is worth seconds_per_byte seconds).
- The reply arrives only with probability p_reply; when it arrives it is correct with
  probability reply_accuracy.
- Not requesting: the rover decides from the current evidence. Driving into a blocked candidate
  wastes about cost_if_go_and_blocked_s; detouring away from a clear candidate wastes about
  cost_if_detour_and_clear_s.
- p_clear is the rover's current belief that the candidate is clear (0.5 = no information).
Request only if the expected time saved by a better-informed choice is worth more than the cost.

Answer with one JSON object that matches this JSON Schema, and nothing else:
{schema}"""


# m4-v2 (written 5 Dec after the three probes, before any v2 run; never tuned on held-out seeds):
# v1's reasons were one template sentence, cut at 120 chars before any number appeared, and the
# decisions ignored the numbers (asked at p_clear 0.97, did not ask at 0.5). v2 asks the model to
# put two estimates into the reason first. It does not give the value-of-evidence formula.
SYSTEM_PROMPT_V2 = SYSTEM_PROMPT.replace(
    """Request only if the expected time saved by a better-informed choice is worth more than the cost.
""",
    """Request only if the expected time saved by a better-informed choice is worth more than the cost.
Asking can only help if the reply could change which road the rover drives, and only if it is
likely to arrive. When p_clear is close to 0 or 1, the choice is already clear.

Before deciding, estimate two numbers and write them FIRST in reason, as short as this:
"loss_now ~X s; ask_cost ~Y s; <few words>"
- loss_now: expected seconds lost if the rover chooses now (chance its choice is wrong x the cost
  of that wrong choice).
- ask_cost: expected_wait_s + bytes x seconds_per_byte.
""")

PROMPTS = {'m4-v1': SYSTEM_PROMPT, 'm4-v2': SYSTEM_PROMPT_V2}


def describe(x) -> Dict:
    """The facts the LLM sees: RequestInputs in plain names and units.

    Same information as the value-of-evidence rule, nothing more. The link profile NAME is left
    out on purpose: it says "blackout", which the rover's own link belief cannot know (the rover
    only has the nominal numbers). Showing it would give the LLM an unfair hint.
    """
    return {
        'candidate_road': x.route_id,
        'evidence_for_candidate': None if x.observation is None else {
            'drone_says': OBS_NAMES.get(x.observation, 'unknown'),
            'confidence': round(x.confidence, 3),
            'age_s': round(x.age_s, 1)},
        'p_clear': round(x.p_clear, 3),
        'p_clear_other_road': round(x.p_clear_other, 3),
        'p_reply': round(x.p_reply, 3),
        'reply_accuracy': x.offer.accuracy,
        'expected_wait_s': round(x.expected_wait_s, 2),
        'timeout_s': round(x.timeout_s, 2),
        'bytes': x.bytes,
        'seconds_per_byte': x.offer.seconds_per_byte,
        'cost_if_go_and_blocked_s': round(x.costs.blocked_entry_s, 2),
        'cost_if_detour_and_clear_s': round(x.costs.needless_detour_s, 2),
    }


def build_messages(x, schema: Dict, version: str = PROMPT_VERSION) -> List[Dict]:
    return [
        {'role': 'system', 'content': PROMPTS[version].replace('{schema}', json.dumps(schema))},
        {'role': 'user', 'content': 'Situation at J:\n' + json.dumps(describe(x), indent=1)},
    ]


class LLMError(Exception):
    """Why an answer could not be used. `kind` goes into the trace and the fallback count."""

    def __init__(self, kind: str, detail: str = ''):
        super().__init__(f'{kind}: {detail}')
        self.kind, self.detail = kind, detail


@dataclass
class Settings:
    url: str = 'http://127.0.0.1:8080/v1'
    model: str = 'local'
    timeout_s: float = 10.0
    cache_path: str = os.path.expanduser('~/.cache/cai_llm/answers.jsonl')
    max_tokens: int = 256

    @classmethod
    def from_env(cls) -> 'Settings':
        d = cls()
        return cls(url=os.environ.get('CAI_LLM_URL', d.url).rstrip('/'),
                   model=os.environ.get('CAI_LLM_MODEL', d.model),
                   timeout_s=float(os.environ.get('CAI_LLM_TIMEOUT_S', d.timeout_s)),
                   cache_path=os.path.expanduser(os.environ.get('CAI_LLM_CACHE', d.cache_path)))


class HttpClient:
    """POST /chat/completions to an OpenAI-compatible server (llama-server, vLLM, Ollama)."""

    def __init__(self, s: Settings):
        self.s = s

    def payload(self, messages: List[Dict], schema: Dict) -> Dict:
        return {
            'model': self.s.model, 'messages': messages,
            'temperature': 0.0, 'seed': 0, 'max_tokens': self.s.max_tokens,
            # llama-server: turns the schema into a grammar, so only matching JSON can be typed.
            'response_format': {'type': 'json_schema',
                                'json_schema': {'name': 'request_decision', 'strict': True,
                                                'schema': schema}},
            # llama-server: KV-cache reuse can change logits slightly; off for repeatability.
            'cache_prompt': False,
        }

    def complete_response(self, messages: List[Dict], schema: Dict) -> Dict:
        body = json.dumps(self.payload(messages, schema)).encode()
        req = urllib.request.Request(self.s.url + '/chat/completions', data=body,
                                     headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=self.s.timeout_s) as r:
                reply = json.loads(r.read())
        except (socket.timeout, TimeoutError) as e:
            raise LLMError('timeout', str(e))
        except urllib.error.HTTPError as e:
            raise LLMError('http_error', f'{e.code} {e.read()[:200]!r}')
        except urllib.error.URLError as e:
            kind = 'timeout' if isinstance(e.reason, (socket.timeout, TimeoutError)) else 'unreachable'
            raise LLMError(kind, str(e.reason))
        except ValueError as e:
            raise LLMError('http_error', f'server reply is not JSON: {e}')
        return reply

    def complete(self, messages: List[Dict], schema: Dict) -> str:
        return response_text(self.complete_response(messages, schema))

    def served_model(self) -> Optional[str]:
        """GET /models: the model file the server actually loaded (part of the cache key)."""
        try:
            with urllib.request.urlopen(self.s.url + '/models', timeout=3) as r:
                return json.loads(r.read())['data'][0]['id']
        except Exception:  # noqa: BLE001 - unknown is fine, the env name is used instead
            return None

    def healthy(self) -> Tuple[bool, str]:
        """llama-server: GET /health (outside /v1) is 200 once the model is loaded."""
        base = self.s.url[:-3] if self.s.url.endswith('/v1') else self.s.url
        try:
            with urllib.request.urlopen(base + '/health', timeout=3) as r:
                return r.status == 200, r.read().decode()[:200]
        except Exception as e:  # noqa: BLE001 - any failure means "not ready"
            return False, str(e)


def response_text(reply: Dict) -> str:
    try:
        text = reply['choices'][0]['message']['content']
    except (KeyError, IndexError, TypeError):
        raise LLMError('http_error', f'unexpected reply shape: {str(reply)[:200]}')
    if not isinstance(text, str):
        raise LLMError('http_error', 'response content must be text')
    return text


def parse_decision(text: str, validator) -> Dict:
    """Validate the same response object for the rover and the M8 benchmark."""
    try:
        obj = json.loads(text)
    except (TypeError, ValueError):
        raise LLMError('not_json', repr(text)[:200])
    errors = sorted(validator.iter_errors(obj), key=lambda e: list(e.path))
    if errors:
        raise LLMError('schema_invalid', errors[0].message[:200])
    return obj


class AnswerCache:
    """Append-only JSONL: one line per (prompt, model, schema) -> raw answer + latency."""

    def __init__(self, path: str):
        self.path, self.mem = path, {}
        if path and os.path.exists(path):
            with open(path) as f:
                for line in f:
                    if line.strip():
                        e = json.loads(line)
                        self.mem[e['key']] = e

    @staticmethod
    def key(model: str, messages: List[Dict], schema: Dict, version: str = PROMPT_VERSION) -> str:
        blob = json.dumps({'v': version, 'model': model, 'messages': messages,
                           'schema': schema}, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def get(self, key: str) -> Optional[Dict]:
        return self.mem.get(key)

    def put(self, key: str, text: str, latency_s: float, version: str = PROMPT_VERSION) -> None:
        e = {'key': key, 'text': text, 'latency_s': round(latency_s, 4), 'v': version}
        self.mem[key] = e
        if self.path:
            os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
            with open(self.path, 'a') as f:
                f.write(json.dumps(e) + '\n')


class LLMArm:
    """One method for METHODS: (RequestInputs, RoverConfig) -> verdict dict."""

    def __init__(self, client, schema: Dict, fallback: Callable, cache: AnswerCache,
                 model: str = 'local', prompt_version: str = PROMPT_VERSION):
        if prompt_version not in PROMPTS:
            raise ValueError(f'unknown prompt {prompt_version!r}; known: {sorted(PROMPTS)}')
        self.client, self.schema, self.fallback, self.cache = client, schema, fallback, cache
        self.model, self.prompt_version = model, prompt_version
        from jsonschema import Draft202012Validator
        Draft202012Validator.check_schema(schema)
        self.validator = Draft202012Validator(schema)

    def ask(self, x) -> Tuple[Dict, float, bool, str]:
        """Answer object, latency (s), cache hit, raw text. Raises LLMError if unusable."""
        messages = build_messages(x, self.schema, self.prompt_version)
        key = AnswerCache.key(self.model, messages, self.schema, self.prompt_version)
        hit = self.cache.get(key)
        if hit is not None:
            text, latency, cached = hit['text'], hit['latency_s'], True
        else:
            t0 = time.perf_counter()
            text = self.client.complete(messages, self.schema)
            latency, cached = time.perf_counter() - t0, False
            # Only usable answers are cached: a failure is retried on the next run.
        obj = parse_decision(text, self.validator)
        if not cached:
            self.cache.put(key, text, latency, self.prompt_version)
        return obj, latency, cached, text

    def __call__(self, x, cfg) -> Dict:
        try:
            obj, latency, cached, _ = self.ask(x)
        except LLMError as e:
            v = dict(self.fallback(x, cfg))
            v['why'] = f'fallback ({e.kind}): {v["why"]}'
            v.update(llm_fallback=True, llm_error=e.kind, llm_error_detail=e.detail[:200])
            return v
        return {'request': obj['request'], 'why': f'LLM: {obj["reason"]}', 'llm_answer': obj,
                'llm_prompt': self.prompt_version,
                'llm_fallback': False, 'llm_latency_s': round(latency, 3), 'llm_cached': cached}


_default: Optional[LLMArm] = None


def default_arm() -> LLMArm:
    """Built on first use from the environment and llm_schema.py (your piece)."""
    global _default
    if _default is None:
        from cai_rover.llm_schema import DECISION_SCHEMA, fallback
        s = Settings.from_env()
        client = HttpClient(s)
        if 'CAI_LLM_MODEL' not in os.environ:      # ask the server which model file it serves
            s.model = client.served_model() or s.model
        _default = LLMArm(client, DECISION_SCHEMA, fallback, AnswerCache(s.cache_path),
                          model=s.model,
                          prompt_version=os.environ.get('CAI_LLM_PROMPT', PROMPT_VERSION))
    return _default


def llm_decide(x, cfg) -> Dict:
    return default_arm()(x, cfg)
