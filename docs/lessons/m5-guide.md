# M5 guide: operator report agent

## Definition of done (M5)
- [ ] `test_report_check.py` passes (your checker); all `cai_operator` tests pass; CI green.
- [ ] `operator_report.py` prints one report from a real run, written by Falcon-H1, checker passed.
- [ ] `operator_eval.py` table over your M4 traces: template row + llm row, 20 seeds x 3 links.
- [ ] LangGraph: `operator_graph.py` runs report + 10 questions on one run; `operator_qa_eval.py` table.
- [ ] You read 5 LLM reports by hand and note one claim the checker could not judge.
- [ ] ADR-0009 (accepted), `docs/lessons/m5-summary.md`, learning-log entry.

## Why (short)
Rules decide the labels (M3), so the operator never gets a label worse than the rover's. The LLM
turns ~20 trace events into two sentences per road and cites the events it used. Your checker
decides whether that text may be shown; if not, the LLM gets one chance to fix it, then the
template report is used. Each step is counted, so the table says how much the LLM really did.

    run JSON -> facts (e0, e1, ... one line each) -> LLM (schema per run) -> checker
                                                         ^ problems, once  |
                                                         +-----------------+ -> template fallback

## 0. Get the files
Unzip `m5_operator.zip` at the root of your repo (the folder with `src/` and `docs/`), on your M5
branch (docs/git-workflow.md). New package `src/cai_operator/`; changed: `.github/workflows/ci.yml`
(adds the package), `docs/decisions/README.md`; new: ADR-0009, this guide, the checker spec.

## 1. Build and run the tests (before your piece)
```bash
cd ~/cai_ws && colcon build --packages-select cai_rover cai_operator --cmake-force-configure
source install/setup.bash
colcon test --packages-select cai_operator && colcon test-result --verbose | tail -5
```
**What you should see:** `test_report_check` fails (26 tests, `NotImplementedError ... your piece`);
`test_facts`, `test_agent`, `test_graph`, `test_no_ground_truth_access` pass (48 tests;
`test_graph` is skipped if LangGraph is not installed yet).

## 2. Your piece: the checker
Spec: `docs/lessons/m5-checker-spec.md`. Then the same colcon commands: all 74 tests pass.

## 3. One report, no LLM (the template baseline)
```bash
ros2 run cai_operator operator_report.py --template \
  --run ~/cai_runs/m4/traces/finish_the_job/value_of_evidence/degraded/seed_114.json
```
**What you should see:** a table with route_a and route_b, status in bold, "Decided by" rover or
drone, a why with `[e15]`-style citations, the cited events listed in full, and the last line
`Written by: template (0 LLM attempts). Checker: passed.`

## 4. One report from Falcon-H1
llama-server must be running (M4 guide, step 2). The prompt is ~1,500 tokens plus up to 700 for
the answer, so the M4 setting `-c 4096` is enough for one slot. If the report fails with
`http_error` mentioning context, restart the server with `-c 8192 -np 1`.

```bash
ros2 run cai_operator operator_report.py --show-prompt \
  --run ~/cai_runs/m4/traces/finish_the_job/value_of_evidence/degraded/seed_114.json | less
ros2 run cai_operator operator_report.py --out ~/cai_runs/m5/one/seed_114 \
  --run ~/cai_runs/m4/traces/finish_the_job/value_of_evidence/degraded/seed_114.json
```
**What you should see:** the same layout as step 3 with the model's own sentences, and the last
line `Written by: llm` (passed first time), `llm_repaired` (the checker caught something and the
second answer passed), or `template_fallback`. Open `~/cai_runs/m5/one/seed_114.json`: `attempts`
holds every answer and the checker's problems for it. Expect ~5-20 s per attempt (unmeasured
here: the thread machine has no GPU).

## 5. The table
Quick look, then the real one (~60 reports; if ~10 s each, ~10-20 min):
```bash
ros2 run cai_operator operator_eval.py --traces ~/cai_runs/m4/traces --per-link 3 --out ~/cai_runs/m5_quick
ros2 run cai_operator operator_eval.py --traces ~/cai_runs/m4/traces --per-link 20 --out ~/cai_runs/m5
```
**What you should see:** progress lines (`degraded 4/20 seed 103: llm 8.2 s`), then a table with a
template row (passes every check by construction) and an llm row per link: how many reports passed
the check, how many on the first try, repairs, fallbacks, first-try problems by rule, latency.
Run the second command again: identical table, seconds instead of minutes (answer cache).

Read 5 of `~/cai_runs/m5/reports/llm/*/seed_*.md` next to the template versions. Note: is the LLM
version easier to read? Is any sentence true-looking but unsupported in a way R1-R6 cannot see?

## 6. LangGraph: two agents, one router (step 2)
Same guard idea, now as a graph you can print: a code router sends "report" to the reporter agent
and any question to the analyst agent; each answer goes through a checker, one repair, then a
fallback (template report, or "The trace does not say."). Like a front desk that sends you to
the right specialist, and a supervisor who signs off everything that leaves the building.
```bash
ros2 run cai_operator operator_graph.py --mermaid        # paste into mermaid.live to see it
ros2 run cai_operator operator_graph.py --out ~/cai_runs/m5/graph_114 \
  --run ~/cai_runs/m4/traces/finish_the_job/value_of_evidence/degraded/seed_114.json
ros2 run cai_operator operator_qa_eval.py --traces ~/cai_runs/m4/traces --per-link 2   # quick
ros2 run cai_operator operator_qa_eval.py --traces ~/cai_runs/m4/traces --per-link 5   # table
```
**What you should see:** the report, then 10 Q/A blocks, each ending in its source, attempts,
`checker: passed`, and for 5 questions `trace key found` or `MISSING`. The key is read off the
trace (e.g. the first road chosen), never ground truth: an answer can pass the checker (cites real
events, invents no numbers) and still miss the key, which is exactly the gap a checker leaves.
The table: per link, answered first try / after repair / fallback, key hits, latency.

## 7. Send me
The table (`operator_results.md`), one LLM report you found good and one you found wrong, and
any failing command with its output. I then write `m5-summary.md`.

Details (optional): labels come from the run's `final_report` (ADR-0009 A); the schema is built per
run (`report_schema.py`: `const` status, `enum` of the road's event ids); the LLM client, cache
and error kinds are M4's (`cai_rover/llm_arm.py`), with a separate cache file
`~/.cache/cai_llm/operator_answers.jsonl`; the llama.cpp grammar conversion of this schema is
unverified on the thread machine (only M4's allowed keywords are used, and a test checks that).
