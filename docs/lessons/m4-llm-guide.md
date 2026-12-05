# M4 guide: run the LLM arm

## Definition of done (M4)
- [ ] `test_llm_schema.py` passes (your schema + fallback); all `cai_rover` + `cai_eval` tests pass; CI green.
- [ ] `llm_probe.py` shows a real model answer that passes your schema.
- [ ] Full table with the `llm` row (200 held-out seeds, 3 links, both variants) + "LLM arm health" table, fallbacks counted.
- [ ] Rerun gives the identical table (from the answer cache).
- [ ] README: what it is, how to run, results (labelled), limits. CV bullets only from verified results.

## Why (short)
The LLM is one more `METHODS` entry. Everything else (route choice after the reply, scoring) is the
same code, so any difference in the table comes from *when it asks*. Like swapping one player on a
team and keeping the rest: the score difference is that player.

## 1. Install the dependency (once)
```bash
sudo apt install python3-jsonschema    # validates the model's JSON in the rover
```

## 2. Build llama.cpp with CUDA and start the server (once, ~10 min)
RTX 50-series cards need CUDA toolkit **12.8 or newer**. Check first:
```bash
nvcc --version          # want "release 12.8" or higher
nvidia-smi              # driver sees the RTX 5060
```
If `nvcc` is missing or older, stop and tell me the output (plan B: Ollama, ADR-0008).

```bash
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp   # get the llama.cpp source (not our repo)
cd ~/llama.cpp
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120   # 120 = RTX 50 series
cmake --build build --config Release -j 8 --target llama-server
```
If the configure step complains about CURL: `sudo apt install libcurl4-openssl-dev` and rerun it.

Start the server in its own terminal (first start downloads 4.6 GB of TII's Falcon-H1-7B, ADR-0008):
```bash
~/llama.cpp/build/bin/llama-server -hf tiiuae/Falcon-H1-7B-Instruct-GGUF:Q4_K_M \
  -ngl 99 -c 4096 --port 8080
```
- `-ngl 99`: put every layer on the GPU. `-c 4096`: context size (our prompt is ~700 tokens).

**What you should see:** a log ending in something like `server is listening on http://127.0.0.1:8080`.
In another terminal `curl -s localhost:8080/health` prints `{"status":"ok"}`, and `nvidia-smi`
shows roughly 5-6 GB used by llama-server (close Gazebo/RViz first).

## 3. One decision, every step visible
```bash
cd ~/cai_ws && colcon build --packages-select cai_rover cai_eval --cmake-force-configure
source install/setup.bash
ros2 run cai_rover llm_probe.py --obs clear --conf 0.6 --link degraded --no-cache
```
**What you should see:** the system prompt (with your schema inside), the situation JSON, the raw
answer, `== schema: PASS`, the verdict, and what your value-of-evidence rule says for the same
inputs. Try `--obs none`, `--obs clear --conf 0.97`, `--obs blocked --conf 0.7`. Disagreements
with your rule are interesting, not bugs. Note the latency (first call is slower: warm-up).

## 4. The full table
Quick check first (20 seeds, ~1-2 min), then the real one:
```bash
ros2 run cai_eval run_experiments.py --seeds 20 --out ~/cai_runs/m4_quick \
  --methods compact_only fixed_threshold value_of_evidence always_request llm
ros2 run cai_eval run_experiments.py --seeds 200 --out ~/cai_runs/m4 \
  --methods compact_only fixed_threshold value_of_evidence always_request llm
```
The 200-seed run asks the model a few hundred times (guess: 10-30 min with the 7B; unmeasured). Answers are
cached in `~/.cache/cai_llm/answers.jsonl`; **run the same command again**: it should finish in
seconds and print the identical table. That is the reproducibility check.

**What you should see:** the M3 rows unchanged, one `llm` row per link, and an "LLM arm health"
table with fallbacks (want 0) and median latency.

If the server is down, `run_experiments` refuses to start instead of silently filling the row with
fallback decisions.

## 5. Send me
`~/cai_runs/m4/results.md` (paste or upload) and the probe output for one case. I write the README
results section and CV bullets from those numbers only.

Details (optional): client `cai_rover/llm_arm.py` (urllib, no new pip deps); method registered
lazily in `decision.py` (`METHODS['llm']`); counting in `cai_eval/evaluate.py` (`llm_calls`,
`llm_fallbacks`, latencies from the `junction` trace event); env vars `CAI_LLM_URL`, `CAI_LLM_MODEL`,
`CAI_LLM_TIMEOUT_S`, `CAI_LLM_CACHE`. Request format checked against llama.cpp `tools/server`
source (`response_format.json_schema.schema`); not run against a real model on the thread machine.
