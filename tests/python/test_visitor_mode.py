"""Hermetic tests for visitor mode: selection logic, store, dispatch gate and email copy."""

from __future__ import annotations

import argparse
import contextlib
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from app.api.schemas import (
    RuleConditionsOut,
    RuleDeviceActionOut,
    RuleOut,
    UIDeviceOut,
    UIFamilyOut,
    UIStateOut,
    VisitorModeSettingsIn,
)
from app.device_enums import (
    DeviceFamilyId,
    RuleActionDirection,
    RuleActionSkipReason,
    RuleDeviceActionType,
    RuleTrigger,
    UiDeviceKind,
)
from app.domesti_bot_cli import DeviceManagersState
from app.kasa_device_manager import KasaDeviceManager
from app.rule_actions import dispatch_rule_device_actions
from app.rule_device_action_outcome import RuleDeviceActionOutcome
from app.rule_notification import (
    RULE_FIRE_VISITOR_MODE_LINK_LABEL,
    RULE_FIRE_VISITOR_MODE_NOTE,
    RULE_FIRE_VISITOR_MODE_SKIPPED_TEMPLATE,
    build_rule_notification_bodies,
    format_completed_at_local,
    format_device_action_outcome_line,
)
from app.visitor_device_keys import visitor_device_key
from app.visitor_mode import (
    VISITOR_MODE_SKIP_STATUS_TEMPLATE,
    VISITOR_MODE_SKIP_STATUS_VERB_TEMPLATE,
    build_ui_visitor_mode,
    build_visitor_mode_gate,
    build_visitor_mode_settings,
    default_light_device_ids,
    effective_selection,
    is_light_like_device,
    load_visitor_mode_gate,
    new_light_device_ids,
    normalize_visitor_device_id,
    restored_visitor_skip_actions,
    save_visitor_mode_update,
    selectable_devices,
    visitor_skip_status_detail,
)
from app.visitor_mode_store import (
    VisitorModeStateRecord,
    load_visitor_mode_state,
    save_visitor_mode_enabled,
    save_visitor_mode_selection,
)
from app.visitor_mode_store import save_visitor_mode_update as store_save_update

# A Tailwind door id is its hub MAC and door id, as the live roster reports it.
_GARAGE_DOOR_ID = "aa:bb:cc:dd:ee:10:1"
_KITCHEN_LAMP_ID = "aa:bb:cc:dd:ee:01"
_PORCH_ID = "aa:bb:cc:dd:ee:02"
_COFFEE_PLUG_ID = "aa:bb:cc:dd:ee:03"
_SPEAKER_ID = "aa:bb:cc:dd:ee:20"
_SENSOR_ID = "aa:bb:cc:dd:ee:30"

# Selections, known ids and checklist rows hold family-qualified keys (``family:mac``).
_COFFEE_PLUG_KEY = visitor_device_key(DeviceFamilyId.KASA, _COFFEE_PLUG_ID)
_GARAGE_DOOR_KEY = visitor_device_key(DeviceFamilyId.TAILWIND, _GARAGE_DOOR_ID)
_KITCHEN_LAMP_KEY = visitor_device_key(DeviceFamilyId.KASA, _KITCHEN_LAMP_ID)
_PORCH_KEY = visitor_device_key(DeviceFamilyId.KASA, _PORCH_ID)
_SENSOR_KEY = visitor_device_key(DeviceFamilyId.EP1, _SENSOR_ID)
_SPEAKER_KEY = visitor_device_key(DeviceFamilyId.SONOS, _SPEAKER_ID)

# Independent of ``RuleDeviceActionType.direction``: the design table.
_EXPECTED_DIRECTION = {
    RuleDeviceActionType.CLOSE: RuleActionDirection.OFF,
    RuleDeviceActionType.OPEN: RuleActionDirection.ON,
    RuleDeviceActionType.PAUSE: RuleActionDirection.OFF,
    RuleDeviceActionType.RESUME: RuleActionDirection.ON,
    RuleDeviceActionType.TURN_OFF: RuleActionDirection.OFF,
    RuleDeviceActionType.TURN_ON: RuleActionDirection.ON,
}


def _device(
    device_id: str,
    label: str,
    *,
    compact_icon: str = "bulb",
    family_id: DeviceFamilyId = DeviceFamilyId.KASA,
    kind: UiDeviceKind = UiDeviceKind.SWITCH,
) -> UIDeviceOut:
    return UIDeviceOut(
        compact_icon=compact_icon,
        family_id=family_id.value,
        id=device_id,
        kind=kind.value,
        label=label,
        mac_address=device_id,
        state="off",
    )


def _roster() -> list[UIDeviceOut]:
    return [
        _device(_KITCHEN_LAMP_ID, "Kitchen lamp", compact_icon="lamp"),
        _device(_PORCH_ID, "Porch", compact_icon="room_porch"),
        _device(_COFFEE_PLUG_ID, "Coffee maker", compact_icon="outlet"),
        _device(
            _SPEAKER_ID,
            "Living room",
            compact_icon="speaker",
            family_id=DeviceFamilyId.SONOS,
            kind=UiDeviceKind.SPEAKER,
        ),
        _device(
            _GARAGE_DOOR_ID,
            "Garage door",
            compact_icon="garage",
            family_id=DeviceFamilyId.TAILWIND,
            kind=UiDeviceKind.DOOR,
        ),
        _device(
            _SENSOR_ID,
            "Hall sensor",
            compact_icon="occupancy",
            family_id=DeviceFamilyId.EP1,
            kind=UiDeviceKind.OCCUPANCY,
        ),
    ]


def _shown_keys() -> list[str]:
    """The checklist rows: every roster device except the sensor, which the checklist never lists."""
    return [key for key in (visitor_device_key(d.family_id, d.id) for d in _roster()) if key != _SENSOR_KEY]


def _record(
    *,
    enabled: bool = True,
    known: frozenset[str] = frozenset(),
    selected: frozenset[str] = frozenset(),
    selection_saved: bool = False,
) -> VisitorModeStateRecord:
    return VisitorModeStateRecord(
        enabled=enabled,
        known_device_ids=known,
        selected_device_ids=selected,
        selection_saved=selection_saved,
        updated_at=None,
    )


def _action(
    device_id: str, action: RuleDeviceActionType, *, family: DeviceFamilyId = DeviceFamilyId.KASA
) -> RuleDeviceActionOut:
    return RuleDeviceActionOut(action=action, device_id=device_id, family_id=family)


class _FakeKasa:
    def __init__(self, host: str, mac: str, label: str, *, is_on: bool) -> None:
        self._kDevice = MagicMock()
        self._kDevice.host = host
        self.host = host
        self.identifier = host
        self.mac_address = mac
        self.preferred_label = label
        self.calls: list[str] = []
        self._is_on = is_on

    @property
    def is_on(self) -> bool:
        return self._is_on

    async def turn_off(self) -> None:
        self.calls.append("off")
        self._is_on = False

    async def turn_on(self) -> None:
        self.calls.append("on")
        self._is_on = True


def _device_state(devices: list[_FakeKasa], *, cache_path: Path | None) -> DeviceManagersState:
    mgr = MagicMock(spec=KasaDeviceManager)
    mgr.switches = tuple(devices)
    mgr.get_device_by_alias.return_value = None
    return DeviceManagersState(
        kasa_mgr=mgr,
        sonos_mgr=None,
        tailwind_mgr=None,
        androidtv_mgr=None,
        ep1_mgr=None,
        vizio_mgr=None,
        cache_path=cache_path,
        args=argparse.Namespace(),
    )


def _ui_state(devices: list[UIDeviceOut]) -> UIStateOut:
    return UIStateOut(families=[UIFamilyOut(id="kasa", label="Kasa", color="#3B82F6", devices=devices)])


def _outcome(
    *,
    action: RuleDeviceActionType = RuleDeviceActionType.TURN_OFF,
    skipped: bool = True,
) -> RuleDeviceActionOutcome:
    return RuleDeviceActionOutcome(
        action=action,
        after_state="on",
        before_state="on",
        completed_at=1_700_000_000.0,
        device_id=_KITCHEN_LAMP_ID,
        display_name="Kitchen lamp",
        error=None,
        family_id=DeviceFamilyId.KASA,
        probable=False,
        skipped_reason=RuleActionSkipReason.VISITOR_MODE if skipped else None,
        succeeded=not skipped,
    )


def _rule() -> RuleOut:
    return RuleOut(
        conditions=RuleConditionsOut(all=[]),
        cooldown_s=0,
        device_actions=[],
        enabled=True,
        id="evening-off",
        label="Evening off",
        min_location_accuracy_m=50,
        notification_emails=["ops@example.com"],
        notify_on_fire=True,
        triggers=[RuleTrigger.EDGE_TRUE],
    )


@pytest.mark.parametrize("action_type", list(RuleDeviceActionType))
def test_every_rule_device_action_type_has_the_designed_direction(action_type: RuleDeviceActionType) -> None:
    assert action_type.direction() == _EXPECTED_DIRECTION[action_type]


def test_direction_table_covers_every_rule_device_action_type() -> None:
    assert set(_EXPECTED_DIRECTION) == set(RuleDeviceActionType)


def test_light_like_device_accepts_lighting_and_room_icons_on_kasa_switches() -> None:
    roster = {device.id: device for device in _roster()}
    assert is_light_like_device(roster[_KITCHEN_LAMP_ID])
    assert is_light_like_device(roster[_PORCH_ID])


def test_light_like_device_rejects_outlets_other_families_and_sensors() -> None:
    roster = {device.id: device for device in _roster()}
    assert not is_light_like_device(roster[_COFFEE_PLUG_ID])
    assert not is_light_like_device(roster[_SPEAKER_ID])
    assert not is_light_like_device(roster[_GARAGE_DOOR_ID])
    assert not is_light_like_device(roster[_SENSOR_ID])


def test_light_like_device_rejects_a_kasa_fan() -> None:
    assert not is_light_like_device(_device("aa:bb:cc:dd:ee:04", "Bedroom fan", compact_icon="fan"))


def test_selectable_devices_drops_occupancy_sensors() -> None:
    ids = {device.id for device in selectable_devices(_roster())}
    assert _SENSOR_ID not in ids
    assert {_KITCHEN_LAMP_ID, _GARAGE_DOOR_ID, _SPEAKER_ID} <= ids


def test_default_selection_is_the_lights_before_a_selection_is_saved() -> None:
    assert effective_selection(_record(), _roster()) == {_KITCHEN_LAMP_KEY, _PORCH_KEY}
    assert default_light_device_ids(_roster()) == {_KITCHEN_LAMP_KEY, _PORCH_KEY}


def test_saved_selection_is_authoritative_over_the_light_default() -> None:
    record = _record(
        known=frozenset(visitor_device_key(device.family_id, device.id) for device in _roster()),
        selected=frozenset({_COFFEE_PLUG_KEY}),
        selection_saved=True,
    )
    assert effective_selection(record, _roster()) == {_COFFEE_PLUG_KEY}


def test_a_light_discovered_after_the_selection_was_saved_joins_the_selection_as_new() -> None:
    known = frozenset({_KITCHEN_LAMP_KEY, _COFFEE_PLUG_KEY})
    record = _record(known=known, selected=frozenset({_KITCHEN_LAMP_KEY}), selection_saved=True)
    assert effective_selection(record, _roster()) == {_KITCHEN_LAMP_KEY, _PORCH_KEY}
    assert new_light_device_ids(record, _roster()) == {_PORCH_KEY}


def test_a_light_the_operator_unchecked_is_not_re_added() -> None:
    known = frozenset(visitor_device_key(device.family_id, device.id) for device in _roster())
    record = _record(known=known, selected=frozenset({_KITCHEN_LAMP_KEY}), selection_saved=True)
    assert effective_selection(record, _roster()) == {_KITCHEN_LAMP_KEY}
    assert new_light_device_ids(record, _roster()) == frozenset()


def test_a_non_light_discovered_later_is_not_added() -> None:
    record = _record(
        known=frozenset({_KITCHEN_LAMP_KEY}), selected=frozenset({_KITCHEN_LAMP_KEY}), selection_saved=True
    )
    assert _COFFEE_PLUG_KEY not in effective_selection(record, _roster())


def test_normalize_visitor_device_id_trims_and_lowercases() -> None:
    assert normalize_visitor_device_id("  AA:BB:CC:DD:EE:01 ") == _KITCHEN_LAMP_ID


def test_settings_lists_every_selectable_device_with_the_lights_pre_checked() -> None:
    settings = build_visitor_mode_settings(_record(), _roster())
    assert [row.id for row in settings.devices] == [
        _KITCHEN_LAMP_KEY,
        _PORCH_KEY,
        _COFFEE_PLUG_KEY,
        _SPEAKER_KEY,
        _GARAGE_DOOR_KEY,
    ]
    assert {row.id for row in settings.devices if row.selected} == {_KITCHEN_LAMP_KEY, _PORCH_KEY}
    assert {row.id for row in settings.devices if row.is_light} == {_KITCHEN_LAMP_KEY, _PORCH_KEY}
    assert settings.selection_saved is False
    assert settings.protected_device_count == 2


def test_settings_marks_new_lights_and_keeps_unavailable_saved_ids_checked() -> None:
    gone_id = "aa:bb:cc:dd:ee:99"
    gone_key = visitor_device_key(DeviceFamilyId.KASA, gone_id)
    record = _record(
        known=frozenset({_KITCHEN_LAMP_KEY, _COFFEE_PLUG_KEY}),
        selected=frozenset({_KITCHEN_LAMP_KEY, gone_key}),
        selection_saved=True,
    )
    settings = build_visitor_mode_settings(record, _roster())
    rows = {row.id: row for row in settings.devices}
    assert rows[_PORCH_KEY].is_new is True
    assert rows[_PORCH_KEY].selected is True
    assert rows[_KITCHEN_LAMP_KEY].is_new is False
    assert rows[gone_key].available is False
    assert rows[gone_key].selected is True
    assert rows[gone_key].label == gone_id
    assert settings.protected_device_count == 2


def test_ui_summary_reports_the_switch_and_live_protected_count() -> None:
    summary = build_ui_visitor_mode(_record(enabled=True), _roster())
    assert summary.enabled is True
    assert summary.protected_device_count == 2
    assert build_ui_visitor_mode(_record(enabled=False), _roster()).enabled is False


def test_gate_skips_only_off_direction_actions_on_selected_devices() -> None:
    gate = build_visitor_mode_gate(_roster(), frozenset({_KITCHEN_LAMP_KEY, _GARAGE_DOOR_KEY}))
    assert gate.skips(_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF))
    assert gate.skips(_action(_GARAGE_DOOR_ID, RuleDeviceActionType.CLOSE, family=DeviceFamilyId.TAILWIND))
    assert not gate.skips(_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_ON))
    assert not gate.skips(_action(_GARAGE_DOOR_ID, RuleDeviceActionType.OPEN, family=DeviceFamilyId.TAILWIND))
    assert not gate.skips(_action(_COFFEE_PLUG_ID, RuleDeviceActionType.TURN_OFF))


def test_gate_matches_ids_case_insensitively_and_resolves_labels() -> None:
    gate = build_visitor_mode_gate(_roster(), frozenset({_KITCHEN_LAMP_KEY}))
    assert gate.skips(_action(_KITCHEN_LAMP_ID.upper(), RuleDeviceActionType.TURN_OFF))
    assert gate.skips(_action("Kitchen lamp", RuleDeviceActionType.TURN_OFF))


def test_gate_resolves_labels_only_within_the_action_family() -> None:
    gate = build_visitor_mode_gate(_roster(), frozenset({_SPEAKER_KEY}))
    assert not gate.skips(_action("Living room", RuleDeviceActionType.TURN_OFF, family=DeviceFamilyId.KASA))
    assert gate.skips(_action("Living room", RuleDeviceActionType.PAUSE, family=DeviceFamilyId.SONOS))


def test_gate_skips_an_ambiguous_label_when_any_device_with_it_is_selected() -> None:
    roster = [
        _device(_PORCH_ID, "Porch"),
        _device(_COFFEE_PLUG_ID, "Porch"),
    ]
    gate = build_visitor_mode_gate(roster, frozenset({_PORCH_KEY}))
    assert gate.skips(_action("Porch", RuleDeviceActionType.TURN_OFF))


def test_gate_resolves_a_roster_host_to_its_device_so_an_unselected_plug_still_runs() -> None:
    roster = [
        _device(_KITCHEN_LAMP_ID, "Kitchen lamp"),
        _device(_COFFEE_PLUG_ID, "Coffee maker").model_copy(update={"host": "192.168.1.50"}),
    ]
    gate = build_visitor_mode_gate(roster, frozenset({_KITCHEN_LAMP_KEY}))
    assert not gate.skips(_action("192.168.1.50", RuleDeviceActionType.TURN_OFF))
    assert not gate.skips(_action("Coffee maker", RuleDeviceActionType.TURN_OFF))


def test_gate_fails_closed_on_an_unknown_name_in_a_protected_family() -> None:
    # A Kasa host or other backend alias that the roster does not list might be a protected plug.
    gate = build_visitor_mode_gate(_roster(), frozenset({_KITCHEN_LAMP_KEY}))
    assert gate.skips(_action("192.168.1.50", RuleDeviceActionType.TURN_OFF))
    assert not gate.skips(_action("192.168.1.50", RuleDeviceActionType.TURN_ON))


def test_gate_lets_an_unknown_name_through_when_its_family_has_no_protected_device() -> None:
    gate = build_visitor_mode_gate(_roster(), frozenset({_KITCHEN_LAMP_KEY}))
    assert not gate.skips(_action("unknown-sensor", RuleDeviceActionType.CLOSE, family=DeviceFamilyId.TAILWIND))


def test_gate_does_not_skip_a_roster_device_that_is_not_selected_in_a_protected_family() -> None:
    gate = build_visitor_mode_gate(_roster(), frozenset({_KITCHEN_LAMP_KEY}))
    assert not gate.skips(_action("Porch", RuleDeviceActionType.TURN_OFF))


def test_load_gate_fails_closed_when_the_roster_cannot_be_read(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)

    def broken_provider() -> list[UIDeviceOut]:
        raise RuntimeError("sonos manager not ready")

    gate = load_visitor_mode_gate(cache, broken_provider)
    assert gate is not None
    assert gate.skips(_action(_COFFEE_PLUG_ID, RuleDeviceActionType.TURN_OFF))
    assert gate.skips(_action(_GARAGE_DOOR_ID, RuleDeviceActionType.CLOSE, family=DeviceFamilyId.TAILWIND))
    assert not gate.skips(_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_ON))


def test_summary_counts_every_live_device_when_the_stored_selection_is_unreadable() -> None:
    record = VisitorModeStateRecord(
        enabled=True,
        known_device_ids=frozenset(),
        selected_device_ids=frozenset(),
        selection_saved=True,
        updated_at=None,
        selection_unreadable=True,
    )
    summary = build_ui_visitor_mode(record, _roster())
    assert summary.protected_device_count == len(selectable_devices(_roster()))


def test_gate_protects_everything_when_the_stored_selection_is_unreadable(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    save_visitor_mode_selection(
        cache,
        known_device_ids=[_KITCHEN_LAMP_KEY],
        selected_device_ids=[_KITCHEN_LAMP_KEY],
    )
    with contextlib.closing(sqlite3.connect(cache)) as conn:
        conn.execute("UPDATE visitor_mode_state SET selected_device_ids_json = 'not json'")
        conn.commit()
    gate = load_visitor_mode_gate(cache, _roster)
    assert gate is not None
    assert gate.skips(_action(_COFFEE_PLUG_ID, RuleDeviceActionType.TURN_OFF))
    assert not gate.skips(_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_ON))


def test_load_gate_is_none_when_visitor_mode_is_off_and_reads_no_roster(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    roster_reads: list[int] = []

    def provider() -> list[UIDeviceOut]:
        roster_reads.append(1)
        return _roster()

    assert load_visitor_mode_gate(cache, provider) is None
    assert roster_reads == []
    assert load_visitor_mode_gate(None, provider) is None


def test_load_gate_uses_the_light_default_when_enabled_without_a_saved_selection(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    gate = load_visitor_mode_gate(cache, _roster)
    assert gate is not None
    assert gate.selected_device_ids == {_KITCHEN_LAMP_KEY, _PORCH_KEY}


def test_store_defaults_describe_an_untouched_mode(tmp_path: Path) -> None:
    record = load_visitor_mode_state(tmp_path / "cache.sqlite")
    assert record.enabled is False
    assert record.selection_saved is False
    assert record.selected_device_ids == frozenset()
    assert record.known_device_ids == frozenset()
    assert record.updated_at is None


def test_store_round_trips_selection_and_known_ids_across_connections(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_selection(
        cache,
        known_device_ids=[_KITCHEN_LAMP_KEY, _COFFEE_PLUG_KEY],
        selected_device_ids=[_KITCHEN_LAMP_KEY],
    )
    record = load_visitor_mode_state(cache)
    assert record.selection_saved is True
    assert record.selected_device_ids == {_KITCHEN_LAMP_KEY}
    assert record.known_device_ids == {_KITCHEN_LAMP_KEY, _COFFEE_PLUG_KEY}
    assert record.enabled is False
    assert record.updated_at is not None


def test_store_applies_switch_and_selection_in_one_write(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    store_save_update(
        cache,
        enabled=True,
        known_device_ids=[_PORCH_KEY],
        selected_device_ids=[_PORCH_KEY],
    )
    record = load_visitor_mode_state(cache)
    assert record.enabled is True
    assert record.selection_saved is True
    assert record.selected_device_ids == {_PORCH_KEY}


def test_store_refuses_a_selection_without_the_known_ids(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Expected known_device_ids"):
        store_save_update(tmp_path / "cache.sqlite", selected_device_ids=[_PORCH_KEY])


def test_store_enabling_leaves_the_saved_selection_untouched(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_selection(cache, known_device_ids=[_PORCH_KEY], selected_device_ids=[_PORCH_KEY])
    save_visitor_mode_enabled(cache, enabled=True)
    record = load_visitor_mode_state(cache)
    assert record.enabled is True
    assert record.selected_device_ids == {_PORCH_KEY}
    save_visitor_mode_enabled(cache, enabled=False)
    assert load_visitor_mode_state(cache).enabled is False
    assert load_visitor_mode_state(cache).selected_device_ids == {_PORCH_KEY}


def test_save_update_records_every_shown_row_as_known(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_update(
        cache,
        VisitorModeSettingsIn(selected_device_ids=[_KITCHEN_LAMP_KEY.upper()], shown_device_ids=_shown_keys()),
    )
    record = load_visitor_mode_state(cache)
    assert record.selected_device_ids == {_KITCHEN_LAMP_KEY}
    assert {_KITCHEN_LAMP_KEY, _PORCH_KEY, _COFFEE_PLUG_KEY, _SPEAKER_KEY, _GARAGE_DOOR_KEY} <= record.known_device_ids
    assert _SENSOR_KEY not in record.known_device_ids
    assert record.enabled is False


def test_save_update_with_only_the_switch_does_not_save_a_selection(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_update(cache, VisitorModeSettingsIn(enabled=True))
    record = load_visitor_mode_state(cache)
    assert record.enabled is True
    assert record.selection_saved is False


def test_settings_in_requires_a_field() -> None:
    with pytest.raises(ValueError, match="Expected enabled or selected_device_ids, got neither"):
        VisitorModeSettingsIn()


@pytest.mark.asyncio
async def test_dispatch_skips_a_turn_off_on_a_protected_light_and_leaves_it_on(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    lamp = _FakeKasa("192.168.1.10", _KITCHEN_LAMP_ID, "Kitchen lamp", is_on=True)
    state = _device_state([lamp], cache_path=cache)
    with patch("app.rule_actions.build_ui_state", return_value=_ui_state(_roster())):
        result = await dispatch_rule_device_actions(
            state,
            [_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF)],
        )
    assert lamp.calls == []
    assert result.errors == ()
    assert len(result.action_outcomes) == 1
    outcome = result.action_outcomes[0]
    assert outcome.skipped_reason == RuleActionSkipReason.VISITOR_MODE
    assert outcome.succeeded is False
    assert outcome.error is None
    assert outcome.before_state == "on"
    assert outcome.after_state == "on"


@pytest.mark.asyncio
async def test_dispatch_still_turns_a_protected_light_on_and_turns_off_an_unprotected_device(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    lamp = _FakeKasa("192.168.1.10", _KITCHEN_LAMP_ID, "Kitchen lamp", is_on=False)
    plug = _FakeKasa("192.168.1.11", _COFFEE_PLUG_ID, "Coffee maker", is_on=True)
    state = _device_state([lamp, plug], cache_path=cache)
    with patch("app.rule_actions.build_ui_state", return_value=_ui_state(_roster())):
        result = await dispatch_rule_device_actions(
            state,
            [
                _action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_ON),
                _action(_COFFEE_PLUG_ID, RuleDeviceActionType.TURN_OFF),
            ],
        )
    assert lamp.calls == ["on"]
    assert plug.calls == ["off"]
    assert [outcome.skipped_reason for outcome in result.action_outcomes] == [None, None]


@pytest.mark.asyncio
async def test_dispatch_handles_a_mixed_rule_per_action(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    lamp = _FakeKasa("192.168.1.10", _KITCHEN_LAMP_ID, "Kitchen lamp", is_on=True)
    porch = _FakeKasa("192.168.1.12", _PORCH_ID, "Porch", is_on=False)
    plug = _FakeKasa("192.168.1.11", _COFFEE_PLUG_ID, "Coffee maker", is_on=True)
    state = _device_state([lamp, porch, plug], cache_path=cache)
    with patch("app.rule_actions.build_ui_state", return_value=_ui_state(_roster())):
        result = await dispatch_rule_device_actions(
            state,
            [
                _action(_PORCH_ID, RuleDeviceActionType.TURN_ON),
                _action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF),
                _action(_COFFEE_PLUG_ID, RuleDeviceActionType.TURN_OFF),
            ],
        )
    assert porch.calls == ["on"]
    assert lamp.calls == []
    assert plug.calls == ["off"]
    assert [outcome.skipped_reason for outcome in result.action_outcomes] == [
        None,
        RuleActionSkipReason.VISITOR_MODE,
        None,
    ]
    assert result.errors == ()


@pytest.mark.asyncio
async def test_dispatch_runs_turn_off_when_visitor_mode_is_off(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    lamp = _FakeKasa("192.168.1.10", _KITCHEN_LAMP_ID, "Kitchen lamp", is_on=True)
    state = _device_state([lamp], cache_path=cache)
    result = await dispatch_rule_device_actions(
        state,
        [_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF)],
    )
    assert lamp.calls == ["off"]
    assert result.action_outcomes[0].skipped_reason is None


@pytest.mark.asyncio
async def test_dispatch_runs_turn_off_when_there_is_no_discovery_cache() -> None:
    lamp = _FakeKasa("192.168.1.10", _KITCHEN_LAMP_ID, "Kitchen lamp", is_on=True)
    state = _device_state([lamp], cache_path=None)
    await dispatch_rule_device_actions(state, [_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF)])
    assert lamp.calls == ["off"]


@pytest.mark.asyncio
async def test_visitor_mode_switched_on_during_a_batch_protects_the_rest_of_it(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=False)
    porch = _FakeKasa("192.168.1.11", _PORCH_ID, "Porch", is_on=True)
    lamp = _FakeKasa("192.168.1.10", _KITCHEN_LAMP_ID, "Kitchen lamp", is_on=True)
    state = _device_state([porch, lamp], cache_path=cache)

    async def dispatch(_state: DeviceManagersState, action: RuleDeviceActionOut) -> None:
        if action.device_id == _PORCH_ID:
            save_visitor_mode_enabled(cache, enabled=True)

    with patch("app.rule_actions.dispatch_device_action", side_effect=dispatch):
        result = await dispatch_rule_device_actions(
            state,
            [
                _action(_PORCH_ID, RuleDeviceActionType.TURN_OFF),
                _action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF),
            ],
        )
    assert result.action_outcomes[0].skipped_reason is None
    assert result.action_outcomes[1].skipped_reason == RuleActionSkipReason.VISITOR_MODE


async def test_dispatch_fails_closed_when_the_roster_cannot_be_read(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    lamp = _FakeKasa("192.168.1.10", _KITCHEN_LAMP_ID, "Kitchen lamp", is_on=True)
    state = _device_state([lamp], cache_path=cache)
    with patch("app.rule_actions.build_ui_state", side_effect=RuntimeError("roster unavailable")):
        result = await dispatch_rule_device_actions(state, [_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF)])
    assert lamp.calls == []
    assert result.action_outcomes[0].skipped_reason == RuleActionSkipReason.VISITOR_MODE


def test_outcome_json_round_trips_the_skip_reason_and_reads_old_payloads() -> None:
    outcome = _outcome()
    restored = RuleDeviceActionOutcome.from_json_dict(outcome.to_json_dict())
    assert restored == outcome
    legacy = outcome.to_json_dict()
    del legacy["skipped_reason"]
    assert RuleDeviceActionOutcome.from_json_dict(legacy).skipped_reason is None


def test_skip_status_detail_names_the_skipped_actions_only() -> None:
    detail = visitor_skip_status_detail([_outcome(), _outcome(skipped=False)])
    expected_part = VISITOR_MODE_SKIP_STATUS_VERB_TEMPLATE.format(
        device=f"Kitchen lamp ({_KITCHEN_LAMP_ID})",
        verb=RuleDeviceActionType.TURN_OFF.display_label(),
    )
    assert detail == VISITOR_MODE_SKIP_STATUS_TEMPLATE.format(actions=expected_part)
    assert visitor_skip_status_detail([_outcome(skipped=False)]) is None


def test_outcome_line_says_the_action_was_skipped_because_of_visitor_mode() -> None:
    line = format_device_action_outcome_line(_outcome())
    assert line == RULE_FIRE_VISITOR_MODE_SKIPPED_TEMPLATE.format(
        device=f"Kitchen lamp ({_KITCHEN_LAMP_ID})",
        family="Kasa",
        verb=RuleDeviceActionType.TURN_OFF.display_label(),
        when=format_completed_at_local(1_700_000_000.0),
    )


def test_notification_bodies_explain_the_skip_when_visitor_mode_kept_a_device_on(tmp_path: Path) -> None:
    plain, html = build_rule_notification_bodies(
        _rule(),
        cache_path=None,
        device_action_outcomes=(_outcome(),),
    )
    assert RULE_FIRE_VISITOR_MODE_NOTE in plain
    assert RULE_FIRE_VISITOR_MODE_NOTE in html
    assert "Sent by: domesti-bot" in plain


def test_notification_bodies_omit_the_visitor_note_when_nothing_was_skipped() -> None:
    plain, html = build_rule_notification_bodies(
        _rule(),
        cache_path=None,
        device_action_outcomes=(_outcome(skipped=False),),
    )
    assert RULE_FIRE_VISITOR_MODE_NOTE not in plain
    assert RULE_FIRE_VISITOR_MODE_NOTE not in html


def test_notification_bodies_link_to_the_visitor_mode_panel_when_the_instance_url_is_known(tmp_path: Path) -> None:
    with patch(
        "app.rule_notification.automations_visitor_mode_url",
        return_value="https://domesti.example.com/#/automations/visitor",
    ):
        plain, html = build_rule_notification_bodies(
            _rule(),
            cache_path=tmp_path / "cache.sqlite",
            device_action_outcomes=(_outcome(),),
        )
    assert f"{RULE_FIRE_VISITOR_MODE_LINK_LABEL}: https://domesti.example.com/#/automations/visitor" in plain
    assert 'href="https://domesti.example.com/#/automations/visitor"' in html


def test_gate_ignores_a_same_id_device_in_another_family() -> None:
    # A Kasa lamp is selected; an EP1 device reports the same id but is not. Its family holds another
    # selected device, so the EP1 action is checked against the EP1 key and runs.
    ep1_same_id = _device(_KITCHEN_LAMP_ID, "Hall sensor", family_id=DeviceFamilyId.EP1, kind=UiDeviceKind.SWITCH)
    ep1_selected = _device(_PORCH_ID, "Porch", family_id=DeviceFamilyId.EP1, kind=UiDeviceKind.SWITCH)
    roster = [_device(_KITCHEN_LAMP_ID, "Kitchen lamp"), ep1_same_id, ep1_selected]
    gate = build_visitor_mode_gate(roster, frozenset({_KITCHEN_LAMP_KEY, visitor_device_key("ep1", _PORCH_ID)}))
    assert gate.skips(_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF))
    assert not gate.skips(_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF, family=DeviceFamilyId.EP1))
    assert gate.skips(_action(_PORCH_ID, RuleDeviceActionType.TURN_OFF, family=DeviceFamilyId.EP1))


def test_settings_rows_carry_family_qualified_keys_and_the_raw_mac() -> None:
    settings = build_visitor_mode_settings(_record(), _roster())
    rows = {row.id: row for row in settings.devices}
    lamp = rows[_KITCHEN_LAMP_KEY]
    assert lamp.device_id == _KITCHEN_LAMP_ID
    assert lamp.family_id == DeviceFamilyId.KASA.value
    garage = rows[_GARAGE_DOOR_KEY]
    assert garage.device_id == _GARAGE_DOOR_ID
    assert garage.family_id == DeviceFamilyId.TAILWIND.value
    assert garage.id == visitor_device_key(DeviceFamilyId.TAILWIND, _GARAGE_DOOR_ID)


def test_store_treats_a_bare_mac_selection_as_unreadable(tmp_path: Path) -> None:
    # Rows written before devices were family-qualified read as unreadable, so the mode fails closed.
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    with contextlib.closing(sqlite3.connect(cache)) as conn:
        conn.execute("UPDATE visitor_mode_state SET selected_device_ids_json = ?", (f'["{_KITCHEN_LAMP_ID}"]',))
        conn.commit()
    record = load_visitor_mode_state(cache)
    assert record.selection_unreadable is True
    gate = load_visitor_mode_gate(cache, _roster)
    assert gate is not None
    assert gate.protect_all is True


def test_settings_input_rejects_bare_mac_and_unknown_family_entries() -> None:
    with pytest.raises(ValidationError, match="family:device_id"):
        VisitorModeSettingsIn(selected_device_ids=[_KITCHEN_LAMP_ID])
    with pytest.raises(ValidationError, match="family:device_id"):
        VisitorModeSettingsIn(selected_device_ids=[f"nope:{_KITCHEN_LAMP_ID}"])
    assert VisitorModeSettingsIn(
        selected_device_ids=[_KITCHEN_LAMP_KEY.upper()], shown_device_ids=[_KITCHEN_LAMP_KEY]
    ).selected_device_ids == [_KITCHEN_LAMP_KEY.upper()]
    with pytest.raises(ValidationError, match="together"):
        VisitorModeSettingsIn(selected_device_ids=[_KITCHEN_LAMP_KEY])


def test_gate_prefers_an_exact_device_id_over_a_label_that_names_another_device() -> None:
    # The lamp's label is the plug's MAC; an off action that names the plug by its id must reach the plug only.
    lamp = _device(_KITCHEN_LAMP_ID, _COFFEE_PLUG_ID)
    plug = _device(_COFFEE_PLUG_ID, "Coffee maker")
    gate = build_visitor_mode_gate([lamp, plug], frozenset({_KITCHEN_LAMP_KEY}))
    assert gate.skipped_device_id(_action(_COFFEE_PLUG_ID, RuleDeviceActionType.TURN_OFF)) is None
    assert gate.skipped_device_id(_action(_KITCHEN_LAMP_ID, RuleDeviceActionType.TURN_OFF)) == _KITCHEN_LAMP_ID


def test_gate_follows_the_device_the_resolver_names_over_the_label_index() -> None:
    # "Kitchen" is the plug's label, but dispatch resolves it to the selected lamp; the gate must agree with dispatch.
    lamp = _device(_KITCHEN_LAMP_ID, "Kitchen lamp")
    plug = _device(_COFFEE_PLUG_ID, "Kitchen")
    gate = build_visitor_mode_gate([lamp, plug], frozenset({_KITCHEN_LAMP_KEY}))
    action = _action("Kitchen", RuleDeviceActionType.TURN_OFF)
    assert gate.skipped_device_id(action, resolved_device_id=_KITCHEN_LAMP_ID) == _KITCHEN_LAMP_ID
    assert gate.skipped_device_id(action, resolved_device_id=_COFFEE_PLUG_ID) is None


@pytest.mark.asyncio
async def test_dispatch_skips_the_device_its_resolver_names(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    save_visitor_mode_enabled(cache, enabled=True)
    lamp = _FakeKasa("192.168.1.10", _KITCHEN_LAMP_ID, "Kitchen lamp", is_on=True)
    plug = _FakeKasa("192.168.1.11", _COFFEE_PLUG_ID, "Kitchen", is_on=True)
    state = _device_state([lamp, plug], cache_path=cache)
    roster = [_device(_KITCHEN_LAMP_ID, "Kitchen lamp", compact_icon="lamp"), _device(_COFFEE_PLUG_ID, "Kitchen")]
    with (
        patch("app.rule_actions.build_ui_state", return_value=_ui_state(roster)),
        patch("app.rule_actions._resolve_backend_identifier", return_value=_KITCHEN_LAMP_ID),
    ):
        result = await dispatch_rule_device_actions(state, [_action("Kitchen", RuleDeviceActionType.TURN_OFF)])
    assert lamp.calls == []
    assert plug.calls == []
    assert result.action_outcomes[0].skipped_reason == RuleActionSkipReason.VISITOR_MODE
    assert result.action_outcomes[0].device_id == _KITCHEN_LAMP_ID


def test_unchecking_an_absent_device_keeps_it_unchecked_when_it_returns(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    gone_id = "aa:bb:cc:dd:ee:99"
    gone_key = visitor_device_key(DeviceFamilyId.KASA, gone_id)
    returned = [*_roster(), _device(gone_id, "Hall lamp", compact_icon="lamp")]
    # The operator had the absent lamp checked (its row shows as unavailable), then unchecked it while it was away.
    shown = [*_shown_keys(), gone_key]
    save_visitor_mode_update(
        cache,
        VisitorModeSettingsIn(selected_device_ids=[_KITCHEN_LAMP_KEY, gone_key], shown_device_ids=shown),
    )
    save_visitor_mode_update(
        cache,
        VisitorModeSettingsIn(selected_device_ids=[_KITCHEN_LAMP_KEY], shown_device_ids=shown),
    )
    record = load_visitor_mode_state(cache)
    assert gone_key not in effective_selection(record, returned)
    assert new_light_device_ids(record, returned) == frozenset()


def test_a_light_discovered_while_the_checklist_was_open_is_new_after_saving_it(tmp_path: Path) -> None:
    cache = tmp_path / "cache.sqlite"
    new_id = "aa:bb:cc:dd:ee:55"
    new_key = visitor_device_key(DeviceFamilyId.KASA, new_id)
    # The checklist was on screen before the light was discovered; the operator saves it unchanged.
    save_visitor_mode_update(
        cache,
        VisitorModeSettingsIn(selected_device_ids=[_KITCHEN_LAMP_KEY, _PORCH_KEY], shown_device_ids=_shown_keys()),
    )
    record = load_visitor_mode_state(cache)
    later = [*_roster(), _device(new_id, "Hall lamp", compact_icon="lamp")]
    assert new_key in effective_selection(record, later)
    assert new_light_device_ids(record, later) == frozenset({new_key})


def test_restored_actions_keep_the_whole_actions_of_a_status_cut_to_its_limit() -> None:
    prefix = VISITOR_MODE_SKIP_STATUS_TEMPLATE.split("{actions}")[0]
    cut = f"{prefix}Turn off Kitchen lamp, Turn off Porch light, Turn off Hall"
    assert restored_visitor_skip_actions(cut) == "Turn off Kitchen lamp, Turn off Porch light"
    assert restored_visitor_skip_actions(f"{prefix}Turn off Kit") is None
    complete = f"{prefix}Turn off Kitchen lamp."
    assert restored_visitor_skip_actions(complete) == "Turn off Kitchen lamp"
