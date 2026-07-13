#!/usr/bin/env python3
"""IKA 2026 — GCS tetikli kanıt kaydedici.

Operatör konsolundan (GCS) gelen /gcs/record (Bool) komutuyla AKV zincir
topic'lerini rosbag'e kaydeder. Her kayıt BENZERSIZ zaman-damgalı klasöre
gider (robot.launch.py'deki sabit '-o ika_recording' 'already exists' bug'ının
aksine). Kayıt durumunu /gcs/recording (Bool) ile geri yayınlar (GCS gösterir).

Kayıt sonrası: scripts/export_evidence.py <bag> /media/.../USB ile video+manifest
paketine çevrilip hakeme teslim edilir.

Parametreler:
  ~bag_dir      Kayıt kök klasörü (SSD önerilir)   [~/ika_bags]
  ~topics       Kaydedilecek topic listesi (AKV zinciri)
"""

import os
import signal
import subprocess
import time

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool


AKV_CHAIN = [
    "/camera/front/image_raw", "/camera/aim/image_raw", "/camera/rear/image_raw",
    "/scan", "/detections", "/perception/obstacle_cloud",
    "/cmd_vel/navigation", "/cmd_vel/manual", "/cmd_vel/safety",
    "/cmd_vel", "/motor_cmd", "/motor_feedback",
    "/fsm/state", "/fsm/current_stage", "/shoot/status",
    "/system_status", "/autonomy_enable", "/tf", "/tf_static",
]


class EvidenceRecorder(Node):
    def __init__(self):
        super().__init__("evidence_recorder")
        self.declare_parameter("bag_dir", os.path.expanduser("~/ika_bags"))
        self.declare_parameter("topics", AKV_CHAIN)
        self.bag_dir = str(self.get_parameter("bag_dir").value)
        self.topics = list(self.get_parameter("topics").value)
        os.makedirs(self.bag_dir, exist_ok=True)

        self.proc = None
        self.create_subscription(Bool, "/gcs/record", self._cmd_cb, 10)
        self.status_pub = self.create_publisher(Bool, "/gcs/recording", 10)
        self.create_timer(1.0, self._publish_status)
        self.get_logger().info(
            f"Kanıt kaydedici hazır. Kayıt klasörü: {self.bag_dir} "
            f"({len(self.topics)} topic). /gcs/record ile tetiklenir.")

    def _cmd_cb(self, msg: Bool):
        if msg.data and self.proc is None:
            self._start()
        elif not msg.data and self.proc is not None:
            self._stop()

    def _start(self):
        name = time.strftime("kanit_%Y%m%d_%H%M%S")
        out = os.path.join(self.bag_dir, name)
        cmd = ["ros2", "bag", "record", "-o", out, "--"] + self.topics
        try:
            # yeni process group -> SIGINT ile bag'i TEMIZ kapat
            self.proc = subprocess.Popen(cmd, preexec_fn=os.setsid)
            self.get_logger().info(f"KAYIT BAŞLADI -> {out}")
        except Exception as e:  # noqa: BLE001
            self.get_logger().error(f"Kayıt başlatılamadı: {e}")
            self.proc = None

    def _stop(self):
        if self.proc is None:
            return
        try:
            os.killpg(os.getpgid(self.proc.pid), signal.SIGINT)  # temiz kapanış
            self.proc.wait(timeout=10)
        except Exception as e:  # noqa: BLE001
            self.get_logger().warn(f"Kayıt durdurma uyarısı: {e}")
        self.get_logger().info("KAYIT DURDU")
        self.proc = None

    def _publish_status(self):
        recording = self.proc is not None and self.proc.poll() is None
        if self.proc is not None and not recording:
            self.proc = None  # süreç kendiliğinden bittiyse temizle
        self.status_pub.publish(Bool(data=recording))

    def destroy_node(self):
        self._stop()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = EvidenceRecorder()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
