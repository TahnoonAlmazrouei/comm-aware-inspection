# Mission brief

## Who needs the result

**The inspection lead** at a fictional industrial facility after a storm. Before a deadline, they need to
know which service roads to the pump station can be used, how sure the team is about each one, and
what evidence supports each answer. A wrong "clear" can send a crew into a blocked road. A wrong
"blocked" wastes time on a detour. An honest "unresolved" is better than either.

## The facility (first scenario)

```
            route_a (north)
   J  ===========================  P
   |                               |
   +===========================----+
            route_b (south)

J = junction where the rover decides     P = pump station (inspection target)
```

- Two routes from junction J to pump station P. Debris may block either, both, or neither.
- Debris placement is drawn from a **seed**. Same seed, same world.
- The drone camera passes over both routes on a scripted path.
- The rover starts before J and must reach P by the deadline.

## First complete mission

1. The drone observes a route and sends a compact `RouteReport`: route ID, observation, confidence,
   capture time, source.
2. The rover reaches J and chooses one action:
   - **inspect** the route by driving it,
   - **request evidence** from the drone (compact update or image crop),
   - **detour** via the other route,
   - **leave unresolved**.
3. The drone answers a request if the link allows.
4. The rover updates its plan as evidence arrives. Missing or expired evidence leaves the route
   unresolved unless other valid evidence exists.
5. The run produces a **trace** of what each robot knew, what it chose, and why, plus an **operator
   report** listing confirmed findings and routes still awaiting inspection.

## Ground truth vs. observation

The scenario generator writes `ground_truth.json`. **Only the evaluator reads it.** Robots only know
what their sensors and messages tell them. Any code path that lets a robot read ground truth is a bug.

## Research question

At the same mission time and communication budget, does requesting evidence based on the rover's next
decision improve how many route conditions the team correctly confirms?

## Metrics (per run, then aggregated over held-out seeds)

| Metric | Definition |
|---|---|
| Correct confirmations by deadline | Routes the team labels clear/blocked that match ground truth |
| Incorrect confirmations | Routes labelled clear/blocked that do not match ground truth |
| Unresolved routes | Routes left without a confirmed label at the deadline |
| Bytes exchanged | All bytes sent over the relay, including retries and duplicates |
| Mission time | Sim time until the rover reaches P or the deadline passes |

Reported for each link condition: **good**, **degraded**, **blackout window**.

## Methods compared (same observations, same budgets, same seeds)

1. **Image sharing:** the drone always sends image crops. *(after applying, M9)*
2. **Compact alerts only:** no requests, ever.
3. **Fixed confidence threshold:** request evidence when report confidence is below a threshold.
4. **Value-of-evidence rule:** request when the expected benefit to the rover's next decision exceeds
   the expected cost in delay and bytes.
5. **LLM decision policy:** a local LLM decides *when to request evidence* from the same inputs
   (M4 prompted; M8 distilled and DPO-trained).
6. **Learned policy (PPO):** learns only *when to request evidence* (M6, after applying).

## Robot motion (2-day plan)

Rover and drone move on scripted paths on sim time. The rover's close inspection is a high-accuracy
labelled observation, not Nav2 navigation (Nav2 comes in M9).

## Out of scope for the 2-day plan

PX4 flight dynamics, real perception models (VLM/detector), multiple rovers, Jetson deployment.
The VLM observer, full LLM arm and full operator agent are required milestones M5 to M7; the rest are listed as extensions in [milestones.md](milestones.md).
