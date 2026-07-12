#!/usr/bin/env python3
"""
Saf-Python offline smoke test (ROS 2 ortamı GEREKMEZ).

ROS modülleri stub'lanır, sadece pure-Python kritik mantık doğrulanır.
colcon test'in tam karşılığı DEĞİL — entegrasyon testi için Docker veya
Linux + ROS 2 Humble gerekir.

Kapsama:
  1. yolo_detector_node — _parse_model_spec, .engine→.pt fallback, CLASS_NAMES
  2. sign_reader_node   — _class_to_command 13 senaryo
  3. fsm_node           — State enum, tabela/algı/autonomy kritik geçişleri
  4. Config↔Model uyumu — perception_params.yaml ↔ best-3.pt names

Çalıştırma:
  python3 scripts/smoke_test_offline.py
"""

import os
import sys
import types
import importlib.util
from unittest.mock import MagicMock


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  OK   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}  {detail}")


def stub_ros_modules():
    """ROS 2 paketlerini stub'la — import edilebilir hale gelsin."""
    rclpy = types.ModuleType("rclpy")
    rclpy.node = types.ModuleType("rclpy.node")

    class _Node:
        def __init__(self, *_, **__):
            self._params = {}

        def declare_parameter(self, name, default=None, *_a, **_k):
            self._params[name] = default
            return MagicMock(value=default)

        def get_parameter(self, name):
            return MagicMock(value=self._params.get(name))

        def create_subscription(self, *_a, **_k):
            return None

        def create_publisher(self, *_a, **_k):
            return MagicMock()

        def create_timer(self, *_a, **_k):
            return MagicMock()

        def get_logger(self):
            return MagicMock()

        def get_clock(self):
            clock = MagicMock()
            clock.now.return_value.nanoseconds = 0
            return clock

        def destroy_node(self):
            pass

    rclpy.node.Node = _Node
    rclpy.init = lambda *_a, **_k: None
    rclpy.shutdown = lambda *_a, **_k: None
    rclpy.spin = lambda *_a, **_k: None

    # rclpy.qos: kamera abonelikleri (P0-3) sensor_data profili kullaniyor.
    rclpy.qos = types.ModuleType("rclpy.qos")
    rclpy.qos.qos_profile_sensor_data = MagicMock()
    sys.modules["rclpy.qos"] = rclpy.qos

    sys.modules["rclpy"] = rclpy
    sys.modules["rclpy.node"] = rclpy.node

    # std_msgs / sensor_msgs / geometry_msgs / vision_msgs stub
    for pkg in (
        "std_msgs", "sensor_msgs", "geometry_msgs", "vision_msgs", "nav_msgs"
    ):
        sys.modules[pkg] = types.ModuleType(pkg)
        msg_mod = types.ModuleType(f"{pkg}.msg")
        sys.modules[f"{pkg}.msg"] = msg_mod

    msg_classes = {
        "std_msgs.msg": [
            "String", "Bool", "Float32", "Float32MultiArray", "Header", "Int32"
        ],
        "sensor_msgs.msg": [
            "Imu", "Image", "PointCloud2", "PointField", "CameraInfo"
        ],
        "geometry_msgs.msg": [
            "Twist", "Quaternion", "PoseStamped", "PoseArray"
        ],
        "vision_msgs.msg": [
            "Detection2DArray", "Detection2D", "ObjectHypothesisWithPose"
        ],
        "nav_msgs.msg": ["Odometry", "Path"],
    }

    # Twist: linear/angular alt-nesneleri olmali (cmd.linear.x = ...).
    class _Vec3:
        def __init__(self):
            self.x = 0.0
            self.y = 0.0
            self.z = 0.0

    class _Twist:
        def __init__(self, **kw):
            self.linear = _Vec3()
            self.angular = _Vec3()
            self.__dict__.update(kw or {})

    for mod_name, cls_names in msg_classes.items():
        for cls_name in cls_names:
            if mod_name == "geometry_msgs.msg" and cls_name == "Twist":
                setattr(sys.modules[mod_name], cls_name, _Twist)
                continue
            cls = type(cls_name, (), {
                "__init__": lambda self, **kw: self.__dict__.update(kw or {}),
                "data": "",
            })
            setattr(sys.modules[mod_name], cls_name, cls)

    # cv_bridge
    cv_bridge = types.ModuleType("cv_bridge")
    cv_bridge.CvBridge = MagicMock
    sys.modules["cv_bridge"] = cv_bridge

    # ika_fsm package path için sys.path ekle
    sys.path.insert(0, os.path.join(REPO_ROOT, "src/ika_fsm"))
    sys.path.insert(0, os.path.join(REPO_ROOT, "src/ika_perception"))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
def test_yolo_detector():
    print("\n[1] yolo_detector_node")
    yd = load_module(
        "yolo_detector_node",
        os.path.join(REPO_ROOT,
                     "src/ika_perception/ika_perception/yolo_detector_node.py"),
    )
    # _parse_model_spec
    p, c = yd._parse_model_spec("models/foo.pt:cone")
    check("parse_model_spec basit", p == "models/foo.pt" and c == ["cone"])
    p, c = yd._parse_model_spec(
        "models/best-3.pt:sign_01,sign_02,target"
    )
    check("parse_model_spec çoklu", c == ["sign_01", "sign_02", "target"])
    try:
        yd._parse_model_spec("invalid_no_colon")
        check("parse_model_spec geçersiz raises", False, "raise olmadı")
    except ValueError:
        check("parse_model_spec geçersiz raises", True)

    engine_path = os.path.join(REPO_ROOT, "models", "best-3.engine")
    fallback_path = os.path.join(REPO_ROOT, "models", "best-3.pt")
    if os.path.exists(fallback_path):
        check("engine yoksa .pt fallback bulunur",
              yd._fallback_model_path(engine_path) == fallback_path)
    else:
        # Model agirliklari gitignore'lu; CI gibi ortamlarda yoklar.
        print("  SKIP best-3.pt yerel yok, fallback kontrolu atlandı")

    # CLASS_NAMES
    expected_17 = {
        "cone", "barrier",
        "sign_01", "sign_02", "sign_03", "sign_04", "sign_05",
        "sign_06", "sign_07", "sign_08", "sign_09", "sign_10",
        "sign_11", "sign_11_end", "sign_stop",
        "slider", "target",
    }
    check("CLASS_NAMES 17 sınıf", len(yd.CLASS_NAMES) == 17,
          f"got {len(yd.CLASS_NAMES)}")
    check("CLASS_NAMES içerik birebir", set(yd.CLASS_NAMES) == expected_17,
          f"diff={expected_17.symmetric_difference(set(yd.CLASS_NAMES))}")
    check("OBSTACLE_CLASSES = {cone, barrier, slider}",
          yd.OBSTACLE_CLASSES == {"cone", "barrier", "slider"})

    # Ensemble hakemligi: tabela kutusuyla ortusen cone/barrier elenir
    # (gercek foto testi 2026-07-08: tabela -> Cone 0.88 + barrier 0.79 FP).
    sign = ("sign_08", 0.97, 100.0, 100.0, 300.0, 300.0)
    cone_on_sign = ("cone", 0.88, 110.0, 110.0, 290.0, 290.0)
    barrier_on_sign = ("barrier", 0.79, 90.0, 95.0, 310.0, 305.0)
    cone_far = ("cone", 0.85, 500.0, 100.0, 600.0, 250.0)
    slider_on_sign = ("slider", 0.8, 110.0, 110.0, 290.0, 290.0)
    out = yd._suppress_sign_overlaps(
        [sign, cone_on_sign, barrier_on_sign, cone_far, slider_on_sign])
    check("tabela üstü cone/barrier FP elenir",
          cone_on_sign not in out and barrier_on_sign not in out)
    check("tabela tespiti korunur", sign in out)
    check("uzaktaki gerçek cone korunur", cone_far in out)
    check("slider tabelayla örtüşse de elenmez (fiziksel engel)",
          slider_on_sign in out)
    check("tabela yoksa hiçbir şey elenmez",
          yd._suppress_sign_overlaps([cone_on_sign, cone_far])
          == [cone_on_sign, cone_far])
    check("_overlap_ratio tam kapsama = 1.0",
          yd._overlap_ratio((110, 110, 290, 290), (100, 100, 300, 300)) == 1.0)
    check("_overlap_ratio ayrık = 0.0",
          yd._overlap_ratio((500, 100, 600, 250), (100, 100, 300, 300)) == 0.0)


# ---------------------------------------------------------------------------
def test_sign_reader():
    print("\n[2] sign_reader_node")
    sr = load_module(
        "sign_reader_node",
        os.path.join(REPO_ROOT,
                     "src/ika_perception/ika_perception/sign_reader_node.py"),
    )
    fn = sr.SignReaderNode._class_to_command
    cases = [
        ("sign_01", "parkur_sign:1"),
        ("sign_05", "parkur_sign:5"),
        ("sign_10", "parkur_sign:10"),
        ("sign_11", "parkur_sign:11"),
        ("sign_11_end", "parkur_sign:11_end"),
        ("sign_stop", "stop"),
        ("cone", None),
        ("barrier", None),
        ("slider", None),
        ("target", None),
        ("sign_99", None),  # range dışı (>11)
        ("sign_00", None),  # range dışı (<1)
        ("garbage", None),
    ]
    for inp, exp in cases:
        got = fn(inp)
        check(f"_class_to_command({inp!r})", got == exp,
              f"got={got!r} exp={exp!r}")

    # ---- SignSequencer (katman 1+2+3) senaryolari --------------------
    # focal=300, tabela boyu 0.5 m -> bbox_h = 150/mesafe piksel.
    def bb(dist):
        return 150.0 / dist

    seq = sr.SignSequencer(focal_px=300.0, sign_height_m=0.5,
                           near_dist_m=3.0, stop_dist_m=2.0,
                           pass_confirm_sec=0.5, edge_frac=0.8,
                           min_near_frames=3, skip_tolerance=1,
                           stop_rearm_sec=4.0, image_width=640)
    t = 0.0

    # 1) Uc tabela birden UZAKTAN gorunuyor -> hicbir sey yayinlanmaz
    out = []
    for _ in range(5):
        out += seq.update([("sign_01", 320, bb(8.0)),
                           ("sign_02", 340, bb(9.4)),
                           ("sign_03", 360, bb(10.8))], t)
        t += 0.1
    check("uzaktaki 3 tabela tetiklemez", out == [], f"got={out}")

    # 2) sign_01 yaklasti (2.5 m, 3 kare) -> ARM ama heniz komut yok
    for _ in range(3):
        out += seq.update([("sign_01", 320, bb(2.5))], t)
        t += 0.1
    check("yakin tabela ARM olur ama gorunurken tetiklemez",
          out == [], f"got={out}")

    # 3) sign_01 kayboldu (hizasi gecildi) -> parkur_sign:1
    for _ in range(7):
        out += seq.update([], t)
        t += 0.1
    check("gecince tetikler (kaybolma)", out == ["parkur_sign:1"],
          f"got={out}")

    # 4) Sira disi: etap 1'deyken sign_04 (izinli {2,3}) reddedilir
    out = []
    for _ in range(3):
        out += seq.update([("sign_04", 320, bb(2.0))], t)
        t += 0.1
    for _ in range(7):
        out += seq.update([], t)
        t += 0.1
    check("sira disi tabela reddedilir", out == [], f"got={out}")

    # 5) sign_02 yakin + kadraj kenarina kayiyor -> kenar-cikisi tetigi
    out = []
    for _ in range(3):
        out += seq.update([("sign_02", 320, bb(2.0))], t)
        t += 0.1
    out += seq.update([("sign_02", 600, bb(1.2))], t)  # kenara kaydi
    t += 0.1
    check("kenar cikisiyla tetikler", out == ["parkur_sign:2"],
          f"got={out}")

    # 6) Skip toleransi: etap 2'de sign_04 (izinli {3,4}) kabul edilir
    out = []
    for _ in range(3):
        out += seq.update([("sign_04", 320, bb(2.0))], t)
        t += 0.1
    for _ in range(7):
        out += seq.update([], t)
        t += 0.1
    check("skip toleransi (3 kacirildi, 4 kabul)",
          out == ["parkur_sign:4"], f"got={out}")

    # 7) STOP: yakinlik tetigi (gecis beklemez) + tekrar-kurma
    out = []
    for _ in range(3):
        out += seq.update([("sign_stop", 320, bb(1.5))], t)
        t += 0.1
    check("stop yakinlikta tetikler", out == ["stop"], f"got={out}")
    out = []
    for _ in range(3):
        out += seq.update([("sign_stop", 320, bb(1.5))], t)
        t += 0.1
    check("stop rearm suresi dolmadan tekrarlamaz", out == [],
          f"got={out}")
    t += 4.5   # rearm suresi doldu
    out = []
    for _ in range(3):
        out += seq.update([("sign_stop", 320, bb(1.5))], t)
        t += 0.1
    check("stop rearm sonrasi yeniden tetikler", out == ["stop"],
          f"got={out}")

    # 8) Yaris sonu: etap 11'deyken sign_11_end
    seq.stage = 11
    out = []
    for _ in range(3):
        out += seq.update([("sign_11_end", 320, bb(2.0))], t)
        t += 0.1
    for _ in range(7):
        out += seq.update([], t)
        t += 0.1
    check("sign_11_end -> parkur_sign:11_end",
          out == ["parkur_sign:11_end"], f"got={out}")

    # 9) Etap-bazli erken tetik override (kayar engel etabi 6 icin):
    #    SIRADAKI etap gorunur gorunmez (3 kare, 8 m) HEMEN tetiklenir.
    seq_ov = sr.SignSequencer(focal_px=300.0, sign_height_m=0.5,
                              near_dist_m=3.0, stop_dist_m=2.0,
                              pass_confirm_sec=0.5, edge_frac=0.8,
                              min_near_frames=3, skip_tolerance=1,
                              stop_rearm_sec=4.0, image_width=640,
                              near_dist_overrides={6: 9.0})
    seq_ov.stage = 5
    t2 = 0.0
    out = []
    for _ in range(3):
        out += seq_ov.update([("sign_06", 320, bb(8.0))], t2)  # d=8 m
        t2 += 0.1
    check("override: siradaki etap gorunce (8 m) HEMEN tetiklenir",
          out == ["parkur_sign:6"] and seq_ov.stage == 6,
          f"got={out} stage={seq_ov.stage}")

    # 9b) Override etabina UZAK titresim etap ATLATMAZ: etap 4'teyken
    #     (6 = stage+2, sight yasak) 6 uzaktan arm olup kaybolursa
    #     gecis KANITI yoktur -> tetiklenmez.
    seq_fl = sr.SignSequencer(focal_px=300.0, sign_height_m=0.5,
                              near_dist_m=3.0, stop_dist_m=2.0,
                              pass_confirm_sec=0.5, edge_frac=0.8,
                              min_near_frames=3, skip_tolerance=1,
                              stop_rearm_sec=4.0, image_width=640,
                              near_dist_overrides={6: 9.0})
    seq_fl.stage = 4
    t3 = 0.0
    out = []
    for _ in range(3):
        out += seq_fl.update([("sign_06", 320, bb(8.0))], t3)  # arm (uzak)
        t3 += 0.1
    for _ in range(7):
        out += seq_fl.update([], t3)   # uzakta kayboldu (YOLO titremesi)
        t3 += 0.1
    check("override: uzak titresim etap atlatmaz (4'te 6 tetiklenmez)",
          out == [] and seq_fl.stage == 4,
          f"got={out} stage={seq_fl.stage}")

    # Override YOKKEN ayni mesafe (8 m) etap 6'yi ARM ETMEZ (kontrol).
    seq_no = sr.SignSequencer(focal_px=300.0, sign_height_m=0.5,
                              near_dist_m=3.0, stop_dist_m=2.0,
                              pass_confirm_sec=0.5, edge_frac=0.8,
                              min_near_frames=3, skip_tolerance=1,
                              stop_rearm_sec=4.0, image_width=640)
    seq_no.stage = 5
    t4 = 0.0
    for _ in range(3):
        seq_no.update([("sign_06", 320, bb(8.0))], t4)
        t4 += 0.1
    armed_no = seq_no._cands.get(6, {}).get("armed", False)
    check("override yokken etap 6 uzaktan (8 m) ARM OLMAZ",
          not armed_no, f"cands={seq_no._cands.get(6)}")


# ---------------------------------------------------------------------------
def test_fsm():
    print("\n[3] fsm_node")
    fsm_pkg_init = os.path.join(REPO_ROOT, "src/ika_fsm/ika_fsm/__init__.py")
    if not os.path.exists(fsm_pkg_init):
        # Boş __init__ değilse oluşturma — yine de import için dosya gerekir
        pass

    # Paketi import edelim (sys.path'e eklendi)
    fsm = load_module(
        "fsm_node_test",
        os.path.join(REPO_ROOT, "src/ika_fsm/ika_fsm/fsm_node.py"),
    )
    State = fsm.State
    check("State.YARIS_TAMAMLANDI var",
          hasattr(State, "YARIS_TAMAMLANDI"))
    # 7 top-level + 6 TAM_OTONOM substate = 13 (ANA_PARKUR_TAMAMLANDI eklendi)
    check("State sayısı 13", len(State) == 13,
          f"got {len(State)}")
    check("State.ANA_PARKUR_TAMAMLANDI var",
          hasattr(State, "ANA_PARKUR_TAMAMLANDI"))

    # FSMNode instance oluştur — ROS stub'lar sayesinde
    node = fsm.FSMNode()

    # _handle_tabela: parkur_sign:end → YARIS_TAMAMLANDI
    node.state = State.TABELA_OKUMA
    node.sign_command = "parkur_sign:end"
    node._handle_tabela()
    check("parkur_sign:end → YARIS_TAMAMLANDI",
          node.state == State.YARIS_TAMAMLANDI,
          f"got state={node.state.name}")
    check("parkur_sign:end sign_command temizlendi",
          node.sign_command == "")

    # parkur_sign:5 → SERIT_TAKIP (etap girişi normal)
    node.state = State.TABELA_OKUMA
    node.sign_command = "parkur_sign:5"
    node._handle_tabela()
    check("parkur_sign:5 → SERIT_TAKIP",
          node.state == State.SERIT_TAKIP)

    # --- _sign_cb gorev-ilerleme kapilari (derinlemesine savunma) ---
    def sign_msg(data):
        return types.SimpleNamespace(data=data)

    node.current_stage = 7
    node.sign_command = ""
    node._sign_cb(sign_msg("parkur_sign:6"))
    check("geri giden etap reddedilir (7 iken 6)",
          node.current_stage == 7 and node.sign_command == "",
          f"stage={node.current_stage} cmd={node.sign_command!r}")

    node._sign_cb(sign_msg("parkur_sign:8"))
    check("ileri giden etap kabul edilir (7 -> 8)",
          node.current_stage == 8, f"stage={node.current_stage}")

    node.current_stage = 5
    node.sign_command = ""
    node._sign_cb(sign_msg("parkur_sign:11_end"))
    check("erken 11_end reddedilir (etap 5)",
          node.sign_command == "", f"cmd={node.sign_command!r}")

    node.current_stage = 10
    node._sign_cb(sign_msg("parkur_sign:11_end"))
    check("gec 11_end kabul edilir (etap 10)",
          node.sign_command == "parkur_sign:11_end",
          f"cmd={node.sign_command!r}")

    # --- Gorev fazi katmani (sartname 6.1: ana parkur / hizlanma ayri) ---
    node.sign_command = ""
    node.current_stage = 5
    node._sign_cb(sign_msg("parkur_sign:11"))
    check("sign_11 ana parkur ortasinda reddedilir (etap 5)",
          node.sign_command == "" and node.current_stage == 5,
          f"cmd={node.sign_command!r} stage={node.current_stage}")

    node.current_stage = 0
    node._sign_cb(sign_msg("parkur_sign:11"))
    check("sign_11 bagimsiz sprint kosusunda kabul edilir (etap 0)",
          node.sign_command == "parkur_sign:11",
          f"cmd={node.sign_command!r}")

    node.sign_command = ""
    node.current_stage = 0
    node.state = State.HIZLANMA
    node.sprint_end_sign_seen = False
    node._sign_cb(sign_msg("parkur_sign:11_end"))
    check("HIZLANMA'da 11_end sprint bitis bayragini set eder",
          node.sprint_end_sign_seen is True and node.sign_command == "",
          f"seen={node.sprint_end_sign_seen} cmd={node.sign_command!r}")

    # Ana parkur bitisi: etap 10 + rota sonuna varis -> ANA_PARKUR_TAMAMLANDI
    node.state = State.SERIT_TAKIP
    node.current_stage = 10
    node.route_points = [(0.0, 0.0), (10.0, 0.0)]
    node.odom_position = (9.5, 0.2)
    node._handle_serit_takip()
    check("etap 10 + rota sonu → ANA_PARKUR_TAMAMLANDI",
          node.state == State.ANA_PARKUR_TAMAMLANDI,
          f"got state={node.state.name}")

    # ANA_PARKUR_TAMAMLANDI'dan start_sprint kabul edilir
    node.autonomy_enabled = True
    node._command_cb(sign_msg("start_sprint"))
    check("ANA_PARKUR_TAMAMLANDI'dan start_sprint → HIZLANMA",
          node.state == State.HIZLANMA,
          f"got state={node.state.name}")

    # --- HIZLANMA guvenli (rampali) durus: 11_end aninda DURMAZ, kademeli ---
    # Gercek artan zaman veren sahte clock (mock now()=0 _state_duration'i
    # patlatiyordu; burada gercek saniye ilerlemesi lazim).
    class _FakeInstant:
        def __init__(self, ns):
            self.nanoseconds = ns

        def __sub__(self, other):
            return _FakeInstant(self.nanoseconds - other.nanoseconds)

    class _FakeClock:
        def __init__(self):
            self.t = 0.0

        def now(self):
            return _FakeInstant(int(self.t * 1e9))

    fake_clock = _FakeClock()
    node.get_clock = lambda: fake_clock

    node.state = State.HIZLANMA
    node.sprint_start_position = (0.0, 0.0)
    node.sprint_stop_start = None
    node.sprint_decel_active = False
    node.sprint_pass_start_pos = None
    node.sprint_cmd_v = 5.5            # arac tam hizda
    node.sprint_end_sign_seen = True   # 11_end goruldu
    node.state_start_time = fake_clock.now()
    node.odom_position = (0.0, 5.0)    # mesafe < 33 (bitisi 11_end tetikler)
    node._handle_hizlanma()
    # 11_end -> ANI durmaz, ONCE tabelayi gec fazi (decel HENUZ degil)
    check("11_end -> ANI durmaz, once tabela GECME fazina girer",
          node.sprint_pass_start_pos is not None
          and node.sprint_decel_active is False
          and node.sprint_stop_start is None,
          f"pass={node.sprint_pass_start_pos} "
          f"decel={node.sprint_decel_active} stop={node.sprint_stop_start}")
    # tabelayi gecerken TAM HIZ korunur (yavaslamamali)
    node._handle_hizlanma()
    check("tabela gecilirken tam hiz korunur",
          node.sprint_cmd_v == 5.5 and node.sprint_decel_active is False,
          f"v={node.sprint_cmd_v} decel={node.sprint_decel_active}")
    # pass_margin kadar ilerle -> decel fazina gecmeli
    node.odom_position = (0.0, 5.0 + node.sprint_pass_margin_m + 0.1)
    node._handle_hizlanma()
    check("pass_margin gecilince rampali durus baslar",
          node.sprint_decel_active is True
          and node.sprint_pass_start_pos is None,
          f"decel={node.sprint_decel_active} pass={node.sprint_pass_start_pos}")
    # decel fazinda hiz her dongu AZALMALI
    v_before = node.sprint_cmd_v
    node._handle_hizlanma()
    check("rampali durusta hiz azaliyor",
          node.sprint_cmd_v < v_before,
          f"once={v_before} sonra={node.sprint_cmd_v}")
    # yeterince dongu -> tam durur, fren + bekleme fazi
    for _ in range(300):
        node._handle_hizlanma()
        if node.sprint_stop_start is not None:
            break
    check("rampali durus tamamlanir: arac durur (stop_start set)",
          node.sprint_stop_start is not None and node.sprint_cmd_v == 0.0,
          f"stop={node.sprint_stop_start} v={node.sprint_cmd_v}")
    # bekleme suresi dolunca 11_end goruldugu icin YARIS_TAMAMLANDI
    fake_clock.t += node.sprint_stop_hold_sec + 1.0
    node._handle_hizlanma()
    check("durus + bekleme sonrasi (11_end) -> YARIS_TAMAMLANDI",
          node.state == State.YARIS_TAMAMLANDI,
          f"got state={node.state.name}")

    # mesafe/timeout bitisi (11_end GORULMEDI): pass fazi ATLANIR, dogrudan
    # decel. Emniyet freni.
    node.state = State.HIZLANMA
    node.sprint_start_position = (0.0, 0.0)
    node.sprint_stop_start = None
    node.sprint_decel_active = False
    node.sprint_pass_start_pos = None
    node.sprint_cmd_v = 5.5
    node.sprint_end_sign_seen = False   # 11_end YOK
    node.state_start_time = fake_clock.now()
    node.odom_position = (0.0, 33.5)    # mesafe >= 33 -> emniyet bitisi
    node._handle_hizlanma()
    check("mesafe bitisi (11_end yok) -> pass ATLANIR, dogrudan decel",
          node.sprint_decel_active is True
          and node.sprint_pass_start_pos is None,
          f"decel={node.sprint_decel_active} pass={node.sprint_pass_start_pos}")

    # --- Egiklik kapisi: arac egikken etap tabelasi bekletilir ---
    node.state = State.SERIT_TAKIP
    node.current_stage = 1
    node.sign_command = ""
    node.pending_sign = None
    node.current_pitch = 0.2   # ~11.5 deg (su cukurunda)
    node._sign_cb(sign_msg("parkur_sign:2"))
    check("egikken etap tabelasi bekletilir",
          node.sign_command == "" and node.current_stage == 1
          and node.pending_sign == "parkur_sign:2",
          f"cmd={node.sign_command!r} stage={node.current_stage} "
          f"pending={node.pending_sign!r}")
    node.current_pitch = 0.0   # arac duzlesti
    node._apply_pending_sign()
    check("duzlesince bekletilen etap uygulanir",
          node.current_stage == 2 and node.pending_sign is None,
          f"stage={node.current_stage} pending={node.pending_sign!r}")
    # stop egiklikten ETKILENMEZ (emniyet komutu aninda islenir)
    node.current_pitch = 0.2
    node.sign_command = ""
    node._sign_cb(sign_msg("stop"))
    check("egikken stop komutu bekletilmez",
          node.sign_command == "stop", f"cmd={node.sign_command!r}")

    # Sonraki testler icin durumu temizle
    node.state = State.BEKLEME_IDLE
    node.sign_command = ""
    node.current_stage = 0
    node.route_points = []
    node.odom_position = None
    node.sprint_end_sign_seen = False
    node.pending_sign = None
    node.current_pitch = 0.0

    def detection_msg(cls_name, score=0.90):
        hyp = types.SimpleNamespace(class_id=cls_name, score=score)
        result = types.SimpleNamespace(hypothesis=hyp)
        det = types.SimpleNamespace(results=[result])
        return types.SimpleNamespace(detections=[det])

    node.state = State.SERIT_TAKIP
    node._detections_cb(detection_msg("target"))
    check("/detections target bayragi set eder",
          node.target_detected is True)
    node._handle_serit_takip()
    check("target → ATIS_MODU",
          node.state == State.ATIS_MODU,
          f"got state={node.state.name}")
    node.shoot_completed = True
    node._handle_atis()
    check("atis tamamlaninca target tekrar tetiklenmez",
          node.target_sequence_completed is True and node.target_detected is False)

    node.state = State.SERIT_TAKIP
    node._detections_cb(detection_msg("slider"))
    check("/detections slider engel bayragi set eder",
          node.obstacle_detected is True)
    node._handle_serit_takip()
    check("slider → ENGEL_ALGILAMA",
          node.state == State.ENGEL_ALGILAMA,
          f"got state={node.state.name}")

    node.state = State.SERIT_TAKIP
    node._autonomy_cb(types.SimpleNamespace(data=False))
    check("/autonomy_enable=false → ACIL_DURDURMA",
          node.state == State.ACIL_DURDURMA,
          f"got state={node.state.name}")

    # BATTERY/CONNECTION startup checks artik sahte True degil,
    # /system_status'tan veya recency'den geliyor.
    node2 = fsm.FSMNode()
    node2.startup_step = fsm.StartupCheck.BATTERY
    node2.system_status_seen = False
    node2._advance_startup()
    check("BATTERY adimi system_status yoksa ilerlemiyor",
          node2.startup_step == fsm.StartupCheck.BATTERY)

    node2._system_status_cb(
        types.SimpleNamespace(battery_ok=True))
    node2._advance_startup()
    check("BATTERY adimi system_status.battery_ok=True ile ilerliyor",
          node2.startup_step == fsm.StartupCheck.CONNECTION)

    node2._advance_startup()
    check("CONNECTION adimi recent system_status ile DONE'a geciyor",
          node2.startup_step == fsm.StartupCheck.DONE)

    node3 = fsm.FSMNode()
    node3.startup_step = fsm.StartupCheck.CONNECTION
    node3.system_status_last_time = None
    node3._advance_startup()
    check("CONNECTION adimi heartbeat yoksa ilerlemiyor",
          node3.startup_step == fsm.StartupCheck.CONNECTION)


# ---------------------------------------------------------------------------
def test_config_model_consistency():
    print("\n[4] config↔model tutarlılığı")
    try:
        import yaml
    except ImportError:
        check("PyYAML kurulu", False, "pip install pyyaml")
        return

    cfg_path = os.path.join(
        REPO_ROOT, "src/ika_perception/config/perception_params.yaml")
    cfg = yaml.safe_load(open(cfg_path))
    specs = cfg["yolo_detector"]["ros__parameters"]["models"]
    check("3 model tanımlı", len(specs) == 3, f"got {len(specs)}")

    # best-3.pt yerel mevcutsa names ile karşılaştır
    best3 = os.path.join(REPO_ROOT, "models/best-3.pt")
    if not os.path.exists(best3):
        print("  SKIP best-3.pt yerel yok, model↔config karşılaştırma atlandı")
        return

    try:
        import torch
    except ImportError:
        print("  SKIP torch yok, model isim doğrulaması atlandı")
        return

    ck = torch.load(best3, map_location="cpu", weights_only=False)
    # Ultralytics checkpoint'lerinde agirliklar 'ema'da olabilir ('model'
    # None). YOLO() yuklerken ema'yi tercih eder; ayni sirayla bak.
    mdl = ck.get("ema") if ck.get("ema") is not None else ck.get("model")
    real_names = mdl.names
    expected = [c.strip() for c in specs[2].split(":", 1)[1].split(",")]
    # KUME karsilastir (sira degil): yolo_detector id_map'i model.names'ten
    # kurar (P1-3), config listesi yalniz beyan/karsilastirma icindir.
    diff = set(real_names.values()).symmetric_difference(set(expected))
    check("best-3.pt names ↔ config (kume)", not diff, f"diff={diff}")

    # Uzman modeller (cone/barrier): ic ad buyuk/kucuk harf farkli olabilir
    # (orn. cone_best.pt -> 'Cone'). yolo_detector _normalize_class_name ile
    # esler; burada normalize edilmis adin CLASS_NAMES'e dustugunu dogrula.
    yd = load_module(
        "yolo_detector_node",
        os.path.join(REPO_ROOT,
                     "src/ika_perception/ika_perception/yolo_detector_node.py"),
    )
    check("_normalize_class_name('Cone') == 'cone'",
          yd._normalize_class_name("Cone") == "cone")
    for spec_idx, mdl_file in ((0, "models/cone_best.pt"),
                               (1, "models/barrier_best.pt")):
        mdl_path = os.path.join(REPO_ROOT, mdl_file)
        if not os.path.exists(mdl_path):
            print(f"  SKIP {mdl_file} yerel yok, isim kontrolu atlandı")
            continue
        ck_m = torch.load(mdl_path, map_location="cpu", weights_only=False)
        mdl_m = (ck_m.get("ema") if ck_m.get("ema") is not None
                 else ck_m.get("model"))
        names_m = list(mdl_m.names.values())
        normalized = {yd._normalize_class_name(n) for n in names_m}
        declared = {c.strip().lower()
                    for c in specs[spec_idx].split(":", 1)[1].split(",")}
        check(f"{os.path.basename(mdl_file)} names (normalize) ↔ config",
              normalized == declared,
              f"model={sorted(normalized)} config={sorted(declared)}")
        unknown = normalized - set(yd.CLASS_NAMES)
        check(f"{os.path.basename(mdl_file)} siniflari CLASS_NAMES'te",
              not unknown, f"bilinmeyen={sorted(unknown)}")


# ---------------------------------------------------------------------------
def main():
    print("IKA 2026 offline smoke test")
    print(f"Repo: {REPO_ROOT}")
    stub_ros_modules()

    test_yolo_detector()
    test_sign_reader()
    test_fsm()
    test_config_model_consistency()

    total = PASS + FAIL
    print(f"\n{'=' * 60}")
    print(f"Sonuç: {PASS}/{total} geçti, {FAIL} başarısız")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
