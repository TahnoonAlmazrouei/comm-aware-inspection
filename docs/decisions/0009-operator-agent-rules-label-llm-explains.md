# 0009. Operator agent: rules decide labels, the LLM explains, a checker guards

- Status: Accepted (M5, Tahnoon chose A on 6 Dec)
- Date: 2026-12-06

## Context
M5 turns one finished run trace into the operator's report: each road confirmed clear,
confirmed blocked or unresolved, with the evidence and why (mission.md). Traces are ~20 events
of JSON; an operator will not read them. M4 showed that a zero-shot 7B model (Falcon-H1-7B,
llama.cpp, 4-bit) follows a JSON contract perfectly but does not judge better than a rule. The
report must never contain a claim the trace does not support, and the agent must never read
ground truth.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| **A. Rules label, LLM explains, checker guards.** Labels come from the rover's `final_report`; the LLM picks citations (event ids) and writes "why"; a checker verifies; one repair; template fallback | ~1 LLM call per report (2 with repair), ~5-15 s | 1 evening | LLM writes plausible but unsupported text (caught by the checker only where rules can see it: ids, support, numbers) | an operator must never see an unchecked label; the LLM adds readability, not judgement |
| B. LLM labels from the evidence, checker grades against the rules | same | same + agreement table | a wrong label reaches the operator unless blocked; measures audit ability, not product quality | as an evaluation mode later (M8 "can a fine-tuned model audit a trace?") |
| C. Template only, no LLM | 0 | done | none on correctness; reads like a log | if the LLM row adds nothing; always kept as the baseline row |

milestones.md asked for "LangGraph over traces, 10 checked questions". Both are in (step 2):
`graph.py` is a LangGraph StateGraph with a code router and two LLM agents (reporter, analyst),
each behind a checker; the 10 questions have keys read off the trace. The plain-Python loop
(`agent.write_report`) stays as the reference: a test requires both to give identical results.

## Decision (option A)
- Facts: every trace event gets an id (e0, e1, ...) and one line of text (`facts.py`). The LLM
  sees only these lines; the checker accepts only numbers from them; the report cites them.
- Schema per run (`report_schema.py`): status is `const` (the rules' label), cited ids are an
  `enum` of that road's events, clear/blocked needs at least one citation. What grammar can
  enforce, grammar enforces.
- Checker (`report_check.py`, Tahnoon's piece) enforces what grammar cannot: R1 roads, R2 status,
  R3 citation exists and is about the road, R4 a cited event supports the status (rover
  confirmation, or a received drone report >= 0.9 saying the same), R5/R6 every number appears in
  the cited events (or mission line).
- One repair: the checker's problems go back to the LLM once. Then template fallback, counted.
- Same runtime and fairness habits as ADR-0008: temperature 0, answers cached by (prompt, model,
  schema), prompt version `m5-v1` frozen once a full table used it.

## Consequences
- The operator's labels are exactly as good as the rover's rules (M3), never worse.
- The table can show a weak LLM plainly: first-try pass rate, repairs, fallbacks, problems by rule.
- The checker cannot judge meaning: "the rover hesitated because the link was bad" passes R1-R6
  even if the trace says otherwise. That needs human review of a sample (M5 check) or a judge (M8).

## Graph (step 2)
`router` (code, not an LLM: the choice is known) -> `reporter_prepare` | `analyst_prepare` ->
`llm_write` -> `check` -> `finish`, with `repair` (once) and `fallback` edges. Print it with
`operator_graph.py --mermaid`. LangGraph is a pip package (no rosdep key): installed with
`pip install --user --break-system-packages langgraph`; its tests skip if it is missing.
More agents do not make the system stronger by themselves; the checkers do. An LLM router or a
"critic" LLM is only worth adding if a table shows it catches what the code checkers miss.

## Revisit if
Fallbacks exceed ~20 % after repair (prompt v2 on seeds 0-99, or a different model); the operator
asks questions the 10 do not cover (LLM router); or option B becomes the research question (M8).
