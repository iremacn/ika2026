"""
IKA 2026 - Simulasyon + Mock Perception Launch

YOLO modeli hazir olmadan FSM/Nav2/atis pipeline test etmek icin.
Mock_perception_node gercek tespit yerine ground-truth pozisyonlardan
/detections mesaji uretir.

Kullanim:
  ros2 launch ika_bringup sim_with_mock.launch.py
  ros2 launch ika_bringup sim_with_mock.launch.py autonomous:=false

Farki (gazebo_full_test.launch.py'dan):
  - Ana parkur sliding_obstacle.world (teknofest mesh + hareketli engel)
  - Sadece mock perception (YOLO node yok)
  - Rosbag opsiyonel (KTR videosu icin)
"""

import os
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    ExecuteProcess,
    TimerAction,
)
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg_bringup = get_package_share_directory("ika_bringup")
    pkg_control = get_package_share_directory("ika_control")
    pkg_navigation = get_package_share_directory("ika_navigation")
    pkg_fsm = get_package_share_directory("ika_fsm")
    pkg_shooting = get_package_share_directory("ika_shooting")

    # Workspace root (spawn_ika_car ile ayni hesap) — world varsayilani icin.
    ws_root = os.path.abspath(os.path.join(pkg_bringup, "..", "..", "..", ".."))
    # Ana parkur: sliding_obstacle.world (teknofest_parkur_u mesh + hareketli engel).
    default_world = os.path.join(
        ws_root, "simulation", "gazebo", "plugins", "sliding_obstacle",
        "worlds", "sliding_obstacle.world")

    use_sim_time = LaunchConfiguration("use_sim_time")
    autonomous = LaunchConfiguration("autonomous")
    enable_shooting = LaunchConfiguration("enable_shooting")
    enable_rosbag = LaunchConfiguration("enable_rosbag")
    world = LaunchConfiguration("world")
    gui = LaunchConfiguration("gui")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="true"),
        DeclareLaunchArgument("autonomous", default_value="true"),
        DeclareLaunchArgument("enable_shooting", default_value="true"),
        DeclareLaunchArgument("enable_rosbag", default_value="false"),
        # Varsayilan ana parkur: sliding_obstacle.world (mesh + hareketli engel).
        DeclareLaunchArgument("world", default_value=default_world),
        DeclareLaunchArgument(
            "gui", default_value="true",
            description="gzclient GUI (Wayland'da gui:=false ile headless)",
        ),

        # 1. Gazebo + parkur + arac spawn (world parametresi gecirilliyor)
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_bringup, "launch", "spawn_ika_car.launch.py")
            ),
            launch_arguments={"world": world, "gui": gui}.items(),
        ),

        # 1b. Tek /cmd_vel sahibi: simde motor bridge kapali, arbiter acik.
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_control, "launch", "control.launch.py")
            ),
            launch_arguments={
                "use_sim_time": use_sim_time,
                "enable_motor_bridge": "false",
            }.items(),
        ),

        # 2. Mock perception (5 sn gecikme - spawn bitsin)
        TimerAction(
            period=5.0,
            actions=[
                Node(
                    package="ika_perception",
                    executable="mock_perception",
                    name="mock_perception",
                    output="screen",
                    parameters=[{"use_sim_time": use_sim_time}],
                ),
            ],
        ),

        # 3. Navigation (SLAM + Nav2)
        TimerAction(
            period=5.0,
            actions=[
                IncludeLaunchDescription(
                    PythonLaunchDescriptionSource(
                        os.path.join(pkg_navigation, "launch", "navigation.launch.py")
                    ),
                    launch_arguments={"use_sim_time": use_sim_time}.items(),
                ),
            ],
        ),

        # 4. FSM (8 sn - sensorler hazir)
        TimerAction(
            period=8.0,
            actions=[
                IncludeLaunchDescription(
                    PythonLaunchDescriptionSource(
                        os.path.join(pkg_fsm, "launch", "fsm.launch.py")
                    ),
                    launch_arguments={
                        "use_sim_time": use_sim_time,
                        "startup_checks_enabled": "false",
                    }.items(),
                ),
            ],
        ),

        # 5. Shooting (enable_shooting=true ise)
        TimerAction(
            period=8.0,
            actions=[
                IncludeLaunchDescription(
                    PythonLaunchDescriptionSource(
                        os.path.join(pkg_shooting, "launch", "shooting.launch.py")
                    ),
                    launch_arguments={"use_sim_time": use_sim_time}.items(),
                    condition=IfCondition(enable_shooting),
                ),
            ],
        ),

        # 6. Rosbag (opsiyonel, KTR videosu icin)
        TimerAction(
            period=3.0,
            actions=[
                ExecuteProcess(
                    cmd=[
                        "ros2", "bag", "record",
                        "-o", "sim_mock_recording",
                        "--use-sim-time",
                        "/scan", "/imu/data", "/gps/fix",
                        "/camera/front/image_raw",
                        "/odom", "/odometry/filtered",
                        "/cmd_vel", "/motor_cmd",
                        "/brake/command",
                        "/fsm/state", "/fsm/speed_limit_kmh", "/run_mode",
                        "/detections",
                        "/perception/obstacle_cloud",
                        "/sign/command",
                        "/shoot/trigger", "/shoot/status",
                        "/tf", "/tf_static", "/map",
                    ],
                    output="screen",
                    condition=IfCondition(enable_rosbag),
                ),
            ],
        ),

        # 7. Otonom baslat (10 sn sonra)
        TimerAction(
            period=10.0,
            actions=[
                ExecuteProcess(
                    cmd=[
                        "ros2", "topic", "pub", "--once",
                        "/fsm/command", "std_msgs/msg/String",
                        "{data: 'start_auto'}",
                    ],
                    output="screen",
                    condition=IfCondition(autonomous),
                ),
            ],
        ),
    ])
