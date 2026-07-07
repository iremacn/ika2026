import os

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    OpaqueFunction,
    TimerAction,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


# Parkur bazli sabitler: spawn noktasi + harita + waypoint rotasi.
# Tek yerde toplandi ki yeni parkur eklemek/degistirmek kolay olsun.
PARKUR_CONFIG = {
    "ana": {
        "spawn": ("29.602416", "21.749291", "1.494895", "-1.577"),
        "map": "ana_parkur.yaml",
        "route": "waypoints_ana_parkur.yaml",
    },
    "hizlanma": {
        # Lane girisine (dibi) spawn; arac +Y yonunde (yukari) surer -> yaw=+pi/2.
        # Onceki staging noktasi (29.429,22.049) uzaktaydi; arac elle tasininca
        # statik lokalizasyon (map->odom identity) bozuluyordu ve hareket
        # etmiyordu. Dogrudan lane girisine spawn = elle tasima gerekmez.
        "spawn": ("-0.21", "-3.08", "1.49", "1.5708"),
        "map": "hizlanma_parkur.yaml",
        "route": "waypoints_hizlanma_parkur.yaml",
    },
}


def _setup(context, *args, **kwargs):
    this_dir = os.path.dirname(os.path.realpath(__file__))
    ws_root = os.path.abspath(os.path.join(this_dir, "..", "..", "..", ".."))
    launch_dir = this_dir
    maps_dir = os.path.join(ws_root, "maps")

    parkur = LaunchConfiguration("parkur").perform(context)
    run_route = LaunchConfiguration("run_route").perform(context).lower() == "true"
    run_rviz = LaunchConfiguration("run_rviz").perform(context).lower() == "true"

    if parkur not in PARKUR_CONFIG:
        raise RuntimeError(
            f"Bilinmeyen parkur '{parkur}'. Secenekler: {list(PARKUR_CONFIG)}"
        )
    cfg = PARKUR_CONFIG[parkur]
    sx, sy, sz, syaw = cfg["spawn"]
    map_path = os.path.join(maps_dir, cfg["map"])
    route_path = os.path.join(maps_dir, cfg["route"])

    # --- Gazebo + arac (parkura gore spawn noktasi) ---
    spawn = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(launch_dir, "spawn_ika_car_v2_parkur.launch.py")
        ),
        launch_arguments={
            "spawn_x": sx, "spawn_y": sy, "spawn_z": sz, "spawn_yaw": syaw,
        }.items(),
    )

    # --- EKF (odom -> base_link) ---
    ekf = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(launch_dir, "ekf_sim.launch.py")
        ),
    )

    # --- Nav2 (statik lokalizasyon, parkura gore harita) ---
    nav2 = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(launch_dir, "nav2_sim_static.launch.py")
        ),
        launch_arguments={"map": map_path}.items(),
    )

    actions = [spawn, ekf, nav2]

    if run_rviz:
        rviz_cfg = os.path.join(
            ws_root, "src", "ika_bringup", "ika_bringup", "config", "ika_nav.rviz"
        )
        rviz_args = ["-d", rviz_cfg] if os.path.exists(rviz_cfg) else []
        actions.append(
            Node(
                package="rviz2", executable="rviz2", name="rviz2",
                output="screen", arguments=rviz_args,
                parameters=[{"use_sim_time": True}],
            )
        )

    if run_route:
        # Rota takibi Nav2 AKTIF olduktan sonra baslamali. Spawn 12 sn gecikmeli
        # + nav2 lifecycle aktivasyonu -> guvenli olsun diye 25 sn bekle.
        # (Follower ayrica action server'i 15 sn bekler; bu ek emniyet.)
        route = Node(
            package="ika_bringup", executable="nav2_route_follower",
            name="nav2_route_follower", output="screen",
            parameters=[{"route_file": route_path, "use_sim_time": True}],
        )
        actions.append(TimerAction(period=25.0, actions=[route]))

    return actions


def generate_launch_description():
    """Tek komutla parkur-bazli otonom sim: spawn + ekf + nav2 (+rviz +rota).

    Kullanim:
      # Ortami ac (rota kaydetmek ya da elle 2D Goal Pose vermek icin):
      ros2 launch ika_bringup autonomous_parkur.launch.py parkur:=ana

      # Tam otonom rota surusu (kaydedilmis waypoint'lerle):
      ros2 launch ika_bringup autonomous_parkur.launch.py parkur:=ana run_route:=true

      # Hiz parkuru:
      ros2 launch ika_bringup autonomous_parkur.launch.py parkur:=hizlanma run_route:=true

    parkur     : ana | hizlanma  (spawn + harita + rota otomatik secilir)
    run_route  : true ise kaydedilmis rotayi Nav2 FollowWaypoints ile surer
    run_rviz   : rviz2'yi ika_nav.rviz config'i ile acar (varsayilan true)

    Rota dosyasi yoksa once waypoint_recorder ile kaydet:
      ros2 run ika_bringup waypoint_recorder -p out_file:=<maps>/waypoints_<parkur>.yaml
    """
    return LaunchDescription(
        [
            DeclareLaunchArgument("parkur", default_value="ana"),
            DeclareLaunchArgument("run_route", default_value="false"),
            DeclareLaunchArgument("run_rviz", default_value="true"),
            OpaqueFunction(function=_setup),
        ]
    )
