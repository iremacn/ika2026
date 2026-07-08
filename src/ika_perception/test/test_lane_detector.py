"""
Unit tests for ika_perception.lane_detector_node - Lane Detection pipeline.

Tests the pure-OpenCV functions without ROS 2 spinning.
Uses synthetic images built with numpy.

Run with:
    colcon test --packages-select ika_perception
    # or directly:
    python -m pytest src/ika_perception/test/test_lane_detector.py -v
"""

import struct
import numpy as np
import cv2


# ------------------------------------------------------------------ #
# HSV Filtering (white lane lines)
# ------------------------------------------------------------------ #
class TestHSVFiltering:
    """HSV filter correctly isolates white lines."""

    # Default thresholds from lane_detector_node.py
    LOWER = np.array([0, 0, 180])
    UPPER = np.array([180, 50, 255])

    def _make_image_with_white_line(self, h=480, w=640):
        """Create a dark image with a white horizontal line in the middle."""
        img = np.zeros((h, w, 3), dtype=np.uint8)
        # Draw a bright white line (BGR)
        cv2.line(img, (100, h // 2), (w - 100, h // 2), (255, 255, 255), 4)
        return img

    def _make_solid_dark_image(self, h=480, w=640):
        """Create a uniformly dark image (no lines)."""
        return np.full((h, w, 3), 30, dtype=np.uint8)

    def test_white_line_detected_in_mask(self):
        img = self._make_image_with_white_line()
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        # There should be white pixels in the mask where the line is
        assert np.count_nonzero(mask) > 0

    def test_dark_image_has_no_mask_hits(self):
        img = self._make_solid_dark_image()
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        assert np.count_nonzero(mask) == 0

    def test_mask_shape_matches_input(self):
        img = self._make_image_with_white_line(300, 400)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        assert mask.shape == (300, 400)

    def test_colored_line_is_rejected(self):
        """A saturated red line should be filtered out (high S)."""
        img = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.line(img, (100, 240), (540, 240), (0, 0, 255), 4)  # Red BGR
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        # Red has high saturation, so it should be mostly rejected
        assert np.count_nonzero(mask) == 0

    def test_roi_crop_reduces_area(self):
        """ROI cropping (bottom half) should reduce the search area."""
        img = self._make_image_with_white_line(480, 640)
        roi_top = int(480 * 0.5)
        roi = img[roi_top:, :]
        assert roi.shape[0] == 240
        assert roi.shape[1] == 640


# ------------------------------------------------------------------ #
# Canny Edge Detection
# ------------------------------------------------------------------ #
class TestCannyEdge:
    """Canny edge detection produces expected results."""

    def test_canny_detects_edges_on_white_line(self):
        img = np.zeros((200, 200), dtype=np.uint8)
        cv2.line(img, (20, 100), (180, 100), 255, 4)
        edges = cv2.Canny(img, 50, 150)
        assert np.count_nonzero(edges) > 0

    def test_canny_blank_image_has_no_edges(self):
        img = np.zeros((200, 200), dtype=np.uint8)
        edges = cv2.Canny(img, 50, 150)
        assert np.count_nonzero(edges) == 0

    def test_canny_uniform_white_has_no_edges(self):
        img = np.full((200, 200), 255, dtype=np.uint8)
        edges = cv2.Canny(img, 50, 150)
        assert np.count_nonzero(edges) == 0

    def test_canny_output_is_binary(self):
        img = np.zeros((200, 200), dtype=np.uint8)
        cv2.rectangle(img, (50, 50), (150, 150), 255, 2)
        edges = cv2.Canny(img, 50, 150)
        unique = set(np.unique(edges))
        assert unique.issubset({0, 255})


# ------------------------------------------------------------------ #
# HoughLinesP
# ------------------------------------------------------------------ #
class TestHoughLinesP:
    """HoughLinesP returns lines for synthetic edge images."""

    def _make_edge_image_with_line(self):
        """Create an edge image with a clear horizontal line."""
        img = np.zeros((200, 400), dtype=np.uint8)
        cv2.line(img, (10, 100), (390, 100), 255, 2)
        return img

    def test_detects_horizontal_line(self):
        edges = self._make_edge_image_with_line()
        lines = cv2.HoughLinesP(
            edges, rho=1, theta=np.pi / 180,
            threshold=50, minLineLength=50, maxLineGap=100,
        )
        assert lines is not None
        assert len(lines) >= 1

    def test_returns_none_on_empty_image(self):
        edges = np.zeros((200, 400), dtype=np.uint8)
        lines = cv2.HoughLinesP(
            edges, rho=1, theta=np.pi / 180,
            threshold=50, minLineLength=50, maxLineGap=100,
        )
        assert lines is None

    def test_line_shape_is_correct(self):
        edges = self._make_edge_image_with_line()
        lines = cv2.HoughLinesP(
            edges, rho=1, theta=np.pi / 180,
            threshold=50, minLineLength=50, maxLineGap=100,
        )
        # OpenCV surumune gore (N,1,4) veya (N,4) doner; node reshape(-1,4)
        # ile normalize eder. Sozlesme: satir basina 4 deger (x1,y1,x2,y2).
        flat = lines.reshape(-1, 4)
        assert flat.shape[1] == 4
        assert len(flat) >= 1

    def test_detects_vertical_line(self):
        img = np.zeros((400, 200), dtype=np.uint8)
        cv2.line(img, (100, 10), (100, 390), 255, 2)
        lines = cv2.HoughLinesP(
            img, rho=1, theta=np.pi / 180,
            threshold=50, minLineLength=50, maxLineGap=100,
        )
        assert lines is not None


# ------------------------------------------------------------------ #
# PointCloud2 generation
# ------------------------------------------------------------------ #
class TestPointCloud2Generation:
    """Test _make_cloud-style PointCloud2 encoding."""

    def _pack_points(self, points):
        """Replicate the _make_cloud packing logic."""
        buf = bytearray()
        for x, y, z in points:
            buf += struct.pack("fff", x, y, z)
        return bytes(buf)

    def test_single_point_encoding(self):
        data = self._pack_points([(1.0, 2.0, 3.0)])
        assert len(data) == 12  # 3 floats * 4 bytes
        x, y, z = struct.unpack("fff", data)
        assert abs(x - 1.0) < 1e-6
        assert abs(y - 2.0) < 1e-6
        assert abs(z - 3.0) < 1e-6

    def test_multiple_points_encoding(self):
        pts = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]
        data = self._pack_points(pts)
        assert len(data) == 36  # 3 points * 12 bytes
        for i, (ex, ey, ez) in enumerate(pts):
            x, y, z = struct.unpack_from("fff", data, i * 12)
            assert abs(x - ex) < 1e-6
            assert abs(y - ey) < 1e-6
            assert abs(z - ez) < 1e-6

    def test_empty_points_encoding(self):
        data = self._pack_points([])
        assert len(data) == 0

    def test_negative_coordinates(self):
        data = self._pack_points([(-1.5, -2.5, -0.1)])
        x, y, z = struct.unpack("fff", data)
        assert abs(x - (-1.5)) < 1e-6
        assert abs(y - (-2.5)) < 1e-6
        assert abs(z - (-0.1)) < 1e-5


# ------------------------------------------------------------------ #
# Full pipeline integration (no ROS)
# ------------------------------------------------------------------ #
class TestFullPipeline:
    """End-to-end pipeline: synthetic image -> HSV -> Canny -> Hough -> points."""

    LOWER = np.array([0, 0, 180])
    UPPER = np.array([180, 50, 255])

    def test_pipeline_produces_lines_from_white_lane(self):
        """A synthetic image with white lines should produce Hough lines."""
        h, w = 480, 640
        img = np.zeros((h, w, 3), dtype=np.uint8)

        # Draw two lane lines
        cv2.line(img, (200, 100), (200, 470), (255, 255, 255), 4)
        cv2.line(img, (440, 100), (440, 470), (255, 255, 255), 4)

        # ROI: bottom half
        roi_top = int(h * 0.5)
        roi = img[roi_top:, :]

        # HSV filtering
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        assert np.count_nonzero(mask) > 0

        # Canny
        edges = cv2.Canny(mask, 50, 150)
        assert np.count_nonzero(edges) > 0

        # Hough
        lines = cv2.HoughLinesP(
            edges, rho=1, theta=np.pi / 180,
            threshold=50, minLineLength=50, maxLineGap=100,
        )
        assert lines is not None
        assert len(lines) >= 1

    def test_pipeline_produces_no_lines_from_dark_image(self):
        img = np.full((480, 640, 3), 30, dtype=np.uint8)
        roi = img[240:, :]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.LOWER, self.UPPER)
        edges = cv2.Canny(mask, 50, 150)
        lines = cv2.HoughLinesP(
            edges, rho=1, theta=np.pi / 180,
            threshold=50, minLineLength=50, maxLineGap=100,
        )
        assert lines is None
