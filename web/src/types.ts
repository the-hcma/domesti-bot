// Mirror of the Pydantic schemas in `app/api/schemas.py`. Keep these field
// names in sync with the server — `test_ui_state_out_is_a_pydantic_model_…`
// guards the Python side; the TypeScript side is guarded by `tsc --strict`
// at `pnpm run typecheck`.

import {
  RuleConditionType,
  type AstronomicalWindowBoundary,
  type DiscoveryStatus,
  type Ep1BluetoothProxyState,
  type Ep1CalibrationOffsetKind,
  type Ep1NoisePreSharedKeySource,
  type Ep1OccupancyTuningKind,
  type Ep1ReadingComparison,
  type Ep1ReadingMetric,
  type KasaCredentialsSource,
  type KasaPirRange,
  type PresenceNoticeKind,
  type RuleActionType,
  type RuleReferenceIssueKind,
  type RuleTrigger,
  type SecretsKeySource,
  type SensorChartWindow,
  type SensorCollectionKey,
  type SettingsCredentialsTestSource,
  type TailwindTokenSource,
  type UserLocationSource,
  type VacationModeTestEmailKind,
  type VizioAuthSource,
} from "./closed-sets.js";

export * from "./closed-sets.js";

export interface MetaOut {
  version: string;
  commit: string;
}

export interface HealthOut {
  status: string;
  service: string;
  ready: boolean;
  discovery: DiscoveryStatus;
  error: string | null;
}

/**
 * Device tile kind. ``occupancy`` is room occupancy (EP1 mmWave/PIR), not
 * My Tracks presence / user / location.
 */
export const UIDeviceKind = {
  Door: "door",
  Occupancy: "occupancy",
  Speaker: "speaker",
  Switch: "switch",
} as const;
export type UIDeviceKind = (typeof UIDeviceKind)[keyof typeof UIDeviceKind];

/** Mirror of Python ``DeviceConditionState`` (rules / actions; no ``unknown``). */
export const DeviceConditionState = {
  Clear: "clear",
  Closed: "closed",
  Occupied: "occupied",
  Off: "off",
  On: "on",
  Open: "open",
  Paused: "paused",
  Playing: "playing",
} as const;
export type DeviceConditionState =
  (typeof DeviceConditionState)[keyof typeof DeviceConditionState];

/**
 * Tile state from ``GET /v1/ui/state``.
 * UI-only superset of ``DeviceConditionState`` — ``unknown`` covers transient
 * readings (Tailwind OPENING/CLOSING, Sonos pre-poll, Vizio auth gaps).
 */
export const UIDeviceState = {
  ...DeviceConditionState,
  Unknown: "unknown",
} as const;
export type UIDeviceState = (typeof UIDeviceState)[keyof typeof UIDeviceState];

/**
 * Environmental readings for ``kind=occupancy`` (EP1). Units are fixed:
 * humidity ``%``, illuminance ``lx``, temperature ``°C`` and ``°F``
 * (both present when either is known — server derives the missing unit).
 */
export interface UIOccupancyReadingsOut {
  humidity_pct: number | null;
  illuminance_lx: number | null;
  /** Unix epoch seconds of last EP1 subscription activity. */
  last_heard_at?: number | null;
  /** Server-computed: last_heard within EP1_HEADER_STALE_AFTER_S. */
  responding?: boolean;
  temperature_c: number | null;
  temperature_f: number | null;
}

export interface UISonosStreamFavoriteOut {
  name: string;
  uri: string;
}

export interface UIDeviceOut {
  id: string;
  family_id: string;
  label: string;
  kind: UIDeviceKind;
  state: UIDeviceState;
  /** Server-resolved compact-tile SVG key (bulb, outlet, garage, speaker, …). */
  compact_icon: string;
  /** Normalized MAC address (required; same hardware identity as ``id`` when single-endpoint). */
  mac_address: string;
  /** Current IP / hostname when known. */
  host?: string | null;
  /** Family-specific identity lines (RINCON, door index, model, …). */
  identity_details?: string[];
  exclude_from_global: boolean;
  hide_on_mobile: boolean;
  /** True when the MAC is on the LAN but the device protocol is silent. */
  unresponsive?: boolean;
  /** Temperature / humidity / illuminance for occupancy tiles; null otherwise. */
  occupancy_readings?: UIOccupancyReadingsOut | null;
  /** Configured radio streams for Sonos speakers (empty for other families). */
  stream_favorites: UISonosStreamFavoriteOut[];
}

export interface UIFamilyOut {
  id: string;
  label: string;
  color: string;
  devices: UIDeviceOut[];
}

export interface UIOperatorAlertOut {
  message: string;
  reason_code: string;
  recorded_at: number;
}

export interface UIPresenceActionOut {
  device_id: string;
  family_id: string;
  label: string;
  notice_id: string;
}

export interface UIPresenceNoticeOut {
  device_id: string;
  family_id: string;
  host: string | null;
  kind: PresenceNoticeKind;
  label: string;
  message: string;
  notice_id: string;
  recorded_at: number;
}

export interface UIStateOut {
  families: UIFamilyOut[];
  operator_alert?: UIOperatorAlertOut | null;
  presence_notices?: UIPresenceNoticeOut[];
  visitor_mode?: UIVisitorModeOut;
}

export interface UIVisitorModeOut {
  enabled: boolean;
  protected_device_count: number;
}

export interface UIBulkActionOut {
  affected: string[];
  skipped: string[];
}

export interface UIGlobalBulkActionItem {
  family_id: string;
  device_id: string;
}

export interface UIGlobalBulkActionOut {
  affected: UIGlobalBulkActionItem[];
  skipped: UIGlobalBulkActionItem[];
}

export interface UIDeviceActionOut {
  device: UIDeviceOut;
}

export interface UIPreferenceOut {
  family_id: string;
  device_id: string;
  exclude_from_global: boolean;
  hide_on_mobile: boolean;
}

export interface KasaCredentialsSetOut {
  configured: boolean;
  source: KasaCredentialsSource;
  restart_required: boolean;
}

export interface KasaCredentialsSettingsOut {
  configured: boolean;
  source: KasaCredentialsSource;
  secrets_key_configured: boolean;
  secrets_key_source: SecretsKeySource;
  stored_in_database: boolean;
  stored_username: string | null;
  updated_at: number | null;
  password_stored: boolean;
  hosts_requiring_klap_auth: string[];
  skipped_auth_hosts: string[];
}

/** Omit a field to keep its stored value (the password is write-only). */
export interface KasaCredentialsSetIn {
  password?: string;
  username?: string;
}

export interface KasaCredentialsTestIn {
  password?: string | null;
  username?: string | null;
}

export interface KasaDeviceSettingsOut {
  device_id: string;
  display_label: string;
  display_name: string | null;
  host: string;
  model: string | null;
}

export interface KasaDevicesSettingsOut {
  devices: KasaDeviceSettingsOut[];
}

export interface KasaAmbientBrightnessPresetOut {
  name: string;
  value: number;
}

export interface KasaMotionTuningOut {
  adc_max: number | null;
  adc_mid: number | null;
  adc_min: number | null;
  adc_value: number | null;
  ambient_available: boolean;
  ambient_brightness_limit: number | null;
  ambient_brightness_limit_presets: KasaAmbientBrightnessPresetOut[];
  ambient_light: number | null;
  ambient_light_enabled: boolean | null;
  device_id: string;
  display_label: string;
  display_name: string | null;
  host: string;
  inactivity_timeout_ms: number;
  knobs_confirmed: boolean;
  model: string | null;
  pir_enabled: boolean;
  pir_percent: number | null;
  pir_range: KasaPirRange;
  pir_range_choices: KasaPirRange[];
  pir_threshold: number;
  pir_triggered: boolean;
  pir_value: number | null;
}

export interface KasaMotionTuningSetIn {
  ambient_brightness_limit?: number | null;
  ambient_light_enabled?: boolean | null;
  inactivity_timeout_ms?: number | null;
  pir_enabled?: boolean | null;
  pir_range?: KasaPirRange | null;
  pir_threshold?: number | null;
}

export interface SettingsCredentialsTestOut {
  detail: string;
  ok: boolean;
  source?: SettingsCredentialsTestSource | null;
}


export interface DiscoveryDeviceOut {
  device_id: string;
  display: string;
  preferred_label: string;
}

export interface DiscoveryFamilyRefreshOut {
  device_count: number;
  devices: DiscoveryDeviceOut[];
  error: string | null;
  family_id: string;
  label: string;
  new_devices: DiscoveryDeviceOut[];
  ok: boolean;
  skip_detail: string | null;
  skipped: boolean;
  source: string | null;
}

export interface DiscoveryFamilyStatusOut {
  available: boolean;
  device_count: number;
  devices: DiscoveryDeviceOut[];
  family_id: string;
  label: string;
  last_discovery_source: string | null;
}

export interface DiscoveryRefreshOut {
  families: DiscoveryFamilyRefreshOut[];
  new_devices: DiscoveryDeviceOut[];
}

export interface DiscoverySettingsOut {
  families: DiscoveryFamilyStatusOut[];
}

export interface Ep1BleAdvertisementSampleOut {
  address: string;
  address_type: number | string | null;
  data_length: number | null;
  known_test_beacon_label: string | null;
  rssi: number | null;
}

export interface Ep1BluetoothProxyOut {
  available: boolean;
  device_id: string;
  display_label: string;
  display_name: string | null;
  host: string;
  options: string[];
  port: number;
  state: Ep1BluetoothProxyState | null;
}

export interface Ep1BluetoothProxySetIn {
  enabled: boolean;
}

export interface Ep1BluetoothProxyTestIn {
  duration_s?: number | null;
  enable_if_needed?: boolean;
}

export interface Ep1BluetoothProxyTestOut {
  detail: string;
  devices: Ep1BleAdvertisementSampleOut[];
  duration_s: number;
  ok: boolean;
  proxy_state: Ep1BluetoothProxyState | null;
  proxy_was_enabled: boolean;
}

export interface Ep1CalibrationOffsetFieldOut {
  available: boolean;
  kind: Ep1CalibrationOffsetKind;
  max_value: number | null;
  min_value: number | null;
  reading: number | null;
  step: number | null;
  unit: string | null;
  value: number | null;
}

export interface Ep1CalibrationOut {
  device_id: string;
  display_label: string;
  display_name: string | null;
  host: string;
  humidity: Ep1CalibrationOffsetFieldOut;
  illuminance: Ep1CalibrationOffsetFieldOut;
  offsets_confirmed: boolean;
  port: number;
  readings_refreshed: boolean;
  temperature: Ep1CalibrationOffsetFieldOut;
}

export interface Ep1CalibrationSetIn {
  humidity_offset?: number | null;
  illuminance_offset?: number | null;
  temperature_offset?: number | null;
}

export interface Ep1DeviceSettingsOut {
  device_id: string;
  display_label: string;
  display_name: string | null;
  host: string;
  port: number;
}

export interface Ep1DevicesSettingsOut {
  devices: Ep1DeviceSettingsOut[];
}

export interface Ep1NoisePreSharedKeySetOut {
  configured: boolean;
  source: Ep1NoisePreSharedKeySource;
  restart_required: boolean;
}

export interface Ep1NoisePreSharedKeySettingsOut {
  configured: boolean;
  source: Ep1NoisePreSharedKeySource;
  secrets_key_configured: boolean;
  secrets_key_source: SecretsKeySource;
  stored_in_database: boolean;
  updated_at: number | null;
}

export interface Ep1NoisePreSharedKeyTestIn {
  device_id?: string | null;
  host?: string | null;
  noise_psk?: string | null;
}

export interface Ep1OccupancyTuningFieldOut {
  available: boolean;
  kind: Ep1OccupancyTuningKind;
  max_value: number | null;
  min_value: number | null;
  step: number | null;
  unit: string | null;
  value: number | null;
}

export interface Ep1OccupancyTuningOut {
  device_id: string;
  display_label: string;
  display_name: string | null;
  distance_applied: boolean;
  host: string;
  knobs_confirmed: boolean;
  max_distance: Ep1OccupancyTuningFieldOut;
  min_distance: Ep1OccupancyTuningFieldOut;
  off_latency: Ep1OccupancyTuningFieldOut;
  on_latency: Ep1OccupancyTuningFieldOut;
  port: number;
  sensitivity_applied: boolean;
  sustain_sensitivity: Ep1OccupancyTuningFieldOut;
  trigger_distance: Ep1OccupancyTuningFieldOut;
  trigger_sensitivity: Ep1OccupancyTuningFieldOut;
}

export interface Ep1OccupancyTuningSetIn {
  max_distance?: number | null;
  min_distance?: number | null;
  off_latency?: number | null;
  on_latency?: number | null;
  sustain_sensitivity?: number | null;
  trigger_distance?: number | null;
  trigger_sensitivity?: number | null;
}

export interface TailwindHubInfoOut {
  device_id: string | null;
  firmware_version: string | null;
  host: string | null;
  hub_mac: string | null;
  number_of_doors: number | null;
  product: string | null;
  protocol_version: string | null;
  reachable: boolean;
}

export interface TailwindTokenSettingsOut {
  configured: boolean;
  source: TailwindTokenSource;
  secrets_key_configured: boolean;
  secrets_key_source: SecretsKeySource;
  stored_in_database: boolean;
  updated_at: number | null;
}

export interface TailwindTokenSetOut {
  configured: boolean;
  source: TailwindTokenSource;
  restart_required: boolean;
}

export interface TailwindTokenTestIn {
  host?: string | null;
  token?: string | null;
}

export interface VizioAuthTestIn {
  token?: string | null;
}

export interface VizioTvSettingsOut {
  device_id: string;
  mac: string | null;
  host: string;
  port: number;
  display_name: string | null;
  auth_configured: boolean;
  auth_source: VizioAuthSource;
  updated_at: number | null;
}

export interface VizioTvsSettingsOut {
  secrets_key_configured: boolean;
  secrets_key_source: SecretsKeySource;
  tvs: VizioTvSettingsOut[];
}

export interface VizioAuthTokenSetOut {
  configured: boolean;
  device_id: string;
  restart_required: boolean;
}

export interface VizioPairBeginOut {
  device_id: string;
  challenge_type: number;
  pairing_req_token: number;
}

export interface VizioPairCompleteOut {
  configured: boolean;
  device_id: string;
  restart_required: boolean;
}

// --- Rule engine (mirror planned ``app/api/schemas.py`` rule models) ---

export interface RuleDeviceActionOut {
  action: RuleActionType;
  delay_s?: number | null;
  device_id: string;
  /** Non-authoritative friendly name snapshot; device_id (MAC) is authoritative. */
  display_name?: string | null;
  family_id: string;
}

export type RuleConditionOut =
  | {
      type: typeof RuleConditionType.UsersArrivedTogether;
      geofence_id: string;
      /** Largest allowed spread between the users' arrival times (default 60). */
      max_gap_s?: number;
      user_ids: string[];
    }
  | {
      type: typeof RuleConditionType.UsersInsideGeofence;
      geofence_id: string;
      user_ids: string[];
    }
  | {
      type: typeof RuleConditionType.UsersInsideGeofenceForS;
      geofence_id: string;
      /** Optional upper bound: unmet once a user has been inside longer than this. */
      max_inside_s?: number | null;
      user_ids: string[];
      min_inside_s: number;
    }
  | {
      type: typeof RuleConditionType.UsersMinDistanceFromHomeM;
      user_ids: string[];
      min_distance_m: number;
    }
  | {
      type: typeof RuleConditionType.UsersOutsideGeofence;
      geofence_id: string;
      user_ids: string[];
    }
  | {
      type: typeof RuleConditionType.UsersOutsideGeofenceForS;
      geofence_id: string;
      user_ids: string[];
      min_outside_s: number;
    }
  | {
      type: typeof RuleConditionType.UsersTogether;
      /** True (default) wants the users together; false wants them clearly apart. */
      expected?: boolean;
      /** Distance at which the closeness reaches zero, beyond the accuracies (default 150). */
      far_m?: number;
      /** Confidence the users must reach (default 0.8); "apart" needs at most 1 minus this. */
      min_confidence?: number;
      /** Distance within which the users count as together, plus the accuracies (default 30). */
      near_m?: number;
      user_ids: string[];
    }
  | {
      type: typeof RuleConditionType.AfterSunset;
      offset_minutes: number;
      /** Default ``midnight`` — evening window ends at local midnight. */
      window_end?: AstronomicalWindowBoundary;
    }
  | {
      type: typeof RuleConditionType.All;
      conditions: RuleConditionOut[];
    }
  | {
      type: typeof RuleConditionType.Any;
      conditions: RuleConditionOut[];
    }
  | {
      type: typeof RuleConditionType.BeforeSunrise;
      offset_minutes: number;
      /** Default ``midnight`` — morning window starts at local midnight. */
      window_start?: AstronomicalWindowBoundary;
    }
  | {
      type: typeof RuleConditionType.BeforeSunset;
      offset_minutes: number;
      /** Default ``sunrise`` — daytime window starts at sunrise (not midnight). */
      window_start?: AstronomicalWindowBoundary;
    }
  | { type: typeof RuleConditionType.Daylight }
  | { type: typeof RuleConditionType.AfterLocalTime; time_hhmm: string }
  | { type: typeof RuleConditionType.BeforeLocalTime; time_hhmm: string }
  | { type: typeof RuleConditionType.LocalTimeWindow; start_hhmm: string; end_hhmm: string }
  | {
      /** JavaScript ``Date.getDay()`` values: 0 = Sunday … 6 = Saturday. */
      type: typeof RuleConditionType.DaysOfWeek;
      days: number[];
    }
  | {
      type: typeof RuleConditionType.DeviceNotManuallyOffWithin;
      device: RuleConditionDeviceRefOut;
      window_s: number;
    }
  | {
      type: typeof RuleConditionType.DevicesAllInState;
      devices: RuleConditionDeviceRefOut[];
      state: DeviceConditionState;
    }
  | {
      type: typeof RuleConditionType.DevicesAnyInState;
      devices: RuleConditionDeviceRefOut[];
      state: DeviceConditionState;
    }
  | {
      type: typeof RuleConditionType.DevicesAnyInStateForS;
      devices: RuleConditionDeviceRefOut[];
      min_duration_s: number;
      state: DeviceConditionState;
    }
  | {
      /** Edge-only: met on the ``device_state`` pass caused by a listed device changing into ``state``. */
      type: typeof RuleConditionType.DevicesAnyTransitionedToState;
      devices: RuleConditionDeviceRefOut[];
      state: DeviceConditionState;
    }
  | {
      type: typeof RuleConditionType.Ep1ReadingCompare;
      comparison: Ep1ReadingComparison;
      device: RuleConditionDeviceRefOut;
      metric: Ep1ReadingMetric;
      threshold: number;
    };

export interface RuleConditionDeviceRefOut {
  device_id: string;
  /** Non-authoritative friendly name snapshot; device_id (MAC) is authoritative. */
  display_name?: string | null;
  family_id: string;
}

export interface TimeConditionTemplateOut {
  template_id: string;
  label: string;
  start_hhmm: string;
  end_hhmm: string;
}

export interface RuleConditionsOut {
  all: RuleConditionOut[];
}

interface RuleOutShared {
  id: string;
  label: string;
  enabled: boolean;
  cooldown_s: number;
  /** Retry geofence edges for this many seconds after an accuracy skip (0 disables; default 120). */
  accuracy_edge_grace_s?: number;
  /** Locations with horizontal accuracy worse than this (meters) are ignored. */
  min_location_accuracy_m: number;
  /** Send email when this automation fires (requires SMTP in Mail tab). */
  notify_on_fire: boolean;
  notification_emails: string[];
  conditions: RuleConditionsOut;
  device_actions: RuleDeviceActionOut[];
  /** Fire as usual but run no device action; the email lists what it would have done. */
  dry_run?: boolean;
  /** 5-field cron (minute hour day month weekday); home timezone from settings. */
  schedule_cron: string | null;
  triggers: RuleTrigger[];
  /** At most one fire per local calendar day (home timezone). */
  fire_once_per_local_day?: boolean;
  /**
   * When true, device_state bool wakes skip fire while a live expected-change
   * mark covers the waking device (UI or rule action).
   */
  ignore_expected_device_changes?: boolean;
  /**
   * While vacation mode is on, a rule that turns something on is skipped unless
   * this is true (the editor keeps it when saving).
   */
  run_during_vacation?: boolean;
}

export type RuleOut = RuleOutShared;

export interface SmtpConfigIn {
  host: string;
  port: number;
  username: string;
  /** Null keeps the stored password on update. */
  password: string | null;
  /** Mail domain for default From address (e.g. ``hcma.info``). */
  mail_domain: string;
  from_address: string;
  /** Inbox display name. Empty uses the server default ``Domesti Bot (<host>)``. */
  from_display_name: string;
}

export interface SmtpConfigOut {
  host: string;
  port: number;
  username: string;
  mail_domain: string;
  from_address: string;
  from_display_name: string;
  password_configured: boolean;
  last_test_recipient: string | null;
}

export interface LocationHistoryRetentionIn {
  max_age_hours: number;
  min_keep_count: number;
  unlimited: boolean;
}

export interface LocationHistoryRetentionOut {
  max_age_hours: number;
  min_keep_count: number;
  unlimited: boolean;
}

export interface MyTracksGeofencesSyncOut {
  geofence_count: number;
  last_synced_at: string | null;
  source: UserLocationSource;
}

export interface MyTracksUsersSyncOut {
  last_synced_at: string | null;
  user_count: number;
  source: UserLocationSource;
  webhook_ready: boolean;
}

export interface MyTracksPairIn {
  domain: string;
  location_history_retention: LocationHistoryRetentionIn;
  password: string;
  username: string;
}

export interface LocationRequestRateLimitsOut {
  device_cooldown_seconds: number;
  user_cooldown_seconds: number;
  user_cooldown_seconds_by_reason?: Record<string, number> | null;
}

export interface MyTracksLocationMonitoringIn {
  approach_distance_m: number;
}

export interface MyTracksLocationMonitoringOut {
  approach_distance_m: number;
  approach_request_interval_s: number;
}

export interface MyTracksPairStatusOut {
  domain: string;
  domesti_public_base_url: string | null;
  last_pair_error: string | null;
  last_verify_at: string | null;
  last_verify_ok: boolean | null;
  location_history_retention: LocationHistoryRetentionOut;
  location_updates_accepted: boolean;
  mytracks_location_updates_enabled: boolean | null;
  mytracks_location_request_rate_limits: LocationRequestRateLimitsOut | null;
  mytracks_remote_request_location_enabled: boolean | null;
  paired_at: string | null;
  user_location_test_url: string | null;
  user_location_update_url: string | null;
  relay_key_configured: boolean;
  relay_key_updated_at: number | null;
  /** ``none``, ``active`` or the stage of a pairing in progress (``staged``, ``probing``, ``activating``). */
  relay_pairing_state: string;
  /** Epoch seconds the previous inbound key stops working, while it still does. */
  relay_previous_key_expires_at: number | null;
  /** 1: one shared key; 2: a key per direction with a verifier-only inbound key. */
  relay_protocol_version: number;
  require_relay_protocol_2: boolean;
  /** Plain-HTTP warnings for the pairing addresses (HTTP on the LAN, or a stored public HTTP address). */
  transport_warnings: string[];
  username: string;
}

export interface MyTracksReconcileIn {
  password: string;
  username?: string | null;
}

export interface MyTracksReconcileOut {
  /** ``none``, ``promoted``, ``aborted`` or ``unconfirmed``. */
  result: string;
  status: MyTracksPairStatusOut | null;
}

export interface MyTracksRelayProtocolIn {
  require_protocol_2: boolean;
}

export interface MyTracksSettingsIn {
  domain: string;
  username: string;
}

export interface MyTracksSettingsOut {
  domain: string;
  username: string;
}

export interface MyTracksSyncIn {
  password: string;
  username?: string;
}

export interface MyTracksCredentialsTestIn {
  domain?: string | null;
  password: string;
  username?: string | null;
}

export interface SmtpTestEmailIn extends SmtpConfigIn {
  to_address: string;
}

export interface SmtpTestEmailOut {
  message: string;
  ok: boolean;
}

export interface SensorCollectionConfigIn {
  enabled: boolean;
  interval_s: number;
}

export interface SensorCollectionRetentionIn {
  max_age_days: number;
  unlimited: boolean;
}

export interface SensorCollectionRetentionOut {
  max_age_days: number;
  unlimited: boolean;
}

export interface SensorCollectionRetentionPrunePreviewOut {
  samples_to_prune: number;
}

export interface SensorCollectionSampleOut {
  recorded_at: number;
  unit: string | null;
  value: number;
}

export interface SensorCollectionSamplesOut {
  as_of: number;
  device_id: string;
  points: SensorCollectionSampleOut[];
  sensor_key: SensorCollectionKey;
  window: SensorChartWindow;
}

export interface SensorCollectionSensorOut {
  device_display: string;
  device_id: string;
  display_name: string;
  enabled: boolean;
  family_id: string;
  interval_s: number;
  last_sample_at: number | null;
  last_value: number | null;
  sensor_key: SensorCollectionKey;
  unit: string | null;
}

export interface SensorCollectionSensorsOut {
  sensors: SensorCollectionSensorOut[];
}

export interface VacationModeSettingsOut {
  enabled: boolean;
  hysteresis_s: number;
  min_distance_m: number;
  min_location_accuracy_m: number;
  notification_emails: string[];
  notify_on_transition: boolean;
  user_ids: string[];
}

export interface VacationModeSettingsStatusOut extends VacationModeSettingsOut {
  armed: boolean;
}

export interface VacationModeTestEmailIn {
  kind: VacationModeTestEmailKind;
}

export interface VacationModeTestEmailOut {
  message: string;
  ok: boolean;
}

export interface VisitorModeDeviceOut {
  available: boolean;
  compact_icon: string | null;
  device_id: string;
  family_id: string;
  id: string;
  is_light: boolean;
  is_new: boolean;
  kind: string | null;
  label: string;
  selected: boolean;
}

export interface VisitorModeSettingsIn {
  enabled?: boolean;
  selected_device_ids?: string[];
  shown_device_ids?: string[];
}

export interface VisitorModeSettingsOut {
  devices: VisitorModeDeviceOut[];
  enabled: boolean;
  protected_device_count: number;
  selection_saved: boolean;
  updated_at: string | null;
}

export interface GeofenceOut {
  geofence_id: string;
  label: string;
  center_lat: number;
  center_lon: number;
  radius_m: number;
  enabled: boolean;
  owntracks_rid?: string | null;
}

export interface UserOut {
  display_name: string;
  enabled: boolean;
  first_name: string;
  home_wifi_bssid: string | null;
  home_wifi_ssid: string | null;
  is_household: boolean;
  last_name: string;
  tracking_device_label: string;
  user_id: string;
}

export interface ObservedWifiNetworkOut {
  last_seen_at: string;
  wifi_bssid: string;
  wifi_ssid: string;
}

export interface UserHomeWifiIn {
  wifi_ssid: string | null;
}

export interface UserHouseholdIn {
  is_household: boolean;
}

export interface UserLocationOut {
  lat: number;
  lon: number;
  accuracy_m: number | null;
  battery_level?: number | null;
  connection_type?: string | null;
  fix_at: string;
  fix_source?: string | null;
  reported_at: string;
  source: string | null;
  trigger?: string | null;
  wifi_bssid?: string | null;
  wifi_ssid?: string | null;
}

export interface UserStatusOut extends UserOut {
  age_seconds: number | null;
  inside_geofence_ids: string[];
  last_location: UserLocationOut | null;
}

export interface RulesSunOut {
  sunset_at: string;
  sunrise_at: string;
  is_dark: boolean;
}

export interface RuleConditionStatusOut {
  condition: RuleConditionOut;
  detail: string;
  label: string;
  met: boolean;
}

export interface RuleReferenceIssueOut {
  kind: RuleReferenceIssueKind;
  reference: string;
  detail: string;
}

export interface RuleStatusSummaryOut {
  id: string;
  label: string;
  enabled: boolean;
  condition_currently_true: boolean;
  conditions: RuleConditionStatusOut[];
  last_fired_at: string | null;
  last_error: string | null;
  last_skip_detail?: string | null;
  last_skip_reason?: string | null;
  next_evaluate_at: string | null;
  scheduled_detail: string | null;
  reference_issues: RuleReferenceIssueOut[];
  triggers: RuleTrigger[];
}

export interface RulesEvaluatorOut {
  last_run_at: string | null;
  next_sun_check_at: string | null;
}

export interface RulesStatusOut {
  users: UserStatusOut[];
  geofences: GeofenceOut[];
  rules: RuleStatusSummaryOut[];
  sun: RulesSunOut;
  evaluator: RulesEvaluatorOut;
}

export interface SettingsLocationOut {
  home_configured: boolean;
  home_label: string | null;
  lat: number;
  lon: number;
  timezone: string;
  wifi_home_geofence_id?: string | null;
  wifi_home_presence_enabled?: boolean;
}

export interface RuleActionDeviceOut {
  family_id: string;
  device_id: string;
  label: string;
  kind: UIDeviceKind;
}
