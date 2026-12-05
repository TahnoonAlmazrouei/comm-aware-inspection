cmake_minimum_required(VERSION 3.8)
project(cai_rover)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)

# Python package cai_rover/ (evidence store, value-of-evidence rule; decision logic in M3).
ament_python_install_package(${PROJECT_NAME})

# ROS node for the Gazebo demo (same RoverBrain as the fast loop).
install(PROGRAMS scripts/rover_decision_node.py scripts/llm_probe.py
  DESTINATION lib/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  foreach(t evidence_store value_of_evidence decision llm_arm llm_schema no_ground_truth_access)
    ament_add_pytest_test(test_${t} test/test_${t}.py
      APPEND_ENV PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR})
  endforeach()
endif()

ament_package()
