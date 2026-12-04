# 0005. Synthetic observation fixture before perception

- Status: Accepted
- Date: 2026-12-03

## Context
The communication and decision logic (M2, M3) should not wait for a perception model (M5), and should
not be confused with perception errors while it is being debugged.

## Decision
Until M5, the drone's `RouteReport` comes from a **synthetic fixture**: ground truth passed through a
documented noise model (flip probability, confidence distribution, and an "uncertain" rate that grows
with a configurable visibility factor). The fixture is seeded.

## What the fixture validates
Message handling, fault tolerance, the decision logic and the evaluation pipeline.

## What it does not validate
Whether a real perception model produces reports with these error rates. Results produced with the
fixture are labelled **synthetic fixture** and are never presented as perception results.

## Revisit if
M5 measures perception error rates that differ strongly from the fixture's; then the fixture is
recalibrated to the measured rates and experiments are re-run.
