"""
Unit tests for ika_sensor.sensor_health_node - Sensor Health Monitor.

Tests frequency calculation, OK/WARN/ERROR status transitions,
and diagnostic message format.

Run with:
    colcon test --packages-select ika_sensor
    # or directly:
    python -m pytest src/ika_sensor/test/test_sensor_health.py -v
"""

import time
from unittest.mock import MagicMock

from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus


# ------------------------------------------------------------------ #
# Frequency calculation
# ------------------------------------------------------------------ #
class TestFrequencyCalculation:
    """_check_health computes Hz from message counts."""

    def test_frequency_matches_count(self, health_node):
        """If 10 messages arrive in 1s interval, Hz should be 10."""
        health_node.sensors["imu"]["count"] = 100
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub

        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        # Find IMU status
        imu_status = None
        for s in diag_msg.status:
            if s.hardware_id == "imu":
                imu_status = s
                break

        assert imu_status is not None
        freq_kv = [kv for kv in imu_status.values if kv.key == "frequency_hz"][0]
        assert freq_kv.value == "100.0"

    def test_count_resets_after_check(self, health_node):
        """Message count should reset to 0 after each check cycle."""
        health_node.sensors["lidar"]["count"] = 50
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub

        health_node._check_health()
        assert health_node.sensors["lidar"]["count"] == 0

    def test_zero_count_gives_zero_hz(self, health_node):
        """No messages -> 0 Hz."""
        for name in health_node.sensors:
            health_node.sensors[name]["count"] = 0
            health_node.sensors[name]["last_time"] = None

        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        for s in diag_msg.status:
            if s.hardware_id in health_node.sensors:
                freq_kv = [kv for kv in s.values if kv.key == "frequency_hz"][0]
                assert freq_kv.value == "0.0"


# ------------------------------------------------------------------ #
# OK / WARN / ERROR status transitions
# ------------------------------------------------------------------ #
class TestStatusTransitions:
    """Status levels change based on frequency and last_time."""

    def test_ok_when_above_min_hz(self, health_node):
        """Frequency >= min_hz -> OK."""
        # lidar: expected=10, min=5
        health_node.sensors["lidar"]["count"] = 10
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub

        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        lidar_status = [s for s in diag_msg.status if s.hardware_id == "lidar"][0]
        assert lidar_status.level == DiagnosticStatus.OK

    def test_warn_when_below_min_but_recent(self, health_node):
        """Frequency < min_hz but data received recently -> WARN."""
        # camera: min_hz=10, set count=5 (5 Hz < 10 Hz)
        health_node.sensors["camera"]["count"] = 5
        health_node.sensors["camera"]["last_time"] = time.monotonic()  # recent
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub

        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        cam_status = [s for s in diag_msg.status if s.hardware_id == "camera"][0]
        assert cam_status.level == DiagnosticStatus.WARN

    def test_error_when_no_data_at_all(self, health_node):
        """No data received, last_time=None -> ERROR."""
        health_node.sensors["gps"]["count"] = 0
        health_node.sensors["gps"]["last_time"] = None
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub

        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        gps_status = [s for s in diag_msg.status if s.hardware_id == "gps"][0]
        assert gps_status.level == DiagnosticStatus.ERROR

    def test_error_when_data_stale(self, health_node):
        """last_time older than 5 seconds and below min_hz -> ERROR."""
        health_node.sensors["odom"]["count"] = 0
        health_node.sensors["odom"]["last_time"] = time.monotonic() - 10.0  # 10s ago
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub

        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        odom_status = [s for s in diag_msg.status if s.hardware_id == "odom"][0]
        assert odom_status.level == DiagnosticStatus.ERROR

    def test_ok_flag_set_on_ok(self, health_node):
        health_node.sensors["lidar"]["count"] = 10
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()
        assert health_node.sensors["lidar"]["ok"] is True

    def test_ok_flag_false_on_error(self, health_node):
        health_node.sensors["gps"]["count"] = 0
        health_node.sensors["gps"]["last_time"] = None
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()
        assert health_node.sensors["gps"]["ok"] is False


# ------------------------------------------------------------------ #
# Diagnostic message format
# ------------------------------------------------------------------ #
class TestDiagnosticFormat:
    """Published DiagnosticArray has the expected structure."""

    def test_message_has_overall_summary(self, health_node):
        """First status entry should be the overall summary."""
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        assert isinstance(diag_msg, DiagnosticArray)
        assert diag_msg.status[0].name == "ika_sensor/overall"

    def test_message_has_all_sensors(self, health_node):
        """DiagnosticArray should include all configured sensors + overall + ekf."""
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        # configured sensors + overall + ekf divergence status
        expected = len(health_node.sensors) + 2
        assert len(diag_msg.status) == expected, (
            f"got {len(diag_msg.status)} (expected {expected}: "
            f"{len(health_node.sensors)} sensors + overall + ekf)"
        )

    def test_sensor_names_are_prefixed(self, health_node):
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        sensor_names = [s.name for s in diag_msg.status if s.name != "ika_sensor/overall"]
        for name in sensor_names:
            assert name.startswith("ika_sensor/")

    def test_each_sensor_has_required_keys(self, health_node):
        """Each sensor status should have frequency_hz, expected_hz, min_hz, topic."""
        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        required_keys = {"frequency_hz", "expected_hz", "min_hz", "topic"}
        for status in diag_msg.status:
            if status.hardware_id in health_node.sensors:
                keys = {kv.key for kv in status.values}
                assert required_keys.issubset(keys), (
                    f"{status.name} missing keys: {required_keys - keys}"
                )

    def test_overall_ok_when_all_sensors_ok(self, health_node):
        """When all sensors report above min_hz, overall should be OK."""
        # Set all sensors above their min_hz
        health_node.sensors["lidar"]["count"] = 10
        health_node.sensors["camera"]["count"] = 30
        health_node.sensors["imu"]["count"] = 100
        health_node.sensors["gps"]["count"] = 10
        health_node.sensors["odom"]["count"] = 50

        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        overall = diag_msg.status[0]
        assert overall.level == DiagnosticStatus.OK
        assert "All sensors operational" in overall.message

    def test_overall_error_when_sensor_down(self, health_node):
        """When a sensor is down, overall should be ERROR with sensor name."""
        for name in health_node.sensors:
            health_node.sensors[name]["count"] = 0
            health_node.sensors[name]["last_time"] = None

        mock_pub = MagicMock()
        health_node.diag_pub.publish = mock_pub
        health_node._check_health()

        diag_msg = mock_pub.call_args[0][0]
        overall = diag_msg.status[0]
        assert overall.level == DiagnosticStatus.ERROR
        # Message format: "Issues: lidar, camera, imu, gps, odom"
        assert "Issues:" in overall.message
        # Tum sensorler dustuyse hepsi mesajda gozukmeli
        for sensor_name in health_node.sensors:
            assert sensor_name in overall.message


# ------------------------------------------------------------------ #
# Sensor callback
# ------------------------------------------------------------------ #
class TestSensorCallback:
    """_sensor_cb correctly updates count and last_time."""

    def test_callback_increments_count(self, health_node):
        initial = health_node.sensors["imu"]["count"]
        health_node._sensor_cb("imu")
        assert health_node.sensors["imu"]["count"] == initial + 1

    def test_callback_updates_last_time(self, health_node):
        health_node.sensors["lidar"]["last_time"] = None
        health_node._sensor_cb("lidar")
        assert health_node.sensors["lidar"]["last_time"] is not None

    def test_multiple_callbacks_increment(self, health_node):
        health_node.sensors["camera"]["count"] = 0
        for _ in range(5):
            health_node._sensor_cb("camera")
        assert health_node.sensors["camera"]["count"] == 5
