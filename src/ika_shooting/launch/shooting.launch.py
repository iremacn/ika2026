"""Atis sistemi launch."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    use_sim = LaunchConfiguration("use_sim_time")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),

        Node(
            package="ika_shooting",
            executable="shooting_node",
            name="shooting_node",
            output="screen",
            parameters=[{
                "use_sim_time": use_sim,
                "aim_camera_topic": "/camera/aim/image_raw",
                "target_center_tolerance_px": 5,
                "servo_kp": 0.003,
                "servo_ki": 0.0001,
                "servo_kd": 0.001,
            }],
        ),
    ])
