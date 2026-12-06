cmake_minimum_required(VERSION 3.8)
project(cai_operator)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)

# Python package cai_operator/: the operator report agent (M5) and investigator agent (M6). Reads finished run traces,
# never ground truth. Reuses the M4 LLM client from cai_rover.
ament_python_install_package(${PROJECT_NAME})

install(PROGRAMS scripts/operator_report.py scripts/operator_eval.py
  scripts/operator_graph.py scripts/operator_qa_eval.py
  scripts/operator_memory.py scripts/operator_agent_eval.py scripts/operator_ask.py
  DESTINATION lib/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  set(SRC ${CMAKE_CURRENT_SOURCE_DIR}/..)
  foreach(t facts agent graph report_check no_ground_truth_access tools memory investigator)
    ament_add_pytest_test(test_${t} test/test_${t}.py
      APPEND_ENV PYTHONPATH=${CMAKE_CURRENT_SOURCE_DIR}:${SRC}/cai_rover
      TIMEOUT 120)
  endforeach()
endif()

ament_package()
