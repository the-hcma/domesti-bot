"""Persist visitor mode in SQLite: the switch, the saved selection and the ids known when it was saved.

Restart policy: the ``enabled`` flag and the selection survive a process restart. ``known_device_ids``
holds every device key (``family:mac``, see :mod:`app.visitor_device_keys`) that existed when the selection was
last saved, so a device discovered later (not in that set) can be told apart from one the operator deliberately
left unchecked.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import VisitorModeState
from app.db.session import discovery_session, discovery_write
from app.visitor_device_keys import is_visitor_device_key

_LOGGER = logging.getLogger(__name__)
_VISITOR_MODE_STATE_ID = 1


@dataclass(frozen=True)
class VisitorModeStateRecord:
    """Persisted visitor mode; defaults describe a mode that was never touched."""

    enabled: bool
    known_device_ids: frozenset[str]
    selected_device_ids: frozenset[str]
    selection_saved: bool
    updated_at: float | None
    # Set when a stored id list cannot be read; the gate then protects every off-direction action until the
    # selection is saved again, rather than reading an unreadable selection as "protect nothing".
    selection_unreadable: bool = False


def load_visitor_mode_state(path: Path) -> VisitorModeStateRecord:
    """Return the persisted visitor mode, or defaults when the row is absent."""
    with discovery_session(path) as session:
        row = session.get(VisitorModeState, _VISITOR_MODE_STATE_ID)
        if row is None:
            return VisitorModeStateRecord(
                enabled=False,
                known_device_ids=frozenset(),
                selected_device_ids=frozenset(),
                selection_saved=False,
                updated_at=None,
            )
        known = _ids_from_json(row.known_device_ids_json, column="known devices")
        selected = _ids_from_json(row.selected_device_ids_json, column="selected devices")
        return VisitorModeStateRecord(
            enabled=bool(row.enabled),
            known_device_ids=known or frozenset(),
            selected_device_ids=selected or frozenset(),
            selection_saved=bool(row.selection_saved),
            updated_at=row.updated_at,
            selection_unreadable=known is None or selected is None,
        )


def save_visitor_mode_enabled(path: Path, *, enabled: bool) -> None:
    """Upsert the switch and leave the saved selection untouched."""
    save_visitor_mode_update(path, enabled=enabled)


def save_visitor_mode_selection(
    path: Path,
    *,
    known_device_ids: Iterable[str],
    selected_device_ids: Iterable[str],
) -> None:
    """Upsert the operator's selection and the ids known now; the switch is left untouched."""
    save_visitor_mode_update(
        path,
        known_device_ids=known_device_ids,
        selected_device_ids=selected_device_ids,
    )


def save_visitor_mode_update(
    path: Path,
    *,
    enabled: bool | None = None,
    known_device_ids: Iterable[str] | None = None,
    selected_device_ids: Iterable[str] | None = None,
) -> None:
    """Apply a switch and/or selection change in one transaction, so a failed write changes nothing.

    ``None`` leaves that field as it is. A selection is saved with the ids known at that moment, and
    ``known_device_ids`` is required with ``selected_device_ids`` for that reason.
    """
    if selected_device_ids is not None and known_device_ids is None:
        raise ValueError("Expected known_device_ids with selected_device_ids, got selection only")
    now = time.time()
    known_json = None if known_device_ids is None else _ids_to_json(known_device_ids)
    selected_json = None if selected_device_ids is None else _ids_to_json(selected_device_ids)

    def _write(session: Session) -> None:
        row = _get_or_create_row(session, now=now)
        if enabled is not None:
            row.enabled = 1 if enabled else 0
        if known_json is not None and selected_json is not None:
            row.known_device_ids_json = known_json
            row.selected_device_ids_json = selected_json
            row.selection_saved = 1
        row.updated_at = now

    discovery_write(path, _write)


def _get_or_create_row(session: Session, *, now: float) -> VisitorModeState:
    row = session.get(VisitorModeState, _VISITOR_MODE_STATE_ID)
    if row is not None:
        return row
    row = VisitorModeState(
        enabled=0,
        id=_VISITOR_MODE_STATE_ID,
        known_device_ids_json="[]",
        selected_device_ids_json="[]",
        selection_saved=0,
        updated_at=now,
    )
    session.add(row)
    return row


def _ids_from_json(raw: str, *, column: str) -> frozenset[str] | None:
    """Return the ids stored as a JSON list, or ``None`` (logged) when the stored value is not one."""
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = None
    # A bare MAC stored before devices were family-qualified is not a key: reading it as a selection would
    # protect nothing silently, so it is treated as unreadable and the mode fails closed until the list is saved.
    if not isinstance(payload, list) or not all(
        isinstance(item, str) and is_visitor_device_key(item) for item in payload
    ):
        _LOGGER.error("[visitor-mode] stored %s could not be read; save the device checklist again", column)
        return None
    return frozenset(payload)


def _ids_to_json(ids: Iterable[str]) -> str:
    return json.dumps(sorted(set(ids)))
