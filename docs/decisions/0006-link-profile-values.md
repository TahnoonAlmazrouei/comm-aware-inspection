# 0006. Link profile values: assumed stress settings, stated as such

- Status: Accepted
- Date: 2026-12-05

## Context
The relay (ADR-0003) needs numbers for three link conditions: good, degraded and blackout. The
results table reports every method per link condition, so readers will ask where the numbers come
from. We have one day before applying and no radio measurements of our own.

What published work gives us (read 5 Dec 2026):

| Source | Kind | Numbers relevant to us |
|---|---|---|
| Chiavassa, Scanzio, Cena, "On the Suitability of Wi-Fi for Interconnecting Moving Equipment in Industrial Environments", arXiv:2506.06074 | ns-3 simulation | mean latency ~0.1 ms; 99.9th percentile up to 3.5 ms, up to 41.7 ms with a hidden interferer; loss 0 to 0.7 % |
| "Heterogeneous Ground-Air Autonomous Vehicle Networking in Austere Environments" (DARPA SubT mesh), arXiv:2203.12832 | field deployment | mesh capacity ~10 Mbit/s; ~0.28 Mbit/s average actually used over a 1 h run; 1 Hz message arrival spread ~N(1.00, 0.04) s; packet loss not reported |

Neither source reports loss for a post-storm outdoor link, so a drop rate cannot be copied from data.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| **Keep current values, label them as assumed** | none | 10 min | a reader may find them arbitrary | comparing methods under identical conditions, which is our question |
| Drop-rate sweep (0.05 / 0.15 / 0.30) | 5 link rows instead of 3 | +runs in M3 | bigger table on a tight day | showing a trend; good add-on after applying |
| Calibrate to one paper | none | low | no source gives loss, so drop is still a guess | when a measured link exists (M9/M10 hardware) |

## Decision
Keep the values below. They are **assumed stress settings**, informed by the sources above, not
measured. Every results table and the README must say so.

| Profile | base delay | jitter | drop | duplicate | bandwidth | blackout |
|---|---|---|---|---|---|---|
| good | 20 ms | 10 ms | 0 | 0 | 1 Mbit/s | none |
| degraded | 200 ms | 300 ms | 0.15 | 0.05 | 64 kbit/s | none |
| blackout | as degraded | | | | | 30 to 60 s sim time (set per scenario in M3) |

Why these: "good" is slower than the Wi-Fi figures on purpose, to cover ROS 2 middleware overhead
and keep a margin; "degraded" uses a bandwidth below the SubT mesh's actual average use, spread
larger than its measured timing spread, and a drop rate high enough that evidence requests
sometimes fail, which is the situation our question is about.

## Consequences
- Results are labelled "simulated link, assumed profile values (ADR-0006)".
- Absolute numbers (bytes, mission time) say nothing about a real radio; comparisons between methods
  under the same profile and seeds are the result.

## Revisit if
We measure a real link (Jetson + rover over Wi-Fi or mesh, M9/M10), find a published loss rate for
a comparable outdoor robot link, or results flip between methods when drop moves by ±0.05 (then the
sweep is needed to report them honestly).
