"""Shared fixtures for ika_perception tests."""

import pytest
import rclpy


@pytest.fixture(scope="module")
def rclpy_init():
    """Initialize rclpy once per test module."""
    rclpy.init()
    yield
    rclpy.shutdown()
