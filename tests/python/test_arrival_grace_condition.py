"""Late-arrival presence-sensor grace on the EP1 "clear for N minutes" condition (domesti-bot#1034)."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest
from vacation_gate_support import arrive, build_fixture, make_rule, patch_arrival_grace_settings, place_user

from app.api.schemas import (
    AfterLocalTimeCondition,
    AllConditionsCondition,
    AnyConditionsCondition,
    ArrivalGraceSettingsOut,
    DevicesAnyInStateForSCondition,
    RuleConditionDeviceRefOut,
    RuleConditionsOut,
    RuleDeviceActionOut,
    RuleOut,
    SettingsLocationOut,
    UsersInsideGeofenceCondition,
)
from app.arrival_grace_store import load_last_arrival_at, save_last_arrival_at
from app.device_enums import DeviceConditionState, DeviceFamilyId, RuleDeviceActionType, RuleTrigger
from app.domesti_bot_cli import DeviceManagersState
from app.ep1_device_manager import Ep1DeviceManager
from app.kasa_device_manager import KasaDeviceManager
from app.rule_conditions import RuleEvaluationContext, arrival_grace_holds, compute_rules_sun_out, evaluate_rule
from app.rule_evaluator import RULE_SKIP_REASON_ARRIVAL_GRACE, GeofenceTransition
from app.rule_validation import build_roster_user_id_lookup

_TZ = ZoneInfo("America/New_York")
_MAC = "28:05:a5:28:c8:48"
_SETTINGS = SettingsLocationOut(home_label="Home", lat=41.194072, lon=-73.8883254, timezone="America/New_York")
# 11:47 PM EST on Dec 28 2026: ten minutes after the arrival at 11:37 PM (04:37 UTC Dec 29).
_NOW = datetime(2026, 12, 28, 23, 47, tzinfo=_TZ)


class _Ep1:
    identifier = _MAC
    mac_address = _MAC
    preferred_label = "Everything Presence One"
    occupancy_state = DeviceConditionState.CLEAR.value


def _rule(
    *,
    state: DeviceConditionState = DeviceConditionState.CLEAR,
    min_duration_s: int = 600,
    action: RuleDeviceActionType = RuleDeviceActionType.TURN_OFF,
) -> RuleOut:
    return RuleOut(
        conditions=RuleConditionsOut(
            all=[
                DevicesAnyInStateForSCondition(
                    type="devices_any_in_state_for_s",
                    devices=[RuleConditionDeviceRefOut(family_id=DeviceFamilyId.EP1, device_id=_MAC)],
                    min_duration_s=min_duration_s,
                    state=state,
                ),
            ],
        ),
        cooldown_s=0,
        device_actions=[RuleDeviceActionOut(family_id=DeviceFamilyId.KASA, device_id="Kitchen lamp", action=action)],
        enabled=True,
        id="night-ep1-clear",
        label="Night EP1 clear",
        min_location_accuracy_m=50,
        notification_emails=[],
        notify_on_fire=False,
        triggers=[RuleTrigger.DWELL_SATISFIED],
    )


def _ctx(*, since: float, grace_until: float | None) -> RuleEvaluationContext:
    mgr = MagicMock(spec=Ep1DeviceManager)
    mgr.devices = (_Ep1(),)
    state = DeviceManagersState(
        androidtv_mgr=None,
        ep1_mgr=mgr,
        args=argparse.Namespace(),
        cache_path=None,
        kasa_mgr=MagicMock(spec=KasaDeviceManager),
        sonos_mgr=None,
        tailwind_mgr=None,
        vizio_mgr=None,
    )
    return RuleEvaluationContext(
        geofences=(),
        now=_NOW,
        roster_user_id_lookup=build_roster_user_id_lookup(["henrique"]),
        sun=compute_rules_sun_out(_SETTINGS, now=_NOW),
        timezone=_TZ,
        user_display_names={"henrique": "Henrique"},
        user_locations={},
        arrival_grace_until=grace_until,
        device_bool_since={(DeviceFamilyId.EP1, _MAC): since},
        device_state=state,
    )


def test_clear_for_n_minutes_is_held_while_the_grace_runs_even_after_a_long_clear_streak() -> None:
    """The Dec 28 case: clear since 9:30 PM, arrival at 11:37 PM, rule judged at 11:47 PM."""
    since = _NOW.timestamp() - 2 * 3600.0
    result = evaluate_rule(_rule(), _ctx(since=since, grace_until=_NOW.timestamp() + 1200.0))
    assert result.all_met is False
    detail = result.conditions[0].detail
    assert "arrival grace until 2026-12-29 00:07:00 EST (2026-12-29 05:07:00 UTC)" in detail


def test_the_clear_count_starts_at_the_end_of_the_grace_not_at_the_sensor_streak() -> None:
    since = _NOW.timestamp() - 2 * 3600.0
    ended_5_min_ago = _ctx(since=since, grace_until=_NOW.timestamp() - 300.0)
    assert evaluate_rule(_rule(), ended_5_min_ago).all_met is False
    ended_11_min_ago = _ctx(since=since, grace_until=_NOW.timestamp() - 660.0)
    assert evaluate_rule(_rule(), ended_11_min_ago).all_met is True


def test_a_later_occupied_reading_still_wins_over_the_end_of_the_grace() -> None:
    """After the grace, the count starts at the last occupied reading when that is later (max, not min)."""
    old_grace = _NOW.timestamp() - 3600.0
    too_recent = _ctx(since=_NOW.timestamp() - 300.0, grace_until=old_grace)
    assert evaluate_rule(_rule(), too_recent).all_met is False
    long_enough = _ctx(since=_NOW.timestamp() - 700.0, grace_until=old_grace)
    assert evaluate_rule(_rule(), long_enough).all_met is True


def test_a_rule_that_turns_things_on_is_not_held_by_the_grace() -> None:
    """The people who just arrived want those lights: only the turn-off rules wait."""
    ctx = _ctx(since=_NOW.timestamp() - 2 * 3600.0, grace_until=_NOW.timestamp() + 1200.0)
    turn_on = _rule(action=RuleDeviceActionType.TURN_ON)
    assert evaluate_rule(turn_on, ctx).all_met is True


def test_the_grace_is_the_skip_reason_only_when_it_is_the_only_unmet_condition() -> None:
    rule = _rule()
    ctx = _ctx(since=_NOW.timestamp() - 2 * 3600.0, grace_until=_NOW.timestamp() + 1200.0)
    assert arrival_grace_holds(rule, evaluate_rule(rule, ctx), ctx) is True
    other_unmet = rule.model_copy(
        update={
            "conditions": RuleConditionsOut(
                all=[
                    *rule.conditions.all,
                    AfterLocalTimeCondition(type="after_local_time", time_hhmm="23:59"),
                ],
            ),
        },
    )
    assert arrival_grace_holds(other_unmet, evaluate_rule(other_unmet, ctx), ctx) is False


def test_without_a_late_arrival_the_condition_is_judged_as_before() -> None:
    since = _NOW.timestamp() - 2 * 3600.0
    assert evaluate_rule(_rule(), _ctx(since=since, grace_until=None)).all_met is True


def test_an_occupied_condition_is_not_held_by_the_grace() -> None:
    """Only the "clear" half is held: turning things on because a room is occupied is unaffected."""
    ctx = _ctx(since=_NOW.timestamp() - 2 * 3600.0, grace_until=_NOW.timestamp() + 1200.0)
    assert "arrival grace" not in evaluate_rule(_rule(state=DeviceConditionState.OCCUPIED), ctx).conditions[0].detail


def test_the_store_keeps_the_latest_arrival_and_never_moves_it_back(tmp_path: Path) -> None:
    db = tmp_path / "discovery.sqlite"
    assert load_last_arrival_at(db) is None
    save_last_arrival_at(db, arrived_at=1000.0)
    save_last_arrival_at(db, arrived_at=2000.0)
    save_last_arrival_at(db, arrived_at=1500.0)
    assert load_last_arrival_at(db) == pytest.approx(2000.0)


def _grace_settings(*, enabled: bool = True, offset: int = -30) -> object:
    return ArrivalGraceSettingsOut(enabled=enabled, grace_s=1800.0, window_start_offset_minutes=offset)


@pytest.mark.asyncio
async def test_an_evening_arrival_at_home_starts_the_grace_and_a_later_one_restarts_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    patch_arrival_grace_settings(monkeypatch, lambda: _grace_settings())
    evaluator = fixture["evaluator"]
    arrive(fixture)
    first = fixture["clock"]["now"]
    await evaluator.on_location_update("henrique")
    assert load_last_arrival_at(fixture["db"]) == pytest.approx(first)
    assert evaluator._load_arrival_grace_until() == pytest.approx(first + 1800.0)
    fixture["clock"]["now"] += 600.0
    place_user(fixture, lat=44.0, lon=-73.0)
    await evaluator.on_location_update("henrique")
    arrive(fixture)
    second = fixture["clock"]["now"]
    await evaluator.on_location_update("henrique")
    assert load_last_arrival_at(fixture["db"]) == pytest.approx(second)
    assert evaluator._load_arrival_grace_until() == pytest.approx(second + 1800.0)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("settings", "why"),
    [
        (_grace_settings(offset=0), "the evening window has not opened yet"),
        (_grace_settings(enabled=False), "the grace is switched off"),
    ],
)
async def test_no_grace_outside_the_window_or_when_switched_off(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    settings: object,
    why: str,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    patch_arrival_grace_settings(monkeypatch, lambda: settings)
    arrive(fixture)
    await fixture["evaluator"].on_location_update("henrique")
    assert load_last_arrival_at(fixture["db"]) is None, why
    assert fixture["evaluator"]._load_arrival_grace_until() is None


@pytest.mark.asyncio
async def test_a_held_rule_records_arrival_grace_as_its_skip_reason(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The rule status says why: reason ``arrival_grace`` and the time the period ends."""
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    evaluator = fixture["evaluator"]
    rule = _rule()
    ctx = _ctx(since=_NOW.timestamp() - 7200.0, grace_until=_NOW.timestamp() + 1200.0)
    await evaluator._skip_rule_conditions_not_met(
        rule,
        ctx=ctx,
        evaluation=evaluate_rule(rule, ctx),
        fire_source="dwell_satisfied",
        log_user_ids="henrique",
    )
    state = evaluator._rule_state[rule.id]
    assert state.last_skip_reason == RULE_SKIP_REASON_ARRIVAL_GRACE
    assert "arrival grace until 2026-12-29 00:07:00 EST" in (state.last_skip_detail or "")


@pytest.mark.asyncio
async def test_rules_judged_in_the_same_update_already_see_the_grace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    patch_arrival_grace_settings(monkeypatch, lambda: _grace_settings())
    evaluator = fixture["evaluator"]
    ctx = await evaluator._build_evaluation_context(
        now=datetime.fromtimestamp(fixture["clock"]["now"], tz=ZoneInfo("UTC")),
    )
    assert ctx.arrival_grace_until is None
    updated = await evaluator._note_late_arrival(
        ctx,
        {"house": GeofenceTransition(entered=True)},
        now=fixture["clock"]["now"],
    )
    assert updated.arrival_grace_until == pytest.approx(fixture["clock"]["now"] + 1800.0)


@pytest.mark.asyncio
async def test_entering_a_geofence_that_is_not_home_starts_no_grace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    patch_arrival_grace_settings(monkeypatch, lambda: _grace_settings())
    evaluator = fixture["evaluator"]
    ctx = await evaluator._build_evaluation_context(
        now=datetime.fromtimestamp(fixture["clock"]["now"], tz=ZoneInfo("UTC")),
    )
    updated = await evaluator._note_late_arrival(
        ctx,
        {"airport": GeofenceTransition(entered=True)},
        now=fixture["clock"]["now"],
    )
    assert updated.arrival_grace_until is None
    assert load_last_arrival_at(fixture["db"]) is None


@pytest.mark.asyncio
async def test_the_grace_counts_from_the_stored_arrival_when_the_clock_moved_back(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    patch_arrival_grace_settings(monkeypatch, lambda: _grace_settings())
    evaluator = fixture["evaluator"]
    later = fixture["clock"]["now"] + 300.0
    save_last_arrival_at(fixture["db"], arrived_at=later)
    ctx = await evaluator._build_evaluation_context(
        now=datetime.fromtimestamp(fixture["clock"]["now"], tz=ZoneInfo("UTC")),
    )
    updated = await evaluator._note_late_arrival(
        ctx,
        {"house": GeofenceTransition(entered=True)},
        now=fixture["clock"]["now"],
    )
    assert updated.arrival_grace_until == pytest.approx(later + 1800.0)


def test_a_short_clear_streak_is_not_blamed_on_the_grace() -> None:
    """Clear for one minute of ten needed: the rule would not fire without the grace either."""
    rule = _rule()
    ctx = _ctx(since=_NOW.timestamp() - 60.0, grace_until=_NOW.timestamp() + 1200.0)
    result = evaluate_rule(rule, ctx)
    assert result.all_met is False
    assert "arrival grace" not in result.conditions[0].detail
    assert "1 min" in result.conditions[0].detail
    assert arrival_grace_holds(rule, result, ctx) is False


@pytest.mark.asyncio
async def test_a_zero_length_grace_is_off_even_with_a_stored_arrival(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    save_last_arrival_at(fixture["db"], arrived_at=fixture["clock"]["now"])
    patch_arrival_grace_settings(monkeypatch, lambda: ArrivalGraceSettingsOut(enabled=True, grace_s=0.0))
    assert fixture["evaluator"]._load_arrival_grace_until() is None


@pytest.mark.asyncio
async def test_a_held_dwell_rule_fires_once_the_clear_count_is_met_after_the_grace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Held during the grace and not attempted, then not yet at 5 minutes after it, then fired at 11 minutes."""
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    evaluator = fixture["evaluator"]
    rule = _rule()
    since = _NOW.timestamp() - 7200.0

    async def _sweep(grace_until: float) -> set[str]:
        return await evaluator._process_dwell_satisfied_rules(
            {rule.id},
            rules=[rule],
            ctx=_ctx(since=since, grace_until=grace_until),
            now_epoch=_NOW.timestamp(),
            timezone=_TZ,
        )

    assert await _sweep(_NOW.timestamp() + 1200.0) == set()
    assert evaluator._rule_state[rule.id].last_skip_reason == RULE_SKIP_REASON_ARRIVAL_GRACE
    assert fixture["device"].calls == []
    assert await _sweep(_NOW.timestamp() - 300.0) == set()
    assert fixture["device"].calls == []
    assert await _sweep(_NOW.timestamp() - 660.0) == {rule.id}
    assert fixture["device"].calls == ["off"]


@pytest.mark.asyncio
async def test_a_failure_to_read_the_grace_state_or_settings_fails_open(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    evaluator = fixture["evaluator"]
    save_last_arrival_at(fixture["db"], arrived_at=fixture["clock"]["now"])

    def _boom() -> object:
        raise RuntimeError("rules file unreadable")

    patch_arrival_grace_settings(monkeypatch, _boom)
    assert evaluator._load_arrival_grace_until() is None
    ctx = await evaluator._build_evaluation_context(
        now=datetime.fromtimestamp(fixture["clock"]["now"], tz=ZoneInfo("UTC")),
    )
    updated = await evaluator._note_late_arrival(
        ctx,
        {"house": GeofenceTransition(entered=True)},
        now=fixture["clock"]["now"],
    )
    assert updated is ctx


@pytest.mark.parametrize("group_type", ["all", "any"])
def test_a_grace_held_check_inside_a_group_still_reports_the_grace(group_type: str) -> None:
    """The group row carries the held child's detail, so the card shows the deadline and the skip reason."""
    rule = _rule()
    group = (
        AllConditionsCondition(type="all", conditions=rule.conditions.all)
        if group_type == "all"
        else AnyConditionsCondition(type="any", conditions=rule.conditions.all)
    )
    nested = rule.model_copy(update={"conditions": RuleConditionsOut(all=[group])})
    ctx = _ctx(since=_NOW.timestamp() - 2 * 3600.0, grace_until=_NOW.timestamp() + 1200.0)
    result = evaluate_rule(nested, ctx)
    assert result.all_met is False
    assert "arrival grace until" in result.conditions[0].detail
    assert arrival_grace_holds(nested, result, ctx) is True

    """Only the dwell sweep retries a held rule, so a schedule-only rule would miss its run and is judged as before."""
    """Only the dwell sweep retries a held rule; a schedule-only rule would miss its run, so it is judged as before."""
    scheduled = _rule().model_copy(update={"triggers": [RuleTrigger.SCHEDULED], "schedule_cron": "0 23 * * *"})
    ctx = _ctx(since=_NOW.timestamp() - 2 * 3600.0, grace_until=_NOW.timestamp() + 1200.0)
    assert evaluate_rule(scheduled, ctx).all_met is True


def test_edge_only_presence_rows_do_not_hide_the_grace_as_the_blocker() -> None:
    """An edge rule's home-presence row is never "met"; it must not stop the grace from being named."""
    rule = _rule()
    edge_rule = rule.model_copy(
        update={
            "triggers": [RuleTrigger.EDGE_TRUE, RuleTrigger.DWELL_SATISFIED],
            "conditions": RuleConditionsOut(
                all=[
                    UsersInsideGeofenceCondition(
                        type="users_inside_geofence", geofence_id="house", user_ids=["henrique"]
                    ),
                    *rule.conditions.all,
                ],
            ),
        },
    )
    ctx = _ctx(since=_NOW.timestamp() - 2 * 3600.0, grace_until=_NOW.timestamp() + 1200.0)
    assert arrival_grace_holds(edge_rule, evaluate_rule(edge_rule, ctx), ctx) is True
