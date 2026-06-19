"""Motor kontrol launch dosyası."""

import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg = get_package_share_directory("ika_control")
    config = os.path.join(pkg, "config", "control_params.yaml")

    use_sim = LaunchConfiguration("use_sim_time")
    enable_motor_bridge = LaunchConfiguration("enable_motor_bridge")
    allow_manual_without_fsm = LaunchConfiguration(
        "allow_manual_without_fsm")
    allow_navigation_without_fsm = LaunchConfiguration(
        "allow_navigation_without_fsm")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),
        DeclareLaunchArgument(
            "enable_motor_bridge", default_value="true",
            description="Teensy motor bridge ve micro-ROS agent baslat"),
        DeclareLaunchArgument(
            "allow_manual_without_fsm", default_value="false"),
        DeclareLaunchArgument(
            "allow_navigation_without_fsm", default_value="false"),

        # Nav2, manuel kumanda ve FSM ayni /cmd_vel topic'ine yazamaz.
        # Arbiter bu kaynaklardan yalniz birini nihai /cmd_vel'e aktarir.
        Node(
            package="ika_control",
            executable="cmd_vel_arbiter",
            name="cmd_vel_arbiter",
            output="screen",
            parameters=[config, {
                "use_sim_time": use_sim,
                "allow_manual_without_fsm": allow_manual_without_fsm,
                "allow_navigation_without_fsm": allow_navigation_without_fsm,
            }],
        ),

        # Teleop bridge: cmd_vel → motor commands
        Node(
            package="ika_control",
            executable="teleop_bridge",
            name="teleop_bridge",
            output="screen",
            parameters=[config, {"use_sim_time": use_sim}],
            condition=IfCondition(enable_motor_bridge),
        ),

        # micro-ROS agent (Teensy UART bağlantısı)
        # Jetson'da: /dev/ttyACM0, baud 460800
        Node(
            package="micro_ros_agent",
            executable="micro_ros_agent",
            name="micro_ros_agent",
            output="screen",
            arguments=["serial", "--dev", "/dev/ttyACM0", "-b", "460800"],
            condition=IfCondition(enable_motor_bridge),
        ),
    ])
