# Communication-Aware Multi-Robot Infrastructure Inspection

A drone and a ground rover inspect service roads at a fictional industrial facility after a storm.
The drone surveys quickly but its aerial views can be ambiguous. The rover confirms up close but has
limited time. The link between them can be slow, lossy, or down. The team must tell an operator which
routes to the pump station are **confirmed clear**, **confirmed blocked**, or **still unresolved**,
with the evidence behind each.

**Research question:** at the same mission time and communication budget, does requesting evidence
based on the rover's next decision improve how many route conditions the team correctly confirms?

> Status: **M0 – environment and skeleton.** See [docs/milestones.md](docs/milestones.md).

## Repository layout

```
docs/
  mission.md          Operator problem, first mission, research question, metrics
  milestones.md       Milestones with definition of done (M0 to M4, then extensions)
  setup.md            Day 0: machine setup, with the reason for each step
  decisions/          Architecture decision records (ADRs): what we chose and why
  learning-log.md     Daily log: learned / broke / next
src/
  cai_interfaces/     ROS 2 message definitions (RouteReport, EvidenceRequest, EvidenceReply)
  cai_link_relay/     C++ link emulator: delay, loss, duplication, reordering, blackouts, bandwidth
scripts/
  check_env.sh        Read-only check that the machine matches the pinned stack
```

## Pinned stack

| Component | Version | Decision |
|---|---|---|
| OS | Ubuntu 24.04 (Noble), native | [ADR-0001](docs/decisions/0001-software-stack.md) |
| ROS 2 | Jazzy | ADR-0001 |
| Simulator | Gazebo Harmonic (via `ros-jazzy-ros-gz`) | ADR-0001 |
| Rover | TurtleBot 4 via `nav2_minimal_tb4_sim` + Nav2 | ADR-0001 |
| Drone | Scripted moving camera, no flight stack (PX4 later) | [ADR-0002](docs/decisions/0002-drone-as-kinematic-camera.md) |
| Link | C++ relay node on simulation time | [ADR-0003](docs/decisions/0003-link-relay-in-cpp-on-sim-time.md) |

## Quick start (after Day 0 setup)

```bash
cd ~/cai_ws            # workspace root; this repo is cloned into src/ or is the workspace itself
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install
colcon test && colcon test-result --verbose
source install/setup.bash
ros2 run cai_link_relay link_relay_node --ros-args \
  -p in_topic:=/drone/route_report -p out_topic:=/rover/route_report \
  -p msg_type:=cai_interfaces/msg/RouteReport -p verbose:=true
```

## Evidence discipline

Results in this repository are labelled as one of:
- **Simulated:** produced by a live Gazebo run.
- **Replayed:** produced by replaying a recorded trace.
- **Synthetic fixture:** produced from ground truth plus a noise model, used only to test messaging and decision logic.
- **Measured:** produced on real hardware (e.g. Jetson).

They are never mixed in one table without a label.
