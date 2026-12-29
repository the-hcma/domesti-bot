"""Which readings count as a Wi-Fi arrival for the late-arrival grace (domesti-bot#1034)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from vacation_gate_support import build_fixture, make_rule, patch_arrival_grace_settings

from app.api.schemas import ArrivalGraceSettingsOut
from app.arrival_grace_store import load_last_arrival_at
from app.location_history_retention import default_location_history_retention
from app.presence_store import UserLocationRecord, upsert_user_location
from app.rule_evaluator import GeofenceTransition
from app.rules_store import list_geofences

_HOME = (41.194085, -73.888365)


def _enable_wifi_home_presence(monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = Path(os.environ["DOMESTI_AUTOMATION_RULES_FILE"])
    payload = json.loads(bundle.read_text(encoding="utf-8"))
    payload["settings_location"]["wifi_home_presence_enabled"] = True
    payload["settings_location"]["wifi_home_geofence_id"] = "house"
    bundle.write_text(json.dumps(payload), encoding="utf-8")
    patch_arrival_grace_settings(
        monkeypatch,
        lambda: ArrivalGraceSettingsOut(enabled=True, grace_s=1800.0, window_start_offset_minutes=-30),
    )


def _report(fixture: dict[str, Any], *, accuracy_m: int, connection_type: str | None, ssid: str | None = None) -> None:
    fixture["clock"]["now"] += 60.0
    upsert_user_location(
        fixture["db"],
        UserLocationRecord(
            user_id="henrique",
            lat=_HOME[0],
            lon=_HOME[1],
            accuracy_m=accuracy_m,
            connection_type=connection_type,
            fix_at=fixture["clock"]["now"],
            reported_at=fixture["clock"]["now"],
            source="test",
            wifi_ssid=ssid,
        ),
        retention=default_location_history_retention(),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("accuracy_m", "connection_type", "expected_start"),
    [
        (80, "w", True),  # a low-accuracy home Wi-Fi reading: the Wi-Fi rule moves the user home
        (20, "w", False),  # an accurate fix on Wi-Fi is GPS-quality, so no Wi-Fi arrival
        (80, "m", False),  # a low-accuracy mobile reading is not Wi-Fi evidence
        (20, None, False),  # an accurate GPS return that skipped the enter edge is jitter
    ],
)
async def test_only_a_reading_the_wifi_rule_counts_as_home_starts_the_grace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    accuracy_m: int,
    connection_type: str | None,
    expected_start: bool,
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    _enable_wifi_home_presence(monkeypatch)
    evaluator = fixture["evaluator"]
    evaluator._geofence_was_inside.clear()
    evaluator._geofence_was_inside[("henrique", "house")] = False

    def _gps_reconcile_without_enter_edge(*args: object, **kwargs: object) -> dict[str, GeofenceTransition]:
        # The presence moves home with no ``entered`` event, as an accurate return inside the outside debounce does.
        evaluator._geofence_was_inside[("henrique", "house")] = True
        return {}

    monkeypatch.setattr(evaluator, "_update_geofence_transitions", _gps_reconcile_without_enter_edge)
    _report(fixture, accuracy_m=accuracy_m, connection_type=connection_type)
    await evaluator.on_location_update("henrique")
    assert (load_last_arrival_at(fixture["db"]) is not None) is expected_start


@pytest.mark.asyncio
@pytest.mark.parametrize(("observed_ssid", "expected"), [("familia", ["house"]), ("neighbour", [])])
async def test_the_home_ssid_decides_a_wifi_reading_whatever_its_accuracy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    observed_ssid: str,
    expected: list[str],
) -> None:
    fixture = build_fixture(tmp_path, monkeypatch, make_rule(), armed=False)
    _enable_wifi_home_presence(monkeypatch)
    monkeypatch.setattr("app.rule_evaluator._home_wifi_for_user", lambda *args, **kwargs: ("familia", None))
    evaluator = fixture["evaluator"]
    location = UserLocationRecord(
        user_id="henrique",
        lat=_HOME[0],
        lon=_HOME[1],
        accuracy_m=10,
        connection_type="w",
        fix_at=fixture["clock"]["now"],
        reported_at=fixture["clock"]["now"],
        source="test",
        wifi_ssid=observed_ssid,
    )
    geofences = list_geofences(fixture["db"])
    # The rule's edge limit (50 m, from the fixture's rule) wins over the dwell limit passed in.
    applying = evaluator._wifi_home_geofence_ids_applying("henrique", location, geofences, dwell_accuracy_limit_m=999)
    assert applying == expected
    assert evaluator._wifi_accuracy_limit_m(999) == 50
    assert evaluator._wifi_accuracy_limit_m(None) == 50
