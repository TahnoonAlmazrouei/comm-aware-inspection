# 0011. Zero-shot VLM drone observer with calibrated confidence

- Status: Accepted (M7, speed mode: recommended option taken, recorded here)
- Date: 2026-12-06
- Supersedes for results: the observation source of ADR-0005 (the fixture stays as a baseline)

## Context
Until M6 every drone RouteReport came from a synthetic fixture (truth + noise, ADR-0005). The
decision rules (fixed threshold, value of evidence, LLM arm) treat `confidence` as a probability.
M7 replaces the fixture with perception: a vision-language model looks at Gazebo camera frames
and says clear or blocked. Constraints: one day, RTX 5060 8 GB (Falcon-H1 takes ~5 GB, so the VLM
cannot run beside it), no fine-tuning (deferred), held-out evaluation, results labelled.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| **A. Offline: render frames, run the VLM once per frame, look answers up in the fast loop** | ~15 min GPU per 200 seeds | Low | Frames are fixed per seed: no new viewpoints during a mission | Comparing methods fairly on the same drone answers (now) |
| B. Online VLM node in the Gazebo demo | GPU during every run, VLM and Falcon compete for VRAM | Medium | Latency changes timing; runs not repeatable | Demo realism, Jetson latency (M9) |
| C. Small trained CNN classifier | Labels + training | Medium | Wins on this simple world, says nothing about VLMs | A cheap baseline (future work) |

Runtime: llama-server + Qwen3-VL-4B-Instruct GGUF Q4_K_M (~2.5 GB + mmproj), the same
OpenAI-compatible API as the M4 LLM arm. Built fresh (Weed Finder / WhoCat code not reused).

## Decision
Option A.
1. **Frames:** `capture_frames.py` adds two static cameras (the drone's intrinsics, 8 m, looking
   down, yaw 90 deg so the corridor runs along the image) above the middle of each corridor and
   runs headless Gazebo. One clean render per route per seed. Seeded **non-blocking clutter**
   (crates at the corridor edge, separate random stream, same brown as debris) so "clear" is not
   an empty road. Clutter exists only in capture worlds; ground_truth.json is unchanged.
2. **Viewing conditions:** `degrade.py` adds haze, smoke blobs, blur and noise from the SAME
   per-route visibility v the fixture uses, a fresh draw per survey pass (4 passes); focused looks
   have no haze (v = 1, 2 looks). Assumed model, labelled "synthetic haze".
3. **Raw confidence:** one output token at temperature 0; p_raw = P(yes) / (P(yes) + P(no)) from
   top-20 logprobs. No yes/no token = counted fallback = OBS_UNCERTAIN, 0.5.
4. **Calibration:** none / temperature / Platt / isotonic, chosen by 5-fold CV (Brier, folds by
   seed) on **seeds 0-99 only**. Reported on held-out seeds 100-199: accuracy, ECE (top-label,
   10 bins), Brier, NLL, reliability diagram, next to the fixture on the same frames.
5. **Report mapping:** calibrated p -> confidence max(p, 1-p) clipped [0.5, 0.99]; below 0.6 ->
   OBS_UNCERTAIN. The rover's code and config are unchanged (same `reply_accuracy` 0.9 assumption
   for both observers, so the comparison changes only the drone).
6. **Results:** `run_experiments.py --observer vlm` on held-out seeds, labelled "simulated (fast
   loop; drone answers from a zero-shot VLM on Gazebo renders + synthetic haze ...)". Fixture and
   VLM tables are never merged.

## Consequences
- Every method sees identical drone answers, and a full table runs in seconds with no GPU.
- The VLM never sees labels; only the evaluator-side calibration script reads them, on 0-99.
- Sim-only: flat-shaded boxes in Gazebo are far easier than real debris. Nothing here says the
  VLM works on real storm imagery.
- The haze is synthetic; a VLM that is accurate on clean frames is tested mostly on our haze model.

## Revisit if
- The VLM is near 100 % on survey frames (task too easy: harden clutter/haze or add viewpoints).
- A trivial pixel baseline matches the VLM (then report it, and the VLM must earn its cost elsewhere).
- Calibration does not transfer to held-out seeds (ECE held-out >> CV): use more calibration
  seeds or a per-kind map.
- M9 needs on-board latency: then option B on the Jetson.
