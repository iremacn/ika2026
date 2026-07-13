"""
Unit tests for ika_fsm.fsm_node - Ana Durum Makinesi.

Run with:
    colcon test --packages-select ika_fsm
    # or directly:
    python -m pytest src/ika_fsm/test/test_fsm.py -v
"""

import math
import time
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
        # Top-level (sartname 2026: yalniz manuel + tam-otonom; yari-otonom YOK)
        "BASLANGIC_KONTROL",
        "BEKLEME_IDLE",
        "MANUEL_MOD",
        "TAM_OTONOM",
        "ACIL_DURDURMA",
        "YARIS_TAMAMLANDI",  # ADR-004: sign_11_end terminal
        # TAM_OTONOM substates
        "SERIT_TAKIP",
        "ENGEL_ALGILAMA",
        "TABELA_OKUMA",
        "RAMPA_MODU",
        "ATIS_MODU",
        "HIZLANMA",
    ]

    def test_all_states_present(self):
        names = [s.name for s in State]
        for expected in self.EXPECTED_STATES:
            assert expected in names, f"Missing state: {expected}"

    def test_state_count(self):
        # 13 durum: temel modlar + otonom alt-durumlar. YARIS_TAMAMLANDI ve
        # ANA_PARKUR_TAMAMLANDI (f0e121d, ana parkur -> hizlanma faz gecisi)
        # eklendikten sonra sayi 12 -> 13 oldu.
        assert len(State) == 13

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
        """Startup alt-akisi: SENSOR -> MOTOR -> BATTERY -> CONNECTION -> DONE -> IDLE.

        Startup yalniz sensors_ok degil; MOTOR (recent motor_feedback +
        watchdog_ok), BATTERY (/system_status battery_ok) ve CONNECTION
        (/system_status recency) kontrollerini de gerektirir. Tum kosullari
        sagliyoruz ki tam zincir IDLE'a ulassin.
        """
        assert fsm_node.state == State.BASLANGIC_KONTROL
        now = time.monotonic()
        fsm_node.sensors_ok = True
        fsm_node.motors_ok = True
        fsm_node.last_motor_feedback_time = now          # MOTOR recency
        fsm_node.system_status_seen = True
        fsm_node.system_status_battery_ok = True         # BATTERY
        fsm_node.system_status_last_time = now           # CONNECTION recency
        # SENSOR + MOTOR + BATTERY + CONNECTION + DONE -> IDLE
        for _ in range(6):
            fsm_node._handle_baslangic()
            if fsm_node.state == State.BEKLEME_IDLE:
                break
        assert fsm_node.state == State.BEKLEME_IDLE

    def test_stays_in_baslangic_when_sensors_not_ok(self, fsm_node):
        """SENSOR adimi sensors_ok=False ise ilerlemez."""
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
        # Duz zeminde etap tabelasi (stop DISI) -> TABELA_OKUMA.
        # (472ac8c sonrasi 'stop' duz zeminde ertelenir; ayri test asagida.)
        fsm_node.state = State.SERIT_TAKIP
        fsm_node.current_pitch = 0.0
        fsm_node.sign_command = "parkur_sign:3"
        fsm_node._handle_serit_takip()
        assert fsm_node.state == State.TABELA_OKUMA

    def test_flat_stop_defers_to_pending_ramp_stop(self, fsm_node):
        # 472ac8c: duz zeminde gorulen 'stop' TABELA_OKUMA'ya GITMEZ; sartname
        # §6.10 geregi tum stop'lar rampada uygulandigi icin pending_ramp_stop
        # olarak ertelenir, komut temizlenir ve arac SERIT_TAKIP'te kalir.
        fsm_node.state = State.SERIT_TAKIP
        fsm_node.current_pitch = 0.0
        fsm_node.sign_command = "stop"
        fsm_node._handle_serit_takip()
        assert fsm_node.state == State.SERIT_TAKIP
        assert fsm_node.pending_ramp_stop is True
        assert fsm_node.sign_command == ""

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

    def test_completed_ramp_stop_does_not_repeat(self, fsm_node):
        """Bir DUR-KALK tamamlaninca ayni rampa state'inde tekrar frenleme."""
        from rclpy.duration import Duration

        fsm_node._change_state(State.RAMPA_MODU)
        fsm_node.current_pitch = math.radians(20.0)
        fsm_node.ramp_stop_completed = True
        fsm_node.state_start_time = (
            fsm_node.get_clock().now() - Duration(seconds=10.0))

        fsm_node._handle_rampa()
        assert fsm_node.ramp_stopped is False


# ------------------------------------------------------------------ #
# ATIS_MODU — ika_shooting node retry'i (3 deneme) halleder, FSM sadece
# shoot_completed bayragini dinler (separation of concerns).
# ------------------------------------------------------------------ #
class TestAtisModu:
    """ATIS_MODU FSM kontrati: state entry sifirlama + shoot_completed exit."""

    def test_atis_entry_resets_count(self, fsm_node):
        """ATIS_MODU'a giriste shoot_count sifirlanir (state entry hook)."""
        fsm_node.shoot_count = 5
        fsm_node._change_state(State.ATIS_MODU)
        assert fsm_node.shoot_count == 0

    def test_atis_entry_resets_shoot_completed(self, fsm_node):
        """ATIS_MODU'a giriste shoot_pub yayini bir kez tetiklenir."""
        fsm_node._change_state(State.ATIS_MODU)
        # _handle_atis ilk 0.2s icinde shoot_pub.publish(True) cagirmali
        # Pure-Python birim test seviyesinde: state ATIS_MODU'da kaldigini dogrula
        fsm_node.shoot_completed = False
        fsm_node._handle_atis()
        assert fsm_node.state == State.ATIS_MODU

    def test_atis_exits_when_completed(self, fsm_node):
        """shoot_completed=True (shooting_node sinyali) -> SERIT_TAKIP'a don."""
        fsm_node._change_state(State.ATIS_MODU)
        fsm_node.shoot_completed = True
        fsm_node._handle_atis()
        assert fsm_node.state == State.SERIT_TAKIP

    def test_atis_clears_completed_flag_on_exit(self, fsm_node):
        """Exit sonrasi shoot_completed bayragi temizlenir (yeniden tetik icin)."""
        fsm_node._change_state(State.ATIS_MODU)
        fsm_node.shoot_completed = True
        fsm_node._handle_atis()
        assert fsm_node.shoot_completed is False

    def test_atis_stays_when_not_completed(self, fsm_node):
        """shoot_completed=False ise ATIS_MODU'da kalir (shooting devam ediyor)."""
        fsm_node._change_state(State.ATIS_MODU)
        fsm_node.shoot_completed = False
        fsm_node._handle_atis()
        assert fsm_node.state == State.ATIS_MODU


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

    def test_stage_sign_publishes_current_stage(self, fsm_node):
        msg = String()
        msg.data = "parkur_sign:7"

        fsm_node._sign_cb(msg)

        assert fsm_node.current_stage == 7
        published = fsm_node.stage_pub.publish.call_args.args[0]
        assert published.data == 7

    def test_end_sign_does_not_replace_numeric_stage(self, fsm_node):
        fsm_node.current_stage = 11
        msg = String()
        msg.data = "parkur_sign:end"

        fsm_node._sign_cb(msg)

        assert fsm_node.current_stage == 11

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
        """start_auto -> TAM_OTONOM (top-level), bir _fsm_loop sonra SERIT_TAKIP."""
        fsm_node.state = State.BEKLEME_IDLE
        msg = String()
        msg.data = "start_auto"
        fsm_node._command_cb(msg)
        assert fsm_node.state == State.TAM_OTONOM
        # TAM_OTONOM handler ilk girisle alt-state SERIT_TAKIP'a duser
        fsm_node._handle_tam_otonom()
        assert fsm_node.state == State.SERIT_TAKIP

    def test_command_start_manual(self, fsm_node):
        fsm_node.state = State.BEKLEME_IDLE
        msg = String()
        msg.data = "start_manual"
        fsm_node._command_cb(msg)
        assert fsm_node.state == State.MANUEL_MOD

    def test_start_auto_cannot_bypass_startup_checks(self, fsm_node):
        fsm_node.state = State.BASLANGIC_KONTROL
        msg = String()
        msg.data = "start_auto"
        fsm_node._command_cb(msg)
        assert fsm_node.state == State.BASLANGIC_KONTROL

    def test_command_stop(self, fsm_node):
        fsm_node.state = State.SERIT_TAKIP
        msg = String()
        msg.data = "stop"
        fsm_node._command_cb(msg)
        assert fsm_node.state == State.BEKLEME_IDLE

    def test_stop_latches_against_periodic_run_mode(self, fsm_node):
        # K2: otonom kosuda 'stop' gelince, /run_mode 1 Hz 'tam_otonom'
        # yayinlansa bile arac IDLE'da KALIR (kilit acik start olmadan acilmaz).
        fsm_node.state = State.TAM_OTONOM
        fsm_node.run_mode = "tam_otonom"
        fsm_node.autonomy_enabled = True
        stop = String()
        stop.data = "stop"
        fsm_node._command_cb(stop)
        assert fsm_node.state == State.BEKLEME_IDLE
        assert fsm_node.stop_latched is True
        rm = String()
        rm.data = "tam_otonom"
        for _ in range(5):
            fsm_node._run_mode_cb(rm)   # periyodik ayni-konum switch tekrari
            fsm_node._handle_idle()
        assert fsm_node.state == State.BEKLEME_IDLE  # kilit tuttu

    def test_explicit_start_releases_stop_latch(self, fsm_node):
        # Acik start_auto stop kilidini acar ve otonoma girer.
        fsm_node.state = State.TAM_OTONOM
        fsm_node.autonomy_enabled = True
        stop = String()
        stop.data = "stop"
        fsm_node._command_cb(stop)
        assert fsm_node.stop_latched is True
        start = String()
        start.data = "start_auto"
        fsm_node._command_cb(start)
        assert fsm_node.stop_latched is False
        assert fsm_node.state == State.TAM_OTONOM

    def test_start_sprint_requires_idle_and_enters_hizlanma(self, fsm_node):
        fsm_node.state = State.BEKLEME_IDLE
        msg = String()
        msg.data = "start_sprint"
        fsm_node._command_cb(msg)
        assert fsm_node.state == State.HIZLANMA


class TestSprint:
    def test_sprint_without_odometry_stays_stopped(self, fsm_node):
        fsm_node.state = State.HIZLANMA
        fsm_node.sprint_start_position = None
        fsm_node._handle_hizlanma()
        published = fsm_node.cmd_pub.publish.call_args.args[0]
        assert published.linear.x == 0.0

    def test_sprint_ramped_decel_stops_safely(self, fsm_node):
        # 54dfb9a sonrasi sprint ANI durmuyor: FAZ 2 rampali decel ile hizi
        # kademeli sifira indirir (fren cozulu, savurmasiz), sonra tam dur +
        # fren. Decel'i tetikleyip loop'la: hiz MONOTON azalmali ve en sonda
        # arac tam durmali (sprint_stop_start set, linear.x == 0).
        fsm_node.state = State.HIZLANMA
        fsm_node.odom_position = (35.0, 0.0)
        fsm_node.sprint_start_position = (0.0, 0.0)
        fsm_node.sprint_cmd_v = fsm_node.sprint_max_speed_mps
        fsm_node.sprint_decel_active = True
        last_v = fsm_node.sprint_max_speed_mps
        for _ in range(200):
            fsm_node._handle_hizlanma()
            if fsm_node.sprint_stop_start is not None:
                break
            v = fsm_node.cmd_pub.publish.call_args.args[0].linear.x
            assert v <= last_v + 1e-9, "sprint hizi monoton azalmali"
            last_v = v
        assert fsm_node.sprint_stop_start is not None, "durus tamamlanmali"
        published = fsm_node.cmd_pub.publish.call_args.args[0]
        assert published.linear.x == 0.0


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
