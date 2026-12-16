"""Tests for :func:`app.api.ui_state.build_ui_state` and ``GET /v1/ui/state``.

The endpoint is the read-only join of three sources:

* ``state.kasa_mgr.switches``  → kasa tiles
* ``state.tailwind_mgr.doors`` → tailwind tiles (when the manager is present)
* ``ui_preferences`` SQLite rows at ``state.cache_path`` → ``exclude_from_global``

These tests exercise the helper directly with fake managers (no network) and
the HTTP route through ``TestClient`` with ``runtime.device_state``
populated manually so we never trigger the discovery lifespan (mirrors the
pattern in ``test_api_landing.py``).
"""

from __future__ import annotations

import argparse
import logging
import os
from http import HTTPStatus
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import device_discovery_store
from app.api.app import create_app
from app.api.schemas import UIDeviceOut, UIFamilyOut, UIStateOut
from app.api.ui_state import build_ui_state, find_kasa_by_host
from app.device_display import format_device_display
from app.device_manager import NotInitializedError
from app.domesti_bot_cli import DeviceManagersState
from app.gotailwind_device_manager import GotailwindDeviceManager
from app.kasa_device_manager import KasaDeviceManager
from app.operator_alerts import operator_alert_store
from app.server_runtime import runtime
from app.sonos_device_manager import SonosDeviceManager
from app.vizio_device_manager import VizioDeviceManager


def _client() -> tuple[TestClient, FastAPI]:
    args = argparse.Namespace()
    app = create_app(args)
    return TestClient(app), app


def _fake_kasa_mgr(
    devices: list[tuple[str, str, bool]],
    *,
    unresponsive_ids: frozenset[str] = frozenset(),
) -> KasaDeviceManager:
    """Return a Mock manager whose ``.switches`` is the supplied tuples.

    Each input tuple is ``(identifier, preferred_label, is_on)``. ``identifier``
    is the MAC address (canonical key); ``host`` is a synthetic LAN IP for
    secondary lookup.
    """

    fakes: list[Any] = []
    for index, (ident, label, is_on) in enumerate(devices):
        kd = MagicMock()
        host = f"10.0.0.{index + 1}"
        kd._kDevice.host = host
        kd._kDevice.model = None
        kd.host = host
        kd.identifier = ident
        kd.mac_address = ident
        kd.preferred_label = label
        kd.is_on = is_on
        kd.unresponsive = ident in unresponsive_ids
        fakes.append(kd)
    mgr = MagicMock(spec=KasaDeviceManager)
    mgr.switches = tuple(fakes)
    mgr.skipped_auth_hosts = ()
    mgr.get_device_by_alias.return_value = None
    return cast(KasaDeviceManager, mgr)


def _fake_sonos_mgr(
    zones: list[tuple[str, str, bool | None]],
) -> SonosDeviceManager:
    """Return a Mock manager whose ``.players`` is the supplied tuples.

    Each input tuple is ``(identifier, preferred_label, is_playing)``.
    ``is_playing=None`` simulates a zone the watcher hasn't polled
    yet; :func:`build_ui_state` must surface that as
    ``state="unknown"``.
    """

    fakes: list[Any] = []
    for ident, label, is_playing in zones:
        sp = MagicMock()
        sp.identifier = ident
        sp.rincon_uid = f"RINCON_{ident.replace(':', '')}01400"
        sp.mac_address = ident
        sp.host = "10.0.0.50"
        sp.preferred_label = label
        sp.is_playing = is_playing
        sp.stream_favorites = ()
        fakes.append(sp)
    mgr = MagicMock(spec=SonosDeviceManager)
    mgr.players = tuple(fakes)
    return cast(SonosDeviceManager, mgr)


def _fake_tailwind_mgr(
    doors: list[tuple[str, str, bool, bool]],
) -> GotailwindDeviceManager:
    """Return a Mock manager whose ``.doors`` is the supplied tuples.

    Each input tuple is ``(identifier, preferred_label, is_open, is_closed)``.
    Setting both ``is_open`` and ``is_closed`` to ``False`` simulates a
    transient state (``OPENING`` / ``CLOSING``); :func:`build_ui_state`
    must surface that as ``state="unknown"``.
    """

    fakes: list[Any] = []
    for ident, label, is_open, is_closed in doors:
        gd = MagicMock()
        gd.identifier = ident
        gd.door_key = ident.split(":")[-1] if ":" in ident else ident
        gd.door_index = 1
        gd.mac_address = ident.split(":")[0] if ident.count(":") >= 5 else "aa:bb:cc:dd:ee:ff"
        gd.preferred_label = label
        gd.is_open = is_open
        gd.is_closed = is_closed
        fakes.append(gd)
    mgr = MagicMock(spec=GotailwindDeviceManager)
    mgr.doors = tuple(fakes)
    mgr.host = "10.0.0.60"
    return cast(GotailwindDeviceManager, mgr)


def _fake_vizio_mgr(
    tvs: list[tuple[str, str, bool]],
) -> VizioDeviceManager:
    """Return a Mock manager whose ``.tvs`` is the supplied tuples."""

    fakes: list[Any] = []
    for index, (ident, label, is_on) in enumerate(tvs):
        tv = MagicMock()
        tv.identifier = ident
        tv.mac_address = ident
        tv.preferred_label = label
        tv.is_on = is_on
        tv.ui_power_state.return_value = "on" if is_on else "off"
        endpoint = MagicMock()
        endpoint.host = f"10.0.1.{index + 1}"
        endpoint.port = 7345
        endpoint.model = None
        endpoint.diid = None
        tv.endpoint = endpoint
        fakes.append(tv)
    mgr = MagicMock(spec=VizioDeviceManager)
    mgr.tvs = tuple(fakes)
    return cast(VizioDeviceManager, mgr)


def _state(
    *,
    kasa_mgr: KasaDeviceManager,
    sonos_mgr: SonosDeviceManager | None = None,
    tailwind_mgr: GotailwindDeviceManager | None = None,
    vizio_mgr: VizioDeviceManager | None = None,
    cache_path: Path | None = None,
) -> DeviceManagersState:
    return DeviceManagersState(
        kasa_mgr=kasa_mgr,
        sonos_mgr=sonos_mgr,
        tailwind_mgr=tailwind_mgr,
        androidtv_mgr=None,
        ep1_mgr=None,
        vizio_mgr=vizio_mgr,
        cache_path=cache_path,
        args=argparse.Namespace(),
    )


def test_build_ui_state_emits_no_families_when_kasa_is_empty_and_no_tailwind() -> None:
    operator_alert_store.clear_smtp_notification_failure()
    state = _state(kasa_mgr=_fake_kasa_mgr([]))
    out = build_ui_state(state, cache_path=None)
    assert out == UIStateOut(families=[], operator_alert=None)


def test_build_ui_state_omits_kasa_when_manager_not_initialized() -> None:
    """Partial bootstrap: Kasa fetch failed, other families still ready."""

    operator_alert_store.clear_smtp_notification_failure()
    mgr = MagicMock(spec=KasaDeviceManager)
    type(mgr).switches = PropertyMock(side_effect=NotInitializedError)
    state = _state(
        kasa_mgr=cast(KasaDeviceManager, mgr),
        sonos_mgr=_fake_sonos_mgr([("RINCON_1", "Kitchen", True)]),
    )
    out = build_ui_state(state, cache_path=None)
    assert [f.id for f in out.families] == ["sonos"]
    assert find_kasa_by_host(cast(KasaDeviceManager, mgr), "192.168.1.1") is None


def test_build_ui_state_includes_operator_alert() -> None:
    operator_alert_store.record_smtp_notification_failure(
        message="Connection refused",
        reason_code="smtp_delivery_failed",
    )
    try:
        out = build_ui_state(_state(kasa_mgr=_fake_kasa_mgr([])), cache_path=None)
    finally:
        operator_alert_store.clear_smtp_notification_failure()
    assert out.operator_alert is not None
    assert out.operator_alert.message == "Connection refused"
    assert out.operator_alert.reason_code == "smtp_delivery_failed"


def test_build_ui_state_emits_only_kasa_family_when_tailwind_manager_absent() -> None:
    state = _state(kasa_mgr=_fake_kasa_mgr([("192.168.1.10", "Desk", True)]))
    out = build_ui_state(state, cache_path=None)
    assert [f.id for f in out.families] == ["kasa"]
    assert out.families[0].label == "Lights & plugs"
    assert out.families[0].color == "#3B82F6"
    assert out.families[0].devices == [
        UIDeviceOut(
            id="192.168.1.10",
            family_id="kasa",
            label="Desk",
            kind="switch",
            state="on",
            compact_icon="desk",
            mac_address="192.168.1.10",
            host="10.0.0.1",
            identity_details=["alias: Desk"],
            exclude_from_global=False,
        )
    ]


def test_build_ui_state_isolates_kasa_device_whose_model_read_fails(caplog: pytest.LogCaptureFixture) -> None:
    mgr = _fake_kasa_mgr([("aa:bb:cc:dd:ee:01", "Broken", True), ("aa:bb:cc:dd:ee:02", "Desk", True)])
    broken = cast(Any, mgr.switches[0])
    model = PropertyMock(side_effect=TypeError("'SmartErrorCode' object is not subscriptable"))
    type(broken._kDevice).model = model

    with caplog.at_level(logging.WARNING, logger="app.api.ui_state"):
        first = build_ui_state(_state(kasa_mgr=mgr), cache_path=None)
        second = build_ui_state(_state(kasa_mgr=mgr), cache_path=None)

    for out in (first, second):
        by_label = {device.label: device for device in out.families[0].devices}
        assert by_label["Broken"].unresponsive is True
        assert by_label["Broken"].state == "unknown"
        assert by_label["Desk"].unresponsive is False
        assert by_label["Desk"].state == "on"
    warnings = [r for r in caplog.records if "cannot read device info" in r.getMessage()]
    assert len(warnings) == 1
    assert "Broken (aa:bb:cc:dd:ee:01)" in warnings[0].getMessage()

    model.side_effect = None
    model.return_value = "P100"
    recovered = build_ui_state(_state(kasa_mgr=mgr), cache_path=None)

    device = next(d for d in recovered.families[0].devices if d.label == "Broken")
    assert device.unresponsive is False
    assert device.state == "on"
    assert "model: P100" in device.identity_details


def test_build_ui_state_marks_unresponsive_kasa_unknown() -> None:
    mgr = _fake_kasa_mgr(
        [("aa:bb:cc:dd:ee:01", "Desk", True)],
        unresponsive_ids=frozenset({"aa:bb:cc:dd:ee:01"}),
    )
    out = build_ui_state(_state(kasa_mgr=mgr), cache_path=None)
    device = out.families[0].devices[0]
    assert device.unresponsive is True
    assert device.state == "unknown"


def test_build_ui_state_emits_both_families_in_kasa_then_tailwind_order() -> None:
    state = _state(
        kasa_mgr=_fake_kasa_mgr([("192.168.1.10", "Desk", False)]),
        tailwind_mgr=_fake_tailwind_mgr([("door-1", "Left", False, True)]),
    )
    out = build_ui_state(state, cache_path=None)
    assert [f.id for f in out.families] == ["kasa", "tailwind"]
    assert out.families[1].label == "Garage doors"
    assert out.families[1].color == "#10B981"
    assert out.families[1].devices[0].state == "closed"


def test_build_ui_state_emits_sonos_between_kasa_and_tailwind() -> None:
    """Render order is kasa → sonos → tailwind (vizio slots before tailwind)."""

    state = _state(
        kasa_mgr=_fake_kasa_mgr([("192.168.1.10", "Desk", True)]),
        sonos_mgr=_fake_sonos_mgr([("RINCON_AAAA", "Kitchen", True)]),
        tailwind_mgr=_fake_tailwind_mgr([("door-1", "Left", False, True)]),
    )
    out = build_ui_state(state, cache_path=None)
    assert [f.id for f in out.families] == ["kasa", "sonos", "tailwind"]
    sonos = out.families[1]
    assert sonos.label == "Sonos speakers"
    assert sonos.color == "#8B5CF6"
    assert sonos.devices == [
        UIDeviceOut(
            id="RINCON_AAAA",
            family_id="sonos",
            label="Kitchen",
            kind="speaker",
            state="playing",
            compact_icon="speaker",
            mac_address="RINCON_AAAA",
            host="10.0.0.50",
            identity_details=["RINCON: RINCON_RINCON_AAAA01400"],
            exclude_from_global=False,
        )
    ]


def test_build_ui_state_orders_vizio_before_tailwind() -> None:
    state = _state(
        kasa_mgr=_fake_kasa_mgr([("192.168.1.10", "Desk", True)]),
        sonos_mgr=_fake_sonos_mgr([("RINCON_A", "Kitchen", False)]),
        vizio_mgr=_fake_vizio_mgr([("192.168.1.20", "Kitchen TV", True)]),
        tailwind_mgr=_fake_tailwind_mgr([("door-1", "Left", False, True)]),
    )
    out = build_ui_state(state, cache_path=None)
    assert [f.id for f in out.families] == ["kasa", "sonos", "vizio", "tailwind"]


def test_build_ui_state_sonos_speaker_state_maps_playing_paused_and_unknown() -> None:
    state = _state(
        kasa_mgr=_fake_kasa_mgr([]),
        sonos_mgr=_fake_sonos_mgr(
            [
                ("RINCON_A", "Playing", True),
                ("RINCON_B", "Paused", False),
                ("RINCON_C", "Unknown", None),
            ]
        ),
    )
    out = build_ui_state(state, cache_path=None)
    by_id = {d.id: d for d in out.families[0].devices}
    assert by_id["RINCON_A"].state == "playing"
    assert by_id["RINCON_B"].state == "paused"
    assert by_id["RINCON_C"].state == "unknown"


def test_build_ui_state_sonos_omitted_when_no_zones_discovered() -> None:
    state = _state(
        kasa_mgr=_fake_kasa_mgr([("192.168.1.10", "Desk", True)]),
        sonos_mgr=_fake_sonos_mgr([]),
    )
    out = build_ui_state(state, cache_path=None)
    assert [f.id for f in out.families] == ["kasa"]


def test_build_ui_state_sonos_honors_exclude_from_global(tmp_path: Path) -> None:
    db = tmp_path / "ui.sqlite"
    device_discovery_store.upsert_ui_preference(
        db,
        backend="sonos",
        canonical_key="RINCON_A",
        exclude_from_global=True,
        hide_on_mobile=False,
    )
    state = _state(
        kasa_mgr=_fake_kasa_mgr([]),
        sonos_mgr=_fake_sonos_mgr(
            [
                ("RINCON_A", "Excluded", True),
                ("RINCON_B", "Normal", True),
            ]
        ),
        cache_path=db,
    )
    out = build_ui_state(state, cache_path=db)
    by_id = {d.id: d for d in out.families[0].devices}
    assert by_id["RINCON_A"].exclude_from_global is True
    assert by_id["RINCON_B"].exclude_from_global is False


def test_build_ui_state_kasa_switch_state_maps_is_on_true_to_on_and_false_to_off() -> None:
    state = _state(
        kasa_mgr=_fake_kasa_mgr(
            [
                ("10.0.0.1", "Lamp", True),
                ("10.0.0.2", "Plug", False),
            ]
        ),
    )
    out = build_ui_state(state, cache_path=None)
    by_id = {d.id: d for d in out.families[0].devices}
    assert by_id["10.0.0.1"].state == "on"
    assert by_id["10.0.0.2"].state == "off"


def test_build_ui_state_kasa_skips_devices_with_blank_host() -> None:
    """A KasaDevice with no usable host can't be addressed; drop it instead of
    emitting a tile that points nowhere."""

    state = _state(
        kasa_mgr=_fake_kasa_mgr(
            [
                ("", "Ghost", True),
                ("   ", "Whitespace", True),
                ("192.168.1.42", "Real", True),
            ]
        ),
    )
    out = build_ui_state(state, cache_path=None)
    assert [d.id for d in out.families[0].devices] == ["192.168.1.42"]


def test_build_ui_state_tailwind_door_state_maps_open_closed_and_unknown() -> None:
    state = _state(
        kasa_mgr=_fake_kasa_mgr([]),
        tailwind_mgr=_fake_tailwind_mgr(
            [
                ("door-open", "Open", True, False),
                ("door-closed", "Closed", False, True),
                ("door-mid", "Moving", False, False),
            ]
        ),
    )
    out = build_ui_state(state, cache_path=None)
    by_id = {d.id: d for d in out.families[0].devices}
    assert by_id["door-open"].state == "open"
    assert by_id["door-closed"].state == "closed"
    assert by_id["door-mid"].state == "unknown"


def test_build_ui_state_devices_within_a_family_are_sorted_by_label_then_id() -> None:
    state = _state(
        kasa_mgr=_fake_kasa_mgr(
            [
                ("10.0.0.3", "Zebra", True),
                ("10.0.0.1", "alpha", True),
                ("10.0.0.2", "Bravo", True),
            ]
        ),
    )
    out = build_ui_state(state, cache_path=None)
    assert [d.label for d in out.families[0].devices] == ["alpha", "Bravo", "Zebra"]


def test_build_ui_state_cache_path_none_means_no_exclusions(tmp_path: Path) -> None:
    """Even if a SQLite store exists elsewhere, ``cache_path=None`` (e.g.
    ``--no-discovery-cache``) must skip the read entirely."""

    # Pre-seed a different file (this is *not* what we pass below):
    other_db = tmp_path / "other.sqlite"
    device_discovery_store.upsert_ui_preference(
        other_db,
        backend="kasa",
        canonical_key="10.0.0.1",
        exclude_from_global=True,
        hide_on_mobile=False,
    )
    state = _state(kasa_mgr=_fake_kasa_mgr([("10.0.0.1", "Lamp", True)]))
    out = build_ui_state(state, cache_path=None)
    assert out.families[0].devices[0].exclude_from_global is False


def test_build_ui_state_excluded_keys_set_exclude_from_global_true(
    tmp_path: Path,
) -> None:
    db = tmp_path / "ui.sqlite"
    device_discovery_store.upsert_ui_preference(
        db,
        backend="kasa",
        canonical_key="10.0.0.2",
        exclude_from_global=True,
        hide_on_mobile=False,
    )
    state = _state(
        kasa_mgr=_fake_kasa_mgr(
            [
                ("10.0.0.1", "Keep", True),
                ("10.0.0.2", "Exclude", True),
            ]
        ),
        cache_path=db,
    )
    out = build_ui_state(state, cache_path=db)
    by_id = {d.id: d for d in out.families[0].devices}
    assert by_id["10.0.0.1"].exclude_from_global is False
    assert by_id["10.0.0.2"].exclude_from_global is True
    assert by_id["10.0.0.1"].hide_on_mobile is False
    assert by_id["10.0.0.2"].hide_on_mobile is False


def test_build_ui_state_honors_hide_on_mobile(tmp_path: Path) -> None:
    db = tmp_path / "ui.sqlite"
    device_discovery_store.upsert_ui_preference(
        db,
        backend="kasa",
        canonical_key="10.0.0.2",
        exclude_from_global=False,
        hide_on_mobile=True,
    )
    state = _state(
        kasa_mgr=_fake_kasa_mgr(
            [
                ("10.0.0.1", "Visible", True),
                ("10.0.0.2", "Phone-hidden", True),
            ]
        ),
        cache_path=db,
    )
    out = build_ui_state(state, cache_path=db)
    by_id = {d.id: d for d in out.families[0].devices}
    assert by_id["10.0.0.1"].hide_on_mobile is False
    assert by_id["10.0.0.2"].hide_on_mobile is True
    # Still present in the API payload — compact filtering is client-side.
    assert set(by_id) == {"10.0.0.1", "10.0.0.2"}


def test_build_ui_state_exclusions_dont_cross_families(tmp_path: Path) -> None:
    """A ``tailwind`` exclusion must not flip a same-keyed kasa device, and
    vice versa. ``backend`` is part of the composite primary key for a
    reason."""

    db = tmp_path / "ui.sqlite"
    device_discovery_store.upsert_ui_preference(
        db,
        backend="tailwind",
        canonical_key="left",
        exclude_from_global=True,
        hide_on_mobile=False,
    )
    state = _state(
        kasa_mgr=_fake_kasa_mgr([("left", "Left lamp", True)]),
        tailwind_mgr=_fake_tailwind_mgr([("left", "Left door", True, False)]),
        cache_path=db,
    )
    out = build_ui_state(state, cache_path=db)
    families = {f.id: f for f in out.families}
    assert families["kasa"].devices[0].exclude_from_global is False
    assert families["tailwind"].devices[0].exclude_from_global is True


def test_get_v1_completion_aliases_exposes_name_and_mac() -> None:
    mac = "aa:bb:cc:dd:ee:10"
    label = "Porch lights"
    client, _app = _client()
    runtime.device_state = _state(kasa_mgr=_fake_kasa_mgr([(mac, label, True)]))
    runtime.discovery_error = None

    response = client.get("/v1/completion-aliases")
    assert response.status_code == HTTPStatus.OK
    payload = response.json()
    display = format_device_display(mac, label)
    assert payload["switch"] == [
        {"display": display, "matches": [mac, label]},
    ]
    assert mac not in [item["display"] for item in payload["switch"]]


def test_get_v1_ui_state_returns_payload_when_state_is_set(tmp_path: Path) -> None:
    db = tmp_path / "ui.sqlite"
    device_discovery_store.upsert_ui_preference(
        db,
        backend="kasa",
        canonical_key="192.168.1.50",
        exclude_from_global=True,
        hide_on_mobile=False,
    )
    client, app = _client()
    state = _state(
        kasa_mgr=_fake_kasa_mgr(
            [
                ("192.168.1.50", "Living room", True),
                ("192.168.1.51", "Kitchen", False),
            ]
        ),
        cache_path=db,
    )
    runtime.device_state = state
    runtime.discovery_error = None

    response = client.get("/v1/ui/state")
    assert response.status_code == HTTPStatus.OK
    payload = response.json()
    assert "families" in payload
    assert len(payload["families"]) == 1
    fam = payload["families"][0]
    assert fam["id"] == "kasa"
    assert fam["color"] == "#3B82F6"
    assert {d["id"] for d in fam["devices"]} == {"192.168.1.50", "192.168.1.51"}
    by_id = {d["id"]: d for d in fam["devices"]}
    assert by_id["192.168.1.50"]["exclude_from_global"] is True
    assert by_id["192.168.1.50"]["state"] == "on"
    assert by_id["192.168.1.51"]["exclude_from_global"] is False
    assert by_id["192.168.1.51"]["state"] == "off"


def test_get_v1_ui_state_rejects_request_without_api_key_when_env_set(
    tmp_path: Path,
) -> None:
    """When ``DOMESTI_API_KEY`` is set, the endpoint must demand the header."""

    client, app = _client()
    state = _state(
        kasa_mgr=_fake_kasa_mgr([("10.0.0.1", "Lamp", True)]),
        cache_path=tmp_path / "ui.sqlite",
    )
    runtime.device_state = state
    runtime.discovery_error = None
    with patch.dict(os.environ, {"DOMESTI_API_KEY": "shh"}, clear=False):
        bad = client.get("/v1/ui/state")
        assert bad.status_code == HTTPStatus.UNAUTHORIZED
        ok = client.get("/v1/ui/state", headers={"X-Domesti-Api-Key": "shh"})
        assert ok.status_code == HTTPStatus.OK
        assert ok.json()["families"][0]["devices"][0]["id"] == "10.0.0.1"


def test_get_v1_ui_state_returns_503_with_retry_after_while_discovery_in_progress() -> None:
    client, _app = _client()
    response = client.get("/v1/ui/state")
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.headers.get("Retry-After") == "2"


def test_get_v1_ui_state_appears_in_openapi_schema() -> None:
    client, _app = _client()
    paths = client.get("/openapi.json").json().get("paths", {})
    assert "/v1/ui/state" in paths


def test_ui_state_out_is_a_pydantic_model_with_expected_fields() -> None:
    """Guard against accidental schema rename — the front-end consumes these
    field names verbatim."""

    fields = UIStateOut.model_fields
    assert set(fields.keys()) == {"families", "operator_alert", "presence_notices", "visitor_mode"}
    family_fields = UIFamilyOut.model_fields
    assert set(family_fields.keys()) == {"id", "label", "color", "devices"}
    device_fields = UIDeviceOut.model_fields
    assert set(device_fields.keys()) == {
        "id",
        "family_id",
        "label",
        "kind",
        "state",
        "compact_icon",
        "exclude_from_global",
        "hide_on_mobile",
        "host",
        "identity_details",
        "mac_address",
        "occupancy_readings",
        "stream_favorites",
        "unresponsive",
    }
