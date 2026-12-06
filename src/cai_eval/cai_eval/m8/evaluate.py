"""Evaluate frozen M8 policies once on the fixed held-out mission suite."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import statistics

from cai_eval.m8.benchmark import measure
from cai_eval.m8.pairs import (
    HOLDOUT, LABEL, PROMPT_VERSION, VARIANT, benchmark_prompts, digest, reward)
from cai_eval.m8.serve import (
    ADAPTER_ALIAS, BASE_ALIAS, MemorySampler, client, gpu_job, server, vllm_command)
from cai_eval.run_experiments import LINKS, METHODS, markdown, run_all
from cai_rover.decision import RoverConfig
from cai_rover.llm_arm import AnswerCache, LLMArm
from cai_rover.llm_schema import DECISION_SCHEMA, fallback

BASE = 'llm_base'
DPO = 'llm_dpo'


def arm(http, cache_path, identity):
    return LLMArm(http, DECISION_SCHEMA, fallback, AnswerCache(str(cache_path)),
                  model=identity, prompt_version=PROMPT_VERSION)


def grouped_reward(out, rows):
    """Apply the same reward to held-out traces, without changing mission scoring."""
    from cai_eval.evaluate import score

    cfg = RoverConfig()
    by_link = defaultdict(list)
    for r in rows:
        traces = out / 'traces' / VARIANT / r['method'] / r['link']
        values = []
        for seed in HOLDOUT:
            run = json.loads((traces / f'seed_{seed}.json').read_text())
            values.append(reward(score(run), cfg))
        r['mean_reward_sim_s'] = statistics.mean(values)
        by_link[r['link']].append(r)
    return by_link


def report(rows, by_link):
    lines = [markdown(rows, len(HOLDOUT), VARIANT, LABEL),
             '#### LLM arms', '',
             'Both arms use Qwen2.5-1.5B-Instruct, m4-v1 and the same vLLM server. '
             'LLM + DPO adds the frozen adapter. Model latency is excluded from simulated mission '
             'time. Fixed-threshold fallback counts are shown separately.', '',
             '| Link | Arm | Calls | Fallbacks |', '|---|---|---:|---:|']
    for row in rows:
        if row['method'] in (BASE, DPO):
            name = 'LLM + DPO' if row['method'] == DPO else 'LLM base'
            lines.append(f'| {row["link"]} | {name} | {row["llm_calls"]} | '
                         f'{row["llm_fallbacks"]} |')
    lines.extend(['', '#### Reward on held-out seeds', '',
                  'Reward is simulated in seconds-equivalent. Higher is better. '
                  'These comparisons are descriptive.', '',
                  '| Link | Best method(s) | Best mean reward | Base mean | DPO mean |',
                  '|---|---|---:|---:|---:|'])
    for link, group in by_link.items():
        best = max(r['mean_reward_sim_s'] for r in group)
        winners = ', '.join(r['method'] for r in group if abs(r['mean_reward_sim_s'] - best) < 1e-9)
        means = {r['method']: r['mean_reward_sim_s'] for r in group}
        lines.append(f'| {link} | {winners} | {best:.3f} | '
                     f'{means[BASE]:.3f} | {means[DPO]:.3f} |')
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for option in ('vllm', 'model', 'trained', 'out'):
        ap.add_argument('--' + option, required=True, type=Path)
    ap.add_argument('--port', type=int, default=8082)
    args = ap.parse_args()
    model = args.model.resolve()
    adapter = args.trained / 'adapter'
    training = json.loads((args.trained / 'training.json').read_text())
    if training.get('base_model') != str(model) or training['data'].get(
            'training_seed_range_inclusive') != [0, 99]:
        ap.error('Adapter must come from the designated base and training split')
    args.out.mkdir(parents=True, exist_ok=True)
    if (args.out / 'results.md').exists():
        ap.error('Held-out results already exist. Preserve the completed evaluation.')
    identity = {'model': str(model), 'training_manifest_sha256': digest(args.trained / 'training.json'),
                'adapter_sha256': digest(adapter / 'adapter_model.safetensors'),
                'adapter_config_sha256': digest(adapter / 'adapter_config.json'),
                'seed_range_inclusive': [100, 199], 'prompt_version': PROMPT_VERSION,
                'label': LABEL, 'variant': VARIANT}
    plan = args.out / 'plan.json'
    if plan.exists() and json.loads(plan.read_text()) != identity:
        ap.error('Evaluation output belongs to a different model, adapter, or split')
    command = vllm_command(args.vllm.resolve(), model, args.port, adapter)
    base_client = client('vllm', args.port, BASE_ALIAS)
    dpo_client = client('vllm', args.port, ADAPTER_ALIAS)
    with gpu_job(), MemorySampler() as memory:
        if (args.out / 'results.md').exists():
            ap.error('Held-out results already exist')
        if plan.exists() and json.loads(plan.read_text()) != identity:
            ap.error('Evaluation output belongs to a different run')
        plan.write_text(json.dumps(identity, indent=2) + '\n')
        with server(command, base_client, args.out / 'vllm-eval.log'):
            for http in (base_client, dpo_client):
                trial = measure(http, next(benchmark_prompts()))
                if 'error' in trial:
                    raise RuntimeError(f'{http.s.model} warm-up failed: {trial["error"]}')
            policies = {
                BASE: arm(base_client, args.out / 'base-cache.jsonl', str(model)),
                DPO: arm(dpo_client, args.out / 'adapter-cache.jsonl', identity['adapter_sha256']),
            }
            rows = run_all(list(HOLDOUT), [*METHODS, BASE, DPO], LINKS, str(args.out),
                           VARIANT, policies=policies)
    for method in (BASE, DPO):
        runs = [r for r in rows if r['method'] == method]
        if sum(r['llm_fallbacks'] for r in runs) == sum(r['llm_calls'] for r in runs):
            raise RuntimeError(f'{method} produced no usable held-out decisions; see traces and log')
    for row in rows:
        row['observer'] = 'fixture'
    group = grouped_reward(args.out, rows)
    with (args.out / 'results.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=sorted({key for row in rows for key in row}))
        writer.writeheader()
        writer.writerows(rows)
    (args.out / 'runtime.json').write_text(json.dumps(
        {'label': 'measured (evaluation server device memory)', 'memory': memory.report(),
         'command': command}, indent=2) + '\n')
    report_path = args.out / 'results.md'
    pending = args.out / 'results.md.tmp'
    pending.write_text(report(rows, group))
    pending.replace(report_path)
    print(f'Wrote {report_path} and results.csv')


if __name__ == '__main__':
    main()
