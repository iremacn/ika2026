#!/usr/bin/env python3
"""Faz kopru node'u: ana parkur -> hizlanma parkuru gecisini SIMDE temsil eder.

Sartname 6.1: arac ana parkuru bitirince ELLE hizlanma parkuruna tasinir ve
oradan sprint'e devam eder. Simulasyonda "elle tasima" adimini teleport ile
temsil ederiz (gercek yarista fiziksel; sim'de set_entity_state).

Akis:
  1. /fsm/state dinlenir. ANA_PARKUR_TAMAMLANDI ILK kez gorulunce kopru
     tetiklenir (idempotent — bir daha tetiklenmez).
  2. Arac /gazebo/set_entity_state ile sprint spawn noktasina isinlanir
     (elle tasima temsili). Hiz sifirlanir.
  3. EKF/lokalizasyon yeni konuma otursun diye settle_sec beklenir.
  4. /phase/sprint_active=true yayinlanir: sprint route_follower bu sinyali
     bekler, ondan once susar (yanlis konuma goal gitmesini onler). Sprint
     tabelalari (sign_11 / sign_11_end) mesh'e gomulu -> gercek YOLO +
     sign_reader surer (mock_perception kaldirildi).
  5. /fsm/command=start_sprint yayinlanir: FSM ANA_PARKUR_TAMAMLANDI'dan
     HIZLANMA'ya gecer (bkz. _command_cb).

Boylece TEK launch ile ucdan uca prova yapilir: ana parkur otonom kosar,
biter, arac sprint'e "tasinir", sprint otonom kosar, 11_end ile
YARIS_TAMAMLANDI.
"""
import math

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import Bool, String

try:
    from gazebo_msgs.srv import SetEntityState
    _HAVE_GAZEBO = True
except ImportError:  # gazebo_msgs yoksa (dev makine) node graceful degrade
    SetEntityState = None
    _HAVE_GAZEBO = False


class PhaseBridge(Node):
    def __init__(self):
        super().__init__("phase_bridge")

        # Sprint spawn noktasi (hizlanma lane girisi). PARKUR_CONFIG['hizlanma']
        # ile AYNI tutulmali; launch bu degerleri parametre olarak gecirir.
        self.declare_parameter("sprint_x", -0.21)
        self.declare_parameter("sprint_y", -3.08)
        self.declare_parameter("sprint_z", 1.49)
        self.declare_parameter("sprint_yaw", 1.5708)
        self.declare_parameter("entity_name", "ika_car_v2")
        # Teleport sonrasi EKF/lokalizasyon oturma suresi.
        self.declare_parameter("settle_sec", 4.0)
        # Tetikleyen FSM state adi (faz-2 baslangici).
        self.declare_parameter("trigger_state", "ANA_PARKUR_TAMAMLANDI")

        self.sprint_x = float(self.get_parameter("sprint_x").value)
        self.sprint_y = float(self.get_parameter("sprint_y").value)
        self.sprint_z = float(self.get_parameter("sprint_z").value)
        self.sprint_yaw = float(self.get_parameter("sprint_yaw").value)
        self.entity_name = self.get_parameter("entity_name").value
        self.settle_sec = float(self.get_parameter("settle_sec").value)
        self.trigger_state = self.get_parameter("trigger_state").value

        self.triggered = False
        self.sprint_activated = False

        self.cmd_pub = self.create_publisher(String, "/fsm/command", 10)
        # latched (TRANSIENT_LOCAL benzeri): gec baglanan sprint node'lari da
        # aktivasyonu alsin diye derinlik 1 + surekli yayin.
        self.sprint_active_pub = self.create_publisher(
            Bool, "/phase/sprint_active", 1)
        # Teleport aninda araci durdur (bayat cmd_vel ile kaymasin).
        self.zero_cmd_pub = self.create_publisher(Twist, "/cmd_vel", 10)

        self.create_subscription(String, "/fsm/state", self._state_cb, 10)

        # Sprint aktivasyonunu surekli yayinla (latch garantisi + gec abone).
        self.create_timer(0.5, self._republish_active)

        self._set_state_cli = None
        if _HAVE_GAZEBO:
            self._set_state_cli = self.create_client(
                SetEntityState, "/gazebo/set_entity_state")
        else:
            self.get_logger().warn(
                "gazebo_msgs yok — teleport devre disi (sadece dev makine). "
                "Sim'de bu node gazebo_ros ile calismali.")

        self.get_logger().info(
            f"Faz koprusu hazir: '{self.trigger_state}' beklenirken sprint "
            f"hedefi ({self.sprint_x:.2f}, {self.sprint_y:.2f}) "
            f"yaw={self.sprint_yaw:.3f}")

    def _state_cb(self, msg: String):
        if self.triggered:
            return
        if msg.data.strip() == self.trigger_state:
            self.triggered = True
            self.get_logger().info(
                f"'{self.trigger_state}' algilandi — arac sprint parkuruna "
                "TASINIYOR (teleport = elle tasima temsili)")
            self._do_teleport()

    def _do_teleport(self):
        # Araci once durdur (bayat komut kaymasi olmasin).
        self.zero_cmd_pub.publish(Twist())

        # GUVENLIK: teleport BASARISIZ olursa sprint BASLATILMAZ. Aksi halde
        # arac ana parkur bitisinde start_sprint alip duz ivmelenir ve
        # HARITADAN DUSER (saha bulgusu). Teleport = elle tasima temsili;
        # tasima olmadan sprint yok.
        if not self._set_state_cli:
            self._abort_teleport(
                "gazebo_msgs yok (dev makine?) — teleport yapilamaz")
            return

        if not self._set_state_cli.wait_for_service(timeout_sec=5.0):
            self._abort_teleport(
                "/gazebo/set_entity_state servisi yok (dunyada "
                "gazebo_ros_state plugin'i yuklu mu?)")
            return

        req = SetEntityState.Request()
        req.state.name = self.entity_name
        req.state.reference_frame = "world"
        req.state.pose.position.x = self.sprint_x
        req.state.pose.position.y = self.sprint_y
        req.state.pose.position.z = self.sprint_z
        qz = math.sin(self.sprint_yaw / 2.0)
        qw = math.cos(self.sprint_yaw / 2.0)
        req.state.pose.orientation.z = qz
        req.state.pose.orientation.w = qw
        # hiz sifir (twist default 0)

        future = self._set_state_cli.call_async(req)
        future.add_done_callback(self._teleport_done)

    def _teleport_done(self, future):
        try:
            res = future.result()
            ok = getattr(res, "success", True)
        except Exception as exc:  # noqa: BLE001
            ok = False
            self.get_logger().error(f"Teleport cagrisi hata: {exc}")
        if not ok:
            self._abort_teleport("teleport servisi basarisiz raporladi")
            return
        self.get_logger().info(
            f"Teleport OK — arac ({self.sprint_x:.2f}, "
            f"{self.sprint_y:.2f}) sprint girisinde. "
            f"{self.settle_sec:.1f} sn lokalizasyon oturmasi bekleniyor.")
        self._start_settle_timer()

    def _abort_teleport(self, reason: str):
        """Teleport yapilamadi -> sprint'i BASLATMA (arac guvende beklesin).

        FSM ANA_PARKUR_TAMAMLANDI'da frenli kalir; start_sprint verilmez,
        /phase/sprint_active=false kalir (sprint mock/rota da uyumaya devam).
        """
        self.get_logger().error(
            f"TELEPORT BASARISIZ ({reason}) — SPRINT BASLATILMADI. Arac "
            "ANA_PARKUR_TAMAMLANDI'da guvende bekliyor. Sim'de hizlanmayi "
            "gormek icin araci elle sprint girisine tasiyip "
            "'/fsm/command: start_sprint' verin.")

    def _start_settle_timer(self):
        # Tek atislik gecikmeli timer: settle sonrasi sprint'i aktive et.
        self._settle_timer = self.create_timer(
            self.settle_sec, self._activate_sprint)

    def _activate_sprint(self):
        # Tek sefer calis (one-shot timer emulasyonu).
        self._settle_timer.cancel()
        if self.sprint_activated:
            return
        self.sprint_activated = True
        self._republish_active()  # /phase/sprint_active=true
        self.get_logger().info(
            "Sprint parkuru AKTIF: mock + rota devrede. start_sprint "
            "yayinlaniyor -> FSM HIZLANMA'ya geciyor.")
        cmd = String()
        cmd.data = "start_sprint"
        self.cmd_pub.publish(cmd)

    def _republish_active(self):
        msg = Bool()
        msg.data = self.sprint_activated
        self.sprint_active_pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = PhaseBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
