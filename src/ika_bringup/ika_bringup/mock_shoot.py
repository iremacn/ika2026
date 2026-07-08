"""Sim icin sahte atis yaniti (gercek shooting node yerine).

FSM ATIS_MODU'da /shoot/trigger (Bool true) yayinlar ve /shoot/status'ta
'COMPLETED' bekler. Sim'de gercek shooting node (nisan kamerasi + pan/tilt +
lazer GPIO) yok; bu node tetigi alinca kisa bir "atis suresi" sonra COMPLETED
yayinlar -> FSM ATIS_MODU'dan cikip parkura devam eder (30sn timeout beklemeden).

Kullanim:
  ros2 run ika_bringup mock_shoot --ros-args -p shoot_duration_sec:=2.0
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, String


class MockShoot(Node):
    def __init__(self):
        super().__init__("mock_shoot")
        self.declare_parameter("shoot_duration_sec", 2.0)
        self.duration = float(
            self.get_parameter("shoot_duration_sec").value)

        self.status_pub = self.create_publisher(String, "/shoot/status", 10)
        self.create_subscription(Bool, "/shoot/trigger", self._trigger_cb, 10)

        self._shooting = False
        self._timer = None
        self.get_logger().info(
            f"Mock shoot hazir: /shoot/trigger -> {self.duration:.1f}s sonra "
            "/shoot/status COMPLETED")

    def _trigger_cb(self, msg: Bool):
        if not msg.data:
            # abort/disarm: bekleyen timer da iptal edilmeli; yoksa abort
            # sonrasi yeni tetikte eski timer erken COMPLETED uretebilir.
            self._shooting = False
            self._cancel_timer()
            return
        if self._shooting:
            return
        self._shooting = True
        self._cancel_timer()
        self.get_logger().info(
            f"Atis tetiklendi -> {self.duration:.1f}s atis simule ediliyor")
        self._timer = self.create_timer(self.duration, self._finish)

    def _cancel_timer(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _finish(self):
        self._cancel_timer()
        if not self._shooting:
            return
        self._shooting = False
        msg = String()
        msg.data = "COMPLETED_3/3"
        # birkac kez yayinla (FSM kacirmasin)
        for _ in range(3):
            self.status_pub.publish(msg)
        self.get_logger().info("Atis tamamlandi -> /shoot/status COMPLETED_3/3")


def main():
    rclpy.init()
    node = MockShoot()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
