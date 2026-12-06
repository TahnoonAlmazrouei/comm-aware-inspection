# M8 laptop run

## 1. Branch and apply the patch

Start after M7 is on `main`. Download `m8-vllm-dpo.patch` into Downloads.

```bash
cd ~/cai_ws
git status --short --branch                 # Review the working tree before switching.
git switch main && git pull --ff-only      # Get the merged M7 baseline.
git switch -c m8-vllm-dpo                   # Create the M8 branch.
git apply --check ~/Downloads/m8-vllm-dpo.patch &&
git apply ~/Downloads/m8-vllm-dpo.patch      # Check and apply only the M8 files.
```

If the apply check fails, keep its error and stop before applying.

## 2. Collect benchmark and training evidence

The scripts assume the CUDA-enabled llama.cpp binary from M7 at
`~/llama.cpp`. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if
`uv --version` fails. One setup method is `curl -LsSf https://astral.sh/uv/install.sh | sh`,
then reopen the terminal. The run uses separate vLLM and training Python environments and the
CUDA 12.8 wheel flavor for the RTX 5060.

Stop M7 Qwen VLM, Falcon and other GPU compute jobs using Ctrl+C in their server terminals.
Then run these blocks from `~/cai_ws`. Each command exits with an error if its stage fails.
The stages can run back to back after successful completion.

```bash
bash scripts/m8_run.sh prepare     # Install pinned runtime packages, download weights, generate training pairs.
bash scripts/m8_run.sh benchmark   # Start and stop llama.cpp, then start and stop vLLM.
bash scripts/m8_run.sh train       # Train the adapter on the fixed 0–99 split with the GPU available.
bash scripts/m8_run.sh evaluate    # Run the frozen base and DPO arms on seeds 100–199.
```

`prepare` needs disk space for two model formats and two GPU Python environments. It does
not start a GPU server. The first benchmark is latency at concurrency 1 and throughput at
concurrency 4, with both metrics reported for both phases. The runner records a failed server
in `~/cai_runs/m8/benchmark/*.log`. If a stage is interrupted, rerun the stage as instructed
by its error. A finished held-out report blocks another evaluation in that output directory.

## 3. Retrieve the results

- `~/cai_runs/m8/benchmark/benchmark.md` and `benchmark.json`: **measured** serving results.
- `~/cai_runs/m8/data/pairs-summary.json`: **simulated** training pair counts.
- `~/cai_runs/m8/train/training.json`: **measured** training runtime and memory.
- `~/cai_runs/m8/held-out/results.md` and `results.csv`: **simulated, synthetic fixture** mission
  outcomes, with `llm_dpo`, the base arm, fallback counts, and reward winners.

The initial run is recorded in [M8 results](../results/m8-vllm-dpo.md). Keep adapter weights,
caches, raw traces, logs and downloads out of Git. Use a fresh output directory for a
separate reproduction so the original held-out results are retained.

## 4. Tests, commit and PR

```bash
source /opt/ros/jazzy/setup.bash
colcon build --packages-select cai_bringup cai_rover cai_eval  # Build the affected ROS packages.
source install/setup.bash
colcon test --packages-select cai_bringup cai_rover cai_eval  # Run their package tests.
colcon test-result --verbose                                 # Confirm the local test outcome.

git status --short --branch                                 # Review the branch and M8 files.
git add README.md scripts/m8_run.sh src/cai_eval src/cai_rover docs     # Stage the M8 implementation and reviewed docs.
git diff --cached --check                                   # Check staged whitespace.
git diff --cached --stat                                    # Review the staged scope.
git commit -m "feat(eval): benchmark serving and add counterfactual DPO (M8)"  # Save M8.
git push -u origin m8-vllm-dpo                               # Publish the M8 branch.
gh pr create --fill --base main --head m8-vllm-dpo            # Open the M8 PR.
gh pr checks m8-vllm-dpo --watch                              # Wait for GitHub CI.
```

After required CI is green and the PR is ready:

```bash
gh pr merge m8-vllm-dpo --squash --delete-branch  # Squash-merge the reviewed M8 PR.
git switch main && git pull --ff-only           # Get the merged commit.
git tag -a m8 -m "M8: serving benchmark and counterfactual DPO"  # Mark the merged milestone.
git push origin m8                              # Publish only the M8 tag.
```

References: [vLLM CUDA install](https://docs.vllm.ai/en/v0.10.2/getting_started/installation/gpu.html),
[vLLM serving arguments](https://docs.vllm.ai/en/v0.10.2/cli/serve.html),
[TRL DPO](https://huggingface.co/docs/trl/v0.23.1/dpo_trainer).
