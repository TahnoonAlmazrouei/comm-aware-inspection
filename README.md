# Communication-Aware Multi-Robot Infrastructure Inspection

A drone and a ground rover inspect service roads at a fictional facility after a storm. The drone
surveys fast but its views can be ambiguous; the rover confirms up close but has limited time; the
radio link between them can be slow, lossy or down. The operator needs an evidence-backed report:
each road **confirmed clear**, **confirmed blocked**, or **unresolved**.

**Research question.** At the same mission time and communication budget, does requesting evidence
based on the rover's next decision improve how many road conditions the team correctly confirms?

> **Status: M8 experiments complete.** ROS 2 Jazzy,
> Gazebo Harmonic, a C++ link relay, Python decision logic, local LLM/VLM inference, and
> LangGraph operator agents with tools and FAISS memory. Results distinguish the synthetic
> fixture from the calibrated VLM observer. Robot motion is scripted; **simulation only**
> (see [Limits](#limits)). Plan: [docs/milestones.md](docs/milestones.md).

## What is built

| Package | What it does | Language | Tests |
|---|---|---|---|
| `cai_interfaces` | `RouteReport`, `EvidenceRequest`, `EvidenceReply`; request/reply as paired topics with correlation IDs | ROS 2 msg | — |
| `cai_link_relay` | Link emulator node: delay, jitter, drop, duplicate, bandwidth, blackouts, seeded, on sim time. Pure `FaultModel` class + generic serialized relay | **C++** | gtest + launch end-to-end |
| `cai_bringup` | Gazebo world with seeded debris, drone camera on a scripted path, scripted rover with a lidar stop | Python, SDF | pytest |
| `cai_rover` | Evidence store (duplicates, newer wins, expiry); decision at junction J; value-of-evidence rule; LLM arm | Python | pytest |
| `cai_eval` | Fast loop (same decision code, no rendering), scoring against ground truth, results tables, Gazebo demo launch | Python | pytest |
| `cai_operator` | Operator agents over finished traces (never ground truth): report writer (M5) and a LangGraph investigator that plans tool calls, searches a FAISS memory of past missions and answers with cited evidence (M6); one rule-based checker guards every answer | Python, LangGraph, FAISS | pytest |

Robots never read ground truth (a test enforces it). Every run writes a JSON trace of what each robot
knew, chose, and why.

### Decision methods
Only "request evidence at J or not" differs; route choice, scoring and everything else is shared code.

| Method | Rule |
|---|---|
| `compact_only` | never asks |
| `fixed_threshold` | asks if the candidate road has no usable evidence or confidence < 0.8 |
| `value_of_evidence` | asks if P(reply) x (expected loss now - expected loss after a reply) > wait + bytes cost; Bayes update, seconds as the unit |
| `always_request` | always asks (upper bound on bytes) |
| `llm` | TII **Falcon-H1-7B-Instruct** (Q4_K_M, llama.cpp, local GPU) reads the same inputs and answers grammar-constrained JSON `{"reason", "request"}`, validated again by the rover; unusable answers fall back to `fixed_threshold` and are counted. Two prompts: **v1** (plain description) and **v2** (asks for `loss_now` and `ask_cost` estimates first) |

## Results

**Simulated (fast loop, synthetic observations, robot motion scripted).** Link values are assumed
stress settings (ADR-0006). 200 held-out seeds per cell (seeds 100-299), 400 road labels per cell.
Mission scoring "finish the job" (ADR-0007); the original scoring is in the full tables.
"First choice right" counts runs where exactly one road was blocked and the rover drove the clear one first.

| Link | Method | Requests /200 | First choice right /105 | Correct /400 | Request bytes/run | Mission time (s) |
|---|---|---|---|---|---|---|
| good | compact_only | 0 | 93 | 355 | 0 | 74.6 |
| good | fixed_threshold | 78 | 96 | 354 | 98 | 74.7 |
| good | **value_of_evidence** | 81 | 99 | 354 | 101 | 74.3 |
| good | always_request | 200 | 102 | 354 | 250 | 74.2 |
| good | llm v1 | 176 | 100 | 354 | 220 | 74.4 |
| good | llm v2 | 191 | 102 | 355 | 239 | 74.2 |
| degraded | compact_only | 0 | 90 | 352 | 0 | 75.3 |
| degraded | fixed_threshold | 101 | 94 | 352 | 108 | 75.7 |
| degraded | **value_of_evidence** | 45 | 93 | 353 | 52 | 75.1 |
| degraded | always_request | 200 | 96 | 352 | 202 | 76.2 |
| degraded | llm v1 | 63 | 90 | 352 | 59 | 75.8 |
| degraded | llm v2 | 193 | 96 | 352 | 195 | 76.1 |
| blackout | compact_only | 0 | 90 | 351 | 0 | 75.3 |
| blackout | value_of_evidence | 45 (none answered) | 90 | 350 | 0 | 75.9 |
| blackout | llm v1 / v2 | 63 / 193 (none answered) | 90 | 351 / 349 | 0 | 76.2 / 78.1 |

LLM arm, **measured** on an RTX 5060 laptop GPU: 0 fallbacks in 1,200 decisions per prompt; median
latency ~3 s per decision (v1 and v2 ran at the same time on one GPU; single probes took 1.5-2.8 s).
Latency is **not** charged to mission time.

Decision by decision against the value-of-evidence rule, same seeds (`llm_agreement.py`):

| Link | Prompt | Agrees with rule | LLM asks, rule not | Rule asks, LLM not | Decision follows its own `loss_now > ask_cost` |
|---|---|---|---|---|---|
| good | v1 | 79/200 | 108 | 13 | — |
| degraded | v1 | 100/200 | 59 | 41 | — |
| good | v2 | 90/200 | 110 | 0 | 198/200 |
| degraded | v2 | 48/200 | 150 | 2 | 189/200 |

Full tables (both scoring variants, bytes, reached P, per-seed comparisons): [docs/results/](docs/results/).

### What this shows, plainly
1. **Asking improves the rover's first choice; it does not change correct confirmations here.**
   First choice right rises from 93 to 99-102/105 on the good link, but correct labels stay at
   349-355/400 for every method. With two equally long roads, a wrong first choice is cheap to recover.
2. **The value-of-evidence rule is the most economical.** On the degraded link it asks 45 times
   (52 request bytes/run) against 101 for the threshold and 200 for always asking, for most of the gain.
3. **Zero-shot Falcon-H1-7B does not beat the rule.** With v1 it asked 63 times on the degraded link
   and its first choice was no better than never asking (90/105); it agreed with the rule on half the
   decisions, about chance. With v2 its decisions follow its own numbers (189-198 of 200), but its
   estimates say "ask" almost every time, so it behaves like `always_request`. The LLM also needs
   ~2-3 s per decision, as long as the drone's reply itself, where the rule needs microseconds.
4. Under blackout, asking only costs waiting time; methods that ask less lose less.

## Operator agents (M5, M6)

The operator asks about a finished mission in plain words; every answer cites trace events (e*),
tool results (t*) or past missions (m*), and a code checker rejects a citation that does not
exist or a number that is not in what it cites (one repair, then a fallback).

```
router -> supervisor -> trace_analyst (plan <-> 8 trace tools)  -> supervisor
                     -> historian     (plan <-> FAISS memory)   -> supervisor
                     -> writer -> check -> repair -> fallback -> finish
```

- Multi-agent: a supervisor (Falcon-H1-7B) hands the question to specialist agents, each its own
  subgraph with only its tools; every LLM choice is a JSON-schema enum, code runs the tools and
  enforces the guards (3 calls, no repeats, each agent once, rules on LLM error). A single-agent
  mode (one planner over all tools) is kept as a comparison arm.
- `recall`: FAISS (IndexFlatIP, cosine) over 1,200 past missions (seeds 0-99); metadata filter
  for "this link"; eval runs are held-out seeds from 100.
- A `MemorySaver` checkpointer keeps the conversation per run, so follow-up questions work.
- Graph: [docs/m6-graph.md](docs/m6-graph.md). Decision: [ADR-0010](docs/decisions/0010-investigator-agent-tools-memory.md).

**25 questions, keys read off the trace (never ground truth).** Simulated traces (fast loop,
synthetic observations), method `value_of_evidence`.

| Arm | What answers | Key hits | Past-mission questions | Grounded | Median latency |
|---|---|---|---|---|---|
| `m5_analyst` | Falcon, all events in one prompt, no tools | 129/300 (43 %) | 0/48 | 300/300 | 2.3 s |
| `tools_only` (no LLM) | keyword router + the tool's own sentence | 261/300 (87 %) | 48/48 | 300/300 | 0 s |
| **`m6_rules`** | keyword router picks tools, Falcon writes | **278/300 (93 %)** | 45/48 | 300/300 | 2.5 s |
| `m6_agent` | one Falcon agent picks tools and memory | 251/300 (84 %) | 18/48 | 300/300 | 6.0 s |
| `m6_team` | Falcon supervisor + trace analyst + historian + writer | 257/300 (86 %) | 24/48 | 300/300 | 7.2 s |

Held-out seeds 100-103 x 3 links x 25 questions per arm; Falcon-H1-7B Q4_K_M on an RTX 5060,
latency measured. **Plainly:** tools take accuracy from 43 % to 84-93 %, but the best arm is the
simplest LLM one (keyword router + Falcon as writer). Letting Falcon plan, alone or as a team,
costs 7-9 points and 2.5-3x the latency, mostly by skipping or misusing the memory search
(retrieval precision 0.5 vs 0.99). The team beats the single agent by 6 answers. The router and
questions were written together, so 93 % is optimistic for unseen wording. The checker sent
10-12 % of LLM answers to the fallback (invented numbers); no unchecked answer was shown.
Full tables: [docs/results/m6-agent-eval.md](docs/results/m6-agent-eval.md).

## Drone observer: zero-shot VLM (M7, simulation only)

Headless Gazebo renders one top-down view per route and seed, with seeded non-blocking edge
crates. Four survey and two focused observations per route use the synthetic viewing conditions
specified in [ADR-0011](docs/decisions/0011-zero-shot-vlm-observer.md). Qwen3-VL-4B-Instruct
(Q4_K_M language weights and Q8_0 vision projector, served locally with llama.cpp) produces a
one-token answer. Raw P(blocked) is the normalized yes/no token probability; an isotonic map
fitted on seeds 0-99 calibrates it. The fast loop looks up the precomputed answers.

**Measured:** 400 route renders over seeds 0-199; 2,400 unique observations, zero fallbacks,
and 0.246 s median VLM request latency. Final local package checks: 357 tests, zero errors,
failures, or skips. GitHub CI and milestone publication remain pending.

| Held-out seeds 100-199: 1,200 observations | Accuracy | ECE | Brier | NLL |
|---|---:|---:|---:|---:|
| Raw VLM | 53.50% | 0.4579 | 0.4548 | 2.5708 |
| Calibrated VLM (isotonic) | 57.42% | 0.0620 | 0.2257 | 0.6454 |
| Fixture (synthetic reference) | 83.17% | 0.0246 | 0.1203 | 0.3976 |

All 2,400 raw generated answers were `no`. Their probabilities varied, allowing calibration to
change threshold-based predictions, but the measured recognition accuracy remains weak.
Observations from the same seed and route share a scene; they are not independent scenes.

In `finish_the_job`, value_of_evidence matched fixed_threshold's aggregate correct-label and
reached-P counts with 13% fewer requests under good links and 35% fewer under degraded links.
Mean total bytes/run decreased by about 3.4% and 8.7%, respectively. Gains over compact_only
were only 1-2 correct labels out of 200. Outcomes in the `original` variant were neutral or worse
relative to compact_only; blackout requests added delay without a finish_the_job outcome gain.
No statistical significance is claimed. Mission-level label counts are distinct from VLM
classification accuracy, and the fixture is a constructed reference, not measured perception.

Results and limitations: [docs/results/m7-vlm-observer.md](docs/results/m7-vlm-observer.md).
Implementation notes: [docs/lessons/m7-summary.md](docs/lessons/m7-summary.md).

## Decision policies: local serving and DPO (M8)

**Measured on an RTX 5060 Laptop GPU:** on the same Qwen2.5-1.5B-Instruct decision workload,
llama.cpp served 4.723 valid requests/s at concurrency four, versus 0.386 for vLLM 0.10.2 in
eager mode. Both chose the same action on 60/60 cases at each tested concurrency.

**Simulated policy evaluation:** a QLoRA adapter trained on 292 counterfactual preference pairs
from seeds 0–99. On held-out seeds 100–199, the base requested evidence in all 300 missions
and the adapter requested in zero, with zero fallbacks in either arm. The adapter matched
the no-request rule, scoring better than the base on degraded links and blackout, and worse
on good links. It did not beat the best rule in any link setting.

[Benchmark and held-out results](docs/results/m8-vllm-dpo.md) ·
[Implementation and validation](docs/lessons/m8-summary.md)

## Run it

```bash
# build + test (Ubuntu 24.04, ROS 2 Jazzy)
cd ~/cai_ws && source /opt/ros/jazzy/setup.bash
colcon build && colcon test && colcon test-result --verbose
source install/setup.bash

# results table for the rule-based methods (~2 s, no GPU)
ros2 run cai_eval run_experiments.py --seeds 200 --out ~/cai_runs/m3

# with the LLM arm: start llama-server first (docs/lessons/m4-llm-guide.md)
CAI_LLM_PROMPT=m4-v1 ros2 run cai_eval run_experiments.py --seeds 200 --out ~/cai_runs/m4 \
  --methods compact_only fixed_threshold value_of_evidence always_request llm
ros2 run cai_eval llm_agreement.py ~/cai_runs/m4

# operator agents (M6): traces of seeds 0-119, memory from 0-99, eval on 100+
ros2 run cai_eval run_experiments.py --first-seed 0 --seeds 120 --out ~/cai_runs/m6
ros2 run cai_operator operator_memory.py build --traces ~/cai_runs/m6/traces
ros2 run cai_operator operator_agent_eval.py --arms tools_only --per-link 20   # no GPU
ros2 run cai_operator operator_agent_eval.py --per-link 4                      # llama-server running
ros2 run cai_operator operator_ask.py ~/cai_runs/m6/traces/finish_the_job/value_of_evidence/blackout/seed_104.json \
  "Which drone reports never reached the rover?" "Find a past mission on this link like this one."

# one Gazebo mission through the real C++ relays
ros2 launch cai_eval demo.launch.py seed:=14 link:=degraded method:=value_of_evidence
```

## Limits
- Drone observations: the main tables use a **synthetic fixture** (ground truth + noise,
  ADR-0005). The M7 tables use a **zero-shot VLM on Gazebo renders** (ADR-0011): this is
  **simulation only**. Debris and clutter are flat-shaded boxes, the haze/smoke is an image-space
  model driven by the fixture's visibility, and nothing here shows the VLM works on real
  post-storm imagery. Robot motion is scripted; no Nav2 and no flight stack yet.
- One scenario with two equally long roads, which is why confirmations barely move (ADR-0007).
- Link profiles are assumed stress values, not measurements (ADR-0006).
- The fast loop uses a Python port of the C++ fault rules with a different random generator; the two
  are not cross-checked statistically.
- Operator agents: the 25 questions and their keys were written by the builder; keys check that
  the right fact is present, not that the whole answer is right. Memory search uses hashed word
  features (good for templated text, weak on paraphrase).
- One LLM, zero-shot, two prompts. Prompt v2 was written after three hand-made probe cases, never
  after looking at held-out seeds; both rows are reported. LLM answers are cached, so reruns are identical.

## Decisions
Architecture decision records: [docs/decisions/](docs/decisions/README.md): stack, drone model, C++
relay on sim time, message identity, synthetic fixture, link values, scoring, LLM arm, operator
agent, multi-agent investigator with tools and memory, zero-shot VLM observer.

## Roadmap
Done: M5 operator report agent · M6 LangGraph investigator with tools and FAISS memory · M7
zero-shot VLM observer (Qwen3-VL) with calibrated confidence (ADR-0011).
Next: M8 vLLM serving
(benchmark vs llama.cpp) and DPO of the LLM decision arm from counterfactual mission outcomes ·
M9 (optional) rover decision stack on a Jetson Orin Nano with measured latency. Later: VLM
fine-tuning, PPO, Nav2, PX4.
