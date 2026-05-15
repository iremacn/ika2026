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
import launch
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
        # GPS waypoint default false (audit P1.9): target lat/lon 0/0
        # placeholder iken Nav2 goal Sanliurfa-Istanbul rotasi gibi devasa
        # mesafede uretilebilir. Saha parkur koordinatlari config edilince
        # launch parametresi true gecirilmeli.
        DeclareLaunchArgument("enable_gps_waypoint", default_value="false",
                              description="GPS Waypoint Navigator (RTK; target lat/lon set edilince true yap)"),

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

        # --- GPS Waypoint Navigator ---
        # Otonom gorev basinda RTK GPS ile baslangic noktasindan
        # ilk waypoint'e surus (Algoritma Listesi: GPS Waypoint Navigator).
        Node(
            package="ika_navigation",
            executable="gps_waypoint_navigator",
            name="gps_waypoint_navigator",
            output="screen",
            parameters=[{"use_sim_time": use_sim_time}],
            condition=launch.conditions.IfCondition(
                LaunchConfiguration("enable_gps_waypoint")),
        ),

        # --- Speed Limit Adapter ---
        # FSM /fsm/speed_limit_kmh -> Nav2 controller_server max_vel_x
        # (Algoritma Listesi "Hizi 2 km/s limitine dusur" akisi)
        Node(
            package="ika_navigation",
            executable="speed_limit_adapter",
            name="speed_limit_adapter",
            output="screen",
            parameters=[{"use_sim_time": use_sim_time}],
        ),
    ])
