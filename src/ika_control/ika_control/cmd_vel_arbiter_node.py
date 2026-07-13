"""Tek yetkili araç hız komutu hakemi.

Nav2, manuel kumanda ve FSM güvenlik komutlarını ayrı topic'lerde tutar.
Yalnız bu node ``/cmd_vel`` yayınlar; böylece bir güvenlik duruşunun başka
bir publisher tarafından ezilmesi engellenir.
"""

import math
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import Bool, String


STOPPED_STATES = {
    "BASLANGIC_KONTROL",
    "BEKLEME_IDLE",
    "ATIS_MODU",
    "ACIL_DURDURMA",
    "YARIS_TAMAMLANDI",
    "ANA_PARKUR_TAMAMLANDI",
}
MANUAL_STATES = {"MANUEL_MOD"}


class CmdVelArbiterNode(Node):
    """Hız kaynaklarını durum, tazelik ve emniyet önceliğiyle birleştirir."""

    def __init__(self):
        super().__init__("cmd_vel_arbiter")

        self.declare_parameter("command_timeout_sec", 0.25)
        # 3.0 -> 6.0: HIZLANMA parkuru (sartname §6.11, zaman puanli) FSM
        # dogrudan /cmd_vel/safety'ye ~5.5 m/s yayinlar; 3.0 clamp sprint
        # hizini kirpiyordu. Bu clamp yalniz nihai guvenlik tavani; FSM
        # HIZLANMA DISINDA yuksek hiz yayinlamaz (etap hizlari ~2.5 m/s),
        # dolayisiyla tavani yukseltmek normal surusu etkilemez.
        self.declare_parameter("max_linear_speed", 6.0)
        self.declare_parameter("max_angular_speed", 2.0)
        self.declare_parameter("allow_manual_without_fsm", False)
        self.declare_parameter("allow_navigation_without_fsm", False)
        # FSM /fsm/state'i 20 Hz yayinlar; >1 s gelmiyorsa FSM olu/hung kabul
        # edilip otonom (navigation) komutlari GECIRILMEZ -> arac sifir komutla
        # durur (K3: FSM cokerse supervizorsuz otonom surusu engelle).
        self.declare_parameter("fsm_state_timeout_sec", 1.0)

        self.command_timeout = float(
            self.get_parameter("command_timeout_sec").value)
        self.max_linear = float(
            self.get_parameter("max_linear_speed").value)
        self.max_angular = float(
            self.get_parameter("max_angular_speed").value)
        self.allow_manual_without_fsm = bool(
            self.get_parameter("allow_manual_without_fsm").value)
        self.allow_navigation_without_fsm = bool(
            self.get_parameter("allow_navigation_without_fsm").value)
        self.fsm_state_timeout = float(
            self.get_parameter("fsm_state_timeout_sec").value)

        self.fsm_state = ""
        self.last_state_time = None
        self.emergency_active = False
        self.commands = {
            "navigation": (None, None),
            "manual": (None, None),
            "safety": (None, None),
        }

        self.create_subscription(
            Twist, "/cmd_vel/navigation",
            lambda msg: self._command_cb("navigation", msg), 10)
        self.create_subscription(
            Twist, "/cmd_vel/manual",
            lambda msg: self._command_cb("manual", msg), 10)
        self.create_subscription(
            Twist, "/cmd_vel/safety",
            lambda msg: self._command_cb("safety", msg), 10)
        self.create_subscription(String, "/fsm/state", self._state_cb, 10)
        self.create_subscription(
            Bool, "/emergency_stop", self._emergency_cb, 10)

        self.output_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.create_timer(0.05, self._publish_selected)
        self.get_logger().info(
            "cmd_vel arbiter ready: navigation/manual/safety -> /cmd_vel")

    def _command_cb(self, source: str, msg: Twist):
        if not (math.isfinite(msg.linear.x) and
                math.isfinite(msg.angular.z)):
            self.get_logger().warn(
                f"{source} hiz komutu NaN/Inf iceriyor; reddedildi")
            return
        self.commands[source] = (msg, time.monotonic())

    def _state_cb(self, msg: String):
        self.fsm_state = msg.data.strip().upper()
        self.last_state_time = time.monotonic()

    def _emergency_cb(self, msg: Bool):
        self.emergency_active = bool(msg.data)

    def _fresh_command(self, source: str, now: float):
        msg, stamp = self.commands[source]
        if msg is None or stamp is None:
            return None
        if now - stamp > self.command_timeout:
            return None
        return msg

    def _select_command(self, now: float) -> Twist:
        # FSM state bayatsa (FSM olu/hung) fsm_state'i YOK say: otonom
        # (navigation) komutlari supervizor olmadan gecmesin; arac sifir
        # komutla dursun. Sim override'lari (allow_*_without_fsm) korunur.
        state = self.fsm_state
        if (self.last_state_time is None
                or now - self.last_state_time > self.fsm_state_timeout):
            state = ""

        if self.emergency_active or state in STOPPED_STATES:
            return Twist()

        safety = self._fresh_command("safety", now)
        if safety is not None:
            return safety

        if state in MANUAL_STATES:
            return self._fresh_command("manual", now) or Twist()

        if state:
            return self._fresh_command("navigation", now) or Twist()

        if self.allow_manual_without_fsm:
            return self._fresh_command("manual", now) or Twist()
        if self.allow_navigation_without_fsm:
            return self._fresh_command("navigation", now) or Twist()
        return Twist()

    def _sanitize(self, msg: Twist) -> Twist:
        output = Twist()
        output.linear.x = max(
            -self.max_linear, min(self.max_linear, msg.linear.x))
        output.angular.z = max(
            -self.max_angular, min(self.max_angular, msg.angular.z))
        return output

    def _publish_selected(self):
        selected = self._select_command(time.monotonic())
        self.output_pub.publish(self._sanitize(selected))


def main(args=None):
    rclpy.init(args=args)
    node = CmdVelArbiterNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
