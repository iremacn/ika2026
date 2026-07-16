"""
Unit tests for cone_lidar_marker: LIDAR-konum + YOLO-sinif fuzyonu geometrisi.

Saf yardimcilar (ROS gerekmez) + bearing/en-yakin-grup mantigi. Amac: koni
konumunun LIDAR olcumunden (kalibrasyonsuz, pitch/zemin dayanikli) dogru
cikarildigini ve dusey kolon/diskin costmap band'ini astigini dogrulamak.

Calistirma:
    colcon test --packages-select ika_perception
    python -m pytest src/ika_perception/test/test_cone_lidar_marker.py -v
"""

import importlib.util
import math
import os

import numpy as np
import pytest


_SRC = os.path.join(
    os.path.dirname(__file__), "..", "ika_perception", "cone_lidar_marker_node.py")


def _load():
    spec = importlib.util.spec_from_file_location("cone_lidar_marker_ut", _SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    clm = _load()
    _err = None
except Exception as e:  # pragma: no cover
    clm = None
    _err = e

pytestmark = pytest.mark.skipif(
    clm is None, reason=f"cone_lidar_marker import edilemedi (ROS yok): {_err}")


# ------------------------------------------------------------------ #
# _make_z_levels — dusey kolon (band asma)
# ------------------------------------------------------------------ #
class TestZLevels:
    def test_starts_at_scan_plane(self):
        assert 0.0 in clm._make_z_levels(0.6, 0.2)

    def test_descends_toward_ground(self):
        levels = clm._make_z_levels(0.635, 0.2)   # default lidar yuksekligi
        assert min(levels) <= -0.5   # ~zemin
        assert all(z <= 1e-9 for z in levels)  # tarama duzleminin altinda

    def test_multiple_levels(self):
        assert len(clm._make_z_levels(0.635, 0.2)) >= 3

    def test_degenerate(self):
        assert clm._make_z_levels(0.0, 0.2) == [0.0]
        assert clm._make_z_levels(0.6, 0.0) == [0.0]


# ------------------------------------------------------------------ #
# _make_disc_offsets — taban diski
# ------------------------------------------------------------------ #
class TestDisc:
    def test_within_radius(self):
        r = 0.20
        assert all(dx * dx + dy * dy <= r * r + 1e-9
                   for dx, dy in clm._make_disc_offsets(r, 0.05))

    def test_center_and_count(self):
        offs = clm._make_disc_offsets(0.20, 0.05)
        assert (0.0, 0.0) in offs
        assert 40 <= len(offs) <= 60


# ------------------------------------------------------------------ #
# _wrap_vec — aci sarma (bearing eslesme icin)
# ------------------------------------------------------------------ #
class TestWrap:
    def test_scalar(self):
        # 2.5*pi -> 0.5*pi (sinir-disi net deger; +-pi belirsizliginden kacin).
        assert clm._wrap_vec(2.5 * math.pi) == pytest.approx(
            0.5 * math.pi, abs=1e-6)

    def test_across_pi_boundary(self):
        # +179 deg ile -179 deg arasi fark kucuk olmali (sarma).
        d = clm._wrap_vec(np.radians(179.0) - np.radians(-179.0))
        assert abs(d) == pytest.approx(np.radians(2.0), abs=1e-6)


# ------------------------------------------------------------------ #
# Bearing kapisi + en-yakin-grup: konum LIDAR'dan, sinif YOLO'dan
# ------------------------------------------------------------------ #
class TestFusionGeometry:
    """on_scan cekirdek mantigini saf numpy ile yeniden uretip dogrula.

    Senaryo: 2.0 m ilerideki bir koni + arkasinda 5 m'de duvar, ayni bearing
    penceresinde. En-yakin-grup KONIYI secmeli (duvari degil).
    """

    def _pick(self, r, a, beta, window=0.10, near_group=0.40):
        drel = np.abs(clm._wrap_vec(a - beta))
        in_win = drel <= window
        rw = r[in_win]
        aw = a[in_win]
        rmin = float(rw.min())
        near = rw <= rmin + near_group
        rn, an = rw[near], aw[near]
        cx = float(np.mean(rn * np.cos(an)))
        cy = float(np.mean(rn * np.sin(an)))
        return cx, cy

    def test_cone_in_front_of_wall(self):
        # Koni: 2.0 m, bearing ~0 (birkac isin). Duvar: 5.0 m ayni pencerede.
        cone_a = np.radians([-2.0, 0.0, 2.0])
        cone_r = np.array([2.0, 2.0, 2.0])
        wall_a = np.radians([-4.0, -2.0, 0.0, 2.0, 4.0])
        wall_r = np.array([5.0, 5.0, 5.0, 5.0, 5.0])
        a = np.concatenate([cone_a, wall_a])
        r = np.concatenate([cone_r, wall_r]).astype(np.float32)
        cx, cy = self._pick(r, a, beta=0.0)
        # Konum koniden (2 m), duvardan (5 m) DEGIL.
        assert cx == pytest.approx(2.0, abs=0.05)
        assert abs(cy) < 0.1

    def test_position_from_lidar_not_bearing(self):
        # YOLO bearing'i 3 deg sapsa bile konum LIDAR donuslerinden gelir.
        a = np.radians([-1.0, 0.0, 1.0])
        r = np.array([3.0, 3.0, 3.0], dtype=np.float32)
        cx, cy = self._pick(r, a, beta=np.radians(3.0))  # sapmali bearing
        assert math.hypot(cx, cy) == pytest.approx(3.0, abs=0.05)

    def test_empty_window_excluded(self):
        # Bearing penceresinde hic donus yoksa secim yapilamaz.
        a = np.radians([40.0, 50.0])
        drel = np.abs(clm._wrap_vec(a - 0.0))
        assert not np.any(drel <= 0.10)
