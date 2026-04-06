"""
IKA 2026 - Atis Sistemi Node'u

Arducam IMX477 ile hedef (A3 beyaz kagit) tespit eder,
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
from std_msgs.msg import Bool, Float32, String
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

import cv2
import numpy as np


class ShootingNode(Node):
    def __init__(self):
        super().__init__("shooting_node")

        # Parametreler
        self.declare_parameter("aim_camera_topic", "/camera/image_raw")
        self.declare_parameter("target_center_tolerance_px", 30)
        self.declare_parameter("servo_kp", 0.003)
        self.declare_parameter("servo_ki", 0.0001)
        self.declare_parameter("servo_kd", 0.001)
        self.declare_parameter("fire_pin_topic", "/shoot/fire_gpio")

        aim_topic = self.get_parameter("aim_camera_topic").value
        self.center_tol = self.get_parameter("target_center_tolerance_px").value
        self.kp = self.get_parameter("servo_kp").value
        self.ki = self.get_parameter("servo_ki").value
        self.kd = self.get_parameter("servo_kd").value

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

        # Subscribers
        self.create_subscription(Bool, "/shoot/trigger", self._trigger_cb, 10)
        self.create_subscription(Image, aim_topic, self._aim_cb, 5)

        # Publishers
        self.pan_pub = self.create_publisher(Float32, "/servo/pan_cmd", 10)
        self.tilt_pub = self.create_publisher(Float32, "/servo/tilt_cmd", 10)
        self.fire_pub = self.create_publisher(Bool, "/shoot/fire_gpio", 10)
        self.status_pub = self.create_publisher(String, "/shoot/status", 10)

        self.get_logger().info("Shooting node ready.")

    def _trigger_cb(self, msg: Bool):
        """FSM atis komutu."""
        self.armed = msg.data
        if self.armed:
            self.get_logger().info("ARMED - hedef aranıyor...")
            self.error_sum_x = 0.0
            self.error_sum_y = 0.0

    def _aim_cb(self, msg: Image):
        if not self.armed:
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
            self._publish_status("searching")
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

        # Hedef merkezde mi?
        if abs(error_x) < self.center_tol and abs(error_y) < self.center_tol:
            if not self.target_locked:
                self.target_locked = True
                self.get_logger().info("TARGET LOCKED - ATES!")
                self._fire()
        else:
            self.target_locked = False
            self._publish_status(f"tracking err=({error_x},{error_y})")

    def _detect_target(self, frame):
        """Beyaz A3 kagit tespiti."""
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # Beyaz alan maske
        lower = np.array([0, 0, 200])
        upper = np.array([180, 30, 255])
        mask = cv2.inRange(hsv, lower, upper)

        # Morfoloji
        kernel = np.ones((5, 5), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

        # En buyuk kontur
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                        cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None

        largest = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(largest)

        # Minimum alan filtresi (A3 kagit yeterince buyuk olmali)
        if area < 1000:
            return None

        M = cv2.moments(largest)
        if M["m00"] == 0:
            return None

        cx = int(M["m10"] / M["m00"])
        cy = int(M["m01"] / M["m00"])
        return (cx, cy)

    def _fire(self):
        """Atis mekanizmasini tetikle."""
        fire_msg = Bool()
        fire_msg.data = True
        self.fire_pub.publish(fire_msg)
        self._publish_status("FIRED")
        self.armed = False
        self.target_locked = False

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
