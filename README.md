# Communication-Aware Multi-Robot Infrastructure Inspection

A drone and a ground rover inspect service roads at a fictional facility after a storm. The drone
surveys fast but its views can be ambiguous; the rover confirms up close but has limited time; the
radio link between them can be slow, lossy or down. The operator needs an evidence-backed report:
each road **confirmed clear**, **confirmed blocked**, or **unresolved**.

**Research question.** At the same mission time and communication budget, does requesting evidence
based on the rover's next decision improve how many road conditions the team correctly confirms?

> **Status: in progress, M4 of 10 done.** ROS 2 Jazzy, Gazebo Harmonic, a C++ link relay, Python
> decision logic and a local LLM arm. Observations come from a labelled synthetic fixture and robot
> motion is scripted (see [Limits](#limits)). Plan: [docs/milestones.md](docs/milestones.md).

## What is built

| Package | What it does | Language | Tests |
|---|---|---|---|
| `cai_interfaces` | `RouteReport`, `EvidenceRequest`, `EvidenceReply`; request/reply as paired topics with correlation IDs | ROS 2 msg | — |
| `cai_link_relay` | Link emulator node: delay, jitter, drop, duplicate, bandwidth, blackouts, seeded, on sim time. Pure `FaultModel` class + generic serialized relay | **C++** | gtest + launch end-to-end |
| `cai_bringup` | Gazebo world with seeded debris, drone camera on a scripted path, scripted rover with a lidar stop | Python, SDF | pytest |
| `cai_rover` | Evidence store (duplicates, newer wins, expiry); decision at junction J; value-of-evidence rule; LLM arm | Python | pytest |
| `cai_eval` | Fast loop (same decision code, no rendering), scoring against ground truth, results tables, Gazebo demo launch | Python | pytest |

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

# one Gazebo mission through the real C++ relays
ros2 launch cai_eval demo.launch.py seed:=14 link:=degraded method:=value_of_evidence
```

## Limits
- Drone observations come from a **synthetic fixture** (ground truth + noise, ADR-0005), not
  perception. Robot motion is scripted; no Nav2 and no flight stack yet.
- One scenario with two equally long roads, which is why confirmations barely move (ADR-0007).
- Link profiles are assumed stress values, not measurements (ADR-0006).
- The fast loop uses a Python port of the C++ fault rules with a different random generator; the two
  are not cross-checked statistically.
- One LLM, zero-shot, two prompts. Prompt v2 was written after three hand-made probe cases, never
  after looking at held-out seeds; both rows are reported. LLM answers are cached, so reruns are identical.

## Decisions
Architecture decision records: [docs/decisions/](docs/decisions/README.md): stack, drone model, C++
relay on sim time, message identity, synthetic fixture, link values, scoring, LLM arm.

## Roadmap
M5 operator agent over the traces · M6 PPO arm for the same decision · M7 VLM observer replacing the
fixture · M8 distil + DPO of the LLM arm from mission outcomes, vLLM serving · M9 Nav2 rover and
unequal roads · M10 PX4 drone and Jetson deployment.
