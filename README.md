# Communication-Aware Multi-Robot Infrastructure Inspection

A ROS 2 and Gazebo research project with a local AI stack and an Unreal Engine showcase. Survey 04 and a Husky rover exchange evidence over a simulated lossy radio link while inspecting roads at a fictional Al Ain–inspired depot.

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

[![Husky driving Route A in the Unreal replay. Click to watch the demo.](docs/media/depot-showcase.jpg)](docs/media/depot-showcase.mp4?raw=1)

**[Watch the 26-second demo](docs/media/depot-showcase.mp4?raw=1)** · [Technologies and lessons](#technologies-and-lessons) · [Quickstart](#quickstart) · [Experiment results](docs/results/README.md)

The video shows a recorded Gazebo mission rendered in Unreal Engine 5.5.4. It follows the Husky’s evidence request, Survey 04’s reply, the drive, and the rover’s lidar-backed Route A verdict. This pilot used synthetic aerial observations. The Qwen3-VL observer runs in a separate experiment.

## System at a glance

```mermaid
flowchart TD
    G["Gazebo robots and sensors"] --> D["Drone route reports"]
    D <-->|"Evidence messages"| L["C++ radio relay"]
    L <-->|"Evidence messages"| R["Rover decision and lidar check"]
    G -->|"Lidar"| R
    G -->|"Robot poses"| T["Run recording"]
    R -->|"Logged events and verdicts"| T
    T --> O["LangGraph operator"]
    T --> E["Evaluator"]
    T --> U["Unreal replay"]
```

The rover’s evidence store deduplicates reports, favors newer observations, and expires old evidence. At junction J, a configured policy decides whether to ask for more evidence. Shared rule-based code chooses the route and records **confirmed clear**, **confirmed blocked**, or **unresolved**. The evaluator alone reads persisted ground truth. [Decision code](src/cai_rover/cai_rover/decision.py) · [Evidence store](src/cai_rover/cai_rover/evidence_store.py) · [Architecture decisions](docs/decisions/README.md)

## Technologies and lessons

| Area and tools | What I used them for | What I learned |
|---|---|---|
| **Robotics and simulation**<br>ROS 2 Jazzy, Gazebo Harmonic, `ros_gz`, `rclpy`, SDF | Built seeded worlds and scripted drone and rover motion. Connected ROS nodes, topics, launch files, and pose services for cameras, lidar, and robot motion. The base world has two routes, and the showcase has four with canopy occlusion. [ROS launch](src/cai_bringup/launch/facility.launch.py) · [Showcase world](src/cai_bringup/worlds/facility_rich.sdf) | A fixed seed makes scene changes reproducible. Aerial occlusion and ground lidar can produce different evidence about the same route. |
| **Networking and decisions**<br>C++, `rclcpp`, Python, link emulation | Built a relay for delay, jitter, drops, duplicates, bandwidth limits, and blackouts on simulation time. Compared request policies using a shared rover decision and evaluator. [Fault model](src/cai_link_relay/src/fault_model.cpp) · [Value of evidence](src/cai_rover/cai_rover/value_of_evidence.py) | The benefit of a reply depends on whether it can arrive in time and change the action. Reported outcomes and byte costs both matter. |
| **LLMs and multimodal perception**<br>Falcon-H1, Qwen3-VL, prompt engineering, token scores, JSON Schema | Prompted Falcon-H1 for a validated request/proceed decision. Used Qwen3-VL yes/no token probabilities on Gazebo images and fitted isotonic calibration on separate seeds. [LLM policy](src/cai_rover/cai_rover/llm_arm.py) · [JSON schema](src/cai_rover/cai_rover/llm_schema.py) · [VLM client](src/cai_eval/cai_eval/vlm_client.py) · [Calibration](src/cai_eval/cai_eval/calibration.py) | A valid JSON answer can still be a poor decision. Confidence calibration and classification accuracy measure different properties. |
| **Fine-tuning and evaluation**<br>Hugging Face Transformers, PyTorch, TRL, PEFT, LoRA / QLoRA, DPO | Replayed request and proceed from the same junction state, scored the outcomes using time, bytes, and mission reward, and trained a Qwen2.5-1.5B adapter. Used 4-bit NF4, BF16 compute, chat tokenization and truncation checks, and held-out seeds. [Preference pairs](src/cai_eval/cai_eval/m8/pairs.py) · [Training](src/cai_eval/cai_eval/m8/train.py) · [Evaluation](src/cai_eval/cai_eval/m8/evaluate.py) | Preference balance matters. Evaluating against simple rules reveals when a trained adapter has learned one default action. |
| **Local inference and GPU profiling**<br>llama.cpp, vLLM, CUDA | Ran quantized models locally and benchmarked both servers on the same Qwen2.5-1.5B prompts on an RTX 5060 laptop GPU. Recorded latency, throughput, VRAM, and action agreement. [Serving benchmark](src/cai_eval/cai_eval/m8/benchmark.py) | Serving comparisons depend on model format, concurrency, and engine settings. Decision agreement answers a separate question from speed. |
| **Agents, memory, and symbolic checks**<br>LangGraph, FAISS, structured tool routing | Built a post-mission investigator with trace tools, FAISS retrieval over previous runs, conversation state, and specialist subgraphs. Deterministic checks validate citations and cited numbers, with repair and fallback. [Graph](src/cai_operator/cai_operator/graph.py) · [Tools](src/cai_operator/cai_operator/tools.py) · [Memory](src/cai_operator/cai_operator/memory.py) · [Checker](src/cai_operator/cai_operator/report_check.py) | Tool selection, retrieval quality, and answer grounding each need their own evaluation. A grounded answer can still miss the required fact. |
| **World building and rendering**<br>Blender, Gazebo, Unreal Engine, Sequencer, Movie Render Queue | Prepared assets in Blender and used OpenStreetMap and Copernicus elevation data for regional context. Recorded Gazebo poses and ROS events, aligned them to Unreal coordinates, and timed the edit from the run. [Recorder](src/cai_eval/scripts/record_rich.py) · [Replay tools](tools/unreal/) · [Asset sources](docs/showcase/assets.md) | Camera work, lighting, and materials make the mission readable. Simulation time and recorded evidence keep the cut faithful to the run. |
| **Engineering workflow**<br>Ubuntu, Git, colcon, gtest, pytest, GitHub Actions | Kept C++ fault-model tests, ROS launch tests, and Python tests for scenario determinism and replay integrity. [Relay tests](src/cai_link_relay/test/) · [Scenario tests](src/cai_bringup/test/test_rich_scenario.py) · [CI workflow](.github/workflows/ci.yml) | Test hardware-independent behavior separately from live camera performance and rendering. |

## Quickstart

This opens the **two-route research demo** with the synthetic observer and value-of-evidence policy. Install the Ubuntu 24.04, ROS 2 Jazzy, and Gazebo Harmonic prerequisites in the [setup guide](docs/setup.md).

```bash
cd ~/cai_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-up-to cai_eval
source install/setup.bash
ros2 launch cai_eval demo.launch.py seed:=14 link:=degraded method:=value_of_evidence
```

[Four-route showcase and recording](docs/showcase/README.md) · [VLM experiment](docs/lessons/m7-guide.md) · [Serving and DPO](docs/lessons/m8-guide.md) · [Results, comparison tables, and limitations](docs/results/README.md)
