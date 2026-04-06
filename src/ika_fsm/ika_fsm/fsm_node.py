"""
IKA 2026 - Ana Durum Makinesi (FSM) Node'u

11 etapli Teknofest parkurunu yoneten state machine.

State'ler:
  BASLANGIC_KONTROL → Sensor/batarya kontrolu
  BEKLEME_IDLE      → Komut bekleme
  MANUEL_MOD        → Operator kontrolu (ELRS)
  SERIT_TAKIP       → Serit takibi (varsayilan otonom mod)
  ENGEL_ALGILAMA    → Engel tespit + kacinma
  TABELA_OKUMA      → Tabela okuma + hiz/yon degistirme
  RAMPA_MODU        → Dik egim + DUR-KALK
  ATIS_MODU         → Hedef tespit + 3 atis
  HIZLANMA          → 30m sprint
  ACIL_DURDURMA     → Emergency stop

Gecis tetikleyicileri:
  - IMU pitch > 15° → RAMPA_MODU
  - YOLOv8 "target" class → ATIS_MODU
  - YOLOv8 engel → ENGEL_ALGILAMA
  - /sign/command → TABELA_OKUMA
  - Emergency button → ACIL_DURDURMA
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String, Bool
from geometry_msgs.msg import Twist
from sensor_msgs.msg import Imu

import math
from enum import Enum, auto


class State(Enum):
    BASLANGIC_KONTROL = auto()
    BEKLEME_IDLE = auto()
    MANUEL_MOD = auto()
    SERIT_TAKIP = auto()
    ENGEL_ALGILAMA = auto()
    TABELA_OKUMA = auto()
    RAMPA_MODU = auto()
    ATIS_MODU = auto()
    HIZLANMA = auto()
    ACIL_DURDURMA = auto()


class FSMNode(Node):
    """Ana otonom surusu durum makinesi."""

    def __init__(self):
        super().__init__("fsm_node")

        # Parametreler
        self.declare_parameter("ramp_pitch_threshold_deg", 15.0)
        self.declare_parameter("ramp_stop_duration_sec", 2.0)
        self.declare_parameter("shoot_max_attempts", 3)
        self.declare_parameter("startup_check_timeout_sec", 10.0)

        self.ramp_pitch_thresh = math.radians(
            self.get_parameter("ramp_pitch_threshold_deg").value
        )
        self.ramp_stop_duration = self.get_parameter("ramp_stop_duration_sec").value
        self.shoot_max_attempts = self.get_parameter("shoot_max_attempts").value

        # Durum
        self.state = State.BASLANGIC_KONTROL
        self.prev_state = None
        self.state_start_time = self.get_clock().now()

        # Sensor verileri
        self.current_pitch = 0.0
        self.current_roll = 0.0
        self.emergency_active = False
        self.sign_command = ""
        self.obstacle_detected = False
        self.target_detected = False
        self.sensors_ok = False
        self.shoot_count = 0

        # Rampa DUR-KALK state
        self.ramp_stopped = False
        self.ramp_stop_start = None

        # --- Subscribers ---
        self.create_subscription(Imu, "/imu/data", self._imu_cb, 10)
        self.create_subscription(String, "/sign/command", self._sign_cb, 10)
        self.create_subscription(Bool, "/emergency_stop", self._emergency_cb, 10)
        self.create_subscription(String, "/fsm/command", self._command_cb, 10)

        # --- Publishers ---
        self.state_pub = self.create_publisher(String, "/fsm/state", 10)
        self.cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.brake_pub = self.create_publisher(Bool, "/brake/command", 10)
        self.shoot_pub = self.create_publisher(Bool, "/shoot/trigger", 10)

        # FSM loop (20 Hz)
        self.create_timer(0.05, self._fsm_loop)

        # Startup timer
        self.startup_timer = self.create_timer(
            self.get_parameter("startup_check_timeout_sec").value,
            self._startup_timeout,
        )

        self.get_logger().info("FSM node started. State: BASLANGIC_KONTROL")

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

    def _sign_cb(self, msg: String):
        self.sign_command = msg.data

    def _emergency_cb(self, msg: Bool):
        if msg.data:
            self.emergency_active = True

    def _command_cb(self, msg: String):
        """Dis komut: 'start_auto', 'start_manual', 'stop'"""
        cmd = msg.data.strip().lower()
        if cmd == "start_auto":
            self._change_state(State.SERIT_TAKIP)
        elif cmd == "start_manual":
            self._change_state(State.MANUEL_MOD)
        elif cmd == "stop":
            self._change_state(State.BEKLEME_IDLE)

    def _startup_timeout(self):
        """Startup suresi dolduysa idle'a gec."""
        if self.state == State.BASLANGIC_KONTROL:
            if self.sensors_ok:
                self._change_state(State.BEKLEME_IDLE)
            else:
                self.get_logger().warn("Sensor check timeout - waiting...")
        self.startup_timer.cancel()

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
        if new_state == State.ACIL_DURDURMA:
            self._stop_vehicle()
            self._set_brake(True)
        elif new_state == State.RAMPA_MODU:
            self.ramp_stopped = False
            self.ramp_stop_start = None
        elif new_state == State.ATIS_MODU:
            self.shoot_count = 0
            self._stop_vehicle()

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

        # State publish
        state_msg = String()
        state_msg.data = self.state.name
        self.state_pub.publish(state_msg)

        # State handler
        handler = {
            State.BASLANGIC_KONTROL: self._handle_baslangic,
            State.BEKLEME_IDLE: self._handle_idle,
            State.MANUEL_MOD: self._handle_manuel,
            State.SERIT_TAKIP: self._handle_serit_takip,
            State.ENGEL_ALGILAMA: self._handle_engel,
            State.TABELA_OKUMA: self._handle_tabela,
            State.RAMPA_MODU: self._handle_rampa,
            State.ATIS_MODU: self._handle_atis,
            State.HIZLANMA: self._handle_hizlanma,
            State.ACIL_DURDURMA: self._handle_acil,
        }.get(self.state)

        if handler:
            handler()

    # ============================================================
    # State handler'lari
    # ============================================================
    def _handle_baslangic(self):
        """Sensor ve sistem kontrolu."""
        if self.sensors_ok:
            self.get_logger().info("Sensor check OK.")
            self._change_state(State.BEKLEME_IDLE)

    def _handle_idle(self):
        """Komut bekleme - araç durur."""
        self._stop_vehicle()

    def _handle_manuel(self):
        """Manuel mod - cmd_vel disaridan gelir, FSM karismiyor."""
        pass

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

    def _handle_engel(self):
        """Engel algilandi - Nav2 kacinma yapar, biz izleriz."""
        # Nav2 recovery behaviour halleder
        # Engel gecildiyse serit takibe don
        if not self.obstacle_detected:
            self._change_state(State.SERIT_TAKIP)

    def _handle_tabela(self):
        """Tabela okundu - komutu isle."""
        if not self.sign_command:
            self._change_state(State.SERIT_TAKIP)
            return

        parts = self.sign_command.split(":")
        sign_type = parts[0] if len(parts) > 0 else ""
        sign_value = parts[1] if len(parts) > 1 else ""

        if sign_type == "stop":
            self._stop_vehicle()
            # 3 saniye dur sonra devam
            if self._state_duration() > 3.0:
                self.sign_command = ""
                self._change_state(State.SERIT_TAKIP)

        elif sign_type == "speed_limit":
            # Nav2 max_vel parametresini guncelle
            self.get_logger().info(f"Hiz limiti: {sign_value} km/h")
            self.sign_command = ""
            self._change_state(State.SERIT_TAKIP)

        elif sign_type == "direction":
            self.get_logger().info(f"Yon degisimi: {sign_value}")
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
        if not self.ramp_stopped and self._state_duration() > 2.0:
            # Rampa ortasinda dur
            self._stop_vehicle()
            self._set_brake(True)
            self.ramp_stopped = True
            self.ramp_stop_start = self.get_clock().now()
            self.get_logger().info("RAMPA: DUR (fren aktif)")

        elif self.ramp_stopped and self.ramp_stop_start:
            wait_time = (self.get_clock().now() - self.ramp_stop_start).nanoseconds / 1e9
            if wait_time >= self.ramp_stop_duration:
                # Bekleme bitti, devam et
                self._set_brake(False)
                self.get_logger().info("RAMPA: KALK (fren birakild)")
                # Yuksek tork ile devam - cmd_vel Nav2'den gelir
                self.ramp_stopped = False
                self.ramp_stop_start = None

    def _handle_atis(self):
        """Atis modu: Hedef tespit + 3 deneme."""
        if self.shoot_count >= self.shoot_max_attempts:
            self.get_logger().info(
                f"Atis tamamlandi ({self.shoot_count} deneme)"
            )
            self._change_state(State.SERIT_TAKIP)
            return

        # Atis tetikle (shooting node halleder)
        if self.target_detected:
            shoot_msg = Bool()
            shoot_msg.data = True
            self.shoot_pub.publish(shoot_msg)
            self.shoot_count += 1
            self.get_logger().info(f"ATIS #{self.shoot_count}")

    def _handle_hizlanma(self):
        """30m sprint - maksimum hiz."""
        cmd = Twist()
        cmd.linear.x = 3.0  # maksimum hiz
        cmd.angular.z = 0.0
        self.cmd_pub.publish(cmd)

        # 30m sonra veya 10 saniye sonra dur
        if self._state_duration() > 10.0:
            self._change_state(State.SERIT_TAKIP)

    def _handle_acil(self):
        """Acil durdurma - motorsuz, frenli."""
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
