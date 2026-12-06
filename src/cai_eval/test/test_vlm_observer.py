"""M7 observer: report mapping, fast-loop integration, and the whole offline pipeline on fakes.

The pipeline test draws simple frames (grey road, brown bar if blocked), serves a fake VLM over
HTTP that reports P(yes) from brown pixels (overconfident on purpose), then runs vlm_observe ->
vlm_calibrate -> run_experiments --observer vlm. No Gazebo, no GPU.
"""
import importlib.util
import json
import math
import os
import random
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import base64
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from cai_bringup.debris import place_debris
from cai_eval.calibration import Calibrator
from cai_eval.evaluate import score
from cai_eval.fixture import OBS_BLOCKED, OBS_CLEAR, OBS_UNCERTAIN
from cai_eval.mission import FIXTURE_LABEL, run_mission
from cai_eval.vlm_observer import VlmObserver, VlmTable, key, to_report

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_to_report():
    assert to_report(None) == (OBS_UNCERTAIN, 0.5)
    assert to_report(0.55)[0] == OBS_UNCERTAIN
    assert to_report(0.9) == (OBS_BLOCKED, 0.9)
    assert to_report(0.02) == (OBS_CLEAR, 0.98)
    assert to_report(1.0)[1] == 0.99


def table(entries, method='none'):
    return VlmTable(entries, Calibrator(method, {'T': 2.0} if method == 'temperature' else {}))


def test_observer_walks_through_passes_and_reuses_frames():
    e = {key(1, 'route_a', 'survey', k): {'p_raw': p, 'fallback': False}
         for k, p in enumerate([0.9, 0.1, 0.95, 0.05])}
    e[key(1, 'route_a', 'focused', 0)] = {'p_raw': 0.5, 'fallback': True}
    obs = VlmObserver(1, table(e))
    got = [obs.survey('route_a')[0] for _ in range(5)]
    assert got == [OBS_BLOCKED, OBS_CLEAR, OBS_BLOCKED, OBS_CLEAR, OBS_BLOCKED]
    assert obs.focused('route_a') == (OBS_UNCERTAIN, 0.5)


def test_temperature_softens_confidence():
    e = {key(1, 'route_a', 'survey', 0): {'p_raw': 0.99, 'fallback': False}}
    assert table(e, 'temperature').p_blocked(1, 'route_a', 'survey', 0) < 0.95


def test_fixture_path_unchanged_and_vlm_path_labelled():
    run = run_mission(3, 'good', 'value_of_evidence')
    assert run['label'] == FIXTURE_LABEL and run['observer'] == 'fixture'
    e = {}
    for r in ('route_a', 'route_b'):
        blocked = place_debris(3)['routes'][r]['blocked']
        for k in range(4):
            e[key(3, r, 'survey', k)] = {'p_raw': 0.97 if blocked else 0.03, 'fallback': False}
        for k in range(2):
            e[key(3, r, 'focused', k)] = {'p_raw': 0.97 if blocked else 0.03, 'fallback': False}
    run = run_mission(3, 'good', 'value_of_evidence', observer=table(e))
    assert run['observer'] == 'vlm' and 'VLM' in run['label']
    s = score(run)
    assert s['incorrect'] == 0


ROBOT_SIDE = ['cai_eval/vlm_observer.py', 'cai_eval/vlm_client.py', 'cai_eval/degrade.py',
              'scripts/vlm_observe.py']


def test_observer_side_never_reads_truth():
    for p in ROBOT_SIDE:
        code = open(os.path.join(PKG, p)).read()
        for word in ('place_debris', 'ground_truth', 'cai_bringup.debris', "['blocked']"):
            assert word not in code, f'{p} mentions {word}'


# ------------------------------------------------------------------ pipeline on fakes
def fake_frame(seed, route):
    rng = random.Random(f'{seed}{route}')
    img = Image.new('RGB', (320, 240), (128, 128, 128))
    d = ImageDraw.Draw(img)
    if place_debris(seed)['routes'][route]['blocked']:
        x = rng.randint(50, 260)
        d.rectangle([x, 70, x + 12, 170], fill=(89, 51, 25))
    for _ in range(rng.randint(0, 2)):
        x, y = rng.randint(25, 295), rng.choice([75, 155])
        d.rectangle([x, y, x + 18, y + 18], fill=(89, 51, 25))
    return img


class FakeVlm(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"status":"ok"}')

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        url = body['messages'][0]['content'][0]['image_url']['url']
        a = np.asarray(Image.open(io.BytesIO(base64.b64decode(url.split(',', 1)[1]))), float)
        brown = ((a[..., 0] - a[..., 2]) > 25).mean()
        p = 1 / (1 + math.exp(-400 * (brown - 0.012)))     # overconfident on purpose
        p = min(max(p, 1e-6), 1 - 1e-6)
        tops = [{'token': 'yes', 'logprob': math.log(p)}, {'token': 'no', 'logprob': math.log(1 - p)}]
        out = json.dumps({'choices': [{'message': {'content': 'yes' if p > .5 else 'no'},
                                       'logprobs': {'content': [{'token': 'x', 'logprob': 0,
                                                                 'top_logprobs': tops}]}}]})
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(out.encode())


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(PKG, 'scripts', f'{name}.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def fake_server(monkeypatch):
    srv = HTTPServer(('127.0.0.1', 0), FakeVlm)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv('CAI_VLM_URL', f'http://127.0.0.1:{srv.server_port}/v1')
    yield
    srv.shutdown()


def test_offline_pipeline_end_to_end(tmp_path, fake_server):
    frames = tmp_path / 'frames'
    for s in range(10):
        for r in ('route_a', 'route_b'):
            (frames / f'seed_{s}').mkdir(parents=True, exist_ok=True)
            fake_frame(s, r).save(frames / f'seed_{s}' / f'{r}.png')
    obs = tmp_path / 'vlm_obs.jsonl'
    load_script('vlm_observe').main(['--frames', str(frames), '--seeds', '0', '10',
                                     '--out', str(obs), '--save-examples', '1'])
    rows = [json.loads(x) for x in open(obs)]
    assert len(rows) == 10 * 2 * 6 and not any(r['fallback'] for r in rows)
    # resumable: a second run asks nothing new
    load_script('vlm_observe').main(['--frames', str(frames), '--seeds', '0', '10',
                                     '--out', str(obs)])
    assert len(open(obs).readlines()) == len(rows)

    load_script('vlm_calibrate').main(['--obs', str(obs), '--out', str(tmp_path),
                                       '--calib-seeds', '0', '7'])
    t = json.load(open(tmp_path / 'vlm_table.json'))
    assert 'blocked' not in json.dumps(t['entries'])           # answers only, no labels
    assert (tmp_path / 'calibration.md').read_text().count('VLM calibrated') >= 3

    from cai_eval.run_experiments import main as run
    out = tmp_path / 'table'
    run(['--observer', 'vlm', '--vlm-table', str(tmp_path / 'vlm_table.json'),
         '--first-seed', '7', '--seeds', '3', '--links', 'good', '--out', str(out),
         '--methods', 'compact_only', 'fixed_threshold', 'value_of_evidence'])
    md = (out / 'results.md').read_text()
    assert 'zero-shot VLM' in md and 'synthetic observations' not in md
