"""
Tüm sensör sürücülerini başlatan launch dosyası.

Başlatılan node'lar:
  - RPLIDAR S2 (LaserScan)
  - 3 kamera (cameras.launch.py include) — front/aim/rear
  - EKF (robot_localization)
  - NavSat Transform (GPS → odom)
  - Sensor Health Monitor
  - Static TF: base_link → laser_link, base_link → gps_link
"""

import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    pkg_sensor = get_package_share_directory("ika_sensor")

    ekf_config = os.path.join(pkg_sensor, "config", "ekf.yaml")
    navsat_config = os.path.join(pkg_sensor, "config", "navsat_transform.yaml")
    rplidar_config = os.path.join(pkg_sensor, "config", "rplidar.yaml")
    cameras_launch = os.path.join(pkg_sensor, "launch", "cameras.launch.py")

    use_sim = LaunchConfiguration("use_sim_time")
    publish_static_tf = LaunchConfiguration("publish_static_tf")
    use_gate = LaunchConfiguration("use_scan_pitch_gate")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),
        DeclareLaunchArgument(
            "publish_static_tf",
            default_value="true",
            description=(
                "Standalone sensor bringup icin base->laser/gps static TF yayinla. "
                "robot.launch.py ika_description kullandigi icin false gecer."
            ),
        ),
        DeclareLaunchArgument(
            "use_scan_pitch_gate",
            default_value="false",
            description=(
                "true: RPLIDAR /scan_raw'a remap edilir ve scan_pitch_gate "
                "(ika_bringup) /scan'i uretir — %45 rampada egik LIDAR'in "
                "zemin-halka artefaktini bastirir (sim'de dogrulandi, gercek "
                "aracta SAHA TESTIYLE acilmali). false: mevcut davranis, "
                "RPLIDAR dogrudan /scan yayinlar."
            ),
        ),

        # --- RPLIDAR S2 (dogrudan /scan; gate kapaliyken) ---
        Node(
            package="rplidar_ros",
            executable="rplidar_node",
            name="rplidar_node",
            output="screen",
            parameters=[rplidar_config, {"use_sim_time": use_sim}],
            condition=UnlessCondition(use_gate),
        ),

        # --- RPLIDAR S2 -> /scan_raw + IMU pitch gate -> /scan ---
        Node(
            package="rplidar_ros",
            executable="rplidar_node",
            name="rplidar_node",
            output="screen",
            parameters=[rplidar_config, {"use_sim_time": use_sim}],
            remappings=[("scan", "scan_raw")],
            condition=IfCondition(use_gate),
        ),
        Node(
            package="ika_bringup",
            executable="scan_pitch_gate",
            name="scan_pitch_gate",
            output="screen",
            parameters=[
                {"use_sim_time": use_sim},
                {"pitch_threshold_deg": 7.0},
            ],
            condition=IfCondition(use_gate),
        ),

        # --- 3 Kamera (front/aim/rear) - TYF sec.3.1 sensor tablosu ---
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(cameras_launch),
            launch_arguments={
                "use_sim_time": use_sim,
                "publish_static_tf": publish_static_tf,
            }.items(),
        ),

        # --- EKF Sensör Füzyon (DUAL-EKF, P0-2) ---
        # 1) ODOM-EKF: encoder + IMU (GPS yok) -> sürekli odom->base_link TF.
        #    Nav2 local costmap bunu kullanir; GPS sıçramasi yok.
        Node(
            package="robot_localization",
            executable="ekf_node",
            name="ekf_filter_node_odom",
            output="screen",
            parameters=[ekf_config, {"use_sim_time": use_sim}],
            remappings=[
                ("odometry/filtered", "/odometry/filtered"),
            ],
        ),

        # 2) MAP-EKF: encoder + IMU + GPS -> map->odom TF (global düzeltme).
        Node(
            package="robot_localization",
            executable="ekf_node",
            name="ekf_filter_node_map",
            output="screen",
            parameters=[ekf_config, {"use_sim_time": use_sim}],
            remappings=[
                ("odometry/filtered", "/odometry/filtered/global"),
            ],
        ),

        # --- NavSat Transform (GPS → /gps/odom, yalniz map-EKF'e) ---
        # Global EKF çıktısını kullanir; ürettigi /gps/odom yalnız map-EKF'e
        # girer (odom-EKF GPS görmez -> yerel süreklilik korunur).
        Node(
            package="robot_localization",
            executable="navsat_transform_node",
            name="navsat_transform_node",
            output="screen",
            parameters=[navsat_config, {"use_sim_time": use_sim}],
            remappings=[
                ("imu", "/imu/data"),
                ("gps/fix", "/gps/fix"),
                ("odometry/filtered", "/odometry/filtered/global"),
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
                "0.0", "0.0", "0.40", "0", "0", "0",
                "base_link", "laser_link"],
            condition=IfCondition(publish_static_tf),
        ),

        # --- Static TF: base_link → gps_link ---
        Node(
            package="tf2_ros",
            executable="static_transform_publisher",
            name="base_to_gps",
            arguments=[
                "-0.20", "0.0", "0.45", "0", "0", "0",
                "base_link", "gps_link"],
            condition=IfCondition(publish_static_tf),
        ),
    ])
