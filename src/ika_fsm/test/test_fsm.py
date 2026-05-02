"""
Unit tests for ika_fsm.fsm_node - Ana Durum Makinesi.

Run with:
    colcon test --packages-select ika_fsm
    # or directly:
    python -m pytest src/ika_fsm/test/test_fsm.py -v
"""

import math
import pytest

from std_msgs.msg import String, Bool
from sensor_msgs.msg import Imu
from geometry_msgs.msg import Quaternion

from ika_fsm.fsm_node import State


# ------------------------------------------------------------------ #
# State enum sanity
# ------------------------------------------------------------------ #
class TestStateEnum:
    """State enum has all required states."""

    EXPECTED_STATES = [
        "BASLANGIC_KONTROL",
        "BEKLEME_IDLE",
        "MANUEL_MOD",
        "SERIT_TAKIP",
        "ENGEL_ALGILAMA",
        "TABELA_OKUMA",
        "RAMPA_MODU",
        "ATIS_MODU",
        "HIZLANMA",
        "ACIL_DURDURMA",
    ]

    def test_all_states_present(self):
        names = [s.name for s in State]
        for expected in self.EXPECTED_STATES:
            assert expected in names, f"Missing state: {expected}"

    def test_state_count(self):
        assert len(State) == 10

    def test_states_are_unique(self):
        values = [s.value for s in State]
        assert len(values) == len(set(values))


# ------------------------------------------------------------------ #
# FSMNode initialisation
# ------------------------------------------------------------------ #
class TestFSMInit:
    """FSMNode starts in correct state with correct defaults."""

    def test_initial_state(self, fsm_node):
        assert fsm_node.state == State.BASLANGIC_KONTROL

    def test_initial_sensor_flags(self, fsm_node):
        assert fsm_node.sensors_ok is False
        assert fsm_node.emergency_active is False
        assert fsm_node.obstacle_detected is False
        assert fsm_node.target_detected is False

    def test_initial_shoot_count(self, fsm_node):
        assert fsm_node.shoot_count == 0

    def test_ramp_pitch_threshold_default(self, fsm_node):
        # Default 15 degrees in radians
        expected = math.radians(15.0)
        assert abs(fsm_node.ramp_pitch_thresh - expected) < 1e-6

    def test_shoot_max_attempts_default(self, fsm_node):
        assert fsm_node.shoot_max_attempts == 3


# ------------------------------------------------------------------ #
# BASLANGIC_KONTROL -> BEKLEME_IDLE
# ------------------------------------------------------------------ #
class TestBaslangicKontrol:
    """Startup check transitions to BEKLEME_IDLE when sensors are OK."""

    def test_transitions_to_idle_when_sensors_ok(self, fsm_node):
        assert fsm_node.state == State.BASLANGIC_KONTROL
        fsm_node.sensors_ok = True
        fsm_node._handle_baslangic()
        assert fsm_node.state == State.BEKLEME_IDLE

    def test_stays_in_baslangic_when_sensors_not_ok(self, fsm_node):
        assert fsm_node.state == State.BASLANGIC_KONTROL
        fsm_node.sensors_ok = False
        fsm_node._handle_baslangic()
        assert fsm_node.state == State.BASLANGIC_KONTROL


# ------------------------------------------------------------------ #
# SERIT_TAKIP -> RAMPA_MODU (pitch threshold)
# ------------------------------------------------------------------ #
class TestSeritTakipToRampa:
    """Lane following transitions to ramp mode on high pitch."""

    def test_transitions_to_rampa_on_high_pitch(self, fsm_node):
        fsm_node.state = State.SERIT_TAKIP
        # Set pitch above threshold (15 deg = 0.2618 rad)
        fsm_node.current_pitch = math.radians(20.0)
        fsm_node._handle_serit_takip()
        assert fsm_node.state == State.RAMPA_MODU

    def test_stays_in_serit_takip_on_low_pitch(self, fsm_node):
        fsm_node.state = State.SERIT_TAKIP
        fsm_node.current_pitch = math.radians(5.0)
        fsm_node.sign_command = ""
        fsm_node._handle_serit_takip()
        assert fsm_node.state == State.SERIT_TAKIP

    def test_transitions_to_tabela_on_sign_command(self, fsm_node):
        fsm_node.state = State.SERIT_TAKIP
        fsm_node.current_pitch = 0.0
        fsm_node.sign_command = "stop"
        fsm_node._handle_serit_takip()
        assert fsm_node.state == State.TABELA_OKUMA

    def test_negative_pitch_triggers_rampa(self, fsm_node):
        fsm_node.state = State.SERIT_TAKIP
        fsm_node.current_pitch = math.radians(-20.0)
        fsm_node._handle_serit_takip()
        assert fsm_node.state == State.RAMPA_MODU


# ------------------------------------------------------------------ #
# RAMPA_MODU DUR-KALK sequence
# ------------------------------------------------------------------ #
class TestRampaModu:
    """Ramp mode DUR-KALK sequence."""

    def test_ramp_entry_resets_state(self, fsm_node):
        fsm_node._change_state(State.RAMPA_MODU)
        assert fsm_node.ramp_stopped is False
        assert fsm_node.ramp_stop_start is None

    def test_ramp_returns_to_serit_when_pitch_normalizes(self, fsm_node):
        fsm_node._change_state(State.RAMPA_MODU)
        # Pitch below half-threshold -> return to lane following
        fsm_node.current_pitch = math.radians(3.0)
        fsm_node._handle_rampa()
        assert fsm_node.state == State.SERIT_TAKIP

    def test_ramp_stays_while_pitch_high(self, fsm_node):
        fsm_node._change_state(State.RAMPA_MODU)
        fsm_node.current_pitch = math.radians(20.0)
        # state_duration will be ~0 so DUR won't trigger yet
        fsm_node._handle_rampa()
        assert fsm_node.state == State.RAMPA_MODU
        assert fsm_node.ramp_stopped is False


# ------------------------------------------------------------------ #
# ATIS_MODU 3-attempt limit
# ------------------------------------------------------------------ #
class TestAtisModu:
    """Shooting mode respects 3-attempt limit."""

    def test_atis_entry_resets_count(self, fsm_node):
        fsm_node.shoot_count = 5
        fsm_node._change_state(State.ATIS_MODU)
        assert fsm_node.shoot_count == 0

    def test_atis_increments_on_target(self, fsm_node):
        fsm_node._change_state(State.ATIS_MODU)
        fsm_node.target_detected = True
        fsm_node._handle_atis()
        assert fsm_node.shoot_count == 1

    def test_atis_exits_after_max_attempts(self, fsm_node):
        fsm_node._change_state(State.ATIS_MODU)
        fsm_node.shoot_count = 3  # already at max
        fsm_node._handle_atis()
        assert fsm_node.state == State.SERIT_TAKIP

    def test_atis_does_not_exit_below_max(self, fsm_node):
        fsm_node._change_state(State.ATIS_MODU)
        fsm_node.shoot_count = 2
        fsm_node.target_detected = False
        fsm_node._handle_atis()
        assert fsm_node.state == State.ATIS_MODU

    def test_atis_3_shots_then_exit(self, fsm_node):
        fsm_node._change_state(State.ATIS_MODU)
        fsm_node.target_detected = True
        for i in range(3):
            fsm_node._handle_atis()
        assert fsm_node.shoot_count == 3
        # Next call should exit
        fsm_node._handle_atis()
        assert fsm_node.state == State.SERIT_TAKIP


# ------------------------------------------------------------------ #
# ACIL_DURDURMA priority
# ------------------------------------------------------------------ #
class TestAcilDurdurma:
    """Emergency stop has priority over all other states."""

    @pytest.mark.parametrize("initial_state", [
        State.BEKLEME_IDLE,
        State.SERIT_TAKIP,
        State.RAMPA_MODU,
        State.ATIS_MODU,
        State.ENGEL_ALGILAMA,
        State.TABELA_OKUMA,
        State.HIZLANMA,
        State.MANUEL_MOD,
    ])
    def test_emergency_overrides_any_state(self, fsm_node, initial_state):
        fsm_node.state = initial_state
        fsm_node.emergency_active = True
        fsm_node._fsm_loop()
        assert fsm_node.state == State.ACIL_DURDURMA

    def test_emergency_stays_in_acil(self, fsm_node):
        fsm_node._change_state(State.ACIL_DURDURMA)
        fsm_node.emergency_active = True
        fsm_node._fsm_loop()
        assert fsm_node.state == State.ACIL_DURDURMA

    def test_emergency_callback_sets_flag(self, fsm_node):
        msg = Bool()
        msg.data = True
        fsm_node._emergency_cb(msg)
        assert fsm_node.emergency_active is True

    def test_emergency_false_does_not_set_flag(self, fsm_node):
        fsm_node.emergency_active = False
        msg = Bool()
        msg.data = False
        fsm_node._emergency_cb(msg)
        assert fsm_node.emergency_active is False


# ------------------------------------------------------------------ #
# Sign command handling
# ------------------------------------------------------------------ #
class TestTabelaOkuma:
    """Sign/tabela commands are handled correctly."""

    def test_sign_callback_sets_command(self, fsm_node):
        msg = String()
        msg.data = "stop"
        fsm_node._sign_cb(msg)
        assert fsm_node.sign_command == "stop"

    def test_empty_sign_returns_to_serit(self, fsm_node):
        fsm_node.state = State.TABELA_OKUMA
        fsm_node.sign_command = ""
        fsm_node._handle_tabela()
        assert fsm_node.state == State.SERIT_TAKIP

    def test_parkur_sign_clears_command(self, fsm_node):
        fsm_node.state = State.TABELA_OKUMA
        fsm_node.sign_command = "parkur_sign:5"
        fsm_node._handle_tabela()
        assert fsm_node.sign_command == ""
        assert fsm_node.state == State.SERIT_TAKIP

    def test_unknown_sign_returns_to_serit(self, fsm_node):
        fsm_node.state = State.TABELA_OKUMA
        fsm_node.sign_command = "unknown_type"
        fsm_node._handle_tabela()
        assert fsm_node.sign_command == ""
        assert fsm_node.state == State.SERIT_TAKIP

    def test_stop_sign_keeps_in_tabela_initially(self, fsm_node):
        """stop sign waits 3 seconds before returning."""
        fsm_node._change_state(State.TABELA_OKUMA)
        fsm_node.sign_command = "stop"
        # state_duration ~0, so should stay
        fsm_node._handle_tabela()
        assert fsm_node.state == State.TABELA_OKUMA

    def test_parkur_sign_end_terminates_race(self, fsm_node):
        """sign_11_end -> YARIS_TAMAMLANDI terminal state."""
        fsm_node._change_state(State.TABELA_OKUMA)
        fsm_node.sign_command = "parkur_sign:end"
        fsm_node._handle_tabela()
        assert fsm_node.state == State.YARIS_TAMAMLANDI
        assert fsm_node.sign_command == ""


# ------------------------------------------------------------------ #
# State change mechanics
# ------------------------------------------------------------------ #
class TestStateChange:
    """_change_state correctly updates prev_state and state."""

    def test_prev_state_is_set(self, fsm_node):
        fsm_node.state = State.BEKLEME_IDLE
        fsm_node._change_state(State.SERIT_TAKIP)
        assert fsm_node.prev_state == State.BEKLEME_IDLE
        assert fsm_node.state == State.SERIT_TAKIP

    def test_same_state_is_noop(self, fsm_node):
        fsm_node.state = State.SERIT_TAKIP
        fsm_node.prev_state = None
        fsm_node._change_state(State.SERIT_TAKIP)
        assert fsm_node.prev_state is None  # unchanged

    def test_command_start_auto(self, fsm_node):
        msg = String()
        msg.data = "start_auto"
        fsm_node._command_cb(msg)
        assert fsm_node.state == State.SERIT_TAKIP

    def test_command_start_manual(self, fsm_node):
        msg = String()
        msg.data = "start_manual"
        fsm_node._command_cb(msg)
        assert fsm_node.state == State.MANUEL_MOD

    def test_command_stop(self, fsm_node):
        fsm_node.state = State.SERIT_TAKIP
        msg = String()
        msg.data = "stop"
        fsm_node._command_cb(msg)
        assert fsm_node.state == State.BEKLEME_IDLE


# ------------------------------------------------------------------ #
# IMU callback (quaternion -> pitch)
# ------------------------------------------------------------------ #
class TestIMUCallback:
    """IMU callback computes pitch and sets sensors_ok."""

    def test_imu_sets_sensors_ok(self, fsm_node):
        msg = Imu()
        msg.orientation = Quaternion(x=0.0, y=0.0, z=0.0, w=1.0)
        fsm_node._imu_cb(msg)
        assert fsm_node.sensors_ok is True

    def test_imu_zero_quaternion_gives_zero_pitch(self, fsm_node):
        msg = Imu()
        msg.orientation = Quaternion(x=0.0, y=0.0, z=0.0, w=1.0)
        fsm_node._imu_cb(msg)
        assert abs(fsm_node.current_pitch) < 1e-6
        assert abs(fsm_node.current_roll) < 1e-6
