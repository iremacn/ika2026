"""
GPS Waypoint Navigator - IKA 2026

Otonom gorev basinda baslangic noktasindan harita koordinatinda belirlenen
ilk waypoint'e surus. RTK GPS (cm hassasiyeti) ile mutlak konum referansi.

Akis:
  1. /gps/fix (NavSatFix) ile mevcut lat/lon al
  2. Yapilandirilmis hedef waypoint'i (lat/lon) -> map koordinatina cevir
  3. Nav2 NavigateToPose action client ile hedefe surus baslat
  4. Hedef varildigi an /gps_waypoint/reached (Bool) yayinla

Bagimlilik:
  - robot_localization/navsat_transform_node /gps/odom topic'i sagliyor
  - Nav2 stack ayakta

Yapilandirma:
  - waypoints.yaml dosyasindan ilk waypoint okunur veya parametre verilir
"""

import math

import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from sensor_msgs.msg import NavSatFix
from nav_msgs.msg import Odometry
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import Bool

from nav2_msgs.action import NavigateToPose

from ika_navigation.geo_utils import gps_delta_to_enu_m


class GpsWaypointNavigator(Node):
    """GPS-tabanli ilk waypoint navigatoru.

    NavSatFix -> Nav2 NavigateToPose dispatcher.
    """

    def __init__(self):
        super().__init__("gps_waypoint_navigator")

        # Parametreler
        self.declare_parameter("target_latitude", 0.0)
        self.declare_parameter("target_longitude", 0.0)
        self.declare_parameter("goal_tolerance_m", 1.5)
        self.declare_parameter("auto_start", False)
        self.declare_parameter("map_frame", "map")

        self.target_lat = self.get_parameter("target_latitude").value
        self.target_lon = self.get_parameter("target_longitude").value
        self.tol_m = self.get_parameter("goal_tolerance_m").value
        self.auto_start = self.get_parameter("auto_start").value
        self.map_frame = self.get_parameter("map_frame").value

        # Durum
        self.current_fix = None
        self.gps_odom = None  # navsat_transform'dan map cinsinden konum
        self.goal_sent = False
        self.goal_handle = None

        # Subscribers
        self.create_subscription(NavSatFix, "/gps/fix", self._fix_cb, 10)
        # navsat_transform_node /gps/odom yayini (lat/lon -> map)
        self.create_subscription(Odometry, "/gps/odom", self._gps_odom_cb, 10)
        # Manuel tetikleyici
        self.create_subscription(Bool, "/gps_waypoint/start",
                                 self._start_cb, 10)

        # Publishers
        self.reached_pub = self.create_publisher(
            Bool, "/gps_waypoint/reached", 10)

        # Nav2 action client
        self.nav_client = ActionClient(self, NavigateToPose, "navigate_to_pose")

        # auto_start ise periyodik kontrol
        self.create_timer(1.0, self._maybe_start)

        self.get_logger().info(
            f"GPS waypoint navigator ready. Target: "
            f"lat={self.target_lat:.6f}, lon={self.target_lon:.6f}")

    def _fix_cb(self, msg: NavSatFix):
        # P1-10: Dusuk kaliteli/gecersiz fix dispatch'i bozar. NavSatStatus
        # STATUS_NO_FIX = -1; ayrica NaN lat/lon reddedilmeli. Gecersizde son
        # gecerli fix korunur (yeni dispatch tetiklenmez).
        if msg.status.status < 0:
            self.get_logger().warn(
                "GPS fix gecersiz (STATUS_NO_FIX) - yok sayildi", throttle_duration_sec=5.0)
            return
        if not (math.isfinite(msg.latitude) and math.isfinite(msg.longitude)):
            self.get_logger().warn(
                "GPS fix NaN/Inf lat/lon - yok sayildi", throttle_duration_sec=5.0)
            return
        self.current_fix = msg

    def _gps_odom_cb(self, msg: Odometry):
        self.gps_odom = msg
        # Hedefe varildi mi kontrolu (auto_start modunda)
        if self.goal_sent:
            self._check_reached()

    def _start_cb(self, msg: Bool):
        if msg.data and not self.goal_sent:
            # 0/0 hedef placeholder (audit P1.9): manuel start de
            # auto_start gibi reddetmeli, yoksa Nav2 yanlis goal alir.
            if self.target_lat == 0.0 and self.target_lon == 0.0:
                self.get_logger().warn(
                    "/gps_waypoint/start geldi ama target_lat/lon=0 - "
                    "manuel start reddedildi (saha koordinati config edilmeli)")
                return
            self._dispatch_goal()

    def _maybe_start(self):
        if not self.auto_start or self.goal_sent:
            return
        if self.current_fix is None or self.gps_odom is None:
            return
        if self.target_lat == 0.0 and self.target_lon == 0.0:
            self.get_logger().warn(
                "auto_start=true ama target_lat/lon=0 - waypoint atla")
            return
        self._dispatch_goal()

    def _gps_distance_m(self, lat1, lon1, lat2, lon2):
        """Haversine mesafe (metre)."""
        R = 6_371_000.0
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)
        a = (math.sin(dphi / 2) ** 2
             + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return R * c

    def _check_reached(self):
        if self.current_fix is None:
            return
        d = self._gps_distance_m(
            self.current_fix.latitude, self.current_fix.longitude,
            self.target_lat, self.target_lon)
        if d < self.tol_m:
            msg = Bool()
            msg.data = True
            self.reached_pub.publish(msg)
            self.get_logger().info(
                f"Waypoint REACHED (mesafe={d:.2f} m)")
            # Tek seferlik bayrak
            self.goal_sent = False

    def _dispatch_goal(self):
        """Hedef GPS koordinatini map cinsinden Nav2'ye gonder.

        navsat_transform_node otomatik /gps/odom uretiyor.
        Hedef icin geometric: hedef_GPS - mevcut_GPS = delta_map yaklasik.
        Daha dogrusu icin tf transform veya navsat_transform service kullanilir.
        Burada basit yaklasim: mevcut /gps/odom konumuna delta_xy eklenir.
        """
        if self.gps_odom is None or self.current_fix is None:
            self.get_logger().warn("GPS verisi yok, waypoint dispatch ertelendi")
            return

        # ROS koordinat standardi ENU'dur: x=dogu (boylam), y=kuzey (enlem).
        dx, dy = gps_delta_to_enu_m(
            self.current_fix.latitude,
            self.current_fix.longitude,
            self.target_lat,
            self.target_lon,
        )

        target_x = self.gps_odom.pose.pose.position.x + dx
        target_y = self.gps_odom.pose.pose.position.y + dy

        if not self.nav_client.wait_for_server(timeout_sec=5.0):
            self.get_logger().error("Nav2 action server bulunamadi")
            return

        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = self.map_frame
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x = float(target_x)
        goal.pose.pose.position.y = float(target_y)
        goal.pose.pose.orientation.w = 1.0  # heading bos

        self.get_logger().info(
            f"Nav2'ye GPS waypoint gonderiliyor: "
            f"map=({target_x:.2f}, {target_y:.2f})")

        future = self.nav_client.send_goal_async(goal)
        future.add_done_callback(self._goal_response_cb)
        self.goal_sent = True

    def _goal_response_cb(self, future):
        self.goal_handle = future.result()
        if not self.goal_handle.accepted:
            self.get_logger().error("Nav2 hedefi reddetti")
            self.goal_sent = False
            return
        result_future = self.goal_handle.get_result_async()
        result_future.add_done_callback(self._result_cb)

    def _result_cb(self, future):
        result = future.result()
        self.get_logger().info(f"Nav2 result: status={result.status}")


def main(args=None):
    rclpy.init(args=args)
    node = GpsWaypointNavigator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
