<h1 align="center">Communication-Aware Multi-Robot Infrastructure Inspection</h1>

<p align="center"><strong>ROS 2 and Gazebo simulation, local AI decision policies, and an Unreal Engine mission replay.</strong></p>
<p align="center">Survey 04, the project’s civilian drone, and a Husky rover inspect service roads at a fictional Al Ain–inspired depot after rain.</p>

<p align="center">
  <img alt="ROS 2 Jazzy" src="https://img.shields.io/badge/ROS_2-Jazzy-22314E">
  <img alt="Gazebo Harmonic" src="https://img.shields.io/badge/Gazebo-Harmonic-E77B30">
  <img alt="C++ and Python" src="https://img.shields.io/badge/Code-C%2B%2B_%2F_Python-365B9C">
  <img alt="Qwen3-VL and Falcon-H1" src="https://img.shields.io/badge/Models-Qwen3--VL_%2F_Falcon--H1-5949A3">
</p>
<p align="center">
  <img alt="QLoRA and DPO" src="https://img.shields.io/badge/Training-QLoRA_%2F_DPO-833C76">
  <img alt="llama.cpp and vLLM" src="https://img.shields.io/badge/Serving-llama.cpp_%2F_vLLM-38727D">
  <img alt="LangGraph and FAISS" src="https://img.shields.io/badge/Agents-LangGraph_%2F_FAISS-397653">
  <img alt="Unreal Engine and Blender" src="https://img.shields.io/badge/Showcase-Unreal_5.5_%2F_Blender-313745">
</p>

![Animated illustration of the Husky stopping at junction J, requesting evidence from Survey 04, receiving a reply, then driving and confirming Route A clear.](docs/media/depot-banner.gif)

![Survey 04 and the Husky rover on a damp service lane at the depot](docs/media/depot-showcase.jpg)

## Demo and findings

The 26-second Unreal replay follows the Husky’s evidence request, the drone’s reply, the route choice, and the rover’s lidar-backed verdict on Route A.

<!-- Replace the next link with the video's GitHub user-attachments URL on its own line for inline playback. -->
[View the demo video in the repository](docs/media/depot-showcase.mp4)

**Research question.** At the same mission deadline and radio budget, does requesting evidence when it could change the rover’s next action improve confirmed routes compared with a fixed confidence threshold over a lossy link?

**Limits.** Simulation only, with scripted motion and assumed link conditions. The showcase uses synthetic aerial observations. The VLM experiment evaluates separate Gazebo-rendered images.

| Experiment | Key finding |
|---|---|
| **Evidence requests** | On the degraded link, value of evidence made **45 requests vs. 101** for fixed threshold. Correct confirmations were essentially unchanged at **353 vs. 352 of 400** route labels. |
| **Operator tools** | Answer accuracy on the keyed question set rose from **43% to 93%** with trace tools, a keyword router, and a Falcon writer. |
| **Zero-shot VLM** | Calibrated Qwen3-VL reached **57.4% accuracy** on held-out simulated observations. Expected calibration error fell from **0.458 to 0.062**. |

[Full results, setup, and limitations](docs/results/README.md)

## Technologies and lessons

The rover’s evidence store deduplicates reports and expires stale observations. At junction J, a policy decides whether to request extra evidence. Shared rule-based code chooses the route and records **confirmed clear**, **confirmed blocked**, or **unresolved**. The evaluator alone reads persisted ground truth. [Decision code](src/cai_rover/cai_rover/decision.py) · [Evidence store](src/cai_rover/cai_rover/evidence_store.py)

| Technologies | What I used them for | What I learned |
|---|---|---|
| **ROS 2 Jazzy, Gazebo Harmonic, SDF, Python** | Built seeded scenarios and connected cameras, lidar, and scripted motion through ROS nodes, topics, services, and launch files. [Bringup](src/cai_bringup/) | Fixed seeds make simulation reruns comparable, and the rover can observe terrain hidden from the drone. |
| **C++, rclcpp, link emulation** | Built a simulation-time relay for delay, jitter, packet loss, duplication, bandwidth, and blackout tests. [Fault model](src/cai_link_relay/src/fault_model.cpp) | An evidence request has value only if the reply can arrive in time and affect the decision. |
| **Falcon-H1, Qwen3-VL, prompting, JSON Schema** | Used structured JSON for the Falcon request policy and calibrated Qwen3-VL’s yes/no token probabilities on Gazebo imagery. [LLM policy](src/cai_rover/cai_rover/llm_arm.py) · [VLM observer](src/cai_eval/cai_eval/vlm_observer.py) | Valid JSON can still encode a poor decision, and low calibration error can coexist with modest accuracy. |
| **Transformers, PyTorch, TRL, PEFT, LoRA, QLoRA, DPO** | Trained a Qwen2.5-1.5B adapter on counterfactual request/proceed pairs using 4-bit quantization and BF16 compute. [Training code](src/cai_eval/cai_eval/m8/train.py) | The DPO adapter always chose proceed on held-out missions, matched the no-request rule, and failed to beat the best rule on any link profile. |
| **llama.cpp, vLLM, CUDA** | Compared latency, throughput, GPU memory, and action agreement on the same requests on an 8 GB RTX 5060 laptop GPU. [Serving benchmark](src/cai_eval/cai_eval/m8/benchmark.py) | Conclusions about serving speed depend on the model, concurrency, and engine settings. |
| **LangGraph, FAISS, tool routing, rule-based checks** | Built a post-mission investigator with trace tools, past-run retrieval, specialist subgraphs, and checks for citations and cited numbers. [Operator code](src/cai_operator/cai_operator/) | A grounded answer can miss the right fact, so retrieval, grounding, and correctness need separate evaluation. |
| **Blender, Unreal Engine 5.5, Sequencer, Movie Render Queue** | Prepared the depot assets and rendered a replay using recorded Gazebo poses and ROS events. [Showcase results](docs/results/README.md#four-route-depot-showcase) | Camera work makes the sequence readable, while simulation timestamps keep the edit tied to actual events. |
| **Ubuntu, Git, colcon, gtest, pytest, GitHub Actions** | Added repeatable tests for the relay, seeded scenes, and evidence handling, with a ROS build and test workflow in CI. [Relay tests](src/cai_link_relay/test/) · [CI workflow](.github/workflows/ci.yml) | Protocol and simulation logic can be tested independently of camera and renderer performance. |

## Quickstart

Run the **two-route Gazebo demo** with the rule-based policy and synthetic observer. See the [setup guide](docs/setup.md) for Ubuntu 24.04, ROS 2 Jazzy, and Gazebo Harmonic.

```bash
cd ~/cai_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-up-to cai_eval
source install/setup.bash
ros2 launch cai_eval demo.launch.py seed:=14 link:=degraded method:=value_of_evidence
```

The local Falcon and Qwen3-VL experiments use a separate **llama.cpp GPU setup**. Follow the [LLM guide](docs/lessons/m4-llm-guide.md) or [VLM guide](docs/lessons/m7-guide.md) to run them. [Serving and DPO setup](docs/lessons/m8-guide.md) · [Architecture decisions](docs/decisions/README.md)
