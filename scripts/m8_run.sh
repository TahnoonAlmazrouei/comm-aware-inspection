#!/usr/bin/env bash
set -euo pipefail

repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
out="${CAI_M8_OUT:-$HOME/cai_runs/m8}"
models="${CAI_M8_MODELS:-$HOME/models/cai-m8}"
llama="${CAI_M8_LLAMA:-$HOME/llama.cpp}"
train_env="$HOME/.venvs/cai-m8-train"
serve_env="$HOME/.venvs/cai-m8-vllm"
model="$models/qwen2.5-1.5b-instruct-989aa79"
gguf_dir="$models/qwen2.5-1.5b-instruct-gguf-91cad51"
gguf="$gguf_dir/qwen2.5-1.5b-instruct-fp16.gguf"
export PYTHONPATH="$repo/src/cai_eval:$repo/src/cai_rover:$repo/src/cai_bringup${PYTHONPATH:+:$PYTHONPATH}"

case "${1:-}" in
  prepare)
    if ! command -v uv >/dev/null 2>&1; then
      printf '%s\n' 'Install uv using the link in docs/lessons/m8-guide.md and reopen the terminal.' >&2
      exit 1
    fi
    mkdir -p "$out" "$models" "$HOME/.venvs"
    uv venv --allow-existing --python /usr/bin/python3 "$serve_env"
    uv pip install --python "$serve_env/bin/python" --torch-backend=cu128 'vllm==0.10.2' 'transformers==4.56.2' jsonschema
    uv venv --allow-existing --python /usr/bin/python3 "$train_env"
    uv pip install --python "$train_env/bin/python" --torch-backend=cu128 'torch==2.8.0' \
      'transformers==4.56.2' 'trl==0.23.1' 'peft==0.17.1' 'bitsandbytes==0.47.0' jsonschema
    "$train_env/bin/hf" download Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 \
      --include '*.json' '*.safetensors' '*.txt' '*.jinja' --local-dir "$model"
    "$train_env/bin/hf" download Qwen/Qwen2.5-1.5B-Instruct-GGUF \
      qwen2.5-1.5b-instruct-fp16.gguf --revision 91cad51170dc346986eccefdc2dd33a9da36ead9 --local-dir "$gguf_dir"
    "$train_env/bin/python" -m cai_eval.m8.pairs --out "$out/data"
    ;;
  benchmark)
    "$serve_env/bin/python" -m cai_eval.m8.benchmark \
      --vllm "$serve_env/bin/vllm" --llama "$llama/build/bin/llama-server" \
      --model "$model" --gguf "$gguf" --out "$out/benchmark"
    ;;
  train)
    "$train_env/bin/python" -m cai_eval.m8.train \
      --model "$model" --pairs "$out/data" --out "$out/train"
    ;;
  evaluate)
    "$serve_env/bin/python" -m cai_eval.m8.evaluate \
      --vllm "$serve_env/bin/vllm" --model "$model" --trained "$out/train" \
      --out "$out/held-out"
    ;;
  *)
    printf 'Usage: %s {prepare|benchmark|train|evaluate}\n' "$0" >&2
    exit 2
    ;;
esac
