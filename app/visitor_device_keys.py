"""Family-qualified device keys for visitor mode: ``<family>:<normalized device id>``.

A device id is unique only within its family (a Tailwind door is ``<hub mac>:<door>``, and two families can
name a device with the same text), so the visitor-mode selection stores and compares the family with the id.
Family slugs contain no colon, so the family is the text before the first ``:`` and the device id keeps its own
colons (a MAC address).
"""

from __future__ import annotations

from app.device_enums import DeviceFamilyId

_FAMILY_IDS = frozenset(member.value for member in DeviceFamilyId)


def is_visitor_device_key(raw: str) -> bool:
    """Return whether ``raw`` names a known family followed by a non-empty device id."""
    family, separator, device_id = raw.strip().lower().partition(":")
    return bool(separator) and family in _FAMILY_IDS and bool(device_id.strip())


def normalize_visitor_device_id(raw: str) -> str:
    """Return the stored and compared form of a bare device id (trimmed, lower case)."""
    return raw.strip().lower()


def split_visitor_device_key(key: str) -> tuple[str, str]:
    """Return ``(family_id, device_id)`` for a key that :func:`is_visitor_device_key` accepts."""
    family, _, device_id = key.partition(":")
    return family, device_id


def visitor_device_key(family_id: str, device_id: str) -> str:
    """Return the family-qualified key for a device: ``family_id`` and the normalized ``device_id``."""
    return f"{family_id.strip().lower()}:{normalize_visitor_device_id(device_id)}"
