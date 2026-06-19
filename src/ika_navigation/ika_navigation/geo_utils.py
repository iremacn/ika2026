"""Cografi koordinatlari ROS ENU (East-North-Up) eksenlerine donusturur."""

import math


def gps_delta_to_enu_m(
    current_latitude: float,
    current_longitude: float,
    target_latitude: float,
    target_longitude: float,
) -> tuple[float, float]:
    """Kucuk GPS farkini yaklasik ``(east_x, north_y)`` metresine cevir.

    Bu duzlem yaklasimi yalniz parkur gibi kisa mesafeler icindir. Uzun
    mesafelerde UTM veya GeographicLib kullanilmalidir.
    """
    latitude_delta = target_latitude - current_latitude
    longitude_delta = target_longitude - current_longitude
    north_y = latitude_delta * 111_000.0
    east_x = (
        longitude_delta
        * 111_000.0
        * math.cos(math.radians(current_latitude))
    )
    return east_x, north_y
