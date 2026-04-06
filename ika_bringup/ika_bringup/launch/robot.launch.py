"""
IKA 2026 - Ana Robot Launch Dosyası

Tüm sistemi tek komutla başlatır:
  ros2 launch ika_bringup robot.launch.py

Simülasyon modu:
  ros2 launch ika_bringup robot.launch.py use_sim_time:=true

Bu dosya şunları başlatır:
  1. Robot description (URDF + TF)
  2. Sensör sürücüleri (Lidar, Kamera, IMU, GPS, EKF)
  3. Motor kontrol köprüsü (Teensy micro-ROS)
  4. Teleop (opsiyonel)
  5. rosbag2 kayıt (opsiyonel)
"""

import os
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    ExecuteProcess,
    GroupAction,
)
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    # Paket dizinleri
    pkg_bringup = get_package_share_directory("ika_bringup")
    pkg_sensor = get_package_share_directory("ika_sensor")
    pkg_control = get_package_share_directory("ika_control")

    # Launch argümanları
    use_sim = LaunchConfiguration("use_sim_time")
    enable_teleop = LaunchConfiguration("enable_teleop")
    enable_rosbag = LaunchConfiguration("enable_rosbag")

    return LaunchDescription([
        # --- Argümanlar ---
        DeclareLaunchArgument("use_sim_time", default_value="false",
                              description="Simülasyon zamanı kullan"),
        DeclareLaunchArgument("enable_teleop", default_value="false",
                              description="Teleop twist keyboard başlat"),
        DeclareLaunchArgument("enable_rosbag", default_value="false",
                              description="rosbag2 kayıt başlat"),

        # --- 1. Robot Description (URDF + TF) ---
        # Simülasyonda spawn_ika_car.launch.py bunu halleder,
        # gerçek araçta burada başlat
        Node(
            package="robot_state_publisher",
            executable="robot_state_publisher",
            name="robot_state_publisher",
            output="screen",
            parameters=[{
                "use_sim_time": use_sim,
                # URDF burada inline verilmez, xacro ile işlenir
                # Gerçek araçta description paketindeki launch kullanılır
            }],
            condition=IfCondition(PythonExpression(
                ["'", use_sim, "' == 'false'"]
            )),
        ),

        # --- 2. Sensörler (Lidar, Kamera, IMU, GPS, EKF) ---
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_sensor, "launch", "sensors.launch.py")
            ),
            launch_arguments={"use_sim_time": use_sim}.items(),
            condition=IfCondition(PythonExpression(
                ["'", use_sim, "' == 'false'"]
            )),
        ),

        # --- 3. Motor Kontrol (micro-ROS agent + bridge) ---
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_control, "launch", "control.launch.py")
            ),
            launch_arguments={"use_sim_time": use_sim}.items(),
            condition=IfCondition(PythonExpression(
                ["'", use_sim, "' == 'false'"]
            )),
        ),

        # --- 4. Teleop (opsiyonel) ---
        Node(
            package="teleop_twist_keyboard",
            executable="teleop_twist_keyboard",
            name="teleop_keyboard",
            output="screen",
            prefix="xterm -e",
            condition=IfCondition(enable_teleop),
        ),

        # --- 5. rosbag2 Kayıt (opsiyonel) ---
        ExecuteProcess(
            cmd=[
                "ros2", "bag", "record",
                "-o", "ika_recording",
                "/scan",
                "/camera/image_raw",
                "/imu/data",
                "/gps/fix",
                "/odom",
                "/odometry/filtered",
                "/cmd_vel",
                "/motor_cmd",
                "/motor_feedback",
                "/diagnostics",
                "/tf",
                "/tf_static",
            ],
            output="screen",
            condition=IfCondition(enable_rosbag),
        ),
    ])
