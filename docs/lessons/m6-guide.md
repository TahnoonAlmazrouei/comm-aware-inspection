# M6 guide: LangGraph investigator agent with tools and FAISS memory

## Definition of done (M6)
- [ ] All `cai_operator` tests pass (139 with LangGraph + FAISS installed); CI green.
- [ ] Memory built from seeds 0-99; `operator_ask.py` answers on one held-out run, Falcon-H1 on.
- [ ] `operator_agent_eval.py` table: 5 arms x 25 questions x 4 runs per link, committed as
      `docs/results/m6-agent-eval.md`.
- [ ] ADR-0010, `docs/lessons/m6-summary.md` filled with the LLM rows, learning-log entry.

## Why (short)
M5's analyst had every fact in its prompt and still got 35 of 54 keyed answers right. M6 gives
the model tools: code does the counting and look-ups, the LLM chooses the tool and words the
answer, and the same checker guards it. Memory (FAISS over past missions) answers "has this
happened before?", which one trace cannot.

## 0. Get the files and install two libraries
Unzip `m6_agent.zip` at the root of your repo, on your M6 branch.
```bash
cd ~/cai_ws && unzip -o ~/Downloads/m6_agent.zip
pip install --user --break-system-packages faiss-cpu "numpy<2"   # numpy<2 keeps ROS's numpy
python3 -c "import faiss, numpy, langgraph; print(faiss.__version__, numpy.__version__)"
```
**What you should see:** `1.x.x 1.26.4` (numpy must stay 1.26.x on Ubuntu 24.04).

## 1. Build and test
```bash
cd ~/cai_ws && colcon build --packages-select cai_rover cai_operator --cmake-force-configure
source install/setup.bash
colcon test --packages-select cai_operator && colcon test-result --verbose | tail -5
```
**What you should see:** 139 tests, 0 failures, 0 skipped: 65 new (test_tools 40, test_memory 6,
test_investigator 19) and the 74 from M5.

## 2. Traces and memory (~5 s, no GPU)
```bash
ros2 run cai_eval run_experiments.py --first-seed 0 --seeds 120 --out ~/cai_runs/m6
ros2 run cai_operator operator_memory.py build --traces ~/cai_runs/m6/traces
ros2 run cai_operator operator_memory.py query "a past mission with an unresolved road"
```
**What you should see:** `1200 past missions (seeds 0-99) indexed with hash-512`, then three
missions that each say `Unresolved road: ...`.

## 3. The no-LLM baseline (~5 s)
```bash
ros2 run cai_operator operator_agent_eval.py --arms tools_only --per-link 20
```
**What you should see** (measured on the thread machine, same code): `tools_only | all |
1317/1498 | 236/238 | 0.99 | 1500/1500`. If yours differs, your M3/M4 code differs from the
bundles; tell me.

## 4. Watch the agent think (llama-server on, M4 guide step 2)
```bash
R=~/cai_runs/m6/traces/finish_the_job/value_of_evidence/blackout/seed_104.json
ros2 run cai_operator operator_ask.py $R "Which drone reports never reached the rover?" \
  "Find a past mission on this link that ended with the same road statuses as this one." \
  "Why was that one different from this mission?"
```
**What you should see:** per question, lines `plan -> lost_reports [llm]`, `tools t0: ...`,
`plan -> answer [llm]`, `check passed`, then `A: ... ['t0']`. The third question is a follow-up:
it works because the checkpointer kept the first two answers in `history`.

Same with the multi-agent team: add `--team`. You see `supervisor -> historian`,
`historian -> past_missions (...)`, `supervisor -> trace_analyst`, ..., `supervisor -> writer`.

## 5. The table (~1.5 h with Falcon-H1; uses the answer cache on reruns)
If short on time, run only `--arms m6_agent m6_team` first (~50 min).
```bash
ros2 run cai_operator operator_agent_eval.py --per-link 4
cp ~/cai_runs/m6/agent_eval.md docs/results/m6-agent-eval.md
```
Send me the "All links" table and the per-question table: I fill in the summary, README row and
CV bullets. Answers are in `~/cai_runs/m6/answers/<arm>/<link>/seed_N.json` (plan_log shows every
planner choice).

## 6. Draw the graph (for the README / interview)
```bash
(already in the zip: docs/m6-graph.md has both the team and the single-agent graph)
```
