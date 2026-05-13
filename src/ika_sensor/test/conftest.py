"""Shared fixtures for ika_sensor tests."""

import pytest
import rclpy

from ika_sensor.sensor_health_node import SensorHealthNode


@pytest.fixture(scope="module")
def rclpy_init():
    """Initialize rclpy once per test module."""
    rclpy.init()
    yield
    rclpy.shutdown()


@pytest.fixture()
def health_node(rclpy_init):
    """Create a fresh SensorHealthNode for each test."""
    node = SensorHealthNode()
    yield node
    node.destroy_node()
