#!/usr/bin/env python3
"""gazebo_synth_dataset — moving_obstacle sentetik veri sigortasi (ADR-003).

ADR-003 birincil cozumu LIDAR tracking. Bu script, ileride YOLO 6. sinif
geri donusumu gerekirse Gazebo `sliding_box` modelinden otomatik bbox export
saglar. Hicbir fiziksel mock-up gerekmez.

Kullanim:
    1. Gazebo'yu sliding_obstacle worldu ile baslat:
         ros2 launch ika_bringup gazebo_full_test.launch.py
    2. Bu scripti calistir:
         python3 scripts/gazebo_synth_dataset.py \\
             --output datasets/synth_moving_obstacle \\
             --num-frames 1000 \\
             --camera-topic /camera/front/image_raw \\
             --model-name sliding_box

Cikti:
    datasets/synth_moving_obstacle/
      images/
        frame_0000.jpg
        ...
      labels/
        frame_0000.txt   # YOLO format: <class> <cx> <cy> <w> <h> (normalize)
        ...
      data.yaml          # YOLOv8 dataset config

Pipeline (ozetle):
    Gazebo /gazebo/get_entity_state -> sliding_box 3D pose
    + kamera intrinsics (camera_info topic)
    + base_link -> camera tf
    -> 3D bbox kosesini 2D pixel'e projekte et
    -> bbox normalize -> YOLO label.txt yaz
    -> RGB frame'i jpg olarak kaydet
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass

import numpy as np

try:
    import rclpy
    from cv_bridge import CvBridge
    from gazebo_msgs.srv import GetEntityState
    from rclpy.node import Node
    from sensor_msgs.msg import CameraInfo, Image
    from tf2_ros import Buffer, TransformListener
    HAS_ROS = True
except ImportError:
    HAS_ROS = False

import cv2


@dataclass
class CalibratedCamera:
    K: np.ndarray  # 3x3 intrinsic
    width: int
    height: int


@dataclass
class BoxDimensions:
    length: float = 0.2  # x ekseni (sliding_box/model.sdf'ten)
    width: float = 1.0   # y ekseni
    height: float = 0.5  # z ekseni


class SynthDatasetCollector(Node):
    """Gazebo entity state + kamera + tf -> YOLO bbox."""

    def __init__(self, args: argparse.Namespace) -> None:
        super().__init__("gazebo_synth_dataset")
        self.args = args
        self.bridge = CvBridge()
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        self.camera: CalibratedCamera | None = None
        self.latest_image: np.ndarray | None = None
        self.frame_idx = 0
        self.target_frames = args.num_frames

        self.create_subscription(Image, args.camera_topic, self._on_image, 10)
        info_topic = args.camera_topic.replace("image_raw", "camera_info")
        self.create_subscription(CameraInfo, info_topic, self._on_camera_info, 10)

        self.entity_client = self.create_client(GetEntityState, "/get_entity_state")
        if not self.entity_client.wait_for_service(timeout_sec=5.0):
            self.get_logger().error("Gazebo /get_entity_state servisi yok")
            sys.exit(1)

        self._mkdirs()
        self.timer = self.create_timer(1.0 / args.rate_hz, self._tick)
        self.get_logger().info(
            f"Sentetik dataset toplaniyor: hedef {self.target_frames} frame "
            f"-> {args.output}"
        )

    # ------------------------------------------------------------------
    def _mkdirs(self) -> None:
        os.makedirs(os.path.join(self.args.output, "images"), exist_ok=True)
        os.makedirs(os.path.join(self.args.output, "labels"), exist_ok=True)

    def _on_image(self, msg: Image) -> None:
        self.latest_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")

    def _on_camera_info(self, msg: CameraInfo) -> None:
        if self.camera is None:
            K = np.array(msg.k).reshape(3, 3)
            self.camera = CalibratedCamera(K=K, width=msg.width, height=msg.height)
            self.get_logger().info(
                f"Kamera kalibrasyonu alindi: {msg.width}x{msg.height}"
            )

    # ------------------------------------------------------------------
    def _tick(self) -> None:
        if self.frame_idx >= self.target_frames:
            self.get_logger().info(
                f"Tamamlandi: {self.frame_idx} frame yazildi -> {self.args.output}"
            )
            self._write_yaml()
            rclpy.shutdown()
            return
        if self.camera is None or self.latest_image is None:
            return

        pose = self._get_box_pose()
        if pose is None:
            return

        bbox = self._project_3d_box(pose)
        if bbox is None:
            return

        cx, cy, w, h = bbox
        if w < 0.01 or h < 0.01:
            return

        idx = self.frame_idx
        img_path = os.path.join(self.args.output, "images", f"frame_{idx:04d}.jpg")
        lbl_path = os.path.join(self.args.output, "labels", f"frame_{idx:04d}.txt")

        cv2.imwrite(img_path, self.latest_image)
        with open(lbl_path, "w") as f:
            f.write(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}\n")

        self.frame_idx += 1
        if self.frame_idx % 50 == 0:
            self.get_logger().info(f"  ... {self.frame_idx}/{self.target_frames}")

    # ------------------------------------------------------------------
    def _get_box_pose(self) -> tuple[float, float, float] | None:
        req = GetEntityState.Request()
        req.name = self.args.model_name
        req.reference_frame = self.args.camera_frame
        future = self.entity_client.call_async(req)
        rclpy.spin_until_future_complete(self, future, timeout_sec=0.1)
        if future.result() is None or not future.result().success:
            return None
        p = future.result().state.pose.position
        return (p.x, p.y, p.z)

    def _project_3d_box(
        self, center_cam: tuple[float, float, float]
    ) -> tuple[float, float, float, float] | None:
        """Sliding_box 3D bbox kosesini 2D pixel bbox'a projekte et.

        center_cam: kamera frame'inde kutu merkezi (x ileri, y sol, z yukari).
        Kamera convention: OpenCV (x sag, y asagi, z ileri). Donusum gerekir.
        """
        if self.camera is None:
            return None

        x_ros, y_ros, z_ros = center_cam
        # ROS REP-103 -> OpenCV camera frame
        x_cam, y_cam, z_cam = -y_ros, -z_ros, x_ros
        if z_cam <= 0.1:
            return None

        dims = BoxDimensions()
        half = np.array([dims.length, dims.width, dims.height]) / 2.0
        corners = []
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    cx = x_cam + sx * (-half[1])
                    cy = y_cam + sy * (-half[2])
                    cz = z_cam + sz * half[0]
                    corners.append((cx, cy, cz))

        K = self.camera.K
        pixels = []
        for cx, cy, cz in corners:
            if cz <= 0.1:
                continue
            u = K[0, 0] * cx / cz + K[0, 2]
            v = K[1, 1] * cy / cz + K[1, 2]
            pixels.append((u, v))

        if len(pixels) < 4:
            return None

        u_min = max(0, min(p[0] for p in pixels))
        u_max = min(self.camera.width, max(p[0] for p in pixels))
        v_min = max(0, min(p[1] for p in pixels))
        v_max = min(self.camera.height, max(p[1] for p in pixels))

        if u_max <= u_min or v_max <= v_min:
            return None

        bw = (u_max - u_min) / self.camera.width
        bh = (v_max - v_min) / self.camera.height
        bcx = (u_min + u_max) / 2.0 / self.camera.width
        bcy = (v_min + v_max) / 2.0 / self.camera.height
        return bcx, bcy, bw, bh

    # ------------------------------------------------------------------
    def _write_yaml(self) -> None:
        yaml_path = os.path.join(self.args.output, "data.yaml")
        rel = os.path.relpath(self.args.output, "datasets")
        with open(yaml_path, "w") as f:
            f.write(
                f"path: ./{rel}\n"
                "train: images\n"
                "val: images\n"
                "nc: 1\n"
                "names:\n  0: moving_obstacle\n"
                "# ADR-003 sigortasi: birincil yol LIDAR tracking,\n"
                "# bu dataset gerekirse YOLO 6. sinif geri donusumu icin hazir bekler.\n"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="datasets/synth_moving_obstacle")
    parser.add_argument("--num-frames", type=int, default=1000)
    parser.add_argument("--camera-topic", default="/camera/front/image_raw")
    parser.add_argument("--camera-frame", default="camera_front_optical_frame")
    parser.add_argument("--model-name", default="sliding_box")
    parser.add_argument("--rate-hz", type=float, default=2.0)
    args = parser.parse_args()

    if not HAS_ROS:
        print("HATA: ROS 2 + cv_bridge + gazebo_msgs gerekli.", file=sys.stderr)
        print("       source /opt/ros/humble/setup.bash; pip install opencv-python", file=sys.stderr)
        sys.exit(1)

    rclpy.init()
    node = SynthDatasetCollector(args)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
