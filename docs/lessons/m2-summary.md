# M2 summary: link faults + evidence store (closed 5 Dec 2026)

## Built
- **FaultModel (C++, written by Tahnoon)** in `cai_link_relay/src/fault_model.cpp`: blackout, seeded
  drop, bandwidth (one message at a time, `link_free_at_s_`), uniform jitter, seeded duplicate,
  stats for the bytes metric. All 9 gtests enabled; none `DISABLED_`.
- **Relay launch** `cai_link_relay/launch/link.launch.py link:=good|degraded|blackout seed:=N`:
  three relays (route report, evidence request, evidence reply), each with its own seed
  (`seed*10 + 0/1/2`) so loss on one direction never shifts another's random draws.
- **End-to-end relay test** `cai_link_relay/test/test_relay_e2e.py` (launch_testing): starts the real
  `link_relay_node`, publishes its own `/clock`, checks ideal = all once, faulty = some lost and some
  doubled, blackout = nothing sent in [10, 20) s arrives, paused clock holds a message due in 2 s.
- **Evidence store** `cai_rover/cai_rover/evidence_store.py` (plain Python, no ROS, reused by the M3
  fast loop): ignores repeated `report_id`, newer capture wins (tie: higher confidence), receiver-side
  expiry per observation type, late replies flagged but stored if fresh, sequence gaps logged.
  14 pytest tests + "rover never mentions ground truth" test.
- **ADR-0004 accepted** (late fresh replies stored; gaps logged only; expired evidence counts as none).
- **ADR-0006 accepted**: link profile values kept as **assumed stress settings**, sources cited
  (Wi-Fi ns-3 study arXiv:2506.06074; DARPA SubT mesh arXiv:2203.12832; neither reports loss).
- CI builds and tests `cai_rover` too.

## Verified
- Measured on Tahnoon's laptop: `test_fault_model` 9/9 pass; `colcon test` for cai_link_relay +
  cai_rover: 54 tests, 0 errors, 0 failures (count includes earlier result files in `build/`);
  cai_link_relay test time 13.9 s, consistent with the e2e test running.
- Evidence store tests also pass on Python 3.13 / pytest (thread machine); two deliberate rule breaks
  were each caught by a test.
- Launch smoke test on the laptop (`link:=degraded`, wall clock, 50 reports at 5 Hz): `relay_route_report` stats `sent=50 dropped=3 duplicated=4 deliveries=51 bytes_sent=5000 bytes_on_link=5100 still_queued=0`; consistent (50 - 3 + 4 = 51). Drop 3/50 is below the 0.15 profile but within chance for 50 messages; the 20 000-message gtest checks the rate. Request/reply relays started with seeds 1 and 2.
- CI on PR #2 (ros-tooling/action-ros-ci, Jazzy): `ci/build_and_test` passed in 4 m 18 s, including the e2e relay test.

## Not verified
- The launch file with `use_sim_time:=true` alongside Gazebo (M3 demo run).
- That 54 tests counted the e2e test by name (inferred from the 13.9 s duration).
- Link values against any real radio (ADR-0006: assumed).

## Known limits
- A duplicate copy uses bytes on the link but does not occupy the bandwidth lane, and dropped
  messages do not occupy it either. Fine for comparing methods; revisit if bytes or delay under
  heavy load become a headline result.
- Blackout window is fixed (30–60 s) until M3 places it over the rover's junction decision.

## What I learned
- C++ vs Python: `{ }` and `;`, types first (`double x = ...;`), `++x`, `return {};` = empty vector,
  members end in `_`, `cond ? a : b`, `std::max` needs `<algorithm>`.
- Random numbers: make a distribution once (`std::bernoulli_distribution`,
  `std::uniform_real_distribution`), roll it with the seeded generator `rng_`. Same seed, same rolls,
  as long as the order of rolls never changes.
- Build habits: save before building; a 0.2 s build means nothing recompiled; a failed build leaves
  the old test binary, so old results appear; read `note: to match this '{'` for brace errors.
- colcon: `build/` = work in progress, `install/` = runnable; `--packages-select`; `source
  install/setup.bash` in each new terminal.

## Explain-back question (M2)
In the same-seed test, two links with seed 42 gave identical schedules for 1000 messages. Suppose you
moved the drop coin **below** the jitter roll (roll jitter first, then decide whether to drop).
Would the same-seed test still pass? Would a run with seed 42 still give the same losses as before
the change? Explain in two sentences, using what `rng_` does on every roll.

## Handoff (paste into docs/learning-log.md)
- **Built:** FaultModel (6 rules, mine), relay launch with link profiles, e2e relay test on sim time, evidence store (ADR-0004), ADR-0006.
- **Verified:** 9/9 FaultModel gtests; colcon test 54/0 failures on laptop; launch smoke 50 sent, 3 dropped, 4 duplicated, 51 delivered.
- **Not verified:** launch with Gazebo sim time; link values vs real radio.
- **Open:** duplicate/dropped messages do not occupy bandwidth; blackout window placement in M3.
- **Next (M3):** rover decision node + 3 baselines + fast loop × seeds × links → results table; I write the value-of-evidence rule.
