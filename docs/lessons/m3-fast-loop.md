# M3: the fast loop and the results table

## What it is, in one picture
```
 cai_eval (the "world": may know the truth)          cai_rover (the "robot": messages only)
 ┌──────────────────────────────────────────┐        ┌───────────────────────────────────┐
 │ debris.py  -> which routes are blocked   │        │ EvidenceStore (M2)                 │
 │ fixture.py -> noisy drone reports        │──link──│ RoverBrain (decision.py)           │
 │ link_model.py -> delay / loss / blackout │        │   method: compact_only |           │
 │ mission.py -> clock, rover driving       │        │   fixed_threshold | value_of_...   │
 │ evaluate.py -> compares labels to truth  │        │   your rule (value_of_evidence.py) │
 └──────────────────────────────────────────┘        └───────────────────────────────────┘
```
Everyday comparison: a flight simulator. Same pilot (the rover brain), fake weather and fake radio,
thousands of flights in seconds. Gazebo is the "real" test flight, done once for the demo.

## Run it
```bash
cd ~/cai_ws
colcon build --packages-select cai_rover cai_eval
source install/setup.bash
ros2 run cai_eval run_experiments.py            # 2 variants x 4 methods x 3 links x 200 seeds
```
**What you should see:** in about 2 seconds, two tables (`finish_the_job` and `original`),
then `Wrote /home/<you>/cai_runs/m3/results.md, results.csv and traces/`. Open one trace:
`less ~/cai_runs/m3/traces/finish_the_job/value_of_evidence/degraded/seed_101.json`. Each line in
`trace` says who knew what, what they chose and why (`why`, `value_s`, `cost_s`).

## Methods (only "request or not" differs; everything else is the same code)
| Method | Asks the drone when |
|---|---|
| compact_only | never |
| fixed_threshold | no usable report, or confidence < 0.8 |
| value_of_evidence | your rule: expected seconds saved > wait + bytes cost |
| always_request | always (upper bound on bytes) |

## Assumptions (all stated, none measured)
| Thing | Value | Where |
|---|---|---|
| Drone loop | 31.2 s; sees route_a at 5 s, route_b at 20.6 s, then every loop | drone_path.py |
| Rover | leaves S at 20 s, at J at 28 s, 0.5 m/s, stops 1 m before debris | rover_path_node.py |
| Survey report | visibility v in [0.2, 1]; uncertain 0.5(1-v); wrong 0.05+0.3(1-v) | fixture.py, ADR-0005 |
| Focused reply | wrong 5 %, confidence ~0.95, 1 s to answer | fixture.py |
| Rover's guess of reply accuracy | 0.9 | decision.py |
| Bytes | report 100, request 90, reply 160; 1 kB "costs" 1 s | decision.py |
| Link | ADR-0006 values; blackout 26-60 s covers the junction | link_model.py |
| Drone confirms a route alone | fresh report, confidence >= 0.9 | decision.py |
| Seeds | 100-299 (0-99 kept for tuning/PPO later) | run_experiments.py |

## Known limits
- The Python link model follows the C++ FaultModel rules but uses a different random generator,
  so the same seed loses different messages than the C++ relay would.
- Routes are equally long, so the right choice is always "the route more likely clear".
- Rover motion is scripted; finish_the_job's drive back from P exists only in the fast loop.

## Gazebo demo run (same rover brain, real C++ relay)
```bash
cd ~/cai_ws
colcon build && source install/setup.bash
ros2 launch cai_eval demo.launch.py seed:=14 link:=degraded method:=value_of_evidence
```
**What you should see:** Gazebo with the facility; the drone camera moves along route_a then
route_b; the rover waits until 20 s sim time, drives to J and stops. In the terminal:
`at J t=28.0: REQUEST (value ... > cost ...)`, then `reply rover_1/1 ... -> answered` (or
`reply timeout` if the relay dropped it), then `drive route_b`. The rover drives the chosen
route; at 106.6 s sim time `FINAL_REPORT ... -> ~/cai_runs/demo/value_of_evidence_degraded_seed14.json`.
Then Ctrl+C and score it:
```bash
ros2 run cai_eval score_demo.py ~/cai_runs/demo/value_of_evidence_degraded_seed14.json 14
```
Seed 14 was picked from the fast loop because the rule asks there and the reply changes the route
(compact_only drives into the blocked route_a). It is an illustration, not a result.
Label: "simulated (Gazebo demo, synthetic observations)". Not in the results table.
Limits: the demo rover stops at debris and does not back out or inspect after P (fast loop does).
