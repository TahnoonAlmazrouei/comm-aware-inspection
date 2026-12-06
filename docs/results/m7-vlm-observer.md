# M7 results: zero-shot VLM drone observer with calibrated confidence

**Simulation only.** Gazebo renders + synthetic haze, offline VLM answers looked up in the fast
loop, robot motion scripted, link values assumed (ADR-0006). Design: ADR-0011. Measured on
Tahnoon's laptop, 6 Dec 2026. Nothing here is evidence about real storm imagery, real robots or
real radios.

## Setup (measured)
| Item | Value |
|---|---|
| Machine | Ubuntu 24.04, ROS 2 Jazzy, Gazebo Sim 8.15.0, RTX 5060 Laptop GPU (8 GB) |
| Model | `Qwen/Qwen3-VL-4B-Instruct-GGUF`: `Qwen3VL-4B-Instruct-Q4_K_M.gguf` + `mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf` |
| Runtime | llama.cpp `llama-server`, commit d80eed8 (build 13025), CUDA |
| Frames | 400/400 route renders, seeds 0-199, headless Gazebo |
| Answers | 2,400 (per route per seed: 4 survey frames with haze, 2 focused frames without), 0 fallbacks |
| Median VLM request latency | 0.246 s per frame |
| Calibration | Metadata records training seeds 0-99; isotonic selected by CV Brier (none 0.544, temperature 0.252, Platt 0.549, isotonic 0.222). ADR-0011 specifies seed-grouped five-fold CV; the fold implementation was not separately audited here. |
| Evaluation | Held-out seeds 100-199 |

## Observer quality, held-out seeds 100-199
Frames from one seed and route share a scene, so 1,200 answers are not 1,200 independent scenes.
Lower ECE, Brier and NLL are better. "Uncertain": calibrated confidence < 0.6, sent to the rover
as OBS_UNCERTAIN. "Sure accuracy": accuracy of the remaining clear/blocked reports.

| Observation set | Observer | N | Accuracy | ECE | Brier | NLL | Sure accuracy | Uncertain |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| survey+focused | VLM raw | 1200 | 53.50 % | 0.458 | 0.455 | 2.571 | 53.50 % | 0.0 % |
| survey+focused | VLM calibrated | 1200 | 57.42 % | 0.062 | 0.226 | 0.645 | 74.09 % | 54.3 % |
| survey+focused | fixture (synthetic) | 1200 | 83.17 % | 0.025 | 0.120 | 0.398 | 88.61 % | 13.7 % |
| survey | VLM raw | 800 | 53.50 % | 0.458 | 0.455 | 2.556 | 53.50 % | 0.0 % |
| survey | VLM calibrated | 800 | 57.63 % | 0.069 | 0.222 | 0.641 | 76.23 % | 54.2 % |
| survey | fixture (synthetic) | 800 | 77.25 % | 0.037 | 0.156 | 0.487 | 84.59 % | 20.5 % |
| focused | VLM raw | 400 | 53.50 % | 0.458 | 0.455 | 2.601 | 53.50 % | 0.0 % |
| focused | VLM calibrated | 400 | 57.00 % | 0.078 | 0.233 | 0.653 | 69.78 % | 54.5 % |
| focused | fixture (synthetic) | 400 | 95.00 % | 0.044 | 0.049 | 0.219 | 95.00 % | 0.0 % |

**What this shows, plainly**
- **Raw generated answers did not distinguish blocked from clear routes.** Every one of the 2,400 generated
  answers was "no". Raw accuracy (53.5 %) is the share of clear routes in the held-out set.
- **Calibration improved the confidence estimates, while accuracy remained weak.** ECE fell from 0.458 to 0.062 and
  Brier from 0.455 to 0.226. P(yes) still varied (0.000001 to 0.27), and the isotonic map turned
  that ranking into usable probabilities. Accuracy rose only to 57.4 %. More than half of the
  reports became "uncertain", and the rest were right 74 % of the time.
- **Focused looks did not improve measured accuracy** (57.0% versus 57.6% on survey
  observations). These aggregate results do not isolate the cause of the recognition errors.
- The fixture is a constructed reference (truth + noise), not a competing perception system.

## Mission results, held-out seeds 100-199
These are mission-level counts, not image accuracy. 100 seeds per cell, 200 route labels,
55 runs with exactly one blocked route ("first choice right"). The two variants have different
deadlines and inspection rules, so they are compared separately. No significance test was run.

### `finish_the_job` (deadline 106.6 s, inspect after P)

| Link | Method | VLM: correct | VLM: unresolved | VLM: requests (in time) | VLM: bytes/run | VLM: reached P | Fixture: correct | Fixture: requests | Fixture: reached P |
|---|---|---|---|---|---|---|---|---|---|
| good | compact_only | 165/200 | 34 | 0 (0) | 700 | 72 | 178/200 | 0 | 78 |
| good | fixed_threshold | 166/200 | 33 | 100 (100) | 950 | 73 | 177/200 | 43 | 78 |
| good | value_of_evidence | 166/200 | 33 | 87 (87) | 918 | 73 | 178/200 | 40 | 79 |
| good | always_request | 166/200 | 33 | 100 (100) | 950 | 73 | 178/200 | 100 | 81 |
| degraded | compact_only | 162/200 | 37 | 0 (0) | 619 | 69 | 176/200 | 0 | 76 |
| degraded | fixed_threshold | 164/200 | 35 | 100 (70) | 815 | 71 | 175/200 | 50 | 75 |
| degraded | value_of_evidence | 164/200 | 35 | 65 (44) | 744 | 71 | 176/200 | 22 | 76 |
| degraded | always_request | 164/200 | 35 | 100 (70) | 815 | 71 | 175/200 | 100 | 75 |
| blackout | compact_only | 162/200 | 37 | 0 (0) | 437 | 69 | 175/200 | 0 | 76 |
| blackout | fixed_threshold | 162/200 | 37 | 100 (0) | 437 | 69 | 173/200 | 50 | 74 |
| blackout | value_of_evidence | 162/200 | 37 | 65 (0) | 437 | 69 | 174/200 | 22 | 75 |
| blackout | always_request | 162/200 | 37 | 100 (0) | 437 | 69 | 173/200 | 100 | 74 |

Incorrect confirmations: 1 in every VLM cell. Fixture: 1, or 2 for always_request on good and
degraded links.

### `original` (deadline 120 s, stop at P)

| Link | Method | VLM: correct | VLM: requests | VLM: reached P | Fixture: correct | Fixture: requests | Fixture: reached P |
|---|---|---|---|---|---|---|---|
| good | compact_only | 141/200 | 0 | 81 | 144/200 | 0 | 81 |
| good | fixed_threshold | 138/200 | 100 | 80 | 142/200 | 43 | 81 |
| good | value_of_evidence | 138/200 | 87 | 80 | 139/200 | 40 | 81 |
| good | always_request | 138/200 | 100 | 80 | 137/200 | 100 | 81 |
| degraded | compact_only | 143/200 | 0 | 81 | 144/200 | 0 | 81 |
| degraded | fixed_threshold | 140/200 | 100 | 80 | 143/200 | 50 | 81 |
| degraded | value_of_evidence | 141/200 | 65 | 81 | 143/200 | 22 | 81 |
| degraded | always_request | 140/200 | 100 | 80 | 143/200 | 100 | 81 |
| blackout | compact_only | 143/200 | 0 | 81 | 144/200 | 0 | 81 |
| blackout | fixed_threshold | 141/200 | 100 | 79 | 144/200 | 50 | 81 |
| blackout | value_of_evidence | 142/200 | 65 | 80 | 144/200 | 22 | 81 |
| blackout | always_request | 141/200 | 100 | 79 | 144/200 | 100 | 81 |

The full tables, with first-choice-right, mission time and seed-level comparisons, are in
`~/cai_runs/m7/table/results.md` (VLM) and `~/cai_runs/m7/table_fixture/results.md` (fixture).

**What this shows, plainly**
- With the VLM observer, **value_of_evidence matched fixed_threshold** on correct labels and
  reaching P in `finish_the_job`, with 13 % fewer requests on good links (87 vs 100) and 35 % fewer
  on degraded links (65 vs 100). Total bytes per run fell less: 950 to 918 (about 3.4 %) and
  815 to 744 (about 8.7 %).
- **Gains over compact_only are small:** 165 to 166 correct labels and 72 to 73 runs reaching P on
  good links; 162 to 164 and 69 to 71 on degraded links.
- **Blackout:** no reply arrives, so asking only adds waiting time (mission time 78.9 s up to
  80.6-81.6 s) and changes no outcome.
- **`original` variant: asking is neutral or slightly worse.** On good links value_of_evidence
  gets 138 correct and 80 runs reaching P, against compact_only's 141 and 81.
- **The fixture generally achieved more correct labels**, with exceptions. For example,
  finish_the_job/good/value_of_evidence scored 166 versus 178 correct labels, whereas
  original/good/always_request scored 138 versus 137. The fixture is a constructed reference.
- The rover retains the assumed `reply_accuracy = 0.9` for a focused reply. Overall measured
  VLM focused accuracy is 57%, which does not validate that assumption or directly estimate
  the conditional reliability parameter. This is a limitation; the parameter was not retuned
  after inspecting held-out results.

## Limits
Static, flat-shaded box scenes; synthetic haze and smoke added after rendering; one view per
route; offline lookups (no VLM in the loop timing); scripted motion; assumed link profiles;
one model and one prompt (`v1`), zero-shot; probabilities from the top-20 logprobs of one output
token. The calibration fold code was covered by unit tests but not audited separately on the real
data.

## Reproduce
`docs/lessons/m7-guide.md`, steps 2-5. Artifacts on the laptop: `~/cai_runs/m7/`
(`frames/`, `worlds/`, `vlm_obs.jsonl`, `vlm_table.json`, `calibration_summary.json`,
`reliability.png`, `table/`, `table_fixture/`).

## Validation and publication status
Final local build and package tests passed: 357 tests, zero errors, failures, or skips.
The experiment is complete; GitHub CI, PR review, merge, and tagging are not yet confirmed.
