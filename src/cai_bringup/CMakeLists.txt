cmake_minimum_required(VERSION 3.8)
project(cai_bringup)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)

# Python package cai_bringup/ (debris, scenario, routes, drone_path):
# importable by the launch file and the nodes below.
ament_python_install_package(${PROJECT_NAME})

# Python nodes: installed to lib/cai_bringup so launch/`ros2 run` find them.
install(PROGRAMS
  scripts/drone_path_node.py
  scripts/rover_path_node.py
  scripts/capture_frames.py
  DESTINATION lib/${PROJECT_NAME})

# Data -> install/cai_bringup/share/cai_bringup/
install(DIRECTORY launch worlds rviz
  DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  # PYTHONPATH = source folder, so tests import the code you just edited.
  foreach(t debris scenario routes drone_path no_ground_truth_access capture)
    ament_add_pytest_test(test_${t} test/test_${t}.py
      APPEND_ENV PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR})
  endforeach()
endif()

ament_package()
