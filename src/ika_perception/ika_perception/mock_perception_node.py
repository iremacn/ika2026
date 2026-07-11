"""
Mock Perception Node - Simulasyon icin sahte algilama (ADR-004 uyumlu)

Gercek YOLO/Lane/Sign node'lari yerine koordinat bazli sahte algilama yapar.
Aracin odom pozisyonuna gore parkurdaki objelerin yakininda ilgili
topic'lere publish eder.

Yayinlanan topicler (gercek node'larla ayni):
  /detections                   vision_msgs/Detection2DArray  (YOLO formati)
  /perception/obstacle_cloud    sensor_msgs/PointCloud2       (Nav2 costmap)
  /perception/obstacle_points   sensor_msgs/PointCloud2       (alias)
  /sign/command                 std_msgs/String               (parkur_sign + stop)
  /mock/target_detected         std_msgs/Bool                 (yardimci atis tetigi)

ADR-004 siniflari:
  cone, barrier, sign_01..sign_11, sign_11_end, sign_stop, slider, target

Kullanim:
  ros2 run ika_perception mock_perception --ros-args \\
    -p objects_yaml:=/path/to/mock_objects.yaml
"""

import math
import struct

import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from sensor_msgs.msg import PointCloud2, PointField
from std_msgs.msg import Header, String, Bool

try:
    from vision_msgs.msg import Detection2DArray, Detection2D, ObjectHypothesisWithPose
    _HAS_VISION_MSGS = True
except ImportError:
    _HAS_VISION_MSGS = False

import yaml


SIGN_CLASSES = {f"sign_{i:02d}" for i in range(1, 12)}
CLASS_NAMES = {
    "cone", "barrier", "sign_11_end", "sign_stop", "slider", "target",
    *SIGN_CLASSES,
}

# Nav2 costmap'e engel olarak giden siniflar (fiziksel engel)
# sign_* ve sign_stop FSM tetikleyicidir, costmap'e girmez.
# target atis hedefidir, engel degil.
OBSTACLE_CLASSES = {"cone", "barrier", "slider"}


# Dunya-bagimsiz varsayilan test objeleri. Koordinatlar 852bd52 ile silinen
# ika_parkur_demo.world yerlesiminden geliyor; mevcut sliding_obstacle.world
# ile eslesmez. Konum-hassas sim testi icin parametreyle override edilmeli.
# Her obje: type (ADR-004 sinif), x, y, radius (algilama mesafesi)
DEFAULT_OBJECTS = [
    # ETAP 1: Baslangic tabelasi
    {"type": "sign_01", "x": 2.0, "y": 2.0, "radius": 5.0},
    {"type": "barrier", "x": 0.0, "y": 1.5, "radius": 3.0},
    {"type": "barrier", "x": 0.0, "y": -1.5, "radius": 3.0},

    # ETAP 5: Koni slalom
    {"type": "sign_05", "x": 6.0, "y": 2.0, "radius": 5.0},
    {"type": "cone", "x": 8.0, "y": 0.8, "radius": 4.0},
    {"type": "cone", "x": 10.0, "y": -0.8, "radius": 4.0},
    {"type": "cone", "x": 12.0, "y": 0.8, "radius": 4.0},
    {"type": "cone", "x": 14.0, "y": -0.8, "radius": 4.0},

    # ETAP 6: Hareketli engel
    {"type": "sign_06", "x": 17.0, "y": 2.0, "radius": 5.0},
    {"type": "slider", "x": 19.0, "y": 0.0, "radius": 4.0},

    # ETAP 8: Rampa + stop
    {"type": "sign_08", "x": 23.0, "y": 2.0, "radius": 5.0},
    {"type": "sign_stop", "x": 25.5, "y": 0.8, "radius": 4.0},

    # ETAP 9: Atis hedefi
    {"type": "sign_09", "x": 38.0, "y": 2.0, "radius": 5.0},
    {"type": "target", "x": 52.0, "y": 0.0, "radius": 15.0},
    {"type": "barrier", "x": 42.0, "y": 2.5, "radius": 3.0},
    {"type": "barrier", "x": 42.0, "y": -2.5, "radius": 3.0},

    # ETAP 10: Ikinci rampa + stop
    {"type": "sign_10", "x": 60.0, "y": 2.0, "radius": 5.0},
    {"type": "sign_stop", "x": 62.5, "y": 0.8, "radius": 4.0},

    # ETAP 11: Bitis
    {"type": "sign_11", "x": 75.0, "y": 2.0, "radius": 5.0},
    {"type": "sign_11_end", "x": 82.0, "y": 2.0, "radius": 5.0},
]


class MockPerceptionNode(Node):
    """Simulasyonda gercek perception yerine koordinat bazli sahte algilama."""

    def __init__(self):
        super().__init__("mock_perception")

        self.declare_parameter("objects_yaml", "")
        self.declare_parameter("publish_rate", 10.0)
        self.declare_parameter("image_width", 1280)
        self.declare_parameter("image_height", 720)
        # Faz kapisi (ucdan uca prova): bos ise hemen aktif (normal kosu).
        # Dolu ise (ornek '/phase/sprint_active') o Bool topic'i true olana
        # kadar hicbir tetik yayinlanmaz — sprint mock'u arac sprint'e
        # tasinana (teleport) kadar susar, yanlis konumda tabela tetiklemez.
        self.declare_parameter("activate_topic", "")

        # Objeleri yukle
        yaml_path = self.get_parameter("objects_yaml").value
        if yaml_path:
            self.objects = self._load_objects(yaml_path)
        else:
            self.objects = DEFAULT_OBJECTS

        self.image_width = self.get_parameter("image_width").value
        self.image_height = self.get_parameter("image_height").value

        self.get_logger().info(
            f"Mock perception (ADR-004): {len(self.objects)} obje tanimli"
        )
        for obj in self.objects:
            extra = f" value={obj.get('value')}" if "value" in obj else ""
            self.get_logger().info(
                f"  {obj['type']:15s} @ ({obj['x']:+6.1f}, {obj['y']:+6.1f}) "
                f"r={obj['radius']:.1f}m{extra}"
            )

        # Arac pozisyonu
        self.car_x = 0.0
        self.car_y = 0.0
        self.car_yaw = 0.0
        self.pose_received = False

        # Cooldown: ayni tetikleyici mesaj ucuksek (stage/stop/target)
        self._last_trigger = {}  # obj_index -> timestamp

        # Faz kapisi durumu
        activate_topic = self.get_parameter("activate_topic").value
        if activate_topic:
            self.active = False
            self.create_subscription(
                Bool, activate_topic, self._activate_cb, 1)
            self.get_logger().info(
                f"Faz kapisi: '{activate_topic}'=true olana kadar mock "
                "tetikleri BEKLEMEDE.")
        else:
            self.active = True

        # Subscribers
        self.create_subscription(Odometry, "/odom", self._odom_cb, 10)

        # Publishers
        self.cloud_pub = self.create_publisher(
            PointCloud2, "/perception/obstacle_cloud", 10
        )
        self.cloud_alias_pub = self.create_publisher(
            PointCloud2, "/perception/obstacle_points", 10
        )
        self.sign_pub = self.create_publisher(String, "/sign/command", 10)
        self.target_pub = self.create_publisher(Bool, "/mock/target_detected", 10)

        if _HAS_VISION_MSGS:
            self.detections_pub = self.create_publisher(
                Detection2DArray, "/detections", 10
            )
        else:
            self.detections_pub = None
            self.get_logger().warn(
                "vision_msgs yok - /detections Detection2DArray yayin atlanacak. "
                "Kurulum: sudo apt install ros-humble-vision-msgs"
            )

        # Ana dongu
        rate = self.get_parameter("publish_rate").value
        self.create_timer(1.0 / rate, self._tick)

        self.get_logger().info("Mock perception node baslatildi (ADR-004).")

    def _load_objects(self, yaml_path):
        try:
            with open(yaml_path) as f:
                data = yaml.safe_load(f) or {}
            return data.get("objects", [])
        except Exception as e:
            self.get_logger().error(f"YAML yuklenemedi: {e}")
            return DEFAULT_OBJECTS

    def _activate_cb(self, msg: Bool):
        if msg.data and not self.active:
            self.active = True
            self.get_logger().info(
                "Faz kapisi ACILDI — sprint mock tetikleri devrede.")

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
        # Faz kapisi kapaliyken sessiz kal (sprint'e tasinana kadar).
        if not self.active:
            return

        now_sec = self.get_clock().now().nanoseconds / 1e9
        obstacle_points = []

        # /detections mesaj iskeleti
        detections_array = None
        header = Header()
        header.stamp = self.get_clock().now().to_msg()
        header.frame_id = "camera_front_link"

        if self.detections_pub is not None:
            detections_array = Detection2DArray()
            detections_array.header = header

        for i, obj in enumerate(self.objects):
            dx = obj["x"] - self.car_x
            dy = obj["y"] - self.car_y
            dist = math.hypot(dx, dy)

            if dist > obj["radius"]:
                continue

            # Araç yönüne göre nesne önümüzde mi?
            rel_x, rel_y = self._world_to_body(dx, dy)
            if rel_x < 0:  # Arkada — kamera görmez
                continue

            cls_name = self._object_class(obj)

            # 1) /detections (Detection2DArray) - YOLO formati
            if detections_array is not None:
                det = self._make_detection(cls_name, rel_x, rel_y, dist, header)
                if det is not None:
                    detections_array.detections.append(det)

            # 2) Costmap obstacle cloud (fiziksel engel siniflari)
            if cls_name in OBSTACLE_CLASSES:
                obstacle_points.append((rel_x, rel_y, 0.0))

            # 3) FSM tetikleyici topic'ler (cooldown'li)
            last = self._last_trigger.get(i, 0.0)
            if now_sec - last < 3.0:
                continue

            sign_cmd = self._sign_command_for_class(cls_name)
            if sign_cmd:
                msg = String()
                msg.data = sign_cmd
                self.sign_pub.publish(msg)
                self._last_trigger[i] = now_sec
                self.get_logger().info(
                    f"[MOCK] {cls_name} -> {sign_cmd} @ dist={dist:.1f}m"
                )

            elif cls_name == "target":
                msg = Bool()
                msg.data = True
                self.target_pub.publish(msg)
                self._last_trigger[i] = now_sec
                self.get_logger().info(
                    f"[MOCK] target @ dist={dist:.1f}m"
                )

        # /detections yayinla
        if detections_array is not None and detections_array.detections:
            self.detections_pub.publish(detections_array)

        # PointCloud2 yayinla
        if obstacle_points:
            cloud = self._make_cloud(obstacle_points)
            self.cloud_pub.publish(cloud)
            self.cloud_alias_pub.publish(cloud)

    @staticmethod
    def _object_class(obj):
        """Eski mock YAML adlarini ADR-004 sinif adlarina cevir."""
        obj_type = obj["type"]
        if obj_type == "stage_sign":
            return f"sign_{int(obj.get('value', 0)):02d}"
        if obj_type == "parkur_sign":
            return f"sign_{int(obj.get('value', 0)):02d}"
        if obj_type == "stop_sign":
            return "sign_stop"
        if obj_type == "stop_marking":
            return "sign_stop"
        if obj_type == "moving_obstacle":
            return "slider"
        return obj_type

    @staticmethod
    def _sign_command_for_class(cls_name):
        if cls_name == "sign_stop":
            return "stop"
        if cls_name == "sign_11_end":
            return "parkur_sign:11_end"
        if cls_name in SIGN_CLASSES:
            return f"parkur_sign:{int(cls_name.split('_')[1])}"
        return None

    def _make_detection(self, cls_name, rel_x, rel_y, dist, header):
        """ADR-004 sinif adi -> Detection2D mesaji (bbox tahmini pinhole ile)."""
        if not _HAS_VISION_MSGS:
            return None
        if cls_name not in CLASS_NAMES:
            return None

        # Basit pinhole projeksiyon: focal = image_width (1 rad yaklasim)
        # Nesne ~0.5m boyut varsayimi; bbox boyu = boyut/mesafe * focal
        fx = float(self.image_width)
        focal_m = max(dist, 1.0)

        # Sinif bazli nesne boyut tahmini (m)
        size_y_map = {
            "cone": 0.75,
            **{name: 0.60 for name in SIGN_CLASSES},
            "sign_11_end": 0.60,
            "sign_stop": 0.40,
            "target": 0.42,
            "barrier": 0.80,
            "slider": 1.00,
        }
        nominal = size_y_map.get(cls_name, 0.5)
        bbox_h = (nominal / focal_m) * fx
        bbox_w = bbox_h * 0.6  # yaklasik oran

        # Ekran merkezi offset: rel_y -> horizontal piksel
        cx = self.image_width / 2.0 - (rel_y / focal_m) * fx
        cy = self.image_height / 2.0  # merkeze yakin yerlestir

        det = Detection2D()
        det.header = header
        det.bbox.center.position.x = float(cx)
        det.bbox.center.position.y = float(cy)
        det.bbox.size_x = float(bbox_w)
        det.bbox.size_y = float(bbox_h)

        hyp = ObjectHypothesisWithPose()
        hyp.hypothesis.class_id = cls_name
        hyp.hypothesis.score = max(0.6, 1.0 - dist / 30.0)  # uzaklastikça düser
        det.results.append(hyp)
        return det

    def _world_to_body(self, dx, dy):
        cos_a = math.cos(-self.car_yaw)
        sin_a = math.sin(-self.car_yaw)
        bx = cos_a * dx - sin_a * dy
        by = sin_a * dx + cos_a * dy
        return bx, by

    def _make_cloud(self, points):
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
