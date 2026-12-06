# 0010. Investigator agents: LLM plans tool calls, code executes, FAISS memory, same checker

- Status: Accepted (M6, speed mode: recommended option taken; Tahnoon asked for real LangGraph use and several agents)
- Date: 2026-12-06

## Context
M5's analyst got every event in one prompt. 149 of 150 answers passed the checker, but only 35 of 54
keyed answers held the right fact, and 24 said "The trace does not say". The facts were there; the
model had to count, diff and look up by itself and often gave up. M6 must (1) answer more questions
correctly, (2) answer questions about **past** missions, and (3) use LangGraph for what it is good
at: state, conditional edges, cycles, checkpointing. It must stay grounded (ADR-0009) and must
never read ground truth.

## Options considered
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| **A. Planner loop with schema-constrained actions.** The LLM answers `{"action", "route_id", "scope", "match"}` (an enum of tool names + `answer`); code runs the tool; the result goes into state; loop until `answer` or 3 calls; the answer goes through the M5 checker | 1-4 short LLM calls + 1 answer per question | 1 evening | picks a useless tool (costs one step), stops too early | small local model behind llama-server, where JSON-schema grammar works and native tool-calling is not tested |
| B. Native OpenAI tool calling (`tools=[...]`, LangGraph `ToolNode`, `bind_tools`) | same | same + a LangChain chat model wrapper | needs llama-server `--jinja` and a chat template that supports tools; untested for Falcon-H1; malformed calls | a model and server with proven tool-call support (M8 vLLM) |
| C. No agent: code router picks the tool, LLM only words the answer (or no LLM at all) | 0-1 call | small | keyword rules miss rephrased questions | as the baseline rows (`tools_only`, `m6_rules`), always reported |

Memory options: FAISS `IndexFlatIP` over unit vectors (exact cosine, 1,200 docs, no server) vs a
vector DB server (Qdrant/Chroma) vs SQL filters only. FAISS is enough at this size and is the
library a vector DB uses inside. Embeddings: feature-hashed words + word pairs (`hash-512`, no
download, deterministic in CI) vs `all-MiniLM-L6-v2` (better on paraphrase, needs torch in the
ROS Python). The memory documents are templated sentences, so word overlap is a good similarity.

## Decision (A, FAISS + hash embeddings, MiniLM optional)
- Graph: `router -> plan -> (tools | recall) -> plan ... -> investigator_prepare -> llm_write ->
  check -> repair -> fallback -> finish`. `observations` is a reducer field (nodes return only new
  items, LangGraph appends). `history` is kept per `thread_id` by a `MemorySaver` checkpointer, so
  follow-up questions see earlier answers.
- 8 code tools (`tools.py`) return one line of text + cited event ids; the answer may cite tool
  results (t*), memory hits (m*) and events (e*); the checker treats all three alike (A1-A3).
- Loop guards in code: at most 3 calls, a repeated call turns into `answer`, a planner LLM error
  falls back to the keyword router (counted).
- `past_missions(scope, match)`: FAISS search; `scope=same_link` filters on metadata after the
  vector search (over-fetch, then filter); `match=like_this_mission` adds this mission's
  description to the query, `question_only` uses the question's words.
- Memory = seeds 0-99 (all methods, links); eval = held-out seeds from 100.
- Fallback answer = the first tool's own sentence. With no LLM this is the `tools_only` baseline.

### Multi-agent team (added the same night, Tahnoon asked for several agents)
`build_graph(..., team=True)`: a **supervisor** agent (LLM, enum `trace_analyst | historian |
writer`) hands the question to specialist agents and reads their results:
- **trace_analyst**: its own compiled StateGraph (plan <-> tools), only the 8 trace tools;
- **historian**: its own compiled StateGraph (plan <-> recall), only `past_missions`;
- **writer**: writes the answer behind the checker/repair/fallback guard.
Each specialist is called from a wrapper node that returns only its new observations (a compiled
subgraph added directly as a node would hand back its whole list, and the parent's reducer would
append it twice). Guards in code: each member works at most once, a repeat goes to the writer.
Without an LLM, team and single agent give identical answers on 825 question/run pairs (tested).
Both are eval arms (`m6_agent`, `m6_team`): the team costs one supervisor call per hand-off, and
the table shows whether the split pays for it.

## Consequences
- The agent can now answer counting and look-up questions by citing a tool result, and questions
  about past missions by citing m ids. Every claim still passes the same checker.
- The keyword router and the 25 questions were written by the same person (Claude), so the
  `tools_only` row is an optimistic baseline: it shows tool coverage, not language understanding.
- Measured while building (no LLM, 90 held-out runs, top-3 precision): with "No road unresolved."
  in a document, the question "...ended with an unresolved road" retrieved the wrong missions
  (0.33); writing absent things in other words ("All roads resolved.") raised it to 1.0. Adding
  this mission's description to that query lowered it (0.22-0.26), but "same road statuses as this
  one" needs it (0.98 vs 0.07). Hence the `match` argument. Document and query wording are part of
  the retrieval design.

## Revisit if
- The LLM planner picks the wrong tool on more than 20 % of keyed questions where `tools_only` is
  right: then route by code and keep the LLM for wording only (option C).
- M8 serves a model with tested native tool calling (vLLM): then try option B with `ToolNode`.
- Questions in free operator wording (not the 25 written here) retrieve badly with `hash-512`:
  rebuild the memory with `--embedder minilm`.
