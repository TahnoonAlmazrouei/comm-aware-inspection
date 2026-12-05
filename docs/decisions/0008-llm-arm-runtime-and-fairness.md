# 0008. LLM arm: local runtime, model, and what makes the comparison fair

- Status: Accepted (M4, Tahnoon chose Falcon-H1-7B on 5 Dec)
- Date: 2026-12-05

## Context
The LLM arm decides only "request evidence or not" at J, from the same `RequestInputs` as the other
methods (milestones.md, M4). It must run locally on the laptop (RTX 5060, 8 GB VRAM, 16 GB RAM),
answer in schema-valid JSON, and fall back in a counted way. One row in the results table.
About 1,200 decisions per full run (200 seeds x 3 links x 2 variants; many repeat and are cached).

## Options considered (runtime + model)
| Option | Cost | Effort | Failure modes | When it makes sense |
|---|---|---|---|---|
| llama.cpp `llama-server` + Falcon-H1-3B-Instruct Q4_K_M (1.9 GB, TII's own, hybrid attention + Mamba) | free; ~2.5 GB VRAM | build with CUDA (~10 min), one command to serve | CUDA toolkit too old for the RTX 50 series (needs 12.8+); newer architecture, so a stale llama.cpp build will not load it; 3B may reason weakly about numbers | now: you know llama.cpp from the Jetson, JSON-schema grammar is built in, and the model is the target lab's own |
| **llama.cpp + Falcon-H1-7B-Instruct Q4_K_M (4.6 GB, TII's own)** | free; ~5.5 GB VRAM, tight next to Gazebo (not needed: the fast loop has no Gazebo) | same | ~2x slower per answer than 3B | the decision needs arithmetic-style reasoning about probabilities and costs; a bigger model is the better first bet |
| llama.cpp + Qwen3-4B-Instruct-2507 Q4_K_M (2.5 GB) | free; ~3 GB VRAM | same | stronger on math benchmarks (publisher numbers), but not TII's model | as a second model row later, same prompt |
| vLLM + Qwen3-4B (AWQ) | free; 8 GB is tight with its KV-cache pre-allocation | PyTorch + vLLM wheels for Blackwell; 1-2 h if it goes wrong | install breaks at 3 AM; nothing learned for the row | M8, when serving throughput is the topic (planned) |
| Ollama + same model | free | 5 min | less control over sampling and grammar; less to show | if the llama.cpp build fails tonight |

All three expose an OpenAI-compatible `/v1/chat/completions` with `response_format: json_schema`,
so the client (`llm_arm.py`) does not change: switching is a URL (`CAI_LLM_URL`).

## Decision
llama.cpp `llama-server`, Falcon-H1-7B-Instruct Q4_K_M (`tiiuae/Falcon-H1-7B-Instruct-GGUF`),
temperature 0, seed 0, prompt cache off. (TII suggests temperature 0.1 for Falcon-H1; we use 0 so
the same prompt gives the same answer; the cache makes it repeatable either way.)
Falcon-H1R-7B (reasoning) is excluded: it writes long "thinking" before answering, which costs
seconds per decision and fights the JSON grammar.

## Fairness rules (part of this ADR, not up for tuning after seeing results)
1. The LLM sees exactly what the value-of-evidence rule sees (belief, link numbers, costs), in plain
   names. It does **not** see the rule's computed value/cost, and not the link profile name
   (the rover cannot know "blackout"; it only has nominal numbers).
2. One prompt version (`PROMPT_VERSION = m4-v1`), written before the first full run. If it changes,
   the version changes and the table says which version produced it.
3. Same held-out seeds (100-299) as M3. No prompt tuning on them; tuning, if any, uses seeds 0-99.
4. Every fallback is counted per link in the "LLM arm health" table.
5. LLM latency is measured and reported, but **not added to mission time** in the fast loop (the
   other methods also decide in zero sim time). Stated next to the table.
6. Answers are cached by (prompt, model file, schema): reruns give identical tables.

## Consequences
- CI never needs a GPU: `llm` is not in the default method list; plumbing tests use a fake server.
- A weak small model is a valid result, reported plainly.

## Revisit if
The llama.cpp CUDA build fails (use Ollama), fallbacks exceed ~5 % on any link (fix the
schema/prompt on seeds 0-99, bump the prompt version), or latency matters to the claim (then
charge it to mission time and report both).
