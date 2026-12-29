"""Hermetic tests for when the vacation latch is advanced relative to rules (domesti-bot#1033)."""

from __future__ import annotations

from pathlib import Path

import pytest
from vacation_gate_support import arrive, build_fixture, make_rule, place_user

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
