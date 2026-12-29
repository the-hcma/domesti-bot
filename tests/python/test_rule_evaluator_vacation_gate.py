"""Hermetic tests for the vacation-mode gate on rules that turn something on (domesti-bot#1033)."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest

from app.api.schemas import (
    AfterSunsetCondition,
    AnyConditionsCondition,
    DevicesAnyInStateForSCondition,
    RuleConditionDeviceRefOut,
    RuleConditionsOut,
    RuleDeviceActionOut,
    RuleOut,
    RulesSunOut,
    UsersInsideGeofenceCondition,
    VacationModeSettingsOut,
)
from app.device_enums import DeviceConditionState, DeviceFamilyId, RuleDeviceActionType, RuleTrigger
from app.domesti_bot_cli import DeviceManagersState
from app.kasa_device_manager import KasaDeviceManager
from app.location_history_retention import default_location_history_retention
from app.presence_store import UserLocationRecord, upsert_user_location
from app.rule_evaluator import RULE_SKIP_REASON_VACATION_MODE, RuleEvaluator
from app.rules_store import GeofenceRecord, UserRecord, replace_geofences, replace_users
from app.vacation_mode_store import load_vacation_mode_state, save_vacation_mode_state


class _FakeKasa:
    def __init__(self, host: str, label: str) -> None:
        self._kDevice = MagicMock()
        self._kDevice.host = host
        self.host = host
        self.mac_address = None
        self.identifier = host
        self.preferred_label = label
        self.calls: list[str] = []

    async def turn_on(self) -> None:
        self.calls.append("on")

    async def turn_off(self) -> None:
        self.calls.append("off")


def _rule(
    *,
    action: RuleDeviceActionType = RuleDeviceActionType.TURN_ON,
    run_during_vacation: bool = False,
    triggers: list[RuleTrigger] | None = None,
    with_action: bool = True,
    dry_run: bool = False,
    schedule_cron: str | None = None,
    empty_conditions: bool = False,
) -> RuleOut:
    return RuleOut(
        schedule_cron=schedule_cron,
        conditions=RuleConditionsOut(
            all=[]
            if empty_conditions
            else [
                AfterSunsetCondition(type="after_sunset", offset_minutes=-25, window_end="midnight"),
                *(
                    [
                        DevicesAnyInStateForSCondition(
                            type="devices_any_in_state_for_s",
                            devices=[RuleConditionDeviceRefOut(family_id=DeviceFamilyId.EP1, device_id="ep1-room")],
                            min_duration_s=60,
                            state=DeviceConditionState.CLEAR,
                        ),
                    ]
                    if triggers == [RuleTrigger.DWELL_SATISFIED]
                    else []
                ),
                AnyConditionsCondition(
                    type="any",
                    conditions=[
                        UsersInsideGeofenceCondition(
                            type="users_inside_geofence",
                            geofence_id="house",
                            user_ids=["henrique"],
                        ),
                    ],
                ),
            ],
        ),
        cooldown_s=0,
        device_actions=(
            [RuleDeviceActionOut(family_id=DeviceFamilyId.KASA, device_id="Kitchen lamp", action=action)]
            if with_action
            else []
        ),
        dry_run=dry_run,
        enabled=True,
        id="gated-rule",
        label="Gated rule",
        min_location_accuracy_m=50,
        notification_emails=["ops@example.com"] if dry_run else [],
        notify_on_fire=dry_run,
        run_during_vacation=run_during_vacation,
        triggers=triggers or [RuleTrigger.EDGE_TRUE],
    )


def _kasa_mgr(devices: list[_FakeKasa]) -> KasaDeviceManager:
    mgr = KasaDeviceManager.__new__(KasaDeviceManager)
    # The fake plug is not a kasa Device; the manager only needs the mapping and the methods the actions call.
    mgr._device_name_to_device = {device.preferred_label: device for device in devices}  # type: ignore[assignment]
    return mgr


def _build(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rule: RuleOut,
    *,
    armed: bool,
    enabled: bool = True,
) -> dict[str, Any]:
    bundle = tmp_path / "rules.json"
    db = tmp_path / "discovery.sqlite"
    payload = {
        "version": 1,
        "device_id_resolution": "preferred_label",
        "settings_location": {
            "lat": 41.194072,
            "lon": -73.8883254,
            "timezone": "America/New_York",
            "home_label": "Home",
        },
        "rules": [rule.model_dump(mode="json")],
    }
    bundle.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("DOMESTI_AUTOMATION_RULES_FILE", str(bundle))
    monkeypatch.setattr(
        "app.rule_evaluator.compute_rules_sun_out",
        lambda *args, **kwargs: RulesSunOut(
            is_dark=False,
            sunrise_at="2023-11-14T11:30:00Z",
            sunset_at="2023-11-14T22:30:00Z",
        ),
    )
    settings = VacationModeSettingsOut(
        enabled=enabled,
        hysteresis_s=1800.0,
        min_distance_m=80000.0,
        notification_emails=[],
        notify_on_transition=False,
        user_ids=["henrique"],
    )
    monkeypatch.setattr("app.rule_evaluator.load_vacation_mode_settings", lambda: settings)
    tz = ZoneInfo("America/New_York")
    anchor_local = datetime.fromisoformat("2023-11-14T22:30:00Z").astimezone(tz) - timedelta(minutes=25)
    clock = {"now": (anchor_local + timedelta(minutes=5)).timestamp()}
    replace_users(
        db,
        [
            UserRecord(
                user_id="henrique",
                first_name="Test",
                last_name="",
                display_name="Test",
                tracking_device_label="Phone",
                enabled=True,
            ),
        ],
    )
    replace_geofences(
        db,
        [
            GeofenceRecord(
                geofence_id="house",
                label="House",
                center_lat=41.194072,
                center_lon=-73.888325,
                radius_m=250,
                enabled=True,
                owntracks_rid=None,
            ),
        ],
    )
    upsert_user_location(
        db,
        UserLocationRecord(
            user_id="henrique",
            lat=44.0,
            lon=-73.0,
            accuracy_m=20,
            fix_at=clock["now"] - 400.0,
            reported_at=clock["now"] - 400.0,
            source="test",
        ),
        retention=default_location_history_retention(),
    )
    save_vacation_mode_state(db, armed=armed, far_since=None, near_since=None)
    device = _FakeKasa("192.168.1.10", "Kitchen lamp")
    state = DeviceManagersState(
        kasa_mgr=_kasa_mgr([device]),
        sonos_mgr=None,
        tailwind_mgr=None,
        androidtv_mgr=None,
        ep1_mgr=None,
        vizio_mgr=None,
        cache_path=db,
        args=argparse.Namespace(),
    )
    evaluator = RuleEvaluator(cache_path=db, device_state_getter=lambda: state, now_fn=lambda: clock["now"])
    return {"clock": clock, "db": db, "device": device, "evaluator": evaluator}


def _arrive(fixture: dict[str, Any]) -> None:
    fixture["clock"]["now"] += 60.0
    upsert_user_location(
        fixture["db"],
        UserLocationRecord(
            user_id="henrique",
            lat=41.194085,
            lon=-73.888365,
            accuracy_m=20,
            fix_at=fixture["clock"]["now"],
            reported_at=fixture["clock"]["now"],
            source="test",
        ),
        retention=default_location_history_retention(),
    )


def test_a_rule_woken_by_an_arrival_edge_is_never_held(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The latch has its own accuracy limit; an enter edge that outruns it must not be held and lost."""
    from app.rule_evaluator import GeofenceTransition

    rule = _rule()
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)
    evaluator = fixture["evaluator"]
    assert evaluator._skip_for_vacation_mode(rule, log_user_ids="henrique", transitions={"house": GeofenceTransition()})
    # An enter edge of some other geofence (an airport, the office) does not mean the house is occupied.
    assert evaluator._skip_for_vacation_mode(
        rule,
        log_user_ids="henrique",
        transitions={"airport": GeofenceTransition(entered=True)},
    )
    assert not evaluator._skip_for_vacation_mode(
        rule,
        log_user_ids="henrique",
        transitions={"house": GeofenceTransition(entered=True)},
    )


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
    rule = _rule(**rule_kwargs)
    fixture = _build(tmp_path, monkeypatch, rule, armed=armed, enabled=enabled)
    evaluator = fixture["evaluator"]
    assert evaluator._skip_for_vacation_mode(rule, log_user_ids="henrique") is held


def test_skip_for_vacation_mode_fails_open_when_the_latch_cannot_be_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rule = _rule()
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)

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
    rule = _rule(triggers=[RuleTrigger.SCHEDULED])
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)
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
async def test_arrival_disarms_the_latch_before_the_arrival_rule_is_judged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Arriving home disarms the latch first, so the arrival lights still come on (the Dec 28 arrival)."""
    rule = _rule()
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)
    _arrive(fixture)
    await fixture["evaluator"].on_location_update("henrique")
    assert load_vacation_mode_state(fixture["db"]).armed is False
    assert fixture["device"].calls == ["on"]


@pytest.mark.asyncio
async def test_held_dwell_rule_is_not_attempted_and_fires_after_the_latch_disarms(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A held dwell rule must not use up its debounce slot, or the same streak never fires after the return."""
    rule = _rule(triggers=[RuleTrigger.DWELL_SATISFIED])
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)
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


def test_tick_defers_the_transition_email_until_asked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``send_email=False`` persists the edge without mail; ``notify_vacation_transition`` sends it afterwards."""
    from app import vacation_mode

    sent: list[bool] = []
    monkeypatch.setattr(
        vacation_mode,
        "send_vacation_mode_transition_email",
        lambda *args, **kwargs: sent.append(kwargs["armed"]),
    )
    rule = _rule()
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)
    _arrive(fixture)
    settings = VacationModeSettingsOut(
        enabled=True,
        hysteresis_s=1800.0,
        min_distance_m=80000.0,
        notification_emails=["ops@example.com"],
        notify_on_transition=True,
        user_ids=["henrique"],
    )

    import asyncio

    async def _tick(*, send_email: bool) -> vacation_mode.VacationModeTickResult | None:
        ctx = await fixture["evaluator"]._build_evaluation_context(
            now=datetime.fromtimestamp(fixture["clock"]["now"], tz=ZoneInfo("UTC")),
        )
        return vacation_mode.tick_vacation_mode(
            fixture["db"],
            ctx=ctx,
            now=fixture["clock"]["now"],
            settings=settings,
            send_email=send_email,
        )

    result = asyncio.run(_tick(send_email=False))
    assert result is not None
    assert result.transitioned_to is False
    assert sent == []
    vacation_mode.notify_vacation_transition(fixture["db"], result=result, settings=settings)
    assert sent == [False]


@pytest.mark.asyncio
async def test_arrival_rule_does_not_wait_for_a_slow_disarm_mail_and_close_waits_for_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The light turns on while the disarm mail is still blocked in SMTP; close() holds until it is delivered."""
    import asyncio
    import threading

    from app import vacation_mode

    release = threading.Event()
    sent: list[bool] = []

    def _slow_send(*args: object, **kwargs: Any) -> None:
        assert release.wait(timeout=10.0)
        sent.append(kwargs["armed"])

    monkeypatch.setattr(vacation_mode, "send_vacation_mode_transition_email", _slow_send)
    rule = _rule()
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)
    settings = VacationModeSettingsOut(
        enabled=True,
        hysteresis_s=1800.0,
        min_distance_m=80000.0,
        notification_emails=["ops@example.com"],
        notify_on_transition=True,
        user_ids=["henrique"],
    )
    monkeypatch.setattr("app.rule_evaluator.load_vacation_mode_settings", lambda: settings)
    _arrive(fixture)
    evaluator = fixture["evaluator"]
    try:
        await asyncio.wait_for(evaluator.on_location_update("henrique"), timeout=5.0)
        assert fixture["device"].calls == ["on"]
        assert sent == []
        closing = asyncio.create_task(evaluator.close())
        await asyncio.sleep(0.2)
        assert not closing.done()
    finally:
        release.set()
    await asyncio.wait_for(closing, timeout=5.0)
    assert sent == [False]


@pytest.mark.asyncio
@pytest.mark.parametrize(("opted_in", "expected_calls"), [(False, []), (True, ["on"])])
async def test_scheduler_path_holds_a_turn_on_rule_while_armed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    opted_in: bool,
    expected_calls: list[str],
) -> None:
    """Through ``_evaluate_scheduled_rules``: no action, the vacation status, no fire bookkeeping; opted in runs."""
    rule = _rule(
        triggers=[RuleTrigger.SCHEDULED],
        schedule_cron="0 * * * *",
        empty_conditions=True,
        run_during_vacation=opted_in,
    )
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)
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
async def test_cancelled_location_update_still_sends_the_persisted_transition_mail(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If shutdown cancels the caller after the worker persisted the disarm, the mail is still sent."""
    import asyncio

    from app import vacation_mode

    sent: list[bool] = []
    monkeypatch.setattr(
        vacation_mode,
        "send_vacation_mode_transition_email",
        lambda *args, **kwargs: sent.append(kwargs["armed"]),
    )
    rule = _rule()
    fixture = _build(tmp_path, monkeypatch, rule, armed=True)
    settings = VacationModeSettingsOut(
        enabled=True,
        hysteresis_s=1800.0,
        min_distance_m=80000.0,
        notification_emails=["ops@example.com"],
        notify_on_transition=True,
        user_ids=["henrique"],
    )
    monkeypatch.setattr("app.rule_evaluator.load_vacation_mode_settings", lambda: settings)
    _arrive(fixture)
    evaluator = fixture["evaluator"]
    ctx = await evaluator._build_evaluation_context(
        now=datetime.fromtimestamp(fixture["clock"]["now"], tz=ZoneInfo("UTC")),
    )
    caller = asyncio.create_task(evaluator._tick_vacation_mode(ctx, now=fixture["clock"]["now"], defer_email=True))
    await asyncio.sleep(0)
    caller.cancel()
    with pytest.raises(asyncio.CancelledError):
        await caller
    await evaluator.close()
    assert load_vacation_mode_state(fixture["db"]).armed is False
    assert sent == [False]
