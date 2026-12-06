# Architecture decision records

One file per decision that affects interfaces, results, or how the system is tested.
An ADR is never edited after it is accepted; if we change our mind, a new ADR **supersedes** it.

| ID | Title | Status |
|---|---|---|
| [0001](0001-software-stack.md) | Software stack | Accepted |
| [0002](0002-drone-as-kinematic-camera.md) | Drone as a scripted moving camera for M0 to M4 | Accepted |
| [0003](0003-link-relay-in-cpp-on-sim-time.md) | Link faults via a C++ relay on simulation time | Accepted |
| [0004](0004-message-identity-time-frames.md) | Message identity, timestamps and frames | Accepted (M2) |
| [0005](0005-synthetic-observation-fixture.md) | Synthetic observation fixture before perception | Accepted |
| [0006](0006-link-profile-values.md) | Link profile values: assumed stress settings | Accepted |
| [0007](0007-mission-scoring-finish-the-job.md) | Mission scoring: finish the job, deadline from road lengths | Accepted (M3) |
| [0008](0008-llm-arm-runtime-and-fairness.md) | LLM arm: local runtime, model, fairness rules | Accepted (M4) |
| [0009](0009-operator-agent-rules-label-llm-explains.md) | Operator agent: rules label, LLM explains, checker guards | Accepted (M5) |
| [0010](0010-investigator-agent-tools-memory.md) | Investigator agents (single and supervisor team): LLM plans tool calls, code executes, FAISS memory | Accepted (M6) |
| [0011](0011-zero-shot-vlm-observer.md) | Zero-shot VLM drone observer (offline frames, synthetic haze), calibration on seeds 0-99 | Accepted (M7) |
| [0012](0012-m8-serving-benchmark.md) | Matched vLLM and llama.cpp decision benchmark | Accepted (M8) |
| [0013](0013-m8-counterfactual-dpo.md) | Counterfactual preference data and held-out split for DPO | Accepted (M8) |

## Template

```markdown
# NNNN. Title

- Status: Proposed | Accepted | Superseded by NNNN
- Date: YYYY-MM-DD

## Context
What problem forces a decision, and which requirements it affects.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |

## Decision
What we chose.

## Consequences
What this makes easier, what it makes harder, what we give up.

## Revisit if
The evidence that would make us change this decision.
```
