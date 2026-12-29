"""Hermetic tests for when the vacation latch is advanced relative to rules (domesti-bot#1033)."""

from __future__ import annotations

import asyncio
import threading
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from vacation_gate_support import arrive, build_fixture, make_rule, place_user

from app import vacation_mode
from app.api.schemas import VacationModeSettingsOut
from app.device_enums import RuleTrigger
from app.rule_evaluator import RULE_SKIP_REASON_VACATION_MODE
from app.vacation_mode_store import load_vacation_mode_state, save_vacation_mode_state


@pytest.mark.asyncio
async def test_arrival_disarms_the_latch_before_the_arrival_rule_is_judged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Arriving home disarms the latch first, so the arrival lights still come on (the Dec 28 arrival)."""
    rule = make_rule()
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    arrive(fixture)
    await fixture["evaluator"].on_location_update("henrique")
    assert load_vacation_mode_state(fixture["db"]).armed is False
    assert fixture["device"].calls == ["on"]


def test_tick_defers_the_transition_email_until_asked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``send_email=False`` persists the edge without mail; ``notify_vacation_transition`` sends it afterwards."""
    sent: list[bool] = []
    monkeypatch.setattr(
        vacation_mode,
        "send_vacation_mode_transition_email",
        lambda *args, **kwargs: sent.append(kwargs["armed"]),
    )
    rule = make_rule()
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    arrive(fixture)
    settings = VacationModeSettingsOut(
        enabled=True,
        hysteresis_s=1800.0,
        min_distance_m=80000.0,
        notification_emails=["ops@example.com"],
        notify_on_transition=True,
        user_ids=["henrique"],
    )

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
    release = threading.Event()
    sent: list[bool] = []

    blocked = threading.Event()

    def _slow_send(*args: object, **kwargs: Any) -> None:
        blocked.set()
        assert release.wait(timeout=10.0)
        sent.append(kwargs["armed"])

    monkeypatch.setattr(vacation_mode, "send_vacation_mode_transition_email", _slow_send)
    rule = make_rule()
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    settings = VacationModeSettingsOut(
        enabled=True,
        hysteresis_s=1800.0,
        min_distance_m=80000.0,
        notification_emails=["ops@example.com"],
        notify_on_transition=True,
        user_ids=["henrique"],
    )
    monkeypatch.setattr("app.rule_evaluator.load_vacation_mode_settings", lambda: settings)
    arrive(fixture)
    evaluator = fixture["evaluator"]
    try:
        await asyncio.wait_for(evaluator.on_location_update("henrique"), timeout=5.0)
        assert fixture["device"].calls == ["on"]
        assert sent == []
        assert await asyncio.to_thread(blocked.wait, 5.0)
        closing = asyncio.create_task(evaluator.close())
        done, _ = await asyncio.wait({closing}, timeout=0.5)
        assert not done
    finally:
        release.set()
    await asyncio.wait_for(closing, timeout=5.0)
    assert sent == [False]


@pytest.mark.asyncio
async def test_cancelled_location_update_still_sends_the_persisted_transition_mail(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If shutdown cancels the caller after the worker persisted the disarm, the mail is still sent."""
    sent: list[bool] = []
    monkeypatch.setattr(
        vacation_mode,
        "send_vacation_mode_transition_email",
        lambda *args, **kwargs: sent.append(kwargs["armed"]),
    )
    rule = make_rule()
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    settings = VacationModeSettingsOut(
        enabled=True,
        hysteresis_s=1800.0,
        min_distance_m=80000.0,
        notification_emails=["ops@example.com"],
        notify_on_transition=True,
        user_ids=["henrique"],
    )
    monkeypatch.setattr("app.rule_evaluator.load_vacation_mode_settings", lambda: settings)
    arrive(fixture)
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


@pytest.mark.asyncio
async def test_periodic_pass_holds_a_due_turn_on_when_the_same_pass_arms_the_latch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The latch is ticked before the scheduled rules: a rule due in the pass that arms it is held."""
    rule = make_rule(triggers=[RuleTrigger.SCHEDULED], schedule_cron="0 * * * *", empty_conditions=True)
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=False)
    evaluator = fixture["evaluator"]
    await evaluator._run_periodic_pass()
    fixture["clock"]["now"] += 3700.0
    place_user(fixture, lat=44.0, lon=-73.0)
    save_vacation_mode_state(fixture["db"], armed=False, far_since=fixture["clock"]["now"] - 2000.0, near_since=None)
    await evaluator._run_periodic_pass()
    assert load_vacation_mode_state(fixture["db"]).armed is True
    assert fixture["device"].calls == []
    assert evaluator._rule_state[rule.id].last_skip_reason == RULE_SKIP_REASON_VACATION_MODE


@pytest.mark.asyncio
async def test_periodic_pass_runs_a_due_turn_on_when_the_same_pass_disarms_the_latch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stale armed row does not hold a rule once the same pass sees someone home."""
    rule = make_rule(triggers=[RuleTrigger.SCHEDULED], schedule_cron="0 * * * *", empty_conditions=True)
    fixture = build_fixture(tmp_path, monkeypatch, rule, armed=True)
    evaluator = fixture["evaluator"]
    await evaluator._run_periodic_pass()
    fixture["clock"]["now"] += 3700.0
    place_user(fixture, lat=41.194085, lon=-73.888365)
    await evaluator._run_periodic_pass()
    assert load_vacation_mode_state(fixture["db"]).armed is False
    assert fixture["device"].calls == ["on"]
