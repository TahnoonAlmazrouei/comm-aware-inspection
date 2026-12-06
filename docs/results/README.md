# Experiment results

[Back to the project README](../../README.md)

The research question is whether requesting evidence when it could change the rover’s next action increases correctly confirmed routes under the same deadline and radio budget. These are simulation experiments. The tables distinguish simulated mission outcomes, synthetic observation inputs, and runtime or resource measurements on the laptop.

## Four-route depot showcase

**Simulated Gazebo pilot, synthetic aerial observations.** The seed-100 good-link comparison used the same 110-second deadline and 1,500-byte cap. The Husky confirmed **Route A clear** in all three arms. The recorded value-of-evidence replay shows the request, reply, drive, and ground verdict.

| Policy | Correct | Wrong | Unresolved | Bytes charged by the ROS relay |
|---|---:|---:|---:|---:|
| Compact only | 1 | 0 | 3 | 800 |
| Fixed threshold | 1 | 0 | 3 | 800 |
| Value of evidence | 1 | 0 | 3 | 1,072 |

Same result on this seed. Value of evidence used **272 more bytes**.

**Simulated fast loop.** Across 180 runs (20 seeds × 3 link profiles × 3 policies), each policy produced **85 correct, 3 wrong, and 152 unresolved** verdicts. Value of evidence used more charged bytes than the other two policies in each link profile. Fast-loop byte counts use assumed packet sizes. The Gazebo pilot charges serialized ROS messages.

**Reported laptop measurement.** Headless Gazebo ran at **1.00× real time** and **9.99 Hz** at **640 × 480** over a **110-second** window. The reported rate meets the 0.9 real-time-factor target. The approved replay shows the pilot scoreboard; the original ROS timing and relay logs are needed to independently reproduce those measurements.

| Link profile | Compact only (mean bytes) | Fixed threshold (mean bytes) | Value of evidence (mean bytes) |
|---|---:|---:|---:|
| Good | 800.0 | 837.5 | 962.5 |
| Degraded | 835.0 | 902.0 | 931.5 |
| Blackout | 835.0 | 857.5 | 871.0 |

[26-second approved replay](../media/depot-showcase.mp4)

## Two-route request policies and local LLM

**Simulated fast loop, synthetic observations.** On the 200-seed comparison, the value-of-evidence rule improved first choices on the good link from 93/105 for compact only to 99/105. Always request reached 102/105. Under degraded links, value of evidence used 45 requests versus 101 for fixed threshold. Correct confirmations remained close across policies.

**Measured inference, simulated outcomes.** Falcon-H1-7B produced zero fallbacks over 2,400 prompted decisions. The two prompt variants ran concurrently and took about three seconds per decision at the median. Their route outcomes failed to beat the rule consistently. One prompt spent many extra requests for similar outcomes, and the other approached always-request behavior.

[Rule-policy results](../lessons/m3-summary.md) · [Falcon prompt v1](m4-llm-v1.md) · [Falcon prompt v2](m4-llm-v2.md) · [Decision agreement](m4-llm-agreement.md)

## Operator reporting and investigation

**Simulated traces with model latency measured on the RTX 5060.** In the report-writing evaluation, 46/60 reports passed the checker on the first attempt, one passed after repair, and 13 used the template fallback. Median latency across the three link profiles ranged from 9.1 to 9.7 seconds. In a separate question-answer evaluation, 149/150 answers passed grounding checks and 35/54 keyed answers contained the required fact.

| Investigator arm | Required facts found | Median latency |
|---|---:|---:|
| Trace in one prompt | 129/300 (43%) | 2.3 s |
| Tools only | 261/300 (87%) | 0 s |
| Keyword router + Falcon writer | 278/300 (93%) | 2.5 s |
| Single LangGraph planner | 251/300 (84%) | 6.0 s |
| LangGraph specialist team | 257/300 (86%) | 7.2 s |

The keyword router and questions were developed together. This benchmark gives limited evidence about paraphrased or unseen operator questions.

[Report checker evaluation](../lessons/m5-summary.md) · [Investigator evaluation](m6-agent-eval.md) · [Operator graph](../m6-graph.md)

## VLM perception and calibration

**Measured inference on simulated images.** Qwen3-VL-4B processed 2,400 observations derived from 400 Gazebo route renders, with 0.246 s median latency and zero fallbacks. The observer used headless Gazebo images with synthetic haze on survey views. Isotonic calibration was fitted on seeds 0–99 and evaluated on seeds 100–199.

| Held-out observer | Accuracy | Expected calibration error |
|---|---:|---:|
| Raw VLM | 53.50% | 0.4579 |
| Calibrated VLM | 57.42% | 0.0620 |
| Synthetic fixture | 83.17% | 0.0246 |

All 2,400 raw generated answers were “no.” Varying token probabilities supported probability-based classification after calibration. The fixture remained stronger on held-out observation accuracy. In the simulated `finish_the_job` comparison with the VLM, value of evidence matched fixed threshold’s correct-label counts and made 13% fewer requests on good links and 35% fewer on degraded links.

![Reliability plot for the synthetic fixture and raw and calibrated VLM on held-out seeds](../media/vlm-reliability.png)

[VLM benchmark and reliability metrics](m7-vlm-observer.md) · [Observer implementation notes](../lessons/m7-summary.md)

## Local serving and DPO

**Measured serving.** On one RTX 5060 Laptop GPU, llama.cpp and vLLM 0.10.2 in eager mode served the same Qwen2.5-1.5B-Instruct FP16 workload in their native formats. At concurrency four, valid throughput was **4.723 vs. 0.386 requests/s** and p95 latency was **0.956 vs. 10.634 s**. Decisions agreed on all 60 workload cases at each tested concurrency. These results describe the tested configurations.

**Measured training and simulated evaluation.** Paired request/proceed replays from seeds 0–99 yielded 292 preferences after excluding eight ties. Of these, 270 favored proceeding and 22 favored requesting. TRL and QLoRA trained the adapter for one epoch in 302.62 s of trainer runtime, at a sampled peak of 6,246 MiB of device memory. Across 300 held-out missions, the untuned model requested on all 300 and the adapter on zero, with zero fallbacks in either arm. The adapter matched compact only and never exceeded the best rule on any link profile.

[Serving and DPO tables](m8-vllm-dpo.md) · [Held-out CSV](m8-held-out.csv) · [Training and evaluation notes](../lessons/m8-summary.md)

## Interpretation and reproduction

- Robot movement is scripted. Link profiles are assumed stress conditions. Real perception and field performance require separate validation.
- The two-route benchmarks, the four-route fast loop, and the matched Gazebo pilot use different experimental settings. Compare policies inside each matched experiment.
- The rover model assumes 0.9 reply accuracy. The M7 observer’s measured accuracy is a different quantity and does not establish that conditional parameter. The reports describe differences without a statistical significance claim.
- Start with the [architecture decisions](../decisions/README.md), [scoring protocol](../decisions/0007-mission-scoring-finish-the-job.md), and [assumed link profiles](../decisions/0006-link-profile-values.md) to reproduce the comparisons.
