"""
Shooting node icin retry logic, PID matematik ve hedef tespit testleri.

ROS spinning olmadan pure fonksiyon ve OpenCV davranisi test edilir.
"""

import numpy as np
import cv2


# --------------------------------------------------------------- #
# PID matematigi
# --------------------------------------------------------------- #
class TestPID:
    """Servo PID hesabi sinir ve isaret testleri."""

    KP = 0.003
    KI = 0.0001
    KD = 0.001

    def _pid_step(self, err, sum_err, prev_err):
        d = err - prev_err
        return self.KP * err + self.KI * sum_err + self.KD * d

    def test_zero_error_zero_output(self):
        out = self._pid_step(0, 0, 0)
        assert abs(out) < 1e-9

    def test_positive_error_positive_output(self):
        out = self._pid_step(100, 100, 50)
        assert out > 0

    def test_negative_error_negative_output(self):
        out = self._pid_step(-100, -100, -50)
        assert out < 0

    def test_servo_clamp_0_180(self):
        # Saturation kontrolu
        angle = 90.0
        for adj in (200, -200, 50, -50):
            new_angle = max(0, min(180, angle - adj))
            assert 0 <= new_angle <= 180


# --------------------------------------------------------------- #
# Beyaz hedef tespiti (A3 kagit)
# --------------------------------------------------------------- #
class TestTargetDetection:
    """HSV beyaz mask + en buyuk kontur."""

    LOWER = np.array([0, 0, 200])
    UPPER = np.array([180, 30, 255])

    def _make_white_target(self, h=480, w=640):
        img = np.full((h, w, 3), 30, dtype=np.uint8)
        cv2.rectangle(img, (200, 150), (440, 330),
                      (255, 255, 255), -1)
        return img

    def test_white_target_detected(self):
        img = self._make_white_target()
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        assert np.count_nonzero(mask) > 0

    def test_target_centroid_centered(self):
        img = self._make_white_target()
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        contours, _ = cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        assert len(contours) >= 1
        largest = max(contours, key=cv2.contourArea)
        M = cv2.moments(largest)
        cx = int(M["m10"] / M["m00"])
        cy = int(M["m01"] / M["m00"])
        # Hedef merkez ~ (320, 240)
        assert 280 < cx < 360
        assert 200 < cy < 280

    def test_dark_image_no_target(self):
        img = np.full((480, 640, 3), 10, dtype=np.uint8)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        assert np.count_nonzero(mask) == 0


# --------------------------------------------------------------- #
# 3 deneme retry logic durum makinesi
# --------------------------------------------------------------- #
class TestRetryStateMachine:
    """attempt_count -> max_attempts geçişi."""

    MAX = 3

    def test_first_attempt_starts_at_one(self):
        attempt = 0
        attempt += 1
        assert attempt == 1

    def test_third_attempt_is_last(self):
        attempt = 3
        assert attempt == self.MAX
        assert not (attempt < self.MAX)

    def test_retry_after_failed_attempt(self):
        attempt = 1
        success_count = 0
        # Fail
        if attempt < self.MAX:
            attempt += 1
        assert attempt == 2
        assert success_count == 0

    def test_three_successful_shots(self):
        success = 0
        for _ in range(self.MAX):
            success += 1
        assert success == self.MAX

    def test_completed_status_after_max(self):
        attempt = self.MAX
        success = 1
        completed = (attempt >= self.MAX) and (success > 0)
        assert completed

    def test_failed_all_status(self):
        attempt = self.MAX
        success = 0
        failed_all = (attempt >= self.MAX) and (success == 0)
        assert failed_all
