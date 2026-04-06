"""Shared fixtures for ika_fsm tests."""

import math
import pytest
import rclpy
from rclpy.clock import ClockType
from rclpy.time import Time

from ika_fsm.fsm_node import FSMNode, State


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
