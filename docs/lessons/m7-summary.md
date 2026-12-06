# M7 summary: zero-shot VLM drone observer with calibrated confidence (6 Dec 2026)

## How it works (say this in an interview)
1. Headless Gazebo renders the seeded facility from the drone camera, one top-down view per
   route. Seeded crates at the road edge mean "clear" is not just an empty road.
2. An image filter adds haze and smoke from the same visibility numbers the synthetic fixture
   used, giving 4 survey frames (with haze) and 2 focused frames (without) per route.
3. Qwen3-VL-4B on llama-server answers "is the road blocked? yes/no" in one token. The normalized
   yes/no token probability is raw P(blocked).
4. A calibration map (isotonic, chosen by seed-grouped cross-validation on seeds 0-99) turns raw
   P(yes) into a probability. Below 0.6 confidence, the drone reports "uncertain".
5. The fast loop looks the answers up, so every rover method sees the same drone. Results on
   held-out seeds 100-199 sit next to the fixture, each with its own label.

## Built
- `cai_bringup/capture.py` + `scripts/capture_frames.py`: capture world (debris, clutter, two
  saving cameras), headless Gazebo driver. On the laptop the driver was fixed: it now runs a
  `gz topic -e` subscriber per camera (Gazebo did not save images until the topics were
  subscribed), uses a per-seed `GZ_PARTITION`, logs to a file, allows 10 s for topic discovery,
  and keeps raw images when a run fails.
- `cai_eval`: `degrade.py` (haze model), `vlm_client.py` (one-token yes/no, top-20 logprobs),
  `calibration.py` (none / temperature / Platt / isotonic, ECE, Brier, NLL, CV),
  `vlm_observer.py` (fast-loop observer), scripts `vlm_observe.py` and `vlm_calibrate.py`,
  `run_experiments.py --observer vlm`.
- ADR-0011, `docs/results/m7-vlm-observer.md`, README section and limits, guide.

## Verified
- Laptop: `colcon test` for cai_bringup + cai_eval: 357 tests, 0 failures, 0 errors, 0 skipped.
- 400/400 renders (seeds 0-199), 2,400 answers, 0 fallbacks, no missing or duplicate keys.

## Measured (laptop, RTX 5060, Qwen3-VL-4B Q4_K_M, llama.cpp d80eed8)
- 0.246 s median per frame.
- Held-out 1,200 observations: raw accuracy 53.5 %, ECE 0.458. Calibrated: 57.4 %, ECE 0.062,
  Brier 0.226. Fixture: 83.2 %, ECE 0.025.
- **All 2,400 raw answers were "no".**
- Missions (`finish_the_job`, VLM): value_of_evidence = fixed_threshold on correct labels
  (166/200 good, 164/200 degraded), with 87 vs 100 and 65 vs 100 requests. compact_only had 165
  and 162. Blackout: no finish_the_job outcome gain over compact_only. `original` variant: neutral
  or worse than compact_only. Fixture results were generally stronger, with exceptions.

## Not verified
- CI on GitHub for the M7 branch; the PR is not open yet.
- The calibration fold code on the real data, beyond unit tests.
- Statistical significance of mission differences (1-2 labels out of 200).
- Exact Gazebo discovery time on the laptop (logged in `worlds/seed_<N>.capture.log`, not analysed).

## Future work (not M7 completion requirements)
1. Evaluate a simple pixel baseline on the same split before considering model complexity.
2. Explore model, prompt, or crop changes using calibration/training seeds only, with a new
   evaluation protocol if repeated tuning risks contaminating the held-out set.
3. Investigate the focused-reply reliability assumption using training seeds; overall focused
   accuracy is not automatically the correct replacement for the rover's conditional parameter.
4. Later milestones remain separate from this M7 result.

## What I learned
- Low calibration error and strong classification accuracy are different properties. ECE
  improved substantially, but accuracy remained 57.42%.
- An all-`no` generated-answer set can still contain information in varying token probabilities;
  calibration changed the resulting probability-based decisions.
- These Gazebo cameras required subscribers before saving frames on the tested installation.
- In this experiment, weak perception and assumed reply reliability limit the interpretation
  of request-policy results. Do not claim a universal policy improvement.

## CV bullets (verified)
- *For TII:* Built a simulation-only VLM perception pipeline: headless Gazebo renders, Qwen3-VL-4B
  served with llama.cpp on CUDA (246 ms median per frame), and 2,400 zero-fallback answers over
  400 route views. Fitted calibration on seeds 0-99 and reduced held-out ECE from 0.458 to 0.062;
  documented calibrated accuracy of 57.42% and all-`no` raw generated answers.
- *For TII:* Plugged the calibrated observer into a communication-aware rover experiment
  (100 held-out seeds x 3 link profiles). Value-of-evidence matched a fixed threshold with 13-35 %
  fewer evidence requests in finish_the_job under good/degraded links. I documented that gains over the no-request baseline were 1-2 labels
  in 200, and that weak perception, not the request policy, limited the outcome.
- *For ADASI/EDGE:* Made headless Gazebo Harmonic camera capture reliable: per-camera topic
  subscribers, an isolated `GZ_PARTITION` per seed, and logged discovery with subprocess tests.

## Learning-log entry (optional to copy)
- **Built:** M7 zero-shot VLM observer: Gazebo capture, haze model, Qwen3-VL client, calibration,
  fast-loop observer, `--observer vlm`; ADR-0011; results doc.
- **Verified:** 357 tests on the laptop; 400 renders; 2,400 answers, 0 fallbacks.
- **Measured:** 0.246 s/frame; held-out accuracy 53.5 % raw to 57.4 % calibrated, ECE 0.458 to
  0.062; all raw answers "no"; VoE = threshold with 13-35 % fewer requests.
- **Broke:** headless capture saved no PNGs until each camera topic had a subscriber.
- **Closeout:** local validation complete; commit, push, PR and GitHub CI pending.
