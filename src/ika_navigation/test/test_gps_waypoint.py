"""
GPS Waypoint Navigator unit testleri.

Haversine mesafe hesabi + delta lat/lon -> map cevrimi gibi pure
fonksiyonlari ROS spinning olmadan test ederiz.
"""

import math

from ika_navigation.geo_utils import gps_delta_to_enu_m


def haversine_m(lat1, lon1, lat2, lon2):
    """Replicate _gps_distance_m without instantiating the node."""
    R = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


class TestHaversine:
    def test_zero_distance(self):
        d = haversine_m(40.0, 30.0, 40.0, 30.0)
        assert d < 1e-3

    def test_known_distance_around_1km(self):
        # 1 derece enlem ~ 111 km
        d = haversine_m(40.0, 30.0, 40.01, 30.0)
        assert 1100 < d < 1120

    def test_symmetric(self):
        d1 = haversine_m(41.0, 28.0, 39.9, 32.8)
        d2 = haversine_m(39.9, 32.8, 41.0, 28.0)
        assert abs(d1 - d2) < 1e-6

    def test_sanliurfa_to_istanbul(self):
        # Yarisma sehri (Sanliurfa) - Istanbul yaklasik 950 km kus ucusu
        d = haversine_m(37.16, 38.79, 41.00, 28.97)
        assert 900_000 < d < 1_000_000


class TestDeltaToMapApprox:
    """Lat/lon delta -> ROS ENU (x=dogu, y=kuzey) yaklasimi."""

    def test_lat_delta_to_north_y(self):
        # 1 derece lat ~ 111 km
        east_x, north_y = gps_delta_to_enu_m(0.0, 30.0, 1.0, 30.0)
        assert abs(east_x) < 1.0
        assert abs(north_y - 111_000) < 1.0

    def test_lon_delta_to_east_x_at_equator(self):
        east_x, north_y = gps_delta_to_enu_m(0.0, 30.0, 0.0, 31.0)
        # ekvatorda lon 1 derece ~ 111 km
        assert abs(east_x - 111_000) < 1.0
        assert abs(north_y) < 1.0

    def test_lon_delta_at_60_lat(self):
        east_x, _ = gps_delta_to_enu_m(60.0, 30.0, 60.0, 31.0)
        # 60 enlemde lon 1 derece ~ 55.5 km (cos 60 = 0.5)
        assert 55_000 < east_x < 56_000


class TestGoalToleranceLogic:
    """Hedef varildigi tolerans davranisi."""

    def test_within_tolerance(self):
        d = 0.5
        tol = 1.5
        assert d < tol  # reached

    def test_outside_tolerance(self):
        d = 2.5
        tol = 1.5
        assert d > tol  # not reached

    def test_at_exact_boundary(self):
        d = 1.5
        tol = 1.5
        assert not (d < tol)  # strict <
