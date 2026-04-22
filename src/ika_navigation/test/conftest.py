"""Shared fixtures for ika_navigation tests."""

import pytest


@pytest.fixture(scope="module")
def rclpy_init():
    """rclpy fixture - sadece ROS spinning gereken testlerde kullanilir.

    Pure fonksiyon testleri bu fixture'a ihtiyac duymaz.
    """
    import rclpy
    rclpy.init()
    yield
    rclpy.shutdown()
