"""
IKA 2026 - Navigasyon Launch Dosyasi

SLAM + Nav2 stack'ini baslatir.
  - SLAM Toolbox (online_async)
  - Nav2 (planner + controller + costmap + recovery)

Kullanim:
  # Simulasyon
  ros2 launch ika_navigation navigation.launch.py use_sim_time:=true

  # Gercek arac
  ros2 launch ika_navigation navigation.launch.py use_sim_time:=false
"""

import os
import tempfile

import yaml

import launch
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    GroupAction,
    IncludeLaunchDescription,
)
from launch.substitutions import LaunchConfiguration
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.conditions import IfCondition, UnlessCondition
from launch_ros.actions import Node, SetRemap
from ament_index_python.packages import get_package_share_directory


def _params_with_no_spin_bt(nav2_params):
    """nav2_params'e Spin'siz navigate_to_pose BT yolunu ekleyip yeni dosya doner.

    Dik egim dibinde LIDAR rampayi duvar sanip planner cakildiginda Nav2
    varsayilan recovery'si araci ~90 derece DONDURUR. nav_to_pose_no_spin.xml
    Spin/BackUp'i cikarir. bt_navigator BT'yi MUTLAK yol ister; dosya
    nav2_params yaninda config/behavior_trees/ altindadir. Yoksa sessizce
    orijinale duser (launch kirilmaz).
    """
    bt_xml = os.path.join(
        os.path.dirname(nav2_params), "behavior_trees", "nav_to_pose_no_spin.xml"
    )
    if not os.path.isfile(bt_xml):
        return nav2_params
    with open(nav2_params) as f:
        cfg = yaml.safe_load(f)
    bt_params = cfg.setdefault("bt_navigator", {}).setdefault(
        "ros__parameters", {})
    bt_params["default_nav_to_pose_bt_xml"] = bt_xml
    bt_params["default_nav_through_poses_bt_xml"] = bt_xml
    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", prefix="nav2_params_nospin_", delete=False)
    yaml.safe_dump(cfg, tmp)
    tmp.close()
    return tmp.name


def generate_launch_description():
    pkg_nav = get_package_share_directory("ika_navigation")
    pkg_nav2 = get_package_share_directory("nav2_bringup")

    nav2_params = os.path.join(pkg_nav, "config", "nav2_params.yaml")
    nav2_params = _params_with_no_spin_bt(nav2_params)
    slam_params = os.path.join(pkg_nav, "config", "slam_params.yaml")

    use_sim_time = LaunchConfiguration("use_sim_time")
    slam_mode = LaunchConfiguration("slam_mode")
    map_file = LaunchConfiguration("map")

    return LaunchDescription([
        DeclareLaunchArgument("use_sim_time", default_value="false"),
        DeclareLaunchArgument("slam_mode", default_value="true",
                              description="true=SLAM mapping, false=localization"),
        DeclareLaunchArgument(
            "map", default_value="",
            description="slam_mode=false iken zorunlu Nav2 map YAML yolu"),
        # GPS waypoint default false (audit P1.9): target lat/lon 0/0
        # placeholder iken Nav2 goal Sanliurfa-Istanbul rotasi gibi devasa
        # mesafede uretilebilir. Saha parkur koordinatlari config edilince
        # launch parametresi true gecirilmeli.
        DeclareLaunchArgument("enable_gps_waypoint", default_value="false",
                              description="GPS Waypoint Navigator (RTK; target lat/lon set edilince true yap)"),

        # --- SLAM Toolbox ---
        Node(
            package="slam_toolbox",
            executable="async_slam_toolbox_node",
            name="slam_toolbox",
            output="screen",
            parameters=[slam_params, {"use_sim_time": use_sim_time}],
            condition=IfCondition(slam_mode),
        ),

        # Kayitli haritayla lokalizasyon. slam_mode=false secildiginde map
        # argumani bos birakilirsa Nav2 acik hata vererek baslatmayi reddeder.
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_nav2, "launch", "localization_launch.py")
            ),
            launch_arguments={
                "use_sim_time": use_sim_time,
                "map": map_file,
                "params_file": nav2_params,
            }.items(),
            condition=UnlessCondition(slam_mode),
        ),

        # --- Nav2 Stack ---
        GroupAction(
            actions=[
                # controller_server'in cikisi dogrudan aktuatore gidemez;
                # ika_control arbiter guvenlik ve manuel onceligini uygular.
                SetRemap(src="/cmd_vel", dst="/cmd_vel/navigation"),
                IncludeLaunchDescription(
                    PythonLaunchDescriptionSource(
                        os.path.join(pkg_nav2, "launch", "navigation_launch.py")
                    ),
                    launch_arguments={
                        "use_sim_time": use_sim_time,
                        "params_file": nav2_params,
                    }.items(),
                ),
            ],
        ),

        # --- GPS Waypoint Navigator ---
        # Otonom gorev basinda RTK GPS ile baslangic noktasindan
        # ilk waypoint'e surus (Algoritma Listesi: GPS Waypoint Navigator).
        Node(
            package="ika_navigation",
            executable="gps_waypoint_navigator",
            name="gps_waypoint_navigator",
            output="screen",
            parameters=[{"use_sim_time": use_sim_time}],
            condition=launch.conditions.IfCondition(
                LaunchConfiguration("enable_gps_waypoint")),
        ),

        # --- Speed Limit Adapter ---
        # FSM /fsm/speed_limit_kmh -> Nav2 controller_server max_vel_x
        # (Algoritma Listesi "Hizi 2 km/s limitine dusur" akisi)
        Node(
            package="ika_navigation",
            executable="speed_limit_adapter",
            name="speed_limit_adapter",
            output="screen",
            parameters=[{"use_sim_time": use_sim_time}],
        ),
    ])
