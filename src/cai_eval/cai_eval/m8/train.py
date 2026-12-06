"""Train a QLoRA DPO adapter on the fixed M8 counterfactual training split."""
import argparse
from collections import Counter
from importlib.metadata import version
import json
import os
from pathlib import Path
import time

from cai_eval.m8.pairs import LABEL, PROMPT_VERSION, REWARD_VERSION, digest
from cai_eval.m8.serve import MemorySampler, gpu_job


def validated_pairs(path):
    meta = json.loads((path / 'pairs-summary.json').read_text())
    if (meta['label'], meta['reward_version'], meta['prompt_version'],
        meta['training_seed_range_inclusive'], meta['observer']) != (
            LABEL, REWARD_VERSION, PROMPT_VERSION, [0, 99], 'fixture'):
        raise ValueError('Expected the M8 synthetic-fixture training split and reward')
    file = path / 'pairs.jsonl'
    if digest(file) != meta['pairs_sha256'] or digest(path / 'audit.jsonl') != meta['audit_sha256']:
        raise ValueError('Preference or audit file does not match its manifest')
    audits = [json.loads(line) for line in (path / 'audit.jsonl').read_text().splitlines()]
    from cai_eval.run_experiments import LINKS
    keys = Counter((r['seed'], r['link']) for r in audits)
    if keys != Counter((seed, link) for seed in range(100) for link in LINKS):
        raise ValueError('Expected exactly one counterfactual replay pair for each training case')
    if not all(meta['counts'].get(k, 0) for k in ('request', 'proceed')):
        raise ValueError('Training requires non-tied preferences in both directions')
    return file, meta


def train(args, pair_file):
    import torch
    from datasets import load_dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import DPOConfig, DPOTrainer

    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError('M8 training requires a CUDA GPU with BF16 support')
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    data = load_dataset('json', data_files=str(pair_file), split='train')
    # Avoid cutting off the action token and silently training on truncated completions.
    for row in data:
        for label in ('chosen', 'rejected'):
            tokens = tokenizer.apply_chat_template(row['prompt'] + row[label], tokenize=True)
            if len(tokens) > 1024:
                raise ValueError(f'Training example exceeds 1024 tokens: {len(tokens)}')
    quantization = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4',
                                      bnb_4bit_use_double_quant=True,
                                      bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(
        args.model, quantization_config=quantization, device_map={'': 0},
        torch_dtype=torch.bfloat16)
    model.config.use_cache = False
    # TRL uses the same frozen base with adapters disabled for the DPO reference.
    config = DPOConfig(output_dir=str(args.out / 'training'), seed=42, data_seed=42,
                       bf16=True, per_device_train_batch_size=1, gradient_accumulation_steps=8,
                       gradient_checkpointing=True,
                       gradient_checkpointing_kwargs={'use_reentrant': False},
                       optim='paged_adamw_8bit', learning_rate=5e-5, beta=0.1,
                       num_train_epochs=1, max_length=1024, logging_steps=5,
                       max_prompt_length=896, save_strategy='no', report_to='none')
    lora = LoraConfig(r=8, lora_alpha=16, lora_dropout=0.0, bias='none',
                      target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj'],
                      task_type='CAUSAL_LM')
    # Even though full sequences fit, TRL also has a separate prompt limit.
    for prompt in data['prompt']:
        if len(tokenizer.apply_chat_template(prompt, add_generation_prompt=True,
                                             tokenize=True)) > config.max_prompt_length:
            raise ValueError('Training prompt would be truncated')
    trainer = DPOTrainer(model=model, args=config, train_dataset=data,
                         processing_class=tokenizer, peft_config=lora)
    result = trainer.train()
    trainer.save_model(str(args.out / 'adapter'))
    return {'training_pairs': len(data), 'metrics': result.metrics,
            'cuda_peak_allocated_mib': torch.cuda.max_memory_allocated() / 2**20,
            'versions': {p: version(p) for p in (
                'torch', 'transformers', 'trl', 'peft', 'bitsandbytes', 'datasets')}}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for option in ('model', 'pairs', 'out'):
        ap.add_argument('--' + option, required=True, type=Path)
    args = ap.parse_args()
    if (args.out / 'adapter').exists() or (args.out / 'training.json').exists():
        ap.error('Use a fresh output directory; the adapter is immutable for evaluation')
    args.model = args.model.resolve()
    pair_file, meta = validated_pairs(args.pairs)
    args.out.mkdir(parents=True, exist_ok=True)
    os.environ['CUDA_VISIBLE_DEVICES'] = '0'
    begin = time.monotonic()
    with gpu_job(), MemorySampler() as memory:
        result = train(args, pair_file)
    summary = {'label': 'measured (training runtime and memory)', 'data': meta,
               'base_model': str(args.model), 'wall_s': time.monotonic() - begin,
               'memory': memory.report(), **result}
    (args.out / 'training.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
