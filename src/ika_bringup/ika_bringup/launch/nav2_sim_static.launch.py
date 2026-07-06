import os

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    OpaqueFunction,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    """Sim icin Nav2 - AMCL YERINE statik map->odom (ground-truth lokalizasyon).

    Neden: parkurun uzun duz koridorlari AMCL'i sasirtiyor (koridor belirsizligi)
    ve haritada SLAM kaymasi var. Sim'de odom neredeyse kusursuz (Gazebo dunya
    odometrisi), o yuzden map->odom'u SABIT bir transform ile veriyoruz. Boylece
    lokalizasyon her zaman kararli; elle 2D Pose Estimate gerekmez.

    Varsayilan ofset identity (0,0,0). map ile scan hafif kaymissa
    map->odom ofsetini ayarla:
      nav2_sim_static.launch.py mo_x:=2.7 mo_y:=-1.3 mo_yaw:=0.1

    On kosul (spawn + ekf calisiyor olmali). Kullanim:
      ros2 launch ika_bringup nav2_sim_static.launch.py
    RViz'de 2D Goal Pose ile hedef ver -> otonom sur.
    """
    this_dir = os.path.dirname(os.path.realpath(__file__))
    ws_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    nav2_params = os.path.join(
        ws_root, "src", "ika_navigation", "config", "nav2_params.yaml"
    )
    default_map = os.path.join(ws_root, "maps", "ana_parkur.yaml")
    nav2_bringup = get_package_share_directory("nav2_bringup")

    use_sim = {"use_sim_time": True}

    # --- map_server (harita) + lifecycle ---
    # NOT: nav2 map_server '~' karakterini home'a cevirmez; literal klasor
    # adi sanar, dosyayi bulamaz ve 'unconfigured' takilir. Bu yuzden map
    # yolunu OpaqueFunction icinde os.path.expanduser ile tam yola cevir.
    def make_map_nodes(context):
        map_path = os.path.expanduser(
            LaunchConfiguration("map").perform(context)
        )
        map_server = Node(
            package="nav2_map_server", executable="map_server",
            name="map_server", output="screen",
            parameters=[{"yaml_filename": map_path}, use_sim],
        )
        lifecycle_map = Node(
            package="nav2_lifecycle_manager", executable="lifecycle_manager",
            name="lifecycle_manager_map", output="screen",
            parameters=[
                use_sim, {"autostart": True},
                {"node_names": ["map_server"]},
            ],
        )
        return [map_server, lifecycle_map]

    map_nodes = OpaqueFunction(function=make_map_nodes)

    # --- STATIK map->odom (AMCL yerine) ---
    static_map_odom = Node(
        package="tf2_ros", executable="static_transform_publisher",
        name="static_map_to_odom", output="screen",
        parameters=[use_sim],
        arguments=[
            "--x", LaunchConfiguration("mo_x"),
            "--y", LaunchConfiguration("mo_y"),
            "--z", "0.0",
            "--yaw", LaunchConfiguration("mo_yaw"),
            "--pitch", "0.0", "--roll", "0.0",
            "--frame-id", "map", "--child-frame-id", "odom",
        ],
    )

    # --- Navigasyon (controller/planner/bt/...) ---
    navigation = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(nav2_bringup, "launch", "navigation_launch.py")
        ),
        launch_arguments={
            "params_file": nav2_params,
            "use_sim_time": "true",
        }.items(),
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument("map", default_value=default_map),
            DeclareLaunchArgument("mo_x", default_value="0.0"),
            DeclareLaunchArgument("mo_y", default_value="0.0"),
            DeclareLaunchArgument("mo_yaw", default_value="0.0"),
            map_nodes,
            static_map_odom,
            navigation,
        ]
    )
