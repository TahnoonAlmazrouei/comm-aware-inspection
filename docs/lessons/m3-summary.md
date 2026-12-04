# M3 summary: decisions + results (closed 5 Dec 2026)

## Built
- **Value-of-evidence rule (Python, written by Tahnoon)** `cai_rover/value_of_evidence.py`: belief from
  evidence, best move now, Bayes update after a reply, expected loss after a reply, and the rule
  "request if p_reply x (loss now - loss after) > wait + bytes cost". 31 tests.
- **Rover decision logic** `cai_rover/decision.py` (RoverBrain): one code path, 4 methods that differ
  only in "request or not": compact_only, fixed_threshold (0.8), value_of_evidence, always_request.
  Regret costs for GO/DETOUR derived from road lengths; every step traced with its reason.
- **Fast loop** `cai_eval` (world side): drone fixture (ADR-0005 noise), Python port of the FaultModel
  rules, event-driven mission, scoring, `run_experiments.py` (2 variants x 4 methods x 3 links x 200
  held-out seeds, ~2 s) -> results.md/csv + one JSON trace per run.
- **ADR-0007 accepted:** "finish the job" scoring (after P the rover inspects the other route;
  deadline 106.6 s from road lengths) + "first choice right" metric; the original scoring is still
  reported.
- **Gazebo demo:** `ros2 launch cai_eval demo.launch.py seed:=14 link:=degraded
  method:=value_of_evidence`: rover decision node + drone fixture node through the real C++ relays;
  rover waits at J for the decision; `score_demo.py` compares the trace with the layout.

## Verified
- Measured on Tahnoon's laptop: value_of_evidence 31/31, cai_rover pytest 45/45; colcon test
  cai_rover + cai_eval 121 tests, 0 failures; `run_experiments.py` tables identical, cell for cell,
  to the thread machine's (same seeds -> same results on two machines).
- Gazebo demo, seed 14, degraded, value_of_evidence (simulated, Gazebo demo, synthetic observations):
  request at J (value 5.39 s > cost 2.34 s), reply "route_a blocked" after 1.8 s, drove route_b,
  reached P at 71.1 s; final report route_a blocked (drone), route_b clear (rover), both correct.
  Relay stats: reports 9 sent/9 delivered, 1 request, 1 reply.

## Results (simulated, fast loop, synthetic observations, assumed link values ADR-0006, 200 seeds)
| Link | Method | Correct /400 | First choice right /105 | Requests /200 | Request bytes/run |
|---|---|---|---|---|---|
| good | compact_only | 355 | 93 | 0 | 0 |
| good | fixed_threshold | 354 | 96 | 78 | 98 |
| good | value_of_evidence | 354 | 99 | 81 | 101 |
| good | always_request | 354 | 102 | 200 | 250 |
| degraded | compact_only | 352 | 90 | 0 | 0 |
| degraded | fixed_threshold | 352 | 94 | 101 | 108 |
| degraded | value_of_evidence | 353 | 93 | 45 | 52 |
| degraded | always_request | 352 | 96 | 200 | 202 |
| blackout | all methods | 349-351 | 90 | 0-200 (none answered) | 0 |

Plainly: requesting evidence improves the rover's first choice, and the value-of-evidence rule gets
most of that with fewer requests (on the degraded link, less than half of fixed_threshold's). It does
**not** change correctly confirmed routes in this scenario: a wrong first choice is cheap to recover
from (equal route lengths, debris found early). Under blackout, asking only costs waiting time; the
rule wastes less than fixed_threshold (75.9 s vs 76.7 s mean time to P).

## Not verified
- Demo screen recording (cut: Gazebo rendering too slow on the laptop; logs + trace kept instead).
- Demo rover does not back out at debris or inspect after P (fast loop only).
- Python link model vs C++ relay: same rules, different random generator; not cross-checked statistically.
- Fixture noise numbers and the rover's assumed reply accuracy (0.9) are assumptions.

## Open items
- Unequal route lengths or a costlier detour (M9 map) would test whether confirmations move.
- Learned arms (M4 LLM, M6 PPO) plug in as one more entry in `METHODS` with the same `RequestInputs`.
- Zips keep file times; after unzipping use `colcon build --cmake-force-configure` (or zips stamped now).

## What I learned
- Value of information: ask only if the expected time saved by the answer beats the cost of asking.
- Bayes update: new belief = P(clear and drone says this) / P(drone says this).
- A metric can punish the behaviour you want (credit for driving into blocked roads); fix the
  metric openly, report both versions.
- colcon: a 0.3 s build means nothing was reconfigured; `--cmake-force-configure`.

## Explain-back question (M3)
Asking the drone can never have a negative value (before costs). Why? Use the rover's options
after the reply in one or two sentences.

## Handoff (paste into docs/learning-log.md)
- **Built:** value-of-evidence rule (mine), 4-method decision logic, fast loop + results table, ADR-0007, Gazebo demo.
- **Verified:** 121 tests 0 failures; tables reproduced exactly on my laptop; demo seed 14 both routes correct.
- **Not verified:** demo recording; demo back-out/after-P; Python vs C++ link statistics.
- **Result:** better first choice with requests (93 -> 99/105 good link); confirmations unchanged; rule uses fewest requests on degraded.
- **Next (M4):** local LLM arm decides "request or not" from RequestInputs, schema-valid JSON, counted fallback, one row; README + CV bullets.
