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
    pkg_perception = get_package_share_directory("ika_perception")
    pkg_navigation = get_package_share_directory("ika_navigation")
    pkg_fsm = get_package_share_directory("ika_fsm")
    pkg_shooting = get_package_share_directory("ika_shooting")

    use_mock = LaunchConfiguration("use_mock")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="true"),
        DeclareLaunchArgument(
            "use_mock", default_value="true",
            description="true: mock perception (simulasyon), false: gercek YOLO/Lane/Sign"
        ),

        # ========================================
        # 1. GAZEBO + PARKUR + ARAC
        # ========================================
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_bringup, "launch", "spawn_ika_car.launch.py")
            ),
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
                        {"use_sim_time": True},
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
                    launch_arguments={"use_sim_time": "true"}.items(),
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
                    launch_arguments={"use_sim_time": "true"}.items(),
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
                    launch_arguments={"use_sim_time": "true"}.items(),
                ),
            ],
        ),

        # ========================================
        # 5. SHOOTING (8 sn gecikme)
        # ========================================
        TimerAction(
            period=8.0,
            actions=[
                IncludeLaunchDescription(
                    PythonLaunchDescriptionSource(
                        os.path.join(pkg_shooting, "launch", "shooting.launch.py")
                    ),
                    launch_arguments={"use_sim_time": "true"}.items(),
                ),
            ],
        ),

        # ========================================
        # 6. ROSBAG KAYIT (otomatik)
        # ========================================
        TimerAction(
            period=3.0,
            actions=[
                ExecuteProcess(
                    cmd=[
                        "ros2", "bag", "record",
                        "-o", "gazebo_test_recording",
                        "--use-sim-time",
                        "/scan", "/camera/image_raw",
                        "/imu/data", "/odom",
                        "/cmd_vel", "/fsm/state",
                        "/perception/obstacle_cloud",
                        "/lane/pointcloud", "/sign/command",
                        "/tf", "/tf_static",
                    ],
                    output="screen",
                ),
            ],
        ),

        # ========================================
        # 7. OTONOM BASLAT (10 sn sonra FSM'e komut gonder)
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
                ),
            ],
        ),
    ])
