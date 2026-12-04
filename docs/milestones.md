# Milestones

Each milestone has a **definition of done** agreed before coding, the skills it builds, and one piece
you implement yourself. A milestone is closed by a pull request that passes CI and links its evidence
(test output, screenshot, video, or results table).

---

## M0 – Environment and skeleton (Day 0)

**Learn:** ROS 2 nodes, topics, services, actions, parameters, launch, colcon workspaces.

**Done when:**
- [x] `scripts/check_env.sh` passes every check.
- [x] `ros2 run demo_nodes_cpp talker` / `ros2 run demo_nodes_py listener` exchange messages.
- [x] `ros2 launch nav2_bringup tb4_simulation_launch.py headless:=False` opens Gazebo and RViz, and
      the rover drives to a goal you set in RViz.
- [x] `colcon build` and `colcon test` pass for `cai_interfaces` and `cai_link_relay`.
- [x] A `RouteReport` published by hand on `/drone/route_report` appears on `/rover/route_report`
      through the relay (pass-through mode).
- [x] Repository pushed to GitHub and CI is green.

**You implement:** a small Python package `cai_sandbox` (not shipped) with a node that publishes one
`RouteReport` per second with an increasing sequence number.

---

## M1 – Facility world, rover, drone camera (Day 1)

**Learn:** SDF worlds and models, camera sensors, `ros_gz_bridge`, simulation time, launch files with
arguments, ground truth vs. observation.

**Done when:**
- [ ] `ros2 launch cai_bringup facility.launch.py seed:=7` builds the same world every time for seed 7.
- [ ] `ground_truth.json` is written per run and is not readable by robot nodes.
- [ ] The rover reaches P via route A or route B on command.
- [ ] The drone camera moves along its path and images appear on a ROS 2 topic and in RViz.

**You implement:** the seeded debris-placement function.

---

## M2 – Interfaces, link relay, evidence store (Day 2)

**Learn:** custom messages, QoS (reliability, durability, history), namespaces, TF frames,
C++ ROS 2 (`rclcpp`), gtest, pytest.

**Done when:**
- [ ] ADR-0004 (message identity, time, frames) is accepted.
- [ ] `FaultModel` passes all tests, including the ones currently marked `DISABLED_`.
- [ ] The rover evidence store ignores duplicates, keeps newer evidence over older, and expires stale
      evidence. Each rule has a test.
- [ ] Fault tests pass for: delayed, duplicated, out-of-order, missing, blackout.

**You implement:** the rule "an older reply must never overwrite newer evidence", with its test.

---

## M3 – Decisions, baselines, trace, evaluator (Day 3)

**Learn:** experiment design, held-out seeds, fair budgets, rosbag2.

**Done when:**
- [ ] The rover decision node supports all four actions.
- [ ] Baselines 1 to 4 from [mission.md](mission.md) run behind one interface.
- [ ] Each run writes a trace (rosbag2 + JSON decision log) and an operator report.
- [ ] `scripts/run_experiment` runs every method over the same held-out seeds and three link
      conditions and writes one results table.

**You implement:** the value-of-evidence rule.

---

## M4 – LLM decision arm and operator agent, lite versions (Day 4)

**Why here:** both reuse M3's evaluator and traces. They cover the LLM and agent skills the TII role
asks for, which PPO (already on the CV) does not.

**Learn:** serving a local LLM (vLLM or llama.cpp), structured JSON output, tool calling, LangGraph,
grounding answers in evidence.

**Done when:**
- [ ] A prompted local LLM makes the "request evidence or not" decision from the same inputs the
      rule baselines get, returns schema-valid JSON, and appears as one row in the M3 results table.
- [ ] Invalid or late LLM outputs fall back to a documented safe action, and are counted.
- [ ] An operator agent answers questions such as "why was route_b left unresolved?" using only the
      trace, citing report and decision IDs. 10 test questions with known answers are checked.
- [ ] One failure replay is recorded and explained.
- [ ] README has the results, a 2-minute demo video, and the decision log.

**You implement:** the JSON schema for the LLM decision, and the fallback rule.

**Fallback:** if M3 slips, Day 4 finishes M3 and the evaluation; M4 moves to the next day.

---

## Required milestones after Day 4 (in order)

These are part of the project, not optional. Each depends on an earlier milestone's output.

| ID | Milestone | Depends on | Skills | Target |
|---|---|---|---|---|
| M5 | VLM observer replaces the synthetic fixture: Gazebo renders, LoRA fine-tune, calibration vs. ground truth, transfer check on RescueNet | M1 renders | VLM, LoRA, quantization, evaluation | Week 2 |
| M6 | Full LLM decision arm: distil the prompted LLM into a small model, then DPO using mission outcomes as preferences; PPO arm on a fast simulator for comparison | M3 benchmark, M4 | LLM, distillation, DPO, PPO | Week 3 |
| M7 | Full operator agent: vector memory over many missions (FAISS/Redis), served on vLLM, evaluated for citation accuracy | M4 agent | LangGraph, vector DBs, vLLM | Week 3 to 4 |

## Later extensions

| ID | Extension | Skills |
|---|---|---|
| M8 | PX4 SITL drone replaces the scripted camera | PX4, uXRCE-DDS, offboard control |
| M9 | Rover stack on Jetson Orin Nano, measured latency and power | Edge deployment, TensorRT |
| M10 | Second rover: task allocation | Multi-robot coordination |
