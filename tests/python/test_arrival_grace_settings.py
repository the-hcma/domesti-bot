"""The arrival grace settings block, the rules status and the Wi-Fi arrival path (domesti-bot#1034)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from vacation_gate_support import arrive, build_fixture, make_rule, patch_arrival_grace_settings

from app.api.schemas import ArrivalGraceSettingsOut, RuleOut
from app.arrival_grace_store import load_last_arrival_at
from app.automation_rules_loader import load_automation_rules_bundle
from app.rule_conditions import RuleEvaluationContext, RuleEvaluationResult
from app.rule_conditions import evaluate_rule as real_evaluate_rule
from app.rule_evaluator import GeofenceTransition
from app.rules_status import build_rules_status


def test_an_invalid_arrival_grace_block_turns_only_the_grace_off(tmp_path: Path) -> None:
    """A typo in this block must not stop every other automation from loading."""
    fixture_dir = tmp_path / "fixture"
    fixture_dir.mkdir()
    bundle_path = fixture_dir / "rules.json"
    payload = {
        "version": 1,
        "settings_location": {"lat": 41.0, "lon": -73.0, "timezone": "America/New_York", "home_label": "Home"},
        "rules": [make_rule().model_dump(mode="json")],
        "arrival_grace": {"grace_s": -1},
    }
    bundle_path.write_text(json.dumps(payload), encoding="utf-8")
    bundle = load_automation_rules_bundle(path=bundle_path)
    assert [rule.id for rule in bundle.rules] == ["gated-rule"]
    assert bundle.arrival_grace.enabled is False
    payload.pop("arrival_grace")
    bundle_path.write_text(json.dumps(payload), encoding="utf-8")
    assert load_automation_rules_bundle(path=bundle_path).arrival_grace == ArrivalGraceSettingsOut()


def test_the_rules_status_judges_rules_with_the_same_grace_as_the_evaluator(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    seen: list[float | None] = []

    def _spy(rule: RuleOut, ctx: RuleEvaluationContext) -> RuleEvaluationResult:
        seen.append(ctx.arrival_grace_until)
        return real_evaluate_rule(rule, ctx)

    with (
        patch("app.rules_status.load_arrival_grace_until", return_value=12345.0),
        patch("app.rules_status.evaluate_rule", side_effect=_spy),
    ):
        build_rules_status(cache_path=fixture["db"])
    assert seen
    assert set(seen) == {12345.0}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("was_home_before", "wifi_counted_home", "expected_start"),
    [(False, True, True), (True, True, False), (None, True, False), (False, False, False)],
)
async def test_a_wifi_home_arrival_without_an_enter_edge_starts_the_grace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    was_home_before: bool | None,
    wifi_counted_home: bool,
    expected_start: bool,
) -> None:
    """Either reconciler can move the user home with no ``entered`` transition; the presence is compared.

    Already home (True) is no arrival, and an unknown presence (None, as after a restart) is never one. A move home
    that the real Wi-Fi rule does not count (an accurate GPS fix, as the fixture sends) is jitter, not an arrival.
    """
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    patch_arrival_grace_settings(
        monkeypatch,
        lambda: ArrivalGraceSettingsOut(enabled=True, grace_s=1800.0, window_start_offset_minutes=-30),
    )
    evaluator = fixture["evaluator"]
    # The evaluator seeds this state at start-up from the last locations; set it to the case under test.
    evaluator._geofence_was_inside.clear()
    if was_home_before is not None:
        evaluator._geofence_was_inside[("henrique", "house")] = was_home_before

    def _reconcile_to_home(*args: object, **kwargs: object) -> dict[str, GeofenceTransition]:
        evaluator._geofence_was_inside[("henrique", "house")] = True
        return {}

    monkeypatch.setattr(evaluator, "_update_geofence_transitions", _reconcile_to_home)
    if wifi_counted_home:
        # Without this, the real rule judges the fixture's accurate, non-Wi-Fi fix: that is the GPS jitter case.
        monkeypatch.setattr(evaluator, "_wifi_home_geofence_ids_applying", lambda *args, **kwargs: ["house"])
    arrive(fixture)
    await evaluator.on_location_update("henrique")
    started = load_last_arrival_at(fixture["db"])
    assert (started is not None) is expected_start
    if expected_start:
        assert started == pytest.approx(fixture["clock"]["now"])
