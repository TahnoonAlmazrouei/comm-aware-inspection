# 0004. Message identity, timestamps and frames

- Status: **Proposed.** Review and accept or change in M2, before the evidence store is written.
- Date: 2026-12-03

## Context
The rover must never inspect twice because of a duplicate, and an old reply must never overwrite newer
evidence. Both rules depend on how messages are identified and timed. These choices are hard to change
once logs and tests depend on them.

## Proposed decision
1. **Identity.** Every report has `source` (e.g. `drone_1`) and a per-source `sequence` that only
   increases. `report_id = "<source>/<sequence>"`. A receiver that has seen a `report_id` ignores it.
2. **Time.** `header.stamp` is the **capture time** of the observation (sim time), not the send time.
   Freshness compares capture times. Send and receive times are logged separately in the trace.
3. **Newer wins.** For the same `route_id`, evidence with a later capture time replaces older evidence.
   Equal capture times: the higher-confidence report wins; ties keep the existing one.
4. **Expiry.** The receiver decides expiry from capture time and a configured validity window per
   observation type. It is not carried in the message, so changing the policy does not change the
   interface.
5. **Frames.** Positions are in the `map` frame. Routes are named by `route_id`, defined in the
   scenario file, so decisions do not depend on exact coordinates.
6. **Requests.** `request_id = "<requester>/<sequence>"`. A reply carries the `request_id` it answers
   and a `deadline` copied from the request. A reply that arrives after its deadline is logged as late
   and is still stored as evidence if it is fresh.

## Open questions for review
- Should a late reply be stored as evidence, or discarded? (Proposed: stored if fresh.)
- Does the rover need sequence gaps (missing reports) as a signal? (Proposed: logged only.)

## Revisit if
A second drone is added (M10) and clocks are no longer shared, or real hardware introduces clock
offsets between robots (M9).
