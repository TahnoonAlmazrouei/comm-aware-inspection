# Day 0 setup

Target machine: native Ubuntu 24.04, RTX 5060 Laptop GPU (8 GB), 16 GB RAM.

Every step says **why** before **how**. Run the commands one block at a time and read the output.
If a step fails, stop and fix it before moving on: later steps depend on earlier ones.

Commands for steps 2 to 5 follow the official ROS 2 Jazzy installation guide
(docs.ros.org, "Ubuntu (deb packages)"). The Nav2 launch file and its arguments were checked against
the `jazzy` branch of `ros-navigation/navigation2`.

---

## 1. GPU driver

**Why:** Gazebo renders camera sensors on the GPU. Without a working NVIDIA driver it falls back to
software rendering, which makes camera topics slow and simulation time crawl. RTX 50-series GPUs need
a recent driver branch.

```bash
nvidia-smi                      # if this shows your RTX 5060, skip to step 2
sudo ubuntu-drivers list        # shows drivers Ubuntu recommends for your GPU
sudo ubuntu-drivers install     # installs the recommended one
sudo reboot
nvidia-smi                      # must now show the GPU and a driver version
```

**Check:** `nvidia-smi` lists the GPU. If it does not, do not continue; Gazebo will run badly.

## 2. Locale

**Why:** ROS 2 tools assume a UTF-8 locale. A non-UTF-8 locale causes confusing errors in Python tools.

```bash
locale  # check for UTF-8
sudo apt update && sudo apt install locales
sudo locale-gen en_US en_US.UTF-8
sudo update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
export LANG=en_US.UTF-8
locale  # verify settings
```

## 3. Apt repositories

**Why:** ROS 2 packages come from the ROS apt repository, not Ubuntu's. The `ros2-apt-source` package
installs the signing key and the source entry, and keeps them up to date.

```bash
sudo apt install software-properties-common
sudo add-apt-repository universe

sudo apt update && sudo apt install curl -y
export ROS_APT_SOURCE_VERSION=$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/ros-infrastructure/ros-apt-source/releases/latest | awk -F/ '{print $NF}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo ${UBUNTU_CODENAME:-${VERSION_CODENAME}})_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
```

The official guide warns that on Ubuntu 24.04 the apt sources may only include the base `noble`
suite, which causes dependency conflicts. Check:

```bash
grep Suites /etc/apt/sources.list.d/ubuntu.sources
```

If `noble-updates` or `noble-backports` is missing, edit that file so the line reads
`Suites: noble noble-updates noble-backports`, then:

```bash
sudo apt clean && sudo apt update && sudo apt full-upgrade -y
```

## 4. ROS 2 Jazzy

**Why:** `ros-jazzy-desktop` includes ROS 2, RViz (3D visualisation), demos and tutorials.
`ros-dev-tools` includes `colcon` (the build tool) and `rosdep` (installs package dependencies).

```bash
sudo apt update && sudo apt install ros-dev-tools
sudo apt update
sudo apt install ros-jazzy-desktop
```

**Check (two terminals):**

```bash
# terminal 1
source /opt/ros/jazzy/setup.bash
ros2 run demo_nodes_cpp talker
# terminal 2
source /opt/ros/jazzy/setup.bash
ros2 run demo_nodes_py listener
```

The listener prints `I heard: ...`. This proves the C++ and Python ROS 2 APIs work and can talk to
each other.

## 5. Nav2 and Gazebo Harmonic

**Why:** Nav2 is the standard ROS 2 navigation stack (localisation, path planning, obstacle avoidance).
`nav2_bringup` includes a TurtleBot 4 simulation in Gazebo and depends on `nav2_minimal_tb4_sim`, so
that package is installed with it. `ros-jazzy-ros-gz` provides the ROS 2 ↔ Gazebo bridge and Gazebo
Harmonic, the Gazebo release paired with Jazzy.

```bash
sudo apt install ros-jazzy-navigation2 ros-jazzy-nav2-bringup ros-jazzy-ros-gz
```

## 6. Shell environment

**Why:** every terminal needs the ROS 2 environment. `ROS_DOMAIN_ID` separates your ROS traffic from
anyone else's on the same network (a university network can have other ROS users).
`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` keeps discovery on your laptop for now; when the Jetson joins
in M9 you change it to `SUBNET`.

```bash
cat >> ~/.bashrc <<'EOF'
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=42
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
EOF
source ~/.bashrc
```

## 7. Smoke test: the rover in Gazebo

**Why:** this proves Gazebo, the bridge, Nav2 and RViz work together before you write any code.

```bash
ros2 launch nav2_bringup tb4_simulation_launch.py headless:=False
```

`headless:=False` opens the Gazebo window (its default is `True`). In RViz:
1. Click **2D Pose Estimate** and drag on the map where the robot is, so localisation knows its start.
2. Click **Nav2 Goal** and drag to a target. The rover should plan a path and drive there.

**Learn while it runs:** in a new terminal, try `ros2 node list`, `ros2 topic list`,
`ros2 topic hz /scan`, `ros2 topic echo /odom --once`, `ros2 action list`. Every one of these is a
debugging tool you will use daily.

## 8. Workspace, build, tests

**Why:** `colcon` builds every package in `src/` and installs it into `install/`. Sourcing
`install/setup.bash` makes your packages visible to `ros2 run`.

```bash
mkdir -p ~/cai_ws/src
cd ~/cai_ws/src
# copy or clone this repository here, e.g.:
#   git clone git@github.com:<you>/comm-aware-inspection.git
cd ~/cai_ws
rosdep init 2>/dev/null; rosdep update
rosdep install --from-paths src --ignore-src -y
colcon build --symlink-install
colcon test && colcon test-result --verbose
source install/setup.bash
src/comm-aware-inspection/scripts/check_env.sh
```

## 9. Relay pass-through check

**Why:** this is the first real piece of the system: a message goes from the "drone side" topic to the
"rover side" topic through the C++ relay. Later, the relay will delay, drop and duplicate it.

```bash
# terminal 1
ros2 run cai_link_relay link_relay_node --ros-args \
  -p in_topic:=/drone/route_report -p out_topic:=/rover/route_report \
  -p msg_type:=cai_interfaces/msg/RouteReport -p verbose:=true

# terminal 2
ros2 topic echo /rover/route_report

# terminal 3
ros2 topic pub --once /drone/route_report cai_interfaces/msg/RouteReport \
  "{report_id: 'drone_1/1', source: 'drone_1', sequence: 1, route_id: 'route_a', observation: 2, confidence: 0.7}"
```

Terminal 2 shows the report. Terminal 1 logs one relayed message.

## 10. Learn (about 2 to 3 hours)

Official ROS 2 Jazzy tutorials (docs.ros.org/en/jazzy/Tutorials.html):
- **Beginner: CLI tools:** all sections (environment, turtlesim, nodes, topics, services, parameters,
  actions, rqt_console, launching nodes, recording and playing back data).
- **Beginner: Client libraries:** workspace, creating a package, simple publisher and subscriber
  (Python **and** C++), simple service and client, custom msg and srv files.

Then do the M0 exercise in [milestones.md](milestones.md): the `cai_sandbox` publisher.

## Troubleshooting notes

- **Gazebo window is black or very slow:** check `nvidia-smi` and run
  `glxinfo -B | grep "OpenGL renderer"` (from `mesa-utils`). It should name the NVIDIA GPU, not llvmpipe.
- **`ros2 topic list` shows nothing from the other terminal:** both terminals must have the same
  `ROS_DOMAIN_ID` and must have sourced the setup file.
- **`ros2 run` cannot find `cai_link_relay`:** you forgot `source install/setup.bash` in that terminal.
