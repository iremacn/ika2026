"""
IKA 2026 - Navigasyon Launch Dosyasi

SLAM + Nav2 stack'ini baslatir.
  - SLAM Toolbox (online_async)
  - Nav2 (planner + controller + costmap + recovery)

Kullanim:
  # Simulasyon
  ros2 launch ika_navigation navigation.launch.py use_sim_time:=true

  # Gercek arac
  ros2 launch ika_navigation navigation.launch.py use_sim_time:=false
"""

import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.substitutions import LaunchConfiguration
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg_nav = get_package_share_directory("ika_navigation")
    pkg_nav2 = get_package_share_directory("nav2_bringup")

    nav2_params = os.path.join(pkg_nav, "config", "nav2_params.yaml")
    slam_params = os.path.join(pkg_nav, "config", "slam_params.yaml")

    use_sim_time = LaunchConfiguration("use_sim_time")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),
        DeclareLaunchArgument("slam_mode", default_value="true",
                              description="true=SLAM mapping, false=localization"),

        # --- SLAM Toolbox ---
        Node(
            package="slam_toolbox",
            executable="async_slam_toolbox_node",
            name="slam_toolbox",
            output="screen",
            parameters=[slam_params, {"use_sim_time": use_sim_time}],
        ),

        # --- Nav2 Stack ---
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_nav2, "launch", "navigation_launch.py")
            ),
            launch_arguments={
                "use_sim_time": use_sim_time,
                "params_file": nav2_params,
            }.items(),
        ),
    ])
