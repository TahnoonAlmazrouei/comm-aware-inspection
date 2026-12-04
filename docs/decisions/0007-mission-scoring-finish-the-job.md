# 0007. Mission scoring: finish the job, deadline from road lengths

- Status: Accepted (M3)
- Date: 2026-12-05

## Context
The first fast-loop runs (mission variant `original`: rover stops at P, deadline 120 s) showed that
asking the drone made the rover's first choice at J better, but "correctly confirmed routes" went
slightly DOWN. Two reasons:
1. A rover that drives into a blocked route gets credit for confirming it blocked. Avoiding
   blocked routes, which is the point of a good decision, lowers the score.
2. The deadline never binds, so time saved buys nothing.
The mission brief says the rover "confirms up close but has limited time", so the first version did
not test what the research question asks. This was found after looking at results, so both
versions are reported.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| **Finish the job**: after P, the rover inspects the unconfirmed route until a deadline derived from road lengths; add "first choice right" | mission semantics change | 1 h | can look tuned after peeking; mitigated by reporting both | the score should reward saved time |
| Keep mission, add "first choice right" | none | 15 min | main metric stays flat for a structural reason | the decision quality alone is the story |
| Keep everything | none | none | the table says requests do not help, for a reason unrelated to the question | never, for this question |

## Decision
Accepted: **finish the job**. Deadline = time to reach J (28 s) + one route to P (41.3 s) + one
blocked-entry allowance (37.3 s) = **106.6 s**, computed in code from `RoverConfig`, not tuned.
Both variants run on every experiment and both tables are published.

## Consequences
- `cai_eval.mission.VARIANTS` holds both; `run_experiments` always writes both tables.
- "First choice right" (only runs where exactly one route is blocked) measures the junction decision.
- The Gazebo demo rover (`rover_path_node.py`) does not yet drive back from P; the fast loop does.

## Revisit if
The Gazebo demo needs the after-P inspection, or a second scenario (unequal route lengths, M9)
changes how much a wrong first choice costs.
