# M1-lean summary (closed 5 Dec 2026)

## Built
- `cai_bringup`: `facility.launch.py seed:=N route:=none|route_a|route_b`.
- Base world `worlds/facility_base.sdf`: walls, central building, route_a (north) and route_b (south)
  corridors, pads J (0,0) and P (14,0), pillars, drone model with a down-looking camera, rover model
  with a front lidar. Gazebo world frame is the only frame used in M1.
- `debris.py::place_debris(seed)`: private `random.Random(seed)`; each route blocked with p = 0.5;
  one barrier (0.4 x 3.4 x 0.6 m) at x in [3, 11] closes the corridor; floats rounded to 2 decimals.
- `scenario.py`: writes `runs/seed_N/ground_truth.json` (sorted keys, no timestamps) and
  `runs/seed_N/world.sdf` (base world + debris models with collision AND visual).
- Drone: static model teleported along a closed loop over both corridors at 8 m, 1.5 m/s, as a pure
  function of sim time (`drone_path.py`). Camera → `/drone/camera/image` → RViz.
- Rover: static model teleported S → J → corridor → P at 0.5 m/s on sim time. Stops only if its own
  front lidar (`/rover/scan`) sees something < 1 m away inside the corridor, then reports `blocked`.
- Bridge: `/clock`, camera, lidar (Gazebo → ROS), `/world/facility/set_pose` service (ROS → Gazebo).
- Tests (pytest, no ROS): 20, covering seed determinism, global-random isolation, block rate,
  byte-identical ground truth, debris has collision + visual, route geometry, drone path, and
  "robot code never mentions ground truth or the run folder".

## Verified (simulated, Gazebo, on Tahnoon's laptop, seed 7)
- Seed 7: debris across route_a at x = 4.21; route_b clear (entity `debris_route_a_0` in Gazebo).
- `route:=route_b` → `ROUTE_RESULT route=route_b outcome=reached_P t=52.3` (sim s).
- `route:=route_a` → `ROUTE_RESULT route=route_a outcome=blocked x=2.88 y=4.20 t=23.4`.
- Drone camera image visible in RViz (debris, rover and pad J seen from above).
- Both results match `runs/seed_7/ground_truth.json`. Robot motion is scripted.

## Not verified
- `colcon test` on the laptop and CI on the PR (pending at time of writing).
- Ground truth byte-identity was checked by tests, not by diffing two real launches.
- Seeds other than 7 in Gazebo.

## Known limits
- Rover stopped at x = 2.88, about 0.15 m past the 1 m threshold point (x ≈ 2.74): the lidar runs at
  10 Hz and the stop check uses the last scan, so the decision lags the pose by up to ~0.3 s.
- Teleported robots: no dynamics, no collisions with debris. Results must say "robot motion scripted".
- Drone images are not used yet; RouteReports still come from the synthetic fixture (ADR-0005).

## Concepts to remember
- Camera sees `visual`; lidar and physics feel `collision`. Debris needs both.
- `ros_gz_bridge` copies only the topics/services you list; without `/clock`, sim-time nodes never tick.
- Same seed, same bytes: private RNG, fixed draw order, sorted keys, rounded floats, no timestamps.
- Ground truth lives only in the run folder the evaluator reads; robots learn about debris only
  through their sensors.

## Explain-back question (M1)
The rover stops at the debris, but the drone flies straight over it. Which part of the debris model
does each one react to (collision or visual), and why do we put debris into `world.sdf` instead of
telling the rover where it is?

## Handoff (paste into docs/learning-log.md)
- **Built:** cai_bringup: seeded facility world, ground_truth.json per seed, scripted drone camera + scripted rover with lidar stop, 20 pytest tests.
- **Verified:** seed 7 in Gazebo: route_b reached_P t=52.3; route_a blocked x=2.88 (debris at 4.21); drone image in RViz.
- **Not verified:** CI on the M1 PR; other seeds in Gazebo; byte-identity across two real launches.
- **Open:** stop lag ~0.15 m (10 Hz lidar); drone images unused until M7.
- **Next (M2):** un-disable the FaultModel tests and implement FaultModel in C++ (your piece).
