"""Asyncio automation rule evaluator on location ingest."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from app.api.schemas import (
    AllConditionsCondition,
    AnyConditionsCondition,
    DevicesAllInStateCondition,
    DevicesAnyInStateCondition,
    DevicesAnyInStateForSCondition,
    Ep1ReadingCompareCondition,
    GeofenceOut,
    RuleConditionOut,
    RuleDeviceActionOut,
    RuleOut,
    SettingsLocationOut,
    UserLocationOut,
    UsersArrivedTogetherCondition,
    UsersInsideGeofenceCondition,
    UsersInsideGeofenceForSCondition,
    UsersOutsideGeofenceCondition,
    UsersOutsideGeofenceForSCondition,
    UsersTogetherCondition,
    VacationModeSettingsOut,
    normalized_rule_notification_emails,
)
from app.arrival_grace_store import load_arrival_grace_until, save_last_arrival_at
from app.astronomical_phrasing import (
    SunTimingNote,
    describe_rule_sun_timing,
    rule_has_astronomical_condition,
)
from app.astronomical_schedule import (
    astronomical_repeat_cron,
    materialize_astronomical_cron,
    next_astronomical_repeat_evaluate_at,
    parse_schedule_materialized_for,
    schedule_materialized_for_date,
    uses_astronomical_eligibility_wake,
    uses_astronomical_materialized_schedule,
    uses_astronomical_repeat_schedule,
)
from app.automation_rules_loader import (
    list_automation_rules,
    load_arrival_grace_settings,
    load_settings_location,
    load_vacation_mode_settings,
)
from app.cron_schedule import (
    fired_on_same_local_calendar_day,
    local_calendar_date,
    next_scheduled_evaluate_at,
)
from app.deferred_device_action_store import (
    delete_deferred_device_actions,
    delete_deferred_device_actions_for_rule,
    insert_deferred_device_action,
    list_deferred_device_actions,
)
from app.device_display import format_device_display
from app.device_enums import (
    DeviceConditionState,
    DeviceFamilyId,
    Ep1ReadingMetric,
    RuleActionDirection,
    RuleActionSkipReason,
    RuleEvaluationCause,
    RuleEvaluationOutcome,
    RuleTrigger,
)
from app.device_rule_wake import DeviceBoolTransition, format_bool_state_label
from app.domesti_bot_cli import DeviceManagersState
from app.dwell_watch_index import (
    DeviceDwellWatch,
    DwellDirection,
    build_device_dwell_watch_index,
    build_dwell_watch_index,
)
from app.expected_device_change import is_expected_device_change
from app.geofence_transition_state_store import (
    GeofenceTransitionStateRecord,
    list_geofence_transition_states,
    upsert_geofence_transition_state,
)
from app.local_time_schedule import (
    after_local_time_start_datetime,
    extract_top_level_after_local_time,
    extract_top_level_local_time_window,
    is_local_time_window_open,
    materialize_after_local_time_cron,
    materialize_local_time_window_cron,
    uses_after_local_time_eligibility_wake,
    uses_after_local_time_materialized_schedule,
    uses_local_time_window_eligibility_wake,
    uses_local_time_window_materialized_schedule,
)
from app.location_history_retention import LocationHistoryRetention
from app.location_monitoring_policy import LocationMonitoringPolicy
from app.location_report import location_epoch_to_iso_z
from app.location_request_coordinator import (
    DeferredAccuracyEdgeSnapshot,
    LocationRequestContext,
    LocationRequestCoordinator,
)
from app.manual_device_off_store import list_manual_device_off_at
from app.mytracks_store import load_location_history_retention
from app.pending_fire_notification_store import (
    append_pending_fire_notification_outcomes,
    delete_pending_fire_notification,
    insert_pending_fire_notification,
    list_pending_fire_notifications,
    mark_pending_fire_notifications_cancelled_for_rule,
)
from app.presence_connection_type import connection_type_is_wifi
from app.presence_store import (
    UserLocationRecord,
    geofence_ids_containing_location,
    list_user_location_history_for_user,
    list_user_location_history_for_walkback_by_user,
    list_user_locations,
)
from app.rule_actions import (
    RuleActionDispatchError,
    RuleDeviceDispatchResult,
    RuleNotificationEmailOutcome,
    dispatch_rule_device_actions,
    lookup_preferred_label,
    partition_device_actions_by_delay,
    send_rule_held_off_email,
    send_rule_notification_email,
)
from app.rule_conditions import (
    LOCATION_HISTORY_WALKBACK_MAX_S,
    ManualOffHold,
    RuleEvaluationContext,
    RuleEvaluationResult,
    TogetherPair,
    _counts_for_steady_armed_state,
    _evaluate_condition,
    arrival_grace_end_for,
    arrival_grace_holds,
    compute_rules_sun_out,
    consume_scheduled_dwell_episodes_for_fire,
    desired_bool_for_device_condition_state,
    dwell_episode_blocks_fire,
    evaluate_rule,
    in_evening_window,
    iter_dwell_for_s_conditions,
    iter_users_together_conditions,
    manual_off_holds,
    natural_bool_for_device_family,
    presence_user_ids_for_rule,
    rule_eligible_since,
    users_together_pairs,
    users_together_roster_pairs,
)
from app.rule_device_action_outcome import RuleDeviceActionOutcome
from app.rule_fire_state_store import list_rule_fire_states, upsert_rule_fire_state
from app.rule_held_off_notice_store import (
    get_held_off_notified_off_at,
    prune_held_off_notices,
    record_held_off_notified,
)
from app.rule_notification import format_dry_run_action_line, format_rule_fire_timing_for_log
from app.rule_validation import (
    build_roster_user_id_lookup,
    collect_rule_user_ids,
    resolve_device_ref_to_backend_id,
    rule_references_user_id,
    rule_watches_backend_device_bool_state,
    rule_watches_backend_device_ep1_reading,
)
from app.rules_store import GeofenceRecord, list_geofences, list_users
from app.stale_device_display_name_email import maybe_send_stale_display_name_digest
from app.time_display import format_local_with_utc
from app.together_tracker import TogetherKey, TogetherTracker, format_together_event
from app.users_together import STATIONARY_REPORT_WINDOW_S, TogetherParams, UnknownReason
from app.vacation_mode import VacationModeTickResult, notify_vacation_transition, tick_vacation_mode
from app.vacation_mode_store import load_vacation_mode_state
from app.visitor_mode import restored_visitor_skip_actions, visitor_skip_status_detail
from app.wifi_home_presence import (
    history_row_geofence_inside,
    home_geofence_ids,
    wifi_home_geofence_ids,
    wifi_home_presence_applies,
)

_LOGGER = logging.getLogger(__name__)
# Public dwell-streak log contracts (asserted by hermetic tests).
RULE_DWELL_STREAK_LOG = "[rules] dwell-streak family_id=%s device_id=%s state=%s since=%s"
RULE_DWELL_STREAK_RESET_LOG = "[rules] dwell-streak-reset family_id=%s device_id=%s prior_state=%s reason=%s"
# Skip reason logged when only a device_not_manually_off_within hold blocks a rule.
RULE_SKIP_REASON_MANUAL_OFF_HOLD = "held_off_manual_off"
RULE_SKIP_REASON_ARRIVAL_GRACE = "arrival_grace"
# Skip reason recorded when the vacation-mode latch is armed and a rule would turn something on.
RULE_SKIP_REASON_VACATION_MODE = "vacation_mode"
# How long close() waits for a deferred vacation transition mail that is still being sent.
_VACATION_EMAIL_CLOSE_WAIT_S = 10.0
# Minimum gap before retrying a held-off notice whose send failed, so an SMTP
# outage does not stall evaluation with a blocked send on every trigger.
_HELD_OFF_RETRY_AFTER_S = 300.0
_LAST_SKIP_DETAIL_MAX_CHARS = 1000
# Rows of deleted rules are pruned at most this often.
_HELD_OFF_PRUNE_EVERY_S = 3600.0
_GEOFENCE_SEED_MAX_HISTORY_LOOKBACK_S = 86_400.0 * 7
_GEO_INSIDE_STATE_RECONCILE_S = 600.0
_GEO_OUTSIDE_STATE_RECONCILE_S = 600.0
# Retry cadence when a due delayed action can't dispatch yet because device
# discovery has not finished (e.g. shortly after a restart) — the action is kept
# queued rather than dropped so restart survival holds.
_DEFERRED_DEVICE_ACTION_DISCOVERY_RETRY_S = 5.0
_MAX_DEVICE_ACTION_DELAY_S = 86_400  # document; schema enforces
_MIN_GEOFENCE_OUTSIDE_DWELL_S = 300.0
_RULE_EVALUATOR_MAX_IDLE_S = 60.0
_RULE_EVALUATOR_MIN_SLEEP_S = 0.25
DeferredGeofenceEvent = Literal["entered", "left"]
RuleFireSource = Literal[
    "deferred",
    "device_state",
    "dwell_satisfied",
    "eligibility",
    "immediate",
    "scheduled",
]


@dataclass(frozen=True)
class _DeferredAccuracyEdge:
    event: DeferredGeofenceEvent
    expires_at: float
    geofence_id: str
    observed_at: float
    reason: str = "location_accuracy"
    rule_id: str = ""
    user_id: str = ""


@dataclass(frozen=True)
class _DeferredDeviceAction:
    action: RuleDeviceActionOut
    due_at: float
    fire_at: float
    rule_id: str
    # SQLite row id when persisted; None when no discovery cache is configured.
    row_id: int | None = None


@dataclass(frozen=True)
class GeofenceTransition:
    entered: bool = False
    left: bool = False


@dataclass(frozen=True)
class RuleEvaluatorFireState:
    effective_schedule_cron: str | None = None
    last_error: str | None = None
    last_evaluated_at: float | None = None
    last_fired_at: float | None = None
    last_outcome: str | None = None
    last_skip_detail: str | None = None
    last_skip_reason: str | None = None
    next_evaluate_at: float | None = None


@dataclass
class _RuleRuntimeState:
    effective_schedule_cron: str | None = None
    last_error: str | None = None
    last_evaluated_at: float | None = None
    last_fired_at: float | None = None
    last_outcome: str | None = None
    last_skip_detail: str | None = None
    last_skip_reason: str | None = None
    next_evaluate_at: float | None = None
    schedule_materialized_for: date | None = None
    visitor_skip_fire_at: float | None = None
    visitor_skip_outcomes: list[RuleDeviceActionOutcome] = field(default_factory=list)
    visitor_skip_restored_actions: str | None = None


class RuleEvaluator:
    """Evaluate file-backed rules on location ingest with geofence edge semantics."""

    def __init__(
        self,
        *,
        cache_path: Path | None,
        device_state_getter: Callable[[], DeviceManagersState | None],
        now_fn: Callable[[], float] | None = None,
    ) -> None:
        self._cache_path = cache_path
        self._device_state_getter = device_state_getter
        self._now_fn = now_fn or time.time
        # Geofence streak timestamps persist in SQLite and reload on startup;
        # live ingest reconciles against history when away streaks were truncated.
        self._deferred_accuracy_edges: dict[
            tuple[str, str, str, str],
            _DeferredAccuracyEdge,
        ] = {}
        # Delayed device_actions queue; mirrored to SQLite so it survives restart.
        self._deferred_device_actions: list[_DeferredDeviceAction] = []
        self._deferred_device_actions_task: asyncio.Task[None] | None = None
        self._deferred_device_actions_wake = asyncio.Event()
        # Which pairs of users are currently travelling together (breadcrumbs for auditing).
        self._together_tracker = TogetherTracker()
        # Natural bool streak per backend device (on/open/playing vs off/closed/paused).
        self._device_bool_since: dict[tuple[DeviceFamilyId, str], float] = {}
        self._device_bool_value: dict[tuple[DeviceFamilyId, str], bool] = {}
        # Ephemeral per-rule (streak ``since``, local calendar day) already
        # evaluated for device-state ``dwell_satisfied``. Cleared when the device
        # bool flips. ``fire_once_per_local_day`` re-arms when the stored day is
        # stale (successful prior-day fire or failed attempt with no
        # ``last_fired_at``); other rules debounce for the whole streak.
        self._device_dwell_satisfied_evaluated_since: dict[
            tuple[str, DeviceFamilyId, str, DeviceConditionState, int],
            tuple[float, date],
        ] = {}
        # Ephemeral per-rule ``since`` epoch already evaluated for
        # ``dwell_satisfied`` this streak — avoids re-running full rule checks on
        # every location ping. Cleared when the geofence streak side resets (enter,
        # leave, or a newer location retargets ``inside_since`` / ``outside_since``).
        # After restart, ``_seed_dwell_satisfied_eval_debounce`` warms slots for
        # episodes already fired or consumed; other debounce state is rebuilt on
        # the next location ingest.
        self._dwell_satisfied_evaluated_since: dict[
            tuple[str, str, str, DwellDirection, int],
            float,
        ] = {}
        self._event_loop: asyncio.AbstractEventLoop | None = None
        # rule id -> when a failed held-off notice was last attempted (retry cooldown);
        # which episodes were already mailed is persisted in ``rule_held_off_notice``.
        self._held_off_last_pruned_at: float | None = None
        self._held_off_send_failed_at: dict[str, float] = {}
        self._geofence_geo_inside_streak_since: dict[tuple[str, str], float] = {}
        self._geofence_geo_outside_streak_since: dict[tuple[str, str], float] = {}
        self._geofence_inside_since: dict[tuple[str, str], float] = {}
        self._geofence_outside_since: dict[tuple[str, str], float] = {}
        self._geofence_presence_episode: dict[tuple[str, str], int] = {}
        self._geofence_was_inside: dict[tuple[str, str], bool] = {}
        self._last_run_at: float | None = None
        self._last_after_local_time_materialization_date: date | None = None
        self._last_astronomical_materialization_date: date | None = None
        self._last_local_time_window_materialization_date: date | None = None
        self._next_sun_check_at: float | None = None
        self._in_flight_device_state_change_keys: set[tuple[DeviceFamilyId, str, Ep1ReadingMetric | None]] = set()
        self._pending_device_state_change_keys: set[tuple[DeviceFamilyId, str, Ep1ReadingMetric | None]] = set()
        # Latest bool transition per device awaiting its coalesced evaluation;
        # a newer transition replaces an older one that was never evaluated.
        self._pending_device_bool_transitions: dict[tuple[DeviceFamilyId, str], DeviceBoolTransition] = {}
        self._process_lock = asyncio.Lock()
        self._rule_state: dict[str, _RuleRuntimeState] = {}
        self._location_request_coordinator = LocationRequestCoordinator(
            cache_path=cache_path,
            now_fn=self._now_fn,
        )
        self._location_monitoring = LocationMonitoringPolicy(
            cache_path=cache_path,
            coordinator=self._location_request_coordinator,
            deferred_edges_for_user=self.deferred_accuracy_edge_snapshots_for_user,
            now_fn=self._now_fn,
        )
        self._location_request_coordinator._on_location_request_throttled = (
            self._location_monitoring.record_approach_request_throttled
        )
        self._scheduled_inside_dwell_consumed: dict[tuple[str, str, str], int] = {}
        self._scheduled_outside_dwell_consumed: dict[tuple[str, str, str], int] = {}
        self._stop = asyncio.Event()
        self._tick_task: asyncio.Task[None] | None = None
        self._vacation_email_tasks: set[asyncio.Task[None]] = set()
        # Sends one transition mail at a time in the order the latch changed (asyncio locks are first-come).
        self._vacation_email_lock = asyncio.Lock()
        self._load_persisted_rule_state()
        self._seed_geofence_state()
        self._seed_scheduled_dwell_consumed_from_persisted_fire()
        self._seed_dwell_satisfied_eval_debounce()
        self._seed_scheduled_evaluate_times()
        self._seed_deferred_device_actions()

    async def close(self) -> None:
        self._stop.set()
        self._deferred_device_actions_wake.set()
        await self._location_monitoring.close()
        if self._deferred_device_actions_task is not None and not self._deferred_device_actions_task.done():
            self._deferred_device_actions_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._deferred_device_actions_task
        self._deferred_device_actions_task = None
        self._deferred_device_actions.clear()
        if self._tick_task is not None and not self._tick_task.done():
            self._tick_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._tick_task
        self._tick_task = None
        if self._vacation_email_tasks:
            # A mail already handed to a worker thread cannot be cancelled; give it a bounded moment to finish.
            await asyncio.wait(set(self._vacation_email_tasks), timeout=_VACATION_EMAIL_CLOSE_WAIT_S)

    def deferred_accuracy_edge_snapshots_for_user(
        self,
        user_id: str,
    ) -> tuple[DeferredAccuracyEdgeSnapshot, ...]:
        """Return pending deferred accuracy edges for ``user_id``."""
        snapshots: list[DeferredAccuracyEdgeSnapshot] = []
        for deferred in self._deferred_accuracy_edges.values():
            if deferred.user_id != user_id:
                continue
            snapshots.append(
                DeferredAccuracyEdgeSnapshot(
                    event=deferred.event,
                    expires_at=deferred.expires_at,
                    geofence_id=deferred.geofence_id,
                    observed_at=deferred.observed_at,
                    rule_id=deferred.rule_id,
                    user_id=deferred.user_id,
                )
            )
        return tuple(snapshots)

    def device_bool_since_snapshot(self) -> dict[tuple[DeviceFamilyId, str], float]:
        """Return a copy of device natural-bool streak start times."""
        return dict(self._device_bool_since)

    def device_bool_value_snapshot(self) -> dict[tuple[DeviceFamilyId, str], bool]:
        """Return a copy of device natural-bool streak values."""
        return dict(self._device_bool_value)

    def fire_state_for_rule(self, rule_id: str) -> RuleEvaluatorFireState:
        state = self._rule_state.get(rule_id)
        if state is None:
            return RuleEvaluatorFireState()
        return RuleEvaluatorFireState(
            effective_schedule_cron=state.effective_schedule_cron,
            last_error=state.last_error,
            last_evaluated_at=state.last_evaluated_at,
            last_fired_at=state.last_fired_at,
            last_outcome=state.last_outcome,
            last_skip_detail=state.last_skip_detail,
            last_skip_reason=state.last_skip_reason,
            next_evaluate_at=state.next_evaluate_at,
        )

    def geofence_inside_since_snapshot(self) -> dict[tuple[str, str], float]:
        """Return a copy of inside-dwell streak start times keyed by user and geofence."""
        return dict(self._geofence_inside_since)

    def geofence_outside_since_snapshot(self) -> dict[tuple[str, str], float]:
        """Return a copy of outside-dwell streak start times keyed by user and geofence."""
        return dict(self._geofence_outside_since)

    def geofence_presence_episode_snapshot(self) -> dict[tuple[str, str], int]:
        """Return a copy of geofence presence episode counters keyed by user and geofence."""
        return dict(self._geofence_presence_episode)

    @property
    def last_run_at(self) -> float | None:
        return self._last_run_at

    def next_evaluate_at_for_rule(self, rule_id: str) -> float | None:
        state = self._rule_state.get(rule_id)
        if state is None:
            return None
        return state.next_evaluate_at

    def effective_schedule_cron_for_rule(self, rule_id: str) -> str | None:
        state = self._rule_state.get(rule_id)
        if state is None:
            return None
        return state.effective_schedule_cron

    @property
    def next_sun_check_at(self) -> float | None:
        return self._next_sun_check_at

    async def on_location_update(self, user_id: str) -> None:
        if self._cache_path is None:
            return
        trimmed = user_id.strip()
        if trimmed == "":
            return
        async with self._process_lock:
            await self._process_location_update(trimmed)

    def request_shutdown(self) -> None:
        self._stop.set()

    def schedule_location_update(self, user_id: str) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            event_loop = self._event_loop
            if event_loop is None:
                _LOGGER.warning(
                    "[rules] dropped location update for user_id=%s: no event loop registered yet",
                    user_id,
                )
                return
            try:
                event_loop.call_soon_threadsafe(
                    self._schedule_location_update_task,
                    user_id,
                )
            except RuntimeError:
                _LOGGER.warning(
                    "[rules] dropped location update for user_id=%s: event loop is closed",
                    user_id,
                )
            return
        self._schedule_location_update_task(user_id)

    async def on_device_state_change(
        self,
        family_id: DeviceFamilyId,
        device_id: str,
        *,
        reading_metric: Ep1ReadingMetric | None = None,
        transition: DeviceBoolTransition | None = None,
    ) -> None:
        """Evaluate ``device_state`` rules watching ``device_id``.

        ``transition`` is the bool change that caused this wake, when there was
        one (not for first-sample seeds or reading wakes); only
        ``devices_any_transitioned_to_state`` conditions read it.
        """
        if self._cache_path is None:
            return
        trimmed = device_id.strip()
        if trimmed == "":
            return
        async with self._process_lock:
            await self._process_device_state_change(
                family_id,
                trimmed,
                reading_metric=reading_metric,
                transition=transition,
            )

    def schedule_device_state_change(
        self,
        family_id: DeviceFamilyId,
        device_id: str,
        *,
        reading_metric: Ep1ReadingMetric | None = None,
        transition: DeviceBoolTransition | None = None,
    ) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            event_loop = self._event_loop
            if event_loop is None:
                _LOGGER.warning(
                    "[rules] dropped device-state update for %s/%s: no event loop registered yet",
                    family_id.value,
                    device_id,
                )
                return
            try:
                event_loop.call_soon_threadsafe(
                    self._schedule_device_state_change_task,
                    family_id,
                    device_id,
                    reading_metric,
                    transition,
                )
            except RuntimeError:
                _LOGGER.warning(
                    "[rules] dropped device-state update for %s/%s: event loop is closed",
                    family_id.value,
                    device_id,
                )
            return
        self._schedule_device_state_change_task(family_id, device_id, reading_metric, transition)

    def start_periodic_tick(self) -> None:
        if self._tick_task is not None:
            return
        self._event_loop = asyncio.get_running_loop()
        self._tick_task = asyncio.create_task(
            self._periodic_loop(),
            name="rule-evaluator-tick",
        )
        if self._deferred_device_actions_task is None:
            self._deferred_device_actions_task = asyncio.create_task(
                self._deferred_device_actions_loop(),
                name="rule-evaluator-deferred-device-actions",
            )
        self._location_monitoring.start_background_loops()

    async def _build_evaluation_context(
        self,
        *,
        now: datetime,
    ) -> RuleEvaluationContext:
        settings = load_settings_location()
        tz = ZoneInfo(settings.timezone)
        effective_now = now.astimezone(tz) if now.tzinfo is not None else now.replace(tzinfo=tz)
        sun = compute_rules_sun_out(settings, now=effective_now)
        cache_path = self._cache_path
        geofences = []
        user_display_names: dict[str, str] = {}
        user_home_wifi_bssid: dict[str, str | None] = {}
        user_home_wifi_ssid: dict[str, str | None] = {}
        user_location_history: dict[str, tuple[UserLocationOut, ...]] = {}
        user_location_reports: dict[str, tuple[UserLocationOut, ...]] = {}
        user_locations: dict[str, UserLocationOut] = {}
        if cache_path is not None:
            geofences = [_geofence_record_to_out(row) for row in list_geofences(cache_path)]
            users = list_users(cache_path)
            user_display_names = {row.user_id: row.display_name for row in users}
            user_home_wifi_bssid = {row.user_id: row.home_wifi_bssid for row in users}
            user_home_wifi_ssid = {row.user_id: row.home_wifi_ssid for row in users}
            stored = list_user_locations(cache_path)
            now_epoch = effective_now.timestamp()
            walkback_max_s = LOCATION_HISTORY_WALKBACK_MAX_S
            # One read covers the longer report window; the walkback history is the recent part of it.
            reports_by_user = list_user_location_history_for_walkback_by_user(
                cache_path,
                list(stored.keys()),
                now_epoch=now_epoch,
                walkback_max_s=max(walkback_max_s, STATIONARY_REPORT_WINDOW_S),
            )
            walkback_since = now_epoch - walkback_max_s
            for uid, location in stored.items():
                user_locations[uid] = UserLocationOut(
                    accuracy_m=location.accuracy_m,
                    battery_level=location.battery_level,
                    connection_type=location.connection_type,
                    fix_source=location.fix_source,
                    fix_at=_location_fix_at_iso(location),
                    lat=location.lat,
                    lon=location.lon,
                    reported_at=_location_reported_at_iso(location),
                    source=location.source,
                    trigger=location.trigger,
                    wifi_bssid=location.wifi_bssid,
                    wifi_ssid=location.wifi_ssid,
                )
                converted = [(row.reported_at, _location_record_out(row)) for row in reports_by_user.get(uid, ())]
                user_location_history[uid] = tuple(
                    out for reported_at, out in converted if reported_at >= walkback_since
                )
                user_location_reports[uid] = tuple(out for _, out in converted)
        roster_user_id_lookup = build_roster_user_id_lookup(list(user_display_names))
        return RuleEvaluationContext(
            geofences=tuple(geofences),
            now=effective_now,
            roster_user_id_lookup=roster_user_id_lookup,
            sun=sun,
            timezone=tz,
            user_display_names=user_display_names,
            user_home_wifi_bssid=user_home_wifi_bssid,
            user_home_wifi_ssid=user_home_wifi_ssid,
            user_locations=user_locations,
            device_bool_since=self.device_bool_since_snapshot(),
            device_bool_value=self.device_bool_value_snapshot(),
            arrival_grace_until=await asyncio.to_thread(self._load_arrival_grace_until),
            device_manual_off_at=await asyncio.to_thread(list_manual_device_off_at, cache_path),
            device_state=self._device_state_getter(),
            geofence_inside_since=self.geofence_inside_since_snapshot(),
            geofence_outside_since=self.geofence_outside_since_snapshot(),
            geofence_presence_episode=self.geofence_presence_episode_snapshot(),
            scheduled_inside_dwell_consumed_episode=dict(
                self._scheduled_inside_dwell_consumed,
            ),
            scheduled_outside_dwell_consumed_episode=dict(
                self._scheduled_outside_dwell_consumed,
            ),
            user_location_history=user_location_history,
            user_location_reports=user_location_reports,
            walkback_max_s=walkback_max_s,
        )

    def _load_arrival_grace_until(self) -> float | None:
        return load_arrival_grace_until(self._cache_path)

    async def _note_late_arrival(
        self,
        ctx: RuleEvaluationContext,
        transitions: dict[str, GeofenceTransition],
        *,
        now: float,
        rules: list[RuleOut] | None = None,
        wifi_home_arrival: bool = False,
    ) -> RuleEvaluationContext:
        """Start (or restart) the presence-sensor grace when someone enters home in the evening window.

        Returns ``ctx`` with the new end of the grace, so the rules judged in this same update already see it.
        """
        cache_path = self._cache_path
        if cache_path is None or not (wifi_home_arrival or any(t.entered for t in transitions.values())):
            return ctx
        try:
            settings = await asyncio.to_thread(load_arrival_grace_settings)
            if not settings.enabled or settings.grace_s <= 0:
                return ctx
            if not wifi_home_arrival and not self._entered_any_home_geofence(transitions):
                return ctx
            if not in_evening_window(ctx, offset_minutes=settings.window_start_offset_minutes):
                return ctx
            arrived_at = await asyncio.to_thread(save_last_arrival_at, cache_path, arrived_at=now)
        except Exception:
            _LOGGER.exception("[arrival-grace] could not record the arrival; rules are judged without a grace")
            return ctx
        grace_until = arrived_at + settings.grace_s
        _LOGGER.info(
            "[arrival-grace] late arrival: EP1 clear rules held for %.0f s (until %s)",
            settings.grace_s,
            format_local_with_utc(grace_until, timezone=ctx.timezone),
        )
        updated = replace(ctx, arrival_grace_until=grace_until)
        self._rearm_grace_held_dwell_rules(updated, rules=rules)
        return updated

    def _home_presence(self, user_id: str, geofences: list[GeofenceRecord]) -> bool | None:
        """Return whether ``user_id`` is inside a home geofence by the tracked state, or ``None`` when unknown.

        ``None`` before the first reconciliation (a restart), so a user already at home is never taken for an
        arrival.
        """
        home_ids = home_geofence_ids(load_settings_location(), geofences)
        keys = [
            (user_id, geofence_id) for geofence_id in home_ids if (user_id, geofence_id) in self._geofence_was_inside
        ]
        if not keys:
            return None
        return any(self._geofence_was_inside[key] for key in keys)

    def _rearm_grace_held_dwell_rules(
        self,
        ctx: RuleEvaluationContext,
        *,
        rules: list[RuleOut] | None = None,
    ) -> None:
        """Forget that an EP1 "clear" rule already fired on this clear streak, so it can fire after the grace.

        The arrival turns lights on that such a rule (a shutdown) turned off earlier in the same streak; without
        this its debounce would keep it from ever turning them off again until the sensor changes.
        """
        if not self._device_dwell_satisfied_evaluated_since:
            return
        try:
            rules_by_id = {rule.id: rule for rule in (rules if rules is not None else list_automation_rules())}
        except Exception:
            _LOGGER.exception("[arrival-grace] could not read the rules to re-arm held dwell rules")
            return
        for rule_key in list(self._device_dwell_satisfied_evaluated_since):
            rule = rules_by_id.get(rule_key[0])
            if rule is not None and arrival_grace_end_for(rule, family_id=rule_key[1], state=rule_key[3], ctx=ctx):
                del self._device_dwell_satisfied_evaluated_since[rule_key]

    def _entered_any_home_geofence(self, transitions: dict[str, GeofenceTransition]) -> bool:
        if self._cache_path is None:
            return False
        entered = {geofence_id for geofence_id, transition in transitions.items() if transition.entered}
        home_ids = home_geofence_ids(load_settings_location(), list_geofences(self._cache_path))
        return not entered.isdisjoint(home_ids)

    def _advance_scheduled_evaluate_time(
        self,
        rule: RuleOut,
        *,
        timezone: ZoneInfo,
    ) -> None:
        runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
        now = datetime.fromtimestamp(self._now_fn(), tz=timezone)
        if uses_astronomical_repeat_schedule(rule):
            settings = load_settings_location()
            runtime.next_evaluate_at = next_astronomical_repeat_evaluate_at(
                rule,
                settings=settings,
                timezone=timezone,
                now=now,
            )
            self._persist_rule_schedule_state(rule.id)
            return
        cron_expr = self._resolve_schedule_cron(rule, timezone=timezone)
        if cron_expr == "":
            return
        runtime.next_evaluate_at = next_scheduled_evaluate_at(
            cron_expr,
            now,
            timezone,
        )
        if uses_astronomical_materialized_schedule(rule):
            self._persist_rule_schedule_state(rule.id)
        elif uses_local_time_window_materialized_schedule(rule):
            self._persist_rule_schedule_state(rule.id)
        elif uses_after_local_time_materialized_schedule(rule):
            self._persist_rule_schedule_state(rule.id)

    def _apply_persisted_geofence_state(self) -> None:
        """Load geofence transition maps from SQLite persistence."""
        cache_path = self._cache_path
        if cache_path is None:
            return
        for record in list_geofence_transition_states(cache_path).values():
            key = (record.user_id, record.geofence_id)
            self._geofence_was_inside[key] = record.was_inside
            if record.outside_since is not None:
                self._set_geofence_outside_since(key, record.outside_since)
            if record.inside_since is not None:
                self._set_geofence_inside_since(key, record.inside_since)

    @staticmethod
    def _wifi_accuracy_limit_m(dwell_accuracy_limit_m: int | None) -> int | None:
        """The accuracy ceiling the Wi-Fi rule uses: the rules' edge limit, else the dwell limit."""
        edge_limit_m = _geofence_edge_accuracy_limit_m(list_automation_rules())
        return edge_limit_m if edge_limit_m is not None else dwell_accuracy_limit_m

    def _wifi_home_geofence_ids_applying(
        self,
        user_id: str,
        location: UserLocationRecord,
        geofences: list[GeofenceRecord],
        *,
        dwell_accuracy_limit_m: int | None,
    ) -> list[str]:
        """Home geofences this reading counts as inside through the Wi-Fi rule.

        The rule is the home SSID, or low accuracy near the geofence. It does not depend on which reconciler moved
        the tracked presence, so an arrival can be told from an accurate GPS return with it.
        """
        if not connection_type_is_wifi(location.connection_type):
            return []
        settings = load_settings_location()
        target_ids = wifi_home_geofence_ids(settings, geofences)
        if not target_ids:
            return []
        wifi_accuracy_limit_m = self._wifi_accuracy_limit_m(dwell_accuracy_limit_m)
        if wifi_accuracy_limit_m is None:
            return []
        home_wifi_ssid, home_wifi_bssid = _home_wifi_for_user(self._cache_path, user_id)
        return [
            geofence.geofence_id
            for geofence in geofences
            if geofence.geofence_id in target_ids
            and wifi_home_presence_applies(
                settings,
                geofence.geofence_id,
                location.connection_type,
                accuracy_m=location.accuracy_m,
                geofences=geofences,
                lat=location.lat,
                lon=location.lon,
                min_accuracy_m=wifi_accuracy_limit_m,
                home_wifi_bssid=home_wifi_bssid,
                home_wifi_ssid=home_wifi_ssid,
                observed_wifi_bssid=location.wifi_bssid,
                observed_wifi_ssid=location.wifi_ssid,
            )
        ]

    def _apply_wifi_home_presence(
        self,
        user_id: str,
        location: UserLocationRecord,
        geofences: list[GeofenceRecord],
        *,
        dwell_accuracy_limit_m: int | None,
        observed_at: float,
    ) -> None:
        """Sync home geofence state from low-accuracy WiFi without enter edges."""
        applying = self._wifi_home_geofence_ids_applying(
            user_id, location, geofences, dwell_accuracy_limit_m=dwell_accuracy_limit_m
        )
        wifi_accuracy_limit_m = self._wifi_accuracy_limit_m(dwell_accuracy_limit_m)
        if wifi_accuracy_limit_m is None:
            return
        for geofence_id in applying:
            key = (user_id, geofence_id)
            _log_wifi_home_presence_overrode_low_accuracy(
                user_id=user_id,
                geofence_id=geofence_id,
                accuracy_m=location.accuracy_m,
                threshold_m=wifi_accuracy_limit_m,
            )
            was_inside = self._geofence_was_inside.get(key, False)
            if not was_inside:
                self._geofence_was_inside[key] = True
                self._drop_geofence_outside_since(key)
                self._bump_geofence_presence_episode(user_id, geofence_id)
                _log_wifi_home_presence_reconciled(
                    user_id=user_id,
                    geofence_id=geofence_id,
                    connection_type=location.connection_type,
                )
            if dwell_accuracy_limit_m is not None and key not in self._geofence_inside_since:
                self._set_geofence_inside_since(key, observed_at)
            self._persist_geofence_transition_state(
                user_id,
                geofence_id,
                last_location_received_at=observed_at,
            )

    def _backfill_geofence_state_for_key(
        self,
        *,
        dwell_accuracy_limit_m: int | None,
        edge_accuracy_limit_m: int | None,
        geofence: GeofenceRecord,
        history_since: float,
        location: UserLocationRecord,
        user_id: str,
    ) -> None:
        """Seed one ``(user_id, geofence_id)`` from history or latest location, then persist."""
        cache_path = self._cache_path
        if cache_path is None:
            return
        geofence_id = geofence.geofence_id
        key = (user_id, geofence_id)
        self._geofence_was_inside.pop(key, None)
        self._drop_geofence_outside_since(key)
        self._drop_geofence_inside_since(key)
        history = list_user_location_history_for_user(
            cache_path,
            user_id,
            since=history_since,
        )
        settings = load_settings_location()
        geofence_list = list_geofences(cache_path)
        home_wifi_ssid, home_wifi_bssid = _home_wifi_for_user(cache_path, user_id)
        seeded = False
        if history:
            was_inside, outside_since, inside_since = _reconstruct_geofence_seed_from_history(
                geofence,
                history,
                dwell_accuracy_limit_m=dwell_accuracy_limit_m,
                edge_accuracy_limit_m=edge_accuracy_limit_m,
                geofences=geofence_list,
                settings=settings,
                user_id=user_id,
                home_wifi_bssid=home_wifi_bssid,
                home_wifi_ssid=home_wifi_ssid,
            )
            if was_inside is not None:
                self._geofence_was_inside[key] = was_inside
                seeded = True
                if not was_inside and outside_since is not None:
                    self._set_geofence_outside_since(key, outside_since)
            if inside_since is not None:
                self._set_geofence_inside_since(key, inside_since)
                seeded = True
        if not seeded:
            edge_inside = history_row_geofence_inside(
                location,
                geofence,
                geofence_list,
                settings=settings,
                min_accuracy_m=edge_accuracy_limit_m,
                home_wifi_bssid=home_wifi_bssid,
                home_wifi_ssid=home_wifi_ssid,
            )
            dwell_inside = history_row_geofence_inside(
                location,
                geofence,
                geofence_list,
                settings=settings,
                min_accuracy_m=dwell_accuracy_limit_m,
                home_wifi_bssid=home_wifi_bssid,
                home_wifi_ssid=home_wifi_ssid,
            )
            if edge_inside is not None:
                self._geofence_was_inside[key] = edge_inside
                seeded = True
            if dwell_inside and dwell_accuracy_limit_m is not None:
                self._set_geofence_inside_since(key, location.reported_at)
                seeded = True
                if wifi_home_presence_applies(
                    settings,
                    geofence_id,
                    location.connection_type,
                    accuracy_m=location.accuracy_m,
                    geofences=geofence_list,
                    lat=location.lat,
                    lon=location.lon,
                    min_accuracy_m=dwell_accuracy_limit_m,
                    home_wifi_bssid=home_wifi_bssid,
                    home_wifi_ssid=home_wifi_ssid,
                    observed_wifi_bssid=location.wifi_bssid,
                    observed_wifi_ssid=location.wifi_ssid,
                ):
                    _log_wifi_home_presence_overrode_low_accuracy(
                        user_id=user_id,
                        geofence_id=geofence_id,
                        accuracy_m=location.accuracy_m,
                        threshold_m=dwell_accuracy_limit_m,
                    )
            elif dwell_inside is False and dwell_accuracy_limit_m is not None:
                self._set_geofence_outside_since(key, location.reported_at)
                seeded = True
            if seeded:
                self._persist_geofence_transition_state(
                    user_id,
                    geofence_id,
                    last_location_received_at=location.reported_at,
                )

    def _bump_geofence_presence_episode(self, user_id: str, geofence_id: str) -> int:
        key = (user_id, geofence_id)
        episode = self._geofence_presence_episode.get(key, 0) + 1
        self._geofence_presence_episode[key] = episode
        return episode

    def _earliest_scheduled_evaluate_at(self, now_epoch: float) -> float | None:
        settings = load_settings_location()
        timezone = ZoneInfo(settings.timezone)
        now = datetime.fromtimestamp(now_epoch, tz=timezone)
        earliest: float | None = None
        for rule in list_automation_rules():
            if not rule.enabled or not _rule_uses_scheduled_evaluation_tick(rule):
                continue
            cron_expr = self._resolve_schedule_cron(rule, timezone=timezone)
            if cron_expr == "":
                continue
            runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
            next_at = self._ensure_runtime_next_evaluate_at(
                rule,
                runtime,
                cron_expr=cron_expr,
                now=now,
                settings=settings,
                timezone=timezone,
            )
            if next_at is None:
                continue
            if earliest is None or next_at < earliest:
                earliest = next_at
        return earliest

    def _ensure_runtime_next_evaluate_at(
        self,
        rule: RuleOut,
        runtime: _RuleRuntimeState,
        *,
        cron_expr: str,
        now: datetime,
        settings: SettingsLocationOut,
        timezone: ZoneInfo,
    ) -> float | None:
        if runtime.next_evaluate_at is not None:
            return runtime.next_evaluate_at
        runtime.next_evaluate_at = self._peek_runtime_next_evaluate_at(
            rule,
            runtime,
            cron_expr=cron_expr,
            now=now,
            settings=settings,
            timezone=timezone,
        )
        return runtime.next_evaluate_at

    def _peek_earliest_scheduled_evaluate_at(self, now_epoch: float) -> float | None:
        """Read-only earliest due time for sleep scheduling (no ``_rule_state`` writes)."""
        settings = load_settings_location()
        timezone = ZoneInfo(settings.timezone)
        now = datetime.fromtimestamp(now_epoch, tz=timezone)
        earliest: float | None = None
        for rule in list_automation_rules():
            if not rule.enabled or not _rule_uses_scheduled_evaluation_tick(rule):
                continue
            cron_expr = self._resolve_schedule_cron(rule, timezone=timezone)
            if cron_expr == "":
                continue
            runtime = self._rule_state.get(rule.id)
            next_at = self._peek_runtime_next_evaluate_at(
                rule,
                runtime,
                cron_expr=cron_expr,
                now=now,
                settings=settings,
                timezone=timezone,
            )
            if next_at is None:
                continue
            if earliest is None or next_at < earliest:
                earliest = next_at
        return earliest

    def _peek_runtime_next_evaluate_at(
        self,
        rule: RuleOut,
        runtime: _RuleRuntimeState | None,
        *,
        cron_expr: str,
        now: datetime,
        settings: SettingsLocationOut,
        timezone: ZoneInfo,
    ) -> float | None:
        if runtime is not None and runtime.next_evaluate_at is not None:
            return runtime.next_evaluate_at
        if uses_astronomical_repeat_schedule(rule):
            try:
                return next_astronomical_repeat_evaluate_at(
                    rule,
                    settings=settings,
                    timezone=timezone,
                    now=now,
                    due_if_inside_window=True,
                )
            except ValueError:
                return None
        return next_scheduled_evaluate_at(
            cron_expr,
            now,
            timezone,
            due_if_matching=True,
        )

    def _periodic_wake_delay_s(self, now: float) -> float:
        wake_at = now + _RULE_EVALUATOR_MAX_IDLE_S
        earliest = self._peek_earliest_scheduled_evaluate_at(now)
        if earliest is not None:
            if earliest <= now:
                # Due now; wake promptly so the locked tick can evaluate and advance.
                return _RULE_EVALUATOR_MIN_SLEEP_S
            if earliest < wake_at:
                wake_at = earliest
        return max(_RULE_EVALUATOR_MIN_SLEEP_S, wake_at - now)

    async def _evaluate_scheduled_rules(self) -> None:
        cache_path = self._cache_path
        if cache_path is None:
            return
        settings = load_settings_location()
        timezone = ZoneInfo(settings.timezone)
        now_epoch = self._now_fn()
        now = datetime.fromtimestamp(now_epoch, tz=timezone)
        ctx = await self._build_evaluation_context(now=now)
        for rule in list_automation_rules():
            if not rule.enabled or not _rule_uses_scheduled_evaluation_tick(rule):
                continue
            cron_expr = self._resolve_schedule_cron(rule, timezone=timezone)
            if cron_expr == "":
                continue
            runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
            self._ensure_runtime_next_evaluate_at(
                rule,
                runtime,
                cron_expr=cron_expr,
                now=now,
                settings=settings,
                timezone=timezone,
            )
            if runtime.next_evaluate_at is None or runtime.next_evaluate_at > now_epoch:
                continue
            eligibility_wake = (
                uses_astronomical_eligibility_wake(rule)
                or uses_local_time_window_eligibility_wake(rule)
                or uses_after_local_time_eligibility_wake(rule)
            )
            fire_source: RuleFireSource = "eligibility" if eligibility_wake else "scheduled"
            log_user_ids = _scheduled_rule_user_ids_for_log(rule, ctx)
            evaluation_ctx = replace(
                ctx,
                triggered_by=(RuleEvaluationCause.ELIGIBILITY if eligibility_wake else RuleEvaluationCause.SCHEDULED),
            )
            evaluation = evaluate_rule(rule, evaluation_ctx)
            _LOGGER.info(
                "[rules] %s evaluate rule_id=%s met=%s",
                fire_source,
                rule.id,
                evaluation.all_met,
            )
            if evaluation.all_met:
                if self._skip_if_daily_cap(
                    log_user_ids=log_user_ids,
                    now_epoch=now_epoch,
                    rule=rule,
                    runtime=runtime,
                    timezone=timezone,
                ):
                    pass
                elif dwell_episode_blocks_fire(rule, ctx):
                    _log_rule_skipped(
                        rule.id,
                        log_user_ids,
                        reason="dwell_episode_consumed",
                        detail="dwell already fired this away/inside episode",
                    )
                    self._record_rule_skipped(
                        rule.id,
                        detail="dwell already fired this away/inside episode",
                        reason="dwell_episode_consumed",
                    )
                elif self._cooldown_elapsed(rule, runtime):
                    await self._execute_rule(
                        rule,
                        evaluation=evaluation,
                        fire_source=fire_source,
                        log_user_ids=log_user_ids,
                        noticed_at=now_epoch,
                        transitions={},
                    )
                else:
                    remaining_s = rule.cooldown_s - (now_epoch - (runtime.last_fired_at or 0.0))
                    cooldown_detail = f"remaining_s={max(0.0, remaining_s):.0f}"
                    _log_rule_skipped(
                        rule.id,
                        log_user_ids,
                        reason="cooldown",
                        detail=cooldown_detail,
                    )
                    self._record_rule_skipped(rule.id, detail=cooldown_detail, reason="cooldown")
            else:
                await self._skip_rule_conditions_not_met(
                    rule,
                    ctx=evaluation_ctx,
                    evaluation=evaluation,
                    fire_source=fire_source,
                    log_user_ids=log_user_ids,
                )
            self._advance_scheduled_evaluate_time(
                rule,
                timezone=timezone,
            )

    async def _attempt_deferred_accuracy_edge_fires(
        self,
        *,
        rules: list[RuleOut],
        user_id: str,
        location: UserLocationRecord,
        inside_ids: set[str],
        ctx: RuleEvaluationContext,
        now: float,
    ) -> set[str]:
        fired_rule_ids: set[str] = set()
        if not self._deferred_accuracy_edges:
            return fired_rule_ids
        # A deferred edge belongs to its owner, but the fix that resolves it
        # usually comes from the other user in a condition (e.g. the peer in a
        # users_together pair), so an update from any user the rule references
        # re-attempts the owner's edges.
        rules_by_id = {rule.id: rule for rule in rules}
        locations = list_user_locations(self._cache_path) if self._cache_path is not None else {}
        geofences = list_geofences(self._cache_path) if self._cache_path is not None else []
        keys_for_user = [
            key
            for key, deferred in self._deferred_accuracy_edges.items()
            if key[1] == user_id
            or (
                (deferred_rule := rules_by_id.get(deferred.rule_id)) is not None
                and user_id in collect_rule_user_ids(deferred_rule)
            )
        ]
        for key in keys_for_user:
            deferred = self._deferred_accuracy_edges.get(key)
            if deferred is None:
                continue
            if now > deferred.expires_at:
                self._deferred_accuracy_edges.pop(key, None)
                _log_deferred_edge_expired(
                    rule_id=deferred.rule_id,
                    user_id=deferred.user_id,
                    geofence_id=deferred.geofence_id,
                    event=deferred.event,
                    reason=deferred.reason,
                    since_report_s=now - deferred.observed_at,
                )
                self._record_rule_skipped(
                    deferred.rule_id,
                    detail=f"deferred {deferred.event} at {deferred.geofence_id} expired",
                    reason="deferred_edge_expired",
                )
                continue
            rule = rules_by_id.get(deferred.rule_id)
            if rule is None or not rule.enabled or RuleTrigger.EDGE_TRUE not in rule.triggers:
                self._deferred_accuracy_edges.pop(key, None)
                continue
            owner_id = deferred.user_id
            owner_location = location if owner_id == user_id else locations.get(owner_id)
            if owner_location is None:
                continue
            if not _accuracy_passes(rule, owner_location):
                continue
            owner_inside_ids = (
                inside_ids if owner_id == user_id else set(geofence_ids_containing_location(owner_location, geofences))
            )
            if not _deferred_state_matches(
                deferred.event,
                deferred.geofence_id,
                owner_inside_ids,
            ):
                self._deferred_accuracy_edges.pop(key, None)
                _log_deferred_edge_cancelled(
                    rule_id=deferred.rule_id,
                    user_id=owner_id,
                    geofence_id=deferred.geofence_id,
                    event=deferred.event,
                )
                continue
            evaluation = evaluate_rule(rule, ctx)
            if not evaluation.all_met:
                skip_reason, skip_detail = await self._skip_rule_conditions_not_met(
                    rule,
                    ctx=ctx,
                    evaluation=evaluation,
                    fire_source="deferred",
                    log_user_ids=owner_id,
                    record_evaluation=False,
                )
                if _togetherness_known_unmet(rule, ctx):
                    # The togetherness verdict is clearly opposite the
                    # condition (e.g. they arrived together when this rule
                    # wants a solo arrival): the arrival is settled, so the
                    # edge must not survive to fire on a later separation —
                    # whichever reason deferred it. An in-between confidence
                    # keeps waiting. The interim skip becomes the outcome of
                    # record.
                    self._record_rule_skipped(rule.id, detail=skip_detail, reason=skip_reason)
                    self._deferred_accuracy_edges.pop(key, None)
                    _log_deferred_edge_cancelled(
                        rule_id=deferred.rule_id,
                        user_id=owner_id,
                        geofence_id=deferred.geofence_id,
                        event=deferred.event,
                    )
                else:
                    # Still waiting on peer data: nudge any peer whose missing
                    # fix leaves the verdict unknown, whatever deferred this
                    # edge — unless another steady condition also blocks the
                    # rule, in which case a fresh fix cannot make it fire.
                    if not _has_non_togetherness_steady_blocker(evaluation):
                        self._request_unknown_together_peers(
                            rule,
                            ctx,
                            owner_id,
                            geofence_id=deferred.geofence_id,
                            now=now,
                        )
                    # The edge is still pending, so the deferred outcome — not
                    # the interim skip — is the state of record until it fires
                    # or expires.
                    self._record_rule_evaluation(
                        rule.id,
                        outcome=RuleEvaluationOutcome.DEFERRED,
                        skip_detail=f"deferred {deferred.event} at {deferred.geofence_id}",
                        skip_reason=deferred.reason,
                    )
                continue
            runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
            if self._skip_if_daily_cap(
                log_user_ids=owner_id,
                now_epoch=now,
                rule=rule,
                runtime=runtime,
                timezone=ctx.timezone,
            ):
                continue
            if not self._cooldown_elapsed(rule, runtime):
                remaining_s = rule.cooldown_s - (now - (runtime.last_fired_at or 0.0))
                cooldown_detail = f"remaining_s={max(0.0, remaining_s):.0f}"
                _log_rule_skipped(
                    rule.id,
                    owner_id,
                    reason="cooldown",
                    detail=cooldown_detail,
                )
                self._record_rule_skipped(rule.id, detail=cooldown_detail, reason="cooldown")
                continue
            self._deferred_accuracy_edges.pop(key, None)
            transitions = {
                deferred.geofence_id: GeofenceTransition(
                    entered=deferred.event == "entered",
                    left=deferred.event == "left",
                ),
            }
            if self._skip_for_vacation_mode(
                rule,
                log_user_ids=owner_id,
                edge_user_id=owner_id,
                transitions=transitions,
            ):
                # Held, so not fired: the rule can still be judged for another edge of this update.
                continue
            noticed_at = deferred.observed_at
            eligible_since = rule_eligible_since(rule, ctx)
            if eligible_since is not None:
                noticed_at = max(noticed_at, eligible_since)
            await self._execute_rule(
                rule,
                edge_user_id=owner_id,
                evaluation=evaluation,
                fire_source="deferred",
                log_user_ids=owner_id,
                noticed_at=noticed_at,
                transitions=transitions,
                vacation_checked=True,
            )
            fired_rule_ids.add(rule.id)
        return fired_rule_ids

    def _cancel_deferred_device_actions_for_rule(self, rule_id: str) -> None:
        had_entries = any(entry.rule_id == rule_id for entry in self._deferred_device_actions)
        self._deferred_device_actions = [entry for entry in self._deferred_device_actions if entry.rule_id != rule_id]
        if self._cache_path is not None:
            if had_entries:
                delete_deferred_device_actions_for_rule(self._cache_path, rule_id)
            mark_pending_fire_notifications_cancelled_for_rule(self._cache_path, rule_id)
            # Wake the deferred loop so cancelled pending emails flush even when
            # no delayed actions remain to schedule the next due wake.
            self._deferred_device_actions_wake.set()

    def _clear_deferred_accuracy_edges_for_geofence(
        self,
        user_id: str,
        geofence_id: str,
        *,
        event: DeferredGeofenceEvent,
    ) -> None:
        keys = [
            key
            for key in self._deferred_accuracy_edges
            if key[1] == user_id and key[2] == geofence_id and key[3] == event
        ]
        for key in keys:
            self._deferred_accuracy_edges.pop(key, None)

    def _clear_deferred_accuracy_edges_for_rule(
        self,
        rule_id: str,
        user_id: str,
    ) -> None:
        keys = [key for key in self._deferred_accuracy_edges if key[0] == rule_id and key[1] == user_id]
        for key in keys:
            self._deferred_accuracy_edges.pop(key, None)

    def _cooldown_elapsed(self, rule: RuleOut, state: _RuleRuntimeState) -> bool:
        if state.last_fired_at is None:
            return True
        return self._now_fn() - state.last_fired_at >= rule.cooldown_s

    def _defer_edge_for_unknown_togetherness(
        self,
        *,
        ctx: RuleEvaluationContext,
        evaluation: RuleEvaluationResult,
        expired_keys: set[tuple[str, str, str, str]],
        location: UserLocationRecord,
        now: float,
        rule: RuleOut,
        transitions: dict[str, GeofenceTransition],
        user_id: str,
    ) -> None:
        """Defer an edge whose only blocker is unknown togetherness, and ask peers for denser fixes.

        Covers a stale or missing peer fix and too-little last-minute coverage
        (both phones still fresh, but a brief reporting gap left the tracks too
        thin to compare). Only a top-level ``users_together`` row may be the
        unmet condition: when anything else also fails (the door is already
        open, a time window is closed), denser peer fixes cannot make the rule
        fire, so there is nothing to wait for and no reason to wake the peer's
        phone. The edge is re-evaluated when either user reports (see
        :meth:`_attempt_deferred_accuracy_edge_fires`); it fires only if every
        condition is met before the grace expires.
        """
        if _has_non_togetherness_steady_blocker(evaluation):
            return
        grace_s = _accuracy_edge_grace_s(rule)
        if grace_s is None:
            return
        if _togetherness_known_unmet(rule, ctx):
            # Another pair's verdict is already known and failing: this
            # arrival is settled even though a different peer is stale, so
            # there is nothing to defer and no peer to wake.
            return
        peer_ids = _unknown_together_peer_ids(rule, ctx, user_id)
        if not peer_ids:
            return
        intents = _dedupe_geofence_intents(_collect_geofence_edge_intents(rule.conditions.all, user_id, transitions))
        if not intents:
            return
        self._register_deferred_accuracy_edges(
            expired_keys=expired_keys,
            rule=rule,
            user_id=user_id,
            intents=intents,
            grace_s=grace_s,
            now=now,
            location=location,
            reason="togetherness_unknown",
        )
        self._request_unknown_together_peers(rule, ctx, user_id, geofence_id=intents[0][0], now=now)

    async def _deferred_device_actions_loop(self) -> None:
        while not self._stop.is_set():
            timeout: float | None = None
            async with self._process_lock:
                self._prune_stale_deferred_device_actions()
                await self._flush_ready_pending_fire_notifications()
                # The flush awaits mail delivery; re-check the rules so one that
                # turned dry run (or was disabled) meanwhile does not act.
                self._prune_stale_deferred_device_actions()
                now = self._now_fn()
                due = [entry for entry in self._deferred_device_actions if entry.due_at <= now]
                remaining = [entry for entry in self._deferred_device_actions if entry.due_at > now]
                device_state = self._device_state_getter()
                if due and device_state is None:
                    # Discovery has not finished yet (e.g. shortly after a
                    # restart mid-delay). Keep due actions queued and retry soon
                    # so persisted follow-ups still run once discovery completes.
                    _LOGGER.warning(
                        "[rules] %d delayed device action(s) waiting for device discovery to finish",
                        len(due),
                    )
                    self._deferred_device_actions = due + remaining
                    timeout = _DEFERRED_DEVICE_ACTION_DISCOVERY_RETRY_S
                else:
                    self._deferred_device_actions = remaining
                    dispatched_row_ids: list[int] = []
                    skipped_by_fire: dict[tuple[str, float], list[RuleDeviceActionOutcome]] = {}
                    for entry in due:
                        # Reached only when device discovery is ready: the
                        # ``due and device_state is None`` guard above keeps due
                        # actions queued while ``device_state`` is None.
                        assert device_state is not None
                        if entry.row_id is not None:
                            dispatched_row_ids.append(entry.row_id)
                        delay_s = entry.action.delay_s
                        if delay_s is None:
                            delay_s = int(max(0.0, entry.due_at - entry.fire_at))
                        dispatch_result = await dispatch_rule_device_actions(
                            device_state,
                            [entry.action],
                        )
                        if visitor_skip_status_detail(dispatch_result.action_outcomes) is not None:
                            skipped_by_fire.setdefault((entry.rule_id, entry.fire_at), []).extend(
                                dispatch_result.action_outcomes
                            )
                        if self._cache_path is not None and dispatch_result.action_outcomes:
                            try:
                                append_pending_fire_notification_outcomes(
                                    self._cache_path,
                                    fire_at=entry.fire_at,
                                    outcomes=dispatch_result.action_outcomes,
                                    rule_id=entry.rule_id,
                                )
                            except Exception:
                                _LOGGER.exception(
                                    "[rules] failed to append pending fire notification outcomes rule_id=%s fire_at=%s",
                                    entry.rule_id,
                                    format_local_with_utc(entry.fire_at),
                                )
                        if dispatch_result.errors:
                            _LOGGER.warning(
                                "[rules] delayed device action failed rule_id=%s fire_at=%s "
                                "delay_s=%s family_id=%s device_id=%s action=%s errors=%s",
                                entry.rule_id,
                                format_local_with_utc(entry.fire_at),
                                delay_s,
                                entry.action.family_id.value,
                                entry.action.device_id,
                                entry.action.action.value,
                                "; ".join(dispatch_result.errors),
                            )
                        elif visitor_skip_status_detail(dispatch_result.action_outcomes) is not None:
                            _LOGGER.info(
                                "[rules] delayed device action skipped rule_id=%s fire_at=%s "
                                "delay_s=%s family_id=%s device_id=%s action=%s reason=%s",
                                entry.rule_id,
                                format_local_with_utc(entry.fire_at),
                                delay_s,
                                entry.action.family_id.value,
                                entry.action.device_id,
                                entry.action.action.value,
                                RuleActionSkipReason.VISITOR_MODE,
                            )
                        else:
                            _LOGGER.info(
                                "[rules] delayed device action dispatched rule_id=%s fire_at=%s "
                                "delay_s=%s family_id=%s device_id=%s action=%s",
                                entry.rule_id,
                                format_local_with_utc(entry.fire_at),
                                delay_s,
                                entry.action.family_id.value,
                                entry.action.device_id,
                                entry.action.action.value,
                            )
                    for (rule_id, fire_at), outcomes in skipped_by_fire.items():
                        self._record_deferred_visitor_skip(rule_id, fire_at, outcomes)
                    self._delete_persisted_deferred_device_actions(dispatched_row_ids)
                    if due:
                        await self._flush_ready_pending_fire_notifications()
                if timeout is None and self._deferred_device_actions:
                    next_due = min(entry.due_at for entry in self._deferred_device_actions)
                    timeout = max(0.0, next_due - self._now_fn())

            self._deferred_device_actions_wake.clear()
            wake_task = asyncio.create_task(self._deferred_device_actions_wake.wait())
            stop_task = asyncio.create_task(self._stop.wait())
            try:
                done, pending = await asyncio.wait(
                    {wake_task, stop_task},
                    timeout=timeout,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in pending:
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
                for task in done:
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
            except asyncio.CancelledError:
                wake_task.cancel()
                stop_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await wake_task
                with contextlib.suppress(asyncio.CancelledError):
                    await stop_task
                raise

    def _delete_persisted_deferred_device_actions(self, row_ids: list[int]) -> None:
        if not row_ids or self._cache_path is None:
            return
        delete_deferred_device_actions(self._cache_path, row_ids)

    def _enqueue_deferred_device_actions(
        self,
        rule_id: str,
        fire_at: float,
        delayed: list[RuleDeviceActionOut],
    ) -> bool:
        enqueued_any = False
        for action in delayed:
            delay_s = action.delay_s
            if delay_s is None or delay_s <= 0:
                continue
            capped_delay_s = min(delay_s, _MAX_DEVICE_ACTION_DELAY_S)
            due_at = fire_at + float(capped_delay_s)
            row_id: int | None = None
            if self._cache_path is not None:
                row_id = insert_deferred_device_action(
                    self._cache_path,
                    action=action,
                    due_at=due_at,
                    fire_at=fire_at,
                    rule_id=rule_id,
                )
            self._deferred_device_actions.append(
                _DeferredDeviceAction(
                    action=action,
                    due_at=due_at,
                    fire_at=fire_at,
                    rule_id=rule_id,
                    row_id=row_id,
                )
            )
            enqueued_any = True
        if enqueued_any:
            self._deferred_device_actions_wake.set()
        return enqueued_any

    async def _execute_rule(
        self,
        rule: RuleOut,
        *,
        device_state_changed_at: float | None = None,
        edge_user_id: str | None = None,
        evaluation: RuleEvaluationResult,
        fire_source: RuleFireSource = "immediate",
        log_user_ids: str,
        noticed_at: float | None = None,
        transitions: dict[str, GeofenceTransition],
        trigger_device_display: str | None = None,
        vacation_checked: bool = False,
    ) -> None:
        if not vacation_checked and self._skip_for_vacation_mode(
            rule,
            log_user_ids=log_user_ids,
            edge_user_id=edge_user_id,
            transitions=transitions,
        ):
            return
        runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
        started = time.monotonic()
        errors: list[str] = []
        probable_successes: list[str] = []
        email_outcome: RuleNotificationEmailOutcome | None = None
        email_error: str | None = None
        immediate, delayed = partition_device_actions_by_delay(rule.device_actions)
        device_state = self._device_state_getter()
        would_do_lines: tuple[str, ...] = ()
        if rule.dry_run:
            would_do_lines = _dry_run_action_lines(rule, device_state)
            immediate, delayed = [], []
        performed_side_effect = not rule.device_actions and not rule.notify_on_fire
        dispatch_result = RuleDeviceDispatchResult.empty()
        deferred_enqueued = False
        fire_at = self._now_fn()
        noticed_epoch = fire_at if noticed_at is None else noticed_at
        sun_timing_notes = _sun_timing_notes_for_rule(rule, at_epoch=fire_at)
        sun_timing_lines = tuple(note.sentence for note in sun_timing_notes)
        if device_state is None:
            if immediate or delayed:
                errors.append("Device discovery still in progress; actions skipped")
        else:
            if immediate:
                dispatch_result = await dispatch_rule_device_actions(
                    device_state,
                    immediate,
                )
                errors.extend(dispatch_result.errors)
                probable_successes = list(dispatch_result.probable_successes)
                if not dispatch_result.errors or visitor_skip_status_detail(dispatch_result.action_outcomes):
                    performed_side_effect = True
            if delayed:
                deferred_enqueued = self._enqueue_deferred_device_actions(rule.id, fire_at, delayed)
                if deferred_enqueued:
                    performed_side_effect = True
        if rule.notify_on_fire and self._cache_path is not None:
            try:
                ctx = await self._build_evaluation_context(
                    now=datetime.fromtimestamp(self._now_fn(), tz=UTC),
                )
                detail_lines = [
                    line
                    for line in (
                        _notification_detail_from_evaluation(rule, ctx),
                        *_togetherness_detail_lines(evaluation),
                    )
                    if line
                ]
                notification_detail = "\n".join(detail_lines) or None
                if deferred_enqueued:
                    insert_pending_fire_notification(
                        self._cache_path,
                        device_state_changed_at=device_state_changed_at,
                        fire_at=fire_at,
                        fire_source=fire_source,
                        noticed_at=noticed_epoch,
                        notification_detail=notification_detail,
                        outcomes=dispatch_result.action_outcomes,
                        rule_id=rule.id,
                        trigger_device_display=trigger_device_display,
                    )
                    performed_side_effect = True
                else:
                    email_outcome = await asyncio.to_thread(
                        send_rule_notification_email,
                        self._cache_path,
                        device_action_outcomes=dispatch_result.action_outcomes,
                        device_state_changed_at=device_state_changed_at,
                        dry_run=rule.dry_run,
                        fire_at=fire_at,
                        fire_source=fire_source,
                        noticed_at=noticed_epoch,
                        notification_detail=notification_detail,
                        rule=rule,
                        sun_timing_lines=sun_timing_lines,
                        trigger_device_display=trigger_device_display,
                        would_do_lines=would_do_lines,
                    )
                    performed_side_effect = True
            except RuleActionDispatchError as exc:
                email_error = str(exc)
                errors.append(email_error)
        if not performed_side_effect:
            runtime.last_error = "; ".join(errors) if errors else None
            if runtime.last_error is not None:
                _LOGGER.warning(
                    "[rules] rule_id=%s edge matched but no side effect completed: %s",
                    rule.id,
                    runtime.last_error,
                )
            self._persist_rule_state(rule.id)
            return
        runtime.last_error = "; ".join(errors) if errors else None
        if errors:
            _LOGGER.warning(
                "[rules] rule_id=%s matched with partial side-effect failures: %s",
                rule.id,
                runtime.last_error,
            )
        runtime.last_fired_at = fire_at
        runtime.last_evaluated_at = fire_at
        runtime.last_outcome = RuleEvaluationOutcome.FIRED.value
        # A fire can still carry skipped device actions (visitor mode keeps selected devices on): the outcome
        # stays "fired" so cooldowns and dwell episodes are consumed once, and the skip is shown beside it.
        runtime.visitor_skip_fire_at = fire_at
        runtime.visitor_skip_outcomes = list(dispatch_result.action_outcomes)
        runtime.visitor_skip_restored_actions = None
        visitor_skip_detail = visitor_skip_status_detail(runtime.visitor_skip_outcomes)
        runtime.last_skip_detail = (
            visitor_skip_detail[:_LAST_SKIP_DETAIL_MAX_CHARS] if visitor_skip_detail is not None else None
        )
        runtime.last_skip_reason = RuleActionSkipReason.VISITOR_MODE.value if visitor_skip_detail is not None else None
        if fire_source in ("device_state", "dwell_satisfied", "eligibility", "scheduled") and _rule_has_dwell_condition(
            rule
        ):
            consume_scheduled_dwell_episodes_for_fire(
                rule,
                await self._build_evaluation_context(
                    now=datetime.fromtimestamp(self._now_fn(), tz=UTC),
                ),
                consumed_inside=self._scheduled_inside_dwell_consumed,
                consumed_outside=self._scheduled_outside_dwell_consumed,
            )
        self._persist_rule_state(rule.id)
        deferred_user_id = edge_user_id or log_user_ids.partition(",")[0]
        self._clear_deferred_accuracy_edges_for_rule(rule.id, deferred_user_id)
        duration_ms = (time.monotonic() - started) * 1000.0
        timing_for_log = format_rule_fire_timing_for_log(
            device_state_changed_at=device_state_changed_at,
            fire_at=fire_at,
            fire_source=fire_source,
            noticed_at=noticed_epoch,
            trigger_device_display=trigger_device_display,
        )
        timing_suffix = f" timing={timing_for_log!r}" if timing_for_log is not None else ""
        if sun_timing_notes:
            timing_suffix += f" sun={'; '.join(note.compact for note in sun_timing_notes)!r}"
        if rule.dry_run:
            timing_suffix += " dry_run=True"
        _LOGGER.info(
            "[rules] fired rule_id=%s user_ids=%s source=%s transitions=%s conditions=%s "
            "actions=%d email=%s duration_ms=%.0f%s%s%s",
            rule.id,
            log_user_ids,
            fire_source,
            _format_geofence_transitions_for_log(transitions),
            _format_rule_conditions_for_log(
                rule,
                evaluation,
                fire_source=fire_source,
            ),
            len(rule.device_actions),
            _format_rule_email_outcome_for_log(
                rule,
                cache_path=self._cache_path,
                email_deferred=deferred_enqueued and email_outcome is None and email_error is None,
                email_error=email_error,
                email_outcome=email_outcome,
            ),
            duration_ms,
            timing_suffix,
            f" errors={runtime.last_error!r}" if runtime.last_error else "",
            f" probable={'; '.join(probable_successes)!r}" if probable_successes else "",
        )

    def _expire_deferred_accuracy_edges(
        self,
        user_id: str,
        now: float,
    ) -> set[tuple[str, str, str, str]]:
        keys_to_expire = [
            key
            for key, deferred in self._deferred_accuracy_edges.items()
            if key[1] == user_id and now > deferred.expires_at
        ]
        expired_keys: set[tuple[str, str, str, str]] = set()
        for key in keys_to_expire:
            deferred = self._deferred_accuracy_edges.pop(key)
            expired_keys.add(key)
            _log_deferred_edge_expired(
                rule_id=deferred.rule_id,
                user_id=deferred.user_id,
                geofence_id=deferred.geofence_id,
                event=deferred.event,
                reason=deferred.reason,
                since_report_s=now - deferred.observed_at,
            )
            self._record_rule_skipped(
                deferred.rule_id,
                detail=f"deferred {deferred.event} at {deferred.geofence_id} expired",
                reason="deferred_edge_expired",
            )
        return expired_keys

    async def _flush_ready_pending_fire_notifications(self) -> None:
        """Send pending notify_on_fire emails whose delayed actions are finished."""
        cache_path = self._cache_path
        if cache_path is None:
            return
        try:
            pending_rows = list_pending_fire_notifications(cache_path)
        except Exception:
            _LOGGER.exception("[rules] failed to list pending fire notifications")
            return
        if not pending_rows:
            return
        try:
            rules_by_id = {rule.id: rule for rule in list_automation_rules()}
        except Exception:
            _LOGGER.exception("[rules] failed to load rules while flushing pending fire notifications")
            return
        for pending in pending_rows:
            if self._has_remaining_deferred_for_fire(pending.rule_id, pending.fire_at):
                continue
            rule = rules_by_id.get(pending.rule_id)
            if rule is None or not rule.notify_on_fire:
                delete_pending_fire_notification(
                    cache_path,
                    fire_at=pending.fire_at,
                    rule_id=pending.rule_id,
                )
                if rule is None:
                    _LOGGER.warning(
                        "[rules] dropping pending fire notification for missing rule_id=%s fire_at=%s",
                        pending.rule_id,
                        format_local_with_utc(pending.fire_at),
                    )
                continue
            # Claim the row before SMTP so a crash after a successful send cannot
            # re-deliver the same pending notification on the next process start.
            delete_pending_fire_notification(
                cache_path,
                fire_at=pending.fire_at,
                rule_id=pending.rule_id,
            )
            try:
                await asyncio.to_thread(
                    send_rule_notification_email,
                    cache_path,
                    cancelled_remaining=pending.cancelled_remaining,
                    device_action_outcomes=pending.outcomes,
                    device_state_changed_at=pending.device_state_changed_at,
                    fire_at=pending.fire_at,
                    fire_source=pending.fire_source,
                    noticed_at=pending.noticed_at,
                    notification_detail=pending.notification_detail,
                    rule=rule,
                    sequence_completed=True,
                    sun_timing_lines=tuple(
                        note.sentence for note in _sun_timing_notes_for_rule(rule, at_epoch=pending.fire_at)
                    ),
                    trigger_device_display=pending.trigger_device_display,
                )
            except RuleActionDispatchError as exc:
                _LOGGER.error(
                    "[rules] pending fire notification failed rule_id=%s fire_at=%s: %s",
                    pending.rule_id,
                    format_local_with_utc(pending.fire_at),
                    exc,
                )
                insert_pending_fire_notification(
                    cache_path,
                    cancelled_remaining=pending.cancelled_remaining,
                    device_state_changed_at=pending.device_state_changed_at,
                    fire_at=pending.fire_at,
                    fire_source=pending.fire_source,
                    noticed_at=pending.noticed_at,
                    notification_detail=pending.notification_detail,
                    outcomes=pending.outcomes,
                    rule_id=pending.rule_id,
                    trigger_device_display=pending.trigger_device_display,
                )
                continue
            _LOGGER.info(
                "[rules] pending fire notification sent rule_id=%s fire_at=%s outcomes=%d cancelled=%s",
                pending.rule_id,
                format_local_with_utc(pending.fire_at),
                len(pending.outcomes),
                pending.cancelled_remaining,
            )

    def _has_remaining_deferred_for_fire(self, rule_id: str, fire_at: float) -> bool:
        return any(entry.rule_id == rule_id and entry.fire_at == fire_at for entry in self._deferred_device_actions)

    def _load_persisted_rule_state(self) -> None:
        cache_path = self._cache_path
        if cache_path is None:
            return
        for record in list_rule_fire_states(cache_path).values():
            self._rule_state[record.rule_id] = _RuleRuntimeState(
                effective_schedule_cron=record.effective_schedule_cron,
                last_error=record.last_error,
                last_evaluated_at=record.last_evaluated_at,
                last_fired_at=record.last_fired_at,
                last_outcome=record.last_outcome,
                last_skip_detail=record.last_skip_detail,
                last_skip_reason=record.last_skip_reason,
                next_evaluate_at=record.next_evaluate_at,
                schedule_materialized_for=parse_schedule_materialized_for(
                    record.schedule_materialized_for,
                ),
            )

    async def _maybe_send_stale_display_name_digest(self) -> None:
        """Email operators when rule display_name snapshots drift (at most once/day)."""
        cache_path = self._cache_path
        if cache_path is None:
            return
        try:
            await asyncio.to_thread(
                maybe_send_stale_display_name_digest,
                cache_path=cache_path,
                device_state=self._device_state_getter(),
                now_epoch=self._now_fn(),
            )
        except Exception:
            _LOGGER.exception("[rules] stale display-name digest tick failed")

    async def _periodic_loop(self) -> None:
        while not self._stop.is_set():
            async with self._process_lock:
                delay = self._periodic_wake_delay_s(self._now_fn())
            try:
                await asyncio.wait_for(
                    self._stop.wait(),
                    timeout=delay,
                )
                break
            except TimeoutError:
                pass
            await self._run_periodic_pass()

    async def _run_periodic_pass(self) -> None:
        """Run one periodic pass: advance the vacation latch, then judge scheduled and dwell rules."""
        self._last_run_at = self._now_fn()
        self._next_sun_check_at = self._last_run_at + _RULE_EVALUATOR_MAX_IDLE_S
        try:
            async with self._process_lock:
                self._prune_stale_deferred_device_actions()
                await self._flush_ready_pending_fire_notifications()
                self._refresh_astronomical_schedules_for_new_day()
                self._refresh_local_time_window_schedules_for_new_day()
                self._refresh_after_local_time_schedules_for_new_day()
                timezone = ZoneInfo(load_settings_location().timezone)
                ctx = await self._build_evaluation_context(
                    now=datetime.fromtimestamp(self._now_fn(), tz=timezone),
                )
                # Advance the latch before any rule is judged, so a due turn-on neither runs just before the
                # latch arms nor is held by a stale armed row after someone is back. The mail goes out from a
                # background task, so SMTP never holds this lock.
                await self._tick_vacation_mode(ctx, now=self._now_fn(), defer_email=True)
                await self._evaluate_scheduled_rules()
                self._sync_all_device_dwell_streaks(ctx, self._now_fn())
                await self._maybe_process_device_dwell_satisfied()
                await self._maybe_request_locations_for_deferred_edges()
            await self._maybe_send_stale_display_name_digest()
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOGGER.exception("[rules] scheduled rule tick failed")

    def _persist_rule_state(self, rule_id: str) -> None:
        cache_path = self._cache_path
        if cache_path is None:
            return
        state = self._rule_state.get(rule_id)
        if state is None:
            return
        upsert_rule_fire_state(
            cache_path,
            last_error=state.last_error,
            last_evaluated_at=state.last_evaluated_at,
            last_fired_at=state.last_fired_at,
            last_outcome=state.last_outcome,
            last_skip_detail=state.last_skip_detail,
            last_skip_reason=state.last_skip_reason,
            rule_id=rule_id,
            update_outcome_fields=True,
        )

    def _record_deferred_visitor_skip(
        self,
        rule_id: str,
        fire_at: float,
        outcomes: list[RuleDeviceActionOutcome],
    ) -> None:
        """Add the delayed actions visitor mode kept from running to the status of the fire they belong to.

        Visitor mode is checked when a delayed action comes due, after the fire. The status changes only while
        the newest recorded evaluation is still that fire (no later evaluation or fire has replaced it), and
        skips from several drains of the same fire accumulate. The notification email lists every skipped device.
        """
        if visitor_skip_status_detail(outcomes) is None:
            return
        runtime = self._rule_state.setdefault(rule_id, _RuleRuntimeState())
        if runtime.last_outcome != RuleEvaluationOutcome.FIRED.value or runtime.last_fired_at != fire_at:
            return
        if runtime.visitor_skip_fire_at != fire_at:
            # After a restart the accumulator is empty, but the stored status may already list this fire's skips.
            runtime.visitor_skip_fire_at = fire_at
            runtime.visitor_skip_outcomes = []
            runtime.visitor_skip_restored_actions = (
                restored_visitor_skip_actions(runtime.last_skip_detail)
                if runtime.last_skip_reason == RuleActionSkipReason.VISITOR_MODE.value
                else None
            )
        runtime.visitor_skip_outcomes.extend(outcomes)
        detail = visitor_skip_status_detail(
            runtime.visitor_skip_outcomes,
            restored_actions=runtime.visitor_skip_restored_actions,
        )
        runtime.last_skip_detail = detail[:_LAST_SKIP_DETAIL_MAX_CHARS] if detail is not None else None
        runtime.last_skip_reason = RuleActionSkipReason.VISITOR_MODE.value
        try:
            self._persist_rule_state(rule_id)
        except Exception:
            # The in-memory status is current; the next successful write stores it. Raising here would end the
            # deferred-action drain after the actions already ran and before their rows are deleted.
            _LOGGER.exception("[rules] could not store visitor-mode skip status rule_id=%s", rule_id)

    def _woken_by_home_arrival(
        self,
        rule: RuleOut,
        *,
        edge_user_id: str | None,
        transitions: dict[str, GeofenceTransition],
    ) -> bool:
        """Return whether ``rule`` is being fired by ``edge_user_id`` entering a geofence that stands for home.

        Only an enter edge the rule's own conditions name for that user counts, so another geofence entered in the
        same update, or an edge of another user, never exempts an unrelated rule.
        """
        if edge_user_id is None or not transitions or self._cache_path is None:
            return False
        entered = {
            geofence_id
            for geofence_id, event in _collect_geofence_edge_intents(rule.conditions.all, edge_user_id, transitions)
            if event == "entered"
        }
        if not entered:
            return False
        home_ids = home_geofence_ids(load_settings_location(), list_geofences(self._cache_path))
        return not entered.isdisjoint(home_ids)

    def _skip_for_vacation_mode(
        self,
        rule: RuleOut,
        *,
        log_user_ids: str,
        edge_user_id: str | None = None,
        transitions: dict[str, GeofenceTransition] | None = None,
    ) -> bool:
        """Return whether the armed vacation latch keeps ``rule`` from firing, and record why.

        Only a rule with a turn-on, resume or open device action is held: an alert rule, or one that only turns
        things off, still runs, a dry run changes no device and is never held, and a rule with
        ``run_during_vacation`` is never held. Nothing about the rule's cooldown or daily cap is consumed, so it
        fires normally once the latch disarms.

        A rule woken by ``edge_user_id`` entering the home geofence is never held, when that enter edge is one the
        rule's own conditions name for that user: the house is not empty, even when the latch (which has its own
        accuracy limit) has not disarmed yet, and the arrival edge is not replayed later. An enter edge of any
        other geofence or user does not count.

        A failure to read the latch or its settings fails open (the rule runs) and is logged.
        """
        if rule.run_during_vacation or rule.dry_run or self._cache_path is None:
            return False
        if not any(action.action.direction() == RuleActionDirection.ON for action in rule.device_actions):
            return False
        try:
            # The latch row is one small read; the settings parse the whole rules bundle, so only an armed latch
            # (the rare case) pays for it.
            if not load_vacation_mode_state(self._cache_path).armed:
                return False
            vacation_settings = load_vacation_mode_settings()
            # With no users the tick does not maintain the latch, so an armed latch would hold rules forever.
            if not vacation_settings.enabled or not vacation_settings.user_ids:
                return False
            if transitions and self._woken_by_home_arrival(rule, edge_user_id=edge_user_id, transitions=transitions):
                return False
        except Exception:
            _LOGGER.exception("[vacation] could not read the latch; running rule_id=%s as usual", rule.id)
            return False
        detail = "Held because vacation mode was on; set run_during_vacation on the rule to run it while away"
        _log_rule_skipped(rule.id, log_user_ids, reason=RULE_SKIP_REASON_VACATION_MODE, detail=detail)
        self._record_rule_skipped(rule.id, detail=detail, reason=RULE_SKIP_REASON_VACATION_MODE)
        return True

    def _record_rule_evaluation(
        self,
        rule_id: str,
        *,
        outcome: RuleEvaluationOutcome,
        skip_detail: str | None = None,
        skip_reason: str | None = None,
    ) -> None:
        """Persist the latest recorded evaluation outcome for ``rule_id``.

        This is the durable counterpart of the ``[rules] fired`` / ``[rules]
        skipped`` log lines: log files rotate within hours, while this row
        keeps the most recent outcome (and, for a skip, why) until the next
        recorded evaluation replaces it.
        """
        runtime = self._rule_state.setdefault(rule_id, _RuleRuntimeState())
        runtime.last_evaluated_at = self._now_fn()
        runtime.last_outcome = outcome.value
        runtime.last_skip_detail = skip_detail[:_LAST_SKIP_DETAIL_MAX_CHARS] if skip_detail is not None else None
        runtime.last_skip_reason = skip_reason
        self._persist_rule_state(rule_id)

    def _record_rule_skipped(
        self,
        rule_id: str,
        *,
        detail: str,
        reason: str,
    ) -> None:
        """Record a non-condition skip (cooldown, daily cap, …) as the latest outcome."""
        self._record_rule_evaluation(
            rule_id,
            outcome=RuleEvaluationOutcome.SKIPPED,
            skip_detail=detail,
            skip_reason=reason,
        )

    def _prune_stale_deferred_device_actions(self) -> None:
        if not self._deferred_device_actions:
            return
        try:
            rules_by_id = {rule.id: rule for rule in list_automation_rules()}
        except Exception:
            _LOGGER.exception("[rules] failed to load rules while pruning deferred device actions")
            return
        stale_rule_ids = {
            entry.rule_id
            for entry in self._deferred_device_actions
            if (rule := rules_by_id.get(entry.rule_id)) is None or not rule.enabled or rule.dry_run
        }
        for rule_id in stale_rule_ids:
            self._cancel_deferred_device_actions_for_rule(rule_id)

    async def _send_vacation_transition_email(
        self,
        cache_path: Path,
        result: VacationModeTickResult,
        settings: VacationModeSettingsOut,
    ) -> None:
        """Send a deferred latch transition mail in a worker thread; never raises."""
        try:
            async with self._vacation_email_lock:
                await asyncio.to_thread(notify_vacation_transition, cache_path, result=result, settings=settings)
        except Exception:
            _LOGGER.exception("[vacation] deferred transition email failed armed=%s", result.transitioned_to)

    async def _tick_vacation_mode(
        self,
        ctx: RuleEvaluationContext,
        *,
        now: float,
        defer_email: bool = False,
    ) -> None:
        """Advance the vacation-mode latch from periodic and location ticks.

        Runs the tick (including possible SMTP) via ``asyncio.to_thread`` so a
        slow mail server does not block the evaluator event loop. With ``defer_email`` the transition mail is
        sent from a background task instead, so a caller that must act on the new latch state right away (the
        arrival rules) never waits for SMTP.
        """
        cache_path = self._cache_path
        if cache_path is None:
            return
        try:
            settings = load_vacation_mode_settings()
        except Exception:
            _LOGGER.exception("[vacation] failed to load vacation_mode settings")
            return
        if not defer_email:
            try:
                await asyncio.to_thread(
                    tick_vacation_mode,
                    cache_path,
                    ctx=ctx,
                    now=now,
                    settings=settings,
                )
            except Exception:
                _LOGGER.exception("[vacation] latch tick failed")
            return
        # The tick and its mail run as one task that is tracked before the first await, so a cancelled caller
        # (shutdown) cannot lose a transition the worker already persisted, and close() waits for it. The caller
        # waits only for the tick, never for SMTP.
        ticked: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        operation = asyncio.create_task(self._tick_then_email(cache_path, ctx, now, settings, ticked))
        self._vacation_email_tasks.add(operation)
        operation.add_done_callback(self._vacation_email_tasks.discard)
        # Also release the waiter when the task ends without running (cancelled before its first step), so a
        # cancelled caller waiting below can never hang.
        operation.add_done_callback(lambda _task: ticked.done() or ticked.set_result(None))
        try:
            await asyncio.shield(ticked)
        except asyncio.CancelledError:
            # The worker still writes the latch; wait for that write before letting the cancellation go on, so a
            # newer update cannot be overwritten by this older tick after it released the lock.
            # An ordinary cancellation waits for the write however long it takes, so latch ticks stay ordered.
            # Only shutdown (close() sets _stop first) is bounded, so a tick behind a slow writer cannot hold it up.
            drain_s = _VACATION_EMAIL_CLOSE_WAIT_S if self._stop.is_set() else None
            _, still_pending = await asyncio.wait({ticked}, timeout=drain_s)
            if still_pending:
                _LOGGER.warning("[vacation] the latch write was still running after the caller was cancelled")
            raise

    async def _tick_then_email(
        self,
        cache_path: Path,
        ctx: RuleEvaluationContext,
        now: float,
        settings: VacationModeSettingsOut,
        ticked: asyncio.Future[None],
    ) -> None:
        """Run one latch tick without mail, release ``ticked``, then send the transition mail if there was one."""
        result: VacationModeTickResult | None = None
        try:
            result = await asyncio.to_thread(
                tick_vacation_mode,
                cache_path,
                ctx=ctx,
                now=now,
                settings=settings,
                send_email=False,
            )
        except Exception:
            _LOGGER.exception("[vacation] latch tick failed")
        finally:
            if not ticked.done():
                ticked.set_result(None)
        if result is not None and result.transitioned_to is not None:
            await self._send_vacation_transition_email(cache_path, result, settings)

    def _track_togetherness(
        self,
        user_id: str,
        rules: list[RuleOut],
        ctx: RuleEvaluationContext,
    ) -> None:
        """Log when a pair tracked by a ``users_together`` condition begins or stops travelling together.

        Only pairs that an enabled rule references and that include the user who
        just reported are estimated. Failures are logged and never reach the
        rule processing that called this.
        """
        try:
            readings: dict[TogetherKey, tuple[TogetherPair, set[str]]] = {}
            tracked: set[TogetherKey] = set()
            for rule in rules:
                if not rule.enabled:
                    continue
                for condition in iter_users_together_conditions(rule.conditions.all):
                    for first, second in users_together_roster_pairs(condition, ctx):
                        tracked.add(_together_key(rule, condition, first, second))
                    for pair in users_together_pairs(condition, rule, ctx, reporting_user_id=user_id):
                        first, second = pair.roster_user_ids
                        key = _together_key(rule, condition, first, second)
                        if key not in readings:
                            readings[key] = (pair, set())
                        readings[key][1].add(rule.id)
            for key, (pair, rule_ids) in readings.items():
                event = self._together_tracker.observe(key, pair.estimate)
                if event is not None:
                    names = " and ".join(name for _, name in sorted(zip(pair.roster_user_ids, pair.names, strict=True)))
                    _LOGGER.info("%s", format_together_event(event, names=names, rule_ids=rule_ids))
            self._together_tracker.retain(tracked)
        except Exception:
            _LOGGER.exception("[rules] together tracking failed")

    def _persist_rule_schedule_state(self, rule_id: str) -> None:
        cache_path = self._cache_path
        if cache_path is None:
            return
        state = self._rule_state.get(rule_id)
        if state is None:
            return
        materialized_for = (
            schedule_materialized_for_date(state.schedule_materialized_for)
            if state.schedule_materialized_for is not None
            else None
        )
        upsert_rule_fire_state(
            cache_path,
            effective_schedule_cron=state.effective_schedule_cron,
            last_error=state.last_error,
            last_fired_at=state.last_fired_at,
            next_evaluate_at=state.next_evaluate_at,
            rule_id=rule_id,
            schedule_materialized_for=materialized_for,
            update_schedule_fields=True,
        )

    def _persist_geofence_transition_state(
        self,
        user_id: str,
        geofence_id: str,
        *,
        last_location_received_at: float | None,
    ) -> None:
        """Write the in-memory geofence maps for one pair to SQLite."""
        cache_path = self._cache_path
        if cache_path is None:
            return
        key = (user_id, geofence_id)
        upsert_geofence_transition_state(
            cache_path,
            geofence_id=geofence_id,
            inside_since=self._geofence_inside_since.get(key),
            last_location_received_at=last_location_received_at,
            outside_since=self._geofence_outside_since.get(key),
            user_id=user_id,
            was_inside=self._geofence_was_inside.get(key, False),
        )

    def _register_deferred_accuracy_edges(
        self,
        *,
        expired_keys: set[tuple[str, str, str, str]],
        rule: RuleOut,
        user_id: str,
        intents: list[tuple[str, DeferredGeofenceEvent]],
        grace_s: int,
        now: float,
        location: UserLocationRecord,
        reason: str = "location_accuracy",
    ) -> None:
        for geofence_id, event in intents:
            key = (rule.id, user_id, geofence_id, event)
            if key in expired_keys:
                continue
            is_new = key not in self._deferred_accuracy_edges
            if not is_new:
                continue
            self._deferred_accuracy_edges[key] = _DeferredAccuracyEdge(
                event=event,
                expires_at=now + grace_s,
                geofence_id=geofence_id,
                observed_at=location.reported_at,
                reason=reason,
                rule_id=rule.id,
                user_id=user_id,
            )
            if is_new:
                _log_deferred_edge_registered(
                    rule_id=rule.id,
                    user_id=user_id,
                    geofence_id=geofence_id,
                    event=event,
                    grace_s=grace_s,
                    accuracy_m=location.accuracy_m,
                    accuracy_limit_m=rule.min_location_accuracy_m,
                    reason=reason,
                )
                self._record_rule_evaluation(
                    rule.id,
                    outcome=RuleEvaluationOutcome.DEFERRED,
                    skip_detail=f"deferred {event} at {geofence_id}; grace_s={grace_s}",
                    skip_reason=reason,
                )

    def _reconcile_geofence_outside_since_from_history(
        self,
        user_id: str,
        location: UserLocationRecord,
        geofences: list[GeofenceRecord],
        *,
        edge_accuracy_limit_m: int | None,
        history_since: float,
    ) -> None:
        """Expand ``outside_since`` when history shows a longer away streak than memory."""
        cache_path = self._cache_path
        if cache_path is None:
            return
        if not _location_accuracy_passes(location, edge_accuracy_limit_m):
            return
        inside_ids = set(geofence_ids_containing_location(location, geofences))
        history = list_user_location_history_for_user(
            cache_path,
            user_id,
            since=history_since,
        )
        if not history:
            return
        for geofence in geofences:
            if not geofence.enabled:
                continue
            geofence_id = geofence.geofence_id
            if geofence_id in inside_ids:
                continue
            key = (user_id, geofence_id)
            _, history_outside_since, _ = _reconstruct_geofence_seed_from_history(
                geofence,
                history,
                dwell_accuracy_limit_m=None,
                edge_accuracy_limit_m=edge_accuracy_limit_m,
                geofences=geofences,
                settings=load_settings_location(),
            )
            if history_outside_since is None:
                continue
            current = self._geofence_outside_since.get(key)
            if current is not None and history_outside_since >= current:
                continue
            self._geofence_was_inside[key] = False
            self._set_geofence_outside_since(key, history_outside_since)
            self._persist_geofence_transition_state(
                user_id,
                geofence_id,
                last_location_received_at=location.reported_at,
            )

    async def _process_location_update(self, user_id: str) -> None:
        cache_path = self._cache_path
        if cache_path is None:
            return
        locations = list_user_locations(cache_path)
        location = locations.get(user_id)
        if location is None:
            return
        geofences = list_geofences(cache_path)
        rules = list_automation_rules()
        edge_accuracy_limit_m = _geofence_edge_accuracy_limit_m(rules)
        dwell_accuracy_limit_m = _geofence_dwell_accuracy_limit_m(rules)
        was_home_before = self._home_presence(user_id, geofences)
        transitions = self._update_geofence_transitions(
            user_id,
            location,
            geofences,
            accuracy_limit_m=edge_accuracy_limit_m,
            dwell_accuracy_limit_m=dwell_accuracy_limit_m,
        )
        self._apply_wifi_home_presence(
            user_id,
            location,
            geofences,
            dwell_accuracy_limit_m=dwell_accuracy_limit_m,
            observed_at=location.reported_at,
        )
        inside_ids = set(geofence_ids_containing_location(location, geofences))
        now = self._now_fn()
        expired_deferred_keys = self._expire_deferred_accuracy_edges(user_id, now)
        if transitions:
            transitions_summary = _format_geofence_transitions_for_log(transitions)
            _LOGGER.debug(
                "[rules] evaluating location update user_id=%s lat=%.5f lon=%.5f accuracy_m=%s transitions=%s",
                user_id,
                location.lat,
                location.lon,
                location.accuracy_m,
                transitions_summary,
            )
        ctx = await self._build_evaluation_context(
            now=datetime.fromtimestamp(self._now_fn(), tz=UTC),
        )
        # Advance the latch first: an arrival disarms it, and the arrival rules fired below must see it off. The
        # transition mail goes out from a background task so SMTP never delays those rules.
        await self._tick_vacation_mode(ctx, now=now, defer_email=True)
        # A home Wi-Fi report moves the user home with no enter edge, in either reconciler above, so compare the
        # presence before and after. Only a reading the Wi-Fi rule counted as home qualifies: an accurate GPS return
        # that skips the enter edge (it came back inside the outside debounce) is jitter, not an arrival.
        wifi_home_arrival = (
            was_home_before is False
            and self._home_presence(user_id, geofences) is True
            and bool(
                self._wifi_home_geofence_ids_applying(
                    user_id, location, geofences, dwell_accuracy_limit_m=dwell_accuracy_limit_m
                )
            )
        )
        ctx = await self._note_late_arrival(
            ctx,
            transitions,
            now=now,
            rules=rules,
            wifi_home_arrival=wifi_home_arrival,
        )
        self._track_togetherness(user_id, rules, ctx)
        deferred_fired_rule_ids = await self._attempt_deferred_accuracy_edge_fires(
            rules=rules,
            user_id=user_id,
            location=location,
            inside_ids=inside_ids,
            ctx=ctx,
            now=now,
        )
        for rule in rules:
            if not rule.enabled or RuleTrigger.EDGE_TRUE not in rule.triggers:
                continue
            if rule.id in deferred_fired_rule_ids:
                continue
            if user_id not in collect_rule_user_ids(rule):
                continue
            grace_s = _accuracy_edge_grace_s(rule)
            if not _accuracy_passes(rule, location):
                if grace_s is not None:
                    intents: list[tuple[str, DeferredGeofenceEvent]] = []
                    if transitions and _user_triggered_geofence_edge(
                        rule.conditions.all,
                        user_id,
                        transitions,
                    ):
                        intents = _collect_geofence_edge_intents(
                            rule.conditions.all,
                            user_id,
                            transitions,
                        )
                    intents = _dedupe_geofence_intents(intents)
                    if intents:
                        self._register_deferred_accuracy_edges(
                            expired_keys=expired_deferred_keys,
                            rule=rule,
                            user_id=user_id,
                            intents=intents,
                            grace_s=grace_s,
                            now=now,
                            location=location,
                        )
                if _user_triggered_geofence_edge(
                    rule.conditions.all,
                    user_id,
                    transitions,
                ):
                    accuracy_detail = f"accuracy_m={location.accuracy_m} limit={rule.min_location_accuracy_m}"
                    _log_rule_skipped(
                        rule.id,
                        user_id,
                        reason="location_accuracy",
                        detail=accuracy_detail,
                    )
                    if not intents:
                        # With intents the edge was deferred above and the
                        # deferred outcome is the state of record; without
                        # them this skip settles the evaluation.
                        self._record_rule_skipped(rule.id, detail=accuracy_detail, reason="location_accuracy")
                continue
            if not transitions:
                continue
            if not _user_triggered_geofence_edge(
                rule.conditions.all,
                user_id,
                transitions,
            ):
                continue
            evaluation = evaluate_rule(rule, ctx)
            if not evaluation.all_met:
                await self._skip_rule_conditions_not_met(
                    rule,
                    ctx=ctx,
                    evaluation=evaluation,
                    fire_source="immediate",
                    log_user_ids=user_id,
                )
                self._defer_edge_for_unknown_togetherness(
                    ctx=ctx,
                    evaluation=evaluation,
                    expired_keys=expired_deferred_keys,
                    location=location,
                    now=now,
                    rule=rule,
                    transitions=transitions,
                    user_id=user_id,
                )
                continue
            runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
            if self._skip_if_daily_cap(
                log_user_ids=user_id,
                now_epoch=now,
                rule=rule,
                runtime=runtime,
                timezone=ctx.timezone,
            ):
                continue
            if not self._cooldown_elapsed(rule, runtime):
                remaining_s = rule.cooldown_s - (now - (runtime.last_fired_at or 0.0))
                cooldown_detail = f"remaining_s={max(0.0, remaining_s):.0f}"
                _log_rule_skipped(
                    rule.id,
                    user_id,
                    reason="cooldown",
                    detail=cooldown_detail,
                )
                self._record_rule_skipped(rule.id, detail=cooldown_detail, reason="cooldown")
                continue
            await self._execute_rule(
                rule,
                edge_user_id=user_id,
                evaluation=evaluation,
                log_user_ids=user_id,
                noticed_at=now,
                transitions=transitions,
            )
        self._location_request_coordinator.maybe_request(
            user_id,
            context=LocationRequestContext(
                deferred_edges=self.deferred_accuracy_edge_snapshots_for_user(user_id),
                location=location,
                now=now,
            ),
        )
        self._location_monitoring.on_location_updated(
            user_id,
            location=location,
            now=now,
        )
        await self._maybe_process_dwell_satisfied(user_id)
        self._last_run_at = now
        self._next_sun_check_at = self._last_run_at + _RULE_EVALUATOR_MAX_IDLE_S

    async def _maybe_request_locations_for_deferred_edges(self) -> None:
        cache_path = self._cache_path
        if cache_path is None:
            return
        now = self._now_fn()
        user_ids = {deferred.user_id for deferred in self._deferred_accuracy_edges.values()}
        if not user_ids:
            return
        locations = list_user_locations(cache_path)
        for user_id in sorted(user_ids):
            location = locations.get(user_id)
            if location is None:
                continue
            self._location_request_coordinator.maybe_request(
                user_id,
                context=LocationRequestContext(
                    deferred_edges=self.deferred_accuracy_edge_snapshots_for_user(user_id),
                    location=location,
                    now=now,
                ),
            )

    def _seed_deferred_device_actions(self) -> None:
        """Reload persisted delayed device actions so they survive a restart.

        Rows whose ``due_at`` already elapsed while the process was down are
        dispatched promptly on the first drain; stale rows for disabled, removed
        or dry-run rules are pruned before their first dispatch.
        """
        cache_path = self._cache_path
        if cache_path is None:
            return
        try:
            records = list_deferred_device_actions(cache_path)
        except Exception:
            _LOGGER.exception("[rules] failed to reload persisted delayed device actions")
            return
        if not records:
            return
        self._deferred_device_actions = [
            _DeferredDeviceAction(
                action=record.action,
                due_at=record.due_at,
                fire_at=record.fire_at,
                rule_id=record.rule_id,
                row_id=record.row_id,
            )
            for record in records
        ]
        _LOGGER.info(
            "[rules] reloaded %d persisted delayed device action(s) after restart",
            len(self._deferred_device_actions),
        )

    def _seed_geofence_state(self) -> None:
        """Initialize geofence transition maps from SQLite with one-time history backfill."""
        cache_path = self._cache_path
        if cache_path is None:
            return
        geofences = list_geofences(cache_path)
        locations = list_user_locations(cache_path)
        rules = list_automation_rules()
        edge_accuracy_limit_m = _geofence_edge_accuracy_limit_m(rules)
        dwell_accuracy_limit_m = _geofence_dwell_accuracy_limit_m(rules)
        self._apply_persisted_geofence_state()
        persisted = list_geofence_transition_states(cache_path)
        retention = load_location_history_retention(cache_path)
        history_since = _geofence_seed_history_since_epoch(
            rules,
            now=self._now_fn(),
            retention=retention,
        )
        for user_id, location in locations.items():
            for geofence in geofences:
                if not geofence.enabled:
                    continue
                key = (user_id, geofence.geofence_id)
                record = persisted.get(key)
                if record is not None and _persisted_geofence_state_covers_location(
                    record,
                    location,
                    geofence,
                ):
                    continue
                self._backfill_geofence_state_for_key(
                    dwell_accuracy_limit_m=dwell_accuracy_limit_m,
                    edge_accuracy_limit_m=edge_accuracy_limit_m,
                    geofence=geofence,
                    history_since=history_since,
                    location=location,
                    user_id=user_id,
                )

    def _seed_scheduled_evaluate_times(self) -> None:
        settings = load_settings_location()
        timezone = ZoneInfo(settings.timezone)
        now = datetime.fromtimestamp(self._now_fn(), tz=timezone)
        for rule in list_automation_rules():
            if not rule.enabled or not _rule_uses_scheduled_evaluation_tick(rule):
                continue
            if uses_astronomical_materialized_schedule(rule):
                self._ensure_astronomical_schedule_materialized(
                    rule,
                    timezone=timezone,
                    now=now,
                )
                continue
            if uses_local_time_window_materialized_schedule(rule):
                self._ensure_local_time_window_schedule_materialized(
                    rule,
                    timezone=timezone,
                    now=now,
                )
                continue
            if uses_after_local_time_materialized_schedule(rule):
                self._ensure_after_local_time_schedule_materialized(
                    rule,
                    timezone=timezone,
                    now=now,
                )
                continue
            cron_expr = (rule.schedule_cron or "").strip()
            if cron_expr == "":
                continue
            runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
            if runtime.next_evaluate_at is None:
                runtime.next_evaluate_at = next_scheduled_evaluate_at(
                    cron_expr,
                    now,
                    timezone,
                    due_if_matching=True,
                )

    def _request_unknown_together_peers(
        self,
        rule: RuleOut,
        ctx: RuleEvaluationContext,
        user_id: str,
        *,
        geofence_id: str,
        now: float,
    ) -> None:
        """Ask each peer whose missing data leaves a ``users_together`` verdict unknown for a fresh fix."""
        if self._cache_path is None:
            return
        locations = list_user_locations(self._cache_path)
        for peer_id in sorted(_unknown_together_peer_ids(rule, ctx, user_id)):
            self._location_request_coordinator.schedule_request_with_reason(
                peer_id,
                reason="togetherness_unknown",
                context=LocationRequestContext(
                    deferred_edges=(),
                    location=locations.get(peer_id),
                    now=now,
                ),
                geofence_id=geofence_id,
                require_edge_rules=True,
                rule_id=rule.id,
            )

    def _resolve_schedule_cron(
        self,
        rule: RuleOut,
        *,
        timezone: ZoneInfo,
    ) -> str:
        repeat_cron = astronomical_repeat_cron(rule)
        if uses_astronomical_materialized_schedule(rule) and repeat_cron is not None:
            return repeat_cron
        if uses_astronomical_materialized_schedule(rule):
            now = datetime.fromtimestamp(self._now_fn(), tz=timezone)
            materialized = self._ensure_astronomical_schedule_materialized(
                rule,
                timezone=timezone,
                now=now,
            )
            return materialized or ""
        if uses_local_time_window_materialized_schedule(rule):
            now = datetime.fromtimestamp(self._now_fn(), tz=timezone)
            materialized = self._ensure_local_time_window_schedule_materialized(
                rule,
                timezone=timezone,
                now=now,
            )
            return materialized or ""
        if uses_after_local_time_materialized_schedule(rule):
            now = datetime.fromtimestamp(self._now_fn(), tz=timezone)
            materialized = self._ensure_after_local_time_schedule_materialized(
                rule,
                timezone=timezone,
                now=now,
            )
            return materialized or ""
        return (rule.schedule_cron or "").strip()

    def _schedule_location_update_task(self, user_id: str) -> None:
        loop = asyncio.get_running_loop()
        task = loop.create_task(
            self.on_location_update(user_id),
            name=f"rule-eval-location-{user_id}",
        )
        task.add_done_callback(_log_location_evaluation_task)

    def _schedule_device_state_change_task(
        self,
        family_id: DeviceFamilyId,
        device_id: str,
        reading_metric: Ep1ReadingMetric | None = None,
        transition: DeviceBoolTransition | None = None,
    ) -> None:
        key = (family_id, device_id, reading_metric)
        transition_key = (family_id, device_id)
        if transition is not None and reading_metric is None:
            self._pending_device_bool_transitions[transition_key] = transition
        self._pending_device_state_change_keys.add(key)
        if key in self._in_flight_device_state_change_keys:
            return
        self._in_flight_device_state_change_keys.add(key)
        loop = asyncio.get_running_loop()

        async def _run_coalesced() -> None:
            try:
                while not self._stop.is_set():
                    self._pending_device_state_change_keys.discard(key)
                    pending_transition = (
                        self._pending_device_bool_transitions.pop(transition_key, None)
                        if reading_metric is None
                        else None
                    )
                    await self.on_device_state_change(
                        family_id,
                        device_id,
                        reading_metric=reading_metric,
                        transition=pending_transition,
                    )
                    if key not in self._pending_device_state_change_keys:
                        return
            finally:
                self._in_flight_device_state_change_keys.discard(key)
                if self._stop.is_set():
                    self._pending_device_state_change_keys.discard(key)
                    if reading_metric is None:
                        self._pending_device_bool_transitions.pop(transition_key, None)
                elif key in self._pending_device_state_change_keys:
                    self._schedule_device_state_change_task(
                        family_id,
                        device_id,
                        reading_metric,
                    )

        metric_tag = reading_metric.value if reading_metric is not None else "bool"
        task = loop.create_task(
            _run_coalesced(),
            name=f"rule-eval-device-{family_id.value}-{device_id}-{metric_tag}",
        )
        task.add_done_callback(_log_device_state_evaluation_task)

    async def _maybe_process_device_dwell_satisfied(
        self,
        family_id: DeviceFamilyId | None = None,
        backend_device_id: str | None = None,
    ) -> None:
        rules = list_automation_rules()
        index = build_device_dwell_watch_index(rules)
        if not index.watches:
            return
        now_epoch = self._now_fn()
        timezone = ZoneInfo(load_settings_location().timezone)
        now = datetime.fromtimestamp(now_epoch, tz=timezone)
        ctx = await self._build_evaluation_context(now=now)
        device_state = ctx.device_state
        if device_state is None:
            if _LOGGER.isEnabledFor(logging.DEBUG):
                _LOGGER.debug(
                    "[rules] device dwell sweep skipped: device_state not ready (watch_count=%d)",
                    len(index.watches),
                )
            return
        watches: tuple[DeviceDwellWatch, ...]
        if family_id is not None and backend_device_id is not None:
            watches = index.watches_for_backend_device(
                family_id=family_id,
                backend_device_id=backend_device_id,
                matches_ref=lambda fid, bid, ref: (
                    resolve_device_ref_to_backend_id(
                        device_state,
                        family_id=fid,
                        device_ref=ref,
                    )
                    == bid
                    or ref.strip() == bid.strip()
                ),
            )
        else:
            watches = index.watches
        crossed_rule_ids: set[str] = set()
        newly_evaluated_rules: list[
            tuple[
                tuple[str, DeviceFamilyId, str, DeviceConditionState, int],
                float,
            ]
        ] = []
        rules_by_id = {rule.id: rule for rule in rules}
        for watch in watches:
            if family_id is not None and backend_device_id is not None:
                streak_backend_id = backend_device_id
            else:
                resolved = resolve_device_ref_to_backend_id(
                    device_state,
                    family_id=watch.family_id,
                    device_ref=watch.device_id,
                )
                if resolved is None:
                    if _LOGGER.isEnabledFor(logging.DEBUG):
                        _LOGGER.debug(
                            "[rules] device dwell sweep skipped watch: could not resolve "
                            "family_id=%s device_ref=%s to a backend id (rule_ids=%s)",
                            watch.family_id.value,
                            watch.device_id,
                            ",".join(sorted(watch.rule_ids)),
                        )
                    continue
                streak_backend_id = resolved
            streak_key = (watch.family_id, streak_backend_id)
            since = self._device_bool_since.get(streak_key)
            value = self._device_bool_value.get(streak_key)
            desired = desired_bool_for_device_condition_state(watch.state)
            if since is None or value is None or value != desired or (now_epoch - since) < watch.min_duration_s:
                to_drop = [
                    key
                    for key in self._device_dwell_satisfied_evaluated_since
                    if key[1] == watch.family_id
                    and key[2] == streak_backend_id
                    and key[3] == watch.state
                    and key[4] == watch.min_duration_s
                ]
                for key in to_drop:
                    del self._device_dwell_satisfied_evaluated_since[key]
                continue
            for rule_id in sorted(watch.rule_ids):
                rule_key = (
                    rule_id,
                    watch.family_id,
                    streak_backend_id,
                    watch.state,
                    watch.min_duration_s,
                )
                marked = self._device_dwell_satisfied_evaluated_since.get(rule_key)
                if marked is not None:
                    marked_since, marked_day = marked
                    if marked_since == since:
                        rule = rules_by_id.get(rule_id)
                        today = local_calendar_date(now_epoch, timezone)
                        # fire_once_per_local_day re-arms after local midnight on a
                        # persistent streak (success or failed attempt).
                        if rule is not None and rule.fire_once_per_local_day and marked_day != today:
                            del self._device_dwell_satisfied_evaluated_since[rule_key]
                        else:
                            continue
                crossed_rule_ids.add(rule_id)
                newly_evaluated_rules.append((rule_key, since))
        if not crossed_rule_ids:
            return
        timing_by_rule_id: dict[str, tuple[float, float | None]] = {}
        for rule_key, since in newly_evaluated_rules:
            rule_id = rule_key[0]
            min_duration_s = rule_key[4]
            rule = rules_by_id.get(rule_id)
            eligible_since = None if rule is None else rule_eligible_since(rule, ctx)
            effective_since = since if eligible_since is None else max(since, eligible_since)
            grace_end = (
                None if rule is None else arrival_grace_end_for(rule, family_id=rule_key[1], state=rule_key[3], ctx=ctx)
            )
            if grace_end is not None:
                # The clear count restarts when the arrival grace ends, so the reaction time does too.
                effective_since = max(effective_since, grace_end)
            noticed = min(now_epoch, effective_since + float(min_duration_s))
            prior = timing_by_rule_id.get(rule_id)
            if prior is None or effective_since < (prior[1] if prior[1] is not None else prior[0]):
                timing_by_rule_id[rule_id] = (noticed, effective_since)
        trigger_device_display = None
        if family_id is not None and backend_device_id is not None:
            trigger_device_display = _format_trigger_device_display(
                device_state,
                family_id=family_id,
                device_id=backend_device_id,
            )
        attempted_rule_ids = await self._process_dwell_satisfied_rules(
            crossed_rule_ids,
            rules=rules,
            ctx=ctx,
            now_epoch=now_epoch,
            timezone=timezone,
            timing_by_rule_id=timing_by_rule_id,
            trigger_device_display=trigger_device_display,
        )
        evaluated_day = local_calendar_date(now_epoch, timezone)
        for rule_key, since in newly_evaluated_rules:
            rule_id = rule_key[0]
            rule = rules_by_id.get(rule_id)
            if rule is None:
                continue
            if dwell_episode_blocks_fire(rule, ctx):
                self._device_dwell_satisfied_evaluated_since[rule_key] = (
                    since,
                    evaluated_day,
                )
                continue
            # Debounce after an all-met attempt, except while cooldown is still
            # active — leave the slot clear so cooldown_s can re-arm on the same
            # streak (RULE_ENGINE_PLAN repeat-while-true). fire_once_per_local_day
            # still marks so the same streak does not re-evaluate every tick until
            # local midnight (#703). Never mark after conditions_not_met (e.g.
            # after_local_time still closed) (#681).
            if rule_id not in attempted_rule_ids:
                continue
            runtime = self._rule_state.get(rule_id)
            if runtime is not None and not self._cooldown_elapsed(rule, runtime) and not rule.fire_once_per_local_day:
                continue
            self._device_dwell_satisfied_evaluated_since[rule_key] = (
                since,
                evaluated_day,
            )

    async def _maybe_process_dwell_satisfied(self, roster_user_id: str) -> None:
        rules = list_automation_rules()
        index = build_dwell_watch_index(rules)
        if not index.watches:
            return
        now_epoch = self._now_fn()
        timezone = ZoneInfo(load_settings_location().timezone)
        now = datetime.fromtimestamp(now_epoch, tz=timezone)
        ctx = await self._build_evaluation_context(now=now)
        crossed_rule_ids: set[str] = set()
        newly_evaluated_rules: list[tuple[tuple[str, str, str, DwellDirection, int], float]] = []
        rules_by_id = {rule.id: rule for rule in rules}
        for watch in index.watches_for_roster_user(
            roster_user_id,
            ctx.resolve_user_id,
        ):
            since = self._dwell_streak_since(
                roster_user_id,
                watch.geofence_id,
                watch.direction,
            )
            if since is None:
                self._clear_dwell_satisfied_eval_for_watch(
                    roster_user_id,
                    watch.geofence_id,
                    watch.direction,
                    watch.min_s,
                )
                continue
            elapsed_s = now_epoch - since
            if elapsed_s < watch.min_s:
                self._clear_dwell_satisfied_eval_for_watch(
                    roster_user_id,
                    watch.geofence_id,
                    watch.direction,
                    watch.min_s,
                )
                continue
            for rule_id in sorted(watch.rule_ids):
                rule_key = (
                    rule_id,
                    roster_user_id,
                    watch.geofence_id,
                    watch.direction,
                    watch.min_s,
                )
                if self._dwell_satisfied_evaluated_since.get(rule_key) == since:
                    continue
                # Do not consume the episode here — only a successful fire does
                # (dwell_episode_blocks_fire). Daytime dwell must not poison a later
                # eligibility wake (e.g. after_sunset) in the same home episode.
                crossed_rule_ids.add(rule_id)
                newly_evaluated_rules.append((rule_key, since))
        if not crossed_rule_ids:
            return
        timing_by_rule_id: dict[str, tuple[float, float | None]] = {}
        for rule_key, since in newly_evaluated_rules:
            rule_id = rule_key[0]
            min_s = rule_key[4]
            rule = rules_by_id.get(rule_id)
            eligible_since = None if rule is None else rule_eligible_since(rule, ctx)
            effective_since = since if eligible_since is None else max(since, eligible_since)
            noticed = min(now_epoch, effective_since + float(min_s))
            prior = timing_by_rule_id.get(rule_id)
            if prior is None or noticed < prior[0]:
                timing_by_rule_id[rule_id] = (noticed, None)
        attempted_rule_ids = await self._process_dwell_satisfied_rules(
            crossed_rule_ids,
            rules=rules,
            ctx=ctx,
            now_epoch=now_epoch,
            timezone=timezone,
            timing_by_rule_id=timing_by_rule_id,
        )
        for rule_key, since in newly_evaluated_rules:
            rule_id = rule_key[0]
            rule = rules_by_id.get(rule_id)
            if rule is None:
                continue
            runtime = self._rule_state.get(rule_id)
            if dwell_episode_blocks_fire(rule, ctx):
                self._dwell_satisfied_evaluated_since[rule_key] = since
                continue
            # Never mark after conditions_not_met — a rule blocked by a still-
            # closed gate (after_sunset, after_local_time, ...) must keep
            # retrying on the same streak once the gate opens, mirroring the
            # device-dwell path's #681 fix. Leave the slot clear while cooldown
            # is active so cooldown_s can re-arm on the same streak. Do not
            # special-case fire_once here: this map stores bare ``since`` (no
            # local day), so marking under cooldown would suppress re-eval
            # across midnight until the streak resets (#705).
            if rule_id not in attempted_rule_ids:
                continue
            if runtime is not None and not self._cooldown_elapsed(rule, runtime):
                continue
            self._dwell_satisfied_evaluated_since[rule_key] = since

    async def _process_device_state_change(
        self,
        family_id: DeviceFamilyId,
        device_id: str,
        *,
        reading_metric: Ep1ReadingMetric | None = None,
        transition: DeviceBoolTransition | None = None,
    ) -> None:
        cache_path = self._cache_path
        if cache_path is None:
            return
        now_epoch = self._now_fn()
        timezone = ZoneInfo(load_settings_location().timezone)
        now = datetime.fromtimestamp(now_epoch, tz=timezone)
        ctx = await self._build_evaluation_context(now=now)
        self._sync_device_bool_streak(
            family_id,
            device_id,
            now_epoch=now_epoch,
            ctx=ctx,
        )
        if transition is not None and (
            reading_metric is not None or transition.family_id != family_id or transition.device_id.strip() != device_id
        ):
            transition = None
        evaluation_ctx = replace(
            ctx,
            device_transition=transition,
            triggered_by=RuleEvaluationCause.DEVICE_STATE,
        )
        device_state = self._device_state_getter()
        matched_rules: list[RuleOut] = []
        if device_state is not None:
            matched_rules = [
                rule
                for rule in list_automation_rules()
                if rule.enabled
                and RuleTrigger.DEVICE_STATE in rule.triggers
                and (
                    rule_watches_backend_device_ep1_reading(
                        rule,
                        device_state,
                        family_id=family_id,
                        backend_device_id=device_id,
                        metric=reading_metric,
                    )
                    if reading_metric is not None
                    else rule_watches_backend_device_bool_state(
                        rule,
                        device_state,
                        family_id=family_id,
                        backend_device_id=device_id,
                    )
                )
            ]
        if matched_rules:
            _LOGGER.info(
                "[rules] evaluating device-state change family_id=%s device_id=%s reading_metric=%s rule_count=%d",
                family_id.value,
                device_id,
                reading_metric.value if reading_metric is not None else "bool",
                len(matched_rules),
            )
            transitions: dict[str, GeofenceTransition] = {}
            for rule in matched_rules:
                log_user_ids = _scheduled_rule_user_ids_for_log(rule, ctx)
                if (
                    reading_metric is None
                    and rule.ignore_expected_device_changes
                    and is_expected_device_change(family_id, device_id)
                ):
                    expected_change_detail = (
                        f"family_id={family_id.value} device_id={device_id} "
                        "(UI/rule-attributed; ignore_expected_device_changes)"
                    )
                    _log_rule_skipped(
                        rule.id,
                        log_user_ids,
                        reason="expected_device_change",
                        detail=expected_change_detail,
                    )
                    self._record_rule_skipped(
                        rule.id,
                        detail=expected_change_detail,
                        reason="expected_device_change",
                    )
                    continue
                evaluation = evaluate_rule(rule, evaluation_ctx)
                _LOGGER.info(
                    "[rules] device-state evaluate rule_id=%s met=%s",
                    rule.id,
                    evaluation.all_met,
                )
                if not evaluation.all_met:
                    await self._skip_rule_conditions_not_met(
                        rule,
                        ctx=evaluation_ctx,
                        evaluation=evaluation,
                        fire_source="device_state",
                        log_user_ids=log_user_ids,
                    )
                    continue
                runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
                if self._skip_if_daily_cap(
                    log_user_ids=log_user_ids,
                    now_epoch=now_epoch,
                    rule=rule,
                    runtime=runtime,
                    timezone=timezone,
                ):
                    continue
                if dwell_episode_blocks_fire(rule, ctx):
                    _log_rule_skipped(
                        rule.id,
                        log_user_ids,
                        reason="dwell_episode_consumed",
                        detail="dwell already fired this away/inside episode",
                    )
                    self._record_rule_skipped(
                        rule.id,
                        detail="dwell already fired this away/inside episode",
                        reason="dwell_episode_consumed",
                    )
                    continue
                if not self._cooldown_elapsed(rule, runtime):
                    remaining_s = rule.cooldown_s - (now_epoch - (runtime.last_fired_at or 0.0))
                    cooldown_detail = f"remaining_s={max(0.0, remaining_s):.0f}"
                    _log_rule_skipped(
                        rule.id,
                        log_user_ids,
                        reason="cooldown",
                        detail=cooldown_detail,
                    )
                    self._record_rule_skipped(rule.id, detail=cooldown_detail, reason="cooldown")
                    continue
                streak_since = (
                    None if reading_metric is not None else self._device_bool_since.get((family_id, device_id))
                )
                if streak_since is not None:
                    eligible_since = rule_eligible_since(rule, ctx)
                    if eligible_since is not None:
                        streak_since = max(streak_since, eligible_since)
                trigger_device_display = _format_trigger_device_display(
                    device_state,
                    family_id=family_id,
                    device_id=device_id,
                )
                await self._execute_rule(
                    rule,
                    device_state_changed_at=streak_since,
                    evaluation=evaluation,
                    fire_source="device_state",
                    log_user_ids=log_user_ids,
                    noticed_at=streak_since if streak_since is not None else now_epoch,
                    transitions=transitions,
                    trigger_device_display=trigger_device_display,
                )
        await self._maybe_process_device_dwell_satisfied(family_id, device_id)

    async def _process_dwell_satisfied_rules(
        self,
        rule_ids: set[str],
        *,
        rules: list[RuleOut],
        ctx: RuleEvaluationContext,
        now_epoch: float,
        timezone: ZoneInfo,
        timing_by_rule_id: dict[str, tuple[float, float | None]] | None = None,
        trigger_device_display: str | None = None,
    ) -> set[str]:
        """Evaluate dwell-satisfied rules; return ids that were all-met (attempted)."""
        rules_by_id = {rule.id: rule for rule in rules if rule.enabled and RuleTrigger.DWELL_SATISFIED in rule.triggers}
        matched_rules = [rules_by_id[rule_id] for rule_id in sorted(rule_ids) if rule_id in rules_by_id]
        attempted_rule_ids: set[str] = set()
        if not matched_rules:
            return attempted_rule_ids
        _LOGGER.info(
            "[rules] evaluating dwell-satisfied rule_count=%d",
            len(matched_rules),
        )
        evaluation_ctx = replace(
            ctx,
            triggered_by=RuleEvaluationCause.DWELL,
        )
        transitions: dict[str, GeofenceTransition] = {}
        for rule in matched_rules:
            log_user_ids = _scheduled_rule_user_ids_for_log(rule, ctx)
            evaluation = evaluate_rule(rule, evaluation_ctx)
            _LOGGER.info(
                "[rules] dwell-satisfied evaluate rule_id=%s met=%s",
                rule.id,
                evaluation.all_met,
            )
            if not evaluation.all_met:
                await self._skip_rule_conditions_not_met(
                    rule,
                    ctx=evaluation_ctx,
                    evaluation=evaluation,
                    fire_source="dwell_satisfied",
                    log_user_ids=log_user_ids,
                )
                continue
            runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
            if self._skip_if_daily_cap(
                log_user_ids=log_user_ids,
                now_epoch=now_epoch,
                rule=rule,
                runtime=runtime,
                timezone=timezone,
            ):
                attempted_rule_ids.add(rule.id)
                continue
            if dwell_episode_blocks_fire(rule, ctx):
                _log_rule_skipped(
                    rule.id,
                    log_user_ids,
                    reason="dwell_episode_consumed",
                    detail="dwell already fired this away/inside episode",
                )
                self._record_rule_skipped(
                    rule.id,
                    detail="dwell already fired this away/inside episode",
                    reason="dwell_episode_consumed",
                )
                attempted_rule_ids.add(rule.id)
                continue
            if not self._cooldown_elapsed(rule, runtime):
                remaining_s = rule.cooldown_s - (now_epoch - (runtime.last_fired_at or 0.0))
                cooldown_detail = f"remaining_s={max(0.0, remaining_s):.0f}"
                _log_rule_skipped(
                    rule.id,
                    log_user_ids,
                    reason="cooldown",
                    detail=cooldown_detail,
                )
                self._record_rule_skipped(rule.id, detail=cooldown_detail, reason="cooldown")
                continue
            if self._skip_for_vacation_mode(rule, log_user_ids=log_user_ids):
                # Not attempted: the debounce slot stays clear, so the same streak fires once the latch disarms.
                continue
            timing = None if timing_by_rule_id is None else timing_by_rule_id.get(rule.id)
            noticed_at = now_epoch if timing is None else timing[0]
            device_state_changed_at = None if timing is None else timing[1]
            await self._execute_rule(
                rule,
                device_state_changed_at=device_state_changed_at,
                evaluation=evaluation,
                fire_source="dwell_satisfied",
                log_user_ids=log_user_ids,
                noticed_at=noticed_at,
                transitions=transitions,
                trigger_device_display=trigger_device_display,
                vacation_checked=True,
            )
            attempted_rule_ids.add(rule.id)
        return attempted_rule_ids

    def _dwell_streak_since(
        self,
        roster_user_id: str,
        geofence_id: str,
        direction: DwellDirection,
    ) -> float | None:
        key = (roster_user_id, geofence_id)
        if direction == DwellDirection.INSIDE:
            return self._geofence_inside_since.get(key)
        return self._geofence_outside_since.get(key)

    def _clear_device_dwell_satisfied_eval_for_device(
        self,
        family_id: DeviceFamilyId,
        backend_device_id: str,
    ) -> None:
        to_drop = [
            key
            for key in self._device_dwell_satisfied_evaluated_since
            if key[1] == family_id and key[2] == backend_device_id
        ]
        for key in to_drop:
            del self._device_dwell_satisfied_evaluated_since[key]

    def _clear_dwell_satisfied_eval_for_geofence_direction(
        self,
        roster_user_id: str,
        geofence_id: str,
        direction: DwellDirection,
    ) -> None:
        to_drop = [
            key
            for key in self._dwell_satisfied_evaluated_since
            if key[1] == roster_user_id and key[2] == geofence_id and key[3] == direction
        ]
        for key in to_drop:
            del self._dwell_satisfied_evaluated_since[key]

    def _clear_dwell_satisfied_eval_for_watch(
        self,
        roster_user_id: str,
        geofence_id: str,
        direction: DwellDirection,
        min_s: int,
    ) -> None:
        suffix = (roster_user_id, geofence_id, direction, min_s)
        to_drop = [key for key in self._dwell_satisfied_evaluated_since if key[1:] == suffix]
        for key in to_drop:
            del self._dwell_satisfied_evaluated_since[key]

    def _drop_device_bool_streak(self, key: tuple[DeviceFamilyId, str]) -> None:
        prior = self._device_bool_value.get(key)
        had_streak = key in self._device_bool_since
        self._device_bool_since.pop(key, None)
        self._device_bool_value.pop(key, None)
        self._clear_device_dwell_satisfied_eval_for_device(key[0], key[1])
        if had_streak:
            _LOGGER.info(
                RULE_DWELL_STREAK_RESET_LOG,
                key[0].value,
                key[1],
                format_bool_state_label(key[0], prior),
                "unknown",
            )

    def _drop_geofence_inside_since(self, key: tuple[str, str]) -> None:
        self._clear_dwell_satisfied_eval_for_geofence_direction(
            key[0],
            key[1],
            DwellDirection.INSIDE,
        )
        self._geofence_inside_since.pop(key, None)

    def _drop_geofence_outside_since(self, key: tuple[str, str]) -> None:
        self._clear_dwell_satisfied_eval_for_geofence_direction(
            key[0],
            key[1],
            DwellDirection.OUTSIDE,
        )
        self._geofence_outside_since.pop(key, None)

    def _set_device_bool_streak(
        self,
        key: tuple[DeviceFamilyId, str],
        value: bool,
        since: float,
    ) -> None:
        prior = self._device_bool_value.get(key)
        self._device_bool_value[key] = value
        self._device_bool_since[key] = since
        if prior is not None and prior != value:
            self._clear_device_dwell_satisfied_eval_for_device(key[0], key[1])
        _LOGGER.info(
            RULE_DWELL_STREAK_LOG,
            key[0].value,
            key[1],
            format_bool_state_label(key[0], value),
            format_local_with_utc(since),
        )

    def _set_geofence_inside_since(self, key: tuple[str, str], since: float) -> None:
        self._clear_dwell_satisfied_eval_for_geofence_direction(
            key[0],
            key[1],
            DwellDirection.INSIDE,
        )
        self._geofence_inside_since[key] = since

    def _set_geofence_outside_since(self, key: tuple[str, str], since: float) -> None:
        self._clear_dwell_satisfied_eval_for_geofence_direction(
            key[0],
            key[1],
            DwellDirection.OUTSIDE,
        )
        self._geofence_outside_since[key] = since

    def _setdefault_geofence_inside_since(
        self,
        key: tuple[str, str],
        since: float,
    ) -> float:
        existing = self._geofence_inside_since.get(key)
        if existing is not None:
            return existing
        self._set_geofence_inside_since(key, since)
        return since

    def _setdefault_geofence_outside_since(
        self,
        key: tuple[str, str],
        since: float,
    ) -> float:
        existing = self._geofence_outside_since.get(key)
        if existing is not None:
            return existing
        self._set_geofence_outside_since(key, since)
        return since

    def _sync_all_device_dwell_streaks(
        self,
        ctx: RuleEvaluationContext,
        now_epoch: float,
    ) -> None:
        device_state = ctx.device_state
        if device_state is None:
            return
        index = build_device_dwell_watch_index(list_automation_rules())
        seen: set[tuple[DeviceFamilyId, str]] = set()
        for watch in index.watches:
            backend_id = resolve_device_ref_to_backend_id(
                device_state,
                family_id=watch.family_id,
                device_ref=watch.device_id,
            )
            if backend_id is None:
                continue
            key = (watch.family_id, backend_id)
            if key in seen:
                continue
            seen.add(key)
            self._sync_device_bool_streak(
                watch.family_id,
                backend_id,
                now_epoch=now_epoch,
                ctx=ctx,
            )

    def _seed_dwell_satisfied_eval_debounce(self) -> None:
        """Warm debounce slots after restart for ongoing fired/consumed dwell episodes."""
        rules = list_automation_rules()
        index = build_dwell_watch_index(rules)
        now_epoch = self._now_fn()
        rules_by_id = {rule.id: rule for rule in rules}
        for watch in index.watches:
            roster_user_id = watch.rule_user_id
            since = self._dwell_streak_since(
                roster_user_id,
                watch.geofence_id,
                watch.direction,
            )
            if since is None or now_epoch - since < watch.min_s:
                continue
            presence_key = (roster_user_id, watch.geofence_id)
            episode = self._geofence_presence_episode.get(presence_key, 0)
            if watch.direction == DwellDirection.OUTSIDE:
                consumed = self._scheduled_outside_dwell_consumed
            else:
                consumed = self._scheduled_inside_dwell_consumed
            for rule_id in watch.rule_ids:
                rule = rules_by_id.get(rule_id)
                if rule is None:
                    continue
                runtime = self._rule_state.get(rule_id)
                fired_on_streak = (
                    runtime is not None and runtime.last_fired_at is not None and runtime.last_fired_at >= since
                )
                episode_consumed = consumed.get((rule_id, roster_user_id, watch.geofence_id)) == episode
                if not fired_on_streak and not episode_consumed:
                    continue
                debounce_key = (
                    rule_id,
                    roster_user_id,
                    watch.geofence_id,
                    watch.direction,
                    watch.min_s,
                )
                self._dwell_satisfied_evaluated_since[debounce_key] = since

    def _sync_device_bool_streak(
        self,
        family_id: DeviceFamilyId,
        backend_device_id: str,
        *,
        now_epoch: float,
        ctx: RuleEvaluationContext,
    ) -> None:
        key = (family_id, backend_device_id)
        current = natural_bool_for_device_family(
            ctx,
            family_id=family_id,
            device_id=backend_device_id,
        )
        if current is None:
            self._drop_device_bool_streak(key)
            return
        prior = self._device_bool_value.get(key)
        since = self._device_bool_since.get(key)
        if prior is None or since is None or prior != current:
            self._set_device_bool_streak(key, current, now_epoch)

    def _ensure_after_local_time_schedule_materialized(
        self,
        rule: RuleOut,
        *,
        timezone: ZoneInfo,
        now: datetime,
        force: bool = False,
    ) -> str | None:
        if not uses_after_local_time_materialized_schedule(rule):
            return None
        runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
        local_date = local_calendar_date(now.timestamp(), timezone)
        if (
            not force
            and runtime.schedule_materialized_for == local_date
            and runtime.effective_schedule_cron is not None
            and runtime.next_evaluate_at is not None
        ):
            return runtime.effective_schedule_cron
        cron_expr = materialize_after_local_time_cron(
            rule,
            timezone=timezone,
            now=now,
        )
        if cron_expr is None:
            return None
        runtime.effective_schedule_cron = cron_expr
        runtime.schedule_materialized_for = local_date
        condition = extract_top_level_after_local_time(rule)
        local_now = now.astimezone(timezone) if now.tzinfo is not None else now.replace(tzinfo=timezone)
        gate_open_at = (
            None
            if condition is None
            else after_local_time_start_datetime(condition, local_date=local_now.date(), timezone=timezone)
        )
        if gate_open_at is not None and local_now >= gate_open_at and not force:
            # Already past the gate (e.g. process restart after 21:00): evaluate
            # promptly rather than waiting until tomorrow. Skip on forced new-day
            # refresh so this does not double-fire right after local midnight.
            runtime.next_evaluate_at = local_now.timestamp()
        else:
            runtime.next_evaluate_at = next_scheduled_evaluate_at(
                cron_expr,
                now,
                timezone,
                due_if_matching=True,
            )
        self._persist_rule_schedule_state(rule.id)
        return cron_expr

    def _ensure_astronomical_schedule_materialized(
        self,
        rule: RuleOut,
        *,
        timezone: ZoneInfo,
        now: datetime,
        force: bool = False,
    ) -> str | None:
        if not uses_astronomical_materialized_schedule(rule):
            return None
        runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
        local_date = local_calendar_date(now.timestamp(), timezone)
        if (
            not force
            and runtime.schedule_materialized_for == local_date
            and runtime.effective_schedule_cron is not None
            and runtime.next_evaluate_at is not None
        ):
            return runtime.effective_schedule_cron
        settings = load_settings_location()
        sun = compute_rules_sun_out(settings, now=now)
        cron_expr = materialize_astronomical_cron(
            rule,
            sun=sun,
            timezone=timezone,
        )
        if cron_expr is None:
            return None
        runtime.effective_schedule_cron = cron_expr
        runtime.schedule_materialized_for = local_date
        if uses_astronomical_repeat_schedule(rule):
            runtime.next_evaluate_at = next_astronomical_repeat_evaluate_at(
                rule,
                settings=settings,
                timezone=timezone,
                now=now,
                due_if_inside_window=True,
            )
        else:
            runtime.next_evaluate_at = next_scheduled_evaluate_at(
                cron_expr,
                now,
                timezone,
                due_if_matching=True,
            )
        self._persist_rule_schedule_state(rule.id)
        return cron_expr

    def _ensure_local_time_window_schedule_materialized(
        self,
        rule: RuleOut,
        *,
        timezone: ZoneInfo,
        now: datetime,
        force: bool = False,
    ) -> str | None:
        if not uses_local_time_window_materialized_schedule(rule):
            return None
        runtime = self._rule_state.setdefault(rule.id, _RuleRuntimeState())
        local_date = local_calendar_date(now.timestamp(), timezone)
        if (
            not force
            and runtime.schedule_materialized_for == local_date
            and runtime.effective_schedule_cron is not None
            and runtime.next_evaluate_at is not None
        ):
            return runtime.effective_schedule_cron
        cron_expr = materialize_local_time_window_cron(
            rule,
            timezone=timezone,
            now=now,
        )
        if cron_expr is None:
            return None
        runtime.effective_schedule_cron = cron_expr
        runtime.schedule_materialized_for = local_date
        window = extract_top_level_local_time_window(rule)
        local_now = now.astimezone(timezone) if now.tzinfo is not None else now.replace(tzinfo=timezone)
        if window is not None and is_local_time_window_open(window, now=local_now) and not force:
            # Already inside today's open window (e.g. process restart after
            # start_hhmm): evaluate promptly rather than waiting until tomorrow.
            # Skip on forced new-day refresh so overnight windows do not get a
            # second eligibility fire after local midnight.
            runtime.next_evaluate_at = local_now.timestamp()
        else:
            runtime.next_evaluate_at = next_scheduled_evaluate_at(
                cron_expr,
                now,
                timezone,
                due_if_matching=True,
            )
        self._persist_rule_schedule_state(rule.id)
        return cron_expr

    def _refresh_after_local_time_schedules_for_new_day(self) -> None:
        settings = load_settings_location()
        timezone = ZoneInfo(settings.timezone)
        now = datetime.fromtimestamp(self._now_fn(), tz=timezone)
        local_date = local_calendar_date(now.timestamp(), timezone)
        if self._last_after_local_time_materialization_date == local_date:
            return
        self._last_after_local_time_materialization_date = local_date
        for rule in list_automation_rules():
            if not rule.enabled or not uses_after_local_time_materialized_schedule(rule):
                continue
            runtime = self._rule_state.get(rule.id)
            if (
                runtime is not None
                and runtime.schedule_materialized_for == local_date
                and runtime.effective_schedule_cron is not None
                and runtime.next_evaluate_at is not None
            ):
                continue
            self._ensure_after_local_time_schedule_materialized(
                rule,
                timezone=timezone,
                now=now,
                force=True,
            )

    def _refresh_astronomical_schedules_for_new_day(self) -> None:
        settings = load_settings_location()
        timezone = ZoneInfo(settings.timezone)
        now = datetime.fromtimestamp(self._now_fn(), tz=timezone)
        local_date = local_calendar_date(now.timestamp(), timezone)
        if self._last_astronomical_materialization_date == local_date:
            return
        self._last_astronomical_materialization_date = local_date
        for rule in list_automation_rules():
            if not rule.enabled or not uses_astronomical_materialized_schedule(rule):
                continue
            runtime = self._rule_state.get(rule.id)
            if (
                runtime is not None
                and runtime.schedule_materialized_for == local_date
                and runtime.effective_schedule_cron is not None
                and runtime.next_evaluate_at is not None
            ):
                continue
            self._ensure_astronomical_schedule_materialized(
                rule,
                timezone=timezone,
                now=now,
                force=True,
            )

    def _refresh_local_time_window_schedules_for_new_day(self) -> None:
        settings = load_settings_location()
        timezone = ZoneInfo(settings.timezone)
        now = datetime.fromtimestamp(self._now_fn(), tz=timezone)
        local_date = local_calendar_date(now.timestamp(), timezone)
        if self._last_local_time_window_materialization_date == local_date:
            return
        self._last_local_time_window_materialization_date = local_date
        for rule in list_automation_rules():
            if not rule.enabled or not uses_local_time_window_materialized_schedule(rule):
                continue
            runtime = self._rule_state.get(rule.id)
            if (
                runtime is not None
                and runtime.schedule_materialized_for == local_date
                and runtime.effective_schedule_cron is not None
                and runtime.next_evaluate_at is not None
            ):
                continue
            self._ensure_local_time_window_schedule_materialized(
                rule,
                timezone=timezone,
                now=now,
                force=True,
            )

    def _seed_scheduled_dwell_consumed_from_persisted_fire(self) -> None:
        """Reconstruct dwell episode consumption after restart for ongoing streaks."""
        cache_path = self._cache_path
        if cache_path is None:
            return
        roster_user_ids = {row.user_id for row in list_users(cache_path)}
        for rule in list_automation_rules():
            if not _rule_has_dwell_condition(rule):
                continue
            if (
                RuleTrigger.DEVICE_STATE not in rule.triggers
                and RuleTrigger.DWELL_SATISFIED not in rule.triggers
                and RuleTrigger.SCHEDULED not in rule.triggers
            ):
                continue
            runtime = self._rule_state.get(rule.id)
            if runtime is None or runtime.last_fired_at is None:
                continue
            for condition in iter_dwell_for_s_conditions(rule.conditions.all):
                if isinstance(condition, UsersOutsideGeofenceForSCondition):
                    consumed = self._scheduled_outside_dwell_consumed
                    streak_by_key = self._geofence_outside_since
                else:
                    consumed = self._scheduled_inside_dwell_consumed
                    streak_by_key = self._geofence_inside_since
                for rule_user_id in condition.user_ids:
                    roster_user_id = rule_user_id.strip()
                    if roster_user_id not in roster_user_ids:
                        continue
                    key = (roster_user_id, condition.geofence_id)
                    streak_start = streak_by_key.get(key)
                    if streak_start is None:
                        continue
                    if runtime.last_fired_at >= streak_start:
                        episode = self._geofence_presence_episode.get(key, 0)
                        consumed[(rule.id, roster_user_id, condition.geofence_id)] = episode

    async def _notify_rule_held_off(
        self,
        rule: RuleOut,
        *,
        fire_source: RuleFireSource,
        holds: tuple[ManualOffHold, ...],
        log_user_ids: str,
        user_display_names: Mapping[str, str],
    ) -> None:
        """Email the rule's recipients once per manual-off episode that it was held off."""
        if not rule.notify_on_fire or self._cache_path is None:
            return
        newest_off_at = max(hold.off_at for hold in holds)
        now = self._now_fn()
        if self._held_off_last_pruned_at is None or now - self._held_off_last_pruned_at >= _HELD_OFF_PRUNE_EVERY_S:
            self._held_off_last_pruned_at = now
            try:
                await asyncio.to_thread(
                    prune_held_off_notices,
                    self._cache_path,
                    {known.id for known in list_automation_rules()},
                )
            except Exception:
                _LOGGER.warning("[rules] could not prune held-off notice rows", exc_info=True)
        try:
            notified_off_at = await asyncio.to_thread(get_held_off_notified_off_at, self._cache_path, rule.id)
        except Exception:
            _LOGGER.warning("[rules] could not read held-off notice rule_id=%s", rule.id, exc_info=True)
            return
        if notified_off_at is not None and notified_off_at >= newest_off_at:
            return
        failed_at = self._held_off_send_failed_at.get(rule.id)
        if failed_at is not None and now - failed_at < _HELD_OFF_RETRY_AFTER_S:
            return
        try:
            await asyncio.to_thread(
                send_rule_held_off_email,
                self._cache_path,
                holds=holds,
                rule=rule,
                trigger=_held_off_trigger_text(fire_source, log_user_ids, user_display_names),
            )
        except Exception:
            # Best effort: a notice problem must never abort evaluating the other rules.
            _LOGGER.warning("[rules] held-off notice failed rule_id=%s", rule.id, exc_info=True)
            self._held_off_send_failed_at[rule.id] = now
            return
        self._held_off_send_failed_at.pop(rule.id, None)
        try:
            await asyncio.to_thread(record_held_off_notified, self._cache_path, rule.id, newest_off_at)
        except Exception:
            _LOGGER.warning("[rules] could not record held-off notice rule_id=%s", rule.id, exc_info=True)
        _LOGGER.info("[rules] held-off notice sent rule_id=%s source=%s", rule.id, fire_source)

    async def _skip_rule_conditions_not_met(
        self,
        rule: RuleOut,
        *,
        ctx: RuleEvaluationContext,
        evaluation: RuleEvaluationResult,
        fire_source: RuleFireSource,
        log_user_ids: str,
        record_evaluation: bool = True,
    ) -> tuple[str, str]:
        """Log why a triggered rule did not fire and, when only a manual-off hold blocks it, say so by email.

        Returns ``(skip_reason, skip_detail)``. With ``record_evaluation``
        false the caller takes over recording the final outcome (a deferred
        retry records ``deferred`` instead of this interim skip), so the rule
        state is written once per evaluation.
        """
        holds = manual_off_holds(rule, evaluation, ctx)
        skip_detail = _format_unmet_conditions_for_log(evaluation)
        if holds:
            skip_reason = RULE_SKIP_REASON_MANUAL_OFF_HOLD
        elif arrival_grace_holds(rule, evaluation, ctx):
            skip_reason = RULE_SKIP_REASON_ARRIVAL_GRACE
        else:
            skip_reason = "conditions_not_met"
        _log_rule_skipped(
            rule.id,
            log_user_ids,
            reason=skip_reason,
            detail=skip_detail,
        )
        if record_evaluation:
            self._record_rule_evaluation(
                rule.id,
                outcome=RuleEvaluationOutcome.SKIPPED,
                skip_detail=skip_detail,
                skip_reason=skip_reason,
            )
        if holds:
            await self._notify_rule_held_off(
                rule,
                fire_source=fire_source,
                holds=holds,
                log_user_ids=log_user_ids,
                user_display_names=ctx.user_display_names,
            )
        return skip_reason, skip_detail

    def _skip_if_daily_cap(
        self,
        *,
        log_user_ids: str,
        now_epoch: float,
        rule: RuleOut,
        runtime: _RuleRuntimeState,
        timezone: ZoneInfo,
    ) -> bool:
        if not rule.fire_once_per_local_day:
            return False
        if not fired_on_same_local_calendar_day(
            runtime.last_fired_at,
            now_epoch,
            timezone,
        ):
            return False
        fired_date = local_calendar_date(
            runtime.last_fired_at or now_epoch,
            timezone,
        )
        _log_rule_skipped(
            rule.id,
            log_user_ids,
            reason="daily_cap",
            detail=f"last_fired_local_date={fired_date.isoformat()}",
        )
        self._record_rule_evaluation(
            rule.id,
            outcome=RuleEvaluationOutcome.SKIPPED,
            skip_detail=f"last_fired_local_date={fired_date.isoformat()}",
            skip_reason="daily_cap",
        )
        return True

    def _update_geofence_transitions(
        self,
        user_id: str,
        location: UserLocationRecord,
        geofences: list[GeofenceRecord],
        *,
        accuracy_limit_m: int | None,
        dwell_accuracy_limit_m: int | None,
    ) -> dict[str, GeofenceTransition]:
        inside_ids = set(geofence_ids_containing_location(location, geofences))
        mutate_state = _location_accuracy_passes(location, accuracy_limit_m)
        was_inside_before_history_reconcile = {
            key: value for key, value in self._geofence_was_inside.items() if key[0] == user_id
        }
        if not mutate_state and _LOGGER.isEnabledFor(logging.DEBUG):
            _LOGGER.debug(
                "[rules] geofence edge state unchanged user_id=%s accuracy_m=%s limit_m=%s",
                user_id,
                location.accuracy_m,
                accuracy_limit_m,
            )
        if mutate_state and self._cache_path is not None:
            rules = list_automation_rules()
            retention = load_location_history_retention(self._cache_path)
            history_since = _geofence_seed_history_since_epoch(
                rules,
                now=location.reported_at,
                retention=retention,
            )
            self._reconcile_geofence_outside_since_from_history(
                user_id,
                location,
                geofences,
                edge_accuracy_limit_m=accuracy_limit_m,
                history_since=history_since,
            )
        return self._compute_geofence_transitions(
            user_id,
            geofences,
            inside_ids,
            observed_at=location.reported_at,
            dwell_accuracy_limit_m=dwell_accuracy_limit_m,
            location=location,
            mutate_state=mutate_state,
            was_inside_before_history_reconcile=was_inside_before_history_reconcile,
        )

    def _compute_geofence_transitions(
        self,
        user_id: str,
        geofences: list[GeofenceRecord],
        inside_ids: set[str],
        *,
        dwell_accuracy_limit_m: int | None,
        location: UserLocationRecord,
        observed_at: float,
        mutate_state: bool,
        was_inside_before_history_reconcile: dict[tuple[str, str], bool],
    ) -> dict[str, GeofenceTransition]:
        transitions: dict[str, GeofenceTransition] = {}
        settings = load_settings_location()
        home_wifi_ssid, home_wifi_bssid = _home_wifi_for_user(self._cache_path, user_id)
        for geofence in geofences:
            if not geofence.enabled:
                continue
            geofence_id = geofence.geofence_id
            key = (user_id, geofence_id)
            was_inside = self._geofence_was_inside.get(key, False)
            prior_was_inside = was_inside_before_history_reconcile.get(
                key,
                was_inside,
            )
            depart_edge_pending = prior_was_inside and not was_inside
            gps_inside = geofence_id in inside_ids
            wifi_dwell_inside = False
            if dwell_accuracy_limit_m is not None:
                wifi_dwell_inside = wifi_home_presence_applies(
                    settings,
                    geofence_id,
                    location.connection_type,
                    accuracy_m=location.accuracy_m,
                    geofences=geofences,
                    lat=location.lat,
                    lon=location.lon,
                    min_accuracy_m=dwell_accuracy_limit_m,
                    home_wifi_bssid=home_wifi_bssid,
                    home_wifi_ssid=home_wifi_ssid,
                    observed_wifi_bssid=location.wifi_bssid,
                    observed_wifi_ssid=location.wifi_ssid,
                )
            now_inside_for_dwell = gps_inside or wifi_dwell_inside
            track_dwell = dwell_accuracy_limit_m is not None and (
                _location_accuracy_passes(location, dwell_accuracy_limit_m) or wifi_dwell_inside
            )
            transition = GeofenceTransition()
            episode_bumped = False
            if gps_inside:
                self._geofence_geo_outside_streak_since.pop(key, None)
                streak_since = self._geofence_geo_inside_streak_since.get(key)
                if streak_since is None:
                    streak_since = observed_at
                    self._geofence_geo_inside_streak_since[key] = streak_since
                if not was_inside and observed_at - streak_since >= _GEO_INSIDE_STATE_RECONCILE_S:
                    outside_since = self._geofence_outside_since.get(key)
                    dwell_elapsed = outside_since is None or (
                        observed_at - outside_since >= _MIN_GEOFENCE_OUTSIDE_DWELL_S
                    )
                    if mutate_state:
                        if not was_inside:
                            self._bump_geofence_presence_episode(user_id, geofence_id)
                        self._geofence_was_inside[key] = True
                        self._drop_geofence_outside_since(key)
                        was_inside = True
                        if track_dwell:
                            self._setdefault_geofence_inside_since(key, streak_since)
                        self._clear_deferred_accuracy_edges_for_geofence(
                            user_id,
                            geofence_id,
                            event="entered",
                        )
                        _log_geofence_inside_reconciled(
                            geofence_id=geofence_id,
                            streak_s=observed_at - streak_since,
                            user_id=user_id,
                        )
                        if dwell_elapsed:
                            transition = GeofenceTransition(entered=True)
                        elif outside_since is not None:
                            _log_geofence_enter_debounced(
                                user_id=user_id,
                                geofence_id=geofence_id,
                                outside_s=observed_at - outside_since,
                                dwell_remaining_s=_MIN_GEOFENCE_OUTSIDE_DWELL_S - (observed_at - outside_since),
                            )
            else:
                self._geofence_geo_inside_streak_since.pop(key, None)
                if wifi_dwell_inside:
                    # Home WiFi SSID match keeps the user inside despite GPS.
                    # Do not emit left or accumulate GPS-outside reconcile while matched.
                    self._geofence_geo_outside_streak_since.pop(key, None)
                else:
                    outside_streak_since = self._geofence_geo_outside_streak_since.get(key)
                    if outside_streak_since is None:
                        outside_streak_since = observed_at
                        self._geofence_geo_outside_streak_since[key] = outside_streak_since
                    if (
                        was_inside or prior_was_inside
                    ) and observed_at - outside_streak_since >= _GEO_OUTSIDE_STATE_RECONCILE_S:
                        if mutate_state:
                            if was_inside or prior_was_inside:
                                self._bump_geofence_presence_episode(user_id, geofence_id)
                                episode_bumped = True
                            self._geofence_was_inside[key] = False
                            was_inside = False
                            if track_dwell:
                                self._drop_geofence_inside_since(key)
                            self._set_geofence_outside_since(key, outside_streak_since)
                            self._clear_deferred_accuracy_edges_for_geofence(
                                user_id,
                                geofence_id,
                                event="left",
                            )
                            _log_geofence_outside_reconciled(
                                geofence_id=geofence_id,
                                streak_s=observed_at - outside_streak_since,
                                user_id=user_id,
                            )
                            transition = GeofenceTransition(left=True)
            if gps_inside and not was_inside:
                outside_since = self._geofence_outside_since.get(key)
                dwell_elapsed = outside_since is None or (observed_at - outside_since >= _MIN_GEOFENCE_OUTSIDE_DWELL_S)
                if mutate_state:
                    if not was_inside:
                        self._bump_geofence_presence_episode(user_id, geofence_id)
                    self._geofence_was_inside[key] = True
                    self._drop_geofence_outside_since(key)
                    if track_dwell:
                        self._set_geofence_inside_since(key, observed_at)
                    if dwell_elapsed:
                        transition = GeofenceTransition(entered=True)
                    elif outside_since is not None:
                        _log_geofence_enter_debounced(
                            user_id=user_id,
                            geofence_id=geofence_id,
                            outside_s=observed_at - outside_since,
                            dwell_remaining_s=_MIN_GEOFENCE_OUTSIDE_DWELL_S - (observed_at - outside_since),
                        )
            elif (was_inside or depart_edge_pending) and not now_inside_for_dwell:
                leaving_from_inside = was_inside or depart_edge_pending
                if mutate_state:
                    if leaving_from_inside and not episode_bumped:
                        self._bump_geofence_presence_episode(user_id, geofence_id)
                    self._geofence_was_inside[key] = False
                    if track_dwell:
                        self._drop_geofence_inside_since(key)
                    transition = GeofenceTransition(left=True)
                if track_dwell:
                    if leaving_from_inside:
                        self._set_geofence_outside_since(key, observed_at)
                    else:
                        self._setdefault_geofence_outside_since(key, observed_at)
                    self._drop_geofence_inside_since(key)
            elif now_inside_for_dwell:
                was_outside = not self._geofence_was_inside.get(key, False)
                if mutate_state or wifi_dwell_inside:
                    if was_outside:
                        self._bump_geofence_presence_episode(user_id, geofence_id)
                    self._geofence_was_inside[key] = True
                    self._drop_geofence_outside_since(key)
                if track_dwell and key not in self._geofence_inside_since:
                    self._set_geofence_inside_since(key, observed_at)
                    if wifi_dwell_inside:
                        _log_wifi_home_presence_overrode_low_accuracy(
                            user_id=user_id,
                            geofence_id=geofence_id,
                            accuracy_m=location.accuracy_m,
                            threshold_m=dwell_accuracy_limit_m or 0,
                        )
            else:
                if mutate_state:
                    self._geofence_was_inside[key] = False
                if track_dwell:
                    self._setdefault_geofence_outside_since(key, observed_at)
                    self._drop_geofence_inside_since(key)
            if transition.entered or transition.left:
                transitions[geofence_id] = transition
                _log_geofence_transition(
                    user_id=user_id,
                    geofence_id=geofence_id,
                    transition=transition,
                )
            if mutate_state:
                self._persist_geofence_transition_state(
                    user_id,
                    geofence_id,
                    last_location_received_at=observed_at,
                )
        return transitions


def _accuracy_passes(rule: RuleOut, location: UserLocationRecord) -> bool:
    return _location_accuracy_passes(location, rule.min_location_accuracy_m)


def _accuracy_edge_grace_s(rule: RuleOut) -> int | None:
    grace = rule.accuracy_edge_grace_s
    if grace is None or grace <= 0:
        return None
    return grace


def _collect_geofence_edge_intents(
    conditions: list[RuleConditionOut],
    user_id: str,
    transitions: dict[str, GeofenceTransition],
) -> list[tuple[str, DeferredGeofenceEvent]]:
    intents: list[tuple[str, DeferredGeofenceEvent]] = []
    for condition in conditions:
        intents.extend(
            _condition_geofence_edge_intents(condition, user_id, transitions),
        )
    return intents


def _condition_geofence_edge_intents(
    condition: RuleConditionOut,
    user_id: str,
    transitions: dict[str, GeofenceTransition],
) -> list[tuple[str, DeferredGeofenceEvent]]:
    if isinstance(condition, UsersArrivedTogetherCondition | UsersInsideGeofenceCondition):
        if not rule_references_user_id(condition.user_ids, user_id):
            return []
        transition = transitions.get(condition.geofence_id)
        if transition is not None and transition.entered:
            return [(condition.geofence_id, "entered")]
        return []
    if isinstance(condition, UsersOutsideGeofenceCondition):
        if not rule_references_user_id(condition.user_ids, user_id):
            return []
        transition = transitions.get(condition.geofence_id)
        if transition is not None and transition.left:
            return [(condition.geofence_id, "left")]
        return []
    if isinstance(condition, AllConditionsCondition):
        intents: list[tuple[str, DeferredGeofenceEvent]] = []
        for child in condition.conditions:
            intents.extend(
                _condition_geofence_edge_intents(child, user_id, transitions),
            )
        return intents
    if isinstance(condition, AnyConditionsCondition):
        intents = []
        for child in condition.conditions:
            intents.extend(
                _condition_geofence_edge_intents(child, user_id, transitions),
            )
        return intents
    return []


def _condition_has_dwell(condition: RuleConditionOut) -> bool:
    if isinstance(
        condition,
        DevicesAnyInStateForSCondition | UsersInsideGeofenceForSCondition | UsersOutsideGeofenceForSCondition,
    ):
        return True
    if isinstance(condition, AllConditionsCondition):
        return any(_condition_has_dwell(child) for child in condition.conditions)
    if isinstance(condition, AnyConditionsCondition):
        return any(_condition_has_dwell(child) for child in condition.conditions)
    return False


def _condition_triggered_geofence_edge(
    condition: RuleConditionOut,
    user_id: str,
    transitions: dict[str, GeofenceTransition],
) -> bool:
    if isinstance(condition, UsersArrivedTogetherCondition | UsersInsideGeofenceCondition):
        if not rule_references_user_id(condition.user_ids, user_id):
            return False
        transition = transitions.get(condition.geofence_id)
        return transition is not None and transition.entered
    if isinstance(condition, UsersOutsideGeofenceCondition):
        if not rule_references_user_id(condition.user_ids, user_id):
            return False
        transition = transitions.get(condition.geofence_id)
        return transition is not None and transition.left
    if isinstance(condition, AllConditionsCondition):
        if not condition.conditions:
            return False
        return any(_condition_triggered_geofence_edge(child, user_id, transitions) for child in condition.conditions)
    if isinstance(condition, AnyConditionsCondition):
        if not condition.conditions:
            return False
        return any(_condition_triggered_geofence_edge(child, user_id, transitions) for child in condition.conditions)
    return False


def _dedupe_geofence_intents(
    intents: list[tuple[str, DeferredGeofenceEvent]],
) -> list[tuple[str, DeferredGeofenceEvent]]:
    seen: set[tuple[str, DeferredGeofenceEvent]] = set()
    ordered: list[tuple[str, DeferredGeofenceEvent]] = []
    for intent in intents:
        if intent in seen:
            continue
        seen.add(intent)
        ordered.append(intent)
    return ordered


def _deferred_state_matches(
    event: DeferredGeofenceEvent,
    geofence_id: str,
    inside_ids: set[str],
) -> bool:
    if event == "entered":
        return geofence_id in inside_ids
    return geofence_id not in inside_ids


def _dry_run_action_lines(rule: RuleOut, device_state: DeviceManagersState | None) -> tuple[str, ...]:
    """Describe each configured action as the email's "would have done" lines."""
    lines: list[str] = []
    for action in rule.device_actions:
        preferred_label = (
            None
            if device_state is None
            else lookup_preferred_label(
                device_state,
                family_id=action.family_id,
                device_id=action.device_id,
            )
        )
        device_display = format_device_display(action.device_id, preferred_label or action.display_name)
        lines.append(format_dry_run_action_line(action, device_display=device_display))
    return tuple(lines)


def _format_geofence_transitions_for_log(
    transitions: dict[str, GeofenceTransition],
) -> str:
    parts: list[str] = []
    for geofence_id in sorted(transitions):
        transition = transitions[geofence_id]
        if transition.entered:
            parts.append(f"{geofence_id}:entered")
        elif transition.left:
            parts.append(f"{geofence_id}:left")
    return ",".join(parts) if parts else "none"


def _format_rule_conditions_for_log(
    rule: RuleOut,
    evaluation: RuleEvaluationResult,
    *,
    fire_source: RuleFireSource,
) -> str:
    parts: list[str] = []
    for row in evaluation.conditions:
        if isinstance(row.condition, UsersTogetherCondition):
            # The confidence and window values are what the thresholds get tuned from.
            parts.append(f"{row.label}={'met' if row.met else 'unmet'} ({row.detail})")
            continue
        if (
            fire_source not in ("device_state", "dwell_satisfied", "eligibility", "scheduled")
            and RuleTrigger.EDGE_TRUE in rule.triggers
            and isinstance(
                row.condition,
                (UsersArrivedTogetherCondition, UsersInsideGeofenceCondition, UsersOutsideGeofenceCondition),
            )
        ):
            parts.append(f"{row.label}: {row.detail}")
            continue
        state = "met" if row.met else "unmet"
        parts.append(f"{row.label}={state}")
    return ",".join(parts) if parts else "none"


def _format_rule_email_outcome_for_log(
    rule: RuleOut,
    *,
    cache_path: Path | None,
    email_deferred: bool = False,
    email_error: str | None = None,
    email_outcome: RuleNotificationEmailOutcome | None = None,
) -> str:
    if not rule.notify_on_fire:
        return RuleNotificationEmailOutcome.disabled().format_for_log()
    if email_outcome is not None:
        return email_outcome.format_for_log(redact_recipients=True)
    recipients = normalized_rule_notification_emails(rule)
    if not recipients:
        return "skipped reason=no_recipient"
    recipient_list = ",".join(recipients)
    if email_error:
        return f"failed to={recipient_list} detail={email_error}"
    if email_deferred:
        return f"deferred to={recipient_list}"
    if cache_path is None:
        return f"not_attempted to={recipient_list}"
    return f"not_attempted to={recipient_list}"


def _format_trigger_device_display(
    device_state: DeviceManagersState | None,
    *,
    family_id: DeviceFamilyId,
    device_id: str,
) -> str:
    """Return ``preferred_label (mac)`` for the backend device that triggered a rule fire."""
    trimmed = device_id.strip()
    if device_state is None:
        return format_device_display(trimmed, None)
    preferred_label = lookup_preferred_label(
        device_state,
        family_id=family_id,
        device_id=trimmed,
    )
    return format_device_display(trimmed, preferred_label)


def _notification_detail_from_condition(
    condition: RuleConditionOut,
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> str | None:
    if (
        isinstance(
            condition,
            (DevicesAllInStateCondition, DevicesAnyInStateCondition),
        )
        and condition.state == DeviceConditionState.OPEN
    ):
        row = _evaluate_condition(condition, rule, ctx)
        if row.met:
            return row.detail
        return None
    if isinstance(condition, Ep1ReadingCompareCondition):
        row = _evaluate_condition(condition, rule, ctx)
        if row.met:
            return row.detail
        return None
    if isinstance(condition, AllConditionsCondition):
        for child in condition.conditions:
            detail = _notification_detail_from_condition(child, rule, ctx)
            if detail is not None:
                return detail
        return None
    if isinstance(condition, AnyConditionsCondition):
        for child in condition.conditions:
            detail = _notification_detail_from_condition(child, rule, ctx)
            if detail is not None:
                return detail
        return None
    return None


def _notification_detail_from_evaluation(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> str | None:
    for condition in rule.conditions.all:
        detail = _notification_detail_from_condition(condition, rule, ctx)
        if detail is not None:
            return detail
    return None


def _format_unmet_conditions_for_log(evaluation: RuleEvaluationResult) -> str:
    unmet = [f"{row.label} ({row.detail})" for row in evaluation.conditions if not row.met]
    return "; ".join(unmet) if unmet else "none"


def _geofence_dwell_accuracy_limit_m(rules: list[RuleOut]) -> int | None:
    """Return the strictest accuracy limit among enabled rules that have a dwell condition.

    ``users_arrived_together`` does not use these times: it reads each user's
    stored fixes at its own rule's accuracy limit.
    """
    limits = [rule.min_location_accuracy_m for rule in rules if rule.enabled and _rule_has_dwell_condition(rule)]
    if not limits:
        return None
    return min(limits)


def _geofence_edge_accuracy_limit_m(rules: list[RuleOut]) -> int | None:
    """Return the strictest accuracy limit among enabled ``edge_true`` rules."""
    limits = [rule.min_location_accuracy_m for rule in rules if rule.enabled and RuleTrigger.EDGE_TRUE in rule.triggers]
    if not limits:
        return None
    return min(limits)


def _geofence_seed_history_since_epoch(
    rules: list[RuleOut],
    *,
    now: float,
    retention: LocationHistoryRetention,
) -> float:
    """Return the oldest ``reported_at`` to load when seeding geofence streak state."""
    lookback_s = _MIN_GEOFENCE_OUTSIDE_DWELL_S
    lookback_s = max(lookback_s, _max_dwell_min_inside_s(rules))
    for rule in rules:
        if not rule.enabled:
            continue
        grace_s = rule.accuracy_edge_grace_s
        if grace_s is not None and grace_s > 0:
            lookback_s = max(lookback_s, float(grace_s))
    if retention.unlimited:
        lookback_s = max(lookback_s, _GEOFENCE_SEED_MAX_HISTORY_LOOKBACK_S)
    else:
        lookback_s = max(lookback_s, retention.max_age_s)
    return now - lookback_s


def _geofence_record_to_out(record: GeofenceRecord) -> GeofenceOut:
    """Map a persisted geofence row to the HTTP response schema."""
    return GeofenceOut(
        center_lat=record.center_lat,
        center_lon=record.center_lon,
        enabled=record.enabled,
        geofence_id=record.geofence_id,
        label=record.label,
        owntracks_rid=record.owntracks_rid,
        radius_m=record.radius_m,
    )


def _has_non_togetherness_steady_blocker(evaluation: RuleEvaluationResult) -> bool:
    """Whether an unmet top-level condition other than ``users_together`` blocks the rule.

    Such a blocker (a closed time window, an already-open door) cannot be
    cleared by a fresh peer fix, so it suppresses both deferring an edge for
    unknown togetherness and nudging the stale peer on deferred retries.
    """
    return any(
        not row.met
        and not isinstance(row.condition, UsersTogetherCondition)
        and _counts_for_steady_armed_state(row.condition)
        for row in evaluation.conditions
    )


def _held_off_trigger_text(
    fire_source: RuleFireSource,
    log_user_ids: str,
    user_display_names: Mapping[str, str],
) -> str:
    """Return plain words for what triggered a rule that a manual-off hold stopped."""
    match fire_source:
        case "device_state":
            return "a device changed state"
        case "dwell_satisfied":
            return "a dwell time was reached"
        case "eligibility":
            return "its time window opened"
        case "scheduled":
            return "its schedule"
        case "deferred" | "immediate":
            names = ", ".join(
                user_display_names.get(user_id, user_id)
                for user_id in (part.strip() for part in log_user_ids.split(","))
                if user_id
            )
            return f"a person arriving or leaving ({names})" if names else "a person arriving or leaving"


def _home_wifi_for_user(
    cache_path: Path | None,
    user_id: str,
) -> tuple[str | None, str | None]:
    """Return ``(home_wifi_ssid, home_wifi_bssid)`` for ``user_id``."""
    if cache_path is None:
        return None, None
    for row in list_users(cache_path):
        if row.user_id == user_id:
            return row.home_wifi_ssid, row.home_wifi_bssid
    return None, None


def _location_accuracy_passes(
    location: UserLocationRecord,
    limit_m: int | None,
) -> bool:
    """Return whether ``location`` meets an optional accuracy ceiling in metres."""
    if limit_m is None:
        return True
    if location.accuracy_m is None:
        return True
    return location.accuracy_m <= limit_m


def _location_fix_at_iso(location: UserLocationRecord) -> str:
    """Format ``location.fix_at`` as a UTC ISO-8601 string with a ``Z`` suffix."""
    return location_epoch_to_iso_z(location.fix_at)


def _location_record_out(row: UserLocationRecord) -> UserLocationOut:
    """A stored location row in the shape the rule conditions read."""
    return UserLocationOut(
        accuracy_m=row.accuracy_m,
        battery_level=row.battery_level,
        connection_type=row.connection_type,
        fix_source=row.fix_source,
        fix_at=_location_fix_at_iso(row),
        lat=row.lat,
        lon=row.lon,
        reported_at=_location_reported_at_iso(row),
        source=row.source,
        trigger=row.trigger,
        wifi_bssid=row.wifi_bssid,
        wifi_ssid=row.wifi_ssid,
    )


def _location_reported_at_iso(location: UserLocationRecord) -> str:
    """Format ``location.reported_at`` as a UTC ISO-8601 string with a ``Z`` suffix."""
    return location_epoch_to_iso_z(location.reported_at)


def _max_dwell_min_inside_s(rules: list[RuleOut]) -> float:
    """Return the largest ``min_inside_s`` across enabled dwell rules."""
    max_s = 0.0
    for rule in rules:
        if not rule.enabled:
            continue
        max_s = max(
            max_s,
            _max_dwell_min_inside_s_from_conditions(rule.conditions.all),
        )
    return max_s


def _max_dwell_min_inside_s_from_conditions(
    conditions: list[RuleConditionOut],
) -> float:
    """Return the largest ``min_inside_s`` nested under ``conditions``."""
    max_s = 0.0
    for condition in conditions:
        if isinstance(condition, UsersArrivedTogetherCondition):
            max_s = max(max_s, float(condition.max_gap_s))
        elif isinstance(
            condition,
            UsersInsideGeofenceForSCondition | UsersOutsideGeofenceForSCondition,
        ):
            if isinstance(condition, UsersInsideGeofenceForSCondition):
                max_s = max(max_s, float(condition.min_inside_s))
            else:
                max_s = max(max_s, float(condition.min_outside_s))
        elif isinstance(condition, AllConditionsCondition):
            max_s = max(
                max_s,
                _max_dwell_min_inside_s_from_conditions(condition.conditions),
            )
        elif isinstance(condition, AnyConditionsCondition):
            max_s = max(
                max_s,
                _max_dwell_min_inside_s_from_conditions(condition.conditions),
            )
    return max_s


def _persisted_geofence_state_covers_location(
    record: GeofenceTransitionStateRecord,
    location: UserLocationRecord,
    geofence: GeofenceRecord,
) -> bool:
    """Return whether a persisted row already reflects the latest location reading."""
    if record.last_location_received_at is None:
        return False
    if record.last_location_received_at < location.reported_at:
        return False
    inside_ids = set(geofence_ids_containing_location(location, [geofence]))
    now_inside = geofence.geofence_id in inside_ids
    return record.was_inside == now_inside


def _reconstruct_geofence_seed_from_history(
    geofence: GeofenceRecord,
    history: list[UserLocationRecord],
    *,
    dwell_accuracy_limit_m: int | None,
    edge_accuracy_limit_m: int | None,
    geofences: list[GeofenceRecord],
    settings: SettingsLocationOut,
    user_id: str | None = None,
    home_wifi_bssid: str | None = None,
    home_wifi_ssid: str | None = None,
) -> tuple[bool | None, float | None, float | None]:
    """Rebuild geofence streak timestamps from ordered location history rows."""
    if not history:
        return None, None, None
    was_inside: bool | None = None
    for row in reversed(history):
        inside = history_row_geofence_inside(
            row,
            geofence,
            geofences,
            settings=settings,
            min_accuracy_m=edge_accuracy_limit_m,
            home_wifi_bssid=home_wifi_bssid,
            home_wifi_ssid=home_wifi_ssid,
        )
        if inside is None:
            continue
        was_inside = inside
        break
    outside_since: float | None = None
    if was_inside is False:
        streak_start: float | None = None
        for row in reversed(history):
            inside = history_row_geofence_inside(
                row,
                geofence,
                geofences,
                settings=settings,
                min_accuracy_m=edge_accuracy_limit_m,
                home_wifi_bssid=home_wifi_bssid,
                home_wifi_ssid=home_wifi_ssid,
            )
            if inside is None:
                continue
            if inside:
                break
            streak_start = row.reported_at
        if streak_start is not None:
            outside_since = streak_start
    inside_since: float | None = None
    if dwell_accuracy_limit_m is not None:
        currently_inside_dwell: bool | None = None
        for row in reversed(history):
            inside = history_row_geofence_inside(
                row,
                geofence,
                geofences,
                settings=settings,
                min_accuracy_m=dwell_accuracy_limit_m,
                home_wifi_bssid=home_wifi_bssid,
                home_wifi_ssid=home_wifi_ssid,
            )
            if inside is None:
                continue
            currently_inside_dwell = inside
            break
        if currently_inside_dwell:
            streak_start = None
            streak_wifi_row: UserLocationRecord | None = None
            for row in reversed(history):
                inside = history_row_geofence_inside(
                    row,
                    geofence,
                    geofences,
                    settings=settings,
                    min_accuracy_m=dwell_accuracy_limit_m,
                    home_wifi_bssid=home_wifi_bssid,
                    home_wifi_ssid=home_wifi_ssid,
                )
                if inside is None:
                    continue
                if not inside:
                    break
                streak_start = row.reported_at
                if wifi_home_presence_applies(
                    settings,
                    geofence.geofence_id,
                    row.connection_type,
                    accuracy_m=row.accuracy_m,
                    geofences=geofences,
                    lat=row.lat,
                    lon=row.lon,
                    min_accuracy_m=dwell_accuracy_limit_m,
                    home_wifi_bssid=home_wifi_bssid,
                    home_wifi_ssid=home_wifi_ssid,
                    observed_wifi_bssid=row.wifi_bssid,
                    observed_wifi_ssid=row.wifi_ssid,
                ):
                    streak_wifi_row = row
            inside_since = streak_start
            if user_id is not None and streak_wifi_row is not None and inside_since == streak_wifi_row.reported_at:
                _log_wifi_home_presence_overrode_low_accuracy(
                    user_id=user_id,
                    geofence_id=geofence.geofence_id,
                    accuracy_m=streak_wifi_row.accuracy_m,
                    threshold_m=dwell_accuracy_limit_m,
                )
    return was_inside, outside_since, inside_since


def _log_deferred_edge_cancelled(
    *,
    rule_id: str,
    user_id: str,
    geofence_id: str,
    event: DeferredGeofenceEvent,
) -> None:
    _LOGGER.info(
        "[rules] deferred edge cancelled rule_id=%s user_id=%s geofence_id=%s event=%s",
        rule_id,
        user_id,
        geofence_id,
        event,
    )


def _log_deferred_edge_expired(
    *,
    rule_id: str,
    user_id: str,
    geofence_id: str,
    event: DeferredGeofenceEvent,
    reason: str,
    since_report_s: float,
) -> None:
    _LOGGER.info(
        "[rules] deferred edge expired rule_id=%s user_id=%s geofence_id=%s event=%s reason=%s since_report_s=%.0f",
        rule_id,
        user_id,
        geofence_id,
        event,
        reason,
        max(0.0, since_report_s),
    )


def _log_deferred_edge_registered(
    *,
    rule_id: str,
    user_id: str,
    geofence_id: str,
    event: DeferredGeofenceEvent,
    grace_s: int,
    accuracy_m: int | None,
    accuracy_limit_m: int,
    reason: str = "location_accuracy",
) -> None:
    _LOGGER.info(
        "[rules] deferred edge registered rule_id=%s user_id=%s geofence_id=%s "
        "event=%s grace_s=%d accuracy_m=%s accuracy_limit_m=%d reason=%s",
        rule_id,
        user_id,
        geofence_id,
        event,
        grace_s,
        accuracy_m,
        accuracy_limit_m,
        reason,
    )


def _log_geofence_enter_debounced(
    *,
    user_id: str,
    geofence_id: str,
    outside_s: float,
    dwell_remaining_s: float,
) -> None:
    _LOGGER.info(
        "[rules] geofence enter suppressed user_id=%s geofence_id=%s outside_s=%.0f dwell_remaining_s=%.0f",
        user_id,
        geofence_id,
        outside_s,
        max(0.0, dwell_remaining_s),
    )


def _log_geofence_inside_reconciled(
    *,
    geofence_id: str,
    streak_s: float,
    user_id: str,
) -> None:
    _LOGGER.info(
        "[rules] geofence inside reconciled user_id=%s geofence_id=%s streak_s=%.0f",
        user_id,
        geofence_id,
        streak_s,
    )


def _log_geofence_outside_reconciled(
    *,
    geofence_id: str,
    streak_s: float,
    user_id: str,
) -> None:
    _LOGGER.info(
        "[rules] geofence outside reconciled user_id=%s geofence_id=%s streak_s=%.0f",
        user_id,
        geofence_id,
        streak_s,
    )


def _log_geofence_transition(
    *,
    user_id: str,
    geofence_id: str,
    transition: GeofenceTransition,
) -> None:
    if transition.entered:
        event = "entered"
    elif transition.left:
        event = "left"
    else:
        return
    _LOGGER.debug(
        "[rules] geofence transition user_id=%s geofence_id=%s event=%s",
        user_id,
        geofence_id,
        event,
    )


def _log_location_evaluation_task(task: asyncio.Task[object]) -> None:
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        _LOGGER.exception(
            "[rules] location evaluation task failed",
            exc_info=exc,
        )


def _log_device_state_evaluation_task(task: asyncio.Task[object]) -> None:
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        _LOGGER.exception(
            "[rules] device-state evaluation task failed",
            exc_info=exc,
        )


def _log_wifi_home_presence_overrode_low_accuracy(
    *,
    user_id: str,
    geofence_id: str,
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


def _log_wifi_home_presence_reconciled(
    *,
    user_id: str,
    geofence_id: str,
    connection_type: str | None,
) -> None:
    _LOGGER.info(
        "[rules] wifi home presence reconciled user_id=%s geofence_id=%s connection_type=%s",
        user_id,
        geofence_id,
        connection_type,
    )


def _log_rule_skipped(
    rule_id: str,
    user_id: str,
    *,
    reason: str,
    detail: str,
) -> None:
    _LOGGER.info(
        "[rules] skipped rule_id=%s user_id=%s reason=%s detail=%s",
        rule_id,
        user_id,
        reason,
        detail,
    )


def _rule_has_dwell_condition(rule: RuleOut) -> bool:
    return any(_condition_has_dwell(condition) for condition in rule.conditions.all)


def _rule_uses_scheduled_evaluation_tick(rule: RuleOut) -> bool:
    return (
        RuleTrigger.SCHEDULED in rule.triggers
        or uses_astronomical_eligibility_wake(rule)
        or uses_local_time_window_eligibility_wake(rule)
        or uses_after_local_time_eligibility_wake(rule)
    )


def _scheduled_rule_user_ids_for_log(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> str:
    presence_ids = presence_user_ids_for_rule(rule, ctx)
    if presence_ids:
        return ",".join(presence_ids)
    referenced = sorted(collect_rule_user_ids(rule))
    return ",".join(referenced)


def _sun_timing_notes_for_rule(rule: RuleOut, *, at_epoch: float) -> tuple[SunTimingNote, ...]:
    """Describe the rule's sunrise/sunset windows for ``at_epoch``; empty when it has none."""
    if not rule_has_astronomical_condition(rule):
        return ()
    try:
        settings = load_settings_location()
        tz = ZoneInfo(settings.timezone)
        sun = compute_rules_sun_out(settings, now=datetime.fromtimestamp(at_epoch, tz=tz))
        return describe_rule_sun_timing(rule, sun=sun, timezone=tz)
    except Exception:
        # The wording is cosmetic: a bad settings file, timezone or polar day must never abort a fire.
        _LOGGER.warning("[rules] sun timing text unavailable rule_id=%s", rule.id, exc_info=True)
        return ()


def _together_key(rule: RuleOut, condition: UsersTogetherCondition, first: str, second: str) -> TogetherKey:
    """The tracker key for a pair as one rule's condition judges it."""
    low, high = sorted((first, second))
    return TogetherKey(
        accuracy_limit_m=float(rule.min_location_accuracy_m),
        far_m=condition.far_m,
        min_confidence=condition.min_confidence,
        near_m=condition.near_m,
        users=(low, high),
    )


def _togetherness_detail_lines(evaluation: RuleEvaluationResult) -> list[str]:
    """The status lines of the met togetherness conditions, as the decision saw them.

    Read from the rows of the evaluation that made the rule fire, not from a
    later evaluation, so the email shows the values the decision was based on.
    Only top-level conditions are covered.
    """
    return [
        row.detail
        for row in evaluation.conditions
        if row.met and isinstance(row.condition, UsersArrivedTogetherCondition | UsersTogetherCondition)
    ]


def _togetherness_known_unmet(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
) -> bool:
    """Whether some top-level ``users_together`` pair is clearly settled against the condition.

    Only a *clear* opposite verdict settles the edge (clearly together when the
    rule wants apart, or clearly apart when it wants together). An in-between
    confidence is real evidence that is not yet decisive, so a deferred edge
    must keep waiting — otherwise a sparse-coverage arrival that climbs through
    0.75 on the way to 0.80 would cancel before it could fire (#916).
    """
    for condition in rule.conditions.all:
        if not isinstance(condition, UsersTogetherCondition):
            continue
        for pair in users_together_pairs(condition, rule, ctx):
            if not pair.estimate.known:
                continue
            opposite = (
                pair.estimate.is_apart(condition.min_confidence)
                if condition.expected
                else pair.estimate.is_together(condition.min_confidence)
            )
            if opposite is True:
                return True
    return False


def _unknown_together_peer_ids(
    rule: RuleOut,
    ctx: RuleEvaluationContext,
    user_id: str,
) -> set[str]:
    """Roster ids whose missing data makes a ``users_together`` verdict unknown (``user_id`` only when it is to blame).

    An estimate that names the track at fault (``unknown_track``: no good fix, or a stale one) asks that user, even when
    it is ``user_id``, the user who crossed the geofence: a phone whose own newest fix is stale is the one a fresh fix
    must come from (domesti-bot#970), and so is any other user of the pair whose newest fix is missing or older than the
    freshness window, because the estimate names only the first such track. An estimate that blames no track (thin
    coverage) asks the other users of the pair only.

    Missing-data unknowns qualify for edge deferral: the peer has no usable fix
    at all, its newest usable fix is older than the estimator's freshness
    window, or the last-minute window has too few paired instants
    (``TOO_LITTLE_COVERAGE`` — both phones are still fresh, but a brief gap or
    dropped coarse fixes left the tracks too thin to compare). Those resolve
    when denser reports arrive. A known-but-in-between confidence is real
    evidence and does not defer. Deferral only runs on a real geofence
    enter/leave edge (see :meth:`RuleEvaluator._defer_edge_for_unknown_togetherness`),
    so a phone that starts reporting while already inside cannot invent an
    arrival once coverage improves.
    """
    asked: set[str] = set()
    freshness_s = TogetherParams().freshness_s
    peer_ids: set[str] = set()
    deferrable = (
        UnknownReason.NO_GOOD_FIXES,
        UnknownReason.STALE_FIX,
        UnknownReason.TOO_LITTLE_COVERAGE,
    )
    for condition in iter_users_together_conditions(rule.conditions.all):
        for pair in users_together_pairs(condition, rule, ctx):
            if pair.estimate.unknown_reason not in deferrable:
                continue
            verdict = (
                pair.estimate.is_together(condition.min_confidence)
                if condition.expected
                else pair.estimate.is_apart(condition.min_confidence)
            )
            if verdict is not None:
                continue
            track = pair.estimate.unknown_track
            if track is not None:
                # The estimate names the first stale track only, so ask that user, the edge owner included, and
                # any other user of the pair whose newest fix is missing or past the freshness window too.
                for index, age_s in enumerate(pair.estimate.newest_fix_age_s):
                    if index == track or age_s is None or age_s > freshness_s:
                        asked.add(pair.roster_user_ids[index])
            else:
                # Both tracks are fresh but thin: the peers can still fill in, as before.
                peer_ids.update(pair.roster_user_ids)
    peer_ids.discard(user_id)
    return peer_ids | asked


def _user_triggered_geofence_edge(
    conditions: list[RuleConditionOut],
    user_id: str,
    transitions: dict[str, GeofenceTransition],
) -> bool:
    if not conditions:
        return False
    return any(_condition_triggered_geofence_edge(condition, user_id, transitions) for condition in conditions)
