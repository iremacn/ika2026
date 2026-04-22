"""
YOLOv8 Nesne Algilama Node'u

Kameradan gelen goruntulerde 9 sinif tespit eder (IKA_VeriSeti_Rehber.pdf sec.2):
  cone, stop_sign, speed_sign, direction_sign, target,
  barrier, moving_obstacle, ramp_sign, person

Ciktilar:
  /detections                    (vision_msgs/Detection2DArray)
  /perception/detection_image    (gorsellestirme)
  /perception/obstacle_cloud     (PointCloud2 - Nav2 costmap icin)
  /perception/obstacle_points    (PointCloud2 alias - Algoritma Listesi adlandirmasi)

TensorRT INT8 destegi: model_path .engine dosyasi verilirse otomatik kullanilir.
Hedef: 55-60 FPS Jetson Orin Nano (VeriSeti Rehber sec.7.3 INT8 satiri).
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, PointCloud2, PointField
from std_msgs.msg import Header
from cv_bridge import CvBridge

try:
    from vision_msgs.msg import Detection2DArray, Detection2D, ObjectHypothesisWithPose
    _HAS_VISION_MSGS = True
except ImportError:
    _HAS_VISION_MSGS = False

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


# 9 sinif - IKA_VeriSeti_Rehber.pdf sec.2 SINIF LISTESI tablosuna gore
CLASS_NAMES = [
    "cone",            # 0 - Trafik konisi/duba (Asama 5)
    "stop_sign",       # 1 - Kirmizi DUR tabelasi (Asama 8)
    "speed_sign",      # 2 - Hiz limiti tabelasi (Asama 11)
    "direction_sign",  # 3 - Sag/sol/duz yon isareti (Asama 11)
    "target",          # 4 - A3 beyaz/kirmizi atis hedefi (Asama 9)
    "barrier",         # 5 - Yol kenari bariyer
    "moving_obstacle", # 6 - 1m genislik 20cm/s hareketli engel (Asama 6)
    "ramp_sign",       # 7 - Rampa baslangic isareti (Asama 8)
    "person",          # 8 - Insan (acil durdurma)
]

# Nav2 costmap'e engel olarak eklenmesi gereken siniflar (fiziksel engel olanlar)
# Tabelalar (stop/speed/direction/ramp) FSM tetikleyicidir, costmap'e girmez.
# target atis hedefidir, engel degil.
OBSTACLE_CLASSES = {"cone", "barrier", "moving_obstacle", "person"}


class YoloDetectorNode(Node):
    def __init__(self):
        super().__init__("yolo_detector")

        # Parametreler
        self.declare_parameter("model_path", "models/ika_yolov8n.pt")
        self.declare_parameter("confidence_threshold", 0.5)
        self.declare_parameter("device", "0")  # "0" = GPU, "cpu" = CPU
        # TYF sec.3.1 sensor tablosu: on kamera /camera/front/image_raw
        self.declare_parameter("input_topic", "/camera/front/image_raw")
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
        # Algoritma Listesi adlandirmasi: /detections -> /obstacle_points
        self.cloud_alias_pub = self.create_publisher(
            PointCloud2, "/perception/obstacle_points", 5
        )
        if _HAS_VISION_MSGS:
            self.detections_pub = self.create_publisher(
                Detection2DArray, "/detections", 5
            )
        else:
            self.detections_pub = None
            self.get_logger().warn(
                "vision_msgs yok - /detections Detection2DArray yayin atlanacak. "
                "Kurulum: sudo apt install ros-humble-vision-msgs")

        self.get_logger().info(
            f"YOLOv8 detector: model={self.model_path}, "
            f"conf={self.conf_thresh}, device={self.device}, "
            f"classes={len(CLASS_NAMES)}")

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
        detections_array = Detection2DArray() if self.detections_pub else None
        if detections_array is not None:
            detections_array.header = msg.header

        h, w = cv_image.shape[:2]
        fx = w  # basit pinhole model yaklasimi

        for box in boxes:
            cls_id = int(box.cls[0])
            conf = float(box.conf[0])
            x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()

            if cls_id >= len(CLASS_NAMES):
                continue

            cls_name = CLASS_NAMES[cls_id]

            if detections_array is not None:
                det = Detection2D()
                det.header = msg.header
                det.bbox.center.position.x = float((x1 + x2) / 2.0)
                det.bbox.center.position.y = float((y1 + y2) / 2.0)
                det.bbox.size_x = float(x2 - x1)
                det.bbox.size_y = float(y2 - y1)
                hyp = ObjectHypothesisWithPose()
                hyp.hypothesis.class_id = cls_name
                hyp.hypothesis.score = conf
                det.results.append(hyp)
                detections_array.detections.append(det)

            # Engel siniflarini PointCloud2'ye ekle (Nav2 icin)
            if cls_name in OBSTACLE_CLASSES:
                cx = (x1 + x2) / 2.0
                cy = (y1 + y2) / 2.0
                # Basit derinlik tahmini: bbox genisligi ile ters orantili
                bbox_w = x2 - x1
                depth = max(1.0, self.obstacle_depth * (100.0 / max(bbox_w, 1.0)))
                depth = min(depth, 15.0)

                # Piksel -> 3D nokta (basit pinhole)
                px = (cx - w / 2.0) / fx * depth
                py = (cy - h / 2.0) / fx * depth
                obstacle_points.append((depth, -px, -py))

        if detections_array is not None:
            self.detections_pub.publish(detections_array)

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
            self.cloud_alias_pub.publish(cloud_msg)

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
