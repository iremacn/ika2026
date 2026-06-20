"""
IKA 2026 - Simulasyon + Gercek YOLO Perception

Gazebo kamera -> YOLO detector -> /detections -> FSM pipeline.
Model yolu: ADR-004 ensemble; .engine yoksa yolo_detector ayni isimli .pt'ye duser.

Kullanim:
  # TensorRT engine oncelikli, .pt fallback ile:
  ros2 launch ika_bringup sim_with_yolo.launch.py \\
      confidence:=0.4

Farki (sim_with_mock'tan):
  - mock_perception YOK
  - yolo_detector_node + lane_detector + sign_reader calisir
  - Gercek kamera inference akisi (FPS/latency olculebilir)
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

    use_sim_time = LaunchConfiguration("use_sim_time")
    confidence = LaunchConfiguration("confidence")
    autonomous = LaunchConfiguration("autonomous")
    enable_shooting = LaunchConfiguration("enable_shooting")
    enable_rosbag = LaunchConfiguration("enable_rosbag")
    gui = LaunchConfiguration("gui")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="true"),
        DeclareLaunchArgument(
            "confidence",
            default_value="0.3",
            description="YOLO confidence threshold (0.0-1.0)",
        ),
        DeclareLaunchArgument("autonomous", default_value="true"),
        DeclareLaunchArgument("enable_shooting", default_value="true"),
        DeclareLaunchArgument("enable_rosbag", default_value="false"),
        DeclareLaunchArgument(
            "gui", default_value="true",
            description="gzclient GUI (Wayland'da gui:=false ile headless)",
        ),

        # 1. Gazebo + parkur + arac spawn
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_bringup, "launch", "spawn_ika_car.launch.py")
            ),
            launch_arguments={"gui": gui}.items(),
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

        # 2. Gercek YOLO detector (5 sn gecikme)
        TimerAction(
            period=5.0,
            actions=[
                Node(
                    package="ika_perception",
                    executable="yolo_detector",
                    name="yolo_detector",
                    output="screen",
                    parameters=[{
                        "use_sim_time": use_sim_time,
                        "models": [
                            "models/cone_best.engine:cone",
                            "models/barrier_best.engine:barrier",
                            (
                                "models/best-3.engine:"
                                "sign_01,sign_02,sign_03,sign_04,sign_05,"
                                "sign_06,sign_07,sign_08,sign_09,sign_10,"
                                "sign_11,sign_11_end,sign_stop,slider,target"
                            ),
                        ],
                        "confidence_threshold": confidence,
                        "input_topic": "/camera/front/image_raw",
                        "device": "0",
                        "publish_viz": True,
                    }],
                ),
                # Lane detector (Gazebo zemininde serit yoksa etkisiz)
                Node(
                    package="ika_perception",
                    executable="lane_detector",
                    name="lane_detector",
                    output="screen",
                    parameters=[{"use_sim_time": use_sim_time}],
                ),
                # Sign reader (YOLO sign_* -> FSM command)
                Node(
                    package="ika_perception",
                    executable="sign_reader",
                    name="sign_reader",
                    output="screen",
                    parameters=[{"use_sim_time": use_sim_time}],
                ),
            ],
        ),

        # 3. Navigation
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

        # 4. FSM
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

        # 5. Shooting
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

        # 6. Rosbag (KTR/AKV videosu icin)
        TimerAction(
            period=3.0,
            actions=[
                ExecuteProcess(
                    cmd=[
                        "ros2", "bag", "record",
                        "-o", "sim_yolo_recording",
                        "--use-sim-time",
                        "/scan", "/imu/data", "/gps/fix",
                        "/camera/front/image_raw",
                        "/camera/aim/image_raw",
                        "/perception/detection_image",
                        "/detections",
                        "/perception/obstacle_cloud",
                        "/odom", "/odometry/filtered",
                        "/cmd_vel", "/motor_cmd",
                        "/fsm/state", "/fsm/speed_limit_kmh",
                        "/sign/command",
                        "/shoot/trigger", "/shoot/status",
                        "/tf", "/tf_static", "/map",
                    ],
                    output="screen",
                    condition=IfCondition(enable_rosbag),
                ),
            ],
        ),

        # 7. Otonom baslat
        TimerAction(
            period=12.0,  # YOLO ilk inference'i daha uzun surer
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
