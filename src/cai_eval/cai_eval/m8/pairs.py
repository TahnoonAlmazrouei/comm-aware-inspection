"""Build training-only preferences by replaying both actions in the fixture fast loop."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from cai_eval.evaluate import score
from cai_eval.mission import run_mission
from cai_eval.run_experiments import LINKS
from cai_rover.decision import RoverConfig
from cai_rover.llm_arm import build_messages
from cai_rover.llm_schema import DECISION_SCHEMA

TRAIN = range(100)
HOLDOUT = range(100, 200)
VARIANT = 'finish_the_job'
PROMPT_VERSION = 'm4-v1'
FIXED_REASON = 'Based on the current evidence and request cost.'
REWARD_VERSION = 'm8-seconds-v1'
LABEL = 'simulated (fast loop, synthetic fixture, scripted motion, assumed links)'


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def reward(s, cfg):
    # A correct label and reaching P each earn one blocked-entry allowance; a wrong
    # confirmation costs two allowances. Lower elapsed time and fewer link bytes win.
    return (cfg.blocked_entry_s() * (s['correct'] - 2 * s['incorrect'] + s['reached_p'])
            - s['mission_time_s'] - s['bytes'] * cfg.seconds_per_byte)


def replay(seed, link, action, cfg=RoverConfig()):
    seen = []

    def force(x, _cfg):
        seen.append(x)
        return {'request': action, 'why': 'M8 counterfactual replay'}

    run = run_mission(seed, link, 'always_request' if action else 'compact_only',
                      cfg=cfg, variant=VARIANT, policy=force)
    if len(seen) != 1:
        raise RuntimeError(f'Expected one junction decision, got {len(seen)}')
    return seen[0], score(run)


def completion(action):
    content = json.dumps({'reason': FIXED_REASON, 'request': action})
    return [{'role': 'assistant', 'content': content}]


def pair(seed, link, cfg=RoverConfig()):
    if seed not in TRAIN:
        raise ValueError('Preference pairs must use seeds 0–99')
    ask_x, ask = replay(seed, link, True, cfg)
    skip_x, skip = replay(seed, link, False, cfg)
    if ask_x != skip_x:
        raise RuntimeError(f'Counterfactual states differ: seed {seed}, {link}')
    diff = reward(ask, cfg) - reward(skip, cfg)
    preferred = None if abs(diff) < 1e-9 else diff > 0
    messages = build_messages(ask_x, DECISION_SCHEMA, PROMPT_VERSION)
    audit = {'seed': seed, 'link': link, 'preferred_request': preferred,
             'request_score': ask, 'proceed_score': skip, 'reward_delta_s': round(diff, 6)}
    if preferred is None:
        return None, audit
    return {'prompt': messages, 'chosen': completion(preferred),
            'rejected': completion(not preferred)}, audit


def benchmark_prompts():
    """Fixed prompts from training seeds; outcome scores are never included."""
    for seed in range(20):
        for link in LINKS:
            x, _ = replay(seed, link, False)
            yield f'{seed}/{link}', build_messages(x, DECISION_SCHEMA, PROMPT_VERSION)


def write_data(out):
    out.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    prompt_votes = {}
    with (out / 'pairs.jsonl').open('w') as training, (out / 'audit.jsonl').open('w') as audit:
        for seed in TRAIN:
            for link in LINKS:
                row, meta = pair(seed, link)
                audit.write(json.dumps(meta) + '\n')
                pref = meta['preferred_request']
                counts['tie' if pref is None else 'request' if pref else 'proceed'] += 1
                if row:
                    training.write(json.dumps(row) + '\n')
                    key = json.dumps(row['prompt'], sort_keys=True)
                    prompt_votes.setdefault(key, set()).add(pref)
    metadata = {'label': LABEL, 'reward_version': REWARD_VERSION,
                'training_seed_range_inclusive': [0, 99], 'prompt_version': PROMPT_VERSION,
                'variant': VARIANT, 'observer': 'fixture', 'counts': dict(counts),
                'unique_prompts': len(prompt_votes),
                'conflicting_prompt_groups': sum(len(v) > 1 for v in prompt_votes.values()),
                'pairs_sha256': digest(out / 'pairs.jsonl'),
                'audit_sha256': digest(out / 'audit.jsonl')}
    (out / 'pairs-summary.json').write_text(json.dumps(metadata, indent=2) + '\n')
    return metadata


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    print(json.dumps(write_data(args.out), indent=2))


if __name__ == '__main__':
    main()
