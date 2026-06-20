"""
IKA 2026 - Gazebo Tam Otonom Parkur Testi

11 etapli parkurda tam otonom surusu testi:
  ros2 launch ika_bringup gazebo_full_test.launch.py

Mock mod (varsayilan - simulasyonda YOLO calistirmaz):
  ros2 launch ika_bringup gazebo_full_test.launch.py use_mock:=true

Gercek perception (YOLO + Lane + Sign):
  ros2 launch ika_bringup gazebo_full_test.launch.py use_mock:=false

Bu launch:
  1. Gazebo + parkur + arac spawn (LIDAR + kamera + IMU dahil)
  2. Mock Perception VEYA gercek Perception
  3. Navigation (SLAM + Nav2)
  4. FSM (durum makinesi)
  5. rosbag2 kayit (otomatik)

Test sonrasi rosbag dosyasini kontrol et:
  ros2 bag info gazebo_test_recording/
"""

import os
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    ExecuteProcess,
    TimerAction,
)
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg_bringup = get_package_share_directory("ika_bringup")
    pkg_control = get_package_share_directory("ika_control")
    pkg_perception = get_package_share_directory("ika_perception")
    pkg_navigation = get_package_share_directory("ika_navigation")
    pkg_fsm = get_package_share_directory("ika_fsm")
    pkg_shooting = get_package_share_directory("ika_shooting")

    use_mock = LaunchConfiguration("use_mock")
    use_sim_time = LaunchConfiguration("use_sim_time")
    autonomous = LaunchConfiguration("autonomous")
    enable_shooting = LaunchConfiguration("enable_shooting")
    enable_rosbag = LaunchConfiguration("enable_rosbag")
    gui = LaunchConfiguration("gui")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="true"),
        DeclareLaunchArgument(
            "use_mock", default_value="true",
            description="true: mock perception (simulasyon), false: gercek YOLO/Lane/Sign"
        ),
        DeclareLaunchArgument(
            "autonomous", default_value="true",
            description="false: sadece manuel mod (FSM start_auto otomatik gonderilmez)"
        ),
        DeclareLaunchArgument(
            "enable_shooting", default_value="true",
            description="Atis node'unu baslat"
        ),
        DeclareLaunchArgument(
            "enable_rosbag", default_value="true",
            description="rosbag2 otomatik kayit"
        ),
        DeclareLaunchArgument(
            "gui", default_value="true",
            description="gzclient GUI (Wayland'da gui:=false ile headless)"
        ),

        # ========================================
        # 1. GAZEBO + PARKUR + ARAC
        # ========================================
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

        # ========================================
        # 2a. MOCK PERCEPTION (simulasyon - YOLO yok)
        # ========================================
        TimerAction(
            period=5.0,
            actions=[
                Node(
                    package="ika_perception",
                    executable="mock_perception",
                    name="mock_perception",
                    output="screen",
                    parameters=[
                        {"use_sim_time": use_sim_time},
                        {"objects_yaml": os.path.join(
                            pkg_perception, "config", "mock_objects.yaml"
                        )},
                    ],
                    condition=IfCondition(use_mock),
                ),
            ],
        ),

        # ========================================
        # 2b. GERCEK PERCEPTION (YOLO + Lane + Sign)
        # ========================================
        TimerAction(
            period=5.0,
            actions=[
                IncludeLaunchDescription(
                    PythonLaunchDescriptionSource(
                        os.path.join(pkg_perception, "launch", "perception.launch.py")
                    ),
                    launch_arguments={"use_sim_time": use_sim_time}.items(),
                    condition=UnlessCondition(use_mock),
                ),
            ],
        ),

        # ========================================
        # 3. NAVIGATION (5 sn gecikme)
        # ========================================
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

        # ========================================
        # 4. FSM (8 sn gecikme - sensorler hazir olsun)
        # ========================================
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

        # ========================================
        # 5. SHOOTING (8 sn gecikme, enable_shooting=true ise)
        # ========================================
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

        # ========================================
        # 6. ROSBAG KAYIT (enable_rosbag=true ise)
        # 3 kamera + tum kritik topic'ler
        # ========================================
        TimerAction(
            period=3.0,
            actions=[
                ExecuteProcess(
                    cmd=[
                        "ros2", "bag", "record",
                        "-o", "gazebo_test_recording",
                        "--use-sim-time",
                        "/scan",
                        "/camera/front/image_raw",
                        "/camera/aim/image_raw",
                        "/camera/rear/image_raw",
                        "/imu/data", "/gps/fix",
                        "/odom", "/odometry/filtered",
                        "/cmd_vel/navigation", "/cmd_vel/manual", "/cmd_vel/safety",
                        "/cmd_vel", "/motor_cmd", "/motor_feedback",
                        "/brake/command",
                        "/fsm/state", "/fsm/current_stage",
                        "/fsm/speed_limit_kmh", "/run_mode",
                        "/detections",
                        "/perception/obstacle_cloud",
                        "/perception/obstacle_points",
                        "/lane/pointcloud", "/sign/command",
                        "/shoot/trigger", "/shoot/status", "/shoot/fire_gpio",
                        "/autonomy_enable", "/emergency_stop",
                        "/diagnostics",
                        "/tf", "/tf_static", "/map",
                    ],
                    output="screen",
                    condition=IfCondition(enable_rosbag),
                ),
            ],
        ),

        # ========================================
        # 7. OTONOM BASLAT (10 sn sonra, autonomous=true ise)
        # ========================================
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
