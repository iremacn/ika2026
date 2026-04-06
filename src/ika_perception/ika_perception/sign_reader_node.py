"""
Tabela OCR Okuma Node'u

YOLOv8'in tespit ettigi tabela bolgesini crop edip icerigini okur:
  - DUR tabelasi → "stop" komutu
  - Hiz tabelasi → hiz degeri (ornegin "20")
  - Yon tabelasi → "sol" veya "sag"

Yayinlar:
  /sign/command (ika_msgs/SignDetection)

Yaklasim: EasyOCR + template matching hybrid.
Jetson'da hafif olmasi icin basit CNN classifier da eklenebilir.
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import String
from cv_bridge import CvBridge

import cv2
import numpy as np

# OCR lazy import
_ocr_reader = None


def _get_ocr():
    global _ocr_reader
    if _ocr_reader is None:
        try:
            import easyocr
            _ocr_reader = easyocr.Reader(["tr", "en"], gpu=True)
        except ImportError:
            # Fallback: Tesseract
            _ocr_reader = "tesseract"
    return _ocr_reader


class SignReaderNode(Node):
    def __init__(self):
        super().__init__("sign_reader")

        self.declare_parameter("input_topic", "/camera/image_raw")
        self.declare_parameter("confidence_threshold", 0.6)

        input_topic = self.get_parameter("input_topic").value
        self.conf_thresh = self.get_parameter("confidence_threshold").value

        self.bridge = CvBridge()

        self.create_subscription(Image, input_topic, self._image_cb, 5)

        # Komut publisher (FSM dinler)
        self.sign_pub = self.create_publisher(String, "/sign/command", 10)

        # Throttle: ayni tabelayi surekli okumamak icin
        self._last_sign_time = self.get_clock().now()
        self._cooldown_sec = 3.0

        self.get_logger().info("Sign reader started.")

    def _image_cb(self, msg: Image):
        # Cooldown kontrolu
        elapsed = (self.get_clock().now() - self._last_sign_time).nanoseconds / 1e9
        if elapsed < self._cooldown_sec:
            return

        try:
            frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        except Exception:
            return

        # Kirmizi renk tespiti (DUR tabelasi genellikle kirmizi)
        sign_type, sign_value = self._detect_sign(frame)

        if sign_type:
            cmd_msg = String()
            cmd_msg.data = f"{sign_type}:{sign_value}"
            self.sign_pub.publish(cmd_msg)
            self._last_sign_time = self.get_clock().now()
            self.get_logger().info(f"Sign detected: {sign_type} = {sign_value}")

    def _detect_sign(self, frame):
        """
        Basit tabela tespiti:
        1. Kirmizi alan bul (DUR/hiz tabelasi)
        2. Mavi alan bul (yon tabelasi)
        3. Tespit edilen bolgede OCR calistir
        """
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        h, w = frame.shape[:2]

        # --- Kirmizi maske (DUR / hiz limiti) ---
        red_lower1 = np.array([0, 100, 100])
        red_upper1 = np.array([10, 255, 255])
        red_lower2 = np.array([160, 100, 100])
        red_upper2 = np.array([180, 255, 255])
        red_mask = cv2.inRange(hsv, red_lower1, red_upper1) | \
                   cv2.inRange(hsv, red_lower2, red_upper2)

        # --- Mavi maske (yon tabelasi) ---
        blue_lower = np.array([100, 100, 100])
        blue_upper = np.array([130, 255, 255])
        blue_mask = cv2.inRange(hsv, blue_lower, blue_upper)

        # Kirmizi tabela kontrol
        red_ratio = cv2.countNonZero(red_mask) / (h * w)
        if red_ratio > 0.01:  # goruntunun %1'i kirmiziysa
            sign_roi = self._get_largest_contour_roi(red_mask, frame)
            if sign_roi is not None:
                text = self._ocr_read(sign_roi)
                if text:
                    text_upper = text.upper().strip()
                    if "DUR" in text_upper or "STOP" in text_upper:
                        return "stop", "DUR"
                    # Hiz limiti: rakam ara
                    digits = "".join(c for c in text if c.isdigit())
                    if digits:
                        return "speed_limit", digits

        # Mavi tabela kontrol (yon)
        blue_ratio = cv2.countNonZero(blue_mask) / (h * w)
        if blue_ratio > 0.005:
            sign_roi = self._get_largest_contour_roi(blue_mask, frame)
            if sign_roi is not None:
                direction = self._detect_arrow_direction(sign_roi)
                if direction:
                    return "direction", direction

        return None, None

    def _get_largest_contour_roi(self, mask, frame):
        """Maskeden en buyuk konturu bul ve ROI crop et."""
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                        cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        largest = max(contours, key=cv2.contourArea)
        if cv2.contourArea(largest) < 500:
            return None
        x, y, cw, ch = cv2.boundingRect(largest)
        return frame[y:y + ch, x:x + cw]

    def _ocr_read(self, roi):
        """ROI uzerinde OCR calistir."""
        reader = _get_ocr()
        if reader == "tesseract":
            try:
                import pytesseract
                gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
                return pytesseract.image_to_string(gray, lang="tur").strip()
            except Exception:
                return ""
        else:
            try:
                results = reader.readtext(roi)
                if results:
                    return " ".join([r[1] for r in results])
            except Exception:
                return ""
        return ""

    def _detect_arrow_direction(self, roi):
        """Ok yonunu tespit et (basit moment analizi)."""
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        _, binary = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY_INV)

        h, w = binary.shape
        left_half = cv2.countNonZero(binary[:, :w // 2])
        right_half = cv2.countNonZero(binary[:, w // 2:])

        if left_half > right_half * 1.3:
            return "sol"
        elif right_half > left_half * 1.3:
            return "sag"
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
