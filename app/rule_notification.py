"""Rule notification email copy and automation UI deep links."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote
from zoneinfo import ZoneInfo

from app.api.schemas import RuleDeviceActionOut, RuleOut
from app.astronomical_phrasing import format_duration_minutes
from app.device_display import format_device_display
from app.outbound_email import (
    append_provenance_footer,
    automations_visitor_mode_url,
    domesti_public_base_url,
    rule_fire_provenance_footer,
    rule_held_off_provenance_footer,
    with_instance_hash,
)
from app.rule_device_action_outcome import RuleDeviceActionOutcome
from app.rule_engine import expected_state_for_action_type
from app.time_display import format_local_with_utc

if TYPE_CHECKING:
    from app.rule_conditions import ManualOffHold


@dataclass(frozen=True)
class DeviceActionEmailSummary:
    """Device-action section for a rule fire notification email."""

    changed_lines: tuple[str, ...]
    no_change_message: str | None


# Public message constants (asserted by tests — do not hard-code prose there).
RULE_FIRE_ACTIONS_CANCELLED_NOTE = "Remaining delayed device actions were cancelled before they ran."
RULE_FIRE_COMPLETED_SEQUENCE_TEMPLATE = (
    'The automation rule "{label}" ({rule_id}) completed its device-action sequence.'
)
RULE_FIRE_DEVICE_STATE_CHANGED_TEMPLATE = "Device state changed: {when}"
RULE_FIRE_DEVICE_TEMPLATE = "Device: {device}"
RULE_FIRE_DRY_RUN_HEADING = "Would have done"
RULE_FIRE_DRY_RUN_INTRO_TEMPLATE = (
    'The automation rule "{label}" ({rule_id}) fired in dry-run mode. No device was changed.'
)
RULE_FIRE_DRY_RUN_SUBJECT_TEMPLATE = "domesti-bot rule fired (dry run): {label}"
RULE_FIRE_FIRED_TEMPLATE = "Fired: {when}"
RULE_FIRE_JUST_FIRED_TEMPLATE = 'The automation rule "{label}" ({rule_id}) just fired.'
RULE_FIRE_NOTICED_TEMPLATE = "Noticed: {when} ({source})"
RULE_FIRE_REACTION_TEMPLATE = "Reaction: {duration}"
RULE_FIRE_SUN_TIMING_HEADING = "Sun timing"
RULE_FIRE_TIMELINE_HEADING = "Timeline"
RULE_FIRE_TIMING_HEADING = "Timing"
RULE_FIRE_VISITOR_MODE_LINK_LABEL = "Open Automations → Visitor mode"
RULE_FIRE_VISITOR_MODE_NOTE = (
    "Visitor mode was on when these device actions were skipped, so the devices listed as not carried out "
    "were left as they were on purpose. If visitor mode is still on, turn it off in domesti-bot to let "
    "automations turn those devices off again."
)
RULE_FIRE_VISITOR_MODE_SKIPPED_TEMPLATE = "{device} ({family}): did not {verb} because visitor mode was on, at {when}"
RULE_HELD_OFF_HEADING = "Held off by a manual turn-off"
RULE_HELD_OFF_HOLD_TEMPLATE = (
    "{detail}. It was turned off at {when}, and this rule stays out of the way for {window} after that."
)
RULE_HELD_OFF_INTRO_TEMPLATE = (
    'The automation rule "{label}" ({rule_id}) did not run '
    "because a device it controls was turned off by hand recently."
)
RULE_HELD_OFF_NEXT_NOTE = (
    "The rule does not retry when the hold ends; it acts again the next time it is triggered. No device was changed."
)
RULE_HELD_OFF_SUBJECT_TEMPLATE = "domesti-bot rule held off: {label}"
RULE_HELD_OFF_TRIGGER_TEMPLATE = "Triggered by: {trigger}"
_SECONDS_PER_MINUTE = 60


def build_rule_held_off_bodies(
    rule: RuleOut,
    *,
    cache_path: Path | None,
    holds: tuple[ManualOffHold, ...],
    trigger: str,
) -> tuple[str, str]:
    """Return ``(plain_text, html)`` bodies for a rule held off by a manual turn-off."""
    status_url = rule_automation_status_url(cache_path, rule.id)
    intro = RULE_HELD_OFF_INTRO_TEMPLATE.format(label=rule.label, rule_id=rule.id)
    trigger_line = RULE_HELD_OFF_TRIGGER_TEMPLATE.format(trigger=trigger)
    hold_lines = tuple(
        RULE_HELD_OFF_HOLD_TEMPLATE.format(
            detail=hold.detail,
            when=format_completed_at_local(hold.off_at),
            window=hold.window_label,
        )
        for hold in holds
    )
    plain_parts = [intro, "", trigger_line, "", f"{RULE_HELD_OFF_HEADING}:"]
    plain_parts.extend(f"- {line}" for line in hold_lines)
    plain_parts.extend(["", RULE_HELD_OFF_NEXT_NOTE, ""])
    html_parts = [
        f"<p>{escape(intro, quote=False)}</p>",
        f"<p>{escape(trigger_line, quote=False)}</p>",
        f"<p><strong>{escape(RULE_HELD_OFF_HEADING, quote=False)}</strong></p>",
        "<ul>",
    ]
    html_parts.extend(f"<li>{escape(line, quote=False)}</li>" for line in hold_lines)
    html_parts.extend(["</ul>", f"<p>{escape(RULE_HELD_OFF_NEXT_NOTE, quote=False)}</p>"])
    if status_url is not None:
        plain_parts.append(f"View live status: {status_url}")
        safe_url = escape(status_url, quote=True)
        safe_label = escape(rule.label, quote=False)
        html_parts.append(f'<p><a href="{safe_url}">View live status for {safe_label}</a></p>')
    else:
        plain_parts.append("Open Automations → Status in domesti-bot for live condition details.")
        html_parts.append("<p>Open Automations → Status in domesti-bot for live condition details.</p>")
    instance_url = domesti_public_base_url(cache_path)
    if instance_url is not None:
        plain_parts.append(f"Instance: {instance_url}")
        safe_instance = escape(instance_url, quote=True)
        html_parts.append(f'<p>Instance: <a href="{safe_instance}">{safe_instance}</a></p>')
    append_provenance_footer(
        plain_parts,
        html_parts,
        provenance=rule_held_off_provenance_footer(rule.id),
    )
    return "\n".join(plain_parts) + "\n", "".join(html_parts)


def build_rule_notification_bodies(
    rule: RuleOut,
    *,
    cache_path: Path | None,
    cancelled_remaining: bool = False,
    device_action_outcomes: tuple[RuleDeviceActionOutcome, ...] = (),
    device_state_changed_at: float | None = None,
    dry_run: bool = False,
    fire_at: float | None = None,
    fire_source: str | None = None,
    noticed_at: float | None = None,
    notification_detail: str | None = None,
    sequence_completed: bool = False,
    sun_timing_lines: tuple[str, ...] = (),
    trigger_device_display: str | None = None,
    would_do_lines: tuple[str, ...] = (),
) -> tuple[str, str]:
    """Return ``(plain_text, html)`` bodies for a rule fire notification."""
    status_url = rule_automation_status_url(cache_path, rule.id)
    device_summary = summarize_device_action_outcomes(device_action_outcomes)
    if dry_run:
        intro = RULE_FIRE_DRY_RUN_INTRO_TEMPLATE.format(label=rule.label, rule_id=rule.id)
    elif sequence_completed:
        intro = RULE_FIRE_COMPLETED_SEQUENCE_TEMPLATE.format(label=rule.label, rule_id=rule.id)
    else:
        intro = RULE_FIRE_JUST_FIRED_TEMPLATE.format(label=rule.label, rule_id=rule.id)
    plain_parts = [intro, ""]
    if notification_detail:
        plain_parts.extend([notification_detail, ""])
    timing_lines = format_rule_fire_timing_lines(
        device_state_changed_at=device_state_changed_at,
        fire_at=fire_at,
        fire_source=fire_source,
        noticed_at=noticed_at,
        trigger_device_display=trigger_device_display,
    )
    if timing_lines:
        plain_parts.append(f"{RULE_FIRE_TIMING_HEADING}:")
        plain_parts.extend(f"- {line}" for line in timing_lines)
        plain_parts.append("")
    if sun_timing_lines:
        plain_parts.append(f"{RULE_FIRE_SUN_TIMING_HEADING}:")
        plain_parts.extend(f"- {line}" for line in sun_timing_lines)
        plain_parts.append("")
    if would_do_lines:
        plain_parts.append(f"{RULE_FIRE_DRY_RUN_HEADING}:")
        plain_parts.extend(f"- {line}" for line in would_do_lines)
        plain_parts.append("")
    if device_summary.changed_lines or device_summary.no_change_message is not None:
        plain_parts.append(f"{RULE_FIRE_TIMELINE_HEADING}:")
        if device_summary.changed_lines:
            plain_parts.extend(f"- {line}" for line in device_summary.changed_lines)
        else:
            assert device_summary.no_change_message is not None
            plain_parts.append(device_summary.no_change_message)
        plain_parts.append("")
    if cancelled_remaining:
        plain_parts.extend([RULE_FIRE_ACTIONS_CANCELLED_NOTE, ""])
    visitor_mode_skipped = any(outcome.skipped_reason is not None for outcome in device_action_outcomes)
    visitor_mode_url = automations_visitor_mode_url(cache_path) if visitor_mode_skipped else None
    if visitor_mode_skipped:
        plain_parts.extend([RULE_FIRE_VISITOR_MODE_NOTE, ""])
        if visitor_mode_url is not None:
            plain_parts.extend([f"{RULE_FIRE_VISITOR_MODE_LINK_LABEL}: {visitor_mode_url}", ""])
    if status_url is not None:
        plain_parts.append(f"View live status: {status_url}")
    else:
        plain_parts.append(
            "Open Automations → Status in domesti-bot for live condition details.",
        )
    instance_url = domesti_public_base_url(cache_path)
    if instance_url is not None:
        plain_parts.append(f"Instance: {instance_url}")

    html_parts = [f"<p>{escape(intro, quote=False)}</p>"]
    if notification_detail:
        safe_detail = escape(notification_detail, quote=False).replace("\n", "<br>")
        html_parts.append(f"<p>{safe_detail}</p>")
    if timing_lines:
        html_parts.append(f"<p><strong>{escape(RULE_FIRE_TIMING_HEADING, quote=False)}</strong></p>")
        html_parts.append("<ul>")
        for line in timing_lines:
            html_parts.append(f"<li>{escape(line, quote=False)}</li>")
        html_parts.append("</ul>")
    if sun_timing_lines:
        html_parts.append(f"<p><strong>{escape(RULE_FIRE_SUN_TIMING_HEADING, quote=False)}</strong></p>")
        html_parts.append("<ul>")
        for line in sun_timing_lines:
            html_parts.append(f"<li>{escape(line, quote=False)}</li>")
        html_parts.append("</ul>")
    if would_do_lines:
        html_parts.append(f"<p><strong>{escape(RULE_FIRE_DRY_RUN_HEADING, quote=False)}</strong></p>")
        html_parts.append("<ul>")
        for line in would_do_lines:
            html_parts.append(f"<li>{escape(line, quote=False)}</li>")
        html_parts.append("</ul>")
    if device_summary.changed_lines or device_summary.no_change_message is not None:
        html_parts.append(f"<p><strong>{escape(RULE_FIRE_TIMELINE_HEADING, quote=False)}</strong></p>")
        if device_summary.changed_lines:
            html_parts.append("<ul>")
            for line in device_summary.changed_lines:
                html_parts.append(f"<li>{escape(line, quote=False)}</li>")
            html_parts.append("</ul>")
        else:
            assert device_summary.no_change_message is not None
            safe_message = escape(device_summary.no_change_message, quote=False)
            html_parts.append(f"<p>{safe_message}</p>")
    if cancelled_remaining:
        html_parts.append(f"<p>{escape(RULE_FIRE_ACTIONS_CANCELLED_NOTE, quote=False)}</p>")
    if visitor_mode_skipped:
        html_parts.append(f"<p>{escape(RULE_FIRE_VISITOR_MODE_NOTE, quote=False)}</p>")
        if visitor_mode_url is not None:
            safe_visitor_url = escape(visitor_mode_url, quote=True)
            safe_visitor_label = escape(RULE_FIRE_VISITOR_MODE_LINK_LABEL, quote=False)
            html_parts.append(f'<p><a href="{safe_visitor_url}">{safe_visitor_label}</a></p>')
    if status_url is not None:
        safe_label = escape(rule.label, quote=False)
        safe_url = escape(status_url, quote=True)
        html_parts.append(
            f'<p><a href="{safe_url}">View live status for {safe_label}</a></p>',
        )
    else:
        html_parts.append(
            "<p>Open Automations → Status in domesti-bot for live condition details.</p>",
        )
    if instance_url is not None:
        safe_instance = escape(instance_url, quote=True)
        html_parts.append(
            f'<p>Instance: <a href="{safe_instance}">{safe_instance}</a></p>',
        )
    append_provenance_footer(
        plain_parts,
        html_parts,
        provenance=rule_fire_provenance_footer(rule.id, dry_run=dry_run),
    )
    return "\n".join(plain_parts) + "\n", "".join(html_parts)


def format_reaction_duration_s(elapsed_s: float) -> str:
    """Format noticed→fired elapsed seconds for rule-fire emails."""
    seconds = max(0.0, float(elapsed_s))
    if seconds < 60.0:
        return f"{seconds:.3f} s"
    minutes = seconds / 60.0
    if minutes < 60.0:
        return f"{minutes:.3f} min"
    hours = minutes / 60.0
    return f"{hours:.3f} h"


def format_rule_fire_timing_for_log(
    *,
    device_state_changed_at: float | None = None,
    fire_at: float | None,
    fire_source: str | None = None,
    noticed_at: float | None,
    timezone: str | ZoneInfo | None = None,
    trigger_device_display: str | None = None,
) -> str | None:
    """Return a compact timing summary for operator-facing rule-fire logs."""
    lines = format_rule_fire_timing_lines(
        device_state_changed_at=device_state_changed_at,
        fire_at=fire_at,
        fire_source=fire_source,
        noticed_at=noticed_at,
        timezone=timezone,
        trigger_device_display=trigger_device_display,
    )
    if not lines:
        return None
    return "; ".join(lines)


def format_rule_fire_timing_lines(
    *,
    device_state_changed_at: float | None = None,
    fire_at: float | None,
    fire_source: str | None = None,
    noticed_at: float | None,
    timezone: str | ZoneInfo | None = None,
    trigger_device_display: str | None = None,
) -> tuple[str, ...]:
    """Return Timing section lines when both noticed and fired epochs are known."""
    if noticed_at is None or fire_at is None:
        return ()
    source = (fire_source or "immediate").strip() or "immediate"
    lines: list[str] = []
    device = (trigger_device_display or "").strip()
    if device:
        lines.append(RULE_FIRE_DEVICE_TEMPLATE.format(device=device))
    if device_state_changed_at is not None:
        changed = format_completed_at_local(device_state_changed_at, timezone=timezone)
        lines.append(RULE_FIRE_DEVICE_STATE_CHANGED_TEMPLATE.format(when=changed))
    noticed = format_completed_at_local(noticed_at, timezone=timezone)
    fired = format_completed_at_local(fire_at, timezone=timezone)
    reaction = format_reaction_duration_s(fire_at - noticed_at)
    lines.extend(
        (
            RULE_FIRE_NOTICED_TEMPLATE.format(when=noticed, source=source),
            RULE_FIRE_FIRED_TEMPLATE.format(when=fired),
            RULE_FIRE_REACTION_TEMPLATE.format(duration=reaction),
        )
    )
    return tuple(lines)


def format_completed_at_local(
    completed_at: float,
    *,
    timezone: str | ZoneInfo | None = None,
) -> str:
    """Format an action completion epoch as home-timezone local time with UTC in parentheses.

    Uses ``settings_location.timezone`` when ``timezone`` is omitted (same IANA zone
    as schedules / astronomical windows). The zone label is the abbreviation when
    available (e.g. ``EDT``), otherwise the IANA name or UTC offset, and the same
    instant follows in UTC. Includes milliseconds so sub-second reaction / action
    gaps are visible in mail.
    """
    return format_local_with_utc(completed_at, timezone=timezone, millis=True)


def format_device_action_outcome_line(outcome: RuleDeviceActionOutcome) -> str:
    """Format one device outcome line for notification email."""
    family = outcome.family_id.display_name()
    when = format_completed_at_local(outcome.completed_at)
    device = format_device_display(outcome.device_id, outcome.display_name)
    if outcome.skipped_reason is not None:
        return RULE_FIRE_VISITOR_MODE_SKIPPED_TEMPLATE.format(
            device=device,
            family=family,
            verb=outcome.action.display_label(),
            when=when,
        )
    if not outcome.succeeded:
        before = outcome.before_state or "unknown"
        after = outcome.after_state or "unknown"
        detail = f": {outcome.error}" if outcome.error else ""
        if before == after:
            return f"{device} ({family}): failed{detail} at {when}"
        return f"{device} ({family}): {before} → {after} — failed{detail} at {when}"
    before = outcome.before_state or "unknown"
    after = outcome.after_state or "unknown"
    line = f"{device} ({family}): {before} → {after}"
    if outcome.probable:
        line = f"{line} (probable)"
    return f"{line} at {when}"


def format_device_action_outcomes(
    outcomes: tuple[RuleDeviceActionOutcome, ...],
) -> tuple[str, ...]:
    """Format changed or failed device outcomes for notification email."""
    return summarize_device_action_outcomes(outcomes).changed_lines


def format_devices_already_in_desired_state_message(
    outcomes: tuple[RuleDeviceActionOutcome, ...],
) -> str:
    """Return copy when every device was already in the target state."""
    labels = sorted(
        {expected_state_for_action_type(outcome.action) for outcome in outcomes},
    )
    joined = ", ".join(labels)
    return f"All devices already in their desired ({joined}) state."


def format_dry_run_action_line(action: RuleDeviceActionOut, *, device_display: str) -> str:
    """Return one "would have done" line, e.g. ``Open Kristen's side (Tailwind)``."""
    verb = action.action.display_label().capitalize()
    family = action.family_id.display_name()
    delay_s = action.delay_s or 0
    if delay_s <= 0:
        suffix = ""
    elif delay_s % _SECONDS_PER_MINUTE == 0:
        suffix = f", after {format_duration_minutes(delay_s // _SECONDS_PER_MINUTE)}"
    else:
        suffix = f", after {delay_s} seconds"
    return f"{verb} {device_display} ({family}){suffix}"


def rule_automation_status_url(cache_path: Path | None, rule_id: str) -> str | None:
    """Return a deep link to the rule on the Automations Status tab, if known."""
    base = domesti_public_base_url(cache_path)
    if base is None:
        return None
    slug = quote(rule_id.strip(), safe="")
    if slug == "":
        return None
    return with_instance_hash(base, f"#/automations/status/{slug}")


def summarize_device_action_outcomes(
    outcomes: tuple[RuleDeviceActionOutcome, ...],
) -> DeviceActionEmailSummary:
    """Summarize device outcomes for email: changes only, or an all-clear line."""
    if not outcomes:
        return DeviceActionEmailSummary(changed_lines=(), no_change_message=None)
    changed_lines = tuple(
        format_device_action_outcome_line(outcome)
        for outcome in outcomes
        if not outcome.succeeded or _device_state_changed(outcome)
    )
    if changed_lines:
        return DeviceActionEmailSummary(
            changed_lines=changed_lines,
            no_change_message=None,
        )
    return DeviceActionEmailSummary(
        changed_lines=(),
        no_change_message=format_devices_already_in_desired_state_message(outcomes),
    )


def _device_state_changed(outcome: RuleDeviceActionOutcome) -> bool:
    before = outcome.before_state
    after = outcome.after_state
    if before is None or after is None:
        return before != after
    return before != after
