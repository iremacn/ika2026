"""
Mock Perception Node - Simulasyon icin sahte algilama

Gercek YOLO/Lane/Sign node'lari yerine koordinat bazli
sahte algilama yapar. Aracin odom pozisyonuna gore
parkurdaki objelerin yakininda ilgili topic'lere publish eder.

Kullanim:
  ros2 run ika_perception mock_perception --ros-args \
    -p objects_yaml:=path/to/mock_objects.yaml

Topic ciktilari (gercek node'larla ayni):
  /perception/obstacle_cloud (PointCloud2)
  /sign/command (String)
  /fsm/command (String) - atis modu tetikleme
"""

import math
import struct

import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from sensor_msgs.msg import PointCloud2, PointField
from std_msgs.msg import Header, String, Bool

import yaml


# Varsayilan parkur objeleri (odom frame) - sartname bazli 5 sinif
# Her obje: type, x, y, radius (algilama mesafesi)
DEFAULT_OBJECTS = [
    # Koni slalomu (sartname 6.7)
    {"type": "cone", "x": 4.0, "y": -9.0, "radius": 3.0},
    {"type": "cone", "x": 6.0, "y": -10.0, "radius": 3.0},
    {"type": "cone", "x": 8.0, "y": -9.0, "radius": 3.0},
    {"type": "cone", "x": 10.0, "y": -10.0, "radius": 3.0},
    # Parkur asama tabelasi (sartname 6.2 - kirmizi daire + numara)
    {"type": "parkur_sign", "x": -1.5, "y": -11.0, "radius": 3.0, "value": "5"},
    {"type": "parkur_sign", "x": -2.5, "y": -15.0, "radius": 3.0, "value": "8"},
    # Rampa stop isareti (sartname 6.10)
    {"type": "stop_marking", "x": -1.0, "y": -18.5, "radius": 3.0},
    # Atis hedefi (sartname 6.10)
    {"type": "target", "x": 10.0, "y": -19.0, "radius": 5.0},
    # Kayar engel (sartname 6.8)
    {"type": "moving_obstacle", "x": 14.0, "y": -12.0, "radius": 4.0},
]


class MockPerceptionNode(Node):
    """Simulasyonda gercek perception yerine koordinat bazli sahte algilama."""

    def __init__(self):
        super().__init__("mock_perception")

        self.declare_parameter("objects_yaml", "")
        self.declare_parameter("publish_rate", 10.0)

        # Objeleri yukle
        yaml_path = self.get_parameter("objects_yaml").value
        if yaml_path:
            self.objects = self._load_objects(yaml_path)
        else:
            self.objects = DEFAULT_OBJECTS

        self.get_logger().info(
            f"Mock perception: {len(self.objects)} obje tanimli"
        )
        for obj in self.objects:
            self.get_logger().info(
                f"  {obj['type']} @ ({obj['x']:.1f}, {obj['y']:.1f}) "
                f"r={obj['radius']:.1f}m"
            )

        # Arac pozisyonu
        self.car_x = 0.0
        self.car_y = 0.0
        self.car_yaw = 0.0
        self.pose_received = False

        # Cooldown: ayni objeyi surekli publish etmesin
        self._last_trigger = {}  # obj_index -> timestamp

        # Subscribers
        self.create_subscription(Odometry, "/odom", self._odom_cb, 10)

        # Publishers (gercek node'larla ayni topic isimleri)
        self.cloud_pub = self.create_publisher(
            PointCloud2, "/perception/obstacle_cloud", 10
        )
        self.sign_pub = self.create_publisher(String, "/sign/command", 10)
        self.target_pub = self.create_publisher(Bool, "/mock/target_detected", 10)

        # Ana dongu
        rate = self.get_parameter("publish_rate").value
        self.create_timer(1.0 / rate, self._tick)

        self.get_logger().info("Mock perception node baslatildi.")

    def _load_objects(self, yaml_path):
        """YAML dosyasindan obje listesi yukle."""
        try:
            with open(yaml_path) as f:
                data = yaml.safe_load(f) or {}
            return data.get("objects", [])
        except Exception as e:
            self.get_logger().error(f"YAML yuklenemedi: {e}")
            return DEFAULT_OBJECTS

    def _odom_cb(self, msg: Odometry):
        self.car_x = msg.pose.pose.position.x
        self.car_y = msg.pose.pose.position.y
        q = msg.pose.pose.orientation
        siny = 2.0 * (q.w * q.z + q.x * q.y)
        cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self.car_yaw = math.atan2(siny, cosy)
        self.pose_received = True

    def _tick(self):
        if not self.pose_received:
            return

        now_sec = self.get_clock().now().nanoseconds / 1e9
        obstacle_points = []

        for i, obj in enumerate(self.objects):
            dx = obj["x"] - self.car_x
            dy = obj["y"] - self.car_y
            dist = math.hypot(dx, dy)

            if dist > obj["radius"]:
                continue

            # Cooldown kontrolu (3 saniye)
            last = self._last_trigger.get(i, 0.0)
            if now_sec - last < 3.0:
                continue

            obj_type = obj["type"]

            if obj_type == "cone":
                # Koniyi PointCloud2 engel olarak ekle (sartname 6.7)
                rel_x, rel_y = self._world_to_body(dx, dy)
                obstacle_points.append((rel_x, rel_y, 0.0))
                self.get_logger().info(
                    f"[MOCK] Koni algilandi @ dist={dist:.1f}m"
                )

            elif obj_type == "moving_obstacle":
                # Kayar engeli PointCloud2 engel olarak ekle (sartname 6.8)
                rel_x, rel_y = self._world_to_body(dx, dy)
                obstacle_points.append((rel_x, rel_y, 0.0))
                self._last_trigger[i] = now_sec
                self.get_logger().info(
                    f"[MOCK] Kayar engel algilandi @ dist={dist:.1f}m"
                )

            elif obj_type == "parkur_sign":
                # Parkur asama tabelasi (sartname 6.2)
                value = obj.get("value", "0")
                msg = String()
                msg.data = f"parkur_sign:{value}"
                self.sign_pub.publish(msg)
                self._last_trigger[i] = now_sec
                self.get_logger().info(
                    f"[MOCK] Parkur tabelasi: etap {value} @ dist={dist:.1f}m"
                )

            elif obj_type == "stop_marking":
                # Rampa stop isareti (sartname 6.10)
                msg = String()
                msg.data = "stop"
                self.sign_pub.publish(msg)
                self._last_trigger[i] = now_sec
                self.get_logger().info(
                    f"[MOCK] Stop isareti algilandi @ dist={dist:.1f}m"
                )

            elif obj_type == "target":
                # Atis hedefi (sartname 6.10)
                msg = Bool()
                msg.data = True
                self.target_pub.publish(msg)
                self._last_trigger[i] = now_sec
                self.get_logger().info(
                    f"[MOCK] Atis hedefi algilandi @ dist={dist:.1f}m"
                )

        # Engel noktalarini PointCloud2 olarak yayinla
        if obstacle_points:
            cloud = self._make_cloud(obstacle_points)
            self.cloud_pub.publish(cloud)

    def _world_to_body(self, dx, dy):
        """World frame delta -> body frame (aracin bakis yonune gore)."""
        cos_a = math.cos(-self.car_yaw)
        sin_a = math.sin(-self.car_yaw)
        bx = cos_a * dx - sin_a * dy
        by = sin_a * dx + cos_a * dy
        return bx, by

    def _make_cloud(self, points):
        """PointCloud2 mesaji olustur (Nav2 costmap uyumlu)."""
        msg = PointCloud2()
        msg.header = Header()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "base_link"
        msg.height = 1
        msg.width = len(points)
        msg.fields = [
            PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
            PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
            PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
        ]
        msg.is_bigendian = False
        msg.point_step = 12
        msg.row_step = 12 * len(points)
        msg.is_dense = True
        buf = bytearray()
        for x, y, z in points:
            buf += struct.pack("fff", x, y, z)
        msg.data = bytes(buf)
        return msg


def main(args=None):
    rclpy.init(args=args)
    node = MockPerceptionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
