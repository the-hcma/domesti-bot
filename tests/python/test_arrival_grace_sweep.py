"""End to end: the dwell sweep holds an EP1 clear rule during the late-arrival grace, then fires it (#1034)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from test_rule_evaluator_device_state import (
    _EP1_MAC,
    _NY,
    _ep1_clear_dwell_rule,
    _ep1_state,
    _FakeEp1Sensor,
    _seed_presence_db,
    _write_bundle,
)
from vacation_gate_support import patch_arrival_grace_settings

from app.api.schemas import ArrivalGraceSettingsOut, RuleDeviceActionOut
from app.arrival_grace_store import save_last_arrival_at
from app.device_enums import DeviceConditionState, DeviceFamilyId, RuleDeviceActionType
from app.rule_actions import RuleNotificationEmailOutcome
from app.rule_evaluator import RULE_SKIP_REASON_ARRIVAL_GRACE, GeofenceTransition, RuleEvaluator


@pytest.mark.asyncio
async def test_sweep_fires_the_held_rule_after_the_grace_and_times_it_from_the_grace_end(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Clear since 9:30 PM, arrival at 11:37 PM: nothing until 12:07 AM, then the fire is timed from there."""
    rule = _ep1_clear_dwell_rule().model_copy(
        update={
            "device_actions": [
                RuleDeviceActionOut(
                    family_id=DeviceFamilyId.KASA,
                    device_id="Office lamp",
                    action=RuleDeviceActionType.TURN_OFF,
                ),
            ],
            "dry_run": True,
        },
    )
    bundle = tmp_path / "rules.json"
    db = tmp_path / "discovery.sqlite"
    _write_bundle(bundle, rule)
    monkeypatch.setenv("DOMESTI_AUTOMATION_RULES_FILE", str(bundle))
    patch_arrival_grace_settings(monkeypatch, lambda: ArrivalGraceSettingsOut(enabled=True, grace_s=1800.0))
    clear_since = datetime(2026, 12, 28, 21, 30, tzinfo=_NY).timestamp()
    arrival = datetime(2026, 12, 28, 23, 37, tzinfo=_NY).timestamp()
    clock = {"now": clear_since}
    _seed_presence_db(db, now=clock["now"])
    state = _ep1_state(_FakeEp1Sensor(_EP1_MAC, "Office EP1", occupied=False))
    evaluator = RuleEvaluator(cache_path=db, device_state_getter=lambda: state, now_fn=lambda: clock["now"])
    with patch(
        "app.rule_evaluator.send_rule_notification_email",
        return_value=RuleNotificationEmailOutcome.sent_to(["ops@example.com"]),
    ) as send_mock:
        await evaluator.on_device_state_change(DeviceFamilyId.EP1, _EP1_MAC)
        clock["now"] = arrival + 1.0
        save_last_arrival_at(db, arrived_at=arrival)
        await evaluator._maybe_process_device_dwell_satisfied(DeviceFamilyId.EP1, _EP1_MAC)
        assert send_mock.call_count == 0
        assert evaluator._rule_state[rule.id].last_skip_reason == RULE_SKIP_REASON_ARRIVAL_GRACE
        clock["now"] = arrival + 1800.0 - 1.0
        await evaluator._maybe_process_device_dwell_satisfied(DeviceFamilyId.EP1, _EP1_MAC)
        assert send_mock.call_count == 0
        clock["now"] = arrival + 1800.0 + 60.0
        await evaluator._maybe_process_device_dwell_satisfied(DeviceFamilyId.EP1, _EP1_MAC)
    assert send_mock.call_count == 1
    # Timed from the end of the grace (the rule needs 20 s clear), not from 9:30 PM.
    assert send_mock.call_args.kwargs["noticed_at"] == pytest.approx(arrival + 1800.0 + 20.0)


@pytest.mark.asyncio
async def test_a_late_arrival_rearms_a_shutdown_rule_that_already_fired_on_this_clear_streak(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Shutdown fired at 10 PM, the arrival lights go on at 11:37 PM: it may turn them off after the grace."""
    rule = _ep1_clear_dwell_rule().model_copy(
        update={
            "device_actions": [
                RuleDeviceActionOut(
                    family_id=DeviceFamilyId.KASA,
                    device_id="Office lamp",
                    action=RuleDeviceActionType.TURN_OFF,
                ),
            ],
            "dry_run": True,
        },
    )
    bundle = tmp_path / "rules.json"
    db = tmp_path / "discovery.sqlite"
    _write_bundle(bundle, rule)
    monkeypatch.setenv("DOMESTI_AUTOMATION_RULES_FILE", str(bundle))
    patch_arrival_grace_settings(monkeypatch, lambda: ArrivalGraceSettingsOut(enabled=True, grace_s=1800.0))
    now = datetime(2026, 12, 28, 23, 37, tzinfo=_NY).timestamp()
    _seed_presence_db(db, now=now)
    state = _ep1_state(_FakeEp1Sensor(_EP1_MAC, "Office EP1", occupied=False))
    evaluator = RuleEvaluator(cache_path=db, device_state_getter=lambda: state, now_fn=lambda: now)
    fired_key = (rule.id, DeviceFamilyId.EP1, _EP1_MAC, DeviceConditionState.CLEAR, 20)
    other_key = ("some-other-rule", DeviceFamilyId.EP1, _EP1_MAC, DeviceConditionState.CLEAR, 20)
    evaluator._device_dwell_satisfied_evaluated_since[fired_key] = (now - 5000.0, date(2026, 12, 28))
    evaluator._device_dwell_satisfied_evaluated_since[other_key] = (now - 5000.0, date(2026, 12, 28))
    ctx = await evaluator._build_evaluation_context(now=datetime.fromtimestamp(now, tz=_NY))
    # The arrival itself re-arms: the debounce entry goes when _note_late_arrival starts the grace.
    monkeypatch.setattr("app.rule_evaluator.in_evening_window", lambda *args, **kwargs: True)
    monkeypatch.setattr(evaluator, "_entered_any_home_geofence", lambda transitions: True)
    updated = await evaluator._note_late_arrival(
        ctx,
        {"house": GeofenceTransition(entered=True)},
        now=now,
        rules=[rule],
    )
    assert updated.arrival_grace_until == pytest.approx(now + 1800.0)
    assert fired_key not in evaluator._device_dwell_satisfied_evaluated_since
    assert other_key in evaluator._device_dwell_satisfied_evaluated_since


@pytest.mark.asyncio
async def test_the_rearm_uses_the_rules_of_this_update_when_the_rules_file_cannot_be_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rule = _ep1_clear_dwell_rule().model_copy(
        update={
            "device_actions": [
                RuleDeviceActionOut(
                    family_id=DeviceFamilyId.KASA,
                    device_id="Office lamp",
                    action=RuleDeviceActionType.TURN_OFF,
                ),
            ],
        },
    )
    db = tmp_path / "discovery.sqlite"
    now = datetime(2026, 12, 28, 23, 37, tzinfo=_NY).timestamp()
    _seed_presence_db(db, now=now)
    evaluator = RuleEvaluator(cache_path=db, device_state_getter=lambda: None, now_fn=lambda: now)
    key = (rule.id, DeviceFamilyId.EP1, _EP1_MAC, DeviceConditionState.CLEAR, 20)
    evaluator._device_dwell_satisfied_evaluated_since[key] = (now - 5000.0, date(2026, 12, 28))

    def _unreadable() -> list[object]:
        raise RuntimeError("rules file unreadable")

    monkeypatch.setattr("app.rule_evaluator.list_automation_rules", _unreadable)
    ctx = await evaluator._build_evaluation_context(now=datetime.fromtimestamp(now, tz=_NY))
    evaluator._rearm_grace_held_dwell_rules(replace(ctx, arrival_grace_until=now + 1800.0), rules=[rule])
    assert key not in evaluator._device_dwell_satisfied_evaluated_since
