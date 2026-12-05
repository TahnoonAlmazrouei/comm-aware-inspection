"""YOUR PIECE (M4): the contract between the rover and the LLM.

Spec: docs/lessons/m4-llm-spec.md. Tests: test/test_llm_schema.py (they fail until you fill this in).
Plain Python, no ROS, no network. llm_arm.py imports these three names and nothing else from here.

1. DECISION_SCHEMA  JSON Schema the LLM's answer must match. llama-server turns it into a grammar,
                    so the model can only type answers of this shape; the rover validates again anyway.
2. EXAMPLE_ANSWER   One answer that matches your schema (used by the tests, not shown to the model).
3. fallback()       What the rover does when the LLM answer is unusable (server down, timeout,
                    not JSON, schema mismatch). Every use is counted in the results.

Fixed by the rest of the code (the tests check these):
  - the answer is a JSON object with a boolean "request" and a string "reason";
  - fallback(x, cfg) returns {'request': bool, 'why': str} and never raises.
Everything else (limits, extra fields, which rule the fallback uses) is your design.
"""
from typing import Dict
# Design (Tahnoon, M4):
# - reason max 120 chars: one plain sentence for the trace (~30 tokens, ~0.8 s at 40 tok/s).
# - reason BEFORE request: "think, then decide"; the model writes its reasoning first and
#   the decision can use it. Python dicts keep insertion order, so this order reaches the grammar.
DECISION_SCHEMA: Dict = {
    'type': 'object',
    'properties': {
        'reason': {'type': 'string', 'minLength': 1, 'maxLength': 120},
        'request': {'type': 'boolean'},
    },
    'required': ['reason', 'request'],
    'additionalProperties': False,
}

EXAMPLE_ANSWER: Dict = {
    'reason': 'Weak clear report (0.6) and the reply is cheap compared with a blocked entry.',
    'request': True,
}


def fallback(x, cfg) -> Dict:
    """When the LLM answer is unusable, the fixed-threshold baseline decides.

    Design (Tahnoon, M4): a simple, explainable rule is more reliable than never asking.
    Trade-off: it asks often on degraded links (M3: 101 requests vs 45 for value_of_evidence).
    Every use is counted in the "LLM arm health" table.
    """
    from cai_rover.decision import fixed_threshold   # imported here: decision.py loads this module lazily
    return fixed_threshold(x, cfg)
