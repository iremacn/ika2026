"""
Unit tests for ika_control.teleop_bridge_node - Teleop Bridge.

Tests differential kinematics, speed clamping, and watchdog timeout.

Run with:
    colcon test --packages-select ika_control
    # or directly:
    python -m pytest src/ika_control/test/test_teleop_bridge.py -v
"""

from unittest.mock import MagicMock

from geometry_msgs.msg import Twist


# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #
def make_twist(linear_x=0.0, angular_z=0.0):
    """Create a Twist message with given linear.x and angular.z."""
    msg = Twist()
    msg.linear.x = linear_x
    msg.angular.z = angular_z
    return msg


def capture_motor_cmd(bridge_node):
    """Replace motor_pub.publish with a mock and return the mock."""
    mock = MagicMock()
    bridge_node.motor_pub.publish = mock
    return mock


# ------------------------------------------------------------------ #
# Differential kinematics
# ------------------------------------------------------------------ #
class TestDifferentialKinematics:
    """Verify differential drive motor speed calculations."""

    def test_linear_only_both_wheels_same(self, bridge_node):
        """Pure forward motion: both wheels should have equal speed."""
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=1.0, angular_z=0.0))
        mock.assert_called_once()
        data = mock.call_args[0][0].data
        assert abs(data[0] - data[1]) < 1e-6, "Left and right should be equal"
        assert abs(data[0] - 1.0) < 1e-6

    def test_angular_only_wheels_opposite(self, bridge_node):
        """Pure rotation: wheels should be equal magnitude, opposite sign."""
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=0.0, angular_z=1.0))
        mock.assert_called_once()
        data = mock.call_args[0][0].data
        v_left = data[0]
        v_right = data[1]
        # v_left = 0 - (1.0 * 0.993 / 2) = -0.4965
        # v_right = 0 + (1.0 * 0.993 / 2) = +0.4965
        assert v_left < 0
        assert v_right > 0
        assert abs(abs(v_left) - abs(v_right)) < 1e-6

    def test_combined_linear_and_angular(self, bridge_node):
        """Mixed: right wheel faster than left when turning left (wz > 0)."""
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=1.0, angular_z=1.0))
        data = mock.call_args[0][0].data
        # v_left = 1.0 - 0.4965 = 0.5035
        # v_right = 1.0 + 0.4965 = 1.4965
        assert data[1] > data[0], "Right wheel should be faster for left turn"

    def test_reverse_motion(self, bridge_node):
        """Negative linear.x -> both wheels negative."""
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=-1.0, angular_z=0.0))
        data = mock.call_args[0][0].data
        assert data[0] < 0
        assert data[1] < 0
        assert abs(data[0] - data[1]) < 1e-6

    def test_zero_input_zero_output(self, bridge_node):
        """Zero cmd_vel -> zero motor output."""
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=0.0, angular_z=0.0))
        data = mock.call_args[0][0].data
        assert abs(data[0]) < 1e-6
        assert abs(data[1]) < 1e-6

    def test_kinematic_formula(self, bridge_node):
        """Verify exact kinematic formula: v_l = vx - wz*L/2, v_r = vx + wz*L/2."""
        mock = capture_motor_cmd(bridge_node)
        vx, wz = 2.0, 1.5
        bridge_node._cmd_vel_cb(make_twist(linear_x=vx, angular_z=wz))
        data = mock.call_args[0][0].data
        L = bridge_node.wheel_sep
        # Note: angular speed is clamped to max_ang (2.0)
        wz_clamped = max(-bridge_node.max_ang, min(bridge_node.max_ang, wz))
        expected_left = vx - (wz_clamped * L / 2.0)
        expected_right = vx + (wz_clamped * L / 2.0)
        assert abs(data[0] - expected_left) < 1e-6
        assert abs(data[1] - expected_right) < 1e-6


# ------------------------------------------------------------------ #
# Speed clamping
# ------------------------------------------------------------------ #
class TestSpeedClamping:
    """Velocity inputs are clamped to max limits."""

    def test_linear_clamped_positive(self, bridge_node):
        """Exceeding max_linear_speed is clamped."""
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=100.0, angular_z=0.0))
        data = mock.call_args[0][0].data
        max_lin = bridge_node.max_lin  # 3.0
        assert abs(data[0] - max_lin) < 1e-6
        assert abs(data[1] - max_lin) < 1e-6

    def test_linear_clamped_negative(self, bridge_node):
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=-100.0, angular_z=0.0))
        data = mock.call_args[0][0].data
        assert abs(data[0] - (-bridge_node.max_lin)) < 1e-6

    def test_angular_clamped_positive(self, bridge_node):
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=0.0, angular_z=100.0))
        data = mock.call_args[0][0].data
        L = bridge_node.wheel_sep
        max_ang = bridge_node.max_ang  # 2.0
        expected_left = -(max_ang * L / 2.0)
        expected_right = (max_ang * L / 2.0)
        assert abs(data[0] - expected_left) < 1e-6
        assert abs(data[1] - expected_right) < 1e-6

    def test_angular_clamped_negative(self, bridge_node):
        mock = capture_motor_cmd(bridge_node)
        bridge_node._cmd_vel_cb(make_twist(linear_x=0.0, angular_z=-100.0))
        data = mock.call_args[0][0].data
        L = bridge_node.wheel_sep
        max_ang = bridge_node.max_ang
        expected_left = (max_ang * L / 2.0)
        expected_right = -(max_ang * L / 2.0)
        assert abs(data[0] - expected_left) < 1e-6
        assert abs(data[1] - expected_right) < 1e-6


# ------------------------------------------------------------------ #
# Watchdog timeout
# ------------------------------------------------------------------ #
class TestWatchdog:
    """Watchdog timeout STOPS publishing (audit_2026-05-16.md P0 fix).

    Onceden timeout'ta [0,0] yayinlaniyordu — bu Teensy donanim watchdog'unu
    maskeliyordu. Yeni davranis: yayini kes, Teensy 200ms watchdog devreye
    girip set_brake(true) yapsin.
    """

    def test_watchdog_stops_publishing_after_timeout(self, bridge_node):
        """Elapsed > cmd_timeout -> motor_pub.publish CAGRILMAMALI."""
        mock = capture_motor_cmd(bridge_node)

        from rclpy.duration import Duration
        bridge_node.last_cmd_time = (
            bridge_node.get_clock().now() - Duration(seconds=10.0)
        )

        bridge_node._watchdog_check()
        mock.assert_not_called()
        assert bridge_node.timeout_warned is True

    def test_watchdog_does_not_fire_if_recent_cmd(self, bridge_node):
        """Recent cmd_vel -> watchdog should NOT publish anything."""
        mock = capture_motor_cmd(bridge_node)
        bridge_node.last_cmd_time = bridge_node.get_clock().now()
        bridge_node._watchdog_check()
        mock.assert_not_called()
        assert bridge_node.timeout_warned is False

    def test_watchdog_warn_resets_when_cmd_returns(self, bridge_node):
        """Timeout sonrasi /cmd_vel donerse warn flag temizlenir."""
        from rclpy.duration import Duration
        bridge_node.last_cmd_time = (
            bridge_node.get_clock().now() - Duration(seconds=10.0)
        )
        bridge_node._watchdog_check()
        assert bridge_node.timeout_warned is True

        # /cmd_vel geri gelirse callback flag'i resetlemeli
        bridge_node._cmd_vel_cb(make_twist(linear_x=0.5, angular_z=0.0))
        assert bridge_node.timeout_warned is False


# ------------------------------------------------------------------ #
# Node parameters
# ------------------------------------------------------------------ #
class TestBridgeParameters:
    """Default parameters are set correctly."""

    def test_wheel_separation(self, bridge_node):
        assert abs(bridge_node.wheel_sep - 0.993) < 1e-6

    def test_wheel_radius(self, bridge_node):
        assert abs(bridge_node.wheel_rad - 0.15) < 1e-6

    def test_max_linear(self, bridge_node):
        assert abs(bridge_node.max_lin - 3.0) < 1e-6

    def test_max_angular(self, bridge_node):
        assert abs(bridge_node.max_ang - 2.0) < 1e-6

    def test_cmd_timeout(self, bridge_node):
        assert abs(bridge_node.cmd_timeout - 0.5) < 1e-6
