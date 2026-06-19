"""Shared fixtures for ika_control tests."""

import pytest
import rclpy

from ika_control.teleop_bridge_node import TeleopBridgeNode
from ika_control.cmd_vel_arbiter_node import CmdVelArbiterNode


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


@pytest.fixture()
def arbiter_node(rclpy_init):
    """Create a fresh CmdVelArbiterNode for each test."""
    node = CmdVelArbiterNode()
    yield node
    node.destroy_node()
