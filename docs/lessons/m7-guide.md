# M7 guide: zero-shot VLM drone observer with calibrated confidence

**Definition of done**
1. `capture_frames.py` renders one top-down frame per route for seeds 0-199 in headless Gazebo.
2. `vlm_observe.py` gets raw P(blocked) from Qwen3-VL-4B for 4 survey + 2 focused frames per
   route (2,400 answers), with fallbacks counted.
3. `vlm_calibrate.py` fits the map on seeds 0-99 only and reports accuracy / ECE / Brier / NLL
   on held-out seeds 100-199 against the fixture, plus `reliability.png`.
4. `run_experiments.py --observer vlm` gives the results table on held-out seeds, labelled
   "simulated (... zero-shot VLM on Gazebo renders + synthetic haze ...)".
5. All tests pass (`colcon test`), CI green, ADR-0011, README limits say "simulation only".

**How it works (3 sentences).** Gazebo renders the real seeded world from the drone's camera, and
an image filter adds haze from the same visibility numbers the fixture used. A local VLM answers
"is the road blocked? yes/no" with one token, and the yes/no token probabilities are its raw
confidence. A calibration map fitted on seeds 0-99 turns that into a probability that matches how
often the VLM is right, and the fast loop looks the answers up, so every method sees the same drone.

## 0. Branch
```bash
cd ~/cai_ws && git switch main && git pull                 # start from the merged M6
git switch -c m7-vlm-observer                               # one branch for this milestone
```
Apply the patch (new files + small edits to `fixture.py`, `mission.py`, `run_experiments.py`,
CMakeLists, package.xml, README, docs). `--3way` merges with any local edits instead of
overwriting them.
```bash
cd ~/cai_ws && git apply --3way ~/Downloads/m7.patch        # add the M7 changes
git status                                                  # 9 modified, 15 new files
```
If the patch refuses, unzip `m7_vlm_observer.zip` instead (`unzip -o`): same files, whole copies.

## 1. Build and test (no GPU)
```bash
sudo apt install -y python3-pil python3-matplotlib          # image ops + reliability plot
cd ~/cai_ws && colcon build --packages-select cai_bringup cai_eval --cmake-force-configure
source install/setup.bash
colcon test --packages-select cai_bringup cai_eval && colcon test-result --verbose | tail -5
```
The pipeline test uses fake frames and a fake VLM server: it checks the plumbing, not the VLM.

## 2. Render frames (Gazebo, ~10 s per seed)
```bash
ros2 run cai_bringup capture_frames.py --seeds 0 3 --out ~/cai_runs/m7/frames   # try 3 seeds
xdg-open ~/cai_runs/m7/frames/seed_0/route_a.png                               # look at one
```
Check: corridor runs left to right, wall on one side, building roof on the other, brown bar
across the road if blocked, small crates at the edge sometimes. Then all seeds:
```bash
ros2 run cai_bringup capture_frames.py --seeds 0 200 --out ~/cai_runs/m7/frames   # ~30 min
```
If it fails with EGL errors, add `--no-headless` (needs your desktop session). If a frame is
black or half-drawn, add `--frames 5`.

## 3. VLM answers (GPU; stop Falcon first, VRAM 8 GB)
**Model:** Qwen3-VL-4B-Instruct, official Qwen GGUF, Q4_K_M weights (2.5 GB) + Q8_0 vision
projector (mmproj), served by llama.cpp's `llama-server` (the same server as the M4 Falcon arm).
It runs zero-shot: no fine-tuning.

**Install (once).** Qwen3-VL needs a recent llama.cpp, so update and rebuild with CUDA first:
```bash
cd ~/llama.cpp && git pull                                   # Qwen3-VL support is in recent builds
cmake -B build -DGGML_CUDA=ON && cmake --build build --config Release -j 8 --target llama-server
pip install --user -U "huggingface_hub[cli]"                 # gives the `hf` download command
mkdir -p ~/models/qwen3-vl-4b && cd ~/models/qwen3-vl-4b
hf download Qwen/Qwen3-VL-4B-Instruct-GGUF Qwen3VL-4B-Instruct-Q4_K_M.gguf \
  mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf --local-dir .         # ~3 GB: weights + vision projector
```
**Serve:**
```bash
pkill -f llama-server                                        # free the ~5 GB Falcon uses
~/llama.cpp/build/bin/llama-server -m ~/models/qwen3-vl-4b/Qwen3VL-4B-Instruct-Q4_K_M.gguf \
  --mmproj ~/models/qwen3-vl-4b/mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf \
  -ngl 99 -c 4096 --port 8081
```
**Smoke test on one real frame (must print a p_raw that is not a fallback):**
```bash
export CAI_VLM_URL=http://127.0.0.1:8081/v1 CAI_VLM_MODEL=qwen3-vl-4b-instruct-q4_k_m
python3 -c "from cai_eval.vlm_client import *; import os; \
print(VlmClient(VlmSettings.from_env()).ask(open(os.path.expanduser('~/cai_runs/m7/frames/seed_0/route_a.png'),'rb').read()))"
```
Expected: `{'p_raw': 0.0..1.0, 'fallback': False, 'answer': 'yes' or 'no', ...}`. If
`fallback` is True, the server sent no logprobs: paste the output here before going on.

**All answers:**
```bash
ros2 run cai_eval vlm_observe.py --seeds 0 3                 # 36 answers: check the speed
ros2 run cai_eval vlm_observe.py --seeds 0 200               # resumes; 2,400 answers
```

## 4. Calibrate on 0-99, report on 100-199
```bash
ros2 run cai_eval vlm_calibrate.py --obs ~/cai_runs/m7/vlm_obs.jsonl --out ~/cai_runs/m7
xdg-open ~/cai_runs/m7/reliability.png
```

## 5. Results table with the VLM observer (held-out seeds, no GPU)
```bash
ros2 run cai_eval run_experiments.py --observer vlm --first-seed 100 --seeds 100 \
  --out ~/cai_runs/m7/table
ros2 run cai_eval run_experiments.py --first-seed 100 --seeds 100 --out ~/cai_runs/m7/table_fixture
```
The second line is the fixture on the same 100 seeds, for a fair side-by-side. Optional LLM row:
restart Falcon on port 8080 and add `--methods compact_only fixed_threshold value_of_evidence
always_request llm` to the VLM line (new prompts, so new LLM calls).

**Send back:** `calibration.md`, `reliability.png`, both `results.md`, and the median VLM latency
printed by step 3. I turn them into the README section, CV bullets and the M7 summary.

## 6. Commit and PR
```bash
git status                                                   # see what changed
git add src/cai_bringup src/cai_eval docs README.md          # code, tests, ADR, guide
git commit -m "feat(eval): zero-shot VLM drone observer with calibrated confidence (M7)"
git push -u origin m7-vlm-observer                           # publish the branch
gh pr create --fill --base main                              # open the PR
gh pr checks --watch                                         # wait for CI
gh pr merge --squash --delete-branch                         # merge when green
git switch main && git pull && git tag m7 && git push --tags # tag the milestone
```

## Not verified on the thread machine
- Real Gazebo rendering (`<save>` PNGs, headless EGL, the view framing). Tested with a fake `gz`.
- Qwen3-VL in llama-server returning `logprobs` for image prompts. Tested with a fake server.
- Speed numbers above are estimates.
