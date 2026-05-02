"""Perception pipeline launch: YOLOv8 + Lane Detection + Sign Reader."""

import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg = get_package_share_directory("ika_perception")
    config = os.path.join(pkg, "config", "perception_params.yaml")

    use_sim = LaunchConfiguration("use_sim_time")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),

        Node(
            package="ika_perception",
            executable="yolo_detector",
            name="yolo_detector",
            output="screen",
            parameters=[config, {"use_sim_time": use_sim}],
        ),

        Node(
            package="ika_perception",
            executable="lane_detector",
            name="lane_detector",
            output="screen",
            parameters=[config, {"use_sim_time": use_sim}],
        ),

        Node(
            package="ika_perception",
            executable="sign_reader",
            name="sign_reader",
            output="screen",
            parameters=[config, {"use_sim_time": use_sim}],
        ),

        # ADR-003: moving_obstacle YOLO yerine LIDAR cluster + Kalman
        Node(
            package="ika_perception",
            executable="moving_obstacle_tracker",
            name="moving_obstacle_tracker",
            output="screen",
            parameters=[config, {"use_sim_time": use_sim}],
        ),
    ])
