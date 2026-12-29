/**
 * Const-object enums for fixed string sets (wire / UI closed vocabularies).
 *
 * Prefer these over bare string literals — see
 * ``.cursor/rules/typescript-closed-set-enums.mdc``.
 */

/** Evening/morning astronomical window endpoint (rules). */
export const AstronomicalWindowBoundary = {
  Midnight: "midnight",
  Sunrise: "sunrise",
} as const;
export type AstronomicalWindowBoundary =
  (typeof AstronomicalWindowBoundary)[keyof typeof AstronomicalWindowBoundary];

/** Global / per-family bulk-off scope. */
export const BulkOffScope = {
  Global: "global",
  Kasa: "kasa",
  Sonos: "sonos",
  Tailwind: "tailwind",
  Vizio: "vizio",
} as const;
export type BulkOffScope = (typeof BulkOffScope)[keyof typeof BulkOffScope];

/** Compact-tile SVG asset keys (and fallbacks). */
export const CompactIconKey = {
  Bulb: "bulb",
  Garage: "garage",
  GarageClosed: "garage_closed",
  GarageOpen: "garage_open",
  Occupancy: "occupancy",
  Outlet: "outlet",
  Speaker: "speaker",
  SpeakerPaused: "speaker_paused",
  SpeakerPlaying: "speaker_playing",
  SpeakerUnknown: "speaker_unknown",
  Tv: "tv",
  TvOff: "tv_off",
  TvOn: "tv_on",
} as const;
export type CompactIconKey = (typeof CompactIconKey)[keyof typeof CompactIconKey];

/** Confirm-dialog primary button tone. */
export const ConfirmButtonVariant = {
  Danger: "danger",
  Default: "default",
} as const;
export type ConfirmButtonVariant =
  (typeof ConfirmButtonVariant)[keyof typeof ConfirmButtonVariant];

/** ``UIPresenceNoticeOut.kind`` (mirrors ``DevicePresenceKind``). */
export const PresenceNoticeKind = {
  Disappeared: "disappeared",
  Reappeared: "reappeared",
} as const;
export type PresenceNoticeKind =
  (typeof PresenceNoticeKind)[keyof typeof PresenceNoticeKind];

/** Compact / comfortable landing layout (``#app[data-layout]``). */
export const DataLayout = {
  Comfortable: "comfortable",
  Compact: "compact",
} as const;
export type DataLayout = (typeof DataLayout)[keyof typeof DataLayout];

/** Stable device-manager family slug (UI tiles and rule actions). */
export const DeviceFamilyId = {
  AndroidTv: "androidtv",
  Ep1: "ep1",
  Kasa: "kasa",
  Sonos: "sonos",
  Tailwind: "tailwind",
  Vizio: "vizio",
} as const;
export type DeviceFamilyId = (typeof DeviceFamilyId)[keyof typeof DeviceFamilyId];

/** ``GET /health`` discovery field. */
export const DiscoveryStatus = {
  Failed: "failed",
  InProgress: "in_progress",
  Ready: "ready",
} as const;
export type DiscoveryStatus =
  (typeof DiscoveryStatus)[keyof typeof DiscoveryStatus];

/** EP1 Settings calibration offset kind. */
/** ESPHome ``bluetooth_proxy`` select options (wire values match firmware). */
export const Ep1BluetoothProxyState = {
  Disabled: "Disabled",
  Enabled: "Enabled",
} as const;
export type Ep1BluetoothProxyState =
  (typeof Ep1BluetoothProxyState)[keyof typeof Ep1BluetoothProxyState];

export const Ep1CalibrationOffsetKind = {
  Humidity: "humidity",
  Illuminance: "illuminance",
  Temperature: "temperature",
} as const;
export type Ep1CalibrationOffsetKind =
  (typeof Ep1CalibrationOffsetKind)[keyof typeof Ep1CalibrationOffsetKind];

/** EP1 Settings mmWave occupancy tuning knob kind. */
export const Ep1OccupancyTuningKind = {
  MaxDistance: "max_distance",
  MinDistance: "min_distance",
  OffLatency: "off_latency",
  OnLatency: "on_latency",
  SustainSensitivity: "sustain_sensitivity",
  TriggerDistance: "trigger_distance",
  TriggerSensitivity: "trigger_sensitivity",
} as const;
export type Ep1OccupancyTuningKind =
  (typeof Ep1OccupancyTuningKind)[keyof typeof Ep1OccupancyTuningKind];

export const Ep1ReadingComparison = {
  Above: "above",
  Below: "below",
} as const;
export type Ep1ReadingComparison =
  (typeof Ep1ReadingComparison)[keyof typeof Ep1ReadingComparison];

/** EP1 reading compare metric. */
export const Ep1ReadingMetric = {
  HumidityPct: "humidity_pct",
  IlluminanceLx: "illuminance_lx",
  TemperatureC: "temperature_c",
} as const;
export type Ep1ReadingMetric =
  (typeof Ep1ReadingMetric)[keyof typeof Ep1ReadingMetric];

/** Geofence map draw interaction state. */
export const GeofenceDrawState = {
  Idle: "idle",
  PlacingCenter: "placing-center",
  PlacingRadius: "placing-radius",
} as const;
export type GeofenceDrawState =
  (typeof GeofenceDrawState)[keyof typeof GeofenceDrawState];

/** Kasa credentials resolution (no CLI path). */
export const KasaCredentialsSource = {
  Database: "database",
  Env: "env",
  None: "none",
} as const;
export type KasaCredentialsSource =
  (typeof KasaCredentialsSource)[keyof typeof KasaCredentialsSource];

/** Kasa PIR motion sensor range preset (python-kasa ``Motion.ranges``). */
export const KasaPirRange = {
  Custom: "Custom",
  Far: "Far",
  Mid: "Mid",
  Near: "Near",
} as const;
export type KasaPirRange = (typeof KasaPirRange)[keyof typeof KasaPirRange];

/** EP1 / Tailwind / Vizio token or PSK resolution (includes CLI). */
export const ManagedSecretSource = {
  Cli: "cli",
  Database: "database",
  Env: "env",
  None: "none",
} as const;
export type ManagedSecretSource =
  (typeof ManagedSecretSource)[keyof typeof ManagedSecretSource];

export type Ep1NoisePreSharedKeySource = ManagedSecretSource;
export type TailwindTokenSource = ManagedSecretSource;
export type VizioAuthSource = ManagedSecretSource;

/** My Tracks sync dialog target. */
export const MyTracksSyncKind = {
  Geofences: "geofences",
  Users: "users",
} as const;
export type MyTracksSyncKind =
  (typeof MyTracksSyncKind)[keyof typeof MyTracksSyncKind];

/** Per-device command when an automation rule fires. */
export const RuleActionType = {
  Close: "close",
  Open: "open",
  Pause: "pause",
  Resume: "resume",
  TurnOff: "turn_off",
  TurnOn: "turn_on",
} as const;
export type RuleActionType = (typeof RuleActionType)[keyof typeof RuleActionType];

/** Rule condition discriminant (``RuleConditionOut.type``). */
export const RuleConditionType = {
  AfterLocalTime: "after_local_time",
  AfterSunset: "after_sunset",
  All: "all",
  Any: "any",
  BeforeLocalTime: "before_local_time",
  BeforeSunrise: "before_sunrise",
  BeforeSunset: "before_sunset",
  Daylight: "daylight",
  DaysOfWeek: "days_of_week",
  DeviceNotManuallyOffWithin: "device_not_manually_off_within",
  DevicesAllInState: "devices_all_in_state",
  DevicesAnyInState: "devices_any_in_state",
  DevicesAnyInStateForS: "devices_any_in_state_for_s",
  DevicesAnyTransitionedToState: "devices_any_transitioned_to_state",
  Ep1ReadingCompare: "ep1_reading_compare",
  LocalTimeWindow: "local_time_window",
  UsersArrivedTogether: "users_arrived_together",
  UsersInsideGeofence: "users_inside_geofence",
  UsersInsideGeofenceForS: "users_inside_geofence_for_s",
  UsersMinDistanceFromHomeM: "users_min_distance_from_home_m",
  UsersOutsideGeofence: "users_outside_geofence",
  UsersOutsideGeofenceForS: "users_outside_geofence_for_s",
  UsersTogether: "users_together",
} as const;
export type RuleConditionType =
  (typeof RuleConditionType)[keyof typeof RuleConditionType];

/** Rule reference / validation issue kinds. */
export const RuleReferenceIssueKind = {
  DiscoveryPending: "discovery_pending",
  GeofenceEdgeGraceDisabled: "geofence_edge_grace_disabled",
  MissingNotificationEmail: "missing_notification_email",
  MissingSmtp: "missing_smtp",
  NonCanonicalDeviceId: "non_canonical_device_id",
  StaleDeviceDisplayName: "stale_device_display_name",
  UnknownDevice: "unknown_device",
  UnknownGeofence: "unknown_geofence",
  UnknownUser: "unknown_user",
  UnsupportedDeviceAction: "unsupported_device_action",
} as const;
export type RuleReferenceIssueKind =
  (typeof RuleReferenceIssueKind)[keyof typeof RuleReferenceIssueKind];

/** How a rule can be armed (``triggers`` entries). */
export const RuleTrigger = {
  DeviceState: "device_state",
  DwellSatisfied: "dwell_satisfied",
  EdgeTrue: "edge_true",
  Scheduled: "scheduled",
} as const;
export type RuleTrigger = (typeof RuleTrigger)[keyof typeof RuleTrigger];

/** Automations hub top-level tabs. */
export const RulesTabId = {
  Conditions: "conditions",
  Data: "data",
  Geofences: "geofences",
  Mail: "mail",
  Rules: "rules",
  Status: "status",
  Users: "users",
  Vacation: "vacation",
  Visitor: "visitor",
} as const;
export type RulesTabId = (typeof RulesTabId)[keyof typeof RulesTabId];

/** Why a rule's device action was skipped (``last_skip_reason`` on the rule status). */
export const RuleSkipReason = {
  ArrivalGrace: "arrival_grace",
  VacationMode: "vacation_mode",
  VisitorMode: "visitor_mode",
} as const;
export type RuleSkipReason = (typeof RuleSkipReason)[keyof typeof RuleSkipReason];

/** Chart time window for Automations → Data. */
export const SensorChartWindow = {
  Last5Minutes: "last_5_minutes",
  LastDay: "last_day",
  LastHour: "last_hour",
  LastMinute: "last_minute",
  LastWeek: "last_week",
} as const;
export type SensorChartWindow =
  (typeof SensorChartWindow)[keyof typeof SensorChartWindow];

/** Collectible sensor reading keys (EP1 v1). */
export const SensorCollectionKey = {
  HumidityPct: "humidity_pct",
  IlluminanceLx: "illuminance_lx",
  Occupancy: "occupancy",
  TemperatureC: "temperature_c",
} as const;
export type SensorCollectionKey =
  (typeof SensorCollectionKey)[keyof typeof SensorCollectionKey];

/** Sample interval presets (seconds) for Automations → Data. */
export const SensorCollectionIntervalS = {
  Five: 5,
  Fifteen: 15,
  FiveMinutes: 300,
  OneMinute: 60,
  Thirty: 30,
} as const;
export type SensorCollectionIntervalS =
  (typeof SensorCollectionIntervalS)[keyof typeof SensorCollectionIntervalS];

/**
 * Frequency select sentinel for Automations → Data when collection is off.
 * Not a real interval; maps to ``enabled=false`` on save.
 */
export const SensorCollectionFrequencyChoice = {
  DontCollect: "off",
} as const;
export type SensorCollectionFrequencyChoice =
  (typeof SensorCollectionFrequencyChoice)[keyof typeof SensorCollectionFrequencyChoice];

/** Fernet secrets-key resolution. */
export const SecretsKeySource = {
  Env: "env",
  File: "file",
  None: "none",
} as const;
export type SecretsKeySource =
  (typeof SecretsKeySource)[keyof typeof SecretsKeySource];

/** Where a Settings Test probe got credentials. */
export const SettingsCredentialsTestSource = {
  Cli: "cli",
  Database: "database",
  Env: "env",
  Form: "form",
} as const;
export type SettingsCredentialsTestSource =
  (typeof SettingsCredentialsTestSource)[keyof typeof SettingsCredentialsTestSource];

/** Settings hub tabs. */
export const SettingsTabId = {
  Discovery: "discovery",
  Ep1: "ep1",
  Kasa: "kasa",
  MyTracks: "my-tracks",
  Tailwind: "tailwind",
  Vizio: "vizio",
} as const;
export type SettingsTabId = (typeof SettingsTabId)[keyof typeof SettingsTabId];

/** Color-scheme preference (localStorage / ``prefers-color-scheme``). */
export const ThemePreference = {
  Dark: "dark",
  Light: "light",
} as const;
export type ThemePreference =
  (typeof ThemePreference)[keyof typeof ThemePreference];

/** Compact tile tone (CSS ``data-tone``). */
export const TileTone = {
  Active: "active",
  Inactive: "inactive",
  Unknown: "unknown",
} as const;
export type TileTone = (typeof TileTone)[keyof typeof TileTone];

/** Action / status toast variant. */
export const ToastVariant = {
  Error: "error",
  Info: "info",
  Success: "success",
} as const;
export type ToastVariant = (typeof ToastVariant)[keyof typeof ToastVariant];

/** Presence / location feed provenance on user location payloads. */
export const UserLocationSource = {
  MyTracks: "my-tracks",
} as const;
export type UserLocationSource =
  (typeof UserLocationSource)[keyof typeof UserLocationSource];

/** Vacation-mode Settings test email kind. */
export const VacationModeTestEmailKind = {
  Anomaly: "anomaly",
  Arm: "arm",
  Disarm: "disarm",
} as const;
export type VacationModeTestEmailKind =
  (typeof VacationModeTestEmailKind)[keyof typeof VacationModeTestEmailKind];
