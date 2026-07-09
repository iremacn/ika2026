"""
IKA 2026 - Ana Durum Makinesi (FSM) Node'u

Sartname 2026 §1.1: yalnizca iki final kosusu vardir -> (1) Manuel (uzaktan-
kontrollu) ve (2) Tam-Otonom (otonom surus + OTONOM ATIS). Yari-otonom mod /
atisi operatore devir YOKTUR; otonom kosu atisi da otonom yapar. Ayrica ana
parkurdan ayri 30 m hizlanma gorevi (§6.11).

Top-level state'ler:
  BASLANGIC_KONTROL → Sensor/Motor/Batarya/Baglanti check
  BEKLEME_IDLE      → Mod secimi bekleme
  MANUEL_MOD        → 1. Kosu - tam operator kontrolu (ELRS)
  TAM_OTONOM        → 2. Kosu - resmi otonom kosu (alt state machine, otonom atis)
  ACIL_DURDURMA     → Emergency stop (her yerden)

TAM_OTONOM alt durumlari:
  SERIT_TAKIP, ENGEL_ALGILAMA, TABELA_OKUMA, RAMPA_MODU, ATIS_MODU, HIZLANMA

Gecis tetikleyicileri:
  - IMU pitch > 15° → RAMPA_MODU
  - YOLOv8 "target" class → ATIS_MODU
  - YOLOv8/LIDAR engel (cone, barrier, slider) → ENGEL_ALGILAMA
  - /sign/command (parkur_sign, stop) → TABELA_OKUMA
  - Emergency button → ACIL_DURDURMA
  - /run_mode (String) → "manuel"/"tam_otonom"
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String, Bool, Float32, Float32MultiArray, Int32
from geometry_msgs.msg import Twist
from sensor_msgs.msg import Imu
from nav_msgs.msg import Odometry

import math
from enum import Enum, auto

try:
    from vision_msgs.msg import Detection2DArray
    _HAS_VISION_MSGS = True
except ImportError:
    _HAS_VISION_MSGS = False

try:
    from ika_msgs.msg import SystemStatus
    _HAS_SYSTEM_STATUS = True
except ImportError:
    _HAS_SYSTEM_STATUS = False

import time


class State(Enum):
    # Top-level
    BASLANGIC_KONTROL = auto()
    BEKLEME_IDLE = auto()
    MANUEL_MOD = auto()
    TAM_OTONOM = auto()
    ACIL_DURDURMA = auto()
    YARIS_TAMAMLANDI = auto()  # sign_11_end algilandi — fren kilitli, terminal

    # TAM_OTONOM alt-state'leri (substates)
    SERIT_TAKIP = auto()
    ENGEL_ALGILAMA = auto()
    TABELA_OKUMA = auto()
    RAMPA_MODU = auto()
    ATIS_MODU = auto()
    HIZLANMA = auto()


# Hangi alt-state hangi top-level moda ait
TAM_OTONOM_SUBSTATES = {
    State.SERIT_TAKIP, State.ENGEL_ALGILAMA, State.TABELA_OKUMA,
    State.RAMPA_MODU, State.ATIS_MODU, State.HIZLANMA,
}
AUTONOMOUS_STATES = {
    State.TAM_OTONOM,
    *TAM_OTONOM_SUBSTATES,
}

# Brake politikasi (audit_2026-05-16.md P0 fix):
# Teensy boot'ta fren AKTIF, FSM acikça birakmazsa arac hareket etmez.
# State giris action'lari `_change_state`'te bu set'lere bakarak fren ayarlar.
#
# MOVING: arac hareket halinde olmali -> brake(False)
# STOPPED: arac duruyor olmali -> brake(True)
# (RAMPA_MODU ve ENGEL_ALGILAMA'da brake handler'lar dinamik yonetiyor;
#  ATIS_MODU sartname §6.10 sabit duruşta otonom atis -> stopped sayilir.)
MOVING_STATES = {
    State.MANUEL_MOD,
    State.TAM_OTONOM,
    State.SERIT_TAKIP,
    State.HIZLANMA,
    State.TABELA_OKUMA,
}
STOPPED_STATES = {
    State.BASLANGIC_KONTROL,
    State.BEKLEME_IDLE,
    State.ACIL_DURDURMA,
    State.YARIS_TAMAMLANDI,
    State.ATIS_MODU,
}

# Etap-bazli "hazirlikli surus" hizi (km/h). Zorlu zemin etaplarinda arac
# uygun hizla girsin. /fsm/speed_limit_kmh -> speed_limit_adapter -> Nav2
# max_vel_x. Etap tabelasi (sign_N) gelince yayinlanir.
#   etap 1 = su gecisi   -> momentum (islak zemin + cukurdan cikis)
#   etap 2 = cakilli yol -> dikkatli (kaymayi azalt)
#   etap 4 = dik engel   -> momentum (engeli asmak icin)
#
# !!! SAHA ONCESI DOGRULA (2026-07-08 denetimi): resmi sartname etap
# listesinde (docs/YARISMA_ISABET_RAPORU.md tablo 1) etap 4 = TUMSEK,
# dik engel = etap 7. Bu harita sim dunyasindaki dizilime gore tune edildi.
# Gercek parkurda tumsege 2.5 m/s momentumla girmek -5 ceza riskidir;
# tabela numaralari sahada teyit edilip gerekirse {4} -> {7} tasinmali.
STAGE_SPEED_KMH = {
    1: 9.0,   # ~2.5 m/s momentum
    2: 5.0,   # ~1.4 m/s dikkatli
    4: 9.0,   # ~2.5 m/s momentum
}
DEFAULT_STAGE_SPEED_KMH = 7.2   # ~2.0 m/s (normal surus)


class StartupCheck(Enum):
    """BASLANGIC_KONTROL alt akis - ardisik kontroller."""
    SENSOR = auto()
    MOTOR = auto()
    BATTERY = auto()
    CONNECTION = auto()
    DONE = auto()


class FSMNode(Node):
    """Ana otonom surusu durum makinesi."""

    def __init__(self):
        super().__init__("fsm_node")

        # Parametreler
        self.declare_parameter("ramp_pitch_threshold_deg", 15.0)
        self.declare_parameter("ramp_stop_duration_sec", 2.0)
        # Rampa 2sn duruş SONRASI nazik kalkış: FSM ileri hizi yumusak rampalar
        # (Nav2'ye birakmaz). Geri kaymayi ve patinaji onler. 0.8 m/s^2 egimde
        # tekerlegin grip'ten hizli donmesini engeller (kayma esiginin altinda).
        self.declare_parameter("ramp_restart_accel_mps2", 0.8)
        self.declare_parameter("ramp_restart_max_vel_mps", 1.2)
        # Nazik kick suresi: 2sn durus sonrasi FSM bu kadar sure DUZ ileri hiz
        # verir (geri kaymayi onle + hareketi baslat), sonra Nav2'ye birakir.
        # Nav2 merkezli global yolu takip edip araci ORTALAYARAK tepeye surer
        # (roll-heuristik yerine guvenilir yol-takibi -> capraz cikma cozulur).
        self.declare_parameter("ramp_kick_duration_sec", 0.8)
        self.declare_parameter("shoot_max_attempts", 3)
        self.declare_parameter("startup_check_timeout_sec", 10.0)
        self.declare_parameter("detections_topic", "/detections")
        self.declare_parameter("detection_confidence_threshold", 0.5)
        self.declare_parameter("target_class", "target")
        self.declare_parameter("obstacle_classes", ["cone", "barrier", "slider"])
        self.declare_parameter("startup_checks_enabled", True)
        self.declare_parameter("sprint_distance_m", 30.0)
        self.declare_parameter("sprint_max_speed_mps", 3.0)
        self.declare_parameter("sprint_acceleration_mps2", 1.5)
        self.declare_parameter("sprint_timeout_sec", 20.0)
        self.declare_parameter("sprint_stop_hold_sec", 2.0)
        # P1-8: atis kamerasi olurse shooting node COMPLETED yayinlamaz;
        # FSM ATIS_MODU'da sonsuz kalmasin (3 deneme x 8s + marj).
        self.declare_parameter("atis_timeout_sec", 30.0)

        self.ramp_pitch_thresh = math.radians(
            self.get_parameter("ramp_pitch_threshold_deg").value
        )
        self.ramp_stop_duration = self.get_parameter("ramp_stop_duration_sec").value
        self.ramp_restart_accel = float(
            self.get_parameter("ramp_restart_accel_mps2").value)
        self.ramp_restart_max_vel = float(
            self.get_parameter("ramp_restart_max_vel_mps").value)
        self.ramp_kick_duration = float(
            self.get_parameter("ramp_kick_duration_sec").value)
        self.shoot_max_attempts = self.get_parameter("shoot_max_attempts").value
        self.detection_conf_thresh = self.get_parameter(
            "detection_confidence_threshold").value
        self.target_class = self.get_parameter("target_class").value
        self.obstacle_classes = set(self.get_parameter("obstacle_classes").value)
        self.sprint_distance_m = float(
            self.get_parameter("sprint_distance_m").value)
        self.sprint_max_speed_mps = float(
            self.get_parameter("sprint_max_speed_mps").value)
        self.sprint_acceleration_mps2 = float(
            self.get_parameter("sprint_acceleration_mps2").value)
        self.sprint_timeout_sec = float(
            self.get_parameter("sprint_timeout_sec").value)
        self.atis_timeout_sec = float(
            self.get_parameter("atis_timeout_sec").value)
        self.sprint_stop_hold_sec = float(
            self.get_parameter("sprint_stop_hold_sec").value)

        # Durum
        self.startup_checks_enabled = bool(
            self.get_parameter("startup_checks_enabled").value)
        self.state = (
            State.BASLANGIC_KONTROL
            if self.startup_checks_enabled else State.BEKLEME_IDLE
        )
        self.prev_state = None
        self.run_mode = None  # "manuel" / "tam_otonom"
        self.state_start_time = self.get_clock().now()

        # BASLANGIC_KONTROL alt-akis
        self.startup_step = StartupCheck.SENSOR
        self.battery_ok = False
        self.motors_ok = False
        self.connection_ok = False

        # Sensor verileri
        self.current_pitch = 0.0
        self.current_roll = 0.0
        self.emergency_active = False
        self.sign_command = ""
        self.obstacle_detected = False
        self.yolo_obstacle_detected = False
        self.moving_obstacle_detected = False
        self.target_detected = False
        self.target_sequence_completed = False
        self.sensors_ok = False
        self.autonomy_enabled = True
        # /motor_feedback recency (audit P1.6): bir kez gorulup unutulmasin
        self.last_motor_feedback_time = None
        self.declare_parameter("motor_feedback_timeout_sec", 1.0)
        self.motor_feedback_timeout = float(
            self.get_parameter("motor_feedback_timeout_sec").value)
        self.shoot_count = 0
        self.shoot_completed = False  # shooting node atis bitirdi sinyali

        # Rampa DUR-KALK state
        self.ramp_stopped = False
        self.ramp_stop_start = None
        self.ramp_stop_completed = False
        self.ramp_restart_start = None   # nazik kalkis rampasi baslangici
        self.current_stage = 0
        self.odom_position = None
        self.sprint_start_position = None
        self.sprint_stop_start = None

        # --- Subscribers ---
        self.create_subscription(Imu, "/imu/data", self._imu_cb, 10)
        self.create_subscription(Odometry, "/odometry/filtered", self._odom_cb, 10)
        self.create_subscription(String, "/sign/command", self._sign_cb, 10)
        self.create_subscription(Bool, "/emergency_stop", self._emergency_cb, 10)
        self.create_subscription(String, "/fsm/command", self._command_cb, 10)
        self.create_subscription(String, "/run_mode", self._run_mode_cb, 10)
        self.create_subscription(String, "/shoot/status", self._shoot_status_cb, 10)
        self.create_subscription(Bool, "/autonomy_enable", self._autonomy_cb, 10)
        self.create_subscription(Bool, "/perception/moving_obstacle/detected",
                                 self._moving_obstacle_cb, 10)
        # Teensy /motor_feedback Float32MultiArray[5]: [4] = watchdog_ok flag
        self.create_subscription(
            Float32MultiArray, "/motor_feedback", self._motor_feedback_cb, 10)
        # /system_status sensor_health'ten gelir; battery + connection heartbeat
        # iki amac birden: (1) SystemStatus.battery_ok BATTERY check kaynagi,
        # (2) son mesajin recency'si CONNECTION check (Jetson alive proxy).
        self.system_status_battery_ok = False
        self.system_status_seen = False
        self.system_status_last_time = None
        self.declare_parameter("system_status_timeout_sec", 2.0)
        self.system_status_timeout = float(
            self.get_parameter("system_status_timeout_sec").value)
        if _HAS_SYSTEM_STATUS:
            self.create_subscription(
                SystemStatus, "/system_status",
                self._system_status_cb, 10)
        else:
            self.get_logger().warn(
                "ika_msgs SystemStatus yok - BATTERY/CONNECTION check'leri "
                "system_status_timeout_sec sonra startup_timeout'a dusecek")
        if _HAS_VISION_MSGS:
            self.create_subscription(
                Detection2DArray,
                self.get_parameter("detections_topic").value,
                self._detections_cb,
                10,
            )
        else:
            self.get_logger().warn(
                "vision_msgs yok - FSM /detections aboneligi devre disi. "
                "Kurulum: sudo apt install ros-humble-vision-msgs"
            )

        # --- Publishers ---
        self.state_pub = self.create_publisher(String, "/fsm/state", 10)
        self.stage_pub = self.create_publisher(Int32, "/fsm/current_stage", 10)
        # Nihai /cmd_vel'i ika_control/cmd_vel_arbiter yayinlar. FSM yalniz
        # durus veya hizlanma gibi yuksek oncelikli override komutu uretir.
        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel/safety", 10)
        self.brake_pub = self.create_publisher(Bool, "/brake/command", 10)
        self.shoot_pub = self.create_publisher(Bool, "/shoot/trigger", 10)
        # TYF sec.4.3 madde 11: hiz tabelasi -> Nav2 max_velocity guncelleme
        # FSM bu topic'i yayinlar; controller tarafi (Nav2 adapter) consume eder.
        self.speed_limit_pub = self.create_publisher(
            Float32, "/fsm/speed_limit_kmh", 10)
        # Aktif hiz limiti (None = limit yok). Sign reader -> FSM -> publish.
        self.active_speed_limit_kmh = None

        # FSM loop (20 Hz)
        self.create_timer(0.05, self._fsm_loop)

        # Startup timer
        self.startup_timer = self.create_timer(
            self.get_parameter("startup_check_timeout_sec").value,
            self._startup_timeout,
        )
        if not self.startup_checks_enabled:
            self.startup_timer.cancel()

        self.get_logger().info(f"FSM node started. State: {self.state.name}")

    # ============================================================
    # Callbacks
    # ============================================================
    def _imu_cb(self, msg: Imu):
        # Quaternion → pitch/roll
        q = msg.orientation
        sinr = 2.0 * (q.w * q.x + q.y * q.z)
        cosr = 1.0 - 2.0 * (q.x * q.x + q.y * q.y)
        self.current_roll = math.atan2(sinr, cosr)

        sinp = 2.0 * (q.w * q.y - q.z * q.x)
        self.current_pitch = math.asin(max(-1.0, min(1.0, sinp)))

        self.sensors_ok = True  # IMU verisi geliyor

    def _odom_cb(self, msg: Odometry):
        self.odom_position = (
            float(msg.pose.pose.position.x),
            float(msg.pose.pose.position.y),
        )

    def _sign_cb(self, msg: String):
        self.sign_command = msg.data
        if not self.sign_command.startswith("parkur_sign:"):
            return
        stage_text = self.sign_command.split(":", 1)[1]
        if not stage_text.isdigit():
            return
        stage = int(stage_text)
        if 1 <= stage <= 11 and stage != self.current_stage:
            self.current_stage = stage
            stage_msg = Int32()
            stage_msg.data = stage
            self.stage_pub.publish(stage_msg)
            # Etap-bazli "hazirlikli surus" hizini yayinla (su/cakil/dik engel).
            speed_kmh = STAGE_SPEED_KMH.get(stage, DEFAULT_STAGE_SPEED_KMH)
            self.speed_limit_pub.publish(Float32(data=float(speed_kmh)))
            self.get_logger().info(
                f"Etap {stage}: hazirlikli surus hizi {speed_kmh:.1f} km/h")

    def _emergency_cb(self, msg: Bool):
        if msg.data:
            self.emergency_active = True

    def _autonomy_cb(self, msg: Bool):
        self.autonomy_enabled = bool(msg.data)
        if not self.autonomy_enabled and self.state in AUTONOMOUS_STATES:
            self.get_logger().warn(
                "/autonomy_enable=false - otonom akis guvenli durusa aliniyor")
            self._change_state(State.ACIL_DURDURMA)

    def _moving_obstacle_cb(self, msg: Bool):
        self.moving_obstacle_detected = bool(msg.data)
        self._refresh_obstacle_flag()

    def _motor_feedback_cb(self, msg: Float32MultiArray):
        """Teensy /motor_feedback: watchdog_ok flag'i (index 4) ile motor saglik."""
        if len(msg.data) < 5:
            return
        self.motors_ok = msg.data[4] > 0.5
        self.last_motor_feedback_time = time.monotonic()

    def _system_status_cb(self, msg):
        """sensor_health /system_status: battery_ok kaynagi + connection heartbeat."""
        self.system_status_seen = True
        self.system_status_last_time = time.monotonic()
        self.system_status_battery_ok = bool(msg.battery_ok)

    def _detections_cb(self, msg):
        """YOLO Detection2DArray sonucundan FSM tetik bayraklarini guncelle."""
        target = False
        yolo_obstacle = False

        for det in msg.detections:
            if not det.results:
                continue
            hyp = det.results[0].hypothesis
            score = float(hyp.score)
            if score < self.detection_conf_thresh:
                continue

            cls = hyp.class_id
            if cls == self.target_class:
                target = True
            if cls in self.obstacle_classes:
                yolo_obstacle = True

        self.target_detected = target
        if not target:
            self.target_sequence_completed = False
        self.yolo_obstacle_detected = yolo_obstacle
        self._refresh_obstacle_flag()

    def _refresh_obstacle_flag(self):
        self.obstacle_detected = (
            self.yolo_obstacle_detected or self.moving_obstacle_detected
        )

    def _command_cb(self, msg: String):
        """Dis komut: 'start_auto', 'start_manual', 'start_sprint', 'stop'"""
        cmd = msg.data.strip().lower()
        if cmd.startswith("start_") and self.state != State.BEKLEME_IDLE:
            self.get_logger().warn(
                f"{cmd} reddedildi: once baslangic kontrolleri tamamlanmali "
                f"(state={self.state.name})")
            return
        if cmd in ("start_auto", "start_tam_otonom"):
            if not self.autonomy_enabled:
                self.get_logger().warn(
                    "Otonom baslatma reddedildi: autonomy_enable=false")
                return
            self.run_mode = "tam_otonom"
            self._change_state(State.TAM_OTONOM)
        elif cmd == "start_manual":
            self.run_mode = "manuel"
            self._change_state(State.MANUEL_MOD)
        elif cmd == "start_sprint":
            if not self.autonomy_enabled:
                self.get_logger().warn(
                    "Sprint baslatma reddedildi: autonomy_enable=false")
                return
            self._change_state(State.HIZLANMA)
        elif cmd == "stop":
            self._change_state(State.BEKLEME_IDLE)

    def _run_mode_cb(self, msg: String):
        """Kumanda anahtari -> kosu modu secimi (sartname: manuel / tam_otonom)."""
        mode = msg.data.strip().lower()
        if mode in ("manuel", "tam_otonom"):
            self.run_mode = mode

    def _shoot_status_cb(self, msg: String):
        """Shooting node atis durumu.

        shooting_node 'COMPLETED_<n>/<m>' formatinda yayinlar (ornek:
        'COMPLETED_2/3'). FSM 'COMPLETED' veya 'FAILED_ALL' prefix
        ile esleyen her durumu atis sonu olarak kabul eder
        (audit_2026-05-16.md P1.5).
        """
        status = msg.data.strip().upper()
        if status.startswith("COMPLETED") or status == "FAILED_ALL":
            self.shoot_completed = True

    def _startup_timeout(self):
        """Startup suresi dolduysa hata durumuna gec."""
        if self.state == State.BASLANGIC_KONTROL:
            if self.startup_step == StartupCheck.DONE:
                self._change_state(State.BEKLEME_IDLE)
            else:
                self.get_logger().warn(
                    f"Startup timeout at step {self.startup_step.name} - HATA")
                self._change_state(State.ACIL_DURDURMA)
        self.startup_timer.cancel()

    def _advance_startup(self):
        """BASLANGIC_KONTROL alt-akisini sirayla ilerlet."""
        if self.startup_step == StartupCheck.SENSOR:
            if self.sensors_ok:
                self.get_logger().info("Sensor check OK")
                self.startup_step = StartupCheck.MOTOR
        elif self.startup_step == StartupCheck.MOTOR:
            # _motor_feedback_cb watchdog_ok=1 + son N saniyedeki feedback
            # zorunlu (audit P1.6). Eski feedback ile startup gecmesin.
            now = time.monotonic()
            recent = (
                self.last_motor_feedback_time is not None
                and (now - self.last_motor_feedback_time) < self.motor_feedback_timeout
            )
            if self.motors_ok and recent:
                self.get_logger().info(
                    "Motor check OK (Teensy watchdog_ok + recent feedback)")
                self.startup_step = StartupCheck.BATTERY
        elif self.startup_step == StartupCheck.BATTERY:
            # /system_status alindi mi? sensor_health publish ediyor.
            # battery_ok orada ya gercek voltage'tan ya da firmware v1
            # icin BMS donanim koruma varsayimindan gelir.
            if self.system_status_seen and self.system_status_battery_ok:
                self.battery_ok = True
                self.get_logger().info(
                    "Battery check OK (/system_status)")
                self.startup_step = StartupCheck.CONNECTION
        elif self.startup_step == StartupCheck.CONNECTION:
            # CONNECTION = sensor_health alive heartbeat. /system_status
            # son N saniye icinde geldiyse Jetson + sensor_health canli demek.
            # ELRS/Wi-Fi heartbeat ayri donanim isi (BYS), buradaki check
            # Jetson tarafi yazilim canliligi icin yeterli kabul edilir.
            now = time.monotonic()
            recent = (
                self.system_status_last_time is not None
                and (now - self.system_status_last_time) < self.system_status_timeout
            )
            if recent:
                self.connection_ok = True
                self.get_logger().info(
                    "Connection check OK (/system_status heartbeat)")
                self.startup_step = StartupCheck.DONE
        elif self.startup_step == StartupCheck.DONE:
            self._change_state(State.BEKLEME_IDLE)

    # ============================================================
    # State degisimi
    # ============================================================
    def _change_state(self, new_state: State):
        if new_state == self.state:
            return
        self.prev_state = self.state
        self.state = new_state
        self.state_start_time = self.get_clock().now()
        self.get_logger().info(
            f"State: {self.prev_state.name} → {new_state.name}"
        )

        # State giris eylemleri
        # Once brake politikasi (audit P0): hareket state'lerinde aciklikla
        # birak, durus state'lerinde aciklikla aktive et. RAMPA_MODU ve
        # ENGEL_ALGILAMA dinamik handler'lara birakilir (set'lerde yok).
        if new_state in MOVING_STATES:
            self._set_brake(False)
        elif new_state in STOPPED_STATES:
            self._set_brake(True)

        if new_state == State.ACIL_DURDURMA:
            self._stop_vehicle()
        elif new_state == State.RAMPA_MODU:
            self.ramp_stopped = False
            self.ramp_stop_start = None
            self.ramp_stop_completed = False
            self.ramp_restart_start = None
        elif new_state == State.ATIS_MODU:
            self.shoot_count = 0
            # Bayat COMPLETED bayragi temizlenmeli: shooting/mock node status'u
            # birden fazla yayinlarsa onceki atistan kalan bayrak yeni atisi
            # tetiklemeden aninda "tamamlandi" saydirabilirdi.
            self.shoot_completed = False
            self._stop_vehicle()  # atis sirasinda arac sabit (sartname §6.4)
        elif new_state == State.HIZLANMA:
            self.sprint_start_position = self.odom_position
            self.sprint_stop_start = None

    def _state_duration(self) -> float:
        """Mevcut state'te gecen sure (saniye)."""
        return (self.get_clock().now() - self.state_start_time).nanoseconds / 1e9

    # ============================================================
    # Ana FSM dongusu
    # ============================================================
    def _fsm_loop(self):
        # Acil durdurma her zaman oncelikli
        if self.emergency_active and self.state != State.ACIL_DURDURMA:
            self._change_state(State.ACIL_DURDURMA)
            return

        if not self.autonomy_enabled and self.state in AUTONOMOUS_STATES:
            self._change_state(State.ACIL_DURDURMA)
            return

        # State publish
        state_msg = String()
        state_msg.data = self.state.name
        self.state_pub.publish(state_msg)

        # State handler
        handler = {
            State.BASLANGIC_KONTROL: self._handle_baslangic,
            State.BEKLEME_IDLE: self._handle_idle,
            State.MANUEL_MOD: self._handle_manuel,
            State.TAM_OTONOM: self._handle_tam_otonom,
            State.SERIT_TAKIP: self._handle_serit_takip,
            State.ENGEL_ALGILAMA: self._handle_engel,
            State.TABELA_OKUMA: self._handle_tabela,
            State.RAMPA_MODU: self._handle_rampa,
            State.ATIS_MODU: self._handle_atis,
            State.HIZLANMA: self._handle_hizlanma,
            State.ACIL_DURDURMA: self._handle_acil,
            State.YARIS_TAMAMLANDI: self._handle_yaris_tamamlandi,
        }.get(self.state)

        if handler:
            handler()

    # ============================================================
    # State handler'lari
    # ============================================================
    def _handle_baslangic(self):
        """Sensor/Motor/Batarya/Baglanti ardisik kontrol."""
        self._advance_startup()

    def _handle_idle(self):
        """Komut bekleme - arac durur, mod secimi bekler."""
        self._stop_vehicle()
        # Otomatik mod secildiyse uygun moda gec
        if self.run_mode == "tam_otonom":
            if self.autonomy_enabled:
                self._change_state(State.TAM_OTONOM)
        elif self.run_mode == "manuel":
            self._change_state(State.MANUEL_MOD)

    def _handle_manuel(self):
        """1. Kosu MANUEL: cmd_vel ELRS->teleop_bridge'den gelir, FSM karismaz."""
        pass

    def _handle_tam_otonom(self):
        """Resmi TAM_OTONOM kosusu: ilk giriste SERIT_TAKIP'a dus."""
        self._change_state(State.SERIT_TAKIP)

    def _handle_serit_takip(self):
        """Varsayilan otonom surusu. Nav2 calisir, FSM tetikleyicileri izler."""
        # Rampa tespiti
        if abs(self.current_pitch) > self.ramp_pitch_thresh:
            self._change_state(State.RAMPA_MODU)
            return

        # Tabela tespiti
        if self.sign_command:
            self._change_state(State.TABELA_OKUMA)
            return
        if self.target_detected and not self.target_sequence_completed:
            self._change_state(State.ATIS_MODU)
            return
        if self.obstacle_detected:
            self._change_state(State.ENGEL_ALGILAMA)
            return

    def _handle_engel(self):
        """Engel algilandi.

        P0-4 fail-safe: Hareketli engel (slider §6.8) yola girdiginde Nav2'nin
        her zaman taze komut uretecegine guvenmek emniyetsizdir; Nav2 gecikir
        veya durursa arac son hizini surdururdu. Bu durumda FSM aktif olarak
        guvenli durus yayinlar (arbiter onceligi: safety > navigation).
        Statik engelde (cone/barrier) Nav2 costmap kacinmasi yolu yeniden
        planlar; FSM durmaz, navigasyona birakir.
        """
        if not self.obstacle_detected:
            self._change_state(State.SERIT_TAKIP)
            return

        # Hareketli engel yolda: FSM-side guvenli durus (Nav2'ye birakma).
        if self.moving_obstacle_detected:
            self._stop_vehicle()

    def _handle_tabela(self):
        """Tabela okundu - komutu isle."""
        if not self.sign_command:
            self._change_state(State.SERIT_TAKIP)
            return

        parts = self.sign_command.split(":")
        sign_type = parts[0] if len(parts) > 0 else ""
        sign_value = parts[1] if len(parts) > 1 else ""

        if sign_type == "stop":
            # Rampa stop isareti (sartname 6.10) - en az 2 saniye dur.
            # P1-6: cmd_vel=0 tek basina egimli rampada kaymayi onlemez;
            # YARIS_TAMAMLANDI dalindaki gibi mekanik fren de uygulanmali.
            self._stop_vehicle()
            self._set_brake(True)
            if self._state_duration() > 2.0:
                self.sign_command = ""
                self._change_state(State.SERIT_TAKIP)

        elif sign_type == "parkur_sign":
            # Parkur asama tabelasi (sartname 6.2)
            # "11_end" = sign_11_end (etap 11 bitis, uzeri kirmizi). Eski
            # "end" degeri de kabul (backward-compat).
            if sign_value in ("end", "11_end"):
                # Etap 11 bitisi (uzeri kirmizi cizgili) = yaris sonu
                self.get_logger().info(
                    "Etap 11 bitis tabelasi algilandi — YARIS TAMAMLANDI"
                )
                self.sign_command = ""
                self._stop_vehicle()
                self._set_brake(True)
                self._change_state(State.YARIS_TAMAMLANDI)
                return
            self.get_logger().info(f"Parkur etap tabelasi: {sign_value}")
            self.sign_command = ""
            self._change_state(State.SERIT_TAKIP)

        elif sign_type == "speed_limit":
            # TYF sec.4.3 madde 11: hiz tabelasi -> Nav2 max_velocity guncelleme
            try:
                kmh = float(sign_value)
            except ValueError:
                kmh = None
            if kmh is not None and 1.0 <= kmh <= 80.0:
                self.active_speed_limit_kmh = kmh
                msg = Float32()
                msg.data = kmh
                self.speed_limit_pub.publish(msg)
                self.get_logger().info(f"Hiz limiti uygulandi: {kmh} km/h")
            self.sign_command = ""
            self._change_state(State.SERIT_TAKIP)

        else:
            self.sign_command = ""
            self._change_state(State.SERIT_TAKIP)

    def _handle_rampa(self):
        """
        Rampa modu: %45 egim + DUR-KALK.
        1. Yuksek tork ile tirman
        2. Rampa ortasinda DUR (fren)
        3. 2 saniye bekle
        4. Fren birak + devam
        5. Egim normallesince serit takibe don
        """
        if abs(self.current_pitch) < self.ramp_pitch_thresh * 0.5:
            # Egim normallesdi, serit takibe don
            self._set_brake(False)
            self._change_state(State.SERIT_TAKIP)
            return

        # DUR-KALK sekansı
        if (not self.ramp_stop_completed and not self.ramp_stopped
                and self._state_duration() > 2.0):
            # Rampa ortasinda dur
            self._stop_vehicle()
            self._set_brake(True)
            self.ramp_stopped = True
            self.ramp_stop_start = self.get_clock().now()
            self.get_logger().info("RAMPA: DUR (fren aktif)")

        elif self.ramp_stopped and self.ramp_stop_start:
            # Bekleme boyunca override'i taze tut; arbiter eski komutu
            # zaman asiminda Nav2 ile degistirmesin.
            self._stop_vehicle()
            wait_time = (self.get_clock().now() - self.ramp_stop_start).nanoseconds / 1e9
            if wait_time >= self.ramp_stop_duration:
                # Bekleme bitti, NAZIK KALKIS fazina gec
                self._set_brake(False)
                self.get_logger().info("RAMPA: KALK (nazik ileri rampa)")
                self.ramp_stopped = False
                self.ramp_stop_start = None
                self.ramp_stop_completed = True
                self.ramp_restart_start = self.get_clock().now()

        elif self.ramp_stop_completed:
            # KALKIS: iki faz.
            #  Faz 1 (kisa kick, ~0.8sn): FSM DUZ ileri hizi yumusak rampalar
            #    (/cmd_vel/safety, arbiter'da onceliklidir) -> geri kaymayi ve
            #    patinaji onler, araci hareket ettirir.
            #  Faz 2 (kick sonrasi): FSM YAYIN YAPMAZ -> arbiter navigation'a
            #    duser -> Nav2 merkezli global yolu takip edip araci ORTALAYARAK
            #    tepeye surer. Nav2 yol-takibi (PathAlign yuksek) capraz kalkisi
            #    duzeltir; roll-heuristik yerine guvenilir yontem.
            # Tepeye varinca (pitch normal) ustteki if SERIT_TAKIP'e gecirir.
            if self.ramp_restart_start is None:
                self.ramp_restart_start = self.get_clock().now()
            elapsed = (
                self.get_clock().now() - self.ramp_restart_start
            ).nanoseconds / 1e9
            if elapsed < self.ramp_kick_duration:
                vel = min(self.ramp_restart_max_vel,
                          self.ramp_restart_accel * elapsed)
                cmd = Twist()
                cmd.linear.x = vel
                cmd.angular.z = 0.0
                self.cmd_pub.publish(cmd)
            # else: yayin yok -> Nav2 devralir, ortalayarak surer

    def _handle_atis(self):
        """Atis modu: shooting node 3 deneme retry'i kendi yonetir."""
        # Atis bittiginde shooting node /shoot/status COMPLETED yayinlar
        if self.shoot_completed:
            self.get_logger().info("Atis tamamlandi - serit takibe don")
            self.shoot_completed = False
            self.target_sequence_completed = True
            self.target_detected = False
            self._change_state(State.SERIT_TAKIP)
            return

        # P1-8: shooting node kamera olur/deadlock olursa COMPLETED hic gelmez
        # ve arac ATIS_MODU'da sonsuz kilitlenir (parkurda durur -> diskalifiye).
        # FSM-side backstop: timeout asilinca atis iptal, abort yayinla, devam et.
        if self._state_duration() > self.atis_timeout_sec:
            self.get_logger().warn(
                f"ATIS timeout ({self.atis_timeout_sec:.0f}s) - shooting node "
                "COMPLETED yayinlamadi (kamera/deadlock?), atis iptal edilip "
                "parkura devam ediliyor")
            abort_msg = Bool()
            abort_msg.data = False  # shooting node'u disarm et (lazer guvenli)
            self.shoot_pub.publish(abort_msg)
            self.target_sequence_completed = True
            self.target_detected = False
            self._change_state(State.SERIT_TAKIP)
            return

        # Bir kez tetikle (idempotent: shooting node armed'i kontrol eder)
        if self._state_duration() < 0.2:
            shoot_msg = Bool()
            shoot_msg.data = True
            self.shoot_pub.publish(shoot_msg)
            self.get_logger().info("ATIS sekansi baslatildi")

    def _handle_hizlanma(self):
        """30 m boyunca sifirdan ivmelen, sonra frenli guvenli durus."""
        if self.odom_position is None:
            self._stop_vehicle()
            self._set_brake(True)
            return
        if self.sprint_start_position is None:
            self.sprint_start_position = self.odom_position
            self.state_start_time = self.get_clock().now()
            self._set_brake(False)

        if self.sprint_stop_start is not None:
            self._stop_vehicle()
            self._set_brake(True)
            stopped_for = (
                self.get_clock().now() - self.sprint_stop_start
            ).nanoseconds / 1e9
            if stopped_for >= self.sprint_stop_hold_sec:
                self._change_state(State.BEKLEME_IDLE)
            return

        distance = math.hypot(
            self.odom_position[0] - self.sprint_start_position[0],
            self.odom_position[1] - self.sprint_start_position[1],
        )
        if (distance >= self.sprint_distance_m
                or self._state_duration() >= self.sprint_timeout_sec):
            self._stop_vehicle()
            self._set_brake(True)
            self.sprint_stop_start = self.get_clock().now()
            self.get_logger().info(
                f"HIZLANMA bitti: mesafe={distance:.2f} m; fren aktif")
            return

        cmd = Twist()
        cmd.linear.x = min(
            self.sprint_max_speed_mps,
            self.sprint_acceleration_mps2 * self._state_duration(),
        )
        cmd.angular.z = 0.0
        self.cmd_pub.publish(cmd)

    def _handle_acil(self):
        """Acil durdurma - motorsuz, frenli."""
        self._stop_vehicle()
        self._set_brake(True)

    def _handle_yaris_tamamlandi(self):
        """Etap 11 bitis tabelasi sonrasi terminal durum: arac kilitli durur."""
        self._stop_vehicle()
        self._set_brake(True)

    # ============================================================
    # Yardimci fonksiyonlar
    # ============================================================
    def _stop_vehicle(self):
        cmd = Twist()
        self.cmd_pub.publish(cmd)

    def _set_brake(self, engage: bool):
        msg = Bool()
        msg.data = engage
        self.brake_pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = FSMNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
