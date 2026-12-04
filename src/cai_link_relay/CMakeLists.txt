cmake_minimum_required(VERSION 3.8)
project(cai_link_relay)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)

# Pure C++ fault model: no ROS dependency, unit-tested on its own.
add_library(fault_model STATIC src/fault_model.cpp)
set_target_properties(fault_model PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_compile_features(fault_model PUBLIC cxx_std_17)
target_include_directories(fault_model PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>)

# ROS 2 node: thin wrapper that applies the fault model to a topic.
add_executable(link_relay_node src/relay_node.cpp)
target_link_libraries(link_relay_node fault_model rclcpp::rclcpp)

install(TARGETS fault_model ARCHIVE DESTINATION lib)
install(TARGETS link_relay_node DESTINATION lib/${PROJECT_NAME})
install(DIRECTORY include/ DESTINATION include)
install(DIRECTORY config launch DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)
  ament_add_gtest(test_fault_model test/test_fault_model.cpp)
  target_link_libraries(test_fault_model fault_model)

  # End-to-end: starts the real relay executable and drives it with its own /clock.
  find_package(launch_testing_ament_cmake REQUIRED)
  add_launch_test(test/test_relay_e2e.py TIMEOUT 180)
endif()

ament_package()
