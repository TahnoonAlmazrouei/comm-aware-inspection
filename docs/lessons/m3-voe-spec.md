# M3: value-of-evidence rule (your piece)

## The question the rule answers
The rover is at junction J. It believes route_a is clear with probability `p`. It can move now, or
first ask the drone for a fresh look. Asking costs waiting time and bytes, and the reply may be lost.
**Ask only if the time the answer is expected to save is larger than what asking costs.**

Everyday comparison: before driving to a shop you are unsure is open, you phone it. If you are
already 95 % sure, the call is a waste of time. If you are 50/50 and a wasted trip is long, the call pays.

## Units
Everything is **seconds of mission time** ("loss" = time the rover wastes). Bytes are converted with
`seconds_per_byte`, so the link budget and the deadline are compared in one unit. This is a
modelling choice: less wasted time leaves more time to confirm routes before the deadline.

## The model
| Move at J | Route really clear | Route really blocked |
|---|---|---|
| GO (drive and inspect it) | 0 s lost | `blocked_entry_s` lost (drive to debris, back out, detour) |
| DETOUR (other route) | `needless_detour_s` lost | 0 s lost |

1. **Belief** `p` from the stored evidence: CLEAR c -> c; BLOCKED c -> 1 - c; else or none -> 0.5.
2. **Act now:** `loss(GO) = (1-p)*blocked_entry_s`, `loss(DETOUR) = p*needless_detour_s`; take the
   smaller; tie -> GO.
3. **After a reply** with accuracy `a`:
   - P(says clear) = `p*a + (1-p)*(1-a)`; then `p' = p*a / P(says clear)`
   - P(says blocked) = `p*(1-a) + (1-p)*a`; then `p' = p*(1-a) / P(says blocked)`
   - `loss_after = sum over the two replies of P(reply) * best loss at p'`
4. **Rule:** `VoE = p_reply * (loss_now - loss_after)`; `cost = wait_s + bytes*seconds_per_byte`;
   request if `VoE > cost`.

## Worked example (the tests use it)
blocked_entry 40 s, needless_detour 15 s, accuracy 0.9, perfect link, wait 2 s, 200 bytes at 0.001 s/byte.

| p | act now | loss now | loss after | VoE | cost | ask? |
|---|---|---|---|---|---|---|
| 0.5 | DETOUR | 7.5 | 2.75 | 4.75 | 2.2 | yes |
| 0.95 | GO | 2.0 | 1.625 | 0.375 | 2.2 | no |

## Definition of done (your piece)
- [ ] `src/cai_rover/cai_rover/value_of_evidence.py` filled in; no ROS imports; no ground truth.
- [ ] `python3 -m pytest test/test_value_of_evidence.py -v` in `src/cai_rover`: 31 passed.
- [ ] `colcon test --packages-select cai_rover` passes (includes "never mentions ground truth").
- [ ] You can explain why VoE can never be negative (explain-back at the end of M3).

## Steps (one test group each: `-k step1` ... `-k step4`)
1. `belief_clear` (5 tests)
2. `act_now` (3 tests)
3. `posterior_clear`, `loss_after_reply` (7 tests)
4. `value_of_evidence`, `request_cost_s`, `should_request` (16 tests)

Where the inputs come from (Claude writes this part): `p` from `EvidenceStore.current()`;
`p_reply`, `wait_s` from the link profile (ADR-0006); `accuracy` from the synthetic fixture's noise
(ADR-0005); costs from the route lengths in `routes.py`.
