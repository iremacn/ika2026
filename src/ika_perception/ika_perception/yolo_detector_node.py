"""
YOLOv8 Nesne Algilama Node'u

Kameradan gelen goruntulerde 8 sinif tespit eder:
  cone, stop_sign, speed_sign, direction_sign, target, barrier, moving_obstacle, person

Ciktilar:
  /detections (Detection2DArray benzeri - custom topic)
  /perception/detection_image (gorsellestirilmis goruntu)
  /perception/obstacle_cloud (PointCloud2 - Nav2 costmap icin)

TensorRT INT8 destegi: model_path .engine dosyasi verilirse otomatik kullanilir.
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, PointCloud2, PointField
from std_msgs.msg import Header
from cv_bridge import CvBridge

import numpy as np
import struct

# ultralytics lazy import (Jetson'da TensorRT ile calisir)
_yolo_model = None


def _get_model(model_path, device):
    global _yolo_model
    if _yolo_model is None:
        from ultralytics import YOLO
        _yolo_model = YOLO(model_path)
        # TensorRT/ONNX engine ise device belirtmeye gerek yok
        if not model_path.endswith((".engine", ".onnx")):
            _yolo_model.to(device)
    return _yolo_model


# 8 sinif - indeks sirasina gore
CLASS_NAMES = [
    "cone",           # 0 - trafik konisi
    "stop_sign",      # 1 - DUR tabelasi
    "speed_sign",     # 2 - hiz limiti tabelasi
    "direction_sign", # 3 - yon tabelasi
    "target",         # 4 - atis hedefi (A3 beyaz kagit)
    "barrier",        # 5 - bariyer/engel
    "moving_obstacle",# 6 - kayar engel
    "person",         # 7 - insan (guvenlik)
]

# Nav2 costmap'e engel olarak eklenmesi gereken siniflar
OBSTACLE_CLASSES = {"cone", "barrier", "moving_obstacle", "person"}


class YoloDetectorNode(Node):
    def __init__(self):
        super().__init__("yolo_detector")

        # Parametreler
        self.declare_parameter("model_path", "models/ika_yolov8n.pt")
        self.declare_parameter("confidence_threshold", 0.5)
        self.declare_parameter("device", "0")  # "0" = GPU, "cpu" = CPU
        self.declare_parameter("input_topic", "/camera/image_raw")
        self.declare_parameter("publish_viz", True)
        self.declare_parameter("obstacle_depth_m", 5.0)

        self.model_path = self.get_parameter("model_path").value
        self.conf_thresh = self.get_parameter("confidence_threshold").value
        self.device = self.get_parameter("device").value
        input_topic = self.get_parameter("input_topic").value
        self.publish_viz = self.get_parameter("publish_viz").value
        self.obstacle_depth = self.get_parameter("obstacle_depth_m").value

        self.bridge = CvBridge()

        # Subscribers
        self.create_subscription(Image, input_topic, self._image_cb, 5)

        # Publishers
        self.det_pub = self.create_publisher(Image, "/perception/detection_image", 5)
        self.cloud_pub = self.create_publisher(
            PointCloud2, "/perception/obstacle_cloud", 5
        )

        self.get_logger().info(
            f"YOLOv8 detector: model={self.model_path}, "
            f"conf={self.conf_thresh}, device={self.device}"
        )

    def _image_cb(self, msg: Image):
        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        except Exception as e:
            self.get_logger().error(f"Image conversion failed: {e}")
            return

        model = _get_model(self.model_path, self.device)

        results = model.predict(
            cv_image,
            conf=self.conf_thresh,
            verbose=False,
            imgsz=640,
        )

        if not results or len(results) == 0:
            return

        result = results[0]
        boxes = result.boxes

        obstacle_points = []
        h, w = cv_image.shape[:2]
        fx = w  # basit pinhole model yaklasimi

        for box in boxes:
            cls_id = int(box.cls[0])
            conf = float(box.conf[0])
            x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()

            if cls_id >= len(CLASS_NAMES):
                continue

            cls_name = CLASS_NAMES[cls_id]

            # Engel siniflarini PointCloud2'ye ekle (Nav2 icin)
            if cls_name in OBSTACLE_CLASSES:
                cx = (x1 + x2) / 2.0
                cy = (y1 + y2) / 2.0
                # Basit derinlik tahmini: bbox genisligi ile ters orantili
                bbox_w = x2 - x1
                depth = max(1.0, self.obstacle_depth * (100.0 / max(bbox_w, 1.0)))
                depth = min(depth, 15.0)

                # Piksel → 3D nokta (basit pinhole)
                px = (cx - w / 2.0) / fx * depth
                py = (cy - h / 2.0) / fx * depth
                obstacle_points.append((depth, -px, -py))

        # Gorsellestirme yayinla
        if self.publish_viz and boxes is not None:
            viz_img = result.plot()
            viz_msg = self.bridge.cv2_to_imgmsg(viz_img, "bgr8")
            viz_msg.header = msg.header
            self.det_pub.publish(viz_msg)

        # PointCloud2 yayinla (Nav2 obstacle layer icin)
        if obstacle_points:
            cloud_msg = self._make_pointcloud(obstacle_points, msg.header)
            self.cloud_pub.publish(cloud_msg)

    def _make_pointcloud(self, points, header):
        """3D noktalardan PointCloud2 mesaji olustur."""
        msg = PointCloud2()
        msg.header = Header()
        msg.header.stamp = header.stamp
        msg.header.frame_id = "camera_link"
        msg.height = 1
        msg.width = len(points)
        msg.fields = [
            PointField(name="x", offset=0, datatype=PointField.FLOAT32, count=1),
            PointField(name="y", offset=4, datatype=PointField.FLOAT32, count=1),
            PointField(name="z", offset=8, datatype=PointField.FLOAT32, count=1),
        ]
        msg.is_bigendian = False
        msg.point_step = 12
        msg.row_step = msg.point_step * len(points)
        msg.is_dense = True

        buf = bytearray()
        for x, y, z in points:
            buf += struct.pack("fff", x, y, z)
        msg.data = bytes(buf)

        return msg


def main(args=None):
    rclpy.init(args=args)
    node = YoloDetectorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
