# 0012. Compare vLLM and llama.cpp on the same decision workload

- Status: Accepted for M8 implementation. Laptop measurements pending.
- Date: 2026-12-06

## Decision

Reuse ADR-0008's `RequestInputs`, `m4-v1` prompt, JSON schema and validation. vLLM uses the
same OpenAI-compatible client without llama.cpp's `cache_prompt` field. An offline harness
starts and stops each server on GPU 0 and refuses to start while a compute process is active.

M8 uses Qwen2.5-1.5B-Instruct revision `989aa79` on **both** servers. Falcon-H1-7B at FP16 cannot
fit in 8 GB on weights alone. vLLM lists Falcon-H1 support, but the existing Q4 GGUF has no
verified vLLM fit on this laptop and vLLM documents GGUF as experimental. A small common FP16
checkpoint with official HF weights for vLLM and the Qwen-published FP16 GGUF
(revision `91cad51`) for llama.cpp keeps the model family and target precision comparable.
The publishers provide separate artifacts. Exact tensor or template parity was not verified. This choice does
not establish that Falcon cannot run with a different vLLM quantization. M4's Falcon results
remain separate.

Measure sequential and four-client traffic using the same 60 prompts from fixture seeds 0–19.
Exclude warm-ups, disable prefix caching, use temperature 0, and count schema failures.
Report client p50/p95, valid requests/s and output tokens/s when reported, device VRAM peak
above idle, and request/no-request agreement with its jointly valid denominator. Keep client
failures in throughput wall time. Log model revision, server builds and arguments. Engine-native
template, kernels, and allocation behavior are part of the comparison.

## Consequences

This is a **measured laptop-serving configuration** on a **simulation-derived workload**.
VRAM is sampled device usage, including startup and server reservation. Peak is approximate.
There is one run per engine in a fixed order, with three warm-ups per engine. These settings
and results do not establish which engine is faster on a different model, GPU, or workload.

- [vLLM 0.10.2 serving CLI](https://docs.vllm.ai/en/v0.10.2/cli/serve.html)
- [vLLM 0.10.2 supported models](https://docs.vllm.ai/en/v0.10.2/models/supported_models.html)
- [Official Qwen FP16 GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51)
- [vLLM GGUF](https://docs.vllm.ai/en/latest/features/quantization/gguf/)
