"""FSM launch dosyasi."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    use_sim = LaunchConfiguration("use_sim_time")
    startup_checks = LaunchConfiguration("startup_checks_enabled")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),
        DeclareLaunchArgument(
            "startup_checks_enabled", default_value="true",
            description="Gercek aracta true; donanimsiz simde false"),

        Node(
            package="ika_fsm",
            executable="fsm_node",
            name="fsm_node",
            output="screen",
            parameters=[{
                "use_sim_time": use_sim,
                "ramp_pitch_threshold_deg": 15.0,
                "ramp_stop_duration_sec": 2.0,
                "shoot_max_attempts": 3,
                "startup_check_timeout_sec": 10.0,
                "startup_checks_enabled": startup_checks,
            }],
        ),
    ])
