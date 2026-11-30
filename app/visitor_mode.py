"""Visitor mode: keep selected devices (the lights by default) on while guests are in the house.

While the mode is on, an automation rule action is skipped when it moves a device toward *off*
(``turn_off`` / ``pause`` / ``close``) and the device is in the selection. Actions toward *on*
(``turn_on`` / ``resume`` / ``open``) always run, and so do manual actions: only rule dispatch asks the
gate (:func:`app.rule_actions.dispatch_rule_device_actions`).

The selection is the operator's saved choice plus any light-like device discovered after that choice was
saved (not in ``known_device_ids``), computed on read so nothing is rewritten behind the operator's back.
Until a selection is saved the lights are pre-selected. Device ids are stored and compared as raw
normalized MAC ids; labels are formatted with :func:`app.device_display.format_device_display` only where a
person reads them.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from app.api.schemas import (
    RuleDeviceActionOut,
    UIDeviceOut,
    UIVisitorModeOut,
    VisitorModeDeviceOut,
    VisitorModeSettingsIn,
    VisitorModeSettingsOut,
)
from app.device_display import format_device_display
from app.device_enums import DeviceFamilyId, RuleActionDirection, RuleActionSkipReason, UiDeviceKind
from app.location_report import location_epoch_to_iso_z
from app.rule_device_action_outcome import RuleDeviceActionOutcome
from app.visitor_mode_store import (
    VisitorModeStateRecord,
    load_visitor_mode_state,
)
from app.visitor_mode_store import save_visitor_mode_update as store_save_update

VISITOR_MODE_LIGHT_ICONS = frozenset({"bulb", "lamp", "lantern", "led", "light", "pendant", "strip"})
VISITOR_MODE_SKIP_STATUS_TEMPLATE = "Visitor mode kept automations from running: {actions}."
VISITOR_MODE_SKIP_STATUS_VERB_TEMPLATE = "{verb} {device}"


@dataclass(frozen=True)
class VisitorModeGate:
    """The devices automations must not turn off while visitor mode is on.

    ``protect_all`` (set when the roster cannot be read) skips every off-direction action. ``roster_ids`` maps
    ``(family_id, key)`` to the roster ids that key names, where a key is a device's own id or its label, both
    normalized. ``protected_families`` are the families holding at least one selected device.
    """

    protected_families: frozenset[str]
    roster_ids: Mapping[tuple[str, str], frozenset[str]]
    selected_device_ids: frozenset[str]
    protect_all: bool = False

    def skipped_device_id(self, action: RuleDeviceActionOut) -> str | None:
        """Return the id to record when ``action`` must not run, or ``None`` when it may run.

        A rule may name a device by its MAC, its label, or a backend alias (a Kasa host, a Sonos RINCON id, a
        Tailwind hub MAC). Only a name that resolves to roster devices *all unselected* lets the action run. A
        name that matches nothing in the roster might be an alias for a protected device, so it is skipped while
        its family holds one (fail closed); a label shared by several devices is skipped if any of them is selected.
        The recorded id is the roster's MAC when the name resolves to a selected device, else the name as given.
        """
        if action.action.direction() != RuleActionDirection.OFF:
            return None
        if self.protect_all:
            return action.device_id
        family = action.family_id.value
        if family not in self.protected_families:
            return None
        candidates = self.roster_ids.get((family, normalize_visitor_device_id(action.device_id)))
        if candidates is None:
            return action.device_id
        protected = candidates & self.selected_device_ids
        if not protected:
            return None
        return min(protected)

    def skips(self, action: RuleDeviceActionOut) -> bool:
        """Return whether ``action`` must not run (see :meth:`skipped_device_id`)."""
        return self.skipped_device_id(action) is not None


def build_ui_visitor_mode(record: VisitorModeStateRecord, devices: Iterable[UIDeviceOut]) -> UIVisitorModeOut:
    """Return the ``GET /v1/ui/state`` summary: the switch and how many live devices it protects."""
    roster = selectable_devices(devices)
    return UIVisitorModeOut(
        enabled=record.enabled,
        protected_device_count=_protected_count(effective_selection(record, roster), roster),
    )


def build_visitor_mode_gate(
    devices: Iterable[UIDeviceOut],
    selected_device_ids: frozenset[str],
) -> VisitorModeGate:
    """Return the gate for a live roster and the ids visitor mode protects."""
    roster = selectable_devices(devices)
    keyed: dict[tuple[str, str], set[str]] = {}
    for device in roster:
        device_id = normalize_visitor_device_id(device.id)
        names = {device_id, normalize_visitor_device_id(device.label)}
        if device.host:
            names.add(normalize_visitor_device_id(device.host))
        for key in names:
            keyed.setdefault((device.family_id, key), set()).add(device_id)
    return VisitorModeGate(
        protected_families=frozenset(
            device.family_id for device in roster if normalize_visitor_device_id(device.id) in selected_device_ids
        ),
        roster_ids={key: frozenset(ids) for key, ids in keyed.items()},
        selected_device_ids=selected_device_ids,
    )


def build_visitor_mode_settings(
    record: VisitorModeStateRecord, devices: Iterable[UIDeviceOut]
) -> VisitorModeSettingsOut:
    """Return the switch, the effective selection and one checklist row per device."""
    roster = selectable_devices(devices)
    selection = effective_selection(record, roster)
    new_ids = new_light_device_ids(record, roster)
    rows: list[VisitorModeDeviceOut] = []
    live_ids: set[str] = set()
    for device in roster:
        device_id = normalize_visitor_device_id(device.id)
        live_ids.add(device_id)
        rows.append(
            VisitorModeDeviceOut(
                available=True,
                compact_icon=device.compact_icon,
                family_id=device.family_id,
                id=device_id,
                is_light=is_light_like_device(device),
                is_new=device_id in new_ids,
                kind=device.kind,
                label=device.label,
                selected=device_id in selection,
            )
        )
    for device_id in sorted(selection - live_ids):
        rows.append(VisitorModeDeviceOut(available=False, id=device_id, label=device_id, selected=True))
    return VisitorModeSettingsOut(
        devices=rows,
        enabled=record.enabled,
        protected_device_count=_protected_count(selection, roster),
        selection_saved=record.selection_saved,
        updated_at=None if record.updated_at is None else location_epoch_to_iso_z(record.updated_at),
    )


def default_light_device_ids(devices: Iterable[UIDeviceOut]) -> frozenset[str]:
    """Return the ids of every device that looks like a light (the first-use selection)."""
    return frozenset(normalize_visitor_device_id(device.id) for device in devices if is_light_like_device(device))


def effective_selection(record: VisitorModeStateRecord, devices: Iterable[UIDeviceOut]) -> frozenset[str]:
    """Return the ids visitor mode protects: the saved choice plus new lights, or the lights before any save.

    An unreadable stored selection protects the whole roster (see :func:`load_visitor_mode_gate`), so the checklist
    and the counts show every live device as protected.
    """
    roster = list(devices)
    if record.selection_unreadable:
        return frozenset(normalize_visitor_device_id(device.id) for device in roster)
    if not record.selection_saved:
        return default_light_device_ids(roster)
    return record.selected_device_ids | new_light_device_ids(record, roster)


def is_light_like_device(device: UIDeviceOut) -> bool:
    """Return whether a tile looks like a light: a Kasa switch whose resolved icon is a lighting or room icon.

    A Kasa switch labeled only with a room (``Kitchen``) resolves to a ``room_*`` icon and is almost always
    that room's light, so room icons count. Outlets, plugs, fans, antennas and remotes do not.
    """
    if device.family_id != DeviceFamilyId.KASA or device.kind != UiDeviceKind.SWITCH:
        return False
    return device.compact_icon in VISITOR_MODE_LIGHT_ICONS or device.compact_icon.startswith(_ROOM_ICON_PREFIX)


def load_visitor_mode_gate(
    cache_path: Path | None,
    devices_provider: Callable[[], Iterable[UIDeviceOut]],
) -> VisitorModeGate | None:
    """Return the gate when visitor mode is on, else ``None`` (the live roster is read only when it is on)."""
    if cache_path is None:
        return None
    record = load_visitor_mode_state(cache_path)
    if not record.enabled:
        return None
    if record.selection_unreadable:
        return _protect_everything()
    try:
        roster = selectable_devices(devices_provider())
    except Exception:
        _LOGGER.exception("[visitor] could not read the device roster; protecting every off-direction action")
        return _protect_everything()
    return build_visitor_mode_gate(roster, effective_selection(record, roster))


def new_light_device_ids(record: VisitorModeStateRecord, devices: Iterable[UIDeviceOut]) -> frozenset[str]:
    """Return lights discovered after the selection was saved, which join the selection until the next save."""
    if not record.selection_saved:
        return frozenset()
    return frozenset(
        device_id
        for device_id in default_light_device_ids(devices)
        if device_id not in record.known_device_ids and device_id not in record.selected_device_ids
    )


def normalize_visitor_device_id(raw: str) -> str:
    """Return the stored and compared form of a device id (trimmed, lower case)."""
    return raw.strip().lower()


def save_visitor_mode_update(
    cache_path: Path,
    body: VisitorModeSettingsIn,
    devices: Iterable[UIDeviceOut],
) -> None:
    """Apply a ``PUT`` body: the switch and/or the operator's selection.

    A selection write records every device id in the live roster as known, so a light discovered afterwards
    is told apart from one the operator left unchecked. Enabling with no saved selection stores nothing extra:
    the lights are pre-selected on read until the operator saves.
    """
    known_device_ids: frozenset[str] | None = None
    selected_device_ids: frozenset[str] | None = None
    if body.selected_device_ids is not None:
        previous = load_visitor_mode_state(cache_path)
        roster_ids = {normalize_visitor_device_id(device.id) for device in selectable_devices(devices)}
        known_device_ids = previous.known_device_ids | roster_ids
        selected_device_ids = frozenset(
            normalize_visitor_device_id(raw) for raw in body.selected_device_ids if raw.strip()
        )
    store_save_update(
        cache_path,
        enabled=body.enabled,
        known_device_ids=known_device_ids,
        selected_device_ids=selected_device_ids,
    )


def selectable_devices(devices: Iterable[UIDeviceOut]) -> list[UIDeviceOut]:
    """Return the devices automations can turn off, pause or close (occupancy sensors have no off action)."""
    return [device for device in devices if device.kind != UiDeviceKind.OCCUPANCY]


def visitor_skip_status_detail(outcomes: Iterable[RuleDeviceActionOutcome]) -> str | None:
    """Return the rule status text for actions skipped by visitor mode, or ``None`` when none were."""
    parts = [
        VISITOR_MODE_SKIP_STATUS_VERB_TEMPLATE.format(
            device=format_device_display(outcome.device_id, outcome.display_name),
            verb=outcome.action.display_label(),
        )
        for outcome in outcomes
        if outcome.skipped_reason == RuleActionSkipReason.VISITOR_MODE
    ]
    if not parts:
        return None
    return VISITOR_MODE_SKIP_STATUS_TEMPLATE.format(actions=", ".join(parts))


_LOGGER = logging.getLogger(__name__)
_ROOM_ICON_PREFIX = "room_"


def _protect_everything() -> VisitorModeGate:
    return VisitorModeGate(
        protect_all=True, protected_families=frozenset(), roster_ids={}, selected_device_ids=frozenset()
    )


def _protected_count(selection: frozenset[str], roster: Iterable[UIDeviceOut]) -> int:
    live_ids = {normalize_visitor_device_id(device.id) for device in roster}
    return len(selection & live_ids)
