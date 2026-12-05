# M4 summary: LLM arm + README (closed 6 Dec 2026)

## Built
- **LLM contract (Tahnoon)** `cai_rover/llm_schema.py`: JSON Schema `{"reason" <=120 chars, then
  "request" boolean}`, no extra fields; fallback = `fixed_threshold`. 21 requirement tests.
- **LLM arm** `cai_rover/llm_arm.py`: OpenAI-compatible client for llama-server, schema sent as
  `response_format` (grammar-constrained decoding) and validated again with `jsonschema`; answer
  cache keyed by (prompt version, model file, schema); every failure falls back and is labelled
  (`unreachable`, `timeout`, `http_error`, `not_json`, `schema_invalid`). Registered as
  `METHODS['llm']`. Two prompt versions: m4-v1, m4-v2 (`CAI_LLM_PROMPT`).
- `llm_probe.py` (one decision, every step visible), "LLM arm health" table in `run_experiments`,
  `llm_agreement.py` (LLM vs rule per seed, and v2 self-consistency).
- ADR-0008: runtime, model (Falcon-H1-7B-Instruct Q4_K_M via llama.cpp) and fairness rules (LLM
  sees the same inputs as the rule, not the rule's answer and not the link profile name).
- README with results, limits and roadmap.

## Verified
- Thread machine: 136 tests pass (plumbing tested against a fake server); M3 tables unchanged cell
  for cell with the new code.
- Tahnoon's laptop: 181 colcon tests, 0 failures; CUDA 12.8 + llama.cpp built for sm_120;
  Falcon-H1-7B on GPU (5.1 GB VRAM, 40.7 tok/s on a test prompt, measured); schema honoured.
- Full runs, 200 held-out seeds x 3 links x 2 scoring variants, both prompts: 0 fallbacks.
  Results (simulated, fast loop, synthetic observations):
  - good link: first choice right 93 (never ask) / 99 (rule, 81 requests) / 100 (v1, 176) /
    102 (v2, 191) / 102 (always, 200) out of 105.
  - degraded link: rule 93/105 with 45 requests; v1 90/105 with 63 requests (= never asking);
    v2 96/105 with 193 requests (= always asking).
  - correct confirmations 349-355/400 for every method.
  - v1 agrees with the rule on 79/200 (good) and 100/200 (degraded) decisions; v2 decisions
    follow its own loss_now > ask_cost on 198/200 and 189/200, but it estimates "ask" almost always.
  - LLM latency median ~3 s (two runs sharing one GPU); single probes 1.5-2.8 s. Not charged to
    mission time.

## Not verified
- CI on the M4 PR (pending at time of writing).
- Latency of a single run alone on the GPU over all seeds (only 3 probes).
- Whether a different model, a few-shot prompt, or fine-tuning would close the gap (M8).

## Open items
- Charge LLM latency to mission time (second table); ask the LLM while driving to J.
- Prompt cache on for speed (off now for repeatability).
- A `key_factor` field for the M5 operator agent; traces with reasons are M8 training data.

## What I learned
- A JSON Schema is a contract: grammar-constrained decoding makes the shape certain, but not the
  judgement. 0 fallbacks did not mean good decisions.
- Field order matters: reason-first with a short limit spent the budget on boilerplate (v1).
- An LLM can follow its own numbers and still be wrong, because the numbers are wrong (v2).
- Compare decision by decision on the same seeds, not only totals: v1's 63 requests looked
  moderate but changed no outcome.
- A rule that encodes the decision's value is cheap, fast and explainable; an LLM must earn its
  latency.

## Explain-back question (M4)
v2 follows its own numbers in 189 of 200 degraded decisions, yet it asks in 193 of 200 while your
rule asks in 45. Using what you know about value of evidence, name the one quantity v2 most likely
gets wrong, and why that makes it ask almost every time.

## CV bullets (verified results only)
- *For TII:* Designed a value-of-information rule deciding when a ground rover asks a drone for
  evidence under lossy links; in 200 held-out simulated missions it reached most of the first-choice
  gain of always asking (99 vs 102 of 105) with 40 % of the requests, and on a degraded link used
  45 requests vs 101 for a confidence threshold (synthetic observations, scripted motion).
- *For TII:* Integrated TII's Falcon-H1-7B (llama.cpp, 4-bit, local RTX 5060) as a
  grammar-constrained JSON decision arm with counted fallback (0 of 2,400 decisions fell back) and
  showed zero-shot it did not beat the rule: one prompt asked 63 times on a degraded link with no
  gain, a numeric prompt followed its own estimates in 94-99 % of decisions but asked in 95-97 % of them.
- *For ADASI/EDGE:* Built a ROS 2 Jazzy C++ link-emulation relay (delay, jitter, loss,
  duplication, bandwidth limits, blackouts on simulation time) with a gtest-tested fault model,
  used in Gazebo Harmonic drone–rover missions and a 6,000-mission evaluation harness.

## Handoff (paste into docs/learning-log.md)
- **Built:** LLM JSON schema + fallback (mine), LLM arm with cache and counted fallback, Falcon-H1-7B
  served locally, two prompt versions, agreement analysis, README.
- **Verified:** 181 tests 0 failures; 0 fallbacks in 2,400 LLM decisions; full tables for v1 and v2.
- **Result:** zero-shot Falcon does not beat the value-of-evidence rule (v1 wastes requests on the
  degraded link, v2 asks almost always); confirmations unchanged for all methods; LLM ~2-3 s/decision.
- **Next (M5):** operator agent over the traces, citing report and decision IDs.
