# M8 results: local serving and counterfactual DPO

M8 has two experiments. The serving and training timings below are **measured on the laptop**.
The preference labels and held-out mission outcomes are **simulated**, with synthetic fixture
observations, scripted motion and assumed link conditions. See
[ADR-0012](../decisions/0012-m8-serving-benchmark.md) and
[ADR-0013](../decisions/0013-m8-counterfactual-dpo.md).

## Serving benchmark (measured)

RTX 5060 Laptop GPU, Qwen2.5-1.5B-Instruct at FP16 in the native model format of each engine.
vLLM 0.10.2 ran in eager mode. The engines ran one at a time, with prefix caching disabled and
the same validated JSON response schema. Each engine received the same 60 cases (39 distinct
junction messages) from simulation training seeds 0–19 at each concurrency. Warm-ups were
excluded. Latency includes the client round trip and p95 is nearest rank. The VRAM column is
sampled device usage above idle, including startup and reservation. Results are from one run
per serving configuration.

| Server | Concurrency | Valid responses | p50 (s) | p95 (s) | Valid req/s | Valid output tok/s | Peak above idle (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| llama.cpp | 1 | 60/60 | 0.589 | 0.619 | 1.745 | 61.932 | 3416 |
| llama.cpp | 4 | 60/60 | 0.846 | 0.956 | 4.723 | 167.357 | 3416 |
| vLLM | 1 | 60/60 | 2.944 | 3.013 | 0.339 | 13.186 | 5886 |
| vLLM | 4 | 60/60 | 10.376 | 10.634 | 0.386 | 15.013 | 5886 |

Both engines chose the same request/no-request action on **60/60 cases at each concurrency**.
At concurrency four, llama.cpp produced **12.24×** as many valid requests per second and used
**2,470 MiB less** peak device memory above idle. The comparison reflects these laptop,
model, and server settings. We did not benchmark other vLLM configurations or GPUs.

## Training (measured runtime and memory)

The simulator replayed request and proceed from the same junction state for each of
300 simulated seed/link cases in seeds 0–99. The reward included correct and incorrect labels,
reaching P, mission time, and simulated link bytes. After dropping eight exact ties, 292
examples remained: 270 preferred proceed and 22 preferred request. There were 190 distinct
retained prompts, and four prompt groups had preferences in both directions.

The QLoRA adapter trained for one epoch and 37 optimizer updates on the 8 GB-class laptop GPU.
Measured trainer runtime was **302.62 seconds** and end-to-end runtime was **323.12 seconds**.
Peak sampled GPU device usage was **6,246 MiB**, or **6,038 MiB above idle**. PyTorch peak allocated
memory was **3,184.25 MiB**, a separate allocator metric. Final training loss was **0.442**.

Recorded training versions: PyTorch 2.8.0+cu128, Transformers 4.56.2, TRL 0.23.1,
PEFT 0.17.1, bitsandbytes 0.47.0, datasets 5.0.1. The serving setup pins Transformers
4.56.2 for compatibility with vLLM 0.10.2.

## Held-out mission outcomes (simulated)

The frozen adapter, its untuned base, and four rules were evaluated on seeds 100–199 using
the `finish_the_job` variant and the fixture. Each link/method cell contains 100 missions and
200 route labels. Inference wall time is excluded from simulated mission time. The reward is
in simulated seconds-equivalent; higher is better. Results are descriptive.

| Link | Base requests / 100 | DPO requests / 100 | Base mean reward | DPO mean reward | DPO minus base | Best rule |
|---|---:|---:|---:|---:|---:|---|
| good | 100 | 0 | 20.990 | 19.328 | −1.662 | always_request |
| degraded | 100 | 0 | 14.360 | 17.345 | +2.984 | compact_only |
| blackout | 100 | 0 | 12.815 | 17.154 | +4.339 | compact_only |

Neither arm used a fallback in its 300 policy decisions. Decisions are per mission and
can include cached replies for repeated inputs. The untuned arm matched `always_request`
on all three links. The adapter chose proceed every time and matched `compact_only`.
The skew toward proceed in the training data is consistent with this behavior. This
experiment did not isolate the effect of that skew.

On good links, DPO saved an average of 250 simulated bytes per run, while first-choice
correctness fell from 55/55 to 47/55 in cases with exactly one blocked route and arrivals at
P fell from 81 to 78 per 100 missions. On degraded links, DPO saved 196 simulated bytes per
run and reached P in 76 versus 75 missions. Under blackout, every request failed to receive
a timely reply. DPO kept reported bytes at 437 per run, shortened mean simulated mission time
from 78.1 to 75.2 seconds, and reached P in 76 versus 74 missions. The simulator accounts for
bytes on the link and charges waiting even when a request is dropped.

The adapter changed a policy that always requested into one that never did. It matched
the best rule in the two impaired-link settings and did not beat the best rule in any
setting. The rule baselines remain the practical choice for these results. A larger study
could expand the set of training situations where requesting helps, compare against simpler
decision models, and reserve fresh seeds for another final evaluation.

[Exact held-out CSV](m8-held-out.csv). Full Markdown output follows.

### Mission variant `finish_the_job` (deadline 106.6 s, inspect after P: True)

Results: **simulated (fast loop, synthetic fixture, scripted motion, assumed links)**. Link values are assumed stress settings (ADR-0006). 100 held-out seeds per cell, 200 route labels per cell. "First choice right": runs where exactly one route was blocked and the rover drove the clear one first.

| Link | Method | Correct | Incorrect | Unresolved | Requests (replied in time) | First choice right | Bytes/run (requests) | Mission time (s) | Reached P | Seeds better/same/worse than compact |
|---|---|---|---|---|---|---|---|---|---|---|
| good | compact_only | 178/200 | 1 | 21 | 0 (0) | 47/55 | 700 (0) | 74.7 | 78/100 | — |
| good | fixed_threshold | 177/200 | 1 | 22 | 43 (43) | 49/55 | 808 (108) | 74.4 | 78/100 | 0/99/1 |
| good | value_of_evidence | 178/200 | 1 | 21 | 40 (40) | 52/55 | 800 (100) | 73.6 | 79/100 | 1/98/1 |
| good | always_request | 178/200 | 2 | 20 | 100 (100) | 55/55 | 950 (250) | 73.1 | 81/100 | 2/96/2 |
| good | llm_base | 178/200 | 2 | 20 | 100 (100) | 55/55 | 950 (250) | 73.1 | 81/100 | 2/96/2 |
| good | llm_dpo | 178/200 | 1 | 21 | 0 (0) | 47/55 | 700 (0) | 74.7 | 78/100 | 0/100/0 |
| degraded | compact_only | 176/200 | 1 | 23 | 0 (0) | 46/55 | 619 (0) | 75.2 | 76/100 | — |
| degraded | fixed_threshold | 175/200 | 1 | 24 | 50 (36) | 47/55 | 723 (104) | 75.9 | 75/100 | 0/99/1 |
| degraded | value_of_evidence | 176/200 | 1 | 23 | 22 (17) | 47/55 | 669 (50) | 75.3 | 76/100 | 0/100/0 |
| degraded | always_request | 175/200 | 2 | 23 | 100 (70) | 48/55 | 815 (196) | 76.5 | 75/100 | 0/99/1 |
| degraded | llm_base | 175/200 | 2 | 23 | 100 (70) | 48/55 | 815 (196) | 76.5 | 75/100 | 0/99/1 |
| degraded | llm_dpo | 176/200 | 1 | 23 | 0 (0) | 46/55 | 619 (0) | 75.2 | 76/100 | 0/100/0 |
| blackout | compact_only | 175/200 | 1 | 24 | 0 (0) | 46/55 | 437 (0) | 75.2 | 76/100 | — |
| blackout | fixed_threshold | 173/200 | 1 | 26 | 50 (0) | 46/55 | 437 (0) | 76.7 | 74/100 | 0/98/2 |
| blackout | value_of_evidence | 174/200 | 1 | 25 | 22 (0) | 46/55 | 437 (0) | 75.8 | 75/100 | 0/99/1 |
| blackout | always_request | 173/200 | 1 | 26 | 100 (0) | 46/55 | 437 (0) | 78.1 | 74/100 | 0/98/2 |
| blackout | llm_base | 173/200 | 1 | 26 | 100 (0) | 46/55 | 437 (0) | 78.1 | 74/100 | 0/98/2 |
| blackout | llm_dpo | 175/200 | 1 | 24 | 0 (0) | 46/55 | 437 (0) | 75.2 | 76/100 | 0/100/0 |

#### LLM arms

Both arms use Qwen2.5-1.5B-Instruct, m4-v1 and the same vLLM server. LLM + DPO adds the frozen adapter. Model latency is excluded from simulated mission time. Fixed-threshold fallback counts are shown separately.

| Link | Arm | Calls | Fallbacks |
|---|---|---:|---:|
| good | LLM base | 100 | 0 |
| good | LLM + DPO | 100 | 0 |
| degraded | LLM base | 100 | 0 |
| degraded | LLM + DPO | 100 | 0 |
| blackout | LLM base | 100 | 0 |
| blackout | LLM + DPO | 100 | 0 |

#### Reward on held-out seeds

Reward is simulated in seconds-equivalent. Higher is better. These comparisons are descriptive.

| Link | Best method(s) | Best mean reward | Base mean | DPO mean |
|---|---|---:|---:|---:|
| good | always_request, llm_base | 20.990 | 20.990 | 19.328 |
| degraded | compact_only, llm_dpo | 17.345 | 14.360 | 17.345 |
| blackout | compact_only, llm_dpo | 17.154 | 12.815 | 17.154 |
