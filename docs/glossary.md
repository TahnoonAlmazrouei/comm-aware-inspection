# Glossary

Plain-language meanings, with an everyday comparison. Add a line every time you meet a new term.

## ROS 2 basics

| Term | Meaning | Like… |
|---|---|---|
| **ROS 2** | Software toolkit that lets many small robot programs talk to each other | A messaging app for robot programs |
| **Node** | One small program with one job (e.g. read the camera, plan a path) | One person in a team |
| **Topic** | A named channel where nodes post messages, e.g. `/scan`, `/camera/image` | A group chat |
| **Message** | One piece of data sent on a topic, with a fixed format (e.g. `RouteReport`) | A filled-in form |
| **Publisher / subscriber** | A node that posts to a topic / a node that listens to it | Speaker / listener in the group chat |
| **Service** | One request, one answer, then done | Asking a question and waiting for the reply |
| **Action** | A long job with progress updates and a final result, e.g. "drive to P" | Ordering a delivery and tracking it |
| **Parameter** | A setting a node reads at start, e.g. `drop_prob: 0.15` | A setting in an app's preferences |
| **Launch file** | A Python file that starts many nodes with their settings in one command | A "start everything" button |
| **Package** | A folder of related code with a `package.xml` (e.g. `cai_link_relay`) | One app in an app store |
| **Workspace** | The folder holding your packages (`~/cai_ws`) with `src/`, `build/`, `install/` | Your project folder |
| **colcon build** | Compiles every package in the workspace | Pressing "Build" in an IDE |
| **source install/setup.bash** | Tells this terminal where your built packages are. Needed in every new terminal | Logging the terminal into your project |
| **Namespace** | A prefix that keeps names apart, e.g. `/drone/…` vs `/rover/…` | Folders that stop two files having the same name |
| **QoS** | Delivery rules for a topic: must every message arrive (reliable) or is the latest enough (best effort)? | Registered mail vs. a postcard |
| **rosbag** | A recording of topic messages that can be played back later | A video recording of the group chat |

## Space and time

| Term | Meaning | Like… |
|---|---|---|
| **Frame** | A coordinate system: where (0, 0) is and which way x points | A map's origin and north arrow |
| **TF** | The ROS system that tracks how all frames relate, live | GPS that knows where every part of the robot is |
| **`map` frame** | Fixed coordinates of the facility | Street addresses |
| **`odom` frame** | Where the robot thinks it is from wheel counting; drifts over time | Counting your steps with your eyes closed |
| **`base_link`** | The robot's own body frame | "Here, where I'm standing" |
| **Pose** | Position plus heading (x, y, yaw) | "At the gate, facing north" |
| **Sim time / `/clock`** | Time published by Gazebo; pauses when the simulation pauses | A game clock, not the wall clock |
| **`use_sim_time`** | Setting that makes a node use sim time instead of the computer clock | Switching your watch to game time |

## Simulation and navigation

| Term | Meaning | Like… |
|---|---|---|
| **Gazebo** | 3D physics simulator: robots, sensors, worlds | A video-game engine for robots |
| **World (`.sdf`)** | File describing the scene: ground, walls, objects, lights | A game level |
| **Model** | One object in the world (rover, wall, debris box) | A game character or prop |
| **SDF / URDF** | File formats that describe worlds and robots (shapes, joints, sensors) | Blueprints |
| **Plugin** | Code inside Gazebo that adds behaviour (a sensor, motion) | A game mod |
| **ros_gz_bridge** | Copies messages between Gazebo and ROS 2 | A translator between two languages |
| **RViz** | Viewer for what the robot sees and thinks (map, laser, path, camera) | The robot's dashboard |
| **Lidar** | Laser scanner measuring distance all around the robot (`/scan`) | A bat's echolocation |
| **Nav2** | The navigation stack: localise, plan a path, drive it, avoid obstacles | A car's GPS navigation plus driver |
| **AMCL** | Nav2's "where am I?" part; matches the laser scan to the map | Recognising where you are by looking at landmarks |
| **Initial pose** | The starting guess AMCL needs | Telling the GPS where you are when it first turns on |
| **Costmap** | Nav2's grid of where it is safe to drive; obstacles seen by lidar are added live | A map with "do not enter" areas drawn on it |
| **Goal** | Target pose sent to Nav2 | The destination you type into GPS |
| **Occupancy map** | Image (`.pgm`) + settings (`.yaml`); each pixel = wall / free / unknown for a 5 cm square | A floor plan drawn on graph paper |
| **Map origin** | World position of the map image's bottom-left corner | Pinning a paper map onto the real ground |
| **Waypoints** | Required stops in order (`navigate_through_poses`), used to force a route | A delivery order with stops |
| **Camera sensor** | Part of a model that renders images at a fixed rate | A webcam bolted to a prop |
| **Scripted path** | Positions as a function of sim time, so timing is reproducible | A train timetable |
| **Bridge line** | `topic@ROS_type[Gazebo_type`; `[` = Gazebo → ROS, `]` = ROS → Gazebo | A one-way translation rule |
| **Include (launch)** | One launch file starting another and passing arguments down | A main function calling helpers |
| **Launch test** | Test that starts real nodes and checks what they publish | A rehearsal with a checklist |
| **"Extrapolation" warning** | Some node's clock disagrees with the others; check `use_sim_time` on every node | Two people using different time zones |

## This project

| Term | Meaning |
|---|---|
| **Seed** | Number that fixes all randomness (debris, faults). Same seed, same run. Use `random.Random(seed)`, never the shared global `random.random()` |
| **Ground truth** | The real answers (which routes are blocked). Only the evaluator reads it |
| **Synthetic fixture** | Fake drone reports made from ground truth plus noise, used before a real perception model exists |
| **Relay** | Our C++ node that delivers messages late, twice, or not at all, to imitate a bad radio link |
| **Baseline** | A simple method we compare against; a new method must beat it to count |
| **Held-out seeds** | Layouts never used while developing, kept for the final comparison |
| **ADR** | A short file recording a decision and its reasons (`docs/decisions/`) |
| **CI** | GitHub automatically builds and tests every push |
| **PR (pull request)** | Asking GitHub to merge a branch into `main`, after CI passes |
