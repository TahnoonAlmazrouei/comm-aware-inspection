# 0004. Message identity, timestamps and frames

- Status: Accepted
- Date: 2026-12-03 (proposed), 2026-12-05 (accepted in M2)

## Context
The rover must never inspect twice because of a duplicate, and an old reply must never overwrite newer
evidence. Both rules depend on how messages are identified and timed. These choices are hard to change
once logs and tests depend on them.

## Decision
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

## Resolved questions (M2 review)
- **Late replies:** stored as evidence if still fresh, and logged as late. The deadline belongs to one
  decision, not to the evidence; a fresh late reply can still settle a route in the final report.
- **Sequence gaps:** logged only. The rover does not act on them.
- **Expired evidence counts as none:** once the current evidence for a route has expired, any fresh
  evidence may replace it, even with an earlier capture time (rule 3 compares fresh evidence only).

## Consequences
- Implemented in `src/cai_rover/cai_rover/evidence_store.py`, one test per rule in
  `src/cai_rover/test/test_evidence_store.py`.
- Validity windows per observation type are configuration, chosen in M3; changing them needs no
  interface change.

## Revisit if
A second drone is added (M10) and clocks are no longer shared, or real hardware introduces clock
offsets between robots (M9).
