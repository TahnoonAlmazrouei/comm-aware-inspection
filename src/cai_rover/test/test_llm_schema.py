"""Requirements for YOUR PIECE (M4): llm_schema.py. Spec: docs/lessons/m4-llm-spec.md.

These test WHAT the contract must guarantee, not how you write it. Run only these with:
    cd src/cai_rover && python3 -m pytest -q test/test_llm_schema.py
"""
import copy
import json
import time

import pytest
from jsonschema import Draft202012Validator

from cai_rover.decision import LinkBelief, RoverBrain, RoverConfig
from cai_rover.evidence_store import OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN, Evidence
from cai_rover.llm_schema import DECISION_SCHEMA, EXAMPLE_ANSWER, fallback

# Keywords llama.cpp's json-schema-to-grammar converter handles well. Anything else may be
# silently ignored by the grammar (then only the rover's own validation catches it).
GRAMMAR_SAFE = {'$schema', 'type', 'properties', 'required', 'additionalProperties',
                'enum', 'const', 'minLength', 'maxLength', 'minimum', 'maximum',
                'items', 'minItems', 'maxItems', 'description', 'title', 'pattern'}

GOOD = LinkBelief('good', 0.02, 0.01, 0.0, 1_000_000.0)
DEGRADED = LinkBelief('degraded', 0.2, 0.3, 0.15, 64_000.0)
BLACKOUT = LinkBelief('blackout', 0.2, 0.3, 0.15, 64_000.0)


def valid(obj):
    return Draft202012Validator(DECISION_SCHEMA).is_valid(obj)


def keywords(schema):
    """Every JSON Schema keyword used anywhere in the schema (property NAMES are not keywords)."""
    found = set()
    if isinstance(schema, dict):
        for k, v in schema.items():
            found.add(k)
            if k == 'properties':
                for sub in v.values():
                    found |= keywords(sub)
            elif isinstance(v, dict):
                found |= keywords(v)
            elif isinstance(v, list) and k != 'required' and k != 'enum':
                for sub in v:
                    found |= keywords(sub)
    return found


# ------------------------------------------------------------------ step 1: the schema
def test_schema_is_a_valid_json_schema():
    assert DECISION_SCHEMA, 'DECISION_SCHEMA is empty'
    Draft202012Validator.check_schema(DECISION_SCHEMA)
    json.dumps(DECISION_SCHEMA)          # must be sendable as JSON


def test_example_answer_matches_the_schema():
    assert valid(EXAMPLE_ANSWER)
    assert isinstance(EXAMPLE_ANSWER['request'], bool)
    assert isinstance(EXAMPLE_ANSWER['reason'], str)


def test_top_level_shape_is_fixed():
    assert DECISION_SCHEMA.get('type') == 'object'
    props = DECISION_SCHEMA.get('properties', {})
    assert props.get('request', {}).get('type') == 'boolean'
    assert props.get('reason', {}).get('type') == 'string'
    assert {'request', 'reason'} <= set(DECISION_SCHEMA.get('required', []))


@pytest.mark.parametrize('bad', [
    lambda a: a.pop('request'),                       # missing decision
    lambda a: a.update(request='yes'),                # a string is not a decision
    lambda a: a.update(request=1),                    # neither is a number
    lambda a: a.update(reason=None),
    lambda a: a.update(unexpected_field=True),        # the model may not invent fields
])
def test_schema_rejects_malformed_answers(bad):
    a = copy.deepcopy(EXAMPLE_ANSWER)
    bad(a)
    assert not valid(a)


def test_schema_rejects_non_objects():
    for a in ([], 'request', True, None, [EXAMPLE_ANSWER]):
        assert not valid(a)


def test_reason_length_is_bounded():
    """An unbounded string lets the model talk for seconds while the rover waits at J."""
    a = copy.deepcopy(EXAMPLE_ANSWER)
    a['reason'] = 'x' * 1000
    assert not valid(a)


def test_schema_only_uses_grammar_safe_keywords():
    unsupported = keywords(DECISION_SCHEMA) - GRAMMAR_SAFE
    assert not unsupported, f'llama.cpp may ignore: {sorted(unsupported)}'


# ------------------------------------------------------------------ step 2: the fallback
def _inputs(link, **reports):
    b = RoverBrain('compact_only', link)
    for n, (route, (obs, conf)) in enumerate(reports.items(), start=1):
        b.on_report(Evidence(f'drone_1/{n}', 'drone_1', n, route, obs, conf, 10.0, 10.1), 10.2)
    return b.request_inputs(28.0)


CASES = [
    ('no evidence, good link', _inputs(GOOD)),
    ('confident clear, good link', _inputs(GOOD, route_a=(OBS_CLEAR, 0.97))),
    ('weak clear, degraded link', _inputs(DEGRADED, route_a=(OBS_CLEAR, 0.6))),
    ('uncertain, degraded link', _inputs(DEGRADED, route_a=(OBS_UNCERTAIN, 0.9))),
    ('blocked vs uncertain, blackout', _inputs(BLACKOUT, route_a=(OBS_BLOCKED, 0.7),
                                               route_b=(OBS_UNCERTAIN, 0.5))),
]


@pytest.mark.parametrize('name,x', CASES, ids=[c[0] for c in CASES])
def test_fallback_returns_a_method_verdict(name, x):
    v = fallback(x, RoverConfig())
    assert isinstance(v, dict)
    assert isinstance(v['request'], bool)
    assert isinstance(v['why'], str) and v['why']


@pytest.mark.parametrize('name,x', CASES, ids=[c[0] for c in CASES])
def test_fallback_is_deterministic_and_instant(name, x):
    """The fallback runs exactly when the LLM failed: it must not wait or call anything."""
    t0 = time.perf_counter()
    first = [fallback(x, RoverConfig())['request'] for _ in range(20)]
    assert time.perf_counter() - t0 < 0.1
    assert len(set(first)) == 1
