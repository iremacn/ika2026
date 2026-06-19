"""Atis hedefinin kirmizi isaretini OpenCV ile tespit eden saf fonksiyonlar."""

import cv2
import numpy as np


def detect_red_target_center(
    frame: np.ndarray,
    minimum_area_px: float = 100.0,
) -> tuple[int, int] | None:
    """Kirmizi hedef isaretinin merkezini dondur, bulunamazsa ``None``.

    Beyaz A3 zemini tek basina yeterli kabul edilmez. Bu tercih, beyaz duvar
    veya gokyuzu gibi buyuk parlak alanlarda yanlis lazer tetiklenmesini
    engeller. Iki HSV araligi kirmizinin 0/180 derece sarmalini kapsar.
    """
    if frame is None or frame.size == 0:
        return None

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    low_red = cv2.inRange(
        hsv, np.array([0, 80, 50]), np.array([12, 255, 255]))
    high_red = cv2.inRange(
        hsv, np.array([165, 80, 50]), np.array([180, 255, 255]))
    mask = cv2.bitwise_or(low_red, high_red)

    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(
        mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    candidates = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < minimum_area_px:
            continue

        x, y, width, height = cv2.boundingRect(contour)
        aspect_ratio = width / max(height, 1)
        perimeter = cv2.arcLength(contour, True)
        circularity = (
            4.0 * np.pi * area / (perimeter * perimeter)
            if perimeter > 0.0 else 0.0
        )
        if not 0.5 <= aspect_ratio <= 2.0 or circularity < 0.35:
            continue

        moments = cv2.moments(contour)
        if moments["m00"] == 0.0:
            continue
        center = (
            int(moments["m10"] / moments["m00"]),
            int(moments["m01"] / moments["m00"]),
        )
        candidates.append((area * circularity, center))

    if not candidates:
        return None
    return max(candidates, key=lambda candidate: candidate[0])[1]
