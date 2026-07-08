"""
Serit Algilama Node'u (OpenCV)

Pipeline: image_raw → HSV → Threshold → Canny → HoughLinesP → PointCloud2

Serit sinirlarini PointCloud2 olarak yayinlar, Nav2 costmap'te
"sanal duvar" olarak kullanilir. Arac seridin disina cikmaz.

Ciktilar:
  /lane/pointcloud (PointCloud2 - Nav2 costmap layer)
  /lane/debug_image (gorsellestirilmis serit cizgileri)
"""

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, PointCloud2, PointField
from std_msgs.msg import Header
from cv_bridge import CvBridge

import cv2
import numpy as np
import struct


class LaneDetectorNode(Node):
    def __init__(self):
        super().__init__("lane_detector")

        # Parametreler
        # TYF sec.3.1 sensor tablosu: on kamera /camera/front/image_raw
        self.declare_parameter("input_topic", "/camera/front/image_raw")
        self.declare_parameter("publish_debug", True)

        # HSV threshold (beyaz serit cizgileri)
        self.declare_parameter("hsv_lower_h", 0)
        self.declare_parameter("hsv_lower_s", 0)
        self.declare_parameter("hsv_lower_v", 180)
        self.declare_parameter("hsv_upper_h", 180)
        self.declare_parameter("hsv_upper_s", 50)
        self.declare_parameter("hsv_upper_v", 255)

        # Canny
        self.declare_parameter("canny_low", 50)
        self.declare_parameter("canny_high", 150)

        # Hough
        self.declare_parameter("hough_threshold", 50)
        self.declare_parameter("hough_min_length", 50)
        self.declare_parameter("hough_max_gap", 100)

        # ROI (goruntunun alt yarisi)
        self.declare_parameter("roi_top_ratio", 0.5)

        # Costmap virtual wall derinligi
        self.declare_parameter("wall_depth_m", 3.0)

        input_topic = self.get_parameter("input_topic").value
        self.publish_debug = self.get_parameter("publish_debug").value

        self.bridge = CvBridge()

        # P0-3: Kamera BEST_EFFORT yayinlanir; sensor_data profili zorunlu.
        self.create_subscription(
            Image, input_topic, self._image_cb, qos_profile_sensor_data
        )
        self.cloud_pub = self.create_publisher(PointCloud2, "/lane/pointcloud", 5)
        self.debug_pub = self.create_publisher(Image, "/lane/debug_image", 5)

        self.get_logger().info("Lane detector started.")

    def _image_cb(self, msg: Image):
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        except Exception as e:
            self.get_logger().error(f"Image conversion: {e}")
            return

        h, w = frame.shape[:2]
        roi_top = int(h * self.get_parameter("roi_top_ratio").value)
        roi = frame[roi_top:, :]

        # HSV filtreleme
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        lower = np.array([
            self.get_parameter("hsv_lower_h").value,
            self.get_parameter("hsv_lower_s").value,
            self.get_parameter("hsv_lower_v").value,
        ])
        upper = np.array([
            self.get_parameter("hsv_upper_h").value,
            self.get_parameter("hsv_upper_s").value,
            self.get_parameter("hsv_upper_v").value,
        ])
        mask = cv2.inRange(hsv, lower, upper)

        # Canny edge
        edges = cv2.Canny(
            mask,
            self.get_parameter("canny_low").value,
            self.get_parameter("canny_high").value,
        )

        # Hough lines
        lines = cv2.HoughLinesP(
            edges,
            rho=1,
            theta=np.pi / 180,
            threshold=self.get_parameter("hough_threshold").value,
            minLineLength=self.get_parameter("hough_min_length").value,
            maxLineGap=self.get_parameter("hough_max_gap").value,
        )

        wall_points = []
        wall_depth = self.get_parameter("wall_depth_m").value

        if lines is not None:
            # OpenCV surumune gore cikti (N,1,4) ya da (N,4) gelir; tek
            # bicime indirge. Eski kod `line[0]` unpack'liyordu — (N,4)
            # donen surumlerde scalar gelir ve TypeError ile node cokerdi
            # (CI run 28969296873'te test yakaladi).
            lines = lines.reshape(-1, 4)
            for x1, y1, x2, y2 in lines:
                # Cizgi noktalarini 3D'ye donustur (sanal duvar)
                for px, py in [(x1, y1), (x2, y2)]:
                    # Normalize piksel -> kamera frame'de x offset
                    norm_x = (px - w / 2.0) / w
                    # Derinlik: ROI'deki y pozisyonuna gore
                    depth = wall_depth * (1.0 - py / (h - roi_top + 1))
                    depth = max(0.5, min(depth, wall_depth))
                    wall_points.append((depth, -norm_x * depth, 0.0))

            # Debug goruntu
            if self.publish_debug:
                debug = roi.copy()
                for x1, y1, x2, y2 in lines:
                    cv2.line(debug, (x1, y1), (x2, y2), (0, 255, 0), 2)
                debug_msg = self.bridge.cv2_to_imgmsg(debug, "bgr8")
                debug_msg.header = msg.header
                self.debug_pub.publish(debug_msg)

        # PointCloud2 yayinla
        if wall_points:
            cloud = self._make_cloud(wall_points, msg.header)
            self.cloud_pub.publish(cloud)

    def _make_cloud(self, points, header):
        msg = PointCloud2()
        msg.header = Header()
        msg.header.stamp = header.stamp
        # URDF frame adi: camera_front_link (yolo_detector_node ile ayni gerekce).
        msg.header.frame_id = "camera_front_link"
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
    node = LaneDetectorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
