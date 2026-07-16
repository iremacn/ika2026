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
    "kayar": {
        # KAYAR ENGEL hizli test dongusu: koridor 2'de kutudan (y~19.18)
        # ~11 m once spawn, +Y yonune bakar. sign_06 tetigi (y=12.0) yolda;
        # rota kutuyu gecip koridor-3 donusune girer. Tam parkuru surmeden
        # ~30 sn'de kayar engel senaryosu test edilir.
        "spawn": ("19.70", "8.50", "1.494895", "1.5708"),
        "map": "ana_parkur.yaml",
        "route": "waypoints_kayar_test.yaml",
    },
    "dik": {
        # DIK EGIM / KORIDOR-3 hizli test dongusu: koridor 3 girisinde
        # (sign_07 onunde) spawn, guneye bakar. Kuyruk bolumunun tamami:
        # sign_08, STOP, dik egim (sign_09), sign_10, STOP, atis hedefi,
        # sign_11 ve yaris sonu ~1 dakikada test edilir.
        # y 20.80 -> 21.30: spawn sign_07 tetik yaricapinin (1.2m) DISINDA
        # olmali; icindeyken rota baslayana kadar tetik surekli tekrarliyordu.
        "spawn": ("9.93", "21.30", "1.494895", "-1.5708"),
        "map": "ana_parkur.yaml",
        "route": "waypoints_dik_test.yaml",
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
    run_fsm = LaunchConfiguration("run_fsm").perform(context).lower() == "true"
    run_yolo = LaunchConfiguration("run_yolo").perform(context).lower() == "true"
    phase_bridge = (
        LaunchConfiguration("phase_bridge").perform(context).lower() == "true")
    # fsm_from_yolo: KULLANIMDAN KALDIRILDI (mock_perception silindi; gercek
    # YOLO zaten tek algi kaynagi ve her zaman FSM'i besler). Arguman komut
    # uyumlulugu icin DeclareLaunchArgument'te tutulur ama okunmaz.

    # mock_perception KALDIRILDI (2026-07-16): tek algi kaynagi gercek YOLO.
    # Etap tabelalari + atis hedefi ANA PARKUR MESH'ine gomulu fiziksel
    # objelerdir; yolo_detector bunlari tespit eder, sign_reader /sign/command
    # uretir. Bu yuzden FSM'in etap ilerlemesi run_yolo:=true'ya baglidir.
    if run_fsm and not run_yolo:
        raise RuntimeError(
            "run_fsm:=true icin run_yolo:=true gerekir: mock_perception "
            "kaldirildi; etap tabelasi + atis hedefi tetikleri yalniz gercek "
            "YOLO (yolo_detector + sign_reader) zincirinden gelir.")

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
    # run_fsm=true -> arbiter allow_navigation_without_fsm=false; otonomiyi FSM
    # (/fsm/state) yetkilendirir. run_fsm=false -> arbiter Nav2'yi dogrudan gecirir.
    nav2 = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(launch_dir, "nav2_sim_static.launch.py")
        ),
        launch_arguments={
            "map": map_path,
            "allow_nav_without_fsm": "false" if run_fsm else "true",
        }.items(),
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

    if run_fsm:
        # Algi tamamen GERCEK YOLO'dan (mock_perception kaldirildi): etap
        # tabelasi + atis hedefi mesh'e gomulu fiziksel objeler -> yolo_detector
        # + sign_reader (run_yolo blogu) uretir. Burada FSM + LIDAR tracker +
        # atis yaniti (mock_shoot) baslar.
        # FSM + otonom mod tetigi (startup_checks_enabled=false icerde).
        fsm = IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(launch_dir, "fsm_sim.launch.py")
            ),
        )
        # Hareketli engel (kayar kutu) LIDAR tracker. FSM etap-6 karari
        # /perception/moving_obstacle/box (hiz-filtresiz, konum) kanaliyla
        # verilir; hiz-filtreli Bool kanali diger etaplarda ayni kalir.
        # max_range_m 6.0 = GORUS menzili (kutuyu tum kayma bandi boyunca
        # izleyebilsin: yolda mi / yol disina mi cikti). BEKLEME mesafesi
        # menzil DEGIL, FSM parametresidir (mo_wait_x_m ~1.6 m: arac kutunun
        # dibinde bekler; onceki denemede menzil=durma sanilip cok uzakta
        # bekleniyordu).
        # lidar_offset_x_m: URDF lidar_joint x'i ile AYNI tutulmali (on
        # egim merkezi +0.38). Tracker koordinatlari base_link'e tasir.
        tracker = Node(
            package="ika_perception", executable="moving_obstacle_tracker",
            name="moving_obstacle_tracker", output="screen",
            parameters=[{"use_sim_time": True}, {"max_range_m": 6.0},
                        {"lidar_offset_x_m": 0.38}],
        )
        # Sahte atis yaniti: FSM ATIS_MODU'da /shoot/status COMPLETED bekler;
        # sim'de gercek shooting node yok -> 2sn sonra COMPLETED (30sn timeout
        # beklemeden devam).
        mock_shoot = Node(
            package="ika_bringup", executable="mock_shoot", name="mock_shoot",
            output="screen", parameters=[{"use_sim_time": True}],
        )
        # Odom/sim hazir olsun diye 15 sn gecikme (spawn 12 sn + ekf sonrasi).
        # FSM SERIT_TAKIP'e girip arbiter'i yetkilendirsin, sonra route (25 sn).
        actions.append(
            TimerAction(period=15.0, actions=[fsm, tracker, mock_shoot])
        )

    if run_yolo:
        # GERCEK YOLO — tek algi kaynagi (mock_perception kaldirildi).
        # yolo_detector sim kamerasinda kosar; ciktilar CANONICAL topic'lere
        # gider (/detections, /perception/obstacle_cloud) ve DOGRUDAN FSM +
        # Nav2 costmap'i besler. sign_reader /detections -> /sign/command (etap
        # sirasi), cone_lidar_marker koni kacinmasini uretir. device=cpu:
        # sim makinesinde CUDA sarti olmasin (dev'de ~1 Hz; gercek Jetson'da
        # TensorRT ile 30+ FPS). Etap tabelasi + atis hedefi ana parkur mesh'ine
        # gomulu fiziksel objelerdir -> YOLO tespit eder.
        yolo_models = [
            os.path.join(ws_root, "models", "cone_best.pt") + ":cone",
            os.path.join(ws_root, "models", "barrier_best.pt") + ":barrier",
            # NOT: mevcut best-3 egitiminde 'slider' sinifi YOK (14 sinif);
            # perception_params.yaml ile ayni liste tutulmali.
            os.path.join(ws_root, "models", "best-3.pt")
            + ":sign_01,sign_02,sign_03,sign_04,sign_05,sign_06,sign_07,"
            + "sign_08,sign_09,sign_10,sign_11,sign_11_end,sign_stop,target",
        ]
        yolo = Node(
            package="ika_perception", executable="yolo_detector",
            name="yolo_detector", output="screen",
            parameters=[{
                "use_sim_time": True,
                "models": yolo_models,
                "device": "cpu",
                "input_topic": "/camera/front/image_raw",
            }],
        )
        yolo_actions = [yolo]

        # ETAP TABELASI KOPRUSU: FSM etap ilerlemesini SADECE /sign/command
        # (String) kanalindan alir; /detections'tan yalniz target/engel okur.
        # /detections -> /sign/command donusumunu sign_reader yapar
        # (SignSequencer: sira onceligi + mesafe kapisi + gec-tetik).
        # Baslangic etabi: dik test koridor-3'ten (sign_07 sonrasi) spawn olur
        # -> sign_reader 7'den baslamali, yoksa sign_08'i "siram degil" diye
        # reddeder (son_etap=0 bug'i). Diger parkurlar bastan (0) baslar.
        sign_start_stage = 7 if parkur == "dik" else 0
        sign_reader = Node(
            package="ika_perception", executable="sign_reader",
            name="sign_reader", output="screen",
            parameters=[{
                "use_sim_time": True,
                "detections_topic": "/detections",
                "camera_info_topic": "/camera/front/camera_info",
                "image_width": 640,
                "start_stage": sign_start_stage,
                # Etap-bazli ERKEN tetik: override'li etap SIRADAKI etapsa
                # GORUR GORMEZ tetiklenir (SignSequencer sight-trigger;
                # gecmeyi beklemez). Kritik etaplar:
                #  7: 'gorur gormez baslasin' (kullanici istegi).
                #  8 (dik egim): egime GIRMEDEN etap baslamali; gec tetikte
                #    Nav2 egimi duvar sanip cakiliyor, dik assist giremiyordu.
                # 6 (kayar engel) BILEREK YOK: koniler (5. etap) kayar engelin
                #  onunde; erken 6 tetigi 5. etap bitmeden arac konilerin icinde
                #  kayar engel bekletiyordu. sign_06 normal yakinlik (~3 m) ile
                #  tetiklenir -> koni etabi dogal olarak bitmis olur.
                # 9 BILEREK YOK: sign_08 ve sign_09 ayni anda gorunuyor; 9'a
                #  erken arm YOLO titremesiyle '7->9 atladi, 8 yutuldu'
                #  regresyonunu uretti. 9-10 normal (yakin) tetikte kalir.
                "near_dist_overrides": ["7:6.0", "8:6.0"],
            }],
        )
        yolo_actions.append(sign_reader)

        # KONI LIDAR ISARETLEYICI (gercek-arac dayanikli koni kacinmasi):
        # YOLO koni bearing'i + LIDAR mesafesi -> /perception/cone_cloud ->
        # Nav2 yolo_obstacle_layer 2. gozlem kaynagi.
        cone_marker = Node(
            package="ika_perception", executable="cone_lidar_marker",
            name="cone_lidar_marker", output="screen",
            parameters=[{
                "use_sim_time": True,
                "scan_topic": "/scan",
                "camera_info_topic": "/camera/front/camera_info",
                "detections_topic": "/detections",
            }],
        )
        yolo_actions.append(cone_marker)

        actions.append(TimerAction(period=15.0, actions=yolo_actions))

    if phase_bridge:
        if not run_fsm:
            raise RuntimeError(
                "phase_bridge:=true icin run_fsm:=true gerekir "
                "(faz gecisi FSM ANA_PARKUR_TAMAMLANDI state'iyle tetiklenir)."
            )
        if parkur != "ana":
            raise RuntimeError(
                "phase_bridge:=true yalnizca parkur:=ana ile anlamlidir "
                "(ana parkur -> hizlanma ucdan uca prova)."
            )
        # Sprint (hizlanma) faz-2 kaynaklari: teleport hedefi + sprint rota.
        # Ikisi de /phase/sprint_active=true sinyalini bekler; phase_bridge ana
        # parkur bitince (ANA_PARKUR_TAMAMLANDI) teleport yapip bu sinyali
        # kaldirir ve start_sprint verir. Sprint tabelalari (sign_11 /
        # sign_11_end) mesh'e gomulu -> gercek YOLO + sign_reader surer
        # (mock_perception kaldirildi).
        sprint_cfg = PARKUR_CONFIG["hizlanma"]
        spx, spy, spz, spyaw = sprint_cfg["spawn"]
        sprint_route = os.path.join(maps_dir, sprint_cfg["route"])

        bridge = Node(
            package="ika_bringup", executable="phase_bridge",
            name="phase_bridge", output="screen",
            parameters=[{
                "use_sim_time": True,
                "sprint_x": float(spx), "sprint_y": float(spy),
                "sprint_z": float(spz), "sprint_yaw": float(spyaw),
                "entity_name": "ika_car_v2",
                "settle_sec": 4.0,
                "trigger_state": "ANA_PARKUR_TAMAMLANDI",
            }],
        )

        sprint_route_node = Node(
            package="ika_bringup", executable="nav2_route_follower",
            name="nav2_route_follower_sprint", output="screen",
            parameters=[{
                "route_file": sprint_route,
                "use_sim_time": True,
                "activate_topic": "/phase/sprint_active",
            }],
        )

        # Bridge + sprint rotasini FSM ile birlikte (15 sn) baslat; ikisi de
        # teleport'a kadar susar (activate-gated). Boylece tek launch.
        actions.append(TimerAction(
            period=15.0,
            actions=[bridge, sprint_route_node]))

    return actions


def generate_launch_description():
    """Tek komutla parkur-bazli otonom sim: spawn + ekf + nav2 (+rviz +rota).

    Kullanim:
      # Ortami ac (rota kaydetmek ya da elle 2D Goal Pose vermek icin):
      ros2 launch ika_bringup autonomous_parkur.launch.py parkur:=ana

      # Tam otonom rota surusu (kaydedilmis waypoint'lerle):
      ros2 launch ika_bringup autonomous_parkur.launch.py parkur:=ana run_route:=true

      # TAM otonom + FSM (gercek YOLO algi + arbiter FSM-gated):
      ros2 launch ika_bringup autonomous_parkur.launch.py parkur:=ana run_route:=true run_fsm:=true run_yolo:=true

    parkur     : ana | hizlanma | kayar | dik  (spawn+harita+rota otomatik)
                 kayar = kayar engel hizli test dongusu (kutudan ~11 m once
                 spawn; sign_06 + kutu gecisi + donus). run_yolo:=true gerekir.
                 dik   = koridor-3 hizli test dongusu (sign_07 onunde spawn;
                 dik egim + STOP'lar + atis + yaris sonu). run_yolo:=true gerekir.
    run_route  : true ise kaydedilmis rotayi Nav2 FollowWaypoints ile surer
    run_rviz   : rviz2'yi ika_nav.rviz config'i ile acar (varsayilan true)
    run_fsm    : true ise FSM + LIDAR tracker + atis yaniti (mock_shoot) calisir;
                 arbiter otonomiyi FSM'e baglar (allow_navigation_without_fsm=
                 false). Algi gercek YOLO'dan gelir -> run_yolo:=true GEREKIR.
                 FSM SERIT_TAKIP'e girince Nav2 gecer; tabela/atis/rampa/yaris-
                 sonu FSM'de islenir.
    run_yolo   : true ise GERCEK yolo_detector + sign_reader + cone_lidar_marker
                 sim kamerasinda kosar; ciktilar canonical topic'lere gider ve
                 DOGRUDAN FSM + Nav2 costmap'i besler (TEK algi kaynagi;
                 mock_perception kaldirildi). device=cpu.

    phase_bridge : true ise UCDAN UCA PROVA: ana parkur otonom kosar, biter
                 (ANA_PARKUR_TAMAMLANDI), arac TELEPORT ile hizlanma girisine
                 tasinir ('elle tasima' temsili), sprint rota aktive olur,
                 start_sprint verilir -> HIZLANMA -> 11_end -> YARIS_TAMAMLANDI.
                 Yalnizca parkur:=ana + run_fsm:=true (+ run_yolo:=true) ile.
    fsm_from_yolo: KULLANIMDAN KALDIRILDI (mock_perception silindi; gercek YOLO
                 zaten TEK algi kaynagi ve her zaman FSM'i besler). Geriye donuk
                 komut uyumlulugu icin kabul edilir ama davranisi DEGISTIRMEZ.
                 NOT: etap tabelalari + atis hedefi ana parkur mesh'ine GOMULU
                 fiziksel objelerdir; yolo_detector bunlari tespit eder.

    == Ucdan uca prova komutu (gercek YOLO — tek algi kaynagi) ==
      ros2 launch ika_bringup autonomous_parkur.launch.py \\
          parkur:=ana run_route:=true run_fsm:=true phase_bridge:=true \\
          run_yolo:=true

    Rota dosyasi yoksa once waypoint_recorder ile kaydet:
      ros2 run ika_bringup waypoint_recorder -p out_file:=<maps>/waypoints_<parkur>.yaml
    """
    return LaunchDescription(
        [
            DeclareLaunchArgument("parkur", default_value="ana"),
            DeclareLaunchArgument("run_route", default_value="false"),
            DeclareLaunchArgument("run_rviz", default_value="true"),
            DeclareLaunchArgument("run_fsm", default_value="false"),
            DeclareLaunchArgument("run_yolo", default_value="false"),
            DeclareLaunchArgument("phase_bridge", default_value="false"),
            DeclareLaunchArgument("fsm_from_yolo", default_value="false"),
            OpaqueFunction(function=_setup),
        ]
    )
