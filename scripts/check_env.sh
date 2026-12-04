#!/usr/bin/env bash
# Read-only check that this machine matches the pinned stack (docs/decisions/0001-software-stack.md).
# Changes nothing. Exit code 0 only if every check passes.
set -u

pass=0
fail=0
check() {
  local label="$1"; shift
  if "$@" >/dev/null 2>&1; then
    printf '  [PASS] %s\n' "$label"; pass=$((pass + 1))
  else
    printf '  [FAIL] %s\n' "$label"; fail=$((fail + 1))
  fi
}

echo "System"
check "Ubuntu 24.04"                  grep -q 'VERSION_ID="24.04"' /etc/os-release
check "NVIDIA driver (nvidia-smi)"    nvidia-smi
check "UTF-8 locale"                  sh -c 'locale | grep -qi "utf-8"'

echo "ROS 2"
check "ROS_DISTRO is jazzy"           test "${ROS_DISTRO:-}" = "jazzy"
check "ros2 CLI on PATH"              command -v ros2
check "colcon on PATH"                command -v colcon
check "rosdep on PATH"                command -v rosdep

echo "Simulation and navigation"
check "Gazebo (gz sim) on PATH"       sh -c 'command -v gz && gz sim --version'
check "package ros_gz_sim"            ros2 pkg prefix ros_gz_sim
check "package nav2_bringup"          ros2 pkg prefix nav2_bringup
check "package nav2_minimal_tb4_sim"  ros2 pkg prefix nav2_minimal_tb4_sim

echo "This project (needs 'source install/setup.bash')"
check "package cai_interfaces"        ros2 pkg prefix cai_interfaces
check "package cai_link_relay"        ros2 pkg prefix cai_link_relay
check "RouteReport message known"     ros2 interface show cai_interfaces/msg/RouteReport

echo
echo "Info"
printf '  ROS_DOMAIN_ID=%s  ROS_AUTOMATIC_DISCOVERY_RANGE=%s\n' \
  "${ROS_DOMAIN_ID:-unset}" "${ROS_AUTOMATIC_DISCOVERY_RANGE:-unset}"
if command -v nvidia-smi >/dev/null 2>&1; then
  printf '  GPU: %s\n' "$(nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>/dev/null)"
fi
if command -v gz >/dev/null 2>&1; then
  printf '  Gazebo: %s\n' "$(gz sim --version 2>/dev/null | head -1)"
fi

echo
echo "Result: ${pass} passed, ${fail} failed"
[ "$fail" -eq 0 ]
