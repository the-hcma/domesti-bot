"""Visitor mode: keep selected devices (the lights by default) on while guests are in the house.

While the mode is on, an automation rule action is skipped when it moves a device toward *off*
(``turn_off`` / ``pause`` / ``close``) and the device is in the selection. Actions toward *on*
(``turn_on`` / ``resume`` / ``open``) always run, and so do manual actions: only rule dispatch asks the
gate (:func:`app.rule_actions.dispatch_rule_device_actions`).

The selection is the operator's saved choice plus any light-like device discovered after that choice was
saved (not in ``known_device_ids``), computed on read so nothing is rewritten behind the operator's back.
Until a selection is saved the lights are pre-selected. A device is stored and compared as a family-qualified
key, ``family:mac`` (see :mod:`app.visitor_device_keys`), because a bare id is unique only within its family;
labels are formatted with :func:`app.device_display.format_device_display` only where a person reads them.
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
from app.visitor_device_keys import (
    normalize_visitor_device_id,
    split_visitor_device_key,
    visitor_device_key,
)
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

    ``protect_all`` (set when the roster cannot be read) skips every off-direction action. ``roster_device_ids``
    holds ``(family_id, device_id)`` for every roster device, and ``roster_ids`` maps ``(family_id, name)`` to the
    normalized device ids a label or host resolves to. ``selected_device_ids`` holds family-qualified keys
    (:func:`visitor_device_key`); ``protected_families`` are the families holding at least one selected device.
    """

    protected_families: frozenset[str]
    roster_ids: Mapping[tuple[str, str], frozenset[str]]
    selected_device_ids: frozenset[str]
    protect_all: bool = False
    roster_device_ids: frozenset[tuple[str, str]] = frozenset()

    def skipped_device_id(
        self,
        action: RuleDeviceActionOut,
        *,
        resolved_device_id: str | None = None,
    ) -> str | None:
        """Return the id to record when ``action`` must not run, or ``None`` when it may run.

        ``resolved_device_id`` is the canonical id dispatch resolves the name to (the same resolver dispatch uses), or
        ``None`` when that resolution fails. The gate decides on that device when it is on the roster, so the gate and
        dispatch cannot disagree about which device an action reaches. Otherwise an exact device id on the roster wins
        over a label or host that happens to equal it. A name that matches nothing in the roster might be an alias for a
        protected device, so it is skipped while its family holds one (fail closed); a label shared by several devices
        is skipped if any of them is selected. Matching is within the action's family, so a same-named device in
        another family is never protected by it. The recorded id is the device the name resolves to when it is selected,
        else the name as given.
        """
        if action.action.direction() != RuleActionDirection.OFF:
            return None
        if self.protect_all:
            return action.device_id
        family = action.family_id.value
        if family not in self.protected_families:
            return None
        candidates = self._named_device_ids(family, action.device_id, resolved_device_id)
        if candidates is None:
            return action.device_id
        protected = {
            device_id for device_id in candidates if visitor_device_key(family, device_id) in self.selected_device_ids
        }
        if not protected:
            return None
        return min(protected)

    def skips(self, action: RuleDeviceActionOut, *, resolved_device_id: str | None = None) -> bool:
        """Return whether ``action`` must not run (see :meth:`skipped_device_id`)."""
        return self.skipped_device_id(action, resolved_device_id=resolved_device_id) is not None

    def _named_device_ids(self, family: str, name: str, resolved_device_id: str | None) -> frozenset[str] | None:
        """Return the roster device ids an action names, or ``None`` when the name matches nothing on the roster."""
        if resolved_device_id is not None:
            resolved = normalize_visitor_device_id(resolved_device_id)
            if (family, resolved) in self.roster_device_ids:
                return frozenset({resolved})
        normalized = normalize_visitor_device_id(name)
        if (family, normalized) in self.roster_device_ids:
            return frozenset({normalized})
        return self.roster_ids.get((family, normalized))


def build_ui_visitor_mode(record: VisitorModeStateRecord, devices: Iterable[UIDeviceOut]) -> UIVisitorModeOut:
    """Return the ``GET /v1/ui/state`` summary: the switch and how many live devices it protects."""
    roster = selectable_devices(devices)
    return UIVisitorModeOut(
        enabled=record.enabled,
        protected_device_count=_protected_count(effective_selection(record, roster), roster),
    )


def build_visitor_mode_gate(
    devices: Iterable[UIDeviceOut],
    selected_device_keys: frozenset[str],
) -> VisitorModeGate:
    """Return the gate for a live roster and the family-qualified keys visitor mode protects."""
    roster = selectable_devices(devices)
    keyed: dict[tuple[str, str], set[str]] = {}
    for device in roster:
        device_id = normalize_visitor_device_id(device.id)
        names = {normalize_visitor_device_id(device.label)}
        if device.host:
            names.add(normalize_visitor_device_id(device.host))
        for name in names:
            keyed.setdefault((device.family_id, name), set()).add(device_id)
    return VisitorModeGate(
        protected_families=frozenset(
            device.family_id
            for device in roster
            if visitor_device_key(device.family_id, device.id) in selected_device_keys
        ),
        roster_device_ids=frozenset((device.family_id, normalize_visitor_device_id(device.id)) for device in roster),
        roster_ids={name_key: frozenset(ids) for name_key, ids in keyed.items()},
        selected_device_ids=selected_device_keys,
    )


def build_visitor_mode_settings(
    record: VisitorModeStateRecord, devices: Iterable[UIDeviceOut]
) -> VisitorModeSettingsOut:
    """Return the switch, the effective selection and one checklist row per device."""
    roster = selectable_devices(devices)
    selection = effective_selection(record, roster)
    new_ids = new_light_device_ids(record, roster)
    rows: list[VisitorModeDeviceOut] = []
    live_keys: set[str] = set()
    for device in roster:
        device_id = normalize_visitor_device_id(device.id)
        key = visitor_device_key(device.family_id, device_id)
        live_keys.add(key)
        rows.append(
            VisitorModeDeviceOut(
                available=True,
                compact_icon=device.compact_icon,
                device_id=device_id,
                family_id=device.family_id,
                id=key,
                is_light=is_light_like_device(device),
                is_new=key in new_ids,
                kind=device.kind,
                label=device.label,
                selected=key in selection,
            )
        )
    for key in sorted(selection - live_keys):
        family_id, device_id = split_visitor_device_key(key)
        rows.append(
            VisitorModeDeviceOut(
                available=False,
                device_id=device_id,
                family_id=family_id,
                id=key,
                label=device_id,
                selected=True,
            )
        )
    return VisitorModeSettingsOut(
        devices=rows,
        enabled=record.enabled,
        protected_device_count=_protected_count(selection, roster),
        selection_saved=record.selection_saved,
        updated_at=None if record.updated_at is None else location_epoch_to_iso_z(record.updated_at),
    )


def default_light_device_ids(devices: Iterable[UIDeviceOut]) -> frozenset[str]:
    """Return the keys of every device that looks like a light (the first-use selection)."""
    return frozenset(
        visitor_device_key(device.family_id, device.id) for device in devices if is_light_like_device(device)
    )


def effective_selection(record: VisitorModeStateRecord, devices: Iterable[UIDeviceOut]) -> frozenset[str]:
    """Return the keys visitor mode protects: the saved choice plus new lights, or the lights before any save.

    An unreadable stored selection protects the whole roster (see :func:`load_visitor_mode_gate`), so the checklist
    and the counts show every live device as protected.
    """
    roster = list(devices)
    if record.selection_unreadable:
        return frozenset(visitor_device_key(device.family_id, device.id) for device in roster)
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
        key
        for key in default_light_device_ids(devices)
        if key not in record.known_device_ids and key not in record.selected_device_ids
    )


def save_visitor_mode_update(cache_path: Path, body: VisitorModeSettingsIn) -> None:
    """Apply a ``PUT`` body: the switch and/or the operator's selection.

    A selection write records the checklist rows the operator was shown (``shown_device_ids``) as known. A device
    that was not on that checklist, such as a light discovered while it was open, is not known, so it is new and
    selected until the next save. Enabling with no saved selection stores nothing extra: the lights are pre-selected
    on read until the operator saves.
    """
    known_device_ids: frozenset[str] | None = None
    selected_device_ids: frozenset[str] | None = None
    if body.selected_device_ids is not None and body.shown_device_ids is not None:
        previous = load_visitor_mode_state(cache_path)
        shown_keys = frozenset(_normalized_key(raw) for raw in body.shown_device_ids)
        known_device_ids = previous.known_device_ids | shown_keys
        selected_device_ids = frozenset(_normalized_key(raw) for raw in body.selected_device_ids)
    store_save_update(
        cache_path,
        enabled=body.enabled,
        known_device_ids=known_device_ids,
        selected_device_ids=selected_device_ids,
    )


def selectable_devices(devices: Iterable[UIDeviceOut]) -> list[UIDeviceOut]:
    """Return the devices automations can turn off, pause or close (occupancy sensors have no off action)."""
    return [device for device in devices if device.kind != UiDeviceKind.OCCUPANCY]


def restored_visitor_skip_actions(detail: str | None) -> str | None:
    """Return the action list of a stored visitor-mode status, or ``None`` when it holds no whole action.

    A status cut to its length limit has lost its closing text, and its last action may be cut too. Only the whole
    actions before the final separator are restored; the cut action is dropped.
    """
    if detail is None:
        return None
    prefix, suffix = VISITOR_MODE_SKIP_STATUS_TEMPLATE.split("{actions}")
    if not detail.startswith(prefix):
        return None
    if len(detail) > len(prefix) + len(suffix) and detail.endswith(suffix):
        actions = detail[len(prefix) : len(detail) - len(suffix)]
    else:
        cut = detail[len(prefix) :]
        separator = cut.rfind(", ")
        actions = cut[:separator] if separator != -1 else ""
    return actions or None


def visitor_skip_status_detail(
    outcomes: Iterable[RuleDeviceActionOutcome],
    *,
    restored_actions: str | None = None,
) -> str | None:
    """Return the rule status text for actions skipped by visitor mode, or ``None`` when none were.

    ``restored_actions`` is an action list stored before a restart (see :func:`restored_visitor_skip_actions`) that
    comes first in the text.
    """
    parts = [
        VISITOR_MODE_SKIP_STATUS_VERB_TEMPLATE.format(
            device=format_device_display(outcome.device_id, outcome.display_name),
            verb=outcome.action.display_label(),
        )
        for outcome in outcomes
        if outcome.skipped_reason == RuleActionSkipReason.VISITOR_MODE
    ]
    if restored_actions:
        parts.insert(0, restored_actions)
    if not parts:
        return None
    return VISITOR_MODE_SKIP_STATUS_TEMPLATE.format(actions=", ".join(parts))


_LOGGER = logging.getLogger(__name__)
_ROOM_ICON_PREFIX = "room_"


def _protect_everything() -> VisitorModeGate:
    return VisitorModeGate(
        protect_all=True, protected_families=frozenset(), roster_ids={}, selected_device_ids=frozenset()
    )


def _normalized_key(raw: str) -> str:
    """Return the stored form of a family-qualified key sent by the operator (the schema has checked its shape)."""
    return visitor_device_key(*split_visitor_device_key(raw.strip()))


def _protected_count(selection: frozenset[str], roster: Iterable[UIDeviceOut]) -> int:
    live_keys = {visitor_device_key(device.family_id, device.id) for device in roster}
    return len(selection & live_keys)
