"""Shared fixtures for ika_shooting tests."""

import pytest


@pytest.fixture(scope="module")
def rclpy_init():
    """rclpy fixture - sadece ROS spinning gereken testlerde kullanilir."""
    import rclpy
    rclpy.init()
    yield
    rclpy.shutdown()
