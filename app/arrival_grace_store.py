"""Persist when the latest late arrival began, so the presence-sensor grace survives a restart (domesti-bot#1034)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import ArrivalGraceState
from app.db.session import discovery_session, discovery_write

_ARRIVAL_GRACE_STATE_ID = 1


def load_last_arrival_at(path: Path) -> float | None:
    """Return the epoch of the latest late arrival, or ``None`` when there has been none."""
    with discovery_session(path) as session:
        row = session.get(ArrivalGraceState, _ARRIVAL_GRACE_STATE_ID)
        return None if row is None else float(row.last_arrival_at)


def save_last_arrival_at(path: Path, *, arrived_at: float) -> float:
    """Record a late arrival and return the stored one.

    A later arrival replaces an earlier one; an older one (the clock moved back) never moves it back, so the
    returned value, not ``arrived_at``, is what the grace counts from.
    """
    stored: list[float] = []

    def _write(session: Session) -> None:
        row = session.get(ArrivalGraceState, _ARRIVAL_GRACE_STATE_ID)
        if row is None:
            session.add(ArrivalGraceState(id=_ARRIVAL_GRACE_STATE_ID, last_arrival_at=arrived_at))
            stored.append(arrived_at)
            return
        row.last_arrival_at = max(float(row.last_arrival_at), arrived_at)
        stored.append(float(row.last_arrival_at))

    discovery_write(path, _write)
    return stored[-1]
