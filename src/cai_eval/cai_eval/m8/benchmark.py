"""Measure both GPU servers sequentially using the same simulation-derived prompts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import statistics
import subprocess
import time

from jsonschema import Draft202012Validator

from cai_eval.m8.pairs import LABEL, PROMPT_VERSION, benchmark_prompts, digest
from cai_eval.m8.serve import (
    MemorySampler, client, gpu_job, llama_command, server, smi, vllm_command)
from cai_rover.llm_arm import LLMError, parse_decision, response_text
from cai_rover.llm_schema import DECISION_SCHEMA

VALIDATOR = Draft202012Validator(DECISION_SCHEMA)


def measure(http, item):
    key, messages = item
    start = time.perf_counter()
    try:
        reply = http.complete_response(messages, DECISION_SCHEMA)
        decision = parse_decision(response_text(reply), VALIDATOR)['request']
        usage = reply.get('usage') or {}
        return {'key': key, 'request': decision, 'seconds': time.perf_counter() - start,
                'output_tokens': usage.get('completion_tokens')}
    except LLMError as exc:
        return {'key': key, 'seconds': time.perf_counter() - start, 'error': str(exc)}


def phase(http, prompts, concurrency):
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(lambda item: measure(http, item), prompts))
    elapsed = time.perf_counter() - start
    valid = [r for r in results if 'request' in r]
    latencies = sorted(r['seconds'] for r in valid)
    counter = [r['output_tokens'] for r in valid]
    return {
        'concurrency': concurrency, 'requests': len(results), 'valid': len(valid),
        'invalid': len(results) - len(valid), 'p50_s': statistics.median(latencies)
        if latencies else None,
        'p95_s': latencies[math.ceil(0.95 * len(latencies)) - 1] if latencies else None,
        'valid_requests_s': len(valid) / elapsed,
        'valid_output_tokens_s': sum(counter) / elapsed
        if counter and all(isinstance(n, int) for n in counter) else None,
        'wall_s': elapsed, 'results': results,
    }


def agree(a, b):
    left = {r['key']: r['request'] for r in a if 'request' in r}
    right = {r['key']: r['request'] for r in b if 'request' in r}
    shared = left.keys() & right.keys()
    return sum(left[k] == right[k] for k in shared), len(shared)


def display(value):
    return '—' if value is None else f'{value:.3f}'


def markdown(payload):
    lines = ['# M8 serving benchmark', '',
             '**Measured on the laptop GPU.** Workload source is ' + LABEL + '.', '',
             'Both servers used the same training-seed messages. Warm-ups were excluded. '
             'Latency is client wall time for schema-valid completions. p95 is nearest rank. '
             'Invalid responses are counted separately and remain in the throughput time window. '
             'VRAM is peak sampled device usage above the idle reading, including startup. '
             'Both use the Qwen2.5-1.5B-Instruct release with FP16 through the native '
             'formats of each engine. Engine settings are in benchmark.json.', '',
             '| Server | Concurrency | Valid / total | p50 (s) | p95 (s) | Valid req/s '
             '| Valid output tok/s | Peak above idle (MiB) |',
             '|---|---:|---:|---:|---:|---:|---:|---:|']
    for backend, result in payload['servers'].items():
        for p in result['phases']:
            lines.append(f'| {backend} | {p["concurrency"]} | {p["valid"]}/{p["requests"]} | '
                         f'{display(p["p50_s"])} | {display(p["p95_s"])} | '
                         f'{display(p["valid_requests_s"])} | '
                         f'{display(p["valid_output_tokens_s"])} | '
                         f'{result["memory"]["peak_above_idle_mib"]} |')
    lines.append('')
    for c, a in payload['agreement'].items():
        lines.append(f'- At concurrency {c}, same action on {a["same"]}/{a["both_valid"]} '
                     f'jointly valid prompts (out of {a["total"]} paired prompts).')
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for option in ('vllm', 'llama', 'model', 'gguf', 'out'):
        ap.add_argument('--' + option, required=True, type=Path)
    ap.add_argument('--port', type=int, default=8082)
    args = ap.parse_args()
    for path in (args.vllm, args.llama, args.model / 'config.json', args.gguf):
        if not path.is_file():
            ap.error(f'Missing {path}')
    args.out.mkdir(parents=True, exist_ok=True)
    if (args.out / 'benchmark.json').exists():
        ap.error('Use a fresh output directory to preserve the previous benchmark')
    prompts = list(benchmark_prompts())
    versions = {}
    commands = {
        'llama.cpp': llama_command(args.llama.resolve(), args.gguf.resolve(), args.port),
        'vllm': vllm_command(args.vllm.resolve(), args.model.resolve(), args.port),
    }
    for backend, command in commands.items():
        version = subprocess.run([command[0], '--version'], check=True, capture_output=True,
                                 text=True, timeout=90)
        versions[backend] = (version.stdout + version.stderr).strip()
    payload = {'label': 'measured', 'workload_label': LABEL, 'prompt_version': PROMPT_VERSION,
               'prompts': [{'key': k, 'messages': m} for k, m in prompts],
               'gpu': smi('--query-gpu=name,driver_version,memory.total', '--format=csv,noheader'),
               'gguf_sha256': digest(args.gguf), 'model_path': str(args.model.resolve()),
               'servers': {}, 'agreement': {}}
    for backend, command in commands.items():
        print(f'Measuring {backend}', flush=True)
        http = client(backend, args.port)
        with gpu_job(), MemorySampler() as memory:
            with server(command, http, args.out / f'{backend}.log'):
                for item in prompts[:3]:
                    warm = measure(http, item)
                    if 'error' in warm:
                        raise RuntimeError(f'{backend} warm-up failed: {warm["error"]}')
                phases = [phase(http, prompts, c) for c in (1, 4)]
        payload['servers'][backend] = {'command': command, 'version': versions[backend],
                                      'memory': memory.report(), 'phases': phases}
        (args.out / f'{backend}.json').write_text(
            json.dumps(payload['servers'][backend], indent=2) + '\n')
    for a, b in zip(*(x['phases'] for x in payload['servers'].values())):
        same, valid = agree(a['results'], b['results'])
        payload['agreement'][str(a['concurrency'])] = {
            'same': same, 'both_valid': valid, 'total': len(prompts)}
    (args.out / 'benchmark.json').write_text(json.dumps(payload, indent=2) + '\n')
    print(markdown(payload), end='')
    (args.out / 'benchmark.md').write_text(markdown(payload))


if __name__ == '__main__':
    main()
