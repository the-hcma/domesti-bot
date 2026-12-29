"""Hermetic tests for the vacation-mode gate on rules that turn something on (domesti-bot#1033)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest
from vacation_gate_support import build_fixture, make_rule

from app.api.schemas import VacationModeSettingsOut
from app.device_enums import RuleDeviceActionType, RuleTrigger
from app.rule_evaluator import RULE_SKIP_REASON_VACATION_MODE, GeofenceTransition
from app.vacation_mode_store import load_vacation_mode_state, save_vacation_mode_state


def test_a_rule_woken_by_an_arrival_edge_is_never_held(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The latch has its own accuracy limit; an enter edge that outruns it must not be held and lost."""
    rule = make_rule()
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    evaluator = fixture["evaluator"]
    entered_house = {"house": GeofenceTransition(entered=True)}

    def _held(*, user: str | None, transitions: dict[str, GeofenceTransition]) -> bool:
        return evaluator._skip_for_vacation_mode(
            rule,
            log_user_ids="henrique",
            edge_user_id=user,
            transitions=transitions,
        )

    assert _held(user="henrique", transitions={"house": GeofenceTransition()})
    # An enter edge of some other geofence (an airport, the office) does not mean the house is occupied, even when
    # it comes in the same update as the home edge: only the edge the rule's own conditions name counts.
    assert _held(user="henrique", transitions={"airport": GeofenceTransition(entered=True)})
    assert _held(user="kristen", transitions=entered_house)
    assert _held(user=None, transitions=entered_house)
    assert not _held(user="henrique", transitions=entered_house)


@pytest.mark.parametrize(
    ("rule_kwargs", "armed", "enabled", "held"),
    [
        ({}, True, True, True),
        ({"run_during_vacation": True}, True, True, False),
        ({"action": RuleDeviceActionType.TURN_OFF}, True, True, False),
        ({"with_action": False}, True, True, False),
        ({"dry_run": True}, True, True, False),
        ({}, False, True, False),
        ({}, True, False, False),
    ],
    ids=["on-action-armed", "opted-in", "off-only", "alert-only", "dry-run", "disarmed", "feature-disabled"],
)
def test_skip_for_vacation_mode_matrix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rule_kwargs: dict[str, Any],
    armed: bool,
    enabled: bool,
    held: bool,
) -> None:
    rule = make_rule(**rule_kwargs)
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=armed, enabled=enabled)
    evaluator = fixture["evaluator"]
    assert evaluator._skip_for_vacation_mode(rule, log_user_ids="henrique") is held


def test_skip_for_vacation_mode_fails_open_when_the_latch_cannot_be_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rule = make_rule()
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("database is locked")

    monkeypatch.setattr("app.rule_evaluator.load_vacation_mode_state", _boom)
    assert fixture["evaluator"]._skip_for_vacation_mode(rule, log_user_ids="henrique") is False


@pytest.mark.asyncio
async def test_armed_latch_keeps_a_scheduled_turn_on_rule_from_running(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Dec 28 fan: a scheduled rule that turns something on must not run while away.

    The test drives ``_execute_rule`` directly, so it checks the gate and the recorded status, not the conditions.
    """
    rule = make_rule(triggers=[RuleTrigger.SCHEDULED])
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    evaluator = fixture["evaluator"]
    await evaluator._execute_rule(
        rule,
        evaluation=MagicMock(),
        fire_source="scheduled",
        log_user_ids="",
        transitions={},
    )
    assert fixture["device"].calls == []
    status = evaluator._rule_state[rule.id]
    assert status.last_skip_reason == RULE_SKIP_REASON_VACATION_MODE
    assert status.last_fired_at is None


@pytest.mark.asyncio
async def test_held_dwell_rule_is_not_attempted_and_fires_after_the_latch_disarms(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A held dwell rule must not use up its debounce slot, or the same streak never fires after the return."""
    rule = make_rule(triggers=[RuleTrigger.DWELL_SATISFIED])
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    evaluator = fixture["evaluator"]
    monkeypatch.setattr("app.rule_evaluator.evaluate_rule", lambda *args, **kwargs: MagicMock(all_met=True))
    ctx = await evaluator._build_evaluation_context(
        now=datetime.fromtimestamp(fixture["clock"]["now"], tz=ZoneInfo("UTC")),
    )
    kwargs: dict[str, Any] = {
        "rules": [rule],
        "ctx": ctx,
        "now_epoch": fixture["clock"]["now"],
        "timezone": ZoneInfo("America/New_York"),
    }
    assert await evaluator._process_dwell_satisfied_rules({rule.id}, **kwargs) == set()
    assert fixture["device"].calls == []
    save_vacation_mode_state(fixture["db"], armed=False, far_since=None, near_since=None)
    assert await evaluator._process_dwell_satisfied_rules({rule.id}, **kwargs) == {rule.id}
    assert fixture["device"].calls == ["on"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("opted_in", "expected_calls"), [(False, []), (True, ["on"])])
async def test_scheduler_path_holds_a_turn_on_rule_while_armed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    opted_in: bool,
    expected_calls: list[str],
) -> None:
    """Through ``_evaluate_scheduled_rules``: no action, the vacation status, no fire bookkeeping; opted in runs."""
    rule = make_rule(
        triggers=[RuleTrigger.SCHEDULED],
        schedule_cron="0 * * * *",
        empty_conditions=True,
        run_during_vacation=opted_in,
    )
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    evaluator = fixture["evaluator"]
    await evaluator._evaluate_scheduled_rules()
    fixture["clock"]["now"] += 3700.0
    await evaluator._evaluate_scheduled_rules()
    assert fixture["device"].calls == expected_calls
    status = evaluator._rule_state[rule.id]
    if opted_in:
        assert status.last_fired_at is not None
    else:
        assert status.last_skip_reason == RULE_SKIP_REASON_VACATION_MODE
        assert status.last_fired_at is None
        assert status.next_evaluate_at is not None
        assert status.next_evaluate_at > fixture["clock"]["now"]


@pytest.mark.asyncio
async def test_dwell_rule_is_judged_once_so_an_executed_rule_is_the_one_marked_attempted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A flaky first latch read must not let the rule be held by a second read yet count as attempted."""
    rule = make_rule(triggers=[RuleTrigger.DWELL_SATISFIED])
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    evaluator = fixture["evaluator"]
    monkeypatch.setattr("app.rule_evaluator.evaluate_rule", lambda *args, **kwargs: MagicMock(all_met=True))
    reads: list[int] = []
    real_read = load_vacation_mode_state

    def _first_read_fails(path: Path) -> object:
        reads.append(1)
        if len(reads) == 1:
            raise RuntimeError("database is locked")
        return real_read(path)

    monkeypatch.setattr("app.rule_evaluator.load_vacation_mode_state", _first_read_fails)
    ctx = await evaluator._build_evaluation_context(
        now=datetime.fromtimestamp(fixture["clock"]["now"], tz=ZoneInfo("UTC")),
    )
    attempted = await evaluator._process_dwell_satisfied_rules(
        {rule.id},
        rules=[rule],
        ctx=ctx,
        now_epoch=fixture["clock"]["now"],
        timezone=ZoneInfo("America/New_York"),
    )
    assert attempted == {rule.id}
    assert fixture["device"].calls == ["on"]
    assert len(reads) == 1


def test_armed_latch_with_no_users_does_not_hold_rules(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no configured users the tick does not maintain the latch, so the gate must not hold rules forever."""
    rule = make_rule()
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    evaluator = fixture["evaluator"]
    assert evaluator._skip_for_vacation_mode(rule, log_user_ids="henrique")
    monkeypatch.setattr(
        "app.rule_evaluator.load_vacation_mode_settings",
        lambda: VacationModeSettingsOut(enabled=True, user_ids=[]),
    )
    assert not evaluator._skip_for_vacation_mode(rule, log_user_ids="henrique")
