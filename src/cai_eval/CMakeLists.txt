cmake_minimum_required(VERSION 3.8)
project(cai_eval)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)

# Python package cai_eval/: fast loop (world side), scoring, experiment runner.
# This package may read the true layout; the rover package may not.
ament_python_install_package(${PROJECT_NAME})

install(PROGRAMS
  scripts/run_experiments.py
  scripts/score_demo.py
  scripts/drone_fixture_node.py
  scripts/llm_agreement.py
  scripts/vlm_observe.py
  scripts/vlm_calibrate.py
  DESTINATION lib/${PROJECT_NAME})
install(DIRECTORY launch DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  # Source folders first, so tests import the code you just edited.
  set(SRC ${CMAKE_CURRENT_SOURCE_DIR}/..)
  foreach(t link_model mission calibration degrade vlm_client vlm_observer m8)
    ament_add_pytest_test(test_${t} test/test_${t}.py
      APPEND_ENV PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}:${SRC}/cai_rover:${SRC}/cai_bringup
      TIMEOUT 120)
  endforeach()
endif()

ament_package()
