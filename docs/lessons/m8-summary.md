# M8 summary

## Built

- A vLLM transport adapter using the rover's existing prompt, schema and validator.
- A serial-GPU benchmark with an identical workload on llama.cpp and vLLM.
- Evaluator-only replays for both junction actions, using a reward with mission outcomes,
  elapsed time and simulated communication costs.
- A QLoRA DPO entry point and a held-out results runner with rule, base and adapted policy rows.
- [ADR-0012](../decisions/0012-m8-serving-benchmark.md),
  [ADR-0013](../decisions/0013-m8-counterfactual-dpo.md), and the [laptop guide](m8-guide.md).

## Verified

- **Simulated, synthetic fixture:** 300 matched training cases on seeds 0–99 yielded 292
  preference pairs (22 favor requesting, 270 favor proceeding, 8 ties excluded).
- The retained pairs contain 190 distinct prompts. Four prompt groups contain both preference
  directions. The observed imbalance and conflicts are part of the training data.

- Four CPU tests passed, covering replay pairing, training split, decision scoring and schema transport.
- Existing fixture aggregates matched the supplied source across 15 comparison seeds and both variants.
- An end-to-end fake HTTP server exercised both sequential engine launches, the serving agreement
  table, all 18 evaluation rows, and the completed-evaluation guard. No hardware measurements
  were taken during that smoke test.

## Laptop results

- **Measured serving:** llama.cpp delivered 4.723 valid requests/s at concurrency four versus
  0.386 for vLLM in eager mode. Both servers agreed on all 60 actions at each concurrency.
- **Measured training:** one QLoRA epoch, 37 optimizer updates, 302.62 seconds of trainer
  runtime and 6,246 MiB peak sampled device memory.
- **Simulated held-out missions:** the base requested on 300/300 missions and the adapter
  requested on 0/300, with zero fallbacks for either arm. The adapter matched the no-request
  rule, tying it for best reward on degraded and blackout links. The always-request rule
  and the base tied for best reward on good links. [Full results](../results/m8-vllm-dpo.md).

## Not verified

- Final laptop ROS package test run after M8, remote CI, PR merge and tag.
- Performance with additional serving configurations or on different hardware.
- Outcomes outside the synthetic fixture, scripted-motion scenario and fixed seed split.

## Open items

- Run the final package checks and open the M8 PR. Merge after required checks pass, then tag.
- A future experiment can add more varied request-beneficial training cases and evaluate on
  fresh seeds. Keep this run as the initial reference.

## How it works in five lines

1. Both servers receive the same pre-junction decision prompts and produce validated JSON actions.
2. The benchmark starts only one GPU server at a time and records latency, throughput, VRAM and agreement.
3. The simulator replays request and proceed from each training state and compares their reward.
4. QLoRA DPO learns the preferred action from training seeds, with elapsed time and bytes in the reward.
5. The evaluator compares the frozen adapter, its untuned base and rule policies on the held-out seeds.

## CV wording

- Benchmarked llama.cpp and vLLM on identical rover decision prompts on a laptop GPU.
  In the tested configuration, llama.cpp sustained 12.2× the valid request throughput at
  concurrency four, with identical request decisions.
- Built counterfactual preference replay and trained a QLoRA DPO adapter on an 8 GB GPU.
  Evaluated it on 300 held-out simulated missions and documented where it matched the
  simple baseline and where the always-request policy scored higher.
