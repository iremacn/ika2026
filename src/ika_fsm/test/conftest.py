"""Shared fixtures for ika_fsm tests."""

from unittest.mock import MagicMock

import pytest
import rclpy

from ika_fsm.fsm_node import FSMNode

# Gercek ROS 2 ortaminda create_publisher gercek Publisher dondurur; bunlarin
# publish'i gercek metottur (.call_args yoktur). Testler publish.call_args ile
# yayinlanan mesaji denetliyor -> publish'i MagicMock ile sariyoruz. (rclpy
# mock'lu Mac ortaminda da, gercek Humble'da da calisir.)
_MOCK_PUBS = (
    "state_pub", "stage_pub", "cmd_pub", "brake_pub", "shoot_pub",
    "speed_limit_pub",
)


@pytest.fixture(scope="module")
def rclpy_init():
    """Initialize rclpy once per test module."""
    rclpy.init()
    yield
    rclpy.shutdown()


@pytest.fixture()
def fsm_node(rclpy_init):
    """Create a fresh FSMNode for each test (publish mock'lu)."""
    node = FSMNode()
    for attr in _MOCK_PUBS:
        pub = getattr(node, attr, None)
        if pub is not None:
            pub.publish = MagicMock()
    yield node
    node.destroy_node()
