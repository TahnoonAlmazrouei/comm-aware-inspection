# Milestones

Each milestone has a **definition of done** agreed before coding, the skills it builds, and one piece
you implement yourself. A milestone is closed by a pull request that passes CI and links its evidence
(test output, screenshot, video, or results table).

---

## M0 – Environment and skeleton (Day 0)

**Learn:** ROS 2 nodes, topics, services, actions, parameters, launch, colcon workspaces.

**Done when:**
- [ ] `scripts/check_env.sh` passes every check.
- [ ] `ros2 run demo_nodes_cpp talker` / `ros2 run demo_nodes_py listener` exchange messages.
- [ ] `ros2 launch nav2_bringup tb4_simulation_launch.py headless:=False` opens Gazebo and RViz, and
      the rover drives to a goal you set in RViz.
- [ ] `colcon build` and `colcon test` pass for `cai_interfaces` and `cai_link_relay`.
- [ ] A `RouteReport` published by hand on `/drone/route_report` appears on `/rover/route_report`
      through the relay (pass-through mode).
- [ ] Repository pushed to GitHub and CI is green.

**You implement:** a small Python package `cai_sandbox` (not shipped) with a node that publishes one
`RouteReport` per second with an increasing sequence number.

---

## 2-day plan (approved 5 Dec 2026; apply to TII Sunday 6 Dec night)

Rover and drone both move on **scripted paths** on sim time (no Nav2 for now). Results say
"robot motion scripted". The thread writes most code and explains it briefly; I write two pieces.
One explain-back question per milestone.

| Block | Milestone | Done when | My piece | Time |
|---|---|---|---|---|
| Sat AM | **M1-lean** world | `facility.launch.py seed:=7` → Gazebo world with seeded debris; `runs/seed_7/ground_truth.json` byte-identical per seed; drone camera images on a ROS 2 topic; scripted rover drives S→J→P along route_a or route_b | — | 4 h |
| Sat PM | **M2** link + evidence | All `FaultModel` tests pass (none DISABLED); relay applies good/degraded/blackout profiles; evidence store ignores duplicates, keeps newer evidence, expires stale; fault tests pass | **FaultModel (C++)** | 4 h |
| Sun AM | **M3** decisions + results | Rover decision node (inspect / request / detour / unresolved); baselines: compact alerts only, fixed threshold, value-of-evidence; JSON trace per run; one command runs methods × 20 seeds × 3 links in the **fast loop** (same decision code, no rendering) → results table; one Gazebo run recorded as the demo | **Value-of-evidence rule** + LLM JSON schema | 4 h |
| Sun PM | **M4** LLM + report | Local LLM (llama.cpp or vLLM) decides "request evidence or not" from the same inputs, schema-valid JSON, counted fallback, one row in the table; README with results, 2-min demo, CV bullets | (schema above) | 4 h |

**If behind, cut in this order:** (1) blackout profile → good + degraded only; (2) Gazebo demo
recording → screenshots; (3) seeds 20 → 10. Never cut: the C++ tests, the results table, the LLM row.

**Result labels:** fast-loop results are "simulated (fast loop, synthetic observations)"; the Gazebo
run is "simulated (Gazebo demo)". Never mix them in one table.

---

## Speed mode (6-7 Dec 2026, before applying)

| ID | Milestone | Status |
|---|---|---|
| M5 | Operator report agent: LangGraph router, reporter + analyst behind a checker, 10 checked questions | done |
| M6 | LangGraph investigator: LLM plans tool calls, FAISS memory of past missions, checkpointer, 25-question eval with baselines (ADR-0010) | done |
| M7 | Zero-shot VLM observer (Qwen3-VL-4B, Gazebo frames + synthetic haze) + confidence calibration replaces the synthetic fixture (ADR-0011) | experiments and local validation complete (simulation only); PR/CI pending; [results](results/m7-vlm-observer.md) |
| M8 | vLLM serving + benchmark vs llama.cpp; DPO on the LLM decision arm from counterfactual outcome pairs, held-out seeds | laptop benchmark, training and held-out evaluation complete; PR/CI pending; [results](results/m8-vllm-dpo.md) |
| M9 | Optional: rover decision stack on the Jetson Orin Nano, measured latency | |

Deferred: VLM fine-tuning, PPO, RescueNet check, Nav2 rover, PX4 drone.
