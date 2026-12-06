"""Launch one GPU job at a time and record device memory through its lifetime."""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import threading
import time
from urllib.parse import urlsplit

from cai_rover.llm_arm import HttpClient, Settings

BASE_ALIAS = 'm8-base'
ADAPTER_ALIAS = 'm8-dpo'


class VllmClient(HttpClient):
    def payload(self, messages, schema):
        payload = super().payload(messages, schema)
        del payload['cache_prompt']  # vLLM's server disables prefix caching for M8.
        return payload


def smi(*args):
    return subprocess.check_output(['nvidia-smi', '-i', '0', *args], text=True, timeout=5).strip()


def memory_mib():
    return int(smi('--query-gpu=memory.used', '--format=csv,noheader,nounits'))


@contextlib.contextmanager
def gpu_job():
    lock_dir = Path.home() / '.cache' / 'cai_m8'
    lock_dir.mkdir(parents=True, exist_ok=True)
    with (lock_dir / 'gpu0.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        active = smi('--query-compute-apps=pid,process_name', '--format=csv,noheader')
        if any(line.partition(',')[0].strip().isdigit() for line in active.splitlines()):
            raise RuntimeError(f'Stop GPU compute processes before M8: {active}')
        yield


class MemorySampler:
    def __init__(self):
        self.baseline = memory_mib()
        self.peak = self.baseline
        self.samples = 0
        self.error = None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def sample(self):
        while not self.stop.is_set():
            try:
                self.peak = max(self.peak, memory_mib())
                self.samples += 1
            except (ValueError, subprocess.SubprocessError, OSError) as exc:
                self.error = str(exc)
                return
            self.stop.wait(0.2)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()

    def report(self):
        if self.error or not self.samples:
            raise RuntimeError(f'GPU memory sampling failed: {self.error}')
        return {'idle_device_mib': self.baseline, 'peak_device_mib': self.peak,
                'peak_above_idle_mib': self.peak - self.baseline,
                'sample_interval_s': 0.2, 'samples': self.samples}


def gpu_environment():
    return dict(os.environ, CUDA_VISIBLE_DEVICES='0')


def vllm_command(binary, model, port, adapter=None):
    command = [str(binary), 'serve', str(model), '--host', '127.0.0.1', '--port', str(port),
               '--served-model-name', BASE_ALIAS, '--dtype', 'float16', '--max-model-len', '2048',
               '--gpu-memory-utilization', '0.72', '--max-num-seqs', '4', '--enforce-eager',
               '--no-enable-prefix-caching', '--generation-config', 'vllm']
    if adapter:
        command += ['--enable-lora', '--max-lora-rank', '16',
                    '--lora-modules', f'{ADAPTER_ALIAS}={Path(adapter).resolve()}']
    return command


def llama_command(binary, gguf, port):
    return [str(binary), '-m', str(gguf), '--alias', BASE_ALIAS, '--host', '127.0.0.1',
            '--port', str(port), '-ngl', '99', '-c', '8192', '-np', '4']


def client(backend, port, model=BASE_ALIAS):
    cls = VllmClient if backend == 'vllm' else HttpClient
    return cls(Settings(url=f'http://127.0.0.1:{port}/v1', model=model,
                        cache_path='', timeout_s=120, max_tokens=128))


@contextlib.contextmanager
def server(command, http, log_path, seconds=240):
    port = urlsplit(http.s.url).port
    with socket.socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(('127.0.0.1', port)) == 0:
            raise RuntimeError(f'Port {port} already has a listener')
    with Path(log_path).open('w') as log:
        print(json.dumps(command), file=log, flush=True)
        proc = subprocess.Popen(command, env=gpu_environment(), stdout=log,
                                stderr=subprocess.STDOUT, start_new_session=True)
        try:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f'Server exited ({proc.returncode}). See {log_path}')
                ready, _ = http.healthy()
                if ready and http.served_model() == BASE_ALIAS and proc.poll() is None:
                    yield
                    return
                time.sleep(1)
            raise TimeoutError(f'Server did not become ready. See {log_path}')
        finally:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            # A launcher may exit before worker children. Drain its own process group.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
