# 0003. Link faults via a C++ relay on simulation time

- Status: Accepted
- Date: 2026-12-03

## Context
We must test delayed, duplicated, out-of-order, missing and blacked-out messages, and compare methods
under identical link conditions. Faults must be **reproducible** (same seed, same faults) and must
follow **simulation time** so that pausing or slowing Gazebo does not change results.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| Linux `tc netem` on a network interface | Realistic packet behaviour | Low | Wall-clock time; nodes on one machine often bypass the network (shared memory); not per-topic | Real multi-machine tests (M9) |
| Python relay node | Fast to write | Low | GIL and timer jitter at high message rates | Prototyping |
| **C++ relay node** with a pure C++ fault model | Exact, per-topic, seeded | Medium | Must be careful with clocks and queues | Reproducible experiments |

## Decision
A C++ node (`cai_link_relay`) subscribes to the sender's topic, asks a `FaultModel` when (and how many
times) to deliver each message, and publishes on the receiver's topic at those simulation times.
The fault model is plain C++ with no ROS dependency, so it is unit-tested with gtest.

Request/reply traffic uses **paired topics with correlation IDs**, not ROS services. A service hides
loss behind a timeout and cannot be delayed or dropped independently in each direction.

The relay uses generic (serialized) subscriptions, so one implementation relays any message type and
measures the exact serialized size for the bytes metric.

## Consequences
- One relay instance per direction per topic.
- Byte counts come from serialized ROS messages, not a radio model. Results must say so.
- `netem` remains available for M9 hardware tests.

## Revisit if
Relay latency at our message rates exceeds 1 ms of sim time, or we need radio-level effects
(path loss vs. distance) that a per-message model cannot express.
