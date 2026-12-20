"""Tests for SMTP settings persistence helpers."""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from app.db.engine import dispose_engine, get_engine
from app.smtp_store import (
    SmtpConfigRecord,
    SmtpConfigSave,
    load_smtp_config,
    resolve_password_for_send,
    save_smtp_config,
    smtp_send_ready,
)


def test_smtp_send_ready_accepts_unauthenticated_relay_without_password() -> None:
    record = SmtpConfigRecord(
        from_address="domestibot-noreply@db.hcma.info",
        from_display_name="",
        host="localhost",
        last_test_recipient="ops@hcma.info",
        mail_domain="db.hcma.info",
        password_configured=False,
        port=25,
        username="",
    )
    assert smtp_send_ready(record) is True


def test_smtp_send_ready_requires_password_when_username_set() -> None:
    record = SmtpConfigRecord(
        from_address="domestibot-noreply@hcma.info",
        from_display_name="",
        host="smtp.example.com",
        last_test_recipient=None,
        mail_domain="hcma.info",
        password_configured=False,
        port=587,
        username="mailer",
    )
    assert smtp_send_ready(record) is False

    with_password = SmtpConfigRecord(
        from_address=record.from_address,
        from_display_name="",
        host=record.host,
        last_test_recipient=record.last_test_recipient,
        mail_domain=record.mail_domain,
        password_configured=True,
        port=record.port,
        username=record.username,
    )
    assert smtp_send_ready(with_password) is True


def test_smtp_send_ready_rejects_missing_row(tmp_path: Path) -> None:
    del tmp_path
    assert smtp_send_ready(None) is False


def test_load_smtp_config_splits_legacy_from_address(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DOMESTI_BOT_SECRETS_KEY", Fernet.generate_key().decode("ascii"))
    db = tmp_path / "ui.sqlite"
    save_smtp_config(
        db,
        SmtpConfigSave(
            from_address="noreply@example.com",
            from_display_name="",
            host="localhost",
            mail_domain="example.com",
            password=None,
            port=25,
            username="",
        ),
    )
    engine = get_engine(db)
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE smtp_settings SET from_address = :from_address WHERE id = 1"),
            {"from_address": "House Bot <noreply@example.com>"},
        )
    dispose_engine(db)
    saved = load_smtp_config(db)
    assert saved is not None
    assert saved.from_address == "noreply@example.com"
    assert saved.from_display_name == "House Bot"


def test_resolve_password_for_send_ignores_stored_secret_on_relay(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DOMESTI_BOT_SECRETS_KEY", Fernet.generate_key().decode("ascii"))
    db = tmp_path / "ui.sqlite"
    save_smtp_config(
        db,
        SmtpConfigSave(
            from_address="domestibot-noreply@hcma.info",
            from_display_name="",
            host="localhost",
            mail_domain="hcma.info",
            password="stale-secret",
            port=25,
            username="",
        ),
    )
    assert resolve_password_for_send(db, draft_password=None, host="localhost") == ""


def test_save_smtp_config_round_trips_from_display_name(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DOMESTI_BOT_SECRETS_KEY", Fernet.generate_key().decode("ascii"))
    db = tmp_path / "ui.sqlite"
    save_smtp_config(
        db,
        SmtpConfigSave(
            from_address="noreply@example.com",
            from_display_name="Domesti Bot (testhost)",
            host="localhost",
            mail_domain="example.com",
            password=None,
            port=25,
            username="",
        ),
    )
    saved = load_smtp_config(db)
    assert saved is not None
    assert saved.from_display_name == "Domesti Bot (testhost)"
    assert saved.from_address == "noreply@example.com"
