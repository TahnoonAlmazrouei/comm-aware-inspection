# M4 spec: your piece, the LLM contract (`cai_rover/llm_schema.py`)

## Why this piece matters
An LLM is a text generator. A rover needs one bit: ask the drone, or not. The **schema** is the
contract that turns free text into that bit, and the **fallback** is what the rover does when the
contract is broken (server down, too slow, garbage). Robotics teams that put LLMs in a loop spend
most of their care exactly here: the model is replaceable, the contract and the failure path are not.

Everyday comparison: a form at a bank counter. The schema is the form (which boxes, which values are
allowed); the fallback is the clerk's standing rule for a form that comes back blank or illegible.

Two layers of protection, both already wired in `llm_arm.py`:
1. **Grammar.** llama-server converts your schema into a grammar, so the model can only type JSON of
   that shape. This is "constrained decoding".
2. **Validation.** The rover validates the answer again with `jsonschema`. The grammar may ignore a
   keyword, the server may be a different one, or a cached answer may be from an older schema.

## Step 1: `DECISION_SCHEMA` and `EXAMPLE_ANSWER`
Fixed (the rest of the code relies on it): a JSON **object** with
- `request`: boolean, required. The decision.
- `reason`: string, required. Goes into the trace as "why".

Your design questions (decide, then write one line in the module docstring for each):
| Question | Why it matters |
|---|---|
| Max length of `reason`? | The model types every character while the rover waits at J. ~40 tokens per answer is a good target. A test requires *some* bound. |
| Extra fields? e.g. a `confidence` number 0..1, or which input mattered most (`enum` of input names) | More fields = more to audit later (M5 operator agent can cite them, M8 can train on them), but more tokens and more ways to be invalid. |
| Field order in `properties`? | The model writes fields in that order. `reason` before `request` makes it "think, then decide"; `request` first makes it decide, then justify. Small models can behave differently. Pick one and say why. |
| `additionalProperties`? | A test requires the model cannot invent fields. |

Allowed keywords (llama.cpp's converter handles these; the test checks): `type, properties,
required, additionalProperties, enum, const, minLength, maxLength, minimum, maximum, items,
minItems, maxItems, description, title, pattern`.

## Step 2: `fallback(x, cfg)`
Called only when the LLM answer is unusable. Returns `{'request': bool, 'why': str}`, never
raises, never waits (no network, no sleep). `x` is the same `RequestInputs` every method sees.

The real design question is **which rule decides when the LLM can't**:
| Option | Upside | Downside | Fits when |
|---|---|---|---|
| Never request | Zero bytes, zero wait; safe under blackout (the most likely reason the LLM call fails on a robot is that the robot is busy or degraded) | Loses the benefit of asking | You want the LLM row to be "LLM or nothing" |
| Your value-of-evidence rule (`value_rule`) | Best decisions in M3 | If fallbacks are frequent, the LLM row silently becomes your rule's row (counted, but readers skim) | You care about mission outcome more than measuring the LLM |
| Fixed threshold | Simple, explainable | Wasteful on degraded links (M3: 101 requests vs 45) | Rarely |

There is no wrong answer; there is an unexplained one. Write your reason in the docstring.

## Tests
`test/test_llm_schema.py` (fail until you fill in the file):
```bash
cd ~/cai_ws/src/cai_rover && python3 -m pytest -q test/test_llm_schema.py
```
Then the whole package, from the workspace root:
```bash
cd ~/cai_ws && colcon build --packages-select cai_rover && colcon test --packages-select cai_rover && colcon test-result --verbose
```

## Then try it on the real model
`docs/lessons/m4-llm-guide.md`, step 3 (`llm_probe.py`) shows the prompt, the raw answer and whether
it passed your schema, for one junction situation.
