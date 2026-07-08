"""
Tabela Yorumlayici Node'u

YOLO detection'larini FSM komutlarina cevirir. OCR yok — Hikmet'in egittigi
17 sinifli ensemble (sign_01..sign_11, sign_11_end, sign_stop) etap numarasini
ve bitis tabelasini dogrudan saglar.

Sartname §6.2: Her etap icin "giris" tabelasi (duz numara) + "bitis" tabelasi
(uzeri kirmizi cizgili) — Sekil 1'de teyit. Etap 11 bitisi = yaris sonu.
Sartname §6.10: Rampa stop tabelasi.

Subscriber:
  /detections (vision_msgs/Detection2DArray) — yolo_detector_node ciktisi

Yayin:
  /sign/command (String):
    "parkur_sign:N"      N = 1..11 (etap girisi)
    "parkur_sign:11_end" (etap 11 bitisi = yaris sonu; FSM eski
                          "parkur_sign:end" degerini de kabul eder)
    "stop"               (rampa stop)
"""

import re

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

try:
    from vision_msgs.msg import Detection2DArray
    _HAS_VISION_MSGS = True
except ImportError:
    _HAS_VISION_MSGS = False


SIGN_RE = re.compile(r"^sign_(\d{2})$")


class SignReaderNode(Node):
    def __init__(self):
        super().__init__("sign_reader")

        self.declare_parameter("detections_topic", "/detections")
        self.declare_parameter("confidence_threshold", 0.6)
        self.declare_parameter("cooldown_sec", 3.0)

        det_topic = self.get_parameter("detections_topic").value
        self.conf_thresh = self.get_parameter("confidence_threshold").value
        self.cooldown_sec = self.get_parameter("cooldown_sec").value

        self.sign_pub = self.create_publisher(String, "/sign/command", 10)

        if not _HAS_VISION_MSGS:
            self.get_logger().error(
                "vision_msgs yok — sign_reader devre disi. "
                "Kurulum: sudo apt install ros-humble-vision-msgs"
            )
            return

        self.create_subscription(
            Detection2DArray, det_topic, self._det_cb, 10
        )

        self._last_sign_time = self.get_clock().now()
        self._last_sign_cmd = ""

        self.get_logger().info(
            f"Sign reader (YOLO-based) baslatildi. Topic: {det_topic} "
            f"conf>={self.conf_thresh} cooldown={self.cooldown_sec}s"
        )

    def _det_cb(self, msg):
        elapsed = (self.get_clock().now() - self._last_sign_time).nanoseconds / 1e9
        if elapsed < self.cooldown_sec:
            return

        # En yuksek confidence'a sahip ilgili sign tespiti
        best_cmd = None
        best_score = 0.0
        for det in msg.detections:
            if not det.results:
                continue
            hyp = det.results[0].hypothesis
            score = float(hyp.score)
            if score < self.conf_thresh:
                continue
            cmd = self._class_to_command(hyp.class_id)
            if cmd and score > best_score:
                best_cmd = cmd
                best_score = score

        if best_cmd is None:
            return

        out = String()
        out.data = best_cmd
        self.sign_pub.publish(out)
        self._last_sign_time = self.get_clock().now()
        self._last_sign_cmd = best_cmd
        self.get_logger().info(
            f"Sign yayinlandi: {best_cmd} (score={best_score:.2f})"
        )

    @staticmethod
    def _class_to_command(class_id: str):
        """YOLO sinif adini /sign/command formatina cevir."""
        if class_id == "sign_stop":
            return "stop"
        if class_id == "sign_11_end":
            return "parkur_sign:11_end"
        m = SIGN_RE.match(class_id)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 11:
                return f"parkur_sign:{n}"
        return None


def main(args=None):
    rclpy.init(args=args)
    node = SignReaderNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
