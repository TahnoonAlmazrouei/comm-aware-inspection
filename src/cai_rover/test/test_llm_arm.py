"""LLM arm plumbing (M4): no GPU, no model. A tiny fake OpenAI-compatible server stands in.

Uses its own test schema and fallback, so these pass whatever you put in llm_schema.py.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from cai_rover.decision import LinkBelief, RoverBrain, RoverConfig
from cai_rover.evidence_store import OBS_CLEAR, Evidence
from cai_rover.llm_arm import (AnswerCache, HttpClient, LLMArm, LLMError, Settings,
                               build_messages, describe)

SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['request', 'reason'],
          'properties': {'request': {'type': 'boolean'},
                         'reason': {'type': 'string', 'maxLength': 50}}}
GOOD = LinkBelief('good', 0.02, 0.01, 0.0, 1_000_000.0)


def fallback(x, cfg):
    return {'request': False, 'why': 'test fallback'}


def inputs():
    b = RoverBrain('compact_only', GOOD)
    b.on_report(Evidence('drone_1/1', 'drone_1', 1, 'route_a', OBS_CLEAR, 0.6, 10.0, 10.1), 10.2)
    return b.request_inputs(28.0)


class FakeServer:
    """Answers /v1/chat/completions with whatever `content` / `status` / `delay` say."""

    def __init__(self):
        self.content, self.status, self.delay, self.bodies = '{}', 200, 0.0, []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = (b'{"status": "ok"}' if self.path == '/health'
                        else b'{"data": [{"id": "fake-model.gguf"}]}')
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                n = int(self.headers['Content-Length'])
                outer.bodies.append(json.loads(self.rfile.read(n)))
                time.sleep(outer.delay)
                self.send_response(outer.status)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                reply = {'choices': [{'message': {'role': 'assistant',
                                                  'content': outer.content}}]}
                try:
                    self.wfile.write(json.dumps(reply).encode())
                except BrokenPipeError:
                    pass

        self.httpd = HTTPServer(('127.0.0.1', 0), H)
        self.url = f'http://127.0.0.1:{self.httpd.server_port}/v1'
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def server():
    s = FakeServer()
    yield s
    s.close()


def arm(url, tmp_path, timeout_s=2.0, cache=True):
    s = Settings(url=url, timeout_s=timeout_s,
                 cache_path=str(tmp_path / 'answers.jsonl') if cache else '')
    return LLMArm(HttpClient(s), SCHEMA, fallback, AnswerCache(s.cache_path))


def test_prompt_shows_only_request_inputs_and_the_schema():
    x = inputs()
    facts = describe(x)
    assert facts['candidate_road'] == 'route_a'
    assert facts['evidence_for_candidate']['drone_says'] == 'clear'
    assert 'value_s' not in json.dumps(facts)       # the LLM must not be handed the rule's answer
    assert 'good' not in json.dumps(facts).replace('"route_a"', '')  # nor the link profile name
    msgs = build_messages(x, SCHEMA)
    assert json.dumps(SCHEMA) in msgs[0]['content']


def test_request_asks_for_schema_constrained_deterministic_output(server, tmp_path):
    server.content = '{"request": true, "reason": "weak evidence"}'
    arm(server.url, tmp_path)(inputs(), RoverConfig())
    body = server.bodies[0]
    assert body['response_format']['type'] == 'json_schema'
    assert body['response_format']['json_schema']['schema'] == SCHEMA
    assert body['temperature'] == 0.0


def test_valid_answer_is_used(server, tmp_path):
    server.content = '{"request": true, "reason": "weak evidence"}'
    v = arm(server.url, tmp_path)(inputs(), RoverConfig())
    assert v['request'] is True and v['llm_fallback'] is False
    assert v['why'] == 'LLM: weak evidence'
    assert v['llm_answer'] == {'request': True, 'reason': 'weak evidence'}


@pytest.mark.parametrize('content,kind', [
    ('not json at all', 'not_json'),
    ('{"request": "yes", "reason": "x"}', 'schema_invalid'),
    ('{"request": true}', 'schema_invalid'),
    ('{"request": true, "reason": "' + 'x' * 80 + '"}', 'schema_invalid'),
])
def test_unusable_answer_falls_back_and_is_labelled(server, tmp_path, content, kind):
    server.content = content
    v = arm(server.url, tmp_path)(inputs(), RoverConfig())
    assert v['llm_fallback'] is True and v['llm_error'] == kind
    assert v['request'] is False and v['why'].startswith(f'fallback ({kind})')


def test_server_down_falls_back(tmp_path):
    v = arm('http://127.0.0.1:9/v1', tmp_path)(inputs(), RoverConfig())
    assert v['llm_fallback'] is True and v['llm_error'] == 'unreachable'


def test_slow_server_times_out_and_falls_back(server, tmp_path):
    server.content, server.delay = '{"request": true, "reason": "late"}', 1.0
    t0 = time.perf_counter()
    v = arm(server.url, tmp_path, timeout_s=0.3)(inputs(), RoverConfig())
    assert v['llm_error'] == 'timeout'
    assert time.perf_counter() - t0 < 0.9


def test_http_error_falls_back(server, tmp_path):
    server.status = 500
    v = arm(server.url, tmp_path)(inputs(), RoverConfig())
    assert v['llm_error'] == 'http_error'


def test_cache_replays_the_same_answer_without_the_server(server, tmp_path):
    server.content = '{"request": true, "reason": "weak evidence"}'
    first = arm(server.url, tmp_path)(inputs(), RoverConfig())
    server.close()
    again = arm('http://127.0.0.1:9/v1', tmp_path)(inputs(), RoverConfig())   # fresh arm, no server
    assert again['llm_cached'] is True and first['llm_cached'] is False
    assert again['request'] == first['request'] and again['why'] == first['why']
    assert again['llm_latency_s'] == first['llm_latency_s']


def test_failures_are_not_cached(server, tmp_path):
    server.content = 'garbage'
    arm(server.url, tmp_path)(inputs(), RoverConfig())
    server.content = '{"request": true, "reason": "ok now"}'
    v = arm(server.url, tmp_path)(inputs(), RoverConfig())
    assert v['llm_fallback'] is False


def test_health_and_model_name(server):
    c = HttpClient(Settings(url=server.url))
    assert c.healthy()[0] is True
    assert c.served_model() == 'fake-model.gguf'
    assert HttpClient(Settings(url='http://127.0.0.1:9/v1')).healthy()[0] is False


def test_bad_schema_is_refused_at_start(tmp_path):
    with pytest.raises(Exception):
        LLMArm(None, {'type': 'not-a-type'}, fallback, AnswerCache(''))


def test_llmerror_carries_kind():
    assert LLMError('timeout', 'x').kind == 'timeout'


def test_prompt_versions_have_separate_cache_entries(server, tmp_path):
    from cai_rover.llm_arm import PROMPTS
    assert {'m4-v1', 'm4-v2'} <= set(PROMPTS)
    s = Settings(url=server.url, cache_path=str(tmp_path / 'a.jsonl'))
    server.content = '{"request": true, "reason": "v1"}'
    v1 = LLMArm(HttpClient(s), SCHEMA, fallback, AnswerCache(s.cache_path), prompt_version='m4-v1')
    assert v1(inputs(), RoverConfig())['llm_prompt'] == 'm4-v1'
    server.content = '{"request": false, "reason": "v2"}'
    v2 = LLMArm(HttpClient(s), SCHEMA, fallback, AnswerCache(s.cache_path), prompt_version='m4-v2')
    out = v2(inputs(), RoverConfig())
    assert out['llm_cached'] is False and out['request'] is False
    assert 'loss_now' in server.bodies[-1]['messages'][0]['content']
    with pytest.raises(ValueError):
        LLMArm(HttpClient(s), SCHEMA, fallback, AnswerCache(''), prompt_version='nope')
