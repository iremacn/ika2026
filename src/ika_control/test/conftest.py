"""Shared fixtures for ika_control tests."""

import pytest
import rclpy

from ika_control.teleop_bridge_node import TeleopBridgeNode


@pytest.fixture(scope="module")
def rclpy_init():
    """Initialize rclpy once per test module."""
    rclpy.init()
    yield
    rclpy.shutdown()


@pytest.fixture()
def bridge_node(rclpy_init):
    """Create a fresh TeleopBridgeNode for each test."""
    node = TeleopBridgeNode()
    yield node
    node.destroy_node()
