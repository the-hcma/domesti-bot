"""Hermetic tests for shared outbound email helpers."""

from __future__ import annotations

from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from pathlib import Path

import pytest

from app.outbound_email import (
    automations_mail_url,
    automations_vacation_url,
    bare_from_address,
    build_outbound_message,
    default_from_display_name,
    format_from_header,
    is_bare_from_address,
    provenance_footer,
    resolve_from_display_name,
    rule_fire_provenance_footer,
    with_instance_hash,
)


def test_build_outbound_message_sets_headers_and_bodies() -> None:
    message = build_outbound_message(
        from_address="noreply@example.com",
        from_display_name="Domesti Bot (testhost)",
        html_body="<p>Hello there</p>",
        plain_body="Hello there\n",
        subject="domesti-bot test subject",
        to_addresses=["ops@example.com", " alerts@example.com ", ""],
    )
    assert message["Subject"] == "domesti-bot test subject"
    assert message["From"] == '"Domesti Bot (testhost)" <noreply@example.com>'
    display_name, envelope = parseaddr(str(message["From"]))
    assert display_name == "Domesti Bot (testhost)"
    assert envelope == "noreply@example.com"
    assert message["To"] == "ops@example.com, alerts@example.com"
    plain_part = message.get_body(preferencelist=("plain",))
    assert plain_part is not None
    assert plain_part.get_content() == "Hello there\n"
    html_part = message.get_body(preferencelist=("html",))
    assert html_part is not None
    assert "<p>Hello there</p>" in html_part.get_content()


def test_build_outbound_message_rejects_empty_recipients() -> None:
    with pytest.raises(ValueError, match="at least one recipient"):
        build_outbound_message(
            from_address="noreply@example.com",
            html_body="<p>body</p>",
            plain_body="body",
            subject="subject",
            to_addresses=["", "   "],
        )


def test_build_outbound_message_defaults_display_name_when_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.outbound_email.socket.gethostname", lambda: "kitchen.local")
    message = build_outbound_message(
        from_address="noreply@example.com",
        html_body="<p>Hello there</p>",
        plain_body="Hello there\n",
        subject="domesti-bot test subject",
        to_addresses=["ops@example.com"],
    )
    assert message["From"] == '"Domesti Bot (kitchen)" <noreply@example.com>'
    _display_name, envelope = parseaddr(str(message["From"]))
    assert envelope == "noreply@example.com"


def test_build_outbound_message_encodes_unicode_display_name() -> None:
    message = build_outbound_message(
        from_address="noreply@example.com",
        from_display_name="José Bot (tron)",
        html_body="<p>Hello there</p>",
        plain_body="Hello there\n",
        subject="domesti-bot test subject",
        to_addresses=["ops@example.com"],
    )
    raw = message.as_bytes()
    header_block = raw.split(b"\r\n\r\n", 1)[0]
    assert header_block.isascii()
    parsed = BytesParser(policy=policy.default).parsebytes(raw)
    display_name, envelope = parseaddr(str(parsed["From"]))
    assert display_name == "José Bot (tron)"
    assert envelope == "noreply@example.com"


def test_default_from_display_name_uses_short_hostname() -> None:
    assert default_from_display_name(hostname="tron.house.example") == "Domesti Bot (tron)"
    assert default_from_display_name(hostname="") == "Domesti Bot (localhost)"


def test_format_from_header_quotes_display_name_with_spaces() -> None:
    assert (
        format_from_header(
            display_name="Domesti Bot (tron)",
            from_address="noreply@example.com",
        )
        == '"Domesti Bot (tron)" <noreply@example.com>'
    )


def test_bare_from_address_extracts_mailbox_from_legacy_from() -> None:
    assert bare_from_address("Domesti Bot <noreply@example.com>") == "noreply@example.com"
    assert is_bare_from_address("noreply@example.com") is True
    assert is_bare_from_address("Domesti Bot <noreply@example.com>") is False
    assert is_bare_from_address("a@example.com,b@example.com") is False


def test_format_from_header_extracts_mailbox_from_legacy_from() -> None:
    assert (
        format_from_header(
            display_name="Domesti Bot (tron)",
            from_address="Domesti Bot <noreply@example.com>",
        )
        == '"Domesti Bot (tron)" <noreply@example.com>'
    )


def test_format_from_header_keeps_quoted_local_part() -> None:
    header = format_from_header(
        display_name="Domesti Bot (tron)",
        from_address='"a b"@example.com',
    )
    display_name, envelope = parseaddr(header)
    assert header == '"Domesti Bot (tron)" <"a b"@example.com>'
    assert display_name == "Domesti Bot (tron)"
    assert envelope == '"a b"@example.com'


def test_format_from_header_keeps_quoted_local_part_with_dots() -> None:
    header = format_from_header(
        display_name="Domesti Bot (tron)",
        from_address='"a..b"@example.com',
    )
    display_name, envelope = parseaddr(header)
    assert header == '"Domesti Bot (tron)" <"a..b"@example.com>'
    assert display_name == "Domesti Bot (tron)"
    assert envelope == '"a..b"@example.com'


def test_format_from_header_keeps_quoted_pair_in_local_part() -> None:
    header = format_from_header(
        display_name="Domesti Bot (tron)",
        from_address=r'"a\"b"@example.com',
    )
    display_name, envelope = parseaddr(header)
    assert header == r'"Domesti Bot (tron)" <"a\"b"@example.com>'
    assert display_name == "Domesti Bot (tron)"
    assert envelope == r'"a\"b"@example.com'


def test_format_from_header_keeps_unicode_mailbox() -> None:
    header = format_from_header(
        display_name="Domesti Bot (tron)",
        from_address="josé@example.com",
    )
    display_name, envelope = parseaddr(header)
    assert header == '"Domesti Bot (tron)" <josé@example.com>'
    assert display_name == "Domesti Bot (tron)"
    assert envelope == "josé@example.com"


def test_format_from_header_rejects_line_breaks_in_display_name() -> None:
    with pytest.raises(ValueError, match="line breaks"):
        format_from_header(
            display_name="Domesti Bot\nInjected",
            from_address="noreply@example.com",
        )


def test_resolve_from_display_name_uses_default_when_blank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.outbound_email.socket.gethostname", lambda: "tron")
    assert resolve_from_display_name(None) == "Domesti Bot (tron)"
    assert resolve_from_display_name("  ") == "Domesti Bot (tron)"
    assert resolve_from_display_name("House Bot") == "House Bot"


def test_provenance_footer_formats_subsystem_and_trigger() -> None:
    assert (
        provenance_footer(subsystem="Vacation mode", trigger="automatic")
        == "Sent by: domesti-bot · Vacation mode (automatic)"
    )


def test_provenance_footer_rejects_blank_parts() -> None:
    with pytest.raises(ValueError, match="subsystem"):
        provenance_footer(subsystem=" ", trigger="automatic")
    with pytest.raises(ValueError, match="trigger"):
        provenance_footer(subsystem="Vacation mode", trigger="")


def test_rule_fire_provenance_footer_includes_rule_id() -> None:
    assert rule_fire_provenance_footer("away-shutdown") == ("Sent by: domesti-bot · Rule away-shutdown (automation)")


def test_with_instance_hash_joins_origin_and_hash_path() -> None:
    assert (
        with_instance_hash("https://home.example.com/", "#/automations/vacation")
        == "https://home.example.com/#/automations/vacation"
    )


def test_automations_tab_urls_use_public_base(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOMESTI_PUBLIC_BASE_URL", "https://domesti.example.com")
    cache = tmp_path / "cache.sqlite"
    assert automations_vacation_url(cache) == "https://domesti.example.com/#/automations/vacation"
    assert automations_mail_url(cache) == "https://domesti.example.com/#/automations/mail"


def test_automations_tab_urls_none_without_public_base(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DOMESTI_PUBLIC_BASE_URL", raising=False)
    assert automations_vacation_url(tmp_path / "cache.sqlite") is None
    assert automations_mail_url(tmp_path / "cache.sqlite") is None
