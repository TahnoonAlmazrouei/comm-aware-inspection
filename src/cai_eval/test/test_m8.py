import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cai_eval.m8.benchmark import agree
from cai_eval.m8.pairs import completion, pair, replay, reward, write_data
from cai_eval.m8.serve import VllmClient, vllm_command
from cai_eval.m8.train import validated_pairs
from cai_eval.run_experiments import run_all
from cai_rover.decision import RoverConfig
from cai_rover.llm_arm import HttpClient, Settings
from cai_rover.llm_schema import DECISION_SCHEMA


class TestM8(unittest.TestCase):
    def test_training_manifest_contains_only_training_seeds(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            meta = write_data(out)
            data_file, _ = validated_pairs(out)
            rows = [json.loads(line) for line in data_file.read_text().splitlines()]
            self.assertEqual(len(rows), meta['counts']['request'] + meta['counts']['proceed'])
            self.assertEqual(sum(meta['counts'].values()), 300)
            for row in rows:
                self.assertEqual(set(row), {'prompt', 'chosen', 'rejected'})
                chosen = json.loads(row['chosen'][0]['content'])
                rejected = json.loads(row['rejected'][0]['content'])
                self.assertEqual(chosen['reason'], rejected['reason'])
                self.assertIsNot(chosen['request'], rejected['request'])
        with self.assertRaisesRegex(ValueError, '0–99'):
            pair(100, 'good')

    def test_counterfactual_changes_action_and_keeps_junction_state(self):
        ask, a = replay(1, 'good', True)
        skip, b = replay(1, 'good', False)
        self.assertEqual(ask, skip)
        self.assertEqual((a['requests'], b['requests']), (1, 0))
        self.assertGreater(a['request_bytes'], b['request_bytes'])
        candidate, audit = pair(1, 'good')
        delta = reward(a, RoverConfig()) - reward(b, RoverConfig())
        self.assertAlmostEqual(audit['reward_delta_s'], delta, places=5)
        if candidate:
            self.assertEqual(candidate['chosen'], completion(delta > 0))

    def test_custom_policy_uses_normal_scoring_and_counts_fallbacks(self):
        def policy(x, cfg):
            return {'request': True, 'why': 'test', 'llm_fallback': True}
        rows = run_all([100, 101], ['compact_only', 'llm_dpo'], ['good'],
                       policies={'llm_dpo': policy})
        self.assertEqual(rows[0]['requests'], 0)
        self.assertEqual(rows[1]['method'], 'llm_dpo')
        self.assertEqual([rows[1][k] for k in ('requests', 'llm_calls', 'llm_fallbacks')], [2] * 3)

    def test_backend_transport_and_jointly_valid_agreement(self):
        llama = HttpClient(Settings()).payload([], DECISION_SCHEMA)
        vllm = VllmClient(Settings()).payload([], DECISION_SCHEMA)
        self.assertIs(llama.pop('cache_prompt'), False)
        self.assertEqual(vllm, llama)
        args = vllm_command('vllm', 'checkpoint', 8082, '/tmp/adapter')
        self.assertIn('--enable-lora', args)
        self.assertIn('m8-dpo=/tmp/adapter', args)
        a = [{'key': 'both', 'request': True}, {'key': 'bad', 'error': 'timeout'}]
        b = [{'key': 'both', 'request': False}, {'key': 'bad', 'request': False}]
        self.assertEqual(agree(a, b), (0, 1))
