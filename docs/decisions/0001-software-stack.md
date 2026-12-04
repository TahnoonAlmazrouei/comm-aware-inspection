# 0001. Software stack

- Status: Accepted
- Date: 2026-12-03

## Context
Every component must run together on one laptop (native Ubuntu 24.04, RTX 5060 8 GB, 16 GB RAM) and
later partly on a Jetson Orin Nano. Version mismatches between ROS 2, Gazebo and Nav2 are the most
common cause of lost days in robotics projects, so the stack is pinned once.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| ROS 2 Jazzy + Gazebo Harmonic + Nav2 (Jazzy) | Free | Binary packages on Ubuntu 24.04 | Few; this is the paired release set | Default for new projects on 24.04 |
| ROS 2 Humble + Gazebo Fortress | Free | Needs Ubuntu 22.04 | Older APIs; would need Docker on 24.04 | Existing Humble codebases |
| Isaac Sim | Free, heavy | High; large GPU memory | 8 GB VRAM is tight | Photorealistic perception research |

## Decision
Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic (via `ros-jazzy-ros-gz`), Nav2 Jazzy, TurtleBot 4 model
from `nav2_minimal_tb4_sim` (pulled in by `nav2_bringup`).

## Consequences
- Same ROS 2 distribution as the Jetson (JetPack 7.2.x, Ubuntu 24.04), so nodes can move to it later.
- `nav2_minimal_tb4_sim` strips the TurtleBot 4 simulation to what Nav2 needs, so there is less to debug.
- We give up the full TurtleBot 4 simulator UI and Create 3 extras; we do not need them.

## Revisit if
A required package has no Jazzy release, or Gazebo camera rendering cannot hold real-time factor
≥ 0.5 with two cameras on this GPU.
