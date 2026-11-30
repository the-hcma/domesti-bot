"""Persist visitor mode in SQLite: the switch, the saved selection and the ids known when it was saved.

Restart policy: the ``enabled`` flag and the selection survive a process restart. ``known_device_ids``
holds every device id that existed when the selection was last saved, so a device discovered later
(not in that set) can be told apart from one the operator deliberately left unchecked.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import VisitorModeState
from app.db.session import discovery_session, discovery_write

_VISITOR_MODE_STATE_ID = 1


@dataclass(frozen=True)
class VisitorModeStateRecord:
    """Persisted visitor mode; defaults describe a mode that was never touched."""

    enabled: bool
    known_device_ids: frozenset[str]
    selected_device_ids: frozenset[str]
    selection_saved: bool
    updated_at: float | None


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
        return VisitorModeStateRecord(
            enabled=bool(row.enabled),
            known_device_ids=_ids_from_json(row.known_device_ids_json),
            selected_device_ids=_ids_from_json(row.selected_device_ids_json),
            selection_saved=bool(row.selection_saved),
            updated_at=row.updated_at,
        )


def save_visitor_mode_enabled(path: Path, *, enabled: bool) -> None:
    """Upsert the switch and leave the saved selection untouched."""
    now = time.time()

    def _write(session: Session) -> None:
        row = _get_or_create_row(session, now=now)
        row.enabled = 1 if enabled else 0
        row.updated_at = now

    discovery_write(path, _write)


def save_visitor_mode_selection(
    path: Path,
    *,
    known_device_ids: Iterable[str],
    selected_device_ids: Iterable[str],
) -> None:
    """Upsert the operator's selection and the ids known now; the switch is left untouched."""
    now = time.time()
    selected_json = _ids_to_json(selected_device_ids)
    known_json = _ids_to_json(known_device_ids)

    def _write(session: Session) -> None:
        row = _get_or_create_row(session, now=now)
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


def _ids_from_json(raw: str) -> frozenset[str]:
    try:
        payload = json.loads(raw)
    except ValueError:
        return frozenset()
    if not isinstance(payload, list):
        return frozenset()
    return frozenset(item for item in payload if isinstance(item, str))


def _ids_to_json(ids: Iterable[str]) -> str:
    return json.dumps(sorted(set(ids)))
