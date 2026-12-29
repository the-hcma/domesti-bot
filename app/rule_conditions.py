"""Server-side automation rule condition evaluation for the Status tab."""

from __future__ import annotations

import itertools
import logging
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from astral import LocationInfo
from astral.sun import sun

from app.api.schemas import (
    AfterLocalTimeCondition,
    AfterSunsetCondition,
    AllConditionsCondition,
    AnyConditionsCondition,
    BeforeLocalTimeCondition,
    BeforeSunriseCondition,
    BeforeSunsetCondition,
    DaylightCondition,
    DaysOfWeekCondition,
    DeviceNotManuallyOffWithinCondition,
    DevicesAllInStateCondition,
    DevicesAnyInStateCondition,
    DevicesAnyInStateForSCondition,
    DevicesAnyTransitionedToStateCondition,
    Ep1ReadingCompareCondition,
    GeofenceOut,
    LocalTimeWindowCondition,
    RuleConditionDeviceRefOut,
    RuleConditionOut,
    RuleConditionStatusOut,
    RuleOut,
    RulesSunOut,
    SettingsLocationOut,
    UserLocationOut,
    UsersArrivedTogetherCondition,
    UsersInsideGeofenceCondition,
    UsersInsideGeofenceForSCondition,
    UsersMinDistanceFromHomeMCondition,
    UsersOutsideGeofenceCondition,
    UsersOutsideGeofenceForSCondition,
    UsersTogetherCondition,
)
from app.astronomical_phrasing import anchor_clause, parse_local_iso, unreachable_window_reason
from app.automation_rules_loader import AutomationRulesLoadError, load_settings_location
from app.device_display import format_device_display
from app.device_enums import (
    DeviceConditionState,
    DeviceFamilyId,
    Ep1ReadingComparison,
    RuleActionDirection,
    RuleEvaluationCause,
    RuleTrigger,
)
from app.device_rule_wake import DeviceBoolTransition, format_bool_state_label
from app.home_location import try_resolve_home_location
from app.presence_connection_type import connection_type_is_wifi
from app.presence_wifi import normalize_wifi_ssid, wifi_ssids_match
from app.rule_actions import (
    cached_ep1_is_occupied,
    cached_ep1_reading,
    cached_kasa_is_on,
    cached_sonos_is_playing,
    cached_tailwind_is_open,
    cached_vizio_is_on,
    lookup_preferred_label,
)
from app.rule_validation import resolve_device_ref_to_backend_id, resolve_roster_user_id
from app.time_display import format_local_with_utc
from app.users_together import (
    DEFAULT_CARRY_MIN_CONFIDENCE,
    ApartBasis,
    TogetherBasis,
    TogetherEstimate,
    TogetherParams,
    TrackFix,
    UnknownReason,
    estimate_together,
)
from app.wifi_home_presence import (
    location_within_wifi_home_proximity,
    wifi_home_geofence_ids,
    wifi_home_presence_applies,
)

if TYPE_CHECKING:
    from app.domesti_bot_cli import DeviceManagersState

_LOGGER = logging.getLogger(__name__)

DEVICE_TRANSITION_LABEL = "Any device changes to {state}"
DEVICE_TRANSITION_MET_DETAIL = "{device} changed from {previous} to {current}"
DEVICE_TRANSITION_OTHER_DETAIL = "{device} changed from {previous} to {current}, not to {state}"
DEVICE_TRANSITION_WAITING_DETAIL = (
    "Waiting for {devices} to change to {state} (checked each time the device state is polled)"
)
MINUTES_PER_DAY = 24 * 60
NOT_MANUALLY_OFF_ELAPSED_DETAIL = "{device} was turned off by hand {elapsed} ago (more than {window})"
NOT_MANUALLY_OFF_NEVER_DETAIL = "{device} has not been turned off by hand"
NOT_MANUALLY_OFF_UNRESOLVED_DETAIL = "{device} not found"
NOT_MANUALLY_OFF_WAITING_DETAIL = "{device} was turned off by hand {elapsed} ago; waiting {remaining} more"
_HHMM_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
_DAY_NAMES = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
LOCATION_HISTORY_WALKBACK_MAX_S = 600.0


@dataclass(frozen=True)
class ManualOffHold:
    """A ``device_not_manually_off_within`` condition that is holding a rule off."""

    detail: str
    device_label: str
    off_at: float
    window_label: str


@dataclass(frozen=True)
class RuleEvaluationContext:
    """Inputs required to evaluate one rule's conditions."""

    geofences: tuple[GeofenceOut, ...]
    now: datetime
    roster_user_id_lookup: dict[str, str]
    sun: RulesSunOut
    timezone: ZoneInfo
    user_display_names: dict[str, str]
    user_locations: dict[str, UserLocationOut]
    device_bool_since: dict[tuple[DeviceFamilyId, str], float] = field(
        default_factory=dict,
    )
    device_bool_value: dict[tuple[DeviceFamilyId, str], bool] = field(
        default_factory=dict,
    )
    device_manual_off_at: dict[tuple[DeviceFamilyId, str], float] = field(
        default_factory=dict,
    )
    # End of the presence-sensor grace a late arrival started (domesti-bot#1034); ``None`` when there has been no
    # late arrival or the grace is off. While ``now`` is before it, EP1 "clear for N seconds" is not met.
    arrival_grace_until: float | None = None
    device_state: DeviceManagersState | None = None
    # The bool change that woke this ``device_state`` pass, if any; only
    # ``devices_any_transitioned_to_state`` reads it.
    device_transition: DeviceBoolTransition | None = None
    geofence_inside_since: dict[tuple[str, str], float] = field(default_factory=dict)
    geofence_outside_since: dict[tuple[str, str], float] = field(default_factory=dict)
    geofence_presence_episode: dict[tuple[str, str], int] = field(default_factory=dict)
    scheduled_inside_dwell_consumed_episode: dict[tuple[str, str, str], int] = field(
        default_factory=dict,
    )
    scheduled_outside_dwell_consumed_episode: dict[tuple[str, str, str], int] = field(
        default_factory=dict,
    )
    user_home_wifi_bssid: dict[str, str | None] = field(default_factory=dict)
    user_home_wifi_ssid: dict[str, str | None] = field(default_factory=dict)
    user_location_history: dict[str, tuple[UserLocationOut, ...]] = field(
        default_factory=dict,
    )
    # Reports over the longer ``STATIONARY_REPORT_WINDOW_S``, which only ``users_together`` reads: a phone that
    # re-sends one old fix is recognized by its reports, which can be older than the walkback window.
    user_location_reports: dict[str, tuple[UserLocationOut, ...]] = field(
        default_factory=dict,
    )
    walkback_max_s: float = LOCATION_HISTORY_WALKBACK_MAX_S
    # Why this pass is running; edge-triggered passes evaluate geofence rows as
    # enter/leave edges, while scheduled passes treat them as steady state.
    triggered_by: RuleEvaluationCause = RuleEvaluationCause.EDGE

    def resolve_user_id(self, reference: str) -> str | None:
        return resolve_roster_user_id(reference, self.roster_user_id_lookup)


@dataclass(frozen=True)
class RuleEvaluationResult:
    """Per-rule condition evaluation for the Status tab."""

    all_met: bool
    conditions: list[RuleConditionStatusOut]


@dataclass(frozen=True)
class TogetherPair:
    """One pair of listed users and the estimate of how likely they travel together."""

    estimate: TogetherEstimate
    names: tuple[str, str]
    roster_user_ids: tuple[str, str]


def compute_rules_sun_out(
    settings: SettingsLocationOut,
    *,
    now: datetime | None = None,
) -> RulesSunOut:
    """Return today's sunrise/sunset at the configured home location."""
    tz = ZoneInfo(settings.timezone)
    effective_now = _coerce_now(now, tz)
    location = LocationInfo(
        "",
        "",
        settings.timezone,
        settings.lat,
        settings.lon,
    )
    solar = sun(location.observer, date=effective_now.date(), tzinfo=tz)
    sunrise_at = solar["sunrise"]
    sunset_at = solar["sunset"]
    is_dark = effective_now < sunrise_at or effective_now >= sunset_at
    return RulesSunOut(
        is_dark=is_dark,
        sunrise_at=_to_iso_z(sunrise_at),
        sunset_at=_to_iso_z(sunset_at),
    )


def consume_scheduled_dwell_episodes_for_fire(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
    *,
    consumed_inside: dict[tuple[str, str, str], int],
    consumed_outside: dict[tuple[str, str, str], int],
) -> None:
    """Record the current geofence presence episode for each dwell condition user."""
    for condition in iter_dwell_for_s_conditions(rule.conditions.all):
        if isinstance(condition, UsersOutsideGeofenceForSCondition):
            target = consumed_outside
        else:
            target = consumed_inside
        for rule_user_id in condition.user_ids:
            roster_user_id = ctx.resolve_user_id(rule_user_id)
            if roster_user_id is None:
                continue
            episode = ctx.geofence_presence_episode.get(
                (roster_user_id, condition.geofence_id),
                0,
            )
            target[(rule.id, roster_user_id, condition.geofence_id)] = episode


def evaluate_rule(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleEvaluationResult:
    """Evaluate top-level ``conditions.all`` rows for one rule."""
    conditions = [_evaluate_condition(condition, rule, ctx) for condition in rule.conditions.all]
    if RuleTrigger.EDGE_TRUE in rule.triggers and ctx.triggered_by == RuleEvaluationCause.EDGE:
        steady_rows = [
            row
            for row, condition in zip(conditions, rule.conditions.all, strict=True)
            if _counts_for_steady_armed_state(condition)
        ]
        if steady_rows:
            all_met = rule.enabled and all(row.met for row in steady_rows)
        else:
            all_met = rule.enabled
    else:
        all_met = rule.enabled and all(row.met for row in conditions)
    return RuleEvaluationResult(
        all_met=all_met,
        conditions=conditions,
    )


def evaluate_rule_conditions_met(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> bool:
    """Return whether every top-level condition is currently met."""
    return evaluate_rule(rule, ctx).all_met


def manual_off_holds(
    rule: RuleOut,
    evaluation: RuleEvaluationResult,
    ctx: RuleEvaluationContext,
) -> tuple[ManualOffHold, ...]:
    """Return the manual-off holds when they are the only thing keeping a rule from firing.

    Empty when every condition is met, when any other condition is also unmet
    (the rule would not have fired anyway), or when a hold cannot be tied to a
    recorded turn-off (an unresolved device reference). An edge-triggered rule's
    geofence rows describe the event that triggered it and are never "met", so
    they do not count as blockers.
    """
    edge_pass = RuleTrigger.EDGE_TRUE in rule.triggers and ctx.triggered_by == RuleEvaluationCause.EDGE
    holds: list[ManualOffHold] = []
    for row in evaluation.conditions:
        if row.met or (edge_pass and not _counts_for_steady_armed_state(row.condition)):
            continue
        row_holds = _holds_blocking_condition(row.condition, rule, ctx)
        if not row_holds:
            return ()
        holds.extend(row_holds)
    return tuple(holds)


def rule_eligible_since(rule: RuleOut, ctx: RuleEvaluationContext) -> float | None:
    """Return the epoch instant the rule's opening-type temporal gate last opened.

    Considers ``after_local_time``, ``local_time_window`` (its ``start_hhmm``),
    and ``after_sunset`` — gates that turn on partway through the day. A rule
    that is currently blocked by one of these gates (not yet open) does not
    contribute an instant — ``all_met`` is already false for other reasons, so
    there is nothing to clamp. ``before_local_time`` / ``before_sunrise``
    reopen at local midnight each day (the condition is unmet from the close
    time until then) — when currently open, they contribute today's local
    midnight so a streak that predates midnight does not count either.
    ``before_sunset`` is the same shape but anchored on sunrise instead of
    midnight (it excludes the pre-dawn hours) — when currently open, it
    contributes today's sunrise.

    Descends into nested ``all`` groups (every child must hold, so a temporal
    gate nested under ``all`` constrains eligibility exactly like a top-level
    one — combined with every other top-level/``all`` gate by taking the
    *latest* opening instant, since the rule needs every one of them open).

    Descends into ``any`` groups too, but only includes a gate nested there
    when no other, non-temporal sibling in the same group is already met —
    see ``_any_group_temporal_candidates``: a temporal gate nested under
    ``any`` is optional (the group can be satisfied by a sibling branch
    instead), so it must clamp only when the group's truth currently depends
    on it. Under- rather than over-clamping stays the default whenever that
    can't be determined (siblings outside the safe-to-evaluate allowlist,
    e.g. another duration condition or a nested group, are conservatively
    treated as not proving the gate is unnecessary). When an ``any`` group
    has *multiple* currently-open temporal children (e.g.
    ``any = [after_local_time("21:00"), before_local_time("23:00")]`` — both
    open at 21:10), the group itself has been satisfiable since the
    *earliest* of them, not the latest: unlike ``all``/independent top-level
    gates, an ``any`` group needs only one alternative open, so the whole
    group's own contribution is the minimum among its currently-open
    children — see ``_any_group_opening_minutes``. That single per-group
    instant is then combined with every other top-level/``all`` gate the
    normal (maximum) way.

    Duration/dwell conditions (``devices_any_in_state_for_s`` and friends) use
    this to stop counting elapsed time that accrued before the rule could have
    fired: ``max(raw_streak_since, rule_eligible_since)``. The rule-fire
    notification email applies the same clamp to ``noticed_at`` /
    ``device_state_changed_at`` so "Reaction" reflects real engine latency
    instead of time that elapsed while the rule could not have fired. Returns
    ``None`` when the rule carries none of the counted gate types, so callers
    apply no clamp.
    """
    now_minutes = _local_minutes_from_dt(ctx.now)
    opening_minutes: list[tuple[int, int]] = []  # (minutes_of_day, day_offset)
    pending: list[RuleConditionOut] = list(rule.conditions.all)
    while pending:
        condition = pending.pop()
        if isinstance(condition, AllConditionsCondition):
            pending.extend(condition.conditions)
        elif isinstance(condition, AnyConditionsCondition):
            group_opening = _any_group_opening_minutes(condition, rule, ctx, now_minutes)
            if group_opening is not None:
                opening_minutes.append(group_opening)
        else:
            opening = _temporal_gate_opening_minutes(condition, ctx, now_minutes)
            if opening is not None:
                opening_minutes.append(opening)
    if not opening_minutes:
        return None
    local_midnight = ctx.now.replace(hour=0, minute=0, second=0, microsecond=0)
    return max(
        (local_midnight + timedelta(days=day_offset, minutes=minutes)).timestamp()
        for minutes, day_offset in opening_minutes
    )


def users_any_inside_home_geofence(
    *,
    ctx: RuleEvaluationContext,
    min_location_accuracy_m: int,
    user_ids: Sequence[str],
    home_ids: frozenset[str],
) -> bool:
    """Return whether any listed user currently counts as inside a home geofence.

    ``home_ids`` must come from :func:`app.wifi_home_presence.home_geofence_ids`
    (or an empty set when unresolved). Uses the same accuracy / WiFi-home rules
    as ``users_inside_geofence``. Fail closed when ``home_ids`` is empty.
    """
    if not home_ids:
        return False
    now_epoch = ctx.now.timestamp()
    for geofence_id in home_ids:
        geofence = next(
            (row for row in ctx.geofences if row.geofence_id == geofence_id),
            None,
        )
        if geofence is None or not geofence.enabled:
            continue
        for rule_user_id in user_ids:
            roster_user_id = ctx.resolve_user_id(rule_user_id)
            if roster_user_id is None:
                continue
            location = ctx.user_locations.get(roster_user_id)
            if location is None:
                continue
            effective = _resolved_location_for_geofence_rule(
                location,
                ctx.user_location_history.get(roster_user_id, ()),
                geofence_id=geofence_id,
                min_accuracy_m=min_location_accuracy_m,
                now_epoch=now_epoch,
                ctx=ctx,
                roster_user_id=roster_user_id,
            )
            if effective is None:
                continue
            counts_inside, _used_wifi = _user_counts_inside_geofence_for_rule(
                effective,
                geofence,
                geofence_id,
                min_location_accuracy_m,
                ctx,
                roster_user_id,
            )
            if counts_inside:
                return True
    return False


def users_min_distance_from_home_met(
    *,
    ctx: RuleEvaluationContext,
    min_distance_m: float,
    min_location_accuracy_m: int,
    user_ids: Sequence[str],
) -> bool:
    """Return whether every listed user is at least ``min_distance_m`` from home.

    Fail closed when home is unconfigured, a roster id is unknown, or a usable
    location is missing / too inaccurate / stale. Shared by the rule condition
    and the vacation-mode latch.
    """
    home = try_resolve_home_location(load_settings_location())
    if home is None:
        _LOGGER.warning(
            "[rules] users_min_distance_from_home_met: home location is not "
            "configured (settings_location lat/lon) — treating as unmet",
        )
        return False
    now_epoch = ctx.now.timestamp()
    for rule_user_id in user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            return False
        latest = ctx.user_locations.get(roster_user_id)
        if latest is None:
            return False
        effective = _effective_location_for_rule(
            latest,
            ctx.user_location_history.get(roster_user_id, ()),
            min_accuracy_m=min_location_accuracy_m,
            now_epoch=now_epoch,
            walkback_max_s=ctx.walkback_max_s,
        )
        if effective is None:
            return False
        distance_m = _haversine_m(
            effective.lat,
            effective.lon,
            home.lat,
            home.lon,
        )
        if distance_m < min_distance_m:
            return False
    return True


def _holds_blocking_condition(
    condition: RuleConditionOut,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> tuple[ManualOffHold, ...] | None:
    """Return the manual-off holds that are the only reason ``condition`` is unmet.

    ``None`` when something else also blocks it, or a hold has no recorded
    turn-off. Looks inside ``all`` (every unmet child must be a hold) and
    ``any`` (no child may be met, and every child must be a hold).
    """
    if isinstance(condition, DeviceNotManuallyOffWithinCondition):
        if ctx.device_state is None:
            return None
        backend_id = resolve_device_ref_to_backend_id(
            ctx.device_state,
            family_id=condition.device.family_id,
            device_ref=condition.device.device_id.strip(),
        )
        off_at = None if backend_id is None else ctx.device_manual_off_at.get((condition.device.family_id, backend_id))
        if off_at is None:
            return None
        return (
            ManualOffHold(
                detail=_evaluate_condition(condition, rule, ctx).detail,
                device_label=_device_condition_display_label(ctx, condition.device),
                off_at=off_at,
                window_label=_format_dwell_need_s(condition.window_s),
            ),
        )
    if isinstance(condition, (AllConditionsCondition, AnyConditionsCondition)):
        is_any = isinstance(condition, AnyConditionsCondition)
        holds: list[ManualOffHold] = []
        for child in condition.conditions:
            if _evaluate_condition(child, rule, ctx).met:
                if is_any:
                    return None
                continue
            child_holds = _holds_blocking_condition(child, rule, ctx)
            if not child_holds:
                return None
            holds.extend(child_holds)
        return tuple(holds) or None
    return None


def _coerce_now(now: datetime | None, tz: ZoneInfo) -> datetime:
    if now is None:
        return datetime.now(tz)
    if now.tzinfo is None:
        return now.replace(tzinfo=tz)
    return now.astimezone(tz)


def _conditions_are_presence_only(
    conditions: list[RuleConditionOut],
) -> bool:
    if not conditions:
        return False
    return all(
        isinstance(
            condition,
            (
                UsersInsideGeofenceCondition,
                UsersInsideGeofenceForSCondition,
                UsersOutsideGeofenceCondition,
            ),
        )
        for condition in conditions
    )


def _cached_device_is_occupied(
    ctx: RuleEvaluationContext,
    ref: RuleConditionDeviceRefOut,
) -> bool | None:
    if ctx.device_state is None:
        return None
    if ref.family_id != DeviceFamilyId.EP1:
        return None
    return cached_ep1_is_occupied(ctx.device_state, ref.device_id)


def _cached_device_is_on(
    ctx: RuleEvaluationContext,
    ref: RuleConditionDeviceRefOut,
) -> bool | None:
    if ctx.device_state is None:
        return None
    state = ctx.device_state
    match ref.family_id:
        case DeviceFamilyId.KASA:
            return cached_kasa_is_on(state, ref.device_id)
        case DeviceFamilyId.SONOS:
            return cached_sonos_is_playing(state, ref.device_id)
        case DeviceFamilyId.VIZIO:
            return cached_vizio_is_on(state, ref.device_id)
        case _:
            return None


def _counts_for_steady_armed_state(condition: RuleConditionOut) -> bool:
    if isinstance(
        condition,
        (
            UsersInsideGeofenceCondition,
            UsersInsideGeofenceForSCondition,
            UsersOutsideGeofenceCondition,
            UsersOutsideGeofenceForSCondition,
        ),
    ):
        return False
    if isinstance(condition, AllConditionsCondition):
        return any(_counts_for_steady_armed_state(child) for child in condition.conditions)
    if isinstance(condition, AnyConditionsCondition):
        return any(_counts_for_steady_armed_state(child) for child in condition.conditions)
    return True


def _accurate_inside_from_location(
    location: UserLocationOut | None,
    geofence: GeofenceOut,
    geofence_id: str,
    min_accuracy_m: int,
    ctx: RuleEvaluationContext,
    roster_user_id: str,
) -> bool | None:
    """Return inside/outside from an accurate location reading, or None when unusable."""
    if location is None:
        return None
    counts_inside, used_wifi = _user_counts_inside_geofence_for_rule(
        location,
        geofence,
        geofence_id,
        min_accuracy_m,
        ctx,
        roster_user_id,
    )
    if used_wifi:
        return True
    if not _location_usable_for_rule(location, min_accuracy_m):
        return None
    if counts_inside:
        return True
    return False


# Condition types safe to re-evaluate from inside rule_eligible_since when
# deciding whether an any-group's temporal children should clamp: none of
# their evaluators call rule_eligible_since, so evaluating them here cannot
# recurse back into the duration-condition evaluators that call this module
# function in the first place. Deliberately excludes *_for_s duration
# conditions and nested all/any groups — see rule_eligible_since's docstring.
_ANY_GROUP_SAFE_TO_EVALUATE_TYPES: tuple[type[RuleConditionOut], ...] = (
    DaylightCondition,
    DaysOfWeekCondition,
    DeviceNotManuallyOffWithinCondition,
    DevicesAllInStateCondition,
    DevicesAnyInStateCondition,
    Ep1ReadingCompareCondition,
    UsersArrivedTogetherCondition,
    UsersInsideGeofenceCondition,
    UsersMinDistanceFromHomeMCondition,
    UsersOutsideGeofenceCondition,
    UsersTogetherCondition,
)

_ANY_GROUP_TEMPORAL_GATE_TYPES: tuple[type[RuleConditionOut], ...] = (
    AfterLocalTimeCondition,
    AfterSunsetCondition,
    BeforeLocalTimeCondition,
    BeforeSunriseCondition,
    BeforeSunsetCondition,
    LocalTimeWindowCondition,
)


def _any_group_opening_minutes(
    condition: AnyConditionsCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
    now_minutes: int,
) -> tuple[int, int] | None:
    """Return the any-group's own ``(minutes_of_day, day_offset)`` contribution.

    An ``any`` group needs only one child open, so — unlike ``all``/independent
    top-level gates, which need every one of them open and therefore combine
    by taking the *latest* opening instant — the group itself has been
    satisfiable since the *earliest* of its currently-open temporal children.
    Returns ``None`` when ``_any_group_temporal_candidates`` finds no clamp
    candidates, or none of them are currently open.
    """
    candidates = _any_group_temporal_candidates(condition, rule, ctx)
    openings = [
        opening
        for child in candidates
        if (opening := _temporal_gate_opening_minutes(child, ctx, now_minutes)) is not None
    ]
    if not openings:
        return None
    return min(openings, key=lambda opening: (opening[1], opening[0]))


def _any_group_temporal_candidates(
    condition: AnyConditionsCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> list[RuleConditionOut]:
    """Return ``condition``'s temporal-gate children that should clamp eligibility.

    An ``any`` group is satisfied by *any* child, so a temporal gate nested in
    one is optional — the group may be true via a sibling branch instead, in
    which case the gate must not clamp the whole rule's dwell duration. This
    checks whether a sibling from ``_ANY_GROUP_SAFE_TO_EVALUATE_TYPES`` is
    currently met without needing the gate; if so, the group didn't need the
    gate, so no temporal children are returned. Siblings outside that
    allowlist (duration conditions, nested groups) are conservatively treated
    as "cannot prove the group is satisfied without the gate" rather than
    evaluated directly, to avoid recursing back into rule_eligible_since.
    """
    temporal_children = [c for c in condition.conditions if isinstance(c, _ANY_GROUP_TEMPORAL_GATE_TYPES)]
    if not temporal_children:
        return []
    safe_children = [c for c in condition.conditions if isinstance(c, _ANY_GROUP_SAFE_TO_EVALUATE_TYPES)]
    already_satisfied = any(_evaluate_condition(child, rule, ctx).met for child in safe_children)
    if already_satisfied:
        return []
    return temporal_children


def _temporal_gate_opening_minutes(
    condition: RuleConditionOut,
    ctx: RuleEvaluationContext,
    now_minutes: int,
) -> tuple[int, int] | None:
    """Return ``(minutes_of_day, day_offset)`` for when ``condition`` last
    opened, or ``None`` when it is not one of the counted temporal gate types
    (``after_local_time``, ``local_time_window``, ``after_sunset``,
    ``before_local_time``, ``before_sunrise``, ``before_sunset``) or is not
    currently open. Shared by ``rule_eligible_since``'s top-level/``all``
    traversal and ``_any_group_opening_minutes``.
    """
    if isinstance(condition, AfterLocalTimeCondition):
        target = _parse_hhmm(condition.time_hhmm)
        if target is not None and now_minutes >= target:
            return (target, 0)
        return None
    if isinstance(condition, LocalTimeWindowCondition):
        start = _parse_hhmm(condition.start_hhmm)
        end = _parse_hhmm(condition.end_hhmm)
        if start is None or end is None:
            return None
        if start <= end:
            if start <= now_minutes < end:
                return (start, 0)
            return None
        if now_minutes >= start:
            return (start, 0)
        if now_minutes < end:
            # Overnight wrap tail — the window opened yesterday.
            return (start, -1)
        return None
    if isinstance(condition, AfterSunsetCondition):
        sunset_minutes = _local_minutes_from_iso(ctx.sun.sunset_at, ctx.timezone)
        start = sunset_minutes + condition.offset_minutes
        if start < MINUTES_PER_DAY and now_minutes >= start:
            return (start, 0)
        return None
    if isinstance(condition, BeforeLocalTimeCondition):
        target = _parse_hhmm(condition.time_hhmm)
        if target is not None and now_minutes < target:
            # Open since local midnight today, not "always open".
            return (0, 0)
        return None
    if isinstance(condition, BeforeSunriseCondition):
        sunrise_minutes = _local_minutes_from_iso(ctx.sun.sunrise_at, ctx.timezone)
        end = sunrise_minutes + condition.offset_minutes
        if now_minutes < end:
            return (0, 0)
        return None
    if isinstance(condition, BeforeSunsetCondition):
        sunrise_minutes = _local_minutes_from_iso(ctx.sun.sunrise_at, ctx.timezone)
        sunset_minutes = _local_minutes_from_iso(ctx.sun.sunset_at, ctx.timezone)
        if _is_in_before_sunset_window(now_minutes, sunrise_minutes, sunset_minutes, condition.offset_minutes):
            return (sunrise_minutes, 0)
        return None
    return None


def _device_condition_power_labels(
    devices: list[RuleConditionDeviceRefOut],
    ctx: RuleEvaluationContext,
    *,
    fail_fast_unmet: bool = False,
    short_circuit_match: DeviceConditionState | None = None,
) -> tuple[list[str], list[str], list[str]]:
    on_labels: list[str] = []
    off_labels: list[str] = []
    missing_labels: list[str] = []
    for ref in devices:
        label = _device_condition_display_label(ctx, ref)
        is_on = _cached_device_is_on(ctx, ref)
        if is_on is None:
            if ref.family_id in (
                DeviceFamilyId.KASA,
                DeviceFamilyId.SONOS,
                DeviceFamilyId.VIZIO,
            ):
                missing_labels.append(label)
            else:
                missing_labels.append(
                    f"{label} (unsupported family {ref.family_id.value})",
                )
            if fail_fast_unmet:
                break
        elif is_on:
            on_labels.append(label)
            if short_circuit_match == DeviceConditionState.ON:
                break
        else:
            off_labels.append(label)
            if short_circuit_match == DeviceConditionState.OFF or fail_fast_unmet:
                break
    return on_labels, off_labels, missing_labels


def _cached_device_is_open(
    ctx: RuleEvaluationContext,
    ref: RuleConditionDeviceRefOut,
) -> bool | None:
    state = ctx.device_state
    if state is None:
        return None
    match ref.family_id:
        case DeviceFamilyId.TAILWIND:
            return cached_tailwind_is_open(state, ref.device_id)
        case _:
            return None


def _cached_device_matches_state(
    ctx: RuleEvaluationContext,
    ref: RuleConditionDeviceRefOut,
    state: DeviceConditionState,
) -> bool | None:
    """Return whether ``ref`` currently matches ``state``, or None when unknown."""
    if not state.supported_by_family(ref.family_id):
        return None
    match state:
        case DeviceConditionState.ON | DeviceConditionState.PLAYING:
            return _cached_device_is_on(ctx, ref)
        case DeviceConditionState.OFF | DeviceConditionState.PAUSED:
            is_on = _cached_device_is_on(ctx, ref)
            if is_on is None:
                return None
            return not is_on
        case DeviceConditionState.OPEN:
            return _cached_device_is_open(ctx, ref)
        case DeviceConditionState.CLOSED:
            is_open = _cached_device_is_open(ctx, ref)
            if is_open is None:
                return None
            return not is_open
        case DeviceConditionState.OCCUPIED:
            return _cached_device_is_occupied(ctx, ref)
        case DeviceConditionState.CLEAR:
            is_occupied = _cached_device_is_occupied(ctx, ref)
            if is_occupied is None:
                return None
            return not is_occupied


def _complementary_device_state_label(state: DeviceConditionState) -> str:
    """Return the opposite state label used in unmet any/all status details."""
    match state:
        case DeviceConditionState.CLEAR:
            return DeviceConditionState.OCCUPIED.value
        case DeviceConditionState.CLOSED:
            return DeviceConditionState.OPEN.value
        case DeviceConditionState.OCCUPIED:
            return DeviceConditionState.CLEAR.value
        case DeviceConditionState.OFF:
            return DeviceConditionState.ON.value
        case DeviceConditionState.ON:
            return DeviceConditionState.OFF.value
        case DeviceConditionState.OPEN:
            return DeviceConditionState.CLOSED.value
        case DeviceConditionState.PAUSED:
            return DeviceConditionState.PLAYING.value
        case DeviceConditionState.PLAYING:
            return DeviceConditionState.PAUSED.value


def _device_bool_since_for_ref(
    ctx: RuleEvaluationContext,
    ref: RuleConditionDeviceRefOut,
) -> float | None:
    """Return streak start for ``ref`` using backend id when resolvable."""
    backend_id = ref.device_id.strip()
    if ctx.device_state is not None:
        resolved = resolve_device_ref_to_backend_id(
            ctx.device_state,
            family_id=ref.family_id,
            device_ref=backend_id,
        )
        if resolved is not None:
            backend_id = resolved
    return ctx.device_bool_since.get((ref.family_id, backend_id))


def _device_condition_display_label(
    ctx: RuleEvaluationContext,
    ref: RuleConditionDeviceRefOut,
) -> str:
    """Return ``Name (mac)`` using live preferred_label when available, else rule snapshot."""
    device_id = ref.device_id.strip()
    live: str | None = None
    if ctx.device_state is not None:
        live = lookup_preferred_label(
            ctx.device_state,
            family_id=ref.family_id,
            device_id=device_id,
        )
    display_name: str | None = None
    for candidate in (live, ref.display_name):
        if candidate is None:
            continue
        trimmed = candidate.strip()
        if trimmed != "" and trimmed.casefold() != device_id.casefold():
            display_name = trimmed
            break
    return format_device_display(device_id, display_name)


def _device_condition_open_labels(
    devices: list[RuleConditionDeviceRefOut],
    ctx: RuleEvaluationContext,
    *,
    fail_fast_unmet: bool = False,
    short_circuit_match: DeviceConditionState | None = None,
) -> tuple[list[str], list[str], list[str]]:
    open_labels: list[str] = []
    closed_labels: list[str] = []
    missing_labels: list[str] = []
    for ref in devices:
        label = _device_condition_display_label(ctx, ref)
        is_open = _cached_device_is_open(ctx, ref)
        if is_open is None:
            if ref.family_id == DeviceFamilyId.TAILWIND:
                missing_labels.append(label)
            else:
                missing_labels.append(
                    f"{label} (unsupported family {ref.family_id.value})",
                )
            if fail_fast_unmet:
                break
        elif is_open:
            open_labels.append(label)
            if short_circuit_match == DeviceConditionState.OPEN:
                break
        else:
            closed_labels.append(label)
            if fail_fast_unmet:
                break
    return open_labels, closed_labels, missing_labels


def _device_ref_matching_transition(
    devices: list[RuleConditionDeviceRefOut],
    transition: DeviceBoolTransition,
    ctx: RuleEvaluationContext,
) -> RuleConditionDeviceRefOut | None:
    """Return the listed device ``transition`` belongs to, matching on backend id."""
    for ref in devices:
        if ref.family_id != transition.family_id:
            continue
        reference = ref.device_id.strip()
        if reference == transition.device_id:
            return ref
        if ctx.device_state is None:
            continue
        resolved = resolve_device_ref_to_backend_id(
            ctx.device_state,
            family_id=ref.family_id,
            device_ref=reference,
        )
        if resolved == transition.device_id:
            return ref
    return None


def _effective_location_for_rule(
    latest: UserLocationOut | None,
    history: tuple[UserLocationOut, ...] | list[UserLocationOut],
    *,
    min_accuracy_m: int,
    now_epoch: float,
    walkback_max_s: float = LOCATION_HISTORY_WALKBACK_MAX_S,
) -> UserLocationOut | None:
    """Return the newest usable reading within the walkback window.

    ``history`` must be newest-first (as returned by
    ``list_user_location_history_for_walkback``).
    """
    if latest is not None and _location_usable_for_rule(latest, min_accuracy_m):
        return latest
    cutoff = now_epoch - walkback_max_s
    for row in history:
        if _location_reported_at_epoch(row) < cutoff:
            break
        if _location_usable_for_rule(row, min_accuracy_m):
            return row
    return None


def _evaluate_after_local_time(
    condition: AfterLocalTimeCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    target = _parse_hhmm(condition.time_hhmm)
    now_minutes = _local_minutes_from_dt(ctx.now)
    met = target is not None and now_minutes >= target
    display = _format_hhmm_display(condition.time_hhmm)
    if target is None:
        detail = f"Invalid time {condition.time_hhmm}"
    elif met:
        detail = f"Local time is past {display}"
    else:
        detail = f"Waiting until {display}"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=f"After {display}",
        met=met,
    )


def _evaluate_after_sunset(
    condition: AfterSunsetCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    sunset_minutes = _local_minutes_from_iso(ctx.sun.sunset_at, ctx.timezone)
    now_minutes = _local_minutes_from_dt(ctx.now)
    met = _is_in_after_sunset_window(
        now_minutes,
        sunset_minutes,
        condition.offset_minutes,
    )
    opens = anchor_clause(
        event="sunset",
        event_at=parse_local_iso(ctx.sun.sunset_at, ctx.timezone),
        offset_minutes=condition.offset_minutes,
    )
    if met:
        detail = f"Evening window active (opened at {opens}; until midnight)"
    else:
        detail = f"Outside evening window (opens at {opens}; until midnight)"
    unreachable = unreachable_window_reason(condition, sun=ctx.sun, timezone=ctx.timezone)
    if unreachable is not None:
        detail = unreachable
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label="After sunset",
        met=met,
    )


def _evaluate_all(
    condition: AllConditionsCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    children = [_evaluate_condition(child, rule, ctx) for child in condition.conditions]
    met = all(child.met for child in children)
    unmet = [child for child in children if not child.met]
    detail = "All nested conditions met" if met else "Waiting on nested conditions"
    if unmet and all(_grace_held(child) for child in unmet):
        detail = f"{detail} ({'; '.join(child.detail for child in unmet)})"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label="All of",
        met=met,
    )


def _evaluate_any(
    condition: AnyConditionsCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    children = [_evaluate_condition(child, rule, ctx) for child in condition.conditions]
    if (
        RuleTrigger.EDGE_TRUE in rule.triggers
        and ctx.triggered_by == RuleEvaluationCause.EDGE
        and _conditions_are_presence_only(condition.conditions)
    ):
        met = False
        presence_details = [child.detail for child in children if child.detail]
        detail = (
            "; ".join(presence_details)
            if presence_details
            else "Fires on geofence enter/leave — see presence per user below"
        )
    else:
        met = any(child.met for child in children)
        detail = "At least one nested condition met" if met else "No nested conditions met yet"
        held = [child for child in children if _grace_held(child)]
        if not met and held:
            detail = f"{detail} ({'; '.join(child.detail for child in held)})"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label="Any of",
        met=met,
    )


def _evaluate_before_local_time(
    condition: BeforeLocalTimeCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    target = _parse_hhmm(condition.time_hhmm)
    now_minutes = _local_minutes_from_dt(ctx.now)
    met = target is not None and now_minutes < target
    display = _format_hhmm_display(condition.time_hhmm)
    if target is None:
        detail = f"Invalid time {condition.time_hhmm}"
    elif met:
        detail = f"Local time is before {display}"
    else:
        detail = f"Past {display} for today"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=f"Before {display}",
        met=met,
    )


def _evaluate_before_sunrise(
    condition: BeforeSunriseCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    sunrise_minutes = _local_minutes_from_iso(ctx.sun.sunrise_at, ctx.timezone)
    now_minutes = _local_minutes_from_dt(ctx.now)
    met = _is_in_before_sunrise_window(
        now_minutes,
        sunrise_minutes,
        condition.offset_minutes,
    )
    closes = anchor_clause(
        event="sunrise",
        event_at=parse_local_iso(ctx.sun.sunrise_at, ctx.timezone),
        offset_minutes=condition.offset_minutes,
    )
    if met:
        detail = f"Morning window active (midnight until {closes})"
    else:
        detail = f"Outside morning window (midnight until {closes})"
    unreachable = unreachable_window_reason(condition, sun=ctx.sun, timezone=ctx.timezone)
    if unreachable is not None:
        detail = unreachable
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label="Before sunrise",
        met=met,
    )


def _evaluate_before_sunset(
    condition: BeforeSunsetCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    sunrise_minutes = _local_minutes_from_iso(ctx.sun.sunrise_at, ctx.timezone)
    sunset_minutes = _local_minutes_from_iso(ctx.sun.sunset_at, ctx.timezone)
    now_minutes = _local_minutes_from_dt(ctx.now)
    met = _is_in_before_sunset_window(
        now_minutes,
        sunrise_minutes,
        sunset_minutes,
        condition.offset_minutes,
    )
    sunrise_label = _format_iso_local_time(ctx.sun.sunrise_at, ctx.timezone)
    closes = anchor_clause(
        event="sunset",
        event_at=parse_local_iso(ctx.sun.sunset_at, ctx.timezone),
        offset_minutes=condition.offset_minutes,
    )
    if met:
        detail = f"Daytime window active (sunrise {sunrise_label} until {closes})"
    elif now_minutes < sunrise_minutes:
        detail = f"Before sunrise — window opens at sunrise ({sunrise_label}) and runs until {closes}"
    else:
        detail = f"Outside sunrise–sunset window (sunrise {sunrise_label} until {closes})"
    unreachable = unreachable_window_reason(condition, sun=ctx.sun, timezone=ctx.timezone)
    if unreachable is not None:
        detail = unreachable
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label="Before sunset",
        met=met,
    )


def _evaluate_condition(
    condition: RuleConditionOut,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    if isinstance(condition, AfterLocalTimeCondition):
        return _evaluate_after_local_time(condition, rule, ctx)
    if isinstance(condition, AfterSunsetCondition):
        return _evaluate_after_sunset(condition, rule, ctx)
    if isinstance(condition, AllConditionsCondition):
        return _evaluate_all(condition, rule, ctx)
    if isinstance(condition, AnyConditionsCondition):
        return _evaluate_any(condition, rule, ctx)
    if isinstance(condition, BeforeLocalTimeCondition):
        return _evaluate_before_local_time(condition, rule, ctx)
    if isinstance(condition, BeforeSunriseCondition):
        return _evaluate_before_sunrise(condition, rule, ctx)
    if isinstance(condition, BeforeSunsetCondition):
        return _evaluate_before_sunset(condition, rule, ctx)
    if isinstance(condition, DaylightCondition):
        return _evaluate_daylight(condition, rule, ctx)
    if isinstance(condition, DaysOfWeekCondition):
        return _evaluate_days_of_week(condition, rule, ctx)
    if isinstance(condition, DeviceNotManuallyOffWithinCondition):
        return _evaluate_device_not_manually_off_within(condition, rule, ctx)
    if isinstance(condition, DevicesAllInStateCondition):
        return _evaluate_devices_all_in_state(condition, rule, ctx)
    if isinstance(condition, DevicesAnyInStateCondition):
        return _evaluate_devices_any_in_state(condition, rule, ctx)
    if isinstance(condition, DevicesAnyInStateForSCondition):
        return _evaluate_devices_any_in_state_for_s(condition, rule, ctx)
    if isinstance(condition, DevicesAnyTransitionedToStateCondition):
        return _evaluate_devices_any_transitioned_to_state(condition, rule, ctx)
    if isinstance(condition, Ep1ReadingCompareCondition):
        return _evaluate_ep1_reading_compare(condition, rule, ctx)
    if isinstance(condition, LocalTimeWindowCondition):
        return _evaluate_local_time_window(condition, rule, ctx)
    if isinstance(condition, UsersArrivedTogetherCondition):
        return _evaluate_users_arrived_together(condition, rule, ctx)
    if isinstance(condition, UsersInsideGeofenceCondition):
        return _evaluate_users_geofence(condition, rule, ctx, want_inside=True)
    if isinstance(condition, UsersInsideGeofenceForSCondition):
        return _evaluate_users_inside_geofence_for_s(condition, rule, ctx)
    if isinstance(condition, UsersMinDistanceFromHomeMCondition):
        return _evaluate_users_min_distance_from_home_m(condition, rule, ctx)
    if isinstance(condition, UsersOutsideGeofenceCondition):
        return _evaluate_users_geofence(condition, rule, ctx, want_inside=False)
    if isinstance(condition, UsersOutsideGeofenceForSCondition):
        return _evaluate_users_outside_geofence_for_s(condition, rule, ctx)
    if isinstance(condition, UsersTogetherCondition):
        return _evaluate_users_together(condition, rule, ctx)
    return RuleConditionStatusOut(
        condition=condition,
        detail="Unsupported condition type for status display",
        label="Condition",
        met=False,
    )


def _evaluate_daylight(
    condition: DaylightCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    met = not ctx.sun.is_dark
    sunrise_label = _format_iso_local_time(ctx.sun.sunrise_at, ctx.timezone)
    sunset_label = _format_iso_local_time(ctx.sun.sunset_at, ctx.timezone)
    if met:
        detail = f"Daylight active (sunrise {sunrise_label} to sunset {sunset_label})"
    else:
        detail = f"Outside daylight hours (sunrise {sunrise_label}, sunset {sunset_label})"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label="Daylight",
        met=met,
    )


def _evaluate_days_of_week(
    condition: DaysOfWeekCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    today = ctx.now.weekday()
    # Python weekday(): Mon=0 … Sun=6; rule JSON uses JS getDay(): Sun=0 … Sat=6.
    today_js = (today + 1) % 7
    met = today_js in condition.days
    selected = ", ".join(_DAY_NAMES[day] if 0 <= day < len(_DAY_NAMES) else str(day) for day in sorted(condition.days))
    today_name = _DAY_NAMES[today_js] if 0 <= today_js < len(_DAY_NAMES) else "?"
    if met:
        detail = f"Today ({today_name}) is in {selected}"
    else:
        detail = f"Today ({today_name}) not in {selected}"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label="Days of week",
        met=met,
    )


def _evaluate_device_not_manually_off_within(
    condition: DeviceNotManuallyOffWithinCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    del rule  # unused; signature matches sibling evaluators
    device_label = _device_condition_display_label(ctx, condition.device)
    window_label = _format_dwell_need_s(condition.window_s)
    label = f"Not turned off by hand in the last {window_label}"
    if ctx.device_state is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail="discovery not ready",
            label=label,
            met=False,
        )
    backend_id = resolve_device_ref_to_backend_id(
        ctx.device_state,
        family_id=condition.device.family_id,
        device_ref=condition.device.device_id.strip(),
    )
    if backend_id is None:
        # Fail closed: a stale or misspelled reference must not read as "never
        # turned off", or a rule whose action still reaches the light could
        # turn it on inside the window.
        return RuleConditionStatusOut(
            condition=condition,
            detail=NOT_MANUALLY_OFF_UNRESOLVED_DETAIL.format(device=device_label),
            label=label,
            met=False,
        )
    off_at = ctx.device_manual_off_at.get((condition.device.family_id, backend_id))
    if off_at is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail=NOT_MANUALLY_OFF_NEVER_DETAIL.format(device=device_label),
            label=label,
            met=True,
        )
    elapsed_s = max(0.0, ctx.now.timestamp() - off_at)
    if elapsed_s >= condition.window_s:
        return RuleConditionStatusOut(
            condition=condition,
            detail=NOT_MANUALLY_OFF_ELAPSED_DETAIL.format(
                device=device_label,
                elapsed=_format_dwell_elapsed_s(elapsed_s),
                window=window_label,
            ),
            label=label,
            met=True,
        )
    remaining_s = condition.window_s - elapsed_s
    return RuleConditionStatusOut(
        condition=condition,
        detail=NOT_MANUALLY_OFF_WAITING_DETAIL.format(
            device=device_label,
            elapsed=_format_dwell_elapsed_s(elapsed_s),
            remaining=_format_dwell_elapsed_s(remaining_s),
        ),
        label=label,
        met=False,
    )


def _evaluate_devices_all_in_state(
    condition: DevicesAllInStateCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    del rule  # unused; signature matches sibling evaluators
    return _evaluate_devices_in_state(
        condition,
        devices=condition.devices,
        state=condition.state,
        ctx=ctx,
        require_all=True,
    )


def _evaluate_devices_any_in_state(
    condition: DevicesAnyInStateCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    del rule  # unused; signature matches sibling evaluators
    return _evaluate_devices_in_state(
        condition,
        devices=condition.devices,
        state=condition.state,
        ctx=ctx,
        require_all=False,
    )


ARRIVAL_GRACE_DETAIL = "arrival grace"


def _turns_things_off_only(rule: RuleOut) -> bool:
    """Return whether ``rule`` has an off-direction device action and none that turns something on."""
    directions = {action.action.direction() for action in rule.device_actions}
    return RuleActionDirection.OFF in directions and RuleActionDirection.ON not in directions


def arrival_grace_end_for(
    rule: RuleOut,
    *,
    family_id: DeviceFamilyId,
    state: DeviceConditionState,
    ctx: RuleEvaluationContext,
) -> float | None:
    """Return the end of the late-arrival grace when it applies to this check, else ``None``.

    It applies to an EP1 "clear" check of a rule that turns things off: a rule that turns something on because a
    room is clear is not held, since the people who just arrived want those lights. Only a rule with the
    ``dwell_satisfied`` trigger is held, because only the dwell sweep tries it again once the grace ends; a rule
    that runs only on a schedule would miss its run, so it is judged as before.
    """
    if ctx.arrival_grace_until is None or RuleTrigger.DWELL_SATISFIED not in rule.triggers:
        return None
    if family_id != DeviceFamilyId.EP1 or state != DeviceConditionState.CLEAR:
        return None
    if not _turns_things_off_only(rule):
        return None
    return ctx.arrival_grace_until


def _format_grace_end(grace_until: float, ctx: RuleEvaluationContext) -> str:
    return format_local_with_utc(grace_until, timezone=ctx.timezone)


def _grace_held(row: RuleConditionStatusOut) -> bool:
    """Return whether an unmet row is held by the grace: an EP1 dwell check, or a group carrying that detail."""
    return (
        not row.met
        and isinstance(
            row.condition,
            DevicesAnyInStateForSCondition | AllConditionsCondition | AnyConditionsCondition,
        )
        and ARRIVAL_GRACE_DETAIL in row.detail
    )


def arrival_grace_holds(
    rule: RuleOut,
    evaluation: RuleEvaluationResult,
    ctx: RuleEvaluationContext,
) -> bool:
    """Return whether the arrival grace is the only thing keeping a rule from firing.

    True when every unmet condition is an EP1 dwell check that reported the grace; any other unmet condition
    would keep the rule from firing with or without it, so the skip is not labelled as the grace. As in
    :func:`manual_off_holds`, an edge-triggered rule's geofence rows describe the event and never count.
    """
    edge_pass = RuleTrigger.EDGE_TRUE in rule.triggers and ctx.triggered_by == RuleEvaluationCause.EDGE
    unmet = [
        row
        for row in evaluation.conditions
        if not row.met and not (edge_pass and not _counts_for_steady_armed_state(row.condition))
    ]
    return bool(unmet) and all(_grace_held(row) for row in unmet)


def in_evening_window(ctx: RuleEvaluationContext, *, offset_minutes: int) -> bool:
    """Return whether ``ctx.now`` is in the evening window: ``offset_minutes`` after sunset until midnight."""
    return _is_in_after_sunset_window(
        _local_minutes_from_dt(ctx.now),
        _local_minutes_from_iso(ctx.sun.sunset_at, ctx.timezone),
        offset_minutes,
    )


def _evaluate_devices_any_in_state_for_s(
    condition: DevicesAnyInStateForSCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    label = f"Any device {condition.state.value} {_format_dwell_need_s(condition.min_duration_s)}+"
    if ctx.device_state is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail="discovery not ready",
            label=label,
            met=False,
        )
    now_epoch = ctx.now.timestamp()
    eligible_since = rule_eligible_since(rule, ctx)
    matched_labels: list[str] = []
    pending_labels: list[str] = []
    unmet_labels: list[str] = []
    missing_labels: list[str] = []
    for ref in condition.devices:
        device_label = _device_condition_display_label(ctx, ref)
        matches = _cached_device_matches_state(ctx, ref, condition.state)
        if matches is None:
            if condition.state.supported_by_family(ref.family_id):
                missing_labels.append(device_label)
            else:
                missing_labels.append(
                    f"{device_label} (unsupported family {ref.family_id.value} for state {condition.state.value})",
                )
            continue
        if not matches:
            unmet_labels.append(device_label)
            continue
        since = _device_bool_since_for_ref(ctx, ref)
        if since is None:
            pending_labels.append(f"{device_label} (dwell not started)")
            continue
        effective_since = since if eligible_since is None else max(since, eligible_since)
        grace_until = arrival_grace_end_for(rule, family_id=ref.family_id, state=condition.state, ctx=ctx)
        if grace_until is not None:
            if now_epoch >= grace_until:
                effective_since = max(effective_since, grace_until)
            elif now_epoch - effective_since >= condition.min_duration_s:
                # Only a check the clear streak alone would satisfy is reported as held by the grace; a shorter
                # streak keeps its real elapsed time in the detail.
                pending_labels.append(
                    f"{device_label} ({ARRIVAL_GRACE_DETAIL} until {_format_grace_end(grace_until, ctx)})",
                )
                continue
        elapsed_s = now_epoch - effective_since
        elapsed_label = _format_dwell_elapsed_s(elapsed_s)
        if elapsed_s >= condition.min_duration_s:
            matched_labels.append(f"{device_label} {elapsed_label}")
        else:
            pending_labels.append(
                f"{device_label} {elapsed_label} (need {_format_dwell_need_s(condition.min_duration_s)})",
            )
    if matched_labels:
        detail = f"{condition.state.value.capitalize()}: {', '.join(matched_labels)}"
        if pending_labels or unmet_labels or missing_labels:
            extras: list[str] = []
            if pending_labels:
                extras.append(f"pending: {', '.join(pending_labels)}")
            if unmet_labels:
                extras.append(f"not {condition.state.value}: {', '.join(unmet_labels)}")
            if missing_labels:
                extras.append(f"not found: {', '.join(missing_labels)}")
            detail = f"{detail} ({'; '.join(extras)})"
        met = True
    else:
        met = False
        parts: list[str] = []
        if pending_labels:
            parts.append(", ".join(pending_labels))
        if unmet_labels:
            parts.append(f"not {condition.state.value}: {', '.join(unmet_labels)}")
        if missing_labels:
            parts.append(f"not found: {', '.join(missing_labels)}")
        detail = "; ".join(parts) if parts else f"No device {condition.state.value}"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=met,
    )


def _evaluate_devices_any_transitioned_to_state(
    condition: DevicesAnyTransitionedToStateCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    del rule  # unused; signature matches sibling evaluators
    state = condition.state
    label = DEVICE_TRANSITION_LABEL.format(state=state.value)
    transition = ctx.device_transition
    ref = (
        None
        if transition is None or ctx.triggered_by != RuleEvaluationCause.DEVICE_STATE
        else _device_ref_matching_transition(condition.devices, transition, ctx)
    )
    if transition is None or ref is None:
        devices_label = ", ".join(_device_condition_display_label(ctx, entry) for entry in condition.devices)
        return RuleConditionStatusOut(
            condition=condition,
            detail=DEVICE_TRANSITION_WAITING_DETAIL.format(devices=devices_label, state=state.value),
            label=label,
            met=False,
        )
    desired = state.desired_bool()
    met = (
        state.supported_by_family(ref.family_id)
        and transition.current is not None
        and transition.current == desired
        and transition.previous != desired
    )
    template = DEVICE_TRANSITION_MET_DETAIL if met else DEVICE_TRANSITION_OTHER_DETAIL
    detail = template.format(
        current=format_bool_state_label(transition.family_id, transition.current),
        device=_device_condition_display_label(ctx, ref),
        previous=format_bool_state_label(transition.family_id, transition.previous),
        state=state.value,
    )
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=met,
    )


def _evaluate_devices_in_state(
    condition: RuleConditionOut,
    *,
    devices: list[RuleConditionDeviceRefOut],
    state: DeviceConditionState,
    ctx: RuleEvaluationContext,
    require_all: bool,
) -> RuleConditionStatusOut:
    """Shared instant device-state evaluator for any/all in-state conditions."""
    label = f"All devices {state.value}" if require_all else f"Any device {state.value}"
    if ctx.device_state is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail="discovery not ready",
            label=label,
            met=False,
        )
    matched_labels: list[str] = []
    unmet_labels: list[str] = []
    missing_labels: list[str] = []
    for ref in devices:
        device_label = _device_condition_display_label(ctx, ref)
        matches = _cached_device_matches_state(ctx, ref, state)
        if matches is None:
            if state.supported_by_family(ref.family_id):
                missing_labels.append(device_label)
            else:
                missing_labels.append(
                    f"{device_label} (unsupported family {ref.family_id.value} for state {state.value})",
                )
            if require_all:
                break
            continue
        if matches:
            matched_labels.append(device_label)
            if not require_all:
                break
        else:
            unmet_labels.append(device_label)
            if require_all:
                break
    if require_all:
        if missing_labels:
            met = False
            detail = f"Not found: {', '.join(missing_labels)}"
        elif unmet_labels:
            met = False
            complement = _complementary_device_state_label(state)
            detail = f"{complement.capitalize()}: {', '.join(unmet_labels)}"
        else:
            met = True
            detail = f"All {state.value} ({', '.join(matched_labels)})"
    elif matched_labels:
        met = True
        detail = f"{state.value.capitalize()}: {', '.join(matched_labels)}"
        if missing_labels:
            detail = f"{detail} (not found: {', '.join(missing_labels)})"
    elif unmet_labels:
        met = False
        complement = _complementary_device_state_label(state)
        if missing_labels:
            detail = (
                f"All resolved devices {complement} ({', '.join(unmet_labels)}); not found: {', '.join(missing_labels)}"
            )
        else:
            detail = f"All {complement} ({', '.join(unmet_labels)})"
    else:
        met = False
        detail = f"Not found: {', '.join(missing_labels)}"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=met,
    )


def _evaluate_ep1_reading_compare(
    condition: Ep1ReadingCompareCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    del rule  # unused; signature matches sibling evaluators
    metric = condition.metric
    unit = metric.unit_label()
    threshold_label = _format_ep1_reading_value(condition.threshold, unit)
    label = f"{metric.display_label().capitalize()} {condition.comparison.value} {threshold_label}"
    device_label = _device_condition_display_label(ctx, condition.device)
    if ctx.device_state is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail="discovery not ready",
            label=label,
            met=False,
        )
    observed = cached_ep1_reading(
        ctx.device_state,
        condition.device.device_id,
        metric,
    )
    if observed is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail=f"{device_label}: {metric.display_label()} reading unavailable",
            label=label,
            met=False,
        )
    observed_label = _format_ep1_reading_value(observed, unit)
    match condition.comparison:
        case Ep1ReadingComparison.ABOVE:
            met = observed > condition.threshold
        case Ep1ReadingComparison.BELOW:
            met = observed < condition.threshold
        case _:
            raise ValueError(
                f"Expected Ep1ReadingComparison member, got {condition.comparison!r}",
            )
    if met:
        detail = (
            f"{device_label}: {metric.display_label()} {observed_label} "
            f"is {condition.comparison.value} {threshold_label}"
        )
    else:
        detail = (
            f"{device_label}: {metric.display_label()} {observed_label} "
            f"is not {condition.comparison.value} {threshold_label}"
        )
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=met,
    )


def _evaluate_local_time_window(
    condition: LocalTimeWindowCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    met = _is_in_local_time_window(
        condition.start_hhmm,
        condition.end_hhmm,
        ctx.now,
    )
    window_label = _format_window_display(
        condition.start_hhmm,
        condition.end_hhmm,
    )
    if met is None:
        detail = f"Invalid window {condition.start_hhmm}–{condition.end_hhmm}"
        met_value = False
    elif met:
        detail = f"Local time is within {window_label}"
        met_value = True
    else:
        detail = f"Waiting for clock window {window_label}"
        met_value = False
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=f"Clock window {window_label}",
        met=met_value,
    )


@dataclass(frozen=True)
class _ArrivalRow:
    """One listed user's standing for ``users_arrived_together``."""

    inside_since: float | None
    name: str
    problem: str | None
    roster_user_id: str | None


def _arrival_rows(
    condition: UsersArrivedTogetherCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
    geofence: GeofenceOut,
) -> list[_ArrivalRow]:
    """Per listed user: do they count as inside, and since when (``problem`` says why not)."""
    min_accuracy_m = rule.min_location_accuracy_m
    rows: list[_ArrivalRow] = []
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            rows.append(
                _ArrivalRow(
                    inside_since=None,
                    name=rule_user_id,
                    problem=f'"{rule_user_id}": not in user roster (sync users from My Tracks)',
                    roster_user_id=None,
                ),
            )
            continue
        name = _user_display_name(ctx, roster_user_id)
        location = ctx.user_locations.get(roster_user_id)
        if location is None:
            rows.append(
                _ArrivalRow(
                    inside_since=None, name=name, problem=f"{name}: no location yet", roster_user_id=roster_user_id
                ),
            )
            continue
        if not _location_usable_for_rule(location, min_accuracy_m):
            # Unlike the plain geofence conditions, an arrival time must not come
            # from the home-WiFi exception that accepts a low-accuracy fix.
            rows.append(
                _ArrivalRow(
                    inside_since=None,
                    name=name,
                    problem=f"{name}: location ignored (low accuracy)",
                    roster_user_id=roster_user_id,
                ),
            )
            continue
        effective = _resolved_location_for_geofence_rule(
            location,
            ctx.user_location_history.get(roster_user_id, ()),
            geofence_id=condition.geofence_id,
            min_accuracy_m=min_accuracy_m,
            now_epoch=ctx.now.timestamp(),
            ctx=ctx,
            roster_user_id=roster_user_id,
        )
        counts_inside, _used_wifi = _user_counts_inside_geofence_for_rule(
            effective or location,
            geofence,
            condition.geofence_id,
            min_accuracy_m,
            ctx,
            roster_user_id,
        )
        if not counts_inside:
            rows.append(
                _ArrivalRow(
                    inside_since=None,
                    name=name,
                    problem=f"{name}: not inside {geofence.label}",
                    roster_user_id=roster_user_id,
                ),
            )
            continue
        inside_since = _observed_arrival_at(ctx, roster_user_id, geofence, min_accuracy_m)
        if inside_since is None:
            seen = _format_dwell_duration_s(ctx.walkback_max_s)
            rows.append(
                _ArrivalRow(
                    inside_since=None,
                    name=name,
                    problem=(
                        f"{name}: arrival at {geofence.label} not seen "
                        f"(no accurate fix outside it before the inside ones in the last {seen})"
                    ),
                    roster_user_id=roster_user_id,
                ),
            )
            continue
        rows.append(
            _ArrivalRow(inside_since=inside_since, name=name, problem=None, roster_user_id=roster_user_id),
        )
    return rows


def _arrival_gap_s(rows: list[_ArrivalRow]) -> float:
    """Spread between the earliest and latest arrival among rows that have one."""
    times = [row.inside_since for row in rows if row.inside_since is not None]
    return max(times) - min(times) if times else 0.0


def _evaluate_users_arrived_together(
    condition: UsersArrivedTogetherCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    limit_label = _format_dwell_need_s(condition.max_gap_s)
    if geofence is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail=f'Unknown geofence "{condition.geofence_id}"',
            label="Arrived together",
            met=False,
        )
    rows = _arrival_rows(condition, rule, ctx, geofence)
    who = _join_names([row.name for row in rows])
    label = f"Arrived at {geofence.label} within {limit_label} of each other ({who})"
    problems = [row.problem for row in rows if row.problem is not None]
    if problems:
        return RuleConditionStatusOut(condition=condition, detail="; ".join(problems), label=label, met=False)
    gap_s = _arrival_gap_s(rows)
    gap_label = _format_dwell_elapsed_s(gap_s)
    if gap_s <= condition.max_gap_s:
        detail = f"{who} arrived at {geofence.label} {gap_label} apart (limit {limit_label})"
        return RuleConditionStatusOut(condition=condition, detail=detail, label=label, met=True)
    detail = f"{who} arrived at {geofence.label} {gap_label} apart, more than the {limit_label} limit"
    return RuleConditionStatusOut(condition=condition, detail=detail, label=label, met=False)


def _evaluate_users_geofence(
    condition: UsersInsideGeofenceCondition | UsersOutsideGeofenceCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
    *,
    want_inside: bool,
) -> RuleConditionStatusOut:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    fence_label = geofence.label if geofence is not None else condition.geofence_id
    if geofence is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail=f'Unknown geofence "{condition.geofence_id}"',
            label="Geofence",
            met=False,
        )

    min_accuracy_m = rule.min_location_accuracy_m
    settings = load_settings_location()
    presence_lines: list[str] = []
    unmet_names: list[str] = []
    ignored_accuracy: list[str] = []
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            presence_lines.append(
                f'"{rule_user_id}": not in user roster (sync users from My Tracks)',
            )
            unmet_names.append(rule_user_id)
            continue
        location = ctx.user_locations.get(roster_user_id)
        name = _user_display_name(ctx, roster_user_id)
        if location is None:
            presence_lines.append(f"{name}: no location yet")
            unmet_names.append(name)
            continue
        effective = _resolved_location_for_geofence_rule(
            location,
            ctx.user_location_history.get(roster_user_id, ()),
            geofence_id=condition.geofence_id,
            min_accuracy_m=min_accuracy_m,
            now_epoch=ctx.now.timestamp(),
            ctx=ctx,
            roster_user_id=roster_user_id,
        )
        if effective is None:
            if not _location_usable_for_rule(location, min_accuracy_m):
                ignored_accuracy.append(
                    f"{name} (±{location.accuracy_m if location.accuracy_m is not None else '?'} m "
                    f"> {min_accuracy_m} m threshold)",
                )
            presence_lines.append(f"{name}: location ignored (low accuracy)")
            unmet_names.append(name)
            continue
        if _wifi_home_presence_applies_for_location(
            settings,
            condition.geofence_id,
            effective,
            geofences=ctx.geofences,
            min_accuracy_m=min_accuracy_m,
            ctx=ctx,
            roster_user_id=roster_user_id,
        ):
            _log_wifi_home_presence_overrode_low_accuracy(
                roster_user_id,
                condition.geofence_id,
                accuracy_m=effective.accuracy_m,
                threshold_m=min_accuracy_m,
            )
            presence_lines.append(f"{name} is inside {fence_label} (WiFi home presence)")
            if not want_inside:
                unmet_names.append(name)
            continue
        inside = _user_inside_geofence(effective, geofence, min_accuracy_m)
        if inside:
            presence_lines.append(f"{name} is inside {fence_label}")
        else:
            presence_lines.append(f"{name} is outside {fence_label}")
        if want_inside and not inside:
            unmet_names.append(name)
        if not want_inside and inside:
            unmet_names.append(name)

    selected_names: list[str] = []
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            selected_names.append(rule_user_id)
            continue
        selected_names.append(_user_display_name(ctx, roster_user_id))
    who = _join_names(selected_names)
    if RuleTrigger.EDGE_TRUE in rule.triggers and ctx.triggered_by == RuleEvaluationCause.EDGE:
        label = f"Presence at {fence_label} ({who})" if want_inside else f"Outside {fence_label} ({who})"
        met = False
        if ignored_accuracy:
            detail = f"Ignored low-accuracy location: {'; '.join(ignored_accuracy)}"
        else:
            detail = "; ".join(presence_lines)
    else:
        met = len(unmet_names) == 0
        label = f"When {who} enter {fence_label}" if want_inside else f"When {who} leave {fence_label}"
        if met:
            detail = f"Everyone is inside {fence_label}" if want_inside else f"Everyone is outside {fence_label}"
        elif ignored_accuracy:
            detail = f"Ignored low-accuracy location: {'; '.join(ignored_accuracy)}"
        elif want_inside:
            detail = f"Waiting for {', '.join(unmet_names)} to enter {fence_label}"
        else:
            detail = f"Waiting for {', '.join(unmet_names)} to leave {fence_label}"
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=met,
    )


def _evaluate_users_inside_geofence_for_s(
    condition: UsersInsideGeofenceForSCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    fence_label = geofence.label if geofence is not None else condition.geofence_id
    if geofence is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail=f'Unknown geofence "{condition.geofence_id}"',
            label="Geofence dwell",
            met=False,
        )

    min_accuracy_m = rule.min_location_accuracy_m
    now_epoch = ctx.now.timestamp()
    eligible_since = rule_eligible_since(rule, ctx)
    need_label = _format_dwell_need_s(condition.min_inside_s)
    presence_lines: list[str] = []
    unmet = False
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            presence_lines.append(
                f'"{rule_user_id}": not in user roster (sync users from My Tracks)',
            )
            unmet = True
            continue
        location = ctx.user_locations.get(roster_user_id)
        name = _user_display_name(ctx, roster_user_id)
        if location is None:
            presence_lines.append(f"{name}: no location yet")
            unmet = True
            continue
        history = ctx.user_location_history.get(roster_user_id, ())
        effective = _resolved_location_for_geofence_rule(
            location,
            history,
            geofence_id=condition.geofence_id,
            min_accuracy_m=min_accuracy_m,
            now_epoch=now_epoch,
            ctx=ctx,
            roster_user_id=roster_user_id,
        )
        arrived_at = ctx.geofence_inside_since.get(
            (roster_user_id, condition.geofence_id),
        )
        inside_since = arrived_at
        if inside_since is not None and eligible_since is not None:
            inside_since = max(inside_since, eligible_since)
        if inside_since is not None:
            inside_s = now_epoch - inside_since
            elapsed_label = _format_dwell_elapsed_s(inside_s)
            if _past_arrival_window_at(condition, now_epoch, arrived_at, inside_since):
                presence_lines.append(
                    _past_arrival_window_line(
                        condition, name, _format_dwell_elapsed_s(now_epoch - (arrived_at or inside_since))
                    ),
                )
                unmet = True
                continue
            accurate_inside = _accurate_inside_from_location(
                effective,
                geofence,
                condition.geofence_id,
                min_accuracy_m,
                ctx,
                roster_user_id,
            )
            if inside_s >= condition.min_inside_s and accurate_inside is not False:
                presence_lines.append(
                    f"{name} inside {elapsed_label} (need {need_label})",
                )
                continue
            if inside_s >= condition.min_inside_s and accurate_inside is False:
                presence_lines.append(f"{name} outside")
                unmet = True
                continue
        counts_inside, used_wifi = _user_counts_inside_geofence_for_rule(
            effective or location,
            geofence,
            condition.geofence_id,
            min_accuracy_m,
            ctx,
            roster_user_id,
        )
        if used_wifi:
            _log_wifi_home_presence_overrode_low_accuracy(
                roster_user_id,
                condition.geofence_id,
                accuracy_m=(effective or location).accuracy_m,
                threshold_m=min_accuracy_m,
            )
        if not counts_inside:
            if inside_since is not None:
                inside_s = now_epoch - inside_since
                elapsed_label = _format_dwell_elapsed_s(inside_s)
                if not _location_usable_for_rule(location, min_accuracy_m):
                    presence_lines.append(f"{name}: location ignored (low accuracy)")
                else:
                    presence_lines.append(f"{name} outside")
                if inside_s < condition.min_inside_s:
                    unmet = True
                continue
            if not _location_usable_for_rule(location, min_accuracy_m):
                presence_lines.append(f"{name}: location ignored (low accuracy)")
            else:
                presence_lines.append(f"{name} outside")
            unmet = True
            continue
        if used_wifi:
            presence_lines.append(
                f"{name} is inside {fence_label} (WiFi home presence)",
            )
        if inside_since is None:
            presence_lines.append(f"{name} inside (dwell not started)")
            unmet = True
            continue
        inside_s = now_epoch - inside_since
        elapsed_label = _format_dwell_elapsed_s(inside_s)
        if _past_arrival_window_at(condition, now_epoch, arrived_at, inside_since):
            presence_lines.append(
                _past_arrival_window_line(
                    condition, name, _format_dwell_elapsed_s(now_epoch - (arrived_at or inside_since))
                ),
            )
            unmet = True
            continue
        if used_wifi:
            presence_lines.append(
                f"{name} inside {elapsed_label} via WiFi home presence (need {need_label})",
            )
        else:
            presence_lines.append(
                f"{name} inside {elapsed_label} (need {need_label})",
            )
        if inside_s < condition.min_inside_s:
            unmet = True

    selected_names: list[str] = []
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            selected_names.append(rule_user_id)
            continue
        selected_names.append(_user_display_name(ctx, roster_user_id))
    who = _join_names(selected_names)
    if condition.max_inside_s is None:
        label = f"Inside {fence_label} {need_label}+ ({who})"
    else:
        label = f"Inside {fence_label} {need_label} to {_format_dwell_need_s(condition.max_inside_s)} ({who})"
    if unmet:
        detail = "; ".join(presence_lines)
        met = False
    else:
        detail = f"Everyone inside {fence_label} for at least {need_label}"
        met = True
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=met,
    )


def _evaluate_users_min_distance_from_home_m(
    condition: UsersMinDistanceFromHomeMCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    need_label = _format_distance_m(condition.min_distance_m)
    home = try_resolve_home_location(load_settings_location())
    if home is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail="Home location is not configured (settings_location lat/lon)",
            label=f"At least {need_label} from home",
            met=False,
        )

    home_name = home.home_label or "home"
    min_accuracy_m = rule.min_location_accuracy_m
    now_epoch = ctx.now.timestamp()
    presence_lines: list[str] = []
    unmet_names: list[str] = []
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            presence_lines.append(
                f'"{rule_user_id}": not in user roster (sync users from My Tracks)',
            )
            unmet_names.append(rule_user_id)
            continue
        name = _user_display_name(ctx, roster_user_id)
        latest = ctx.user_locations.get(roster_user_id)
        if latest is None:
            presence_lines.append(f"{name}: no location yet")
            unmet_names.append(name)
            continue
        effective = _effective_location_for_rule(
            latest,
            ctx.user_location_history.get(roster_user_id, ()),
            min_accuracy_m=min_accuracy_m,
            now_epoch=now_epoch,
            walkback_max_s=ctx.walkback_max_s,
        )
        if effective is None:
            accuracy = latest.accuracy_m
            accuracy_label = f"±{accuracy} m" if accuracy is not None else "unknown accuracy"
            presence_lines.append(
                f"{name}: location ignored ({accuracy_label} > {min_accuracy_m} m threshold or stale)",
            )
            unmet_names.append(name)
            continue
        distance_m = _haversine_m(
            effective.lat,
            effective.lon,
            home.lat,
            home.lon,
        )
        distance_label = _format_distance_m(distance_m)
        if distance_m >= condition.min_distance_m:
            presence_lines.append(
                f"{name} is {distance_label} from {home_name} (≥ {need_label})",
            )
            continue
        presence_lines.append(
            f"{name} is {distance_label} from {home_name} (need ≥ {need_label})",
        )
        unmet_names.append(name)

    selected_names: list[str] = []
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            selected_names.append(rule_user_id)
            continue
        selected_names.append(_user_display_name(ctx, roster_user_id))
    who = _join_names(selected_names)
    label = f"{who} ≥ {need_label} from {home_name}"
    met = users_min_distance_from_home_met(
        ctx=ctx,
        min_distance_m=condition.min_distance_m,
        min_location_accuracy_m=min_accuracy_m,
        user_ids=condition.user_ids,
    )
    if met:
        detail = f"Everyone is at least {need_label} from {home_name}"
    else:
        detail = "; ".join(presence_lines)
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=met,
    )


def _evaluate_users_outside_geofence_for_s(
    condition: UsersOutsideGeofenceForSCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    fence_label = geofence.label if geofence is not None else condition.geofence_id
    if geofence is None:
        return RuleConditionStatusOut(
            condition=condition,
            detail=f'Unknown geofence "{condition.geofence_id}"',
            label="Geofence away dwell",
            met=False,
        )

    min_accuracy_m = rule.min_location_accuracy_m
    now_epoch = ctx.now.timestamp()
    eligible_since = rule_eligible_since(rule, ctx)
    need_label = _format_dwell_need_s(condition.min_outside_s)
    presence_lines: list[str] = []
    unmet = False
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            presence_lines.append(
                f'"{rule_user_id}": not in user roster (sync users from My Tracks)',
            )
            unmet = True
            continue
        location = ctx.user_locations.get(roster_user_id)
        name = _user_display_name(ctx, roster_user_id)
        if location is None:
            presence_lines.append(f"{name}: no location yet")
            unmet = True
            continue
        history = ctx.user_location_history.get(roster_user_id, ())
        effective = _resolved_location_for_geofence_rule(
            location,
            history,
            geofence_id=condition.geofence_id,
            min_accuracy_m=min_accuracy_m,
            now_epoch=now_epoch,
            ctx=ctx,
            roster_user_id=roster_user_id,
        )
        outside_since = ctx.geofence_outside_since.get(
            (roster_user_id, condition.geofence_id),
        )
        if outside_since is not None and eligible_since is not None:
            outside_since = max(outside_since, eligible_since)
        if outside_since is not None:
            outside_s = now_epoch - outside_since
            elapsed_label = _format_dwell_elapsed_s(outside_s)
            accurate_inside = _accurate_inside_from_location(
                effective,
                geofence,
                condition.geofence_id,
                min_accuracy_m,
                ctx,
                roster_user_id,
            )
            if outside_s >= condition.min_outside_s and accurate_inside is not True:
                presence_lines.append(
                    f"{name} outside {elapsed_label} (need {need_label})",
                )
                continue
        counts_inside, used_wifi = _user_counts_inside_geofence_for_rule(
            effective or location,
            geofence,
            condition.geofence_id,
            min_accuracy_m,
            ctx,
            roster_user_id,
        )
        if counts_inside:
            if used_wifi:
                presence_lines.append(
                    f"{name} is inside {fence_label} (WiFi home presence)",
                )
            else:
                presence_lines.append(f"{name} inside {fence_label}")
            unmet = True
            continue
        if outside_since is None:
            if not _location_usable_for_rule(location, min_accuracy_m):
                presence_lines.append(f"{name}: location ignored (low accuracy)")
            else:
                presence_lines.append(f"{name} outside (dwell not started)")
            unmet = True
            continue
        outside_s = now_epoch - outside_since
        elapsed_label = _format_dwell_elapsed_s(outside_s)
        if not _location_usable_for_rule(location, min_accuracy_m):
            presence_lines.append(f"{name}: location ignored (low accuracy)")
        else:
            presence_lines.append(
                f"{name} outside {elapsed_label} (need {need_label})",
            )
        if outside_s < condition.min_outside_s:
            unmet = True

    selected_names: list[str] = []
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            selected_names.append(rule_user_id)
            continue
        selected_names.append(_user_display_name(ctx, roster_user_id))
    who = _join_names(selected_names)
    label = f"Outside {fence_label} {need_label}+ ({who})"
    if unmet:
        detail = "; ".join(presence_lines)
        met = False
    else:
        detail = f"Everyone outside {fence_label} for at least {need_label}"
        met = True
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=met,
    )


def _evaluate_users_together(
    condition: UsersTogetherCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> RuleConditionStatusOut:
    pairs, missing = _together_pairs(condition, rule, ctx)
    label_names = [
        _user_display_name(ctx, roster_user_id) if (roster_user_id := ctx.resolve_user_id(reference)) else reference
        for reference in condition.user_ids
    ]
    who = _join_names(label_names)
    label = f"Travelling together ({who})" if condition.expected else f"Not travelling together ({who})"
    if missing:
        detail = "; ".join(f'"{reference}": not in user roster (sync users from My Tracks)' for reference in missing)
        return RuleConditionStatusOut(condition=condition, detail=detail, label=label, met=False)
    if not pairs:
        return RuleConditionStatusOut(
            condition=condition,
            detail=f"{who}: need at least two different users in the roster",
            label=label,
            met=False,
        )
    detail = "; ".join(_together_detail(condition, pair, rule) for pair in pairs)
    return RuleConditionStatusOut(
        condition=condition,
        detail=detail,
        label=label,
        met=_together_verdict(condition, pairs) is True,
    )


def _format_distance_m(distance_m: float) -> str:
    if distance_m >= 1000.0:
        km = distance_m / 1000.0
        if abs(km - round(km)) < 1e-6:
            return f"{int(round(km))} km"
        return f"{km:.1f} km"
    if abs(distance_m - round(distance_m)) < 1e-6:
        return f"{int(round(distance_m))} m"
    return f"{distance_m:.0f} m"


def _format_dwell_duration_s(total_s: float | int) -> str:
    whole = max(0, int(total_s))
    if whole < 60:
        return f"{whole} sec"
    minutes = whole // 60
    seconds = whole % 60
    if seconds == 0:
        return f"{minutes} min"
    return f"{minutes} min {seconds} sec"


def _format_dwell_elapsed_s(elapsed_s: float) -> str:
    return _format_dwell_duration_s(elapsed_s)


def _format_dwell_need_s(min_inside_s: int) -> str:
    return _format_dwell_duration_s(min_inside_s)


def _format_ep1_reading_value(value: float, unit: str) -> str:
    """Format an EP1 metric for Status details (value + unit, no trailing .0 noise)."""
    if value.is_integer():
        return f"{int(value)}{unit}"
    return f"{value:.1f}{unit}"


def _format_hhmm_display(hhmm: str) -> str:
    parsed = _parse_hhmm(hhmm)
    if parsed is None:
        return hhmm
    hour = parsed // 60
    minute = parsed % 60
    display_hour = hour % 12 or 12
    suffix = "AM" if hour < 12 else "PM"
    return f"{display_hour}:{minute:02d} {suffix}"


def _format_iso_local_time(iso: str, tz: ZoneInfo) -> str:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz)
    display_hour = dt.hour % 12 or 12
    suffix = "AM" if dt.hour < 12 else "PM"
    return f"{display_hour}:{dt.minute:02d} {suffix}"


def _format_window_display(start_hhmm: str, end_hhmm: str) -> str:
    return f"{_format_hhmm_display(start_hhmm)} – {_format_hhmm_display(end_hhmm)}"


def _location_fix_at_epoch(location: UserLocationOut) -> float | None:
    """When the position was measured (falling back to when it was reported), or ``None`` if unparsable."""
    for raw in (location.fix_at, location.reported_at):
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
    return None


def _location_on_home_wifi(
    location: UserLocationOut,
    ctx: RuleEvaluationContext,
    roster_user_id: str,
    home_areas: Sequence[GeofenceOut],
) -> bool:
    """Whether this report was made on the user's configured home Wi-Fi from a position that fits being home.

    The network name decides, but the reported coordinates must also lie in the home area (the Wi-Fi-home
    radius): a phone re-sending an old fix from elsewhere says nothing about where it is, so its coordinates
    cannot be used to measure a separation.
    """
    home_ssid = normalize_wifi_ssid(ctx.user_home_wifi_ssid.get(roster_user_id))
    return (
        home_ssid is not None
        and connection_type_is_wifi(location.connection_type)
        and wifi_ssids_match(location.wifi_ssid, home_ssid)
        and any(location_within_wifi_home_proximity(location.lat, location.lon, area) for area in home_areas)
    )


def _location_reported_at_epoch(location: UserLocationOut) -> float:
    return datetime.fromisoformat(
        location.reported_at.replace("Z", "+00:00"),
    ).timestamp()


def _location_reported_at_epoch_or_none(location: UserLocationOut) -> float | None:
    """When the position was reported, or ``None`` if unparsable."""
    try:
        return _location_reported_at_epoch(location)
    except ValueError:
        return None


def _location_usable_for_rule(
    location: UserLocationOut | None,
    min_accuracy_m: int,
) -> bool:
    if location is None:
        return False
    if location.accuracy_m is not None and location.accuracy_m > min_accuracy_m:
        return False
    return True


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_radius_m = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * earth_radius_m * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _is_in_after_sunset_window(
    now_minutes: int,
    sunset_minutes: int,
    offset_minutes: int,
) -> bool:
    start = sunset_minutes + offset_minutes
    if start >= MINUTES_PER_DAY:
        return False
    return now_minutes >= start and now_minutes < MINUTES_PER_DAY


def _is_in_before_sunrise_window(
    now_minutes: int,
    sunrise_minutes: int,
    offset_minutes: int,
) -> bool:
    end = sunrise_minutes + offset_minutes
    return now_minutes >= 0 and now_minutes < end


def _is_in_before_sunset_window(
    now_minutes: int,
    sunrise_minutes: int,
    sunset_minutes: int,
    offset_minutes: int,
) -> bool:
    end = sunset_minutes + offset_minutes
    if end > MINUTES_PER_DAY:
        return False
    return now_minutes >= sunrise_minutes and now_minutes < end


def desired_bool_for_device_condition_state(state: DeviceConditionState) -> bool:
    """Return the natural cached bool that means ``state`` is currently true."""
    return state.desired_bool()


def iter_device_dwell_for_s_conditions(
    conditions: list[RuleConditionOut],
) -> list[DevicesAnyInStateForSCondition]:
    found: list[DevicesAnyInStateForSCondition] = []
    for condition in conditions:
        if isinstance(condition, DevicesAnyInStateForSCondition):
            found.append(condition)
        elif isinstance(condition, AllConditionsCondition):
            found.extend(iter_device_dwell_for_s_conditions(condition.conditions))
        elif isinstance(condition, AnyConditionsCondition):
            found.extend(iter_device_dwell_for_s_conditions(condition.conditions))
    return found


def iter_dwell_for_s_conditions(
    conditions: list[RuleConditionOut],
) -> list[UsersInsideGeofenceForSCondition | UsersOutsideGeofenceForSCondition]:
    found: list[UsersInsideGeofenceForSCondition | UsersOutsideGeofenceForSCondition] = []
    for condition in conditions:
        if isinstance(
            condition,
            UsersInsideGeofenceForSCondition | UsersOutsideGeofenceForSCondition,
        ):
            found.append(condition)
        elif isinstance(condition, AllConditionsCondition):
            found.extend(iter_dwell_for_s_conditions(condition.conditions))
        elif isinstance(condition, AnyConditionsCondition):
            found.extend(iter_dwell_for_s_conditions(condition.conditions))
    return found


def iter_users_together_conditions(conditions: list[RuleConditionOut]) -> list[UsersTogetherCondition]:
    """Every ``users_together`` condition nested anywhere under ``conditions``."""
    found: list[UsersTogetherCondition] = []
    for condition in conditions:
        if isinstance(condition, UsersTogetherCondition):
            found.append(condition)
        elif isinstance(condition, AllConditionsCondition | AnyConditionsCondition):
            found.extend(iter_users_together_conditions(condition.conditions))
    return found


def natural_bool_for_device_family(
    ctx: RuleEvaluationContext,
    *,
    family_id: DeviceFamilyId,
    device_id: str,
) -> bool | None:
    """Return the family's natural cached bool (on/open/playing/occupied) for ``device_id``.

    EP1 returns occupancy (``True`` = occupied, ``False`` = clear). That value
    feeds device-dwell streak sync in the rule evaluator; omitting EP1 leaves
    ``device_bool_since`` empty so ``dwell_satisfied`` + ``devices_any_in_state_for_s``
    rules never cross (issue #681).
    """
    ref = RuleConditionDeviceRefOut(device_id=device_id, family_id=family_id)
    match family_id:
        case DeviceFamilyId.EP1:
            return _cached_device_is_occupied(ctx, ref)
        case DeviceFamilyId.KASA | DeviceFamilyId.SONOS | DeviceFamilyId.VIZIO:
            return _cached_device_is_on(ctx, ref)
        case DeviceFamilyId.TAILWIND:
            return _cached_device_is_open(ctx, ref)
        case _:
            return None


def _is_in_local_time_window(
    start_hhmm: str,
    end_hhmm: str,
    now: datetime,
) -> bool | None:
    start = _parse_hhmm(start_hhmm)
    end = _parse_hhmm(end_hhmm)
    if start is None or end is None:
        return None
    now_minutes = _local_minutes_from_dt(now)
    if start <= end:
        return start <= now_minutes < end
    return now_minutes >= start or now_minutes < end


def _join_names(names: list[str]) -> str:
    if not names:
        return "nobody"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{', '.join(names[:-1])}, and {names[-1]}"


def _local_minutes_from_dt(dt: datetime) -> int:
    return dt.hour * 60 + dt.minute


def _local_minutes_from_iso(iso: str, tz: ZoneInfo) -> int:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz)
    return _local_minutes_from_dt(dt)


def _log_wifi_home_presence_overrode_low_accuracy(
    user_id: str,
    geofence_id: str,
    *,
    accuracy_m: int | None,
    threshold_m: int,
) -> None:
    _LOGGER.info(
        "[rules] wifi home presence overrode low-accuracy location "
        "user_id=%s geofence_id=%s accuracy_m=%s threshold_m=%s",
        user_id,
        geofence_id,
        accuracy_m,
        threshold_m,
    )


def _observed_arrival_at(
    ctx: RuleEvaluationContext,
    roster_user_id: str,
    geofence: GeofenceOut,
    min_accuracy_m: int,
) -> float | None:
    """When the user's current stay inside the geofence began, if that entry was actually seen.

    Read from the stored fixes that are accurate enough for the rule (so each
    rule judges arrivals by its own accuracy limit), an arrival is the first
    fix of the run of inside fixes that ends now, and it counts only when an
    accurate fix outside the geofence came right before that run. A history
    that starts inside leaves the arrival unknown: the person may have been
    home for hours, and the oldest retained fix says nothing about when they
    arrived. A fix whose accuracy circle straddles the edge is neither inside
    nor outside, so jitter at the edge does not look like leaving and coming
    back. Fixes dated after the evaluation time are ignored, fixes are ordered
    by when they were measured, and at an exact tie the outside fix is taken as
    the later one, which never invents an arrival. The history window applies to
    when a fix was measured, not when it was reported, so a delayed upload cannot
    establish an arrival from older evidence.
    """
    now_epoch = ctx.now.timestamp()
    rows = list(ctx.user_location_history.get(roster_user_id, ()))
    latest = ctx.user_locations.get(roster_user_id)
    if latest is not None and all(
        (row.fix_at, row.lat, row.lon) != (latest.fix_at, latest.lat, latest.lon) for row in rows
    ):
        rows.append(latest)
    fixes: list[tuple[float, bool]] = []
    for row in rows:
        measured_at = _location_fix_at_epoch(row)
        if (
            measured_at is None
            or measured_at > now_epoch
            or measured_at < now_epoch - ctx.walkback_max_s
            or not _location_usable_for_rule(row, min_accuracy_m)
        ):
            continue
        distance_m = _haversine_m(row.lat, row.lon, geofence.center_lat, geofence.center_lon)
        if distance_m <= geofence.radius_m:
            fixes.append((measured_at, True))
        elif distance_m - (row.accuracy_m or 0) > geofence.radius_m:
            fixes.append((measured_at, False))
    fixes.sort(key=lambda fix: (fix[0], not fix[1]))
    index = len(fixes) - 1
    if index < 0 or not fixes[index][1]:
        return None
    while index >= 0 and fixes[index][1]:
        index -= 1
    if index < 0:
        return None
    return fixes[index + 1][0]


def _parse_hhmm(hhmm: str) -> int | None:
    match = _HHMM_RE.match(hhmm.strip())
    if match is None:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        return None
    return hour * 60 + minute


def _past_arrival_window(condition: UsersInsideGeofenceForSCondition, inside_s: float) -> bool:
    """True when ``max_inside_s`` is set and the user has been inside longer than that."""
    return condition.max_inside_s is not None and inside_s > condition.max_inside_s


def _past_arrival_window_at(
    condition: UsersInsideGeofenceForSCondition,
    now_epoch: float,
    arrived_at: float | None,
    inside_since: float,
) -> bool:
    """Apply ``max_inside_s`` to the real arrival time, not the time a rule gate opened.

    ``inside_since`` may have been moved forward to when the rule became eligible
    (for example an ``after_local_time`` gate), which would make someone who
    arrived hours ago look like a new arrival.
    """
    return _past_arrival_window(condition, now_epoch - (inside_since if arrived_at is None else arrived_at))


def _past_arrival_window_line(condition: UsersInsideGeofenceForSCondition, name: str, elapsed_label: str) -> str:
    assert condition.max_inside_s is not None
    return f"{name} inside {elapsed_label}, past the {_format_dwell_need_s(condition.max_inside_s)} arrival window"


def _presence_user_ids_for_condition(
    condition: RuleConditionOut,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> set[str]:
    if isinstance(condition, AllConditionsCondition):
        ids: set[str] = set()
        for child in condition.conditions:
            ids.update(_presence_user_ids_for_condition(child, rule, ctx))
        return ids
    if isinstance(condition, AnyConditionsCondition):
        ids: set[str] = set()
        for child in condition.conditions:
            child_ids = _presence_user_ids_for_condition(child, rule, ctx)
            if child_ids:
                ids.update(child_ids)
        return ids
    if isinstance(condition, UsersArrivedTogetherCondition):
        return _roster_user_ids_satisfying_users_arrived_together(
            condition,
            rule,
            ctx,
        )
    if isinstance(condition, UsersInsideGeofenceCondition):
        return _roster_user_ids_satisfying_users_inside_geofence(
            condition,
            rule,
            ctx,
        )
    if isinstance(condition, UsersInsideGeofenceForSCondition):
        return _roster_user_ids_satisfying_users_inside_geofence_for_s(
            condition,
            rule,
            ctx,
        )
    if isinstance(condition, UsersMinDistanceFromHomeMCondition):
        return _roster_user_ids_satisfying_users_min_distance_from_home_m(
            condition,
            rule,
            ctx,
        )
    if isinstance(condition, UsersOutsideGeofenceCondition):
        return _roster_user_ids_satisfying_users_outside_geofence(
            condition,
            rule,
            ctx,
        )
    if isinstance(condition, UsersOutsideGeofenceForSCondition):
        return _roster_user_ids_satisfying_users_outside_geofence_for_s(
            condition,
            rule,
            ctx,
        )
    if isinstance(
        condition,
        (
            AfterLocalTimeCondition,
            AfterSunsetCondition,
            BeforeLocalTimeCondition,
            BeforeSunriseCondition,
            BeforeSunsetCondition,
            DaylightCondition,
            DaysOfWeekCondition,
            DeviceNotManuallyOffWithinCondition,
            DevicesAllInStateCondition,
            DevicesAnyInStateCondition,
            DevicesAnyInStateForSCondition,
            DevicesAnyTransitionedToStateCondition,
            Ep1ReadingCompareCondition,
            LocalTimeWindowCondition,
        ),
    ):
        return set()
    if isinstance(condition, UsersTogetherCondition):
        return _roster_user_ids_satisfying_users_together(condition, rule, ctx)
    # Non-presence leaves contribute no roster ids. Prefer empty over assert so a
    # newly added RuleConditionOut variant cannot crash scheduled-tick logging.
    _LOGGER.warning(
        "[rules] ignoring non-presence condition type %s in presence_user_ids_for_condition",
        type(condition).__name__,
    )
    return set()


def _resolved_location_for_geofence_rule(
    latest: UserLocationOut | None,
    history: tuple[UserLocationOut, ...] | list[UserLocationOut],
    *,
    geofence_id: str,
    min_accuracy_m: int,
    now_epoch: float,
    ctx: RuleEvaluationContext,
    roster_user_id: str,
) -> UserLocationOut | None:
    """Prefer a raw WiFi-home reading, then walk back for the last usable GPS location."""
    if latest is not None:
        settings = load_settings_location()
        if _wifi_home_presence_applies_for_location(
            settings,
            geofence_id,
            latest,
            geofences=ctx.geofences,
            min_accuracy_m=min_accuracy_m,
            ctx=ctx,
            roster_user_id=roster_user_id,
        ):
            return latest
    return _effective_location_for_rule(
        latest,
        history,
        min_accuracy_m=min_accuracy_m,
        now_epoch=now_epoch,
        walkback_max_s=ctx.walkback_max_s,
    )


def _roster_user_ids_satisfying_users_arrived_together(
    condition: UsersArrivedTogetherCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> set[str]:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    if geofence is None:
        return set()
    rows = _arrival_rows(condition, rule, ctx, geofence)
    if any(row.problem is not None for row in rows) or _arrival_gap_s(rows) > condition.max_gap_s:
        return set()
    return {row.roster_user_id for row in rows if row.roster_user_id is not None}


def _roster_user_ids_satisfying_users_inside_geofence(
    condition: UsersInsideGeofenceCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> set[str]:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    if geofence is None:
        return set()
    min_accuracy_m = rule.min_location_accuracy_m
    satisfied: set[str] = set()
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            continue
        location = ctx.user_locations.get(roster_user_id)
        if location is None:
            continue
        effective = _resolved_location_for_geofence_rule(
            location,
            ctx.user_location_history.get(roster_user_id, ()),
            geofence_id=condition.geofence_id,
            min_accuracy_m=min_accuracy_m,
            now_epoch=ctx.now.timestamp(),
            ctx=ctx,
            roster_user_id=roster_user_id,
        )
        if effective is None:
            continue
        counts_inside, _used_wifi = _user_counts_inside_geofence_for_rule(
            effective,
            geofence,
            condition.geofence_id,
            min_accuracy_m,
            ctx,
            roster_user_id,
        )
        if counts_inside:
            satisfied.add(roster_user_id)
    return satisfied


def _roster_user_ids_satisfying_users_inside_geofence_for_s(
    condition: UsersInsideGeofenceForSCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> set[str]:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    if geofence is None:
        return set()
    min_accuracy_m = rule.min_location_accuracy_m
    now_epoch = ctx.now.timestamp()
    eligible_since = rule_eligible_since(rule, ctx)
    satisfied: set[str] = set()
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            continue
        location = ctx.user_locations.get(roster_user_id)
        if location is None:
            continue
        history = ctx.user_location_history.get(roster_user_id, ())
        effective = _resolved_location_for_geofence_rule(
            location,
            history,
            geofence_id=condition.geofence_id,
            min_accuracy_m=min_accuracy_m,
            now_epoch=now_epoch,
            ctx=ctx,
            roster_user_id=roster_user_id,
        )
        arrived_at = ctx.geofence_inside_since.get(
            (roster_user_id, condition.geofence_id),
        )
        inside_since = arrived_at
        if inside_since is not None and eligible_since is not None:
            inside_since = max(inside_since, eligible_since)
        if inside_since is not None:
            inside_s = now_epoch - inside_since
            if _past_arrival_window_at(condition, now_epoch, arrived_at, inside_since):
                continue
            if inside_s >= condition.min_inside_s:
                accurate_inside = _accurate_inside_from_location(
                    effective,
                    geofence,
                    condition.geofence_id,
                    min_accuracy_m,
                    ctx,
                    roster_user_id,
                )
                if accurate_inside is not False:
                    satisfied.add(roster_user_id)
                    continue
        location_eval = effective or location
        counts_inside, _used_wifi = _user_counts_inside_geofence_for_rule(
            location_eval,
            geofence,
            condition.geofence_id,
            min_accuracy_m,
            ctx,
            roster_user_id,
        )
        if not counts_inside:
            continue
        if inside_since is None:
            continue
        if now_epoch - inside_since < condition.min_inside_s or _past_arrival_window_at(
            condition, now_epoch, arrived_at, inside_since
        ):
            continue
        satisfied.add(roster_user_id)
    return satisfied


def _roster_user_ids_satisfying_users_min_distance_from_home_m(
    condition: UsersMinDistanceFromHomeMCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> set[str]:
    home = try_resolve_home_location(load_settings_location())
    if home is None:
        return set()
    min_accuracy_m = rule.min_location_accuracy_m
    now_epoch = ctx.now.timestamp()
    satisfied: set[str] = set()
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            continue
        latest = ctx.user_locations.get(roster_user_id)
        if latest is None:
            continue
        effective = _effective_location_for_rule(
            latest,
            ctx.user_location_history.get(roster_user_id, ()),
            min_accuracy_m=min_accuracy_m,
            now_epoch=now_epoch,
            walkback_max_s=ctx.walkback_max_s,
        )
        if effective is None:
            continue
        distance_m = _haversine_m(
            effective.lat,
            effective.lon,
            home.lat,
            home.lon,
        )
        if distance_m >= condition.min_distance_m:
            satisfied.add(roster_user_id)
    return satisfied


def _roster_user_ids_satisfying_users_outside_geofence(
    condition: UsersOutsideGeofenceCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> set[str]:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    if geofence is None:
        return set()
    settings = load_settings_location()
    min_accuracy_m = rule.min_location_accuracy_m
    satisfied: set[str] = set()
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            continue
        location = ctx.user_locations.get(roster_user_id)
        if location is None:
            continue
        effective = _resolved_location_for_geofence_rule(
            location,
            ctx.user_location_history.get(roster_user_id, ()),
            geofence_id=condition.geofence_id,
            min_accuracy_m=min_accuracy_m,
            now_epoch=ctx.now.timestamp(),
            ctx=ctx,
            roster_user_id=roster_user_id,
        )
        if effective is None:
            continue
        if _wifi_home_presence_applies_for_location(
            settings,
            condition.geofence_id,
            effective,
            geofences=ctx.geofences,
            min_accuracy_m=min_accuracy_m,
            ctx=ctx,
            roster_user_id=roster_user_id,
        ):
            continue
        if not _location_usable_for_rule(effective, min_accuracy_m):
            continue
        if not _user_inside_geofence(effective, geofence, min_accuracy_m):
            satisfied.add(roster_user_id)
    return satisfied


def _roster_user_ids_satisfying_users_outside_geofence_for_s(
    condition: UsersOutsideGeofenceForSCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> set[str]:
    geofence = next(
        (row for row in ctx.geofences if row.geofence_id == condition.geofence_id),
        None,
    )
    if geofence is None:
        return set()
    min_accuracy_m = rule.min_location_accuracy_m
    now_epoch = ctx.now.timestamp()
    eligible_since = rule_eligible_since(rule, ctx)
    satisfied: set[str] = set()
    for rule_user_id in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(rule_user_id)
        if roster_user_id is None:
            continue
        location = ctx.user_locations.get(roster_user_id)
        if location is None:
            continue
        history = ctx.user_location_history.get(roster_user_id, ())
        effective = _resolved_location_for_geofence_rule(
            location,
            history,
            geofence_id=condition.geofence_id,
            min_accuracy_m=min_accuracy_m,
            now_epoch=now_epoch,
            ctx=ctx,
            roster_user_id=roster_user_id,
        )
        outside_since = ctx.geofence_outside_since.get(
            (roster_user_id, condition.geofence_id),
        )
        if outside_since is not None and eligible_since is not None:
            outside_since = max(outside_since, eligible_since)
        if outside_since is not None:
            outside_s = now_epoch - outside_since
            if outside_s >= condition.min_outside_s:
                accurate_inside = _accurate_inside_from_location(
                    effective,
                    geofence,
                    condition.geofence_id,
                    min_accuracy_m,
                    ctx,
                    roster_user_id,
                )
                if accurate_inside is not True:
                    satisfied.add(roster_user_id)
                    continue
        location_eval = effective or location
        counts_inside, _used_wifi = _user_counts_inside_geofence_for_rule(
            location_eval,
            geofence,
            condition.geofence_id,
            min_accuracy_m,
            ctx,
            roster_user_id,
        )
        if counts_inside:
            continue
        if not _location_usable_for_rule(location_eval, min_accuracy_m):
            continue
        if outside_since is None:
            continue
        if now_epoch - outside_since < condition.min_outside_s:
            continue
        satisfied.add(roster_user_id)
    return satisfied


def _roster_user_ids_satisfying_users_together(
    condition: UsersTogetherCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> set[str]:
    pairs, missing = _together_pairs(condition, rule, ctx)
    if missing or _together_verdict(condition, pairs) is not True:
        return set()
    return {roster_user_id for pair in pairs for roster_user_id in pair.roster_user_ids}


def _together_detail(condition: UsersTogetherCondition, pair: TogetherPair, rule: RuleOut) -> str:
    estimate = pair.estimate
    who = _join_names(list(pair.names))
    params = _together_params(condition, rule)
    if not estimate.known:
        track = estimate.unknown_track if estimate.unknown_track is not None else 0
        if estimate.unknown_reason is UnknownReason.NO_GOOD_FIXES:
            reason = (
                f"{pair.names[track]} has no fix with a reported accuracy of {params.accuracy_limit_m:g} m or better"
            )
        elif estimate.unknown_reason is UnknownReason.STALE_FIX:
            age = estimate.newest_fix_age_s[track] or 0.0
            reason = (
                f"{pair.names[track]}'s newest usable fix is {_format_dwell_elapsed_s(age)} old "
                f"(at most {_format_dwell_duration_s(params.freshness_s)} allowed)"
            )
        else:
            recent = estimate.windows[0] if estimate.windows else None
            counts = f" ({recent.usable} of {recent.total} instants)" if recent is not None else ""
            reason = f"too few usable fixes in the last minute to compare them{counts}"
        return f"{who}: unknown, {reason}"
    if estimate.apart_basis is ApartBasis.COARSE_FIXES:
        return (
            f"{who}: apart, {_format_distance_m(estimate.distance_now_m or 0.0)} between the latest fixes "
            f"(one has no reported accuracy of {params.accuracy_limit_m:g} m or better, "
            f"but is too far away for that to matter)"
        )
    if estimate.apart_basis is ApartBasis.HOME_WIFI:
        return (
            f"{who}: apart, {_format_distance_m(estimate.distance_now_m or 0.0)} between the latest fixes "
            f"(one phone reported on the home Wi-Fi, so that person is already home, and the other is away from it)"
        )
    if estimate.apart_basis is ApartBasis.NOT_RECENTLY_CLOSE:
        return (
            f"{who}: apart, {_format_distance_m(estimate.distance_now_m or 0.0)} between the latest fixes "
            f"(not within {_format_distance_m(params.far_m)} of each other in the last "
            f"{_format_dwell_duration_s(params.recent_close_window_s)})"
        )
    if estimate.apart_basis is ApartBasis.RESIDENT_HOME_PHONE:
        return (
            f"{who}: apart, {_format_distance_m(estimate.distance_now_m or 0.0)} between the latest fixes "
            f"(one phone has been on the home Wi-Fi for minutes, so that person is home, "
            f"and the other was never near it)"
        )
    if estimate.apart_basis is ApartBasis.STATIONARY_PEER:
        return (
            f"{who}: apart, {_format_distance_m(estimate.distance_now_m or 0.0)} between the latest fixes "
            f"(one phone keeps reporting the same old location, which is treated as not having moved)"
        )
    if estimate.together_basis is TogetherBasis.CARRIED_HISTORY:
        quiet = any(age is not None and age > params.freshness_s for age in estimate.newest_fix_age_s)
        why = (
            "one phone has gone quiet since"
            if quiet
            else "both phones report, but the last minute is too sparse to compare"
        )
        parts = [
            f"{who}: confidence {estimate.confidence or 0.0:.2f} "
            f"(close for the last {_format_dwell_duration_s(params.windows[0].length_s)} before the newest shared fix, "
            f"{_format_dwell_elapsed_s(estimate.anchor_lag_s or 0.0)} ago; {why}, "
            f"so they are assumed to still be together)"
        ]
        if estimate.distance_now_m is not None:
            parts.append(f"{_format_distance_m(estimate.distance_now_m)} apart at the latest shared fix")
        dropped = sum(estimate.dropped_quality) + sum(estimate.dropped_speed)
        if dropped:
            parts.append(f"{dropped} low-quality fix{'es' if dropped != 1 else ''} ignored")
        parts.append(
            f"needs {condition.min_confidence:.2f}"
            if condition.expected
            else f"apart needs at most {1.0 - condition.min_confidence:.2f}"
        )
        return ", ".join(parts)
    windows = ", ".join(
        f"{_format_dwell_duration_s(window.length_s)} "
        f"{'n/a' if window.closeness is None else f'{window.closeness:.2f}'}"
        for window in estimate.windows
    )
    parts = [f"{who}: confidence {estimate.confidence or 0.0:.2f} ({windows})"]
    if estimate.distance_now_m is not None:
        lag = estimate.anchor_lag_s or 0.0
        when = f" ({_format_dwell_elapsed_s(lag)} ago)" if lag >= 5.0 else ""
        parts.append(f"{_format_distance_m(estimate.distance_now_m)} apart at the latest shared fix{when}")
    ages = [age for age in estimate.newest_fix_age_s if age is not None]
    if len(ages) == 2:
        parts.append(f"newest fixes {_format_dwell_elapsed_s(ages[0])} and {_format_dwell_elapsed_s(ages[1])} old")
    dropped = sum(estimate.dropped_quality) + sum(estimate.dropped_speed)
    if dropped:
        parts.append(f"{dropped} low-quality fix{'es' if dropped != 1 else ''} ignored")
    if condition.expected:
        parts.append(f"needs {condition.min_confidence:.2f}")
    else:
        parts.append(f"apart needs at most {1.0 - condition.min_confidence:.2f}")
    if estimate.is_together(condition.min_confidence) is False and estimate.is_apart(condition.min_confidence) is False:
        parts.append("in between, so neither together nor apart")
    return ", ".join(parts)


def _together_pairs(
    condition: UsersTogetherCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
    *,
    reporting_user_id: str | None = None,
) -> tuple[list[TogetherPair], list[str]]:
    """The estimate for every pair of listed users, plus the references that are not in the roster.

    With ``reporting_user_id`` only the pairs that include that user are estimated.
    """
    roster_pairs, missing = _together_roster_pairs(condition, ctx)
    if missing:
        return [], missing
    # A carried verdict is only for a real geofence edge, where waiting for a quiet phone is not an option; a
    # scheduled, device-state or dwell pass should not act on missing data.
    params = replace(_together_params(condition, rule), carry_enabled=ctx.triggered_by is RuleEvaluationCause.EDGE)
    now = ctx.now.timestamp()
    wanted = [pair for pair in roster_pairs if reporting_user_id is None or reporting_user_id in pair]
    try:
        home_ids = wifi_home_geofence_ids(load_settings_location(), ctx.geofences)
    except (AutomationRulesLoadError, OSError):
        # Without readable settings there is no home area, so only the Wi-Fi basis is lost.
        home_ids = frozenset()
    home_areas = [area for area in ctx.geofences if area.geofence_id in home_ids]
    tracks = {
        roster_user_id: _track_for_user(ctx, roster_user_id, home_areas) for pair in wanted for roster_user_id in pair
    }
    pairs = [
        TogetherPair(
            estimate=estimate_together(tracks[first], tracks[second], now=now, params=params),
            names=(_user_display_name(ctx, first), _user_display_name(ctx, second)),
            roster_user_ids=(first, second),
        )
        for first, second in wanted
    ]
    return pairs, []


def _together_roster_pairs(
    condition: UsersTogetherCondition,
    ctx: RuleEvaluationContext,
) -> tuple[list[tuple[str, str]], list[str]]:
    """Every pair of the condition's roster users, plus the references that are not in the roster."""
    missing: list[str] = []
    roster_user_ids: list[str] = []
    for reference in condition.user_ids:
        roster_user_id = ctx.resolve_user_id(reference)
        if roster_user_id is None:
            missing.append(reference)
        elif roster_user_id not in roster_user_ids:
            roster_user_ids.append(roster_user_id)
    if missing:
        return [], missing
    return list(itertools.combinations(roster_user_ids, 2)), []


def _together_params(condition: UsersTogetherCondition, rule: RuleOut) -> TogetherParams:
    return TogetherParams(
        accuracy_limit_m=float(rule.min_location_accuracy_m),
        # A carried verdict is known, so it must not fall in the dead zone of a stricter rule: that would settle the
        # condition as unmet and lose the deferred edge an unknown verdict keeps alive.
        carry_min_confidence=min(1.0, max(DEFAULT_CARRY_MIN_CONFIDENCE, condition.min_confidence)),
        far_m=condition.far_m,
        near_m=condition.near_m,
    )


def _together_verdict(condition: UsersTogetherCondition, pairs: list[TogetherPair]) -> bool | None:
    """Whether every pair satisfies the condition: ``None`` when it cannot be told, ``False`` when any pair does not."""
    answers = [
        pair.estimate.is_together(condition.min_confidence)
        if condition.expected
        else pair.estimate.is_apart(condition.min_confidence)
        for pair in pairs
    ]
    if not answers or all(answer is None for answer in answers):
        return None
    if any(answer is False for answer in answers):
        return False
    if any(answer is None for answer in answers):
        return None
    return True


def _track_for_user(
    ctx: RuleEvaluationContext, roster_user_id: str, home_areas: Sequence[GeofenceOut]
) -> list[TrackFix]:
    """The user's stored history plus the latest fix as a track of measured positions.

    Reports older than the history window and fixes dated after now (kept for the stationary-peer
    exception) are marked ``report_only`` so they never feed the cleaning or the interpolation.
    """
    locations = list(ctx.user_location_history.get(roster_user_id, ()))
    latest = ctx.user_locations.get(roster_user_id)
    if latest is not None and all(row.fix_at != latest.fix_at for row in locations):
        locations.append(latest)
    seen = {(row.fix_at, row.reported_at, row.lat, row.lon) for row in locations}
    extras = [
        row
        for row in ctx.user_location_reports.get(roster_user_id, ())
        if (row.fix_at, row.reported_at, row.lat, row.lon) not in seen
    ]
    now_epoch = ctx.now.timestamp()
    fixes: list[TrackFix] = []
    for report_only, rows in ((False, locations), (True, extras)):
        for location in rows:
            measured_at = _location_fix_at_epoch(location)
            if measured_at is None:
                continue
            fixes.append(
                TrackFix(
                    accuracy_m=None if location.accuracy_m is None else float(location.accuracy_m),
                    at=measured_at,
                    home_wifi=_location_on_home_wifi(location, ctx, roster_user_id, home_areas),
                    lat=location.lat,
                    lon=location.lon,
                    # A fix dated after now (a phone clock running ahead) is no measurement of the present, but a
                    # report of another position still says the phone has moved.
                    report_only=report_only or measured_at > now_epoch,
                    reported_at=_location_reported_at_epoch_or_none(location),
                ),
            )
    return fixes


def _user_counts_inside_geofence_for_rule(
    location: UserLocationOut,
    geofence: GeofenceOut,
    geofence_id: str,
    min_accuracy_m: int,
    ctx: RuleEvaluationContext,
    roster_user_id: str,
) -> tuple[bool, bool]:
    """Return whether a user counts as inside and whether WiFi overrode low GPS."""
    settings = load_settings_location()
    if _wifi_home_presence_applies_for_location(
        settings,
        geofence_id,
        location,
        geofences=ctx.geofences,
        min_accuracy_m=min_accuracy_m,
        ctx=ctx,
        roster_user_id=roster_user_id,
    ):
        return True, True
    if not _location_usable_for_rule(location, min_accuracy_m):
        return False, False
    return _user_inside_geofence(location, geofence, min_accuracy_m), False


def _user_display_name(
    ctx: RuleEvaluationContext,
    user_id: str,
) -> str:
    display_name = ctx.user_display_names.get(user_id)
    trimmed = (display_name or "").strip()
    if trimmed:
        return trimmed
    return user_id


def _user_inside_geofence(
    location: UserLocationOut | None,
    geofence: GeofenceOut,
    min_accuracy_m: int,
) -> bool:
    if not _location_usable_for_rule(location, min_accuracy_m):
        return False
    if not geofence.enabled or location is None:
        return False
    distance_m = _haversine_m(
        location.lat,
        location.lon,
        geofence.center_lat,
        geofence.center_lon,
    )
    return distance_m <= geofence.radius_m


def _wifi_home_presence_applies_for_location(
    settings: SettingsLocationOut,
    geofence_id: str,
    location: UserLocationOut,
    *,
    geofences: tuple[GeofenceOut, ...],
    min_accuracy_m: int,
    ctx: RuleEvaluationContext,
    roster_user_id: str,
) -> bool:
    return wifi_home_presence_applies(
        settings,
        geofence_id,
        location.connection_type,
        accuracy_m=location.accuracy_m,
        geofences=geofences,
        lat=location.lat,
        lon=location.lon,
        min_accuracy_m=min_accuracy_m,
        home_wifi_bssid=ctx.user_home_wifi_bssid.get(roster_user_id),
        home_wifi_ssid=ctx.user_home_wifi_ssid.get(roster_user_id),
        observed_wifi_bssid=location.wifi_bssid,
        observed_wifi_ssid=location.wifi_ssid,
    )


def _to_iso_z(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def users_together_pairs(
    condition: UsersTogetherCondition,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
    *,
    reporting_user_id: str | None = None,
) -> list[TogetherPair]:
    """The togetherness estimate for every pair of the condition's users (empty when a user is not in the roster).

    With ``reporting_user_id`` only the pairs that include that user are estimated.
    """
    pairs, missing = _together_pairs(condition, rule, ctx, reporting_user_id=reporting_user_id)
    return [] if missing else pairs


def users_together_roster_pairs(
    condition: UsersTogetherCondition,
    ctx: RuleEvaluationContext,
) -> list[tuple[str, str]]:
    """The roster user pairs of the condition, without estimating them (empty when a user is not in the roster)."""
    pairs, missing = _together_roster_pairs(condition, ctx)
    return [] if missing else pairs


def presence_user_ids_for_rule(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> tuple[str, ...]:
    """Return roster user ids whose geofence presence currently satisfies the rule."""
    ids: set[str] = set()
    for condition in rule.conditions.all:
        ids.update(_presence_user_ids_for_condition(condition, rule, ctx))
    return tuple(sorted(ids))


def dwell_episode_blocks_fire(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> bool:
    """Return True when every dwell user already fired for the current presence episode."""
    if (
        RuleTrigger.DEVICE_STATE not in rule.triggers
        and RuleTrigger.DWELL_SATISFIED not in rule.triggers
        and RuleTrigger.SCHEDULED not in rule.triggers
    ):
        return False
    dwell_conditions = iter_dwell_for_s_conditions(rule.conditions.all)
    if not dwell_conditions:
        return False
    checked_any = False
    for condition in dwell_conditions:
        if isinstance(condition, UsersOutsideGeofenceForSCondition):
            consumed = ctx.scheduled_outside_dwell_consumed_episode
        else:
            consumed = ctx.scheduled_inside_dwell_consumed_episode
        for rule_user_id in condition.user_ids:
            roster_user_id = ctx.resolve_user_id(rule_user_id)
            if roster_user_id is None:
                continue
            checked_any = True
            episode = ctx.geofence_presence_episode.get(
                (roster_user_id, condition.geofence_id),
                0,
            )
            if consumed.get((rule.id, roster_user_id, condition.geofence_id)) != episode:
                return False
    return checked_any
