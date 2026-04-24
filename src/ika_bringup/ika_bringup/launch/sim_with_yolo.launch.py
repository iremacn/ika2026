"""
IKA 2026 - Simulasyon + Gercek YOLO Perception

Gazebo kamera -> YOLO detector -> /detections -> FSM pipeline.
Model yolu: models/cone_best.pt (warm-start) veya models/ika_6class_v1.pt (final).

Kullanim:
  # Cone warm-start ile (tek sinif test):
  ros2 launch ika_bringup sim_with_yolo.launch.py \\
      model_path:=models/cone_best.pt

  # Tam 6-sinifli modelle:
  ros2 launch ika_bringup sim_with_yolo.launch.py \\
      model_path:=models/ika_6class_v1.pt \\
      confidence:=0.4

  # TensorRT engine (Jetson):
  ros2 launch ika_bringup sim_with_yolo.launch.py \\
      model_path:=models/ika_6class_v1.engine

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
    pkg_perception = get_package_share_directory("ika_perception")
    pkg_navigation = get_package_share_directory("ika_navigation")
    pkg_fsm = get_package_share_directory("ika_fsm")
    pkg_shooting = get_package_share_directory("ika_shooting")

    use_sim_time = LaunchConfiguration("use_sim_time")
    model_path = LaunchConfiguration("model_path")
    confidence = LaunchConfiguration("confidence")
    autonomous = LaunchConfiguration("autonomous")
    enable_shooting = LaunchConfiguration("enable_shooting")
    enable_rosbag = LaunchConfiguration("enable_rosbag")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="true"),
        DeclareLaunchArgument(
            "model_path",
            default_value="models/cone_best.pt",
            description="YOLOv8 .pt veya .engine dosya yolu",
        ),
        DeclareLaunchArgument(
            "confidence",
            default_value="0.3",
            description="YOLO confidence threshold (0.0-1.0)",
        ),
        DeclareLaunchArgument("autonomous", default_value="true"),
        DeclareLaunchArgument("enable_shooting", default_value="true"),
        DeclareLaunchArgument("enable_rosbag", default_value="false"),

        # 1. Gazebo + parkur + arac spawn
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_bringup, "launch", "spawn_ika_car.launch.py")
            ),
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
                        "model_path": model_path,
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
                # Sign reader (stage_sign OCR)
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
                    launch_arguments={"use_sim_time": use_sim_time}.items(),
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
