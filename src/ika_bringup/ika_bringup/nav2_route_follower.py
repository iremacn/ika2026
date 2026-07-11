"""Kaydedilen waypoint YAML'ini Nav2 FollowWaypoints action'ina gonderir.

Bu, eski ika_bringup/waypoint_follower'dan FARKLIDIR: orada kendi basit
P-kontrolcusu her noktaya duz gidiyordu (Nav2 yok -> planlama/engelden kacinma
yok). Burada Nav2'nin `FollowWaypoints` action'i kullanilir; Nav2 her waypoint'e
TAM planlama + ortalanmis path + engelden kacinma ile surer. Waypoint'ler
sadece 'nereye' (gorev katmani); 'nasil' Nav2'nin isi.

Yon (yaw): her waypoint icin bir sonrakine bakacak sekilde otomatik hesaplanir
(son waypoint onceki segmentin yonunu korur). RViz'de gormek icin rota /route
(nav_msgs/Path) olarak yayinlanir.

On kosul: spawn + ekf + nav2_sim_static calisiyor olmali (Nav2 aktif).
Kullanim:
  ros2 run ika_bringup nav2_route_follower --ros-args -p route_file:=<yol>.yaml
"""

import math
import os
import time

import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node

from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Path
from nav2_msgs.action import FollowWaypoints
from std_msgs.msg import Bool

import yaml


def yaw_to_quat(yaw):
    return (0.0, 0.0, math.sin(yaw / 2.0), math.cos(yaw / 2.0))


class Nav2RouteFollower(Node):
    def __init__(self):
        super().__init__("nav2_route_follower")

        self.declare_parameter("route_file", "")
        self.declare_parameter("frame_id", "map")
        self.declare_parameter("loop", False)
        # Faz kapisi (ucdan uca prova): bos ise hemen goal gonder (normal).
        # Dolu ise (ornek '/phase/sprint_active') o Bool topic'i true olana
        # kadar goal GONDERILMEZ — sprint rotasi arac sprint'e tasinana
        # (teleport) kadar bekler, yanlis konumdan plan yapmaz.
        self.declare_parameter("activate_topic", "")

        rf = self.get_parameter("route_file").get_parameter_value().string_value
        if not rf:
            rf = os.path.expanduser(
                "~/Desktop/ika2026/maps/waypoints_ana_parkur.yaml"
            )
        self.route_file = os.path.expanduser(rf)
        self.loop = self.get_parameter("loop").get_parameter_value().bool_value

        self.frame_id, self.poses = self._load_route(self.route_file)
        if not self.poses:
            self.get_logger().error(
                f"Waypoint bulunamadi: {self.route_file}. Once waypoint_recorder "
                "ile rota tanimla."
            )
            raise SystemExit(1)

        self.get_logger().info(
            f"{len(self.poses)} waypoint yuklendi ({self.frame_id}): "
            f"{self.route_file}"
        )

        # Faz kapisi: aktivasyona kadar TAM SESSIZLIK — ne goal ne /route.
        # KRITIK: /route yayini da kapida olmali. Iki follower (ana + sprint)
        # ayni /route topic'ine yazar; sprint follower'in path'i teleport'tan
        # ONCE yayinlamasi FSM'in rota-bazli mantiklarini (dik egim lat_off,
        # kayar engel ekseni, ana bitis tetigi) YANLIS rotayla zehirliyordu
        # (saha bulgusu: dik egimde 'rotadan sapma 10.1 m' — aslinda sprint
        # rotasina olan mesafeydi).
        activate_topic = self.get_parameter(
            "activate_topic").get_parameter_value().string_value
        self._gated = bool(activate_topic)

        # RViz'de rotayi goster (kapi kapaliyken _publish_path sessiz kalir)
        self.path_pub = self.create_publisher(Path, "/route", 1)
        self._publish_path()
        # path'i birkac kez yayinla (RViz gec baglanabilir)
        self.create_timer(1.0, self._publish_path)

        self._client = ActionClient(self, FollowWaypoints, "/follow_waypoints")
        self._goal_handle = None
        self._send_attempts = 0
        self._response_watchdog = None

        if self._gated:
            self.get_logger().info(
                f"Faz kapisi: '{activate_topic}'=true olana kadar rota "
                "YAYINLANMAYACAK ve GONDERILMEYECEK (sprint teleport'u "
                "bekleniyor).")
            self.create_subscription(
                Bool, activate_topic, self._activate_cb, 1)
        else:
            self._send_when_ready()

    def _activate_cb(self, msg: Bool):
        if msg.data and self._gated:
            self._gated = False
            self.get_logger().info(
                "Faz kapisi ACILDI — sprint rotasi yayinlaniyor ve "
                "Nav2'ye gonderiliyor.")
            self._publish_path()
            self._send_when_ready()

    # ------------------------------------------------------------------
    def _load_route(self, path):
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        frame = data.get("frame_id", "map")
        raw = [(float(wp["x"]), float(wp["y"])) for wp in data.get("waypoints", [])]

        poses = []
        n = len(raw)
        for i, (x, y) in enumerate(raw):
            # yaw: bir sonraki noktaya bak; son nokta onceki segmenti korur
            if i < n - 1:
                nx, ny = raw[i + 1]
                yaw = math.atan2(ny - y, nx - x)
            elif n >= 2:
                px, py = raw[i - 1]
                yaw = math.atan2(y - py, x - px)
            else:
                yaw = 0.0
            ps = PoseStamped()
            ps.header.frame_id = frame
            ps.pose.position.x = x
            ps.pose.position.y = y
            qx, qy, qz, qw = yaw_to_quat(yaw)
            ps.pose.orientation.x = qx
            ps.pose.orientation.y = qy
            ps.pose.orientation.z = qz
            ps.pose.orientation.w = qw
            poses.append(ps)
        return frame, poses

    def _publish_path(self):
        if self._gated:
            return
        path = Path()
        path.header.frame_id = self.frame_id
        path.header.stamp = self.get_clock().now().to_msg()
        for ps in self.poses:
            ps.header.stamp = path.header.stamp
            path.poses.append(ps)
        self.path_pub.publish(path)

    # ------------------------------------------------------------------
    def _send_when_ready(self):
        self.get_logger().info("Nav2 /follow_waypoints action server bekleniyor...")
        if not self._client.wait_for_server(timeout_sec=15.0):
            self.get_logger().error(
                "/follow_waypoints action server yok. Nav2 (nav2_sim_static) "
                "calisiyor ve aktif mi?"
            )
            raise SystemExit(1)
        # DDS ters-kanal eslesmesi icin kisa nefes: server KESFEDILMIS olsa
        # da goal-yanit okuyucusu heniz eslesmemis olabiliyor. Hemen
        # gonderilen goal'un YANITI kayboluyordu (waypoint_follower log'u:
        # 'Failed to send goal response ... (timeout)') ve client sonsuza
        # dek bekliyordu -> arac hic harekete baslamiyordu (aralikli hata).
        time.sleep(1.0)
        self._send_goal()

    def _send_goal(self):
        self._send_attempts += 1
        goal = FollowWaypoints.Goal()
        goal.poses = self.poses
        self.get_logger().info(
            f"{len(self.poses)} waypoint Nav2'ye gonderiliyor "
            f"(deneme {self._send_attempts}; tam planlama + engelden kacinma)."
        )
        fut = self._client.send_goal_async(goal, feedback_callback=self._feedback)
        fut.add_done_callback(self._goal_response)
        # Yanit bekcisi: yanit DDS'te kaybolursa yeniden gonder. Ayni goal'un
        # tekrari zararsizdir (Nav2 yeni goal'u kabul edip eskisini iptal
        # eder; waypoint listesi ayni).
        self._arm_watchdog()

    def _arm_watchdog(self):
        if self._response_watchdog is not None:
            self.destroy_timer(self._response_watchdog)
        self._response_watchdog = self.create_timer(8.0, self._watchdog_cb)

    def _watchdog_cb(self):
        self.destroy_timer(self._response_watchdog)
        self._response_watchdog = None
        if self._goal_handle is not None:
            return
        if self._send_attempts >= 5:
            self.get_logger().error(
                "Nav2 goal yaniti 5 denemede de gelmedi — rota baslatilamadi.")
            raise SystemExit(1)
        self.get_logger().warn(
            "Nav2 goal YANITI gelmedi (DDS yanit kaybi olasi) — goal "
            "yeniden gonderiliyor...")
        self._send_goal()

    def _goal_response(self, future):
        if self._response_watchdog is not None:
            self.destroy_timer(self._response_watchdog)
            self._response_watchdog = None
        handle = future.result()
        if not handle.accepted:
            self.get_logger().error("Nav2 hedefi reddetti.")
            raise SystemExit(1)
        self._goal_handle = handle
        self.get_logger().info("Nav2 rotayi kabul etti, surus basladi.")
        handle.get_result_async().add_done_callback(self._result)

    def _feedback(self, feedback_msg):
        cur = feedback_msg.feedback.current_waypoint
        self.get_logger().info(
            f"-> WP[{cur}] hedefine gidiliyor "
            f"({cur + 1}/{len(self.poses)})"
        )

    def _result(self, future):
        result = future.result().result
        missed = list(result.missed_waypoints)
        if missed:
            self.get_logger().warn(
                f"Rota bitti. ULASILAMAYAN waypoint index'leri: {missed}"
            )
        else:
            self.get_logger().info(
                "✓ Rota tamamlandi — tum waypoint'lere ulasildi."
            )
        if self.loop:
            self.get_logger().info("loop=true: rota bastan gonderiliyor.")
            self._goal_handle = None
            self._send_attempts = 0
            self._send_when_ready()
        else:
            raise SystemExit(0)


def main():
    rclpy.init()
    node = Nav2RouteFollower()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
