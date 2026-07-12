cmake_minimum_required(VERSION 3.8)
project(wheel_brake)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# Find dependencies
find_package(ament_cmake REQUIRED)
find_package(gazebo_dev REQUIRED)
find_package(gazebo_ros REQUIRED)
find_package(rclcpp REQUIRED)
find_package(std_msgs REQUIRED)

# ─── Gazebo Model Plugin (NC fren simulasyonu) ───
add_library(wheel_brake_plugin SHARED
  src/wheel_brake_plugin.cpp
)

target_include_directories(wheel_brake_plugin PUBLIC
  ${gazebo_dev_INCLUDE_DIRS}
)

target_link_libraries(wheel_brake_plugin
  ${gazebo_dev_LIBRARIES}
)

ament_target_dependencies(wheel_brake_plugin
  rclcpp
  std_msgs
  gazebo_dev
  gazebo_ros
)

# ─── Install ───
install(TARGETS wheel_brake_plugin
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION bin
)

ament_package()
