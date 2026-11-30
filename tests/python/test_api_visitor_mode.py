"""HTTP tests for the visitor mode routes and the ``visitor_mode`` summary in ``GET /v1/ui/state``."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from pathlib import Path
from unittest.mock import MagicMock, PropertyMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.api.schemas import UIDeviceOut
from app.api.ui_state import build_ui_state
from app.device_enums import DeviceFamilyId, UiDeviceKind
from app.domesti_bot_cli import DeviceManagersState
from app.kasa_device_manager import KasaDeviceManager
from app.server_runtime import runtime
from app.visitor_device_keys import visitor_device_key
from app.visitor_mode_store import load_visitor_mode_state, save_visitor_mode_enabled

_COFFEE_PLUG_ID = "aa:bb:cc:dd:ee:03"
_KITCHEN_LAMP_ID = "aa:bb:cc:dd:ee:01"
_PORCH_ID = "aa:bb:cc:dd:ee:02"
_ROUTE = "/v1/rules/settings/visitor-mode"
_COFFEE_PLUG_KEY = visitor_device_key(DeviceFamilyId.KASA, _COFFEE_PLUG_ID)
_KITCHEN_LAMP_KEY = visitor_device_key(DeviceFamilyId.KASA, _KITCHEN_LAMP_ID)
_PORCH_KEY = visitor_device_key(DeviceFamilyId.KASA, _PORCH_ID)
_SHOWN = [_KITCHEN_LAMP_KEY, _PORCH_KEY, _COFFEE_PLUG_KEY]


def _client(cache_path: Path) -> TestClient:
    args = argparse.Namespace(discovery_cache=str(cache_path), tailwind_token=None)
    return TestClient(create_app(args))


def _device(device_id: str, label: str, *, compact_icon: str) -> UIDeviceOut:
    return UIDeviceOut(
        compact_icon=compact_icon,
        family_id=DeviceFamilyId.KASA.value,
        id=device_id,
        kind=UiDeviceKind.SWITCH.value,
        label=label,
        mac_address=device_id,
        state="off",
    )


def _roster() -> list[UIDeviceOut]:
    return [
        _device(_KITCHEN_LAMP_ID, "Kitchen lamp", compact_icon="lamp"),
        _device(_PORCH_ID, "Porch", compact_icon="room_porch"),
        _device(_COFFEE_PLUG_ID, "Coffee maker", compact_icon="outlet"),
    ]


def test_get_visitor_mode_pre_checks_the_lights_before_anything_is_saved(tmp_path: Path) -> None:
    client = _client(tmp_path / "ui.sqlite")
    with patch("app.api.rules_routes._visitor_mode_roster", return_value=_roster()):
        response = client.get(_ROUTE)
    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert body["enabled"] is False
    assert body["selection_saved"] is False
    assert body["protected_device_count"] == 2
    checked = {row["id"] for row in body["devices"] if row["selected"]}
    assert checked == {_KITCHEN_LAMP_KEY, _PORCH_KEY}


def test_put_visitor_mode_switch_persists_and_keeps_the_selection_unsaved(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    client = _client(cache)
    with patch("app.api.rules_routes._visitor_mode_roster", return_value=_roster()):
        response = client.put(_ROUTE, json={"enabled": True})
    assert response.status_code == HTTPStatus.OK
    assert response.json()["enabled"] is True
    assert response.json()["selection_saved"] is False
    record = load_visitor_mode_state(cache)
    assert record.enabled is True
    assert record.selection_saved is False


def test_put_visitor_mode_switch_off_still_saves_when_the_roster_cannot_be_read(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    client = _client(cache)
    with (
        patch.object(runtime, "device_state", MagicMock()),
        patch("app.api.rules_routes.build_ui_state", side_effect=RuntimeError("Sonos roster unreadable")),
    ):
        response = client.put(_ROUTE, json={"enabled": False})
    assert response.status_code == HTTPStatus.OK
    assert response.json()["enabled"] is False
    assert load_visitor_mode_state(cache).enabled is False


def test_put_visitor_mode_selection_before_discovery_is_a_conflict(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    client = _client(cache)
    with patch.object(runtime, "device_state", None):
        response = client.put(_ROUTE, json={"selected_device_ids": [], "shown_device_ids": _SHOWN})
    assert response.status_code == HTTPStatus.CONFLICT
    assert load_visitor_mode_state(cache).selection_saved is False


def test_put_visitor_mode_switch_before_discovery_is_accepted(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    client = _client(cache)
    with patch.object(runtime, "device_state", None):
        response = client.put(_ROUTE, json={"enabled": True})
    assert response.status_code == HTTPStatus.OK
    assert load_visitor_mode_state(cache).enabled is True


def test_put_visitor_mode_selection_is_saved_and_returned(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    client = _client(cache)
    with (
        patch("app.api.rules_routes._visitor_mode_roster", return_value=_roster()),
        patch.object(runtime, "device_state", MagicMock()),
    ):
        saved = client.put(_ROUTE, json={"selected_device_ids": [_COFFEE_PLUG_KEY], "shown_device_ids": _SHOWN})
        again = client.get(_ROUTE)
    assert saved.status_code == HTTPStatus.OK
    for body in (saved.json(), again.json()):
        assert body["selection_saved"] is True
        assert {row["id"] for row in body["devices"] if row["selected"]} == {_COFFEE_PLUG_KEY}
        assert body["enabled"] is False
    assert load_visitor_mode_state(cache).known_device_ids == {_KITCHEN_LAMP_KEY, _PORCH_KEY, _COFFEE_PLUG_KEY}


def test_put_visitor_mode_switch_leaves_a_saved_selection_alone(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    client = _client(cache)
    with (
        patch("app.api.rules_routes._visitor_mode_roster", return_value=_roster()),
        patch.object(runtime, "device_state", MagicMock()),
    ):
        client.put(_ROUTE, json={"selected_device_ids": [_PORCH_KEY], "shown_device_ids": _SHOWN})
        response = client.put(_ROUTE, json={"enabled": True})
    body = response.json()
    assert body["enabled"] is True
    assert {row["id"] for row in body["devices"] if row["selected"]} == {_PORCH_KEY}


def test_put_visitor_mode_rejects_a_bare_mac_selection(tmp_path: Path) -> None:
    client = _client(tmp_path / "ui.sqlite")
    with (
        patch("app.api.rules_routes._visitor_mode_roster", return_value=_roster()),
        patch.object(runtime, "device_state", MagicMock()),
    ):
        response = client.put(_ROUTE, json={"selected_device_ids": [_PORCH_ID], "shown_device_ids": _SHOWN})
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert _PORCH_ID not in response.text


def test_put_visitor_mode_rejects_an_empty_body_without_echoing_input(tmp_path: Path) -> None:
    client = _client(tmp_path / "ui.sqlite")
    response = client.put(_ROUTE, json={})
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert all(set(item) <= {"type", "loc", "msg"} for item in response.json()["detail"])


def test_ui_state_reports_visitor_mode_and_the_protected_count(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    kasa = MagicMock(spec=KasaDeviceManager)
    type(kasa).switches = PropertyMock(return_value=())
    state = DeviceManagersState(
        kasa_mgr=kasa,
        sonos_mgr=None,
        tailwind_mgr=None,
        androidtv_mgr=None,
        ep1_mgr=None,
        vizio_mgr=None,
        cache_path=cache,
        args=argparse.Namespace(),
    )
    with patch("app.api.ui_state._kasa_devices", return_value=_roster()):
        ui_state = build_ui_state(state, cache_path=cache)
    assert ui_state.visitor_mode.enabled is True
    assert ui_state.visitor_mode.protected_device_count == 2


def test_ui_state_shows_visitor_mode_off_without_a_discovery_cache() -> None:
    kasa = MagicMock(spec=KasaDeviceManager)
    type(kasa).switches = PropertyMock(return_value=())
    state = DeviceManagersState(
        kasa_mgr=kasa,
        sonos_mgr=None,
        tailwind_mgr=None,
        androidtv_mgr=None,
        ep1_mgr=None,
        vizio_mgr=None,
        cache_path=None,
        args=argparse.Namespace(),
    )
    ui_state = build_ui_state(state, cache_path=None)
    assert ui_state.visitor_mode.enabled is False
    assert ui_state.visitor_mode.protected_device_count == 0


def test_ui_state_route_carries_the_visitor_mode_summary(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    kasa = MagicMock(spec=KasaDeviceManager)
    type(kasa).switches = PropertyMock(return_value=())
    state = DeviceManagersState(
        kasa_mgr=kasa,
        sonos_mgr=None,
        tailwind_mgr=None,
        androidtv_mgr=None,
        ep1_mgr=None,
        vizio_mgr=None,
        cache_path=cache,
        args=argparse.Namespace(),
    )
    client = _client(cache)
    with (
        patch.object(runtime, "device_state", state),
        patch.object(runtime, "discovery_error", None),
        patch("app.api.ui_state._kasa_devices", return_value=_roster()),
    ):
        response = client.get("/v1/ui/state")
    assert response.status_code == HTTPStatus.OK
    assert response.json()["visitor_mode"] == {"enabled": True, "protected_device_count": 2}


@pytest.mark.asyncio
async def test_visitor_mode_route_is_served_through_the_asgi_app_with_httpx_async_client(tmp_path: Path) -> None:
    cache = tmp_path / "ui.sqlite"
    app = create_app(argparse.Namespace(discovery_cache=str(cache), tailwind_token=None))
    with (
        patch("app.api.rules_routes._visitor_mode_roster", return_value=_roster()),
        patch.object(runtime, "device_state", MagicMock()),
    ):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            saved = await client.put(_ROUTE, json={"selected_device_ids": [_PORCH_KEY], "shown_device_ids": _SHOWN})
            read = await client.get(_ROUTE)
    assert saved.status_code == HTTPStatus.OK
    assert read.status_code == HTTPStatus.OK
    assert {row["id"] for row in read.json()["devices"] if row["selected"]} == {_PORCH_KEY}
