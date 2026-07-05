import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():
    """Sim icin Nav2 (kaydedilen haritada otonom navigasyon).

    Kurar:
      - map_server + AMCL (localization_launch, sim_localization.yaml + secilen harita)
      - controller(DWB) + planner(NavFn) + behaviors + bt_navigator + velocity_smoother
        (navigation_launch, nav2_params.yaml)

    Cikti: velocity_smoother -> /cmd_vel (robotun dinledigi topic).

    On kosul (ayri terminaller, hepsinde source /opt/ros/humble + install/setup.bash):
      1) ros2 launch ika_bringup spawn_ika_car_v2_parkur.launch.py   (Gazebo+arac)
      2) ros2 launch ika_bringup ekf_sim.launch.py                   (odom->base_link)
      3) ros2 launch ika_bringup nav2_sim.launch.py                  (bu)

    Sonra RViz'de:
      - "2D Pose Estimate" ile araci haritadaki gercek yerine koy (AMCL baslasin)
      - "2D Goal Pose" ile hedef ver -> arac otonom gitsin

    Farkli harita: nav2_sim.launch.py map:=~/Desktop/ika2026/maps/hizlanma_parkur.yaml
    """
    this_dir = os.path.dirname(os.path.realpath(__file__))
    ws_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    nav2_params = os.path.join(
        ws_root, "src", "ika_navigation", "config", "nav2_params.yaml"
    )
    loc_params = os.path.join(
        ws_root, "src", "ika_navigation", "config", "sim_localization.yaml"
    )
    default_map = os.path.join(ws_root, "maps", "ana_parkur.yaml")

    nav2_bringup = get_package_share_directory("nav2_bringup")
    map_arg = LaunchConfiguration("map")

    localization = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(nav2_bringup, "launch", "localization_launch.py")
        ),
        launch_arguments={
            "map": map_arg,
            "params_file": loc_params,
            "use_sim_time": "true",
        }.items(),
    )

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
            localization,
            navigation,
        ]
    )
