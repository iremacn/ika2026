"""Shared fixtures for ika_fsm tests."""

import pytest
import rclpy

from ika_fsm.fsm_node import FSMNode


@pytest.fixture(scope="module")
def rclpy_init():
    """Initialize rclpy once per test module."""
    rclpy.init()
    yield
    rclpy.shutdown()


@pytest.fixture()
def fsm_node(rclpy_init):
    """Create a fresh FSMNode for each test."""
    node = FSMNode()
    yield node
    node.destroy_node()
