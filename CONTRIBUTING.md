# How we work

This is a one-person project run like a team project, so the habits transfer to a company.

## Branches and pull requests
- `main` is always green: it builds, tests pass, and the README matches what the code does.
- One branch per milestone or task: `m1-facility-world`, `m2-fault-model`, `fix/relay-clock`.
- Every change reaches `main` through a pull request, even when you review it yourself.
  Read the full diff before merging. Use the PR template.
- Protect `main` on GitHub (Settings → Branches): require the CI check to pass.

## Commits
[Conventional Commits](https://www.conventionalcommits.org/): `feat(relay): drop messages in blackout`,
`test(relay): cover duplicate rate`, `docs(adr): accept 0004`, `fix(bringup): use sim time`.
One logical change per commit. Commit messages say **why** when it is not obvious.

## Decisions
Anything that changes an interface, a metric, or how results are produced gets an ADR in
`docs/decisions/` **before** the code that depends on it.

## Definition of done (every task)
- [ ] Behaviour is covered by a test, or the PR explains why it cannot be (e.g. a visual check).
- [ ] `colcon build` and `colcon test` pass locally and in CI.
- [ ] The run command is in the README or the milestone doc, and you ran it from a clean terminal.
- [ ] Results are labelled: simulated, replayed, synthetic fixture, or measured.
- [ ] What is **not** verified is written in the PR.
- [ ] `docs/learning-log.md` has today's entry.

## Code style
- C++17, ROS 2 conventions: `snake_case` functions and variables, `CamelCase` types, 2-space indent.
- Python: PEP 8, type hints on public functions.
- No magic numbers in nodes: parameters with defaults, or a named constant with a comment.
- Never read ground truth from a robot node. The evaluator is the only reader.
