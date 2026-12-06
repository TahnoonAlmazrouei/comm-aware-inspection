# M6 summary: LangGraph multi-agent investigator with tools and FAISS memory (6 Dec 2026)

## How it works (say this in an interview)
1. The operator asks about a finished mission. A LangGraph supervisor agent (Falcon-H1-7B,
   llama.cpp) decides who works next: the trace analyst, the historian, or the writer.
2. The trace analyst and the historian are their own subgraphs. Each runs a plan-act loop over
   only its tools: 8 code tools over the trace, or FAISS search of 1,200 past missions. Every
   choice is a JSON-schema enum.
3. Code runs the tools, merges results into shared state through a reducer, and enforces the
   guards: at most 3 calls, no repeats, each agent works once, rules take over on LLM error.
4. The LLM writes the answer and must cite tool results, past missions or trace events. A rule
   checker rejects missing ids and numbers that are not in what was cited. Then there is one
   repair, then the tool's own sentence as the fallback.
5. A checkpointer keeps each conversation, so follow-ups work. A 25-question eval with keys read
   off the trace compares the agent with the M5 analyst and two no-agent baselines.

## Built
- `tools.py`: 8 pure tools: road_status, junction_decision, evidence_request, drone_reports,
  lost_reports, rover_drives, report_disagreements, link_stats. Each returns text, cited event ids
  and a plain answer.
- `memory.py`: one document per past mission (seeds 0-99, 4 methods, 3 links = 1,200) in FAISS
  `IndexFlatIP`. Embeddings are hashed words and word pairs (MiniLM optional). A metadata filter
  runs after the vector search. Save and load are supported.
- `graph.py` extended, with two modes behind one router:
  - single agent: `plan <-> tools/recall`;
  - multi-agent team (`team=True`): a `supervisor` with `trace_analyst` and `historian`
    subgraphs, then the writer.
  Both share the M5 write/check/repair/fallback guard. `observations` is a reducer field, `history` has a
  `MemorySaver` checkpointer, and there is a keyword planner (baseline, and the fallback when the
  LLM fails). The M5 reporter and analyst are unchanged; their 74 tests still pass.
- `questions.py`: 25 questions, all keyed from the trace (21 about this mission, including the 10
  from M5, now all keyed; 4 about past missions). Keys are written apart from the tools.
- Scripts: `operator_memory.py` (build/query), `operator_agent_eval.py` (5 arms: m5_analyst, tools_only, m6_rules, m6_agent, m6_team), `operator_ask.py`
  (streams each node, follow-ups, `--mermaid`).
- ADR-0010. CI installs faiss-cpu. README updated (it said "M4 of 10"; now "M6 of 9", with an
  operator agents section). The milestones table follows the speed-mode plan.

## Verified (thread machine, Python 3.13, LangGraph 1.2, faiss-cpu 1.16)
- 139 `cai_operator` tests pass: 65 new, 74 from M5. The new ones include the team hand-offs,
  members limited to their own tools, the once-per-member guard, and no duplicate observations
  from subgraphs. Without an LLM, team and single agent give identical answers on 825
  question/run pairs. They cover the fake-LLM agent loop, the
  repeat guard, the step limit, the planner-error fallback, repair then tool fallback, memory
  recall with scope, checkpointer follow-ups and the graph shape.
- No-LLM baseline, **simulated traces** (fast loop, synthetic observations), `value_of_evidence`,
  held-out seeds 100-119 x 3 links x 25 questions:

| Arm | Key hits | Past-mission questions | Retrieval precision@3 | Grounded |
|---|---|---|---|---|
| tools_only | 1,317/1,498 (88 %) | 236/238 | 0.99 | 1,500/1,500 |

  - Misses: Q7 and Q9 (0/60 each; road_status and rover_drives do not answer yes/no), Q8 (7/60;
    "no road unresolved" is not written with a "none" word), Q2 (54/60).
- Retrieval lesson, measured on 90 held-out runs:
  - "No road unresolved." in a document made the search for unresolved roads fail (precision
    0.33). Rewording it to "All roads resolved." raised precision to 1.0.
  - Adding this mission's description to the query helps "like this one" questions (0.98 vs
    0.07) but hurts the others (0.22). That is why the planner has a `match` argument.

## Measured on Tahnoon's laptop (Falcon-H1-7B Q4_K_M, llama.cpp, RTX 5060)
Simulated traces (fast loop, synthetic observations), `value_of_evidence`, held-out seeds
100-103 x 3 links x 25 questions = 300 per arm. Latency measured per question.

| Arm | Key hits | Past-mission Qs | Retrieval prec. | Grounded | Checker fallback | "Trace does not say" | LLM calls | Median latency |
|---|---|---|---|---|---|---|---|---|
| m5_analyst (all events, no tools) | 129/300 (43 %) | 0/48 | - | 300/300 | 3 | 86 | 1.0 | 2.3 s |
| tools_only (no LLM) | 261/300 (87 %) | 48/48 | 0.99 | 300/300 | 0 | 0 | 0 | 0 s |
| **m6_rules** (keyword router, LLM writes) | **278/300 (93 %)** | 45/48 | 0.99 | 300/300 | 37 | 2 | 1.1 | 2.5 s |
| m6_agent (one LLM agent picks tools) | 251/300 (84 %) | 18/48 | 0.50 | 300/300 | 30 | 14 | 3.2 | 6.0 s |
| m6_team (supervisor + 2 specialists + writer) | 257/300 (86 %) | 24/48 | 0.51 | 300/300 | 31 | 12 | 5.1 | 7.2 s |

### What this shows, plainly
- **Tools double accuracy:** 43 % (M5, all events in the prompt) to 84-93 % with tools.
  "Trace does not say" falls from 86 to 2-14.
- **The best arm is the simplest one that uses an LLM.** A keyword router picks the tools and
  Falcon only writes the answer: 93 % at 2.5 s. Letting Falcon choose the tools costs 7-9 points
  and 2.5-3x the latency.
- **The team beats the single agent, but only a little:** +6 hits, mostly on past-mission
  questions (24 vs 18 of 48). It costs 2 more LLM calls and 1.2 s per question, and it still
  loses to the router.
- **Where the LLM planners fail is memory.** On Q24 ("a past mission on this link with an
  unresolved road") both scored 0/12. On Q23 they scored 4-5/12. Retrieval precision is 0.5
  against 0.99 for the router. They skip `past_missions`, or call it with the wrong `scope` or
  `match` (seen in the demo: road_status, then "The trace does not say").
- **The LLM writer helps where tools are not yes/no:** Q7, Q9 and Q8 go from 0/12 to 11-12/12
  (Q8 to 4/12). It hurts where it rewrites numbers: Q13 (time at J) drops from 12/12 to 7/12, Q11
  from 12/12 to 9/12. The checker caught 30-37 answers per arm (10-12 %), mostly invented numbers.
  Those answers fell back to the tool's sentence, so all 1,500 shown answers passed the checker.
- **Caveat:** the router and the questions were written together, so 93 % is optimistic for
  operator wording it has not seen.

## Not verified
- Paraphrased questions, where an LLM planner should beat keywords. Not measured.
- Which wrong `scope`/`match` the planners chose on Q23/Q24. The data is in
  `~/cai_runs/m6/answers/m6_agent|m6_team/*/seed_*.json` (`plan_log`). Not analysed yet.
- Only 4 runs per link (300 questions per arm). This is a small sample.
- CI with the faiss-cpu install step.

## Open items
- Keep `m6_rules` as the default operator path. Use the team only for questions the router does
  not recognise (ADR-0010's revisit trigger fired: the LLM planner loses more than 20 % of the
  memory questions that tools_only gets right).
- M8: DPO or few-shot for the planner and supervisor on `plan_log` pairs (correct vs wrong tool).
  Also test native tool calling on vLLM.
- A paraphrased question set (for example 25 rewordings) to measure the planner's real value.

## What I learned
- LangGraph's value is control flow as data: a cycle (plan, act, observe) with code-owned guards,
  state merged by reducers, and a checkpointer for conversation memory. The LLM only fills a slot.
- Tools turn "read 20 events and count" into "call one function and cite it". That is the
  difference between a grounded answer and a correct one.
- Retrieval quality depends on how documents and queries are worded as much as on the embedding
  model. Negations break word-based search.
- The honest baseline is code: if a keyword router plus tools wins, the LLM must earn its seconds
  with something else.

## CV bullets (verified)
- *For TII:* Built a LangGraph multi-agent operator assistant: a supervisor routes to trace-analyst
  and historian subgraphs (8 code tools; FAISS memory of 1,200 past missions), and a checked
  writer answers. It runs with local Falcon-H1-7B (llama.cpp, 4-bit). On 300 simulated operator
  questions per arm, tools raised trace-keyed accuracy from 43 % to 93 %, and every answer passed
  a citation and number checker. A keyword router with an LLM writer beat the LLM-planned single
  agent and team (84-86 %, 6-7 s vs 2.5 s). I reported the router as the winner.
- *For TII:* Measured why the agents lost: LLM planners retrieved past missions at 0.5 precision
  vs 0.99 for the router. Rewording the memory documents raised that router's precision from 0.33
  to 0.99.

## Handoff (paste into docs/learning-log.md)
- **Built:** M6 investigator in the M5 graph: single agent and supervisor team (trace_analyst, historian, writer); checkpointer, 8 tools,
  FAISS memory (seeds 0-99), 25 keyed questions, 4-arm eval, operator_ask, ADR-0010, README fix.
- **Verified:** 139 tests (thread machine); tools_only 1,317/1,498 keys, 236/238 memory, 0.99
  precision.
- **Measured (laptop, Falcon-H1):** keys m5 43 %, tools_only 87 %, m6_rules 93 % (2.5 s), single agent 84 % (6.0 s), team 86 % (7.2 s); LLM planners weak on memory questions.
- **Not verified:** paraphrased questions, CI.
- **Next (M7):** zero-shot VLM observer + calibration replaces the synthetic fixture.
