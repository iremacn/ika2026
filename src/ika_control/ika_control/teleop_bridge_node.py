"""
Teleop Bridge Node - cmd_vel → Teensy motor komutu köprüsü.

Bu node, Nav2 veya teleop_twist_keyboard'dan gelen /cmd_vel
mesajlarını diferansiyel kinematik ile sol/sağ motor hızlarına
dönüştürür. Teensy micro-ROS ile iletişimde /motor_cmd topic'ini
kullanır.

Parametreler:
  - wheel_separation: Aks genişliği (m)
  - wheel_radius: Tekerlek yarıçapı (m)
  - max_linear_speed: Maksimum doğrusal hız (m/s)
  - max_angular_speed: Maksimum açısal hız (rad/s)
"""

import math

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from std_msgs.msg import Float32MultiArray


class TeleopBridgeNode(Node):
    """cmd_vel → diferansiyel motor hızları dönüştürücü."""

    def __init__(self):
        super().__init__("teleop_bridge")

        # Parametreler
        self.declare_parameter("wheel_separation", 0.993)
        self.declare_parameter("wheel_radius", 0.15)
        self.declare_parameter("max_linear_speed", 3.0)
        self.declare_parameter("max_angular_speed", 2.0)
        self.declare_parameter("cmd_timeout_sec", 0.5)

        self.wheel_sep = self.get_parameter("wheel_separation").value
        self.wheel_rad = self.get_parameter("wheel_radius").value
        self.max_lin = self.get_parameter("max_linear_speed").value
        self.max_ang = self.get_parameter("max_angular_speed").value
        self.cmd_timeout = self.get_parameter("cmd_timeout_sec").value

        # /cmd_vel subscriber
        self.create_subscription(Twist, "/cmd_vel", self._cmd_vel_cb, 10)

        # Motor komutu publisher (Teensy micro-ROS dinler)
        # Format: [left_speed_mps, right_speed_mps]
        self.motor_pub = self.create_publisher(
            Float32MultiArray, "/motor_cmd", 10
        )

        # Timeout kontrolü
        self.last_cmd_time = self.get_clock().now()
        self.timeout_warned = False
        self.create_timer(0.05, self._watchdog_check)  # 20 Hz

        self.get_logger().info(
            f"Teleop bridge ready: "
            f"wheel_sep={self.wheel_sep:.3f}m, "
            f"wheel_rad={self.wheel_rad:.3f}m"
        )

    def _cmd_vel_cb(self, msg: Twist):
        """cmd_vel → sol/sağ motor hızı dönüşümü (diferansiyel kinematik)."""
        # NaN/Inf koruma (audit_2026-05-16.md P0):
        # NaN ile karsilastirma daima False → clamp etkisiz, target_*_mps=NaN
        # Teensy'ye ulasir, PID NaN uretir, motor davranisi belirsizlesir.
        # Mesaji tamamen reddet ve last_cmd_time'i UPDATE ETME (watchdog
        # devreye girsin).
        if not (math.isfinite(msg.linear.x) and math.isfinite(msg.angular.z)):
            self.get_logger().warn(
                f"/cmd_vel NaN/Inf icerdi (lin={msg.linear.x}, "
                f"ang={msg.angular.z}) - mesaj reddedildi")
            return

        self.last_cmd_time = self.get_clock().now()
        if self.timeout_warned:
            self.get_logger().info("/cmd_vel akisi geri geldi")
            self.timeout_warned = False

        # Hız sınırla
        vx = max(-self.max_lin, min(self.max_lin, msg.linear.x))
        wz = max(-self.max_ang, min(self.max_ang, msg.angular.z))

        # Diferansiyel kinematik
        # v_left  = vx - (wz * L / 2)
        # v_right = vx + (wz * L / 2)
        v_left = vx - (wz * self.wheel_sep / 2.0)
        v_right = vx + (wz * self.wheel_sep / 2.0)

        # Post-kinematic teker hizi clamp'i (audit P1.12):
        # vx ve wz ayri ayri clamp edilse bile birlesik sol/sag fizik
        # sinirini asabilir (ornek: vx=3, wz=2 -> v_right=3.99). Tek tarafi
        # max'a sabitlemek yerine curvature'i koruyarak orantili kucult.
        max_wheel_speed = max(abs(v_left), abs(v_right))
        if max_wheel_speed > self.max_lin:
            scale = self.max_lin / max_wheel_speed
            v_left *= scale
            v_right *= scale

        # Motor komutu gönder
        motor_msg = Float32MultiArray()
        motor_msg.data = [float(v_left), float(v_right)]
        self.motor_pub.publish(motor_msg)

    def _watchdog_check(self):
        """cmd_vel timeout → /motor_cmd YAYINI KES.

        ONCEDEN: timeout'ta [0.0, 0.0] yayinlaniyordu. Bu Teensy'nin
        last_cmd_time'ini update ediyor ve donanim watchdog'u "saglikli"
        sayiyordu — fren acik kaliyordu (audit_2026-05-16.md P0).

        SIMDI: timeout'ta yayin durur. Teensy 200ms watchdog devreye girer,
        target_left/right=0 yapar VE freni aktif eder (set_brake(true)).
        Boylece teleop_bridge crash'i veya cmd_vel kesilmesi gercekten
        guvenli durusa cevirilir.
        """
        elapsed = (self.get_clock().now() - self.last_cmd_time).nanoseconds / 1e9
        if elapsed > self.cmd_timeout and not self.timeout_warned:
            self.get_logger().warn(
                f"/cmd_vel {elapsed:.2f}s'dir gelmiyor - /motor_cmd yayini "
                f"kesildi, Teensy watchdog fren'i aktive edecek")
            self.timeout_warned = True


def main(args=None):
    rclpy.init(args=args)
    node = TeleopBridgeNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
