cmake_minimum_required(VERSION 3.8)
project(sliding_obstacle)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# Find dependencies
find_package(ament_cmake REQUIRED)
find_package(gazebo_dev REQUIRED)
find_package(gazebo_ros REQUIRED)
find_package(rclcpp REQUIRED)

# ─── Gazebo Model Plugin ───
add_library(sliding_obstacle_plugin SHARED
  src/sliding_obstacle_plugin.cpp
)

target_include_directories(sliding_obstacle_plugin PUBLIC
  ${gazebo_dev_INCLUDE_DIRS}
)

target_link_libraries(sliding_obstacle_plugin
  ${gazebo_dev_LIBRARIES}
)

ament_target_dependencies(sliding_obstacle_plugin
  rclcpp
  gazebo_dev
  gazebo_ros
)

# ─── Install ───
install(TARGETS sliding_obstacle_plugin
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin
)

install(DIRECTORY
  launch
  worlds
  DESTINATION share/${PROJECT_NAME}/
)

ament_package()
