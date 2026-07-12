import os
import tempfile

import yaml

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    GroupAction,
    IncludeLaunchDescription,
    OpaqueFunction,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, SetRemap
from ament_index_python.packages import get_package_share_directory


def _params_with_no_spin_bt(nav2_params):
    """nav2_params'e Spin'siz navigate_to_pose BT yolunu ekleyip yeni dosya doner.

    bt_navigator BT XML'ini MUTLAK dosya yolu olarak ister (package:// cozmez).
    BT dosyasi nav2_params.yaml yaninda config/behavior_trees/ altinda tutulur;
    boylece hem kaynak agacinda hem kurulu share'de ayni goreli yol calisir.
    BT yoksa (kurulum eksik) sessizce orijinal params'a duser -> Nav2 varsayilan
    (Spin'li) BT ile yine calisir, launch kirilmaz.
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

    # --- Navigasyon + cmd_vel_arbiter (Faz 6) ---
    # use_arbiter=true (varsayilan): GERCEK MIMARI. Nav2'nin son cikisi
    # (velocity_smoother -> normalde /cmd_vel) SetRemap ile /cmd_vel/navigation'a
    # yonlendirilir; cmd_vel_arbiter navigation/manual/safety'yi birlestirip TEK
    # yetkili /cmd_vel'i yayinlar (diff_drive onu dinler). AKV zinciri:
    #   Nav2 -> /cmd_vel/navigation -> arbiter -> /cmd_vel -> diff_drive
    # SetRemap 'cmd_vel_smoothed' (velocity_smoother'in IC cikis adi) hedeflenir;
    # global remap'ler node remap'lerinden ONCE gelir + ilk eslesen kazanir, bu
    # yuzden yalniz CIKIS degisir, giris (cmd_vel_nav) etkilenmez.
    #
    # use_arbiter=false: eski davranis; Nav2 dogrudan /cmd_vel yayinlar (arbiter
    # yok). Hata ayiklama/karsilastirma icin.
    def make_nav_arbiter(context):
        use_arbiter = (
            LaunchConfiguration("use_arbiter").perform(context).lower() == "true"
        )
        # Spin'siz recovery BT'sini enjekte et: dik egim dibinde LIDAR rampayi
        # duvar sanip planner cakildiginda Nav2 varsayilan recovery'si araci
        # ~90 derece DONDURUYOR ("kafa karismasi"). nav_to_pose_no_spin.xml
        # Spin/BackUp'i cikarir (yalniz costmap-temizle + Wait). bt_navigator
        # dosya yolunu mutlak ister; nav2_params yaninda tutulur ve buradan
        # gecici bir params dosyasina yazilir (kaynak/kurulu duzenlerde tasinir).
        params_for_nav = _params_with_no_spin_bt(nav2_params)
        nav_launch = IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(nav2_bringup, "launch", "navigation_launch.py")
            ),
            launch_arguments={
                "params_file": params_for_nav,
                "use_sim_time": "true",
            }.items(),
        )
        if not use_arbiter:
            return [nav_launch]

        # IKI global SetRemap (global remap'ler node remap'lerinden ONCE gelir,
        # ILK eslesen kazanir):
        #  1) cmd_vel -> cmd_vel_nav : controller ZATEN buraya yaziyordu;
        #     behavior_server (recovery: spin/backup/wait) remap'sizdi ve
        #     DOGRUDAN /cmd_vel'e yaziyordu (test: /cmd_vel'de 3 behavior_server
        #     yayincisi). Bu remap ile behavior de cmd_vel_nav'a yazar ->
        #     velocity_smoother uzerinden gecer, /cmd_vel'i artik KIRLETMEZ.
        #  2) cmd_vel_smoothed -> /cmd_vel/navigation : smoother'in TEK cikisi.
        # Sonuc: /cmd_vel/navigation'in tek yayincisi velocity_smoother; /cmd_vel'in
        # tek yayincisi cmd_vel_arbiter (diyagram: "tek yetkili yayinci").
        navigation = GroupAction([
            SetRemap(src="cmd_vel", dst="cmd_vel_nav"),
            SetRemap(src="cmd_vel_smoothed", dst="/cmd_vel/navigation"),
            nav_launch,
        ])
        # allow_navigation_without_fsm: FSM YOKSA True (arbiter Nav2'yi gecirir).
        # FSM VARSA False -> otonomiyi FSM (/fsm/state) yetkilendirir. Deger
        # 'allow_nav_without_fsm' argumaniyla disaridan ayarlanir (autonomous_
        # parkur run_fsm:=true -> false gonderir).
        allow_nav = (
            LaunchConfiguration("allow_nav_without_fsm").perform(context).lower()
            == "true"
        )
        arbiter = Node(
            package="ika_control", executable="cmd_vel_arbiter",
            name="cmd_vel_arbiter", output="screen",
            parameters=[use_sim, {"allow_navigation_without_fsm": allow_nav}],
        )
        return [navigation, arbiter]

    nav_arbiter = OpaqueFunction(function=make_nav_arbiter)

    return LaunchDescription(
        [
            DeclareLaunchArgument("map", default_value=default_map),
            DeclareLaunchArgument("mo_x", default_value="0.0"),
            DeclareLaunchArgument("mo_y", default_value="0.0"),
            DeclareLaunchArgument("mo_yaw", default_value="0.0"),
            DeclareLaunchArgument("use_arbiter", default_value="true"),
            DeclareLaunchArgument("allow_nav_without_fsm", default_value="true"),
            map_nodes,
            static_map_odom,
            nav_arbiter,
        ]
    )
