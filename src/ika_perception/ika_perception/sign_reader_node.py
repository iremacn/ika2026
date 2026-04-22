"""
Tabela Okuma Node'u (Sartname Bazli)

Sartname 6.2: Parkur kenarinda her asamayi belirtmek uzere
  kirmizi daire (dis cap 60cm), Arial Black yazi tipi, numara iceren
  tabelalar bulunacaktir.

Sartname 6.10: Rampa uzerinde 'stop' ifadeli isaretler bulunacaktir.

Yayinlar:
  /sign/command (String) -> "parkur_sign:X" veya "stop"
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

        # TYF sec.3.1 sensor tablosu: on kamera /camera/front/image_raw
        self.declare_parameter("input_topic", "/camera/front/image_raw")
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

        self.get_logger().info("Sign reader started (sartname bazli).")

    def _image_cb(self, msg: Image):
        # Cooldown kontrolu
        elapsed = (self.get_clock().now() - self._last_sign_time).nanoseconds / 1e9
        if elapsed < self._cooldown_sec:
            return

        try:
            frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        except Exception:
            return

        sign_type, sign_value = self._detect_sign(frame)

        if sign_type:
            cmd_msg = String()
            if sign_type == "parkur_sign":
                cmd_msg.data = f"parkur_sign:{sign_value}"
            elif sign_type == "speed_limit":
                cmd_msg.data = f"speed_limit:{sign_value}"
            else:
                cmd_msg.data = "stop"
            self.sign_pub.publish(cmd_msg)
            self._last_sign_time = self.get_clock().now()
            self.get_logger().info(f"Sign detected: {sign_type} = {sign_value}")

    def _detect_sign(self, frame):
        """
        Sartname bazli tabela tespiti:
        1. Kirmizi daire bul (parkur asama tabelasi - sartname 6.2)
        2. Daire icindeki numarayi OCR ile oku
        3. Rampa stop isareti icin "STOP"/"DUR" yazisi ara
        4. Hiz limiti tabelasi (km/h) -> PID max_velocity guncelleme

        TYF Yazilim Taslagi sec 4.3 madde 11:
            "Hizi 2 km/s limitine dusur" -> PID max_velocity konfigurasyonu
        """
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        h, w = frame.shape[:2]

        # --- Kirmizi maske (parkur tabelasi = kirmizi daire) ---
        red_lower1 = np.array([0, 100, 100])
        red_upper1 = np.array([10, 255, 255])
        red_lower2 = np.array([160, 100, 100])
        red_upper2 = np.array([180, 255, 255])
        red_mask = (cv2.inRange(hsv, red_lower1, red_upper1) |
                    cv2.inRange(hsv, red_lower2, red_upper2))

        # Kirmizi alan kontrol
        red_ratio = cv2.countNonZero(red_mask) / (h * w)
        if red_ratio > 0.01:
            sign_roi = self._get_largest_contour_roi(red_mask, frame)
            if sign_roi is not None:
                text = self._ocr_read(sign_roi)
                if text:
                    text_upper = text.upper().strip()
                    # Rampa stop isareti (sartname 6.10)
                    if "DUR" in text_upper or "STOP" in text_upper:
                        return "stop", "DUR"
                    # Hiz tabelasi (km/h, KMH, KM/H formatlari)
                    speed_kmh = self._extract_speed_kmh(text_upper)
                    if speed_kmh is not None:
                        return "speed_limit", str(speed_kmh)
                    # Parkur asama tabelasi - numara oku (sartname 6.2)
                    digits = "".join(c for c in text if c.isdigit())
                    if digits:
                        return "parkur_sign", digits

        return None, None

    @staticmethod
    def _extract_speed_kmh(text_upper: str):
        """Hiz tabelasi yazisindan km/h degerini cikar.

        Ornekler: "20 KM/H", "30KMH", "40 KM", "10"
        Geri donus: int km/h veya None.
        """
        import re
        # km/h kalibi var mi
        m = re.search(r"(\d{1,3})\s*(?:KM\s*/?\s*H|KMH|KM)", text_upper)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                return None
        return None

    def _get_largest_contour_roi(self, mask, frame):
        """Maskeden en buyuk konturu bul ve ROI crop et."""
        contours, _ = cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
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
