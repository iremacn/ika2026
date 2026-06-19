"""
IKA 2026 - Ana Robot Launch Dosyasi (Tam Entegrasyon)

Tum sistemi tek komutla baslatir:

  Gercek arac:
    ros2 launch ika_bringup robot.launch.py

  Simulasyon:
    ros2 launch ika_bringup robot.launch.py use_sim_time:=true

  Tam otonom (perception + navigation + FSM):
    ros2 launch ika_bringup robot.launch.py autonomous:=true

  Kayit ile:
    ros2 launch ika_bringup robot.launch.py enable_rosbag:=true

Baslatilan moduller:
  1. Robot Description (URDF + TF)
  2. Sensor suruculeri (Lidar, Kamera, IMU, GPS, EKF)
  3. Motor kontrol koprusu (Teensy micro-ROS)
  4. Perception (YOLOv8 + Lane + Sign OCR)
  5. Navigation (SLAM + Nav2)
  6. FSM (durum makinesi)
  7. Shooting (atis sistemi)
  8. Teleop (opsiyonel)
  9. rosbag2 kayit (opsiyonel)
"""

import os
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    ExecuteProcess,
)
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    # Paket dizinleri
    pkg_description = get_package_share_directory("ika_description")
    pkg_sensor = get_package_share_directory("ika_sensor")
    pkg_control = get_package_share_directory("ika_control")
    pkg_perception = get_package_share_directory("ika_perception")
    pkg_navigation = get_package_share_directory("ika_navigation")
    pkg_fsm = get_package_share_directory("ika_fsm")
    pkg_shooting = get_package_share_directory("ika_shooting")

    # Launch argumanları
    use_sim = LaunchConfiguration("use_sim_time")
    autonomous = LaunchConfiguration("autonomous")
    enable_teleop = LaunchConfiguration("enable_teleop")
    enable_rosbag = LaunchConfiguration("enable_rosbag")
    enable_shooting = LaunchConfiguration("enable_shooting")

    # Gercek arac kosulu
    real_robot = PythonExpression(["'", use_sim, "' == 'false'"])
    # Otonom mod kosulu
    auto_mode = PythonExpression(["'", autonomous, "' == 'true'"])

    return LaunchDescription([
        # --- Argumanlar ---
        DeclareLaunchArgument("use_sim_time", default_value="false"),
        DeclareLaunchArgument("autonomous", default_value="true",
                              description="Otonom modulleri baslat"),
        DeclareLaunchArgument("enable_teleop", default_value="false"),
        DeclareLaunchArgument("enable_rosbag", default_value="false"),
        DeclareLaunchArgument("enable_shooting", default_value="true"),

        # ========================================
        # 1. ROBOT DESCRIPTION (URDF + TF)
        # ========================================
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_description, "launch", "description.launch.py")
            ),
            launch_arguments={"use_sim_time": use_sim}.items(),
        ),

        # ========================================
        # 2. SENSORLER (sadece gercek aracta)
        # ========================================
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_sensor, "launch", "sensors.launch.py")
            ),
            launch_arguments={
                "use_sim_time": use_sim,
                "publish_static_tf": "false",
            }.items(),
            condition=IfCondition(real_robot),
        ),

        # ========================================
        # 3. MOTOR KONTROL (sadece gercek aracta)
        # ========================================
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_control, "launch", "control.launch.py")
            ),
            launch_arguments={"use_sim_time": use_sim}.items(),
            condition=IfCondition(real_robot),
        ),

        # ========================================
        # 4. PERCEPTION (YOLOv8 + Lane + Sign)
        # ========================================
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_perception, "launch", "perception.launch.py")
            ),
            launch_arguments={"use_sim_time": use_sim}.items(),
            condition=IfCondition(auto_mode),
        ),

        # ========================================
        # 5. NAVIGATION (SLAM + Nav2)
        # ========================================
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_navigation, "launch", "navigation.launch.py")
            ),
            launch_arguments={"use_sim_time": use_sim}.items(),
            condition=IfCondition(auto_mode),
        ),

        # ========================================
        # 6. FSM (durum makinesi)
        # ========================================
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_fsm, "launch", "fsm.launch.py")
            ),
            launch_arguments={"use_sim_time": use_sim}.items(),
            condition=IfCondition(auto_mode),
        ),

        # ========================================
        # 7. SHOOTING (atis sistemi)
        # ========================================
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_shooting, "launch", "shooting.launch.py")
            ),
            launch_arguments={"use_sim_time": use_sim}.items(),
            condition=IfCondition(enable_shooting),
        ),

        # ========================================
        # 8. TELEOP (opsiyonel)
        # ========================================
        Node(
            package="teleop_twist_keyboard",
            executable="teleop_twist_keyboard",
            name="teleop_keyboard",
            output="screen",
            prefix="xterm -e",
            remappings=[("/cmd_vel", "/cmd_vel/manual")],
            condition=IfCondition(enable_teleop),
        ),

        # ========================================
        # 9. ROSBAG2 KAYIT (opsiyonel)
        # ========================================
        ExecuteProcess(
            cmd=[
                "ros2", "bag", "record",
                "-o", "ika_recording",
                "/scan",
                "/camera/front/image_raw",
                "/camera/aim/image_raw",
                "/camera/rear/image_raw",
                "/imu/data", "/gps/fix",
                "/odom", "/odometry/filtered",
                "/cmd_vel/navigation", "/cmd_vel/manual", "/cmd_vel/safety",
                "/cmd_vel", "/motor_cmd", "/motor_feedback",
                "/detections", "/perception/obstacle_cloud",
                "/lane/pointcloud", "/sign/command",
                "/fsm/state", "/fsm/current_stage", "/shoot/status",
                "/brake/command", "/shoot/fire_gpio",
                "/autonomy_enable", "/emergency_stop", "/system_status",
                "/diagnostics", "/tf", "/tf_static",
            ],
            output="screen",
            condition=IfCondition(enable_rosbag),
        ),
    ])
