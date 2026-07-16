"""
Unit tests for yolo_detector_node koni (cone) geometrisi:
  - _make_disc_offsets : koni taban diski ofset gridi (kalin taban kacinmasi)
  - _ground_project    : bbox alt kenari -> arac-onu (fwd, lat) yer projeksiyonu

Amac: §6.7 koni slalomunda 2B LIDAR koniyi UCTAN (ince kesit) gordugu icin
arac tabana sokulabiliyordu. YOLO tespiti costmap'e TABAN CAPLI disk olarak
basilinca arac koninin tabanina gore kacinir. Bu iki saf-geometri fonksiyonu
o davranisin cekirdegi; ROS/ultralytics olmadan dogrulanir.

Calistirma:
    colcon test --packages-select ika_perception
    # veya:
    python -m pytest src/ika_perception/test/test_yolo_cone_projection.py -v
"""

import importlib.util
import os
import types

import pytest


# yolo_detector_node.py'yi dogrudan dosyadan yukle (paket kurulu olmasa da).
# Modul tepesindeki importlar (cv2, rclpy, sensor_msgs, ...) cozulemezse
# (ROS kaynaklanmamis ortam) test ATLANIR — CI'da ROS + deps mevcut, kosar.
_SRC = os.path.join(
    os.path.dirname(__file__), "..", "ika_perception", "yolo_detector_node.py")


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "yolo_detector_node_undertest", _SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    yd = _load_module()
    _import_err = None
except Exception as e:  # pragma: no cover - ortama bagli
    yd = None
    _import_err = e

pytestmark = pytest.mark.skipif(
    yd is None,
    reason=f"yolo_detector_node import edilemedi (ROS/cv2 yok): {_import_err}")


# Sim kamerasi (ika_car_v2 on kamera) gercekci ic parametreleri.
FX = FY = 293.2
CX, CY = 320.0, 240.0
CAM_H = 0.535
MAX_FWD = 15.0


def _fake_node(cam_fx=FX, cam_fy=FY, cam_cx=CX, cam_cy=CY,
               cam_h=CAM_H, max_fwd=MAX_FWD):
    """_ground_project'in okudugu self alanlarini tasiyan sahte nesne."""
    return types.SimpleNamespace(
        _cam_fx=cam_fx, _cam_fy=cam_fy, _cam_cx=cam_cx, _cam_cy=cam_cy,
        cam_h=cam_h, obstacle_max_fwd=max_fwd)


# ------------------------------------------------------------------ #
# _make_disc_offsets — koni taban diski
# ------------------------------------------------------------------ #
class TestDiscOffsets:
    RADIUS = 0.20
    STEP = 0.05

    def _offs(self):
        return yd.YoloDetectorNode._make_disc_offsets(self.RADIUS, self.STEP)

    def test_center_included(self):
        assert (0.0, 0.0) in self._offs()

    def test_all_within_radius(self):
        r2 = self.RADIUS ** 2 + 1e-9
        assert all(dx * dx + dy * dy <= r2 for dx, dy in self._offs())

    def test_spans_full_base_diameter(self):
        """Disk her iki eksende ~2*yaricap kaplamali (kalin taban ortusmesi)."""
        offs = self._offs()
        dxs = [dx for dx, _ in offs]
        dys = [dy for _, dy in offs]
        # tepe noktalar ~ +-radius (bir step tolerans)
        assert max(dxs) >= self.RADIUS - self.STEP - 1e-9
        assert min(dxs) <= -(self.RADIUS - self.STEP) + 1e-9
        assert max(dys) >= self.RADIUS - self.STEP - 1e-9
        assert min(dys) <= -(self.RADIUS - self.STEP) + 1e-9

    def test_reasonable_point_count(self):
        # radius/step=4 -> disk icindeki latis noktalari ~49
        n = len(self._offs())
        assert 40 <= n <= 60, f"beklenmeyen nokta sayisi: {n}"

    def test_no_duplicate_offsets(self):
        offs = self._offs()
        assert len(offs) == len(set(offs))

    def test_degenerate_zero_radius(self):
        assert yd.YoloDetectorNode._make_disc_offsets(0.0, 0.05) == [(0.0, 0.0)]

    def test_degenerate_zero_step(self):
        assert yd.YoloDetectorNode._make_disc_offsets(0.20, 0.0) == [(0.0, 0.0)]


# ------------------------------------------------------------------ #
# _make_column_levels — koni dikey kolonu (yukseklik-bandi asma)
# ------------------------------------------------------------------ #
class TestColumnLevels:
    def _levels(self, height=0.50, step=0.20):
        return yd.YoloDetectorNode._make_column_levels(height, step)

    def test_starts_above_ground(self):
        # Ilk seviye step kadar yukarida (yer seviyesi z~0'da birakilmaz).
        assert min(self._levels()) >= 0.20 - 1e-9

    def test_within_cone_height(self):
        assert all(z <= 0.50 + 1e-6 for z in self._levels())

    def test_multiple_levels_for_band_coverage(self):
        # 0.5 m boy / 0.2 m adim -> en az 2 seviye (band asma icin >1 sart).
        assert len(self._levels()) >= 2

    def test_at_least_one_level_when_short(self):
        assert len(self._levels(height=0.10, step=0.20)) >= 1

    def test_degenerate_zero_height(self):
        assert len(self._levels(height=0.0, step=0.20)) >= 1


# ------------------------------------------------------------------ #
# _ground_project — yer-duzlemi projeksiyonu
# ------------------------------------------------------------------ #
class TestGroundProject:
    def _project(self, u, v, node=None):
        node = node or _fake_node()
        return yd.YoloDetectorNode._ground_project(node, u, v)

    def test_bottom_center_is_close_and_centered(self):
        # Goruntu altina yakin, merkez sutun -> yakin mesafe, yanal ~0.
        fwd, lat = self._project(CX, 479.0)
        expected_fwd = CAM_H * FY / (479.0 - CY)
        assert fwd == pytest.approx(expected_fwd, rel=1e-6)
        assert lat == pytest.approx(0.0, abs=1e-9)

    def test_horizon_returns_none(self):
        # v == cy (ufuk cizgisi) -> yerde degil -> None
        assert self._project(CX, CY) is None
        # ufuk ustu (v < cy) -> None
        assert self._project(CX, 100.0) is None

    def test_right_object_negative_lat(self):
        # camera_front_link: y SOL pozitif; saga dusen nesne -> lat < 0.
        _, lat = self._project(CX + 100.0, 400.0)
        assert lat < 0.0

    def test_left_object_positive_lat(self):
        _, lat = self._project(CX - 100.0, 400.0)
        assert lat > 0.0

    def test_nearer_object_larger_v(self):
        """Goruntude daha asagi (buyuk v) = araca daha yakin (kucuk fwd)."""
        near = self._project(CX, 460.0)
        far = self._project(CX, 300.0)
        assert near[0] < far[0]

    def test_far_capped_at_max_fwd(self):
        # v cy'nin hemen altinda -> devasa fwd -> obstacle_max_fwd'e kirpilir.
        fwd, _ = self._project(CX, CY + 1.0)
        assert fwd == pytest.approx(MAX_FWD, rel=1e-9)

    def test_no_caminfo_returns_none(self):
        node = _fake_node(cam_fx=None)
        assert self._project(CX, 400.0, node=node) is None
