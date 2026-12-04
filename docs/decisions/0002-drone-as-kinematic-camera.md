# 0002. Drone as a scripted moving camera for M0 to M4

- Status: Accepted
- Date: 2026-12-03

## Context
The research question concerns what the rover requests and when, not how the drone flies. PX4 SITL
adds flight dynamics, a second middleware bridge (uXRCE-DDS) and days of setup. The first four days
must exercise the drone→rover handoff, link faults and the rover's decision.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| A. PX4 SITL drone + Nav2 rover from day one | Realistic timing | High | Integration bugs hide decision-logic bugs | Flight behaviour is part of the question |
| B. Camera model moved along a scripted path | No flight dynamics | Medium | Drone timing is idealised | Question is about communication and decisions |
| C. 2D Python simulator first | No Gazebo, no ROS 2 | Low | Delays the skills this project is meant to build | Pure algorithm research |

## Decision
Option B. The drone is a Gazebo model carrying a camera sensor, moved along a scripted path. It
produces real rendered images and publishes `RouteReport` messages.

## Consequences
- Real images exist from M1, so perception (M5) can be added without changing interfaces.
- Drone observation times are scripted, not the result of flight control.
- Results must say "drone motion scripted" until M8.

## Revisit if
A demo needs a flying drone, or handoff timing turns out to depend on drone dynamics.
