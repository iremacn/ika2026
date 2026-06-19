"""
IKA 2026 - Atis Sistemi Node'u

Global Shutter nisan kamerasi ile hedef (A3 beyaz kagit) tespit eder,
pan/tilt servo ile hedefi merkezler ve atis mekanizmasini tetikler.

Akis:
  1. /shoot/trigger (Bool) → FSM'den atis komutu gelir
  2. Kameradan hedef tespiti (beyaz A3 kagit)
  3. PID ile servo kontrolu → hedefi ortala
  4. Merkeze oturunca atis mekanizmasini tetikle
  5. Sonucu FSM'ye bildir

Topic'ler:
  Sub: /shoot/trigger, /camera/aim_image (aiming camera)
  Pub: /shoot/status, /servo/pan_cmd, /servo/tilt_cmd
"""

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from std_msgs.msg import Bool, Float32, String
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

from ika_shooting.target_detector import detect_red_target_center


class ShootingNode(Node):
    def __init__(self):
        super().__init__("shooting_node")

        # Parametreler (Algoritma Listesi PDF: ±5 piksel tol, 1sn lazer, 3 deneme)
        self.declare_parameter("aim_camera_topic", "/camera/aim/image_raw")
        self.declare_parameter("target_center_tolerance_px", 5)
        self.declare_parameter("servo_kp", 0.003)
        self.declare_parameter("servo_ki", 0.0001)
        self.declare_parameter("servo_kd", 0.001)
        self.declare_parameter("laser_duration_sec", 1.0)
        self.declare_parameter("max_attempts", 3)
        self.declare_parameter("attempt_timeout_sec", 8.0)
        self.declare_parameter("minimum_target_area_px", 100.0)

        aim_topic = self.get_parameter("aim_camera_topic").value
        self.center_tol = self.get_parameter("target_center_tolerance_px").value
        self.kp = self.get_parameter("servo_kp").value
        self.ki = self.get_parameter("servo_ki").value
        self.kd = self.get_parameter("servo_kd").value
        self.laser_duration = self.get_parameter("laser_duration_sec").value
        self.max_attempts = self.get_parameter("max_attempts").value
        self.attempt_timeout = self.get_parameter("attempt_timeout_sec").value
        self.minimum_target_area = float(
            self.get_parameter("minimum_target_area_px").value)

        self.bridge = CvBridge()

        # Durum
        self.armed = False
        self.target_locked = False
        self.pan_angle = 90.0   # 0-180, 90 = merkez
        self.tilt_angle = 90.0
        self.error_sum_x = 0.0
        self.error_sum_y = 0.0
        self.prev_error_x = 0.0
        self.prev_error_y = 0.0

        # Retry logic durumu
        self.attempt_count = 0
        self.successful_shots = 0
        self.attempt_start_time = None
        self.firing = False
        self.fire_start_time = None

        # Subscribers
        self.create_subscription(Bool, "/shoot/trigger", self._trigger_cb, 10)
        # P0-3: Atis kamerasi BEST_EFFORT yayinlanir; sensor_data profili zorunlu.
        self.create_subscription(
            Image, aim_topic, self._aim_cb, qos_profile_sensor_data
        )

        # Publishers
        self.pan_pub = self.create_publisher(Float32, "/servo/pan_cmd", 10)
        self.tilt_pub = self.create_publisher(Float32, "/servo/tilt_cmd", 10)
        self.fire_pub = self.create_publisher(Bool, "/shoot/fire_gpio", 10)
        self.status_pub = self.create_publisher(String, "/shoot/status", 10)

        # Lazer guvenlik supervisor (audit_2026-05-16.md P0 fix):
        # Lazer kapatma _aim_cb'ye bagli olmamali. Kamera frame'i kesilirse
        # firing=True kalir, lazer HIGH kalir. Bagimsiz 20 Hz timer ile
        # laser_duration asilirsa zorla kapat.
        self.create_timer(0.05, self._fire_supervisor)

        self.get_logger().info("Shooting node ready.")

    def _fire_supervisor(self):
        """Kamera frame'inden bagimsiz guvenlik + ilerleme denetcisi (20 Hz)."""
        if not self.armed:
            return

        # 1) Lazer zorla kapatma (firing sirasinda kamera kesilse bile).
        if self.firing and self.fire_start_time is not None:
            elapsed = (
                self.get_clock().now() - self.fire_start_time
            ).nanoseconds / 1e9
            # Saglik marjı: laser_duration + 0.2s tolerans (cifte koruma)
            if elapsed >= self.laser_duration + 0.2:
                self.get_logger().warn(
                    f"Lazer supervisor zorla kapatti (elapsed={elapsed:.2f}s) - "
                    f"_aim_cb gelmiyor olabilir, kamera kontrol edilmeli")
                self._end_fire(success=False)
            return

        # 2) P1-8: Deneme arama-fazi timeout'u kamera frame'ine bagli olmamali.
        # _aim_cb gelmezse (kamera olu) deneme hic bitmez ve FSM ATIS_MODU'da
        # sonsuz kilitlenir. Timeout'u kamera-bagimsiz burada da denetle.
        if self.attempt_start_time is not None and not self.target_locked:
            if self._attempt_elapsed() > self.attempt_timeout:
                self.get_logger().warn(
                    f"Deneme {self.attempt_count} timeout (supervisor) - "
                    "kamera frame'i gelmiyor olabilir")
                self._end_attempt(success=False)

    def _trigger_cb(self, msg: Bool):
        """FSM atis komutu - tum sekansi (3 deneme) baslatir."""
        if not msg.data:
            self.armed = False
            return
        if self.armed:
            return  # zaten armed, idempotent
        self.armed = True
        self.attempt_count = 0
        self.successful_shots = 0
        self.target_locked = False
        self.firing = False
        self._reset_pid_state()
        self._begin_attempt()

    def _reset_pid_state(self):
        self.error_sum_x = 0.0
        self.error_sum_y = 0.0
        self.prev_error_x = 0.0
        self.prev_error_y = 0.0

    def _begin_attempt(self):
        """Yeni deneme baslat."""
        self.attempt_count += 1
        self.attempt_start_time = self.get_clock().now()
        self.target_locked = False
        self.firing = False
        self._reset_pid_state()
        self.get_logger().info(
            f"Deneme {self.attempt_count}/{self.max_attempts} - hedef araniyor")
        self._publish_status(f"ATTEMPT_{self.attempt_count}_SEARCHING")

    def _attempt_elapsed(self) -> float:
        if self.attempt_start_time is None:
            return 0.0
        return (self.get_clock().now() - self.attempt_start_time).nanoseconds / 1e9

    def _aim_cb(self, msg: Image):
        if not self.armed:
            return

        # Atesleme suresi takibi (1sn boyunca lazer HIGH)
        if self.firing:
            elapsed = (self.get_clock().now() - self.fire_start_time).nanoseconds / 1e9
            if elapsed >= self.laser_duration:
                self._end_fire(success=True)
            return

        # Deneme timeout
        if self._attempt_elapsed() > self.attempt_timeout:
            self.get_logger().warn(
                f"Deneme {self.attempt_count} timeout - basarisiz")
            self._end_attempt(success=False)
            return

        try:
            frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        except Exception:
            return

        h, w = frame.shape[:2]
        cx, cy = w // 2, h // 2

        # Hedef tespiti: beyaz buyuk alan (A3 kagit)
        target = self._detect_target(frame)

        if target is None:
            self._publish_status(
                f"ATTEMPT_{self.attempt_count}_SEARCHING")
            return

        tx, ty = target

        # Hata hesapla
        error_x = tx - cx
        error_y = ty - cy

        # PID servo kontrolu
        self.error_sum_x += error_x
        self.error_sum_y += error_y
        d_error_x = error_x - self.prev_error_x
        d_error_y = error_y - self.prev_error_y

        pan_adj = (self.kp * error_x +
                   self.ki * self.error_sum_x +
                   self.kd * d_error_x)
        tilt_adj = (self.kp * error_y +
                    self.ki * self.error_sum_y +
                    self.kd * d_error_y)

        self.pan_angle = max(0, min(180, self.pan_angle - pan_adj))
        self.tilt_angle = max(0, min(180, self.tilt_angle - tilt_adj))

        self.prev_error_x = error_x
        self.prev_error_y = error_y

        # Servo komutlari gonder
        pan_msg = Float32()
        pan_msg.data = float(self.pan_angle)
        self.pan_pub.publish(pan_msg)

        tilt_msg = Float32()
        tilt_msg.data = float(self.tilt_angle)
        self.tilt_pub.publish(tilt_msg)

        # Hedef merkezde mi? (±5 piksel tolerans - sartname/algoritma listesi)
        if abs(error_x) < self.center_tol and abs(error_y) < self.center_tol:
            if not self.target_locked:
                self.target_locked = True
                self.get_logger().info(
                    f"TARGET LOCKED - ATES (deneme {self.attempt_count})")
                self._fire()
        else:
            self.target_locked = False
            self._publish_status(
                f"ATTEMPT_{self.attempt_count}_TRACKING_err=({error_x},{error_y})")

    def _detect_target(self, frame):
        """Kirmizi/beyaz atis hedefinin kirmizi isaret merkezini bul."""
        return detect_red_target_center(frame, self.minimum_target_area)

    def _fire(self):
        """Lazer GPIO HIGH - 1sn boyunca atis pozisyonunda kal."""
        self.firing = True
        self.fire_start_time = self.get_clock().now()
        fire_msg = Bool()
        fire_msg.data = True
        self.fire_pub.publish(fire_msg)
        self._publish_status(f"ATTEMPT_{self.attempt_count}_FIRING")

    def _end_fire(self, success: bool):
        """Atis suresi doldu - lazer KAPAT, deneme sonucunu degerlendir."""
        fire_msg = Bool()
        fire_msg.data = False
        self.fire_pub.publish(fire_msg)
        self.firing = False
        if success:
            self.successful_shots += 1
            self.get_logger().info(
                f"Deneme {self.attempt_count} BASARILI")
        self._end_attempt(success=success)

    def _end_attempt(self, success: bool):
        """Bir denemeyi sonlandir - kalan deneme varsa devam, yoksa bitir."""
        if self.attempt_count < self.max_attempts:
            self.get_logger().info(
                f"Sonraki deneme: {self.attempt_count + 1}/{self.max_attempts}")
            self._begin_attempt()
        else:
            # Tum denemeler bitti
            self.armed = False
            self.target_locked = False
            self.firing = False
            if self.successful_shots > 0:
                self._publish_status(
                    f"COMPLETED_{self.successful_shots}/{self.max_attempts}")
                self.get_logger().info(
                    f"Atis tamamlandi: {self.successful_shots}/{self.max_attempts} basarili")
            else:
                self._publish_status("FAILED_ALL")
                self.get_logger().warn("Tum denemeler basarisiz")

    def _publish_status(self, status: str):
        msg = String()
        msg.data = status
        self.status_pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = ShootingNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
