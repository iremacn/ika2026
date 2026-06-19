import csv
import os
from typing import Optional

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data

from geometry_msgs.msg import Twist
from sensor_msgs.msg import Image

from cv_bridge import CvBridge
import cv2


class ImageCaptureNode(Node):
    def __init__(self):
        super().__init__("image_capture")

        self.declare_parameter("output_dir", "")
        self.declare_parameter("max_images", 2000)
        self.declare_parameter("image_topic", "/camera/front/image_raw")

        output_dir = (
            self.get_parameter("output_dir").get_parameter_value().string_value
        )

        if not output_dir:
            # Default to this workspace path (as in the prompt)
            output_dir = os.path.expanduser("~/Desktop/ika2026/datasets")

        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        self.max_images = (
            self.get_parameter("max_images").get_parameter_value().integer_value
        )

        image_topic = (
            self.get_parameter("image_topic").get_parameter_value().string_value
        )

        self.bridge = CvBridge()
        self.image_count = 0
        self.last_steering: Optional[float] = 0.0
        self._first_image_received = False

        self.image_sub = self.create_subscription(
            Image, image_topic, self.image_callback, qos_profile_sensor_data
        )
        # Uyarı: belirli süre boyunca hiç görüntü gelmezse topic yanlış olabilir
        self._warn_timer = self.create_timer(10.0, self._warn_if_no_images)
        self.cmd_sub = self.create_subscription(
            Twist, "/cmd_vel", self.cmd_callback, 10
        )

        self.labels_path = os.path.join(self.output_dir, "labels.csv")
        self.labels_file = open(self.labels_path, mode="w", newline="")
        self.csv_writer = csv.writer(self.labels_file)
        self.csv_writer.writerow(["filename", "steering"])

        self.get_logger().info(
            f"Saving images to {self.output_dir}, up to {self.max_images} frames "
            f"(subscribed to '{image_topic}')."
        )

    def _warn_if_no_images(self):
        if self._first_image_received or self.image_count >= self.max_images:
            self._warn_timer.cancel()
            return
        image_topic = (
            self.get_parameter("image_topic").get_parameter_value().string_value
        )
        self.get_logger().warn(
            f"No images received yet on '{image_topic}'. "
            "Check with: ros2 topic list | grep image"
        )
        self._warn_timer.cancel()

    def cmd_callback(self, msg: Twist):
        # Use angular.z as steering signal
        self.last_steering = msg.angular.z

    def image_callback(self, msg: Image):
        self._first_image_received = True
        if self.image_count >= self.max_images:
            # Already reached limit; ensure shutdown is triggered once
            return

        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception as e:
            self.get_logger().error(f"Failed to convert image: {e}")
            return

        filename = f"frame_{self.image_count:04d}.jpg"
        filepath = os.path.join(self.output_dir, filename)

        if not cv2.imwrite(filepath, cv_image):
            self.get_logger().error(f"Image write failed: {filepath}")
            return

        steering = self.last_steering if self.last_steering is not None else 0.0
        self.csv_writer.writerow([filename, steering])
        self.labels_file.flush()

        self.image_count += 1

        if self.image_count >= self.max_images:
            self.get_logger().info(
                f"Captured {self.image_count} images. Shutting down."
            )
            self.shutdown()

    def shutdown(self):
        self.labels_file.close()
        # Allow some time for final logs then shutdown
        rclpy.shutdown()

    @staticmethod
    def main():
        rclpy.init()
        node = ImageCaptureNode()
        try:
            rclpy.spin(node)
        finally:
            if not node.labels_file.closed:
                node.labels_file.close()
            node.destroy_node()


def main():
    ImageCaptureNode.main()
