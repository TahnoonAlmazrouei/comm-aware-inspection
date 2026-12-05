# M5 summary: operator report agent (6 Dec 2026)

## Built
- **New package `cai_operator`**:
  - Facts tool: numbers every trace event e0, e1, ... and gives each one line of text.
  - Schema built per run: the status is fixed to the rover's label (`const`), and a road can only cite
    its own events (`enum`).
  - Falcon-H1 writer using the M4 client and cache.
  - Loop: write, check, one repair, template fallback.
  - Template baseline report.
  - `operator_report.py` (one run) and `operator_eval.py` (results table).
- **Checker** `report_check.py`, rules R1 to R6: roads, status, citations, support, grounded numbers.
  Written by Claude at Tahnoon's request after the spec and tests.
- **LangGraph** `graph.py`:
  - A code router sends "report" to a reporter agent and questions to an analyst agent.
  - Both agents go through check, repair, fallback.
  - 10 operator questions, 5 with answer keys read off the trace.
  - Scripts: `operator_graph.py`, `operator_qa_eval.py`.
  - A test requires the graph to give the same results as the plain loop.
- **ADR-0009 accepted (option A):** rules decide labels, the LLM explains, the checker guards.
  CI installs LangGraph.

## Verified
- Thread machine: 74 tests pass with LangGraph; the template passes the checker on 1,440 simulated runs.
- Tahnoon's laptop:
  - After installing LangGraph: 260 workspace tests, 0 failures, 0 skipped. The earlier single failure
    was the graph test, which needed LangGraph.
  - Template and Falcon-H1 reports were produced from real M4 traces.
- Results table: simulated traces (fast loop, synthetic observations), `value_of_evidence` runs,
  20 seeds per link, Falcon-H1-7B Q4_K_M, prompt m5-v1. Latency measured on the RTX 5060.

| Link | LLM report shown as written | Repaired | Template fallback | First-try problems | Median latency |
|---|---|---|---|---|---|
| good | 14/20 | 0 | 6 | 10 x R5 | 9.1 s |
| degraded | 15/20 | 0 | 5 | 10 x R5 | 9.7 s |
| blackout | 17/20 | 1 | 2 | 5 x R5, 1 x R6 | 9.4 s |

- Plainly:
  - 46 of 60 LLM reports passed the checker first try.
  - 13 fell back to the template.
  - 0 server errors.
  - Every operator saw a report that passed the checker.
  - The only first-try failures were numbers that were not in the cited events (R5/R6). The model
    never got status, citations or support wrong; the grammar makes R2 and R3 impossible to break.
  - The repair rarely worked: 1 of 14.
  - The template passes by construction and takes 0 s. The LLM adds readability, not correctness.

- LangGraph analyst agent, 10 questions x 5 runs per link (simulated traces, Falcon-H1, latency measured):

| Link | Answered first try | After repair | Fallback | "Trace does not say" | Key hits / keyed | Median latency |
|---|---|---|---|---|---|---|
| good | 50/50 | 0 | 0 | 10 | 13/15 | 2.75 s |
| degraded | 49/50 | 1 | 0 | 8 | 11/19 | 2.71 s |
| blackout | 48/50 | 1 | 1 | 6 | 11/20 | 2.8 s |

  - 149 of 150 answers passed the checker, but only 35 of 54 keyed answers contained the fact a right
    answer needs (65 %).
  - 24 answers said "The trace does not say", often for questions that the trace does answer.
  - This is the checker's blind spot, now measured: it guarantees grounding (real ids, no invented
    numbers), not correctness or completeness.

## Not verified
- Whether the LLM text is *true* beyond R1-R6.
  - Seed 114 shows it is not always true. The summary says "confirm the status of unresolved roads"
    when no road was unresolved.
  - That same report's why was cut mid-word ("that'sCon") by the 220-character grammar limit.
- CI with the LangGraph install step.

## Open items
- Prompt m5-v2 (seeds 0-99 only):
  - Ask for a why under 160 characters (the 220 limit stays) so it is not cut mid-word.
  - Show the repair the exact numbers it may use.
- Find out why the repair fails: read `attempts` in a fallback report's .json.
- An LLM judge or human review for meaning errors (M8).
- Answer keys for the other 5 questions. Check whether "The trace does not say" is right or a dodge
  (it was 24 of 150 answers).

## What I learned
- The guard matters more than the model. The grammar removed whole classes of error (wrong status,
  fake ids). The checker caught the rest that rules can see (invented numbers). Meaning errors pass both.
- Field order and length limits matter. A hard `maxLength` truncates, it does not shorten.
- A template baseline is the honest comparison. It is always correct and instant, so the LLM must earn
  its ~9 s per report with readability.
- A graph is the same loop with its control flow as data. It is easier to test, draw and extend, but
  not smarter.

## Explain-back question (M5)
The seed 114 report passed all six checker rules, yet its summary told the operator to "confirm the
status of unresolved roads" when both roads were confirmed. Which rule would you add to catch this, using only
facts the checker already has, and what kind of LLM error would still get past it?

## CV bullets (verified only)
- *For TII:* Built an LLM operator-report agent (Falcon-H1-7B, llama.cpp, local GPU) with schema-constrained
  citations and a rule-based checker. In 60 simulated missions, 46 reports passed citation and number
  grounding on the first try. The other 14 fell back to a template, so no unchecked claim reached the
  operator. Median 9.4 s per report.
- *For TII:* Built a LangGraph router with two LLM agents (reporter, analyst) behind code checkers. 149 of
  150 operator answers passed citation and number grounding, but only 65 % contained the fact read
  off the trace. That measures the gap between a grounded answer and a correct one.

## Handoff (paste into docs/learning-log.md)
- **Built:** cai_operator (facts, per-run schema, LLM writer, checker, repair/fallback, template), LangGraph
  router + reporter + analyst, ADR-0009.
- **Verified:** 260 tests 0 failures; 46/60 Falcon-H1 reports pass first try, 13 fallback, 0 errors;
  only R5/R6 number problems. Q&A: 149/150 pass the checker, 35/54 keyed answers right.
- **Not verified:** meaning errors (no judge yet), CI with the LangGraph install step.
- **Next (M6):** PPO arm for the request decision, same RequestInputs, trained on seeds 0-99.
