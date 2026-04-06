"""Motor kontrol launch dosyası."""

import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg = get_package_share_directory("ika_control")
    config = os.path.join(pkg, "config", "control_params.yaml")

    use_sim = LaunchConfiguration("use_sim_time")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),

        # Teleop bridge: cmd_vel → motor commands
        Node(
            package="ika_control",
            executable="teleop_bridge",
            name="teleop_bridge",
            output="screen",
            parameters=[config, {"use_sim_time": use_sim}],
        ),

        # micro-ROS agent (Teensy UART bağlantısı)
        # Jetson'da: /dev/ttyACM0, baud 460800
        Node(
            package="micro_ros_agent",
            executable="micro_ros_agent",
            name="micro_ros_agent",
            output="screen",
            arguments=["serial", "--dev", "/dev/ttyACM0", "-b", "460800"],
        ),
    ])
