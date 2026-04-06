"""
Tüm sensör sürücülerini başlatan launch dosyası.

Başlatılan node'lar:
  - RPLIDAR S2 (LaserScan)
  - v4l2_camera (Image)
  - EKF (robot_localization)
  - NavSat Transform (GPS → odom)
  - Sensor Health Monitor
  - Static TF: base_link → laser_link, base_link → gps_link
"""

import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg_sensor = get_package_share_directory("ika_sensor")

    ekf_config = os.path.join(pkg_sensor, "config", "ekf.yaml")
    navsat_config = os.path.join(pkg_sensor, "config", "navsat_transform.yaml")
    rplidar_config = os.path.join(pkg_sensor, "config", "rplidar.yaml")

    use_sim = LaunchConfiguration("use_sim_time")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),

        # --- RPLIDAR S2 ---
        Node(
            package="rplidar_ros",
            executable="rplidar_node",
            name="rplidar_node",
            output="screen",
            parameters=[rplidar_config, {"use_sim_time": use_sim}],
        ),

        # --- Kamera (v4l2) ---
        Node(
            package="v4l2_camera",
            executable="v4l2_camera_node",
            name="v4l2_camera_node",
            output="screen",
            parameters=[{
                "video_device": "/dev/video0",
                "image_size": [640, 480],
                "pixel_format": "YUYV",
                "camera_frame_id": "camera_link",
                "use_sim_time": use_sim,
            }],
            remappings=[
                ("image_raw", "/camera/image_raw"),
                ("camera_info", "/camera/camera_info"),
            ],
        ),

        # --- EKF Sensör Füzyon ---
        Node(
            package="robot_localization",
            executable="ekf_node",
            name="ekf_localization_node",
            output="screen",
            parameters=[ekf_config, {"use_sim_time": use_sim}],
            remappings=[
                ("odometry/filtered", "/odometry/filtered"),
            ],
        ),

        # --- NavSat Transform (GPS → odom) ---
        Node(
            package="robot_localization",
            executable="navsat_transform_node",
            name="navsat_transform_node",
            output="screen",
            parameters=[navsat_config, {"use_sim_time": use_sim}],
            remappings=[
                ("imu", "/imu/data"),
                ("gps/fix", "/gps/fix"),
                ("odometry/filtered", "/odometry/filtered"),
                ("odometry/gps", "/gps/odom"),
                ("gps/filtered", "/gps/filtered"),
            ],
        ),

        # --- Sensor Health Monitor ---
        Node(
            package="ika_sensor",
            executable="sensor_health",
            name="sensor_health",
            output="screen",
            parameters=[{"use_sim_time": use_sim}],
        ),

        # --- Static TF: base_link → laser_link ---
        Node(
            package="tf2_ros",
            executable="static_transform_publisher",
            name="base_to_laser",
            arguments=[
                "0.2", "0.0", "0.35", "0", "0", "0",
                "base_link", "laser_link"],
        ),

        # --- Static TF: base_link → gps_link ---
        Node(
            package="tf2_ros",
            executable="static_transform_publisher",
            name="base_to_gps",
            arguments=[
                "0.0", "0.0", "0.5", "0", "0", "0",
                "base_link", "gps_link"],
        ),
    ])
