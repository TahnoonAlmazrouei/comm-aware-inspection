# 0013. Train an evidence-request policy on paired counterfactual outcomes

- Status: Accepted for M8 implementation. Laptop training and evaluation pending.
- Date: 2026-12-06

## Decision

Use the **synthetic fixture** with `finish_the_job` (ADR-0007), for both training and evaluation,
to keep the experiment on the decision policy. Offline replay holds seed, link profile, junction
inputs, link RNG streams, and survey RNG streams fixed and forces each legal action once. The
evaluator computes reward in simulated seconds-equivalent:

```text
blocked_entry_s × (correct - 2 × incorrect + reached_P)
    - mission_time_s - seconds_per_byte × bytes_on_link
```

The severity of a wrong confirmation and the value of reaching P are declared design choices.
The time allowance and byte price come from the rover configuration. The simulator charges bytes
on link, including duplicates, and its standard mission time. An attempted request dropped by
blackout contributes zero on-link bytes under this accounting and can still incur waiting time.
Preferences skip exact reward ties. The full audit keeps scores separate from the prompt.
Completions differ only in the Boolean action, with the same neutral reason for both. Conflicting
labels can arise from stochastic outcomes the rover cannot see. Keep both directions and report
the natural imbalance.

Use train seeds 0–99 and one QLoRA pass on Qwen2.5-1.5B-Instruct with TRL: 4-bit NF4, BF16 compute,
batch size 1, gradient accumulation 8, rank 8 adapters, gradient checkpointing and the frozen
adapter-disabled reference. Export only the adapter and metadata. Freeze the adapter before
evaluating seeds 100–199. Base and adapted inference use the same FP16 vLLM server and prompt.
Run the established rule baselines, the untuned base and the new `llm_dpo` row on the same seeds.
Preserve fallback counts. Report which method has the highest mean reward on each link and
include ordinary mission outcomes so changes in time and confirmations remain visible.

## Consequences

The objective compares strategies under assumed simulation prices and reward weights. DPO is
learning from counterfactual labels, with one stochastic replay per action for each train case.
It may learn a strong no-request prior or lose to a simple baseline. No online model latency
is added to the simulator. M7's observer and the assumed reply reliability remain outside this
experiment.

- [TRL 0.23.1 DPOTrainer](https://huggingface.co/docs/trl/v0.23.1/dpo_trainer)
- [Transformers bitsandbytes quantization](https://huggingface.co/docs/transformers/quantization/bitsandbytes)
