"""Tek-yayinci cmd_vel mimarisinin oncelik ve fail-safe testleri."""

import time

from geometry_msgs.msg import Twist
from std_msgs.msg import Bool, String


def twist(linear=0.0, angular=0.0):
    msg = Twist()
    msg.linear.x = linear
    msg.angular.z = angular
    return msg


def set_state(node, state):
    node._state_cb(String(data=state))


def test_autonomous_state_selects_navigation(arbiter_node):
    set_state(arbiter_node, "SERIT_TAKIP")
    arbiter_node._command_cb("navigation", twist(1.2, 0.3))
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 1.2
    assert selected.angular.z == 0.3


def test_fresh_safety_override_wins_over_navigation(arbiter_node):
    set_state(arbiter_node, "RAMPA_MODU")
    arbiter_node._command_cb("navigation", twist(1.0, 0.0))
    arbiter_node._command_cb("safety", twist(0.0, 0.0))
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 0.0


def test_shooting_state_is_hard_stopped(arbiter_node):
    set_state(arbiter_node, "ATIS_MODU")
    arbiter_node._command_cb("navigation", twist(2.0, 0.5))
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 0.0
    assert selected.angular.z == 0.0


def test_manual_state_does_not_accept_navigation(arbiter_node):
    set_state(arbiter_node, "MANUEL_MOD")
    arbiter_node._command_cb("navigation", twist(1.0, 0.0))
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 0.0


def test_emergency_stop_overrides_every_source(arbiter_node):
    set_state(arbiter_node, "SERIT_TAKIP")
    arbiter_node._command_cb("navigation", twist(1.0, 0.0))
    arbiter_node._emergency_cb(Bool(data=True))
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 0.0


def test_stale_command_fails_to_zero(arbiter_node):
    set_state(arbiter_node, "SERIT_TAKIP")
    arbiter_node.commands["navigation"] = (
        twist(1.0, 0.0), time.monotonic() - 10.0)
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 0.0


def test_output_is_clamped(arbiter_node):
    output = arbiter_node._sanitize(twist(99.0, -99.0))
    assert output.linear.x == arbiter_node.max_linear
    assert output.angular.z == -arbiter_node.max_angular


def test_navigation_without_fsm_requires_explicit_opt_in(arbiter_node):
    arbiter_node.allow_manual_without_fsm = False
    arbiter_node._command_cb("navigation", twist(1.0, 0.0))
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 0.0

    arbiter_node.allow_navigation_without_fsm = True
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 1.0


def test_no_fsm_state_is_fail_safe_by_default(arbiter_node):
    arbiter_node._command_cb("manual", twist(1.0, 0.0))
    selected = arbiter_node._select_command(time.monotonic())
    assert selected.linear.x == 0.0


def test_stale_fsm_state_blocks_navigation(arbiter_node):
    # K3: FSM /fsm/state >timeout gelmezse (FSM olu/hung), TAZE navigation
    # komutu bile GECMEZ; arac sifir komutla durur (supervizorsuz otonom
    # surus engellenir).
    set_state(arbiter_node, "SERIT_TAKIP")
    arbiter_node._command_cb("navigation", twist(1.5, 0.2))
    # state tazeyken navigation gecer:
    assert arbiter_node._select_command(time.monotonic()).linear.x == 1.5
    # FSM state'i bayatlat (last_state_time geriye); navigation komutu TAZE:
    arbiter_node.last_state_time = (
        time.monotonic() - arbiter_node.fsm_state_timeout - 1.0)
    arbiter_node._command_cb("navigation", twist(1.5, 0.2))
    blocked = arbiter_node._select_command(time.monotonic())
    assert blocked.linear.x == 0.0
