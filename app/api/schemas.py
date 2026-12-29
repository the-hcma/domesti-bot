"""Pydantic models for the domesti HTTP API."""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal, Self

from pydantic import (
    BaseModel,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from app.cron_schedule import validate_schedule_cron_expression
from app.device_enums import (
    DeviceConditionState,
    DeviceFamilyId,
    DevicePresenceKind,
    Ep1BluetoothProxyState,
    Ep1CalibrationOffsetKind,
    Ep1OccupancyTuningKind,
    Ep1ReadingComparison,
    Ep1ReadingMetric,
    KasaPirRange,
    RuleDeviceActionType,
    RuleEvaluationOutcome,
    RuleReferenceIssueKind,
    RuleTrigger,
    SensorChartWindow,
    SensorCollectionKey,
    SettingsCredentialsTestSource,
    VacationModeTestEmailKind,
)
from app.presence_connection_type import normalize_presence_connection_type
from app.presence_wifi import normalize_wifi_bssid
from app.temperature_units import celsius_to_fahrenheit, fahrenheit_to_celsius
from app.visitor_device_keys import is_visitor_device_key

Ep1NoisePreSharedKeySourceOut = Literal["cli", "env", "database", "none"]
KasaCredentialsSourceOut = Literal["env", "database", "none"]
SecretsKeySourceOut = Literal["env", "file", "none"]
TailwindTokenSourceOut = Literal["cli", "env", "database", "none"]
VizioAuthSourceOut = Literal["cli", "env", "database", "none"]


# Request-only secret fields: ``writeOnly`` in the generated OpenAPI marks them as never returned, and
# ``repr=False`` keeps them out of ``repr()``, tracebacks and log lines (see docs/AGENTS.md, write-only secrets).
_WRITE_ONLY_SECRET: Final[dict[str, Any]] = {"writeOnly": True}


class CompletionAliasItem(BaseModel):
    """One tab-completion candidate for the remote CLI.

    ``display`` is the inserted text (``preferred_label (mac)``). ``matches`` are
    extra prefixes (raw MAC, preferred label, door index) that should complete
    to the same display so tab completion is never MAC-only when a name exists.
    """

    display: str
    matches: list[str] = Field(default_factory=list)


class CompletionAliasesOut(BaseModel):
    """Device name fragments for Tab completion in remote CLI mode.

    Breaking vs earlier ``list[str]`` lists: each field is now
    ``list[CompletionAliasItem]`` (``{display, matches}``). The in-repo
    remote CLI still accepts both shapes when talking to mixed servers.
    """

    switch: list[CompletionAliasItem] = Field(default_factory=list)
    sonos: list[CompletionAliasItem] = Field(default_factory=list)
    tailwind: list[CompletionAliasItem] = Field(default_factory=list)
    all_device_labels: list[CompletionAliasItem] = Field(default_factory=list)


class ExecuteLineIn(BaseModel):
    """One REPL line (same syntax as ``domesti_bot_cli``)."""

    line: str = Field(..., min_length=1, description="Full line, e.g. ``turn-off Kitchen``")


class ExecuteLineOut(BaseModel):
    """Captured stdout/stderr from executing that line (plain text, no TTY colors)."""

    stdout: str = ""
    stderr: str = ""
    error: str | None = Field(
        default=None,
        description="Set when the line could not run (e.g. unknown command, API-only restriction).",
    )


class MetaOut(BaseModel):
    """Build identity for the running server process (landing-page tooltip)."""

    version: str = Field(..., description="``project.version`` from ``pyproject.toml``.")
    commit: str = Field(
        ...,
        description=(
            "Short git SHA (``git rev-parse --short=12``) when available, else "
            "``GITHUB_SHA`` / ``DOMESTI_GIT_COMMIT`` truncated to 12 hex chars, else "
            "``unknown``."
        ),
    )


class UIOccupancyReadingsOut(BaseModel):
    """Environmental readings from an occupancy-family device (EP1).

    Units are fixed on the wire so clients need not guess. Absent or
    unavailable ESPHome entities are ``None``. Temperature is exposed in
    both Celsius and Fahrenheit; when only one is supplied the other is
    derived (EP1 sensors report °C).

    Nomenclature: room *occupancy* (mmWave / PIR), not My Tracks presence /
    user / location. The product name is Everything Presence One; the code
    kind and family slug stay ``occupancy`` / ``ep1``.
    """

    humidity_pct: float | None = Field(
        default=None,
        description="Relative humidity in percent (``%``).",
    )
    illuminance_lx: float | None = Field(
        default=None,
        description="Ambient illuminance in lux (``lx``).",
    )
    last_heard_at: float | None = Field(
        default=None,
        description=(
            "Unix epoch seconds of the last EP1 subscription activity "
            "(connect, ``subscribe_states`` callback, or quiet-room heartbeat). "
            "Not the same as “climate values changed”."
        ),
    )
    responding: bool = Field(
        default=False,
        description=(
            "True when ``last_heard_at`` is within ``EP1_HEADER_STALE_AFTER_S`` "
            "(three times the expected refresh period)."
        ),
    )
    temperature_c: float | None = Field(
        default=None,
        description="Air temperature in degrees Celsius (``°C``).",
    )
    temperature_f: float | None = Field(
        default=None,
        description=(
            "Air temperature in degrees Fahrenheit (``°F``). Derived from "
            "``temperature_c`` when omitted (and the reverse)."
        ),
    )

    @model_validator(mode="after")
    def _fill_missing_temperature_unit(self) -> Self:
        if self.temperature_c is None and self.temperature_f is not None:
            object.__setattr__(
                self,
                "temperature_c",
                fahrenheit_to_celsius(self.temperature_f),
            )
        if self.temperature_f is None and self.temperature_c is not None:
            object.__setattr__(
                self,
                "temperature_f",
                celsius_to_fahrenheit(self.temperature_c),
            )
        return self


class UISonosStreamFavoriteOut(BaseModel):
    """One configured Sonos radio stream favorite."""

    name: str = Field(..., description="Human-readable station label.")
    uri: str = Field(..., description="Direct HTTP(S) stream URI for ``play_uri``.")


class UIDeviceOut(BaseModel):
    """One tile on the landing page.

    Field semantics (the front-end renders the tile from these):

    * ``id``: stable per-family **canonical key** also used as
      ``ui_preferences.canonical_key``. Always the normalized MAC address
      (kasa / sonos / vizio / cast / hub MAC for Tailwind doors / EP1). Pair with
      ``family_id`` for cross-family uniqueness. Secondary transport ids
      (host, ``RINCON_…``, door id, Cast UUID) stay on the device objects
      for connection — they are not the durable UI id.
    * ``mac_address``: normalized MAC address (required). Matches ``id`` for
      single-endpoint devices; for multi-endpoint devices (e.g. Tailwind
      doors) ``id`` may be ``mac_address:door_id`` while ``mac_address`` is
      the hub MAC.
    * ``family_id``: matches the parent :class:`UIFamilyOut.id`. Repeated
      here so the UI can flatten the structure when needed (e.g. building a
      "global off" set without re-walking the tree).
    * ``label``: human-friendly display name (``preferred_label`` when set
      via ``set-display-name`` / discovery alias; never the raw MAC when a
      display name exists).
    * ``kind``: ``"switch"`` (kasa, future androidtv), ``"speaker"``
      (sonos), ``"door"`` (tailwind), or ``"occupancy"`` (ep1 room sensor).
      The UI uses this to pick tile iconography and which action verb to
      render. Occupancy is room occupancy, not My Tracks presence.
    * ``state``: family-specific cached state — ``"on"`` / ``"off"`` for
      switches; ``"playing"`` / ``"paused"`` for speakers; ``"open"`` /
      ``"closed"`` for doors; ``"occupied"`` / ``"clear"`` for occupancy.
      ``"unknown"`` covers transient cases (a Tailwind door reporting
      ``OPENING`` / ``CLOSING``, a Sonos speaker we haven't polled yet) so the
      UI never has to crash on unexpected payloads. ARP-visible devices whose
      protocol is silent also report ``unknown`` with ``unresponsive=true``.
    * ``unresponsive``: the MAC is still on the LAN (ARP) but SmartCast /
      Kasa / Sonos / EP1 control is not answering. Tiles should say the
      device is on the network but might be unresponsive.
    * ``occupancy_readings``: temperature / humidity / illuminance for
      ``kind=occupancy`` (null for other kinds). See
      :class:`UIOccupancyReadingsOut`.
    * ``exclude_from_global``: from the ``ui_preferences`` SQLite table.
      ``False`` (the default) means a global "turn off all" / "close all"
      action will operate on this device; ``True`` means it is skipped.
      Family-level bulk actions ignore this flag.
    * ``hide_on_mobile``: from the ``ui_preferences`` SQLite table.
      ``True`` means the compact (phone / tablet) layout should omit the
      tile client-side; the comfortable desktop layout still shows full
      controls. Bulk actions ignore this flag.
    * ``compact_icon``: stable key for compact mobile tile SVGs (``bulb``,
      ``outlet``, ``garage``, ``speaker``, …). Resolved server-side from
      label and, for Kasa, hardware model — not from TP-Link app rooms.
    """

    id: str = Field(
        ...,
        description="Stable canonical key within the family (MAC address, or MAC-rooted compound id).",
    )
    family_id: str = Field(..., description="Parent family id (e.g. ``kasa``).")
    label: str = Field(..., description="Human-friendly display name; falls back to ``id``.")
    kind: str = Field(
        ...,
        description="``switch``, ``speaker``, ``door``, or ``occupancy``.",
    )
    state: str = Field(
        ...,
        description=(
            "``on``/``off`` (switch), ``playing``/``paused`` (speaker), "
            "``open``/``closed`` (door), or ``occupied``/``clear`` (occupancy); "
            "``unknown`` for transient."
        ),
    )
    unresponsive: bool = Field(
        default=False,
        description=(
            "True when the MAC is still on the LAN but the device protocol "
            "is not answering (tile: on the network, but might be unresponsive)."
        ),
    )
    compact_icon: str = Field(
        ...,
        description="Icon key for saturated compact tiles (e.g. ``bulb``, ``garage``).",
    )
    mac_address: str = Field(
        ...,
        description="Normalized MAC address for the device (or hub, for multi-endpoint families).",
    )
    host: str | None = Field(
        default=None,
        description="Current IP address or hostname when known (LAN transport endpoint).",
    )
    identity_details: list[str] = Field(
        default_factory=list,
        description=(
            "Family-specific identity lines for hover tooltips / diagnostics "
            "(e.g. Sonos RINCON uid, Tailwind door index)."
        ),
    )
    exclude_from_global: bool = Field(
        default=False,
        description="True → skip this device on global turn-off/close-all.",
    )
    hide_on_mobile: bool = Field(
        default=False,
        description="True → omit this tile on the compact (phone / tablet) layout.",
    )
    occupancy_readings: UIOccupancyReadingsOut | None = Field(
        default=None,
        description=("Temperature / humidity / illuminance for ``kind=occupancy``; null for other kinds."),
    )
    stream_favorites: list[UISonosStreamFavoriteOut] = Field(
        default_factory=list,
        description=(
            "Configured radio streams for Sonos speakers (empty for other families). "
            "Resume uses ``favorite_index`` into this list."
        ),
    )


class UIFamilyOut(BaseModel):
    """A row of tiles in the UI (one per device family).

    ``color`` is a CSS-compatible string (currently a hex literal) used as
    the tile background tint. Owned by the server so the same color renders
    consistently across the web UI, future native UI, and any embeds.
    Empty families are not emitted by ``GET /v1/ui/state`` (the user opted
    out via ``--no-tailwind`` etc., so there is nothing to render).
    """

    id: str = Field(..., description="Family slug (``kasa`` / ``sonos`` / ``tailwind`` / future ``androidtv``).")
    label: str = Field(..., description="Human-facing family name.")
    color: str = Field(..., description="CSS color (hex, e.g. ``#3B82F6``).")
    devices: list[UIDeviceOut] = Field(default_factory=list)


class UIOperatorAlertOut(BaseModel):
    """Dismissible operator alert surfaced above the device tile grid."""

    message: str = Field(..., description="Human-readable failure detail.")
    reason_code: str = Field(
        ...,
        description="Stable machine-readable code (e.g. ``smtp_delivery_failed``).",
    )
    recorded_at: float = Field(
        ...,
        description="Unix epoch seconds when the alert was recorded.",
    )


class UIPresenceNoticeOut(BaseModel):
    """A device that stopped responding (asks what to do) or that answers again."""

    device_id: str = Field(..., description="Normalized MAC address of the device.")
    family_id: str = Field(..., description="Device family, e.g. ``kasa``.")
    host: str | None = Field(default=None, description="Last known LAN address, when there is one.")
    kind: DevicePresenceKind = Field(..., description="``disappeared`` asks for a decision; ``reappeared`` informs.")
    label: str = Field(..., description="Human-facing device name.")
    message: str = Field(..., description="Human-readable notice text.")
    notice_id: str = Field(..., description="Opaque id used by the ``/v1/ui/presence`` actions.")
    recorded_at: float = Field(..., description="Unix epoch seconds when the notice was raised.")


class UIPresenceActionOut(BaseModel):
    """Echo of a ``/v1/ui/presence`` action."""

    device_id: str
    family_id: str
    label: str
    notice_id: str


class UIVisitorModeOut(BaseModel):
    """Visitor mode summary carried by ``GET /v1/ui/state`` for the header, banner and phone brand mark."""

    enabled: bool = Field(default=False, description="True while visitor mode is on.")
    protected_device_count: int = Field(
        default=0,
        ge=0,
        description="Devices in the live roster that automations will not turn off, pause or close.",
    )


class UIStateOut(BaseModel):
    """Top-level payload for ``GET /v1/ui/state``.

    ``families`` is ordered for deterministic UI rendering: ``kasa``, then
    ``sonos``, ``vizio``, and ``tailwind`` (garage doors last). Empty
    families are omitted.
    """

    families: list[UIFamilyOut] = Field(default_factory=list)
    operator_alert: UIOperatorAlertOut | None = Field(
        default=None,
        description="Persistent operator alert (e.g. SMTP notification failure).",
    )
    presence_notices: list[UIPresenceNoticeOut] = Field(
        default_factory=list,
        description="Devices that stopped responding (awaiting a decision) or answer again, oldest first.",
    )
    visitor_mode: UIVisitorModeOut = Field(
        default_factory=UIVisitorModeOut,
        description="Visitor mode switch and how many devices it protects.",
    )


class UIBulkActionOut(BaseModel):
    """Result of a *family-level* bulk action (kasa-all-off / tailwind-close-all).

    Family endpoints return device ids as plain strings because every entry
    is implicitly scoped to the URL's family. ``affected`` lists only
    devices that were not already in the target state (off / paused /
    closed) and were commanded. ``skipped`` is always empty in practice
    (family bulks ignore ``exclude_from_global``); kept in the signature
    so callers don't have to special-case the return shape.
    """

    affected: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)


class UIGlobalBulkActionItem(BaseModel):
    """One entry in ``UIGlobalBulkActionOut`` — needs ``family_id`` since the
    global bulk action spans multiple families."""

    family_id: str
    device_id: str


class UIGlobalBulkActionOut(BaseModel):
    """Result of ``POST /v1/ui/global/bulk-off``.

    Mixes kasa hosts, Sonos speaker UIDs, and tailwind door ids; the
    ``family_id`` field disambiguates them. ``affected`` lists only
    devices that were commanded because they were not already off,
    paused, or closed. ``skipped`` collects every device with
    ``exclude_from_global=True``. Devices already in the target state
    are omitted from both lists.
    """

    affected: list[UIGlobalBulkActionItem] = Field(default_factory=list)
    skipped: list[UIGlobalBulkActionItem] = Field(default_factory=list)


class UIDeviceActionOut(BaseModel):
    """One refreshed :class:`UIDeviceOut` after a single-device action.

    The endpoint reads the device's cached state *after* the action so the
    UI can flip the toggle to its new position without re-fetching the
    full ``GET /v1/ui/state``.
    """

    device: UIDeviceOut


class UIPowerSetIn(BaseModel):
    """Body for ``POST /v1/ui/kasa/devices/{device_id}/toggle``."""

    on: bool = Field(..., description="``True`` → turn on; ``False`` → turn off.")


class UISonosSetIn(BaseModel):
    """Body for ``POST /v1/ui/sonos/zones/{device_id}/toggle``."""

    playing: bool = Field(
        ...,
        description="``True`` → resume (play); ``False`` → pause.",
    )
    favorite_index: int = Field(
        default=0,
        ge=0,
        description=(
            "When ``playing`` is ``True``, which configured stream favorite to "
            "play (``0`` = first entry in ``domesti-bot.config.json``)."
        ),
    )


class UIPreferenceIn(BaseModel):
    """Body for ``PUT /v1/ui/preferences/{family_id}/{device_id}``."""

    exclude_from_global: bool = Field(
        ...,
        description="``True`` excludes the device from any future global bulk action.",
    )
    hide_on_mobile: bool = Field(
        ...,
        description=(
            "``True`` hides the tile on the compact (phone / tablet) layout; "
            "the comfortable desktop layout still shows it."
        ),
    )


class UIPreferenceOut(BaseModel):
    """Confirmation echo of a write to ``ui_preferences``."""

    family_id: str
    device_id: str
    exclude_from_global: bool
    hide_on_mobile: bool


class SmtpConfigIn(BaseModel):
    """SMTP settings payload (password optional on update)."""

    from_address: str = Field(..., min_length=1)
    from_display_name: str = Field(
        default="",
        description="Inbox display name. Empty uses Domesti Bot (<host>).",
    )
    host: str = Field(..., min_length=1)
    mail_domain: str = Field(..., min_length=1)
    password: str | None = Field(
        default=None,
        description="Null keeps the stored password on update.",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )
    port: int = Field(..., ge=1, le=65535)
    username: str = Field(default="")


class SmtpConfigOut(BaseModel):
    """Stored SMTP settings without the password."""

    from_address: str
    from_display_name: str
    host: str
    last_test_recipient: str | None
    mail_domain: str
    password_configured: bool
    port: int
    username: str


class SmtpTestEmailIn(SmtpConfigIn):
    """Transient SMTP settings plus a test recipient."""

    to_address: str = Field(..., min_length=1)


class SmtpTestEmailOut(BaseModel):
    """Result of a test email attempt."""

    message: str
    ok: bool


class KasaCredentialsSetIn(BaseModel):
    """Body for ``PUT /v1/settings/kasa-credentials`` (the password is write-only and never returned).

    Omit a field to keep its stored value, so the email can change without re-entering the password.
    """

    password: str | None = Field(
        default=None,
        min_length=1,
        max_length=256,
        description="Kasa/Tapo account password for KLAP LAN auth; omit to keep the stored password.",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )
    username: str | None = Field(
        default=None,
        min_length=1,
        max_length=256,
        description="Kasa/Tapo account email for KLAP LAN auth; omit to keep the stored email.",
    )

    @model_validator(mode="after")
    def _require_a_field(self) -> Self:
        if self.password is None and self.username is None:
            raise ValueError("Expected a username or a password to update, got neither")
        return self


class KasaCredentialsSetOut(BaseModel):
    """Confirmation after persisting encrypted Kasa credentials."""

    configured: bool = Field(
        ...,
        description="True when credentials are now available (env or database).",
    )
    restart_required: bool = Field(
        ...,
        description=("True when the running server could not hot-reload Kasa discovery after this change."),
    )
    source: KasaCredentialsSourceOut = Field(
        ...,
        description="Where active credentials are read from after this request.",
    )


class KasaCredentialsSettingsOut(BaseModel):
    """Kasa credential status (password returned when stored in the database)."""

    configured: bool = Field(
        ...,
        description="True when environment or encrypted database provides credentials.",
    )
    hosts_requiring_klap_auth: list[str] = Field(
        default_factory=list,
        description=(
            "Hosts known to need account credentials for KLAP (anonymous LAN "
            "devices are omitted so credentials are not applied to them)."
        ),
    )
    password_stored: bool = Field(
        ...,
        description="True when an encrypted password row exists.",
    )
    secrets_key_configured: bool = Field(
        ...,
        description="True when a valid Fernet key is available.",
    )
    secrets_key_source: SecretsKeySourceOut = Field(
        ...,
        description="``env`` → ``DOMESTI_BOT_SECRETS_KEY``; ``file`` → ``domesti-bot.config.json``.",
    )
    skipped_auth_hosts: list[str] = Field(
        default_factory=list,
        description="Hosts skipped on the last Kasa fetch due to KLAP AuthenticationError.",
    )
    source: KasaCredentialsSourceOut = Field(
        ...,
        description="Active source: ``env`` → ``KASA_USERNAME``/``KASA_PASSWORD``, ``database`` → encrypted SQLite.",
    )
    stored_in_database: bool = Field(
        ...,
        description="True when both encrypted username and password rows exist.",
    )
    updated_at: float | None = Field(
        default=None,
        description="Epoch seconds the stored credentials were last written; ``None`` when none are stored.",
    )
    stored_username: str | None = Field(
        default=None,
        description=(
            "Account email when stored in the database. An identifier, not a secret: shown so the operator "
            "can tell which account is configured. The password is write-only and never returned."
        ),
    )


class KasaCredentialsTestIn(BaseModel):
    """Optional form overrides for ``POST /v1/settings/kasa-credentials/test``."""

    password: str | None = Field(
        default=None,
        max_length=256,
        description="Account password override; omit to use the stored password (it is write-only and never returned).",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )
    username: str | None = Field(
        default=None,
        max_length=256,
        description="Account email override; omit to use the stored email.",
    )


class KasaDeviceSettingsOut(BaseModel):
    """One motion-capable Kasa switch selectable in Settings → Kasa."""

    device_id: str = Field(..., description="Normalized MAC address.")
    display_label: str = Field(
        ...,
        description="Human-visible ``preferred_label (mac)`` for dropdown labels.",
    )
    display_name: str | None = Field(default=None, description="Preferred label without MAC.")
    host: str = Field(..., description="LAN host / IP for the switch.")
    model: str | None = Field(default=None, description="Vendor model string when known (e.g. KS200M(US)).")


class KasaDevicesSettingsOut(BaseModel):
    """Motion-capable Kasa devices for Settings → Kasa Target device."""

    devices: list[KasaDeviceSettingsOut] = Field(
        default_factory=list,
        description="Live switches that expose the python-kasa motion module, sorted by display label.",
    )


class KasaAmbientBrightnessPresetOut(BaseModel):
    """One device-defined ambient brightness-limit preset (``level_array`` entry)."""

    name: str = Field(..., description="Vendor preset label (for example cloudy, dawn, custom).")
    value: int = Field(..., description="Brightness-limit value for this preset.")


class KasaMotionTuningOut(BaseModel):
    """PIR / ambient config + live sensors for one Kasa Settings target."""

    adc_max: int | None = Field(
        default=None,
        description="Motion ADC maximum (debug; from PIR config).",
    )
    adc_mid: int | None = Field(
        default=None,
        description="Motion ADC midpoint / zero point (debug).",
    )
    adc_min: int | None = Field(
        default=None,
        description="Motion ADC minimum (debug; from PIR config).",
    )
    adc_value: int | None = Field(
        default=None,
        description="Live Motion ADC reading (debug; polled snapshot).",
    )
    ambient_available: bool = Field(
        ...,
        description="True when the device exposes the ambient (LAS) module.",
    )
    ambient_brightness_limit: int | None = Field(
        default=None,
        description=(
            "Ambient darkness cutoff for motion-when-dark gating. The room counts as "
            "dark enough when the live ``ambient_light`` reading is at or below this "
            "limit. Lower values need a darker room; higher values arm in brighter "
            "conditions. Minimum 0."
        ),
    )
    ambient_brightness_limit_presets: list[KasaAmbientBrightnessPresetOut] = Field(
        default_factory=list,
        description=(
            "Device-defined named presets (for example cloudy, dawn) mapping to "
            "``ambient_brightness_limit`` values on the same scale."
        ),
    )
    ambient_light: int | None = Field(
        default=None,
        description=(
            "Live ambient light sensor reading when ambient is available; higher "
            "means a brighter room (compare against ``ambient_brightness_limit``)."
        ),
    )
    ambient_light_enabled: bool | None = Field(
        default=None,
        description="Ambient light gate enable; null when ambient module is absent.",
    )
    device_id: str = Field(..., description="Normalized MAC address.")
    display_label: str = Field(
        ...,
        description="Human-visible ``preferred_label (mac)`` for the target device.",
    )
    display_name: str | None = Field(default=None, description="Preferred label without MAC.")
    host: str = Field(..., description="LAN host used for this snapshot.")
    inactivity_timeout_ms: int = Field(
        ...,
        description=(
            "Linger after last motion in milliseconds (device ``cold_time``). "
            "Higher values keep the relay on longer; lower values turn off sooner."
        ),
        ge=0,
    )
    knobs_confirmed: bool = Field(
        default=True,
        description=(
            "True when written config values were observed to stick after Apply; "
            "False when the post-write re-read did not match the request."
        ),
    )
    model: str | None = Field(default=None, description="Vendor model string when known.")
    pir_enabled: bool = Field(..., description="PIR motion detection enable.")
    pir_percent: float | None = Field(
        default=None,
        description="Live PIR percentile sensor (ADC-derived; polled snapshot).",
    )
    pir_range: KasaPirRange = Field(
        ...,
        description=(
            "PIR detection distance preset (Near / Mid / Far / Custom). On "
            "KS200M-class switches, TP-Link documents Near at about 5 ft, Mid "
            "at about 15 ft, and Far at about 25 ft. Far covers the largest area; "
            "Near ignores distant movement."
        ),
    )
    pir_range_choices: list[KasaPirRange] = Field(
        ...,
        description="Range presets supported by this device.",
    )
    pir_threshold: int = Field(
        ...,
        description=(
            "PIR sensitivity 0-100 (Custom range). Higher values trip on smaller "
            "movements; lower values need a stronger signal. 100 is most sensitive."
        ),
    )
    pir_triggered: bool = Field(
        ...,
        description="Live PIR triggered sensor (polled ADC snapshot; short motion can be missed).",
    )
    pir_value: int | None = Field(
        default=None,
        description="Live signed PIR value derived from ADC (debug; polled snapshot).",
    )


class KasaMotionTuningSetIn(BaseModel):
    """Body for ``PUT /v1/settings/kasa/devices/{device_id}/motion-tuning``.

    Omitted fields are left unchanged on the device.
    """

    ambient_brightness_limit: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Ambient darkness cutoff for motion-when-dark gating. Lower values need "
            "a darker room; higher values arm in brighter conditions. See "
            "``ambient_brightness_limit_presets`` for device-defined values."
        ),
    )
    ambient_light_enabled: bool | None = Field(
        default=None,
        description="Enable or disable ambient light gating (requires ambient module).",
    )
    inactivity_timeout_ms: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Linger after motion in milliseconds (device ``cold_time``). Higher "
            "keeps the relay on longer; lower turns off sooner. Smart Control "
            "rules in the Kasa app can overwrite this."
        ),
    )
    pir_enabled: bool | None = Field(default=None, description="Enable or disable PIR.")
    pir_range: KasaPirRange | None = Field(
        default=None,
        description=(
            "PIR detection distance preset (Near / Mid / Far / Custom). Far covers "
            "the largest area; Near ignores distant movement. Exact distances are "
            "device-specific."
        ),
    )
    pir_threshold: int | None = Field(
        default=None,
        ge=0,
        le=100,
        description=(
            "PIR sensitivity 0-100. Higher trips on smaller movements; lower needs "
            "a stronger signal. Writes Custom range on the device."
        ),
    )


class DiscoveryDeviceOut(BaseModel):
    """A device newly admitted (or listed) during discovery refresh."""

    device_id: str = Field(..., description="Stable device id (usually a MAC address).")
    display: str = Field(
        ...,
        description="Human-readable ``preferred_label (mac)`` via format_device_display.",
    )
    preferred_label: str = Field(..., description="Preferred display label for the device.")


class DiscoveryFamilyRefreshOut(BaseModel):
    """Per-family result from ``POST /v1/settings/discovery/refresh``."""

    device_count: int = Field(..., description="Device count after rediscover (0 when skipped/failed).")
    devices: list[DiscoveryDeviceOut] = Field(
        default_factory=list,
        description="Full device roster after rediscover (empty when skipped).",
    )
    error: str | None = Field(default=None, description="Error text when rediscover failed.")
    family_id: str = Field(..., description="Family slug (androidtv, ep1, gotailwind, kasa, sonos, vizio).")
    label: str = Field(..., description="Human-readable family label.")
    new_devices: list[DiscoveryDeviceOut] = Field(
        default_factory=list,
        description="Devices admitted during this refresh that were not present before.",
    )
    ok: bool = Field(..., description="True when rediscover completed without error.")
    skip_detail: str | None = Field(
        default=None,
        description="Why the family was skipped (for example not loaded).",
    )
    skipped: bool = Field(..., description="True when the family manager was not loaded.")
    source: str | None = Field(
        default=None,
        description="``cache`` or ``discovery`` after rediscover when the family reports it.",
    )


class DiscoveryFamilyStatusOut(BaseModel):
    """Per-family live status for ``GET /v1/settings/discovery``."""

    available: bool = Field(
        ...,
        description=("True when the family manager is loaded and its in-memory roster is readable (fetch completed)."),
    )
    device_count: int = Field(..., description="Current in-memory device count.")
    devices: list[DiscoveryDeviceOut] = Field(
        default_factory=list,
        description="Known devices in this family (``preferred_label (mac)`` display).",
    )
    family_id: str = Field(..., description="Family slug (androidtv, ep1, gotailwind, kasa, sonos, vizio).")
    label: str = Field(..., description="Human-readable family label.")
    last_discovery_source: str | None = Field(
        default=None,
        description="``cache`` or ``discovery`` from the last fetch/rediscover when known.",
    )


class DiscoveryRefreshOut(BaseModel):
    """Result of ``POST /v1/settings/discovery/refresh``."""

    families: list[DiscoveryFamilyRefreshOut] = Field(
        ...,
        description="Per-family rediscover outcomes in stable family order.",
    )
    new_devices: list[DiscoveryDeviceOut] = Field(
        default_factory=list,
        description="All newly admitted devices across families.",
    )


class DiscoverySettingsOut(BaseModel):
    """``GET /v1/settings/discovery`` — live roster status without running rediscover."""

    families: list[DiscoveryFamilyStatusOut] = Field(
        ...,
        description="Per-family availability, counts, and last discovery source.",
    )


class Ep1BleAdvertisementSampleOut(BaseModel):
    """One BLE advertisement sample from an EP1 bluetooth proxy listen."""

    address: str = Field(..., description="BLE device address (colon-separated hex).")
    address_type: int | str | None = Field(
        default=None,
        description="Advertisement address type from ESPHome when present.",
    )
    data_length: int | None = Field(
        default=None,
        description="Advertisement payload length in bytes when known.",
    )
    known_test_beacon_label: str | None = Field(
        default=None,
        description="Operator label when ``address`` matches a known test beacon MAC.",
    )
    rssi: int | None = Field(default=None, description="Received signal strength (dBm) when known.")


class Ep1BluetoothProxyOut(BaseModel):
    """``bluetooth_proxy`` select snapshot for one EP1 Settings target."""

    available: bool = Field(
        ...,
        description="False when the firmware does not expose the ``bluetooth_proxy`` select.",
    )
    device_id: str = Field(..., description="Normalized MAC address.")
    display_label: str = Field(
        ...,
        description="Human-visible ``preferred_label (mac)`` for the target device.",
    )
    display_name: str | None = Field(default=None, description="Preferred label without MAC.")
    host: str = Field(..., description="ESPHome API host used for this snapshot.")
    options: list[str] = Field(
        default_factory=list,
        description="Select options from firmware (typically ``Disabled`` / ``Enabled``).",
    )
    port: int = Field(..., description="ESPHome API port (default 6053).")
    state: Ep1BluetoothProxyState | None = Field(
        default=None,
        description="Current ``bluetooth_proxy`` value when the select entity exists.",
    )


class Ep1BluetoothProxySetIn(BaseModel):
    """Body for ``PUT /v1/settings/ep1/devices/{device_id}/bluetooth-proxy``."""

    enabled: bool = Field(..., description="True to set ``Enabled``; false for ``Disabled``.")


class Ep1BluetoothProxyTestIn(BaseModel):
    """Body for ``POST /v1/settings/ep1/devices/{device_id}/bluetooth-proxy/test``."""

    duration_s: float | None = Field(
        default=None,
        gt=0,
        le=60,
        allow_inf_nan=False,
        description="Listen window in seconds; server default when omitted.",
    )
    enable_if_needed: bool = Field(
        default=True,
        description="When true, enable ``bluetooth_proxy`` before listening if currently Disabled.",
    )


class Ep1BluetoothProxyTestOut(BaseModel):
    """Outcome of an EP1 bluetooth proxy Enable-and-Test listen."""

    detail: str = Field(..., description="Human-readable probe summary.")
    devices: list[Ep1BleAdvertisementSampleOut] = Field(
        default_factory=list,
        description="Unique BLE addresses heard during the listen window (strongest RSSI kept).",
    )
    duration_s: float = Field(..., description="Actual listen duration in seconds.")
    ok: bool = Field(
        ...,
        description="True when the probe completed; false only on connection/entity failures (HTTP 502).",
    )
    proxy_state: Ep1BluetoothProxyState | None = Field(
        default=None,
        description="``bluetooth_proxy`` value after any enable step.",
    )
    proxy_was_enabled: bool = Field(
        ...,
        description="True when ``bluetooth_proxy`` was already Enabled before the test started.",
    )


class Ep1CalibrationOffsetFieldOut(BaseModel):
    """One climate / light calibration offset from the EP1 ESPHome number entity."""

    available: bool = Field(
        ...,
        description="False when the firmware does not expose this offset number.",
    )
    kind: Ep1CalibrationOffsetKind = Field(
        ...,
        description="Offset kind matching ``Ep1CalibrationOffsetKind``.",
    )
    max_value: float | None = Field(default=None, description="Firmware maximum (inclusive).")
    min_value: float | None = Field(default=None, description="Firmware minimum (inclusive).")
    reading: float | None = Field(
        default=None,
        description="Live sensor reading after the offset is applied (``%``, ``lx``, or ``°C``).",
    )
    step: float | None = Field(default=None, description="Firmware step size.")
    unit: str | None = Field(default=None, description="Unit of the offset number (``%``, ``lx``, ``°C``).")
    value: float | None = Field(default=None, description="Current offset value on the device.")


class Ep1CalibrationOut(BaseModel):
    """Calibration snapshot for one EP1 Settings target."""

    device_id: str = Field(..., description="Normalized MAC address.")
    display_label: str = Field(
        ...,
        description="Human-visible ``preferred_label (mac)`` for the target device.",
    )
    display_name: str | None = Field(default=None, description="Preferred label without MAC.")
    host: str = Field(..., description="ESPHome API host used for this snapshot.")
    humidity: Ep1CalibrationOffsetFieldOut = Field(..., description="Humidity offset (``%``).")
    illuminance: Ep1CalibrationOffsetFieldOut = Field(..., description="Illuminance offset (``lx``).")
    offsets_confirmed: bool = Field(
        default=True,
        description=(
            "True when written offset numbers were observed to stick after Apply; "
            "False when the post-write number wait timed out (device may still update later)."
        ),
    )
    port: int = Field(..., description="ESPHome API port (default 6053).")
    readings_refreshed: bool = Field(
        default=True,
        description=(
            "True when linked sensor readings were observed to change after an Apply write; "
            "False when the post-write sensor wait timed out or could not be verified "
            "(offsets may still have stuck)."
        ),
    )
    temperature: Ep1CalibrationOffsetFieldOut = Field(..., description="Temperature offset (``°C``).")


class Ep1CalibrationSetIn(BaseModel):
    """Body for ``PUT /v1/settings/ep1/devices/{device_id}/calibration``.

    Omitted fields are left unchanged on the device.
    """

    humidity_offset: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Humidity offset in percent (stock firmware −50…50, step 0.1).",
    )
    illuminance_offset: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Illuminance offset in lux (stock firmware −50…50, step 1).",
    )
    temperature_offset: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Temperature offset in °C (stock firmware −20…20, step 0.1).",
    )


class Ep1OccupancyTuningFieldOut(BaseModel):
    """One mmWave occupancy tuning number from the EP1 ESPHome entity."""

    available: bool = Field(
        ...,
        description="False when the firmware does not expose this number entity.",
    )
    kind: Ep1OccupancyTuningKind = Field(
        ...,
        description="Knob kind matching ``Ep1OccupancyTuningKind``.",
    )
    max_value: float | None = Field(default=None, description="Firmware maximum (inclusive).")
    min_value: float | None = Field(default=None, description="Firmware minimum (inclusive).")
    step: float | None = Field(default=None, description="Firmware step size.")
    unit: str | None = Field(default=None, description="Unit of the number (``m``, ``seconds``, …).")
    value: float | None = Field(default=None, description="Current value on the device.")


class Ep1OccupancyTuningOut(BaseModel):
    """mmWave occupancy tuning snapshot for one EP1 Settings target."""

    device_id: str = Field(..., description="Normalized MAC address.")
    display_label: str = Field(
        ...,
        description="Human-visible ``preferred_label (mac)`` for the target device.",
    )
    display_name: str | None = Field(default=None, description="Preferred label without MAC.")
    distance_applied: bool = Field(
        default=False,
        description=(
            "True when this response followed an Apply that pressed firmware ``Set Distance`` "
            "(after min/max distance writes)."
        ),
    )
    host: str = Field(..., description="ESPHome API host used for this snapshot.")
    knobs_confirmed: bool = Field(
        default=True,
        description=(
            "True when written number values were observed to stick after Apply; "
            "False when the post-write number wait timed out."
        ),
    )
    max_distance: Ep1OccupancyTuningFieldOut = Field(
        ...,
        description="Maximum detection distance (SEN0609; meters).",
    )
    min_distance: Ep1OccupancyTuningFieldOut = Field(
        ...,
        description="Minimum detection distance (SEN0609; meters).",
    )
    off_latency: Ep1OccupancyTuningFieldOut = Field(
        ...,
        description="Delay before clearing mmWave presence (seconds).",
    )
    on_latency: Ep1OccupancyTuningFieldOut = Field(
        ...,
        description="Delay before reporting mmWave presence (seconds).",
    )
    port: int = Field(..., description="ESPHome API port (default 6053).")
    sensitivity_applied: bool = Field(
        default=False,
        description=(
            "True when this response followed an Apply that pressed firmware ``Set Sensitivity`` "
            "(after trigger/sustain sensitivity writes)."
        ),
    )
    sustain_sensitivity: Ep1OccupancyTuningFieldOut = Field(
        ...,
        description="Sustain / occupancy sensitivity (0–9; SEN0395 single sensitivity maps here).",
    )
    trigger_distance: Ep1OccupancyTuningFieldOut = Field(
        ...,
        description="Initial trigger distance (SEN0609; meters).",
    )
    trigger_sensitivity: Ep1OccupancyTuningFieldOut = Field(
        ...,
        description="Trigger sensitivity for initial motion (SEN0609; 0–9).",
    )


class Ep1OccupancyTuningSetIn(BaseModel):
    """Body for ``PUT /v1/settings/ep1/devices/{device_id}/occupancy-tuning``.

    Omitted fields are left unchanged on the device.
    """

    max_distance: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Maximum detection distance in meters (SEN0609; requires Set Distance).",
    )
    min_distance: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Minimum detection distance in meters (SEN0609; requires Set Distance).",
    )
    off_latency: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="mmWave off latency in seconds.",
    )
    on_latency: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="mmWave on latency in seconds.",
    )
    sustain_sensitivity: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Sustain sensitivity 0–9 (SEN0609 requires Set Sensitivity).",
    )
    trigger_distance: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Trigger distance in meters (SEN0609).",
    )
    trigger_sensitivity: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Trigger sensitivity 0–9 (SEN0609 requires Set Sensitivity).",
    )


class Ep1DeviceSettingsOut(BaseModel):
    """One EP1 selectable as Settings Target device."""

    device_id: str = Field(..., description="Normalized MAC address.")
    display_label: str = Field(
        ...,
        description="Human-visible ``preferred_label (mac)`` for dropdown labels.",
    )
    display_name: str | None = Field(default=None, description="Preferred label without MAC.")
    host: str = Field(..., description="Cached / live ESPHome API host.")
    port: int = Field(..., description="ESPHome API port.")


class Ep1DevicesSettingsOut(BaseModel):
    """Known EP1 devices for Settings → EP1 Target device."""

    devices: list[Ep1DeviceSettingsOut] = Field(
        default_factory=list,
        description="Discovered / cached EP1 sensors, sorted by display label.",
    )


class Ep1NoisePreSharedKeySetIn(BaseModel):
    """Body for ``PUT /v1/settings/ep1-noise-psk``.

    The Noise pre-shared key (PSK) is never returned on GET unless stored.
    """

    noise_psk: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description=("ESPHome API Noise pre-shared key (PSK), base64, for Everything Presence One."),
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )


class Ep1NoisePreSharedKeySetOut(BaseModel):
    """Confirmation after persisting an encrypted EP1 Noise pre-shared key (PSK)."""

    configured: bool = Field(
        ...,
        description=("True when a Noise pre-shared key (PSK) is now available (env, CLI, or database)."),
    )
    source: Ep1NoisePreSharedKeySourceOut = Field(
        ...,
        description="Where the active Noise pre-shared key (PSK) is read from after this request.",
    )
    restart_required: bool = Field(
        ...,
        description=(
            "True when the running server must restart (or rediscover) before "
            "EP1 sensors appear if they were previously skipped."
        ),
    )


class Ep1NoisePreSharedKeySettingsOut(BaseModel):
    """EP1 Noise pre-shared key (PSK) status."""

    configured: bool = Field(
        ...,
        description=("True when CLI, environment, or encrypted database provides a Noise pre-shared key (PSK)."),
    )
    source: Ep1NoisePreSharedKeySourceOut = Field(
        ...,
        description=(
            "Active source: ``cli`` → ``--ep1-noise-psk``, ``env`` → ``EP1_NOISE_PSK``, "
            "``database`` → encrypted SQLite row."
        ),
    )
    secrets_key_configured: bool = Field(
        ...,
        description="True when a valid Fernet key is available.",
    )
    secrets_key_source: SecretsKeySourceOut = Field(
        ...,
        description="Where the Fernet key was loaded from.",
    )
    stored_in_database: bool = Field(
        ...,
        description="True when an encrypted ``ep1_noise_psk`` row exists.",
    )
    updated_at: float | None = Field(
        default=None,
        description=(
            "Epoch seconds the stored Noise pre-shared key was last written; ``None`` when none is stored. The key "
            "itself is write-only and never returned."
        ),
    )


class Ep1NoisePreSharedKeyTestIn(BaseModel):
    """Optional form overrides for ``POST /v1/settings/ep1-noise-psk/test``."""

    device_id: str | None = Field(
        default=None,
        description="Target EP1 MAC from Settings → Target device (preferred over ``host``).",
    )
    host: str | None = Field(
        default=None,
        description="Legacy host override (optional ``:port``); ignored when ``device_id`` is set.",
    )
    noise_psk: str | None = Field(
        default=None,
        description="Override Noise pre-shared key (PSK) for this probe only.",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )


class TailwindHubInfoOut(BaseModel):
    """GoTailwind hub hardware identity captured on the last successful connect."""

    device_id: str | None = Field(
        default=None,
        description="Raw controller device id (``dev_id``); ``None`` when not connected.",
    )
    firmware_version: str | None = Field(
        default=None,
        description="Controller firmware version (``fw_ver``); ``None`` when not connected.",
    )
    host: str | None = Field(
        default=None,
        description="HTTP host used for the last successful connect; ``None`` when not connected.",
    )
    hub_mac: str | None = Field(
        default=None,
        description="Normalized hub MAC address; ``None`` when not connected.",
    )
    number_of_doors: int | None = Field(
        default=None,
        description="Door count the controller reported; ``None`` when not connected.",
    )
    product: str | None = Field(
        default=None,
        description="Hub model / product string (e.g. ``iQ3``); ``None`` when not connected.",
    )
    protocol_version: str | None = Field(
        default=None,
        description="Tailwind local API protocol version (``proto_ver``); ``None`` when not connected.",
    )
    reachable: bool = Field(
        ...,
        description=(
            "True when GoTailwind discovery succeeded and the running manager holds live hub "
            "metadata. False when no token is configured or discovery failed / is still pending."
        ),
    )


class TailwindTokenSetIn(BaseModel):
    """Body for ``PUT /v1/settings/tailwind-token`` (token is never returned)."""

    token: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="GoTailwind Local Control Key (six-digit code from the Tailwind dashboard).",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )


class TailwindTokenSetOut(BaseModel):
    """Confirmation after persisting an encrypted Tailwind token."""

    configured: bool = Field(
        ...,
        description="True when a token is now available (env, CLI, or database).",
    )
    source: TailwindTokenSourceOut = Field(
        ...,
        description="Where the active token is read from after this request.",
    )
    restart_required: bool = Field(
        ...,
        description=(
            "True when the running server must restart (or rediscover) before "
            "GoTailwind doors appear if they were previously skipped."
        ),
    )


class TailwindTokenSettingsOut(BaseModel):
    """Tailwind credential status (no secret material)."""

    configured: bool = Field(
        ...,
        description="True when CLI, environment, or encrypted database provides a token.",
    )
    source: TailwindTokenSourceOut = Field(
        ...,
        description=(
            "Active source: ``cli`` → ``--tailwind-token``, ``env`` → ``TAILWIND_TOKEN``, "
            "``database`` → encrypted SQLite row."
        ),
    )
    secrets_key_configured: bool = Field(
        ...,
        description="True when a valid Fernet key is available (environment or ``domesti-bot.config.json``).",
    )
    secrets_key_source: SecretsKeySourceOut = Field(
        ...,
        description="``env`` → ``DOMESTI_BOT_SECRETS_KEY``; ``file`` → ``domesti-bot.config.json`` at repo root.",
    )
    stored_in_database: bool = Field(
        ...,
        description="True when an encrypted ``tailwind_token`` row exists (may be overridden by env/CLI).",
    )
    updated_at: float | None = Field(
        default=None,
        description=(
            "Epoch seconds the stored token was last written; ``None`` when none is stored. The token itself is "
            "write-only and never returned."
        ),
    )


class TailwindTokenTestIn(BaseModel):
    """Optional form overrides for ``POST /v1/settings/tailwind-token/test``."""

    host: str | None = Field(
        default=None,
        max_length=256,
        description="Controller host override; when omitted, cache / env / mDNS is used.",
    )
    token: str | None = Field(
        default=None,
        max_length=64,
        description="Local Control Key override; when omitted, CLI / env / database is used.",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )


class GeofenceOut(BaseModel):
    """Automation geofence definition."""

    center_lat: float
    center_lon: float
    enabled: bool
    geofence_id: str
    label: str
    owntracks_rid: str | None = None
    radius_m: int


class LocationHistoryRetentionIn(BaseModel):
    """Location-history retention policy for my-tracks pairing."""

    max_age_hours: float = Field(default=24.0, gt=0)
    min_keep_count: int = Field(default=20, ge=1)
    unlimited: bool = False


class LocationHistoryRetentionOut(BaseModel):
    """Effective location-history retention policy."""

    max_age_hours: float
    min_keep_count: int
    unlimited: bool


class LocationRequestRateLimitsOut(BaseModel):
    """my-tracks location-request cooldowns cached after pair/re-pair."""

    device_cooldown_seconds: int
    user_cooldown_seconds: int
    user_cooldown_seconds_by_reason: dict[str, int] | None = None


class MyTracksCredentialsTestIn(BaseModel):
    """Body for ``POST /v1/settings/my-tracks/test`` (password is never stored)."""

    domain: str | None = Field(
        default=None,
        max_length=512,
        description="My Tracks domain override; when omitted, stored settings are used.",
    )
    password: str = Field(
        ...,
        min_length=1,
        max_length=256,
        description="Admin password for a one-shot authenticated read (never stored).",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )
    username: str | None = Field(
        default=None,
        max_length=256,
        description="Admin username override; when omitted, stored settings are used.",
    )


class MyTracksLocationMonitoringIn(BaseModel):
    """Body for updating proactive location monitoring settings."""

    approach_distance_m: int = Field(ge=50, le=10_000)


class MyTracksLocationMonitoringOut(BaseModel):
    """Proactive location monitoring settings for my-tracks integration."""

    approach_distance_m: int
    approach_request_interval_s: float


class MyTracksGeofencesSyncOut(BaseModel):
    """Result of a geofence sync pull from My Tracks."""

    geofence_count: int
    last_synced_at: str | None
    source: Literal["my-tracks"] = "my-tracks"


class MyTracksLocationUpdatesIn(BaseModel):
    """Body for ``PATCH /v1/settings/my-tracks/location-updates``."""

    accepted: bool
    password: str | None = Field(default=None, repr=False, json_schema_extra=_WRITE_ONLY_SECRET)


class MyTracksLocationUpdatesOut(BaseModel):
    """Result of toggling whether domesti-bot accepts live location relays."""

    accepted: bool
    mytracks_location_updates_enabled: bool | None = None


class MyTracksPairIn(BaseModel):
    """Body for ``POST /v1/settings/my-tracks/pair``."""

    domain: str = Field(..., min_length=1)
    location_history_retention: LocationHistoryRetentionIn = Field(default_factory=LocationHistoryRetentionIn)
    password: str = Field(..., min_length=1, repr=False, json_schema_extra=_WRITE_ONLY_SECRET)
    username: str = Field(..., min_length=1)


class MyTracksPairStatusOut(BaseModel):
    """Pairing status for domesti-bot ↔ my-tracks integration."""

    domain: str
    domesti_public_base_url: str | None = None
    last_pair_error: str | None = None
    last_verify_at: str | None = None
    last_verify_ok: bool | None = None
    location_history_retention: LocationHistoryRetentionOut
    location_updates_accepted: bool = True
    mytracks_location_updates_enabled: bool | None = None
    mytracks_location_request_rate_limits: LocationRequestRateLimitsOut | None = None
    mytracks_remote_request_location_enabled: bool | None = None
    paired_at: str | None = None
    user_location_test_url: str | None = None
    user_location_update_url: str | None = None
    relay_key_configured: bool = False
    transport_warnings: list[str] = Field(
        default_factory=list,
        description=(
            "Plain-HTTP warnings for the pairing addresses: HTTP on the local network (allowed; the relay keys are "
            "not encrypted there) or a stored public HTTP address (re-pair with https)."
        ),
    )
    relay_pairing_state: str = Field(
        default="none",
        description=(
            "``none``, ``active``, or the stage of a pairing in progress: ``staged``, ``probing`` or "
            "``activating`` (activation sent, My Tracks has not confirmed it yet)."
        ),
    )
    relay_previous_key_expires_at: float | None = Field(
        default=None,
        description=(
            "Epoch seconds the previous inbound relay key stops working (a short grace after a protocol 2 "
            "activation); ``None`` when no previous key is still accepted."
        ),
    )
    relay_protocol_version: int = Field(
        default=1,
        description="1: one shared key for both directions; 2: a key per direction with a verifier-only inbound key.",
    )
    require_relay_protocol_2: bool = Field(
        default=False,
        description="When true, pairing refuses to fall back to protocol 1 if My Tracks does not support protocol 2.",
    )
    relay_key_updated_at: float | None = Field(
        default=None,
        description=(
            "Epoch seconds the relay key was generated at pairing; ``None`` when none is stored. The key itself is "
            "never returned: it is delivered to my-tracks automatically, and re-pairing replaces it."
        ),
    )
    username: str


class MyTracksRelayProtocolIn(BaseModel):
    """``PATCH /v1/settings/my-tracks/relay-protocol`` body."""

    require_protocol_2: bool


class MyTracksReconcileIn(BaseModel):
    """``POST /v1/settings/my-tracks/pair/reconcile`` body: the My Tracks admin session to settle with."""

    password: str = Field(..., min_length=1, repr=False, json_schema_extra=_WRITE_ONLY_SECRET)
    username: str | None = None


class MyTracksReconcileOut(BaseModel):
    """Result of settling a pairing left ``activating``."""

    result: str = Field(description="``none``, ``promoted``, ``aborted`` or ``unconfirmed``.")
    status: MyTracksPairStatusOut | None = None


class MyTracksUsersSyncOut(BaseModel):
    """Result of a user roster sync pull from My Tracks."""

    last_synced_at: str | None
    user_count: int
    source: Literal["my-tracks"] = "my-tracks"
    webhook_ready: bool = True


class MyTracksSettingsIn(BaseModel):
    """Body for ``PUT /v1/settings/my-tracks``."""

    domain: str = Field(..., min_length=1)
    username: str = Field(..., min_length=1)


class MyTracksSettingsOut(BaseModel):
    """Stored My Tracks connection settings."""

    domain: str
    username: str


class MyTracksSyncIn(BaseModel):
    """Admin credentials for a one-shot sync request (password is never stored)."""

    password: str = Field(..., min_length=1, repr=False, json_schema_extra=_WRITE_ONLY_SECRET)
    username: str | None = None


class UserOut(BaseModel):
    """Automation user roster row."""

    display_name: str
    enabled: bool
    first_name: str
    home_wifi_bssid: str | None = None
    home_wifi_ssid: str | None = None
    is_household: bool = False
    last_name: str
    tracking_device_label: str
    user_id: str


class ObservedWifiNetworkOut(BaseModel):
    """Distinct WiFi network observed in a user's location history."""

    last_seen_at: str
    wifi_bssid: str
    wifi_ssid: str


class UserHomeWifiIn(BaseModel):
    """Operator-selected home WiFi SSID for one user."""

    wifi_ssid: str | None = None

    @field_validator("wifi_ssid", mode="before")
    @classmethod
    def _normalize_home_wifi_ssid(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(
                f"Expected str or None for wifi_ssid, got {type(value).__name__}",
            )
        trimmed = value.strip()
        if trimmed == "":
            return None
        return trimmed


class UserHouseholdIn(BaseModel):
    """Mark whether a roster user is part of the household."""

    is_household: bool


class UserLocationOut(BaseModel):
    """Latest known GPS location for a user."""

    accuracy_m: int | None
    battery_level: int | None = None
    connection_type: str | None = None
    fix_at: str
    fix_source: str | None = None
    lat: float
    lon: float
    reported_at: str
    source: str | None = None
    trigger: str | None = None
    wifi_bssid: str | None = None
    wifi_ssid: str | None = None


class LocationUpdateWebhookIn(BaseModel):
    """Live or test location-update payload from my-tracks."""

    accuracy_m: int | None = None
    altitude_m: float | None = None
    battery_level: int | None = None
    battery_status: int | None = None
    connection_type: str | None = Field(
        default=None,
        max_length=1,
        description=(
            "OwnTracks conn: w=WiFi, m=mobile/cell, o=no network at publish "
            "(OwnTracks offline/queued waypoint — not “user away from home”)"
        ),
    )
    course: float | None = None
    device_id: str | None = None
    fix_source: str | None = Field(
        default=None,
        description="OwnTracks positioning source (not the relay ``source`` field).",
    )
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    monitoring_mode: int | None = None
    mqtt_user: str | None = None
    owntracks_created_at: str | None = None
    owntracks_message_id: str | None = None
    received_at: str | None = None
    reported_at: str | None = None
    source: str | None = None
    timestamp: str = Field(..., min_length=1)
    tracker_id: str | None = None
    trigger: str | None = None
    user_id: str = Field(..., min_length=1)
    velocity_kmh: float | None = None
    vertical_accuracy_m: float | None = None
    wifi_bssid: str | None = None
    wifi_ssid: str | None = None

    @field_validator("connection_type", mode="before")
    @classmethod
    def _normalize_connection_type(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(
                f"Expected str or None for connection_type, got {type(value).__name__}",
            )
        if value.strip() == "":
            return None
        normalized = normalize_presence_connection_type(value)
        if normalized is None:
            raise ValueError(
                "Expected OwnTracks conn code w, m, or o",
            )
        return normalized

    @field_validator("user_id", mode="before")
    @classmethod
    def _normalize_user_id(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError(
                f"Expected str for user_id, got {type(value).__name__}",
            )
        trimmed = value.strip()
        if trimmed == "":
            raise ValueError("Expected non-empty user_id, got blank value")
        return trimmed

    @field_validator("wifi_bssid", mode="before")
    @classmethod
    def _normalize_wifi_bssid(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(
                f"Expected str or None for wifi_bssid, got {type(value).__name__}",
            )
        return normalize_wifi_bssid(value)


class UserStatusOut(UserOut):
    """User roster row plus live presence fields."""

    age_seconds: int | None = None
    inside_geofence_ids: list[str] = Field(default_factory=list)
    last_location: UserLocationOut | None = None


class AfterLocalTimeCondition(BaseModel):
    type: Literal["after_local_time"]
    time_hhmm: str


class AfterSunsetCondition(BaseModel):
    type: Literal["after_sunset"]
    offset_minutes: int
    window_end: Literal["midnight"] | None = None


class AllConditionsCondition(BaseModel):
    type: Literal["all"]
    conditions: list["RuleConditionOut"]


class AnyConditionsCondition(BaseModel):
    type: Literal["any"]
    conditions: list["RuleConditionOut"]


class BeforeLocalTimeCondition(BaseModel):
    type: Literal["before_local_time"]
    time_hhmm: str


class BeforeSunriseCondition(BaseModel):
    type: Literal["before_sunrise"]
    offset_minutes: int
    window_start: Literal["midnight"] | None = None


class BeforeSunsetCondition(BaseModel):
    """True from sunrise through ``sunset + offset_minutes`` (daylight hours only)."""

    type: Literal["before_sunset"]
    offset_minutes: int
    window_start: Literal["sunrise"] | None = None


class DaysOfWeekCondition(BaseModel):
    type: Literal["days_of_week"]
    days: list[int]


class DaylightCondition(BaseModel):
    type: Literal["daylight"]


class RuleConditionDeviceRefOut(BaseModel):
    """One device reference inside a device-state rule condition."""

    device_id: str
    display_name: str | None = Field(
        default=None,
        description=(
            "Non-authoritative friendly name snapshot for humans and UI warnings. "
            "``device_id`` (MAC) remains the authoritative identity."
        ),
    )
    family_id: DeviceFamilyId


class DeviceNotManuallyOffWithinCondition(BaseModel):
    """True unless a person turned the device off through the UI or CLI in the last ``window_s``.

    Only turn-offs issued by a person through domesti-bot count; rule actions,
    bulk "turn everything off" and changes made outside domesti-bot (wall
    switch, vendor app) do not. Kasa only for now: that is the only family
    whose UI and CLI turn-offs are recorded.
    """

    type: Literal["device_not_manually_off_within"]
    device: RuleConditionDeviceRefOut
    window_s: int = Field(ge=1)

    @model_validator(mode="after")
    def _require_kasa_device_family(self) -> Self:
        if self.device.family_id != DeviceFamilyId.KASA:
            raise ValueError(
                f"Expected device.family_id {DeviceFamilyId.KASA.value!r} for "
                f"device_not_manually_off_within, got {self.device.family_id.value!r}"
            )
        return self


class DevicesAllInStateCondition(BaseModel):
    """True when every listed device currently matches ``state``."""

    type: Literal["devices_all_in_state"]
    devices: list[RuleConditionDeviceRefOut] = Field(min_length=1)
    state: DeviceConditionState


class DevicesAnyInStateCondition(BaseModel):
    """True when any listed device currently matches ``state``."""

    type: Literal["devices_any_in_state"]
    devices: list[RuleConditionDeviceRefOut] = Field(min_length=1)
    state: DeviceConditionState


class DevicesAnyInStateForSCondition(BaseModel):
    """True when any listed device has continuously matched ``state`` for N seconds."""

    type: Literal["devices_any_in_state_for_s"]
    devices: list[RuleConditionDeviceRefOut] = Field(min_length=1)
    min_duration_s: int = Field(ge=1)
    state: DeviceConditionState


class DevicesAnyTransitionedToStateCondition(BaseModel):
    """True only while handling a listed device's change into ``state``.

    Edge-only: met when a ``device_state`` pass was woken by one of ``devices``
    moving from the opposite state into ``state`` (for example off → on, as
    observed by the device's polling watcher). The first reading after a
    restart, a change from or to an unknown reading, and scheduled or
    window-open passes never satisfy it. A rule carrying it must use only the
    ``device_state`` trigger and keep it at the top level of ``conditions.all``.
    """

    type: Literal["devices_any_transitioned_to_state"]
    devices: list[RuleConditionDeviceRefOut] = Field(min_length=1)
    state: DeviceConditionState


class Ep1ReadingCompareCondition(BaseModel):
    """True when one EP1 metric is above or below ``threshold`` (instant).

    Units are fixed on the wire: ``temperature_c`` (°C), ``humidity_pct`` (%),
    ``illuminance_lx`` (lx). Authoring is JSON-only for now (no Automations UI).
    """

    type: Literal["ep1_reading_compare"]
    comparison: Ep1ReadingComparison
    device: RuleConditionDeviceRefOut
    metric: Ep1ReadingMetric
    threshold: float

    @model_validator(mode="after")
    def _require_ep1_device_family(self) -> Self:
        if self.device.family_id != DeviceFamilyId.EP1:
            raise ValueError(
                f"Expected device.family_id {DeviceFamilyId.EP1.value!r} for "
                f"ep1_reading_compare, got {self.device.family_id.value!r}"
            )
        return self


class LocalTimeWindowCondition(BaseModel):
    type: Literal["local_time_window"]
    end_hhmm: str
    start_hhmm: str

    @model_validator(mode="after")
    def _require_nonempty_window(self) -> Self:
        # Half-open [start, end) — equal bounds are never open (dead rule).
        if self.start_hhmm == self.end_hhmm:
            raise ValueError(
                "Expected local_time_window start_hhmm != end_hhmm (half-open window)",
            )
        return self

    @field_validator("end_hhmm", "start_hhmm", mode="before")
    @classmethod
    def _require_valid_hhmm(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError(
                f"Expected HH:MM string for local_time_window, got {type(value).__name__}",
            )
        trimmed = value.strip()
        parts = trimmed.split(":")
        if len(parts) != 2:
            raise ValueError(
                "Expected HH:MM for local_time_window",
            )
        try:
            hour = int(parts[0])
            minute = int(parts[1])
        except ValueError as exc:
            raise ValueError(
                "Expected HH:MM for local_time_window",
            ) from exc
        if hour < 0 or hour > 23 or minute < 0 or minute > 59:
            raise ValueError(
                "Expected HH:MM in 00:00–23:59 for local_time_window",
            )
        return f"{hour:02d}:{minute:02d}"


class UsersArrivedTogetherCondition(BaseModel):
    """True when every listed user is inside the geofence and they entered within ``max_gap_s`` of each other.

    "Entered" is each user's recorded inside-since time for the geofence, so
    someone who has been home for hours never counts as arriving together with
    a person who has just walked in.
    """

    type: Literal["users_arrived_together"]
    geofence_id: str
    max_gap_s: int = Field(default=60, ge=1, le=3600)
    user_ids: list[str] = Field(min_length=2)

    @field_validator("user_ids")
    @classmethod
    def _require_distinct_user_ids(cls, value: list[str]) -> list[str]:
        distinct = {user_id.strip().lower() for user_id in value}
        if len(distinct) != len(value):
            raise ValueError(
                f"Expected {len(value)} distinct user_ids (ignoring case and surrounding spaces), got {len(distinct)}",
            )
        return value


class UsersInsideGeofenceCondition(BaseModel):
    type: Literal["users_inside_geofence"]
    geofence_id: str
    user_ids: list[str] = Field(min_length=1)


class UsersInsideGeofenceForSCondition(BaseModel):
    """True once every listed user has been inside for ``min_inside_s`` (and, if set, no longer than ``max_inside_s``).

    ``max_inside_s`` bounds the window so that a rule meant for a fresh arrival
    cannot fire for someone who has been inside for hours.
    """

    type: Literal["users_inside_geofence_for_s"]
    geofence_id: str
    max_inside_s: int | None = Field(default=None, ge=1)
    min_inside_s: int = Field(ge=1)
    user_ids: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _require_window_longer_than_minimum(self) -> Self:
        if self.max_inside_s is not None and self.max_inside_s <= self.min_inside_s:
            raise ValueError(
                f"Expected max_inside_s greater than min_inside_s ({self.min_inside_s}), got {self.max_inside_s}",
            )
        return self


class UsersMinDistanceFromHomeMCondition(BaseModel):
    """True when every listed user has a usable location at least ``min_distance_m`` from home."""

    type: Literal["users_min_distance_from_home_m"]
    min_distance_m: float = Field(gt=0)
    user_ids: list[str] = Field(min_length=1)


class UsersOutsideGeofenceCondition(BaseModel):
    type: Literal["users_outside_geofence"]
    geofence_id: str
    user_ids: list[str] = Field(min_length=1)


class UsersOutsideGeofenceForSCondition(BaseModel):
    type: Literal["users_outside_geofence_for_s"]
    geofence_id: str
    min_outside_s: int = Field(ge=1)
    user_ids: list[str] = Field(min_length=1)


class UsersTogetherCondition(BaseModel):
    """Confidence that the listed users have been travelling together (``app.users_together``).

    The users' recent tracks are interpolated to common instants and compared
    over the last 1, 5 and 10 minutes. With ``expected`` true the condition is
    met when the confidence and the last minute both reach ``min_confidence``;
    with ``expected`` false it is met when both are at most ``1 - min_confidence``
    (clearly apart). In between, and whenever there is too little good data, it
    is unmet either way, so a rule never acts on a guess.
    """

    type: Literal["users_together"]
    expected: bool = True
    far_m: float = Field(default=150.0, gt=0, le=10_000, allow_inf_nan=False)
    min_confidence: float = Field(default=0.8, gt=0.5, le=1.0, allow_inf_nan=False)
    near_m: float = Field(default=30.0, ge=0, le=10_000, allow_inf_nan=False)
    user_ids: list[str] = Field(min_length=2)

    @field_validator("user_ids")
    @classmethod
    def _require_distinct_user_ids(cls, value: list[str]) -> list[str]:
        distinct = {user_id.strip().lower() for user_id in value}
        if len(distinct) != len(value):
            raise ValueError(
                f"Expected {len(value)} distinct user_ids (ignoring case and surrounding spaces), got {len(distinct)}",
            )
        return value

    @model_validator(mode="after")
    def _require_far_beyond_near(self) -> Self:
        if self.far_m <= self.near_m:
            raise ValueError(f"Expected near_m < far_m, got near_m={self.near_m} far_m={self.far_m}")
        return self


_LEGACY_DEVICE_CONDITION_TYPE_TO_IN_STATE: dict[str, tuple[str, DeviceConditionState]] = {
    "devices_all_on": ("devices_all_in_state", DeviceConditionState.ON),
    "devices_any_off": ("devices_any_in_state", DeviceConditionState.OFF),
    "devices_any_on": ("devices_any_in_state", DeviceConditionState.ON),
    "devices_any_open": ("devices_any_in_state", DeviceConditionState.OPEN),
}


def _rewrite_legacy_device_condition_dicts(node: Any) -> Any:
    """Rewrite retired ``devices_any_on`` / ``*_off`` / ``*_open`` / ``devices_all_on`` JSON."""
    if isinstance(node, list):
        return [_rewrite_legacy_device_condition_dicts(item) for item in node]
    if not isinstance(node, dict):
        return node
    condition_type = node.get("type")
    if condition_type in _LEGACY_DEVICE_CONDITION_TYPE_TO_IN_STATE:
        new_type, state = _LEGACY_DEVICE_CONDITION_TYPE_TO_IN_STATE[condition_type]
        rewritten = dict(node)
        rewritten["type"] = new_type
        rewritten["state"] = state.value
        return rewritten
    if condition_type in ("all", "any"):
        children = node.get("conditions")
        if isinstance(children, list):
            rewritten = dict(node)
            rewritten["conditions"] = _rewrite_legacy_device_condition_dicts(children)
            return rewritten
    return node


RuleConditionOut = Annotated[
    AfterLocalTimeCondition
    | AfterSunsetCondition
    | AllConditionsCondition
    | AnyConditionsCondition
    | BeforeLocalTimeCondition
    | BeforeSunriseCondition
    | BeforeSunsetCondition
    | DaylightCondition
    | DaysOfWeekCondition
    | DeviceNotManuallyOffWithinCondition
    | DevicesAllInStateCondition
    | DevicesAnyInStateCondition
    | DevicesAnyInStateForSCondition
    | DevicesAnyTransitionedToStateCondition
    | Ep1ReadingCompareCondition
    | LocalTimeWindowCondition
    | UsersArrivedTogetherCondition
    | UsersInsideGeofenceCondition
    | UsersInsideGeofenceForSCondition
    | UsersMinDistanceFromHomeMCondition
    | UsersOutsideGeofenceCondition
    | UsersOutsideGeofenceForSCondition
    | UsersTogetherCondition,
    Field(discriminator="type"),
]


class RuleConditionsOut(BaseModel):
    all: list[RuleConditionOut]

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_device_condition_types(cls, data: Any) -> Any:
        """Load-time aliases for retired devices_any_on / off / open and devices_all_on."""
        if not isinstance(data, dict):
            return data
        rewritten = dict(data)
        conditions = rewritten.get("all")
        if conditions is not None:
            rewritten["all"] = _rewrite_legacy_device_condition_dicts(conditions)
        return rewritten


class RuleConditionStatusOut(BaseModel):
    """One evaluated condition row for the Automations Status tab."""

    condition: RuleConditionOut
    detail: str
    label: str
    met: bool


class RuleDeviceActionOut(BaseModel):
    action: RuleDeviceActionType
    delay_s: int | None = Field(
        default=None,
        ge=0,
        le=86_400,
        description=(
            "Seconds after rule fire before this action runs; omit or 0 = immediate. "
            "Pending delayed actions are persisted in SQLite so they survive a "
            "process restart; they are cancelled if the rule is deleted or disabled "
            "before the delay elapses."
        ),
    )
    device_id: str
    display_name: str | None = Field(
        default=None,
        description=(
            "Non-authoritative friendly name snapshot for humans and UI warnings. "
            "``device_id`` (MAC) remains the authoritative identity."
        ),
    )
    family_id: DeviceFamilyId


class RuleOut(BaseModel):
    """One automation rule from ``automation-rules.json``."""

    accuracy_edge_grace_s: int = Field(
        default=120,
        ge=0,
        description=(
            "When a geofence edge matches but GPS accuracy fails "
            "``min_location_accuracy_m``, retry firing for this many seconds "
            "on subsequent location updates once accuracy improves. "
            "Set to ``0`` to disable."
        ),
    )
    conditions: RuleConditionsOut
    cooldown_s: int
    device_actions: list[RuleDeviceActionOut]
    dry_run: bool = Field(
        default=False,
        description=(
            "When true, the rule evaluates and fires as usual but runs no device "
            "action: the notification email lists what it would have done. "
            "Requires ``notify_on_fire`` so the dry run is visible."
        ),
    )
    enabled: bool
    fire_once_per_local_day: bool = Field(
        default=False,
        description=("When true, fire at most once per local calendar day (timezone from settings_location)."),
    )
    id: str
    ignore_expected_device_changes: bool = Field(
        default=False,
        description=(
            "When true, ``device_state`` bool wakes skip fire while a live "
            "``expected_device_change`` mark covers the waking device "
            "(UI or rule action). Default false preserves existing behavior."
        ),
    )
    label: str
    min_location_accuracy_m: int
    notification_emails: list[str] = Field(
        default_factory=list,
        description="Recipients when notify_on_fire is true.",
    )
    notify_on_fire: bool
    run_during_vacation: bool = Field(
        default=False,
        description=(
            "While the vacation-mode latch is armed, a rule with a turn-on, resume or open device action "
            "is skipped (``skipped reason=vacation_mode``) so nothing comes on in an empty house. "
            "Set true for a rule that must still run while away. Rules with only off-direction "
            "actions, or none (alerts), ``dry_run`` rules, and rules woken by someone entering the home "
            "geofence always run."
        ),
    )
    schedule_cron: str | None = Field(
        default=None,
        description=(
            "5-field cron expression (minute hour day month weekday). "
            "Required when ``triggers`` includes ``scheduled`` unless an "
            "astronomical anchor is configured; timezone from settings_location."
        ),
    )
    triggers: list[RuleTrigger] = Field(min_length=1)

    @field_validator("accuracy_edge_grace_s", mode="before")
    @classmethod
    def _coerce_accuracy_edge_grace_s(cls, value: Any) -> Any:
        if value is None:
            return 0
        return value

    @model_validator(mode="before")
    @classmethod
    def _migrate_notification_email(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if "notification_emails" in data:
            return data
        legacy = data.get("notification_email")
        if legacy is None:
            return data
        migrated = dict(data)
        text = str(legacy).strip()
        migrated["notification_emails"] = [text] if text else []
        migrated.pop("notification_email", None)
        return migrated

    @model_validator(mode="before")
    @classmethod
    def _reject_legacy_trigger_field(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if "trigger" in data:
            raise ValueError(
                "Expected triggers list, got legacy trigger field",
            )
        return data

    @model_validator(mode="after")
    def _require_notification_for_dry_run(self) -> Self:
        if self.dry_run and not self.notify_on_fire:
            raise ValueError(
                "Expected notify_on_fire true for a dry_run rule (the email is the only output), got false",
            )
        if self.dry_run and not any(email.strip() for email in self.notification_emails):
            raise ValueError(
                "Expected at least one notification_emails recipient for a dry_run rule, got none",
            )
        return self

    @model_validator(mode="after")
    def _validate_trigger_fields(self) -> Self:
        from app.astronomical_schedule import extract_astronomical_anchor
        from app.rule_conditions import (
            iter_device_dwell_for_s_conditions,
            iter_dwell_for_s_conditions,
        )
        from app.rule_validation import collect_rule_device_refs

        trigger_set = set(self.triggers)
        has_device_state = RuleTrigger.DEVICE_STATE in trigger_set
        has_dwell_satisfied = RuleTrigger.DWELL_SATISFIED in trigger_set
        has_edge_true = RuleTrigger.EDGE_TRUE in trigger_set
        has_scheduled = RuleTrigger.SCHEDULED in trigger_set
        cron = (self.schedule_cron or "").strip()
        _reject_invalid_device_transition_conditions(self)
        if has_device_state and not collect_rule_device_refs(self):
            raise ValueError("device_state rules must reference at least one device in conditions")
        if has_dwell_satisfied and not (
            iter_dwell_for_s_conditions(self.conditions.all) or iter_device_dwell_for_s_conditions(self.conditions.all)
        ):
            raise ValueError(
                "dwell_satisfied rules must include a geofence or device dwell "
                "condition (*_for_s / devices_any_in_state_for_s)"
            )
        if not has_scheduled and cron != "":
            raise ValueError("schedule_cron is only allowed when triggers includes scheduled")
        if not has_scheduled:
            self.schedule_cron = None
            if not rule_has_device_transition_condition(self):
                # An edge-only transition rule has no eligibility wake (see
                # uses_local_time_window_eligibility_wake), so an ``any`` of
                # windows is allowed there for "this window or that one". Top-level
                # windows are still AND-ed, so two of them stay rejected below.
                _reject_nested_local_time_windows(self.conditions.all)
            _reject_multiple_top_level_local_time_windows_for_eligibility(self)
            has_astronomical = any(
                condition.type in ("after_sunset", "before_sunrise", "before_sunset")
                for condition in self.conditions.all
            )
            # Walk the whole tree so a transition rule's permitted ``any`` of
            # windows still conflicts with a top-level sun anchor.
            has_local_time_window = _condition_tree_contains_local_time_window(self.conditions.all)
            if (has_device_state or has_dwell_satisfied) and has_astronomical and has_local_time_window:
                raise ValueError(
                    "Expected at most one eligibility window "
                    "(after_sunset/before_sunrise/before_sunset or local_time_window), got both"
                )
            if has_device_state:
                return self
            return self

        _reject_nested_local_time_windows(self.conditions.all)
        anchor = extract_astronomical_anchor(self)
        astronomical_count = sum(
            1
            for condition in self.conditions.all
            if condition.type in ("after_sunset", "before_sunrise", "before_sunset")
        )
        if astronomical_count > 1:
            raise ValueError(
                "scheduled rules may include at most one top-level after_sunset, "
                "before_sunrise, or before_sunset condition"
            )
        if has_edge_true:
            if not self.fire_once_per_local_day:
                raise ValueError(
                    "rules with both edge_true and scheduled triggers must set fire_once_per_local_day=true"
                )
            if anchor is None:
                raise ValueError(
                    "rules with both edge_true and scheduled triggers require a top-level "
                    "after_sunset, before_sunrise, or before_sunset condition"
                )
            if cron != "":
                raise ValueError("rules with both edge_true and scheduled triggers do not allow schedule_cron")
            self.schedule_cron = None
            return self

        if cron != "":
            validate_schedule_cron_expression(cron)
            self.schedule_cron = cron
            return self
        if anchor is not None:
            self.schedule_cron = None
            return self
        raise ValueError(
            "scheduled rules require schedule_cron or a top-level "
            "after_sunset / before_sunrise / before_sunset condition"
        )


def _condition_tree_contains_device_transition(conditions: list[RuleConditionOut]) -> bool:
    for condition in conditions:
        if isinstance(condition, DevicesAnyTransitionedToStateCondition):
            return True
        if isinstance(condition, AllConditionsCondition | AnyConditionsCondition):
            if _condition_tree_contains_device_transition(condition.conditions):
                return True
    return False


def _condition_tree_contains_local_time_window(conditions: list[RuleConditionOut]) -> bool:
    for condition in conditions:
        if isinstance(condition, LocalTimeWindowCondition):
            return True
        if isinstance(condition, AllConditionsCondition | AnyConditionsCondition):
            if _condition_tree_contains_local_time_window(condition.conditions):
                return True
    return False


def _reject_invalid_device_transition_conditions(rule: RuleOut) -> None:
    """Keep ``devices_any_transitioned_to_state`` on edge-only ``device_state`` rules."""
    for condition in rule.conditions.all:
        if isinstance(condition, AllConditionsCondition | AnyConditionsCondition):
            if _condition_tree_contains_device_transition(condition.conditions):
                raise ValueError(
                    "Expected devices_any_transitioned_to_state at top-level conditions.all, got nested under all/any"
                )
    top_level = sum(
        1 for condition in rule.conditions.all if isinstance(condition, DevicesAnyTransitionedToStateCondition)
    )
    if top_level == 0:
        return
    if top_level > 1:
        raise ValueError(
            f"Expected at most one devices_any_transitioned_to_state condition, got {top_level}",
        )
    if set(rule.triggers) != {RuleTrigger.DEVICE_STATE}:
        trigger_values = ", ".join(sorted(trigger.value for trigger in set(rule.triggers)))
        raise ValueError(
            "Expected only the device_state trigger on a rule with devices_any_transitioned_to_state, "
            f"got {trigger_values}"
        )


def _reject_multiple_top_level_local_time_windows_for_eligibility(rule: RuleOut) -> None:
    """Reject 2+ top-level windows when device_state/dwell would use eligibility wakes."""
    if RuleTrigger.SCHEDULED in rule.triggers:
        return
    if RuleTrigger.DEVICE_STATE not in rule.triggers and RuleTrigger.DWELL_SATISFIED not in rule.triggers:
        return
    if (rule.schedule_cron or "").strip() != "":
        return
    top_level = sum(1 for condition in rule.conditions.all if isinstance(condition, LocalTimeWindowCondition))
    if top_level > 1:
        raise ValueError(
            "Expected at most one top-level local_time_window for device_state/dwell "
            f"eligibility wakes, got {top_level}"
        )


def _reject_nested_local_time_windows(conditions: list[RuleConditionOut]) -> None:
    """Reject ``local_time_window`` nested under ``all`` / ``any`` groups."""
    for condition in conditions:
        if isinstance(condition, AllConditionsCondition | AnyConditionsCondition):
            if _condition_tree_contains_local_time_window(condition.conditions):
                raise ValueError("Expected local_time_window at top-level conditions.all, got nested under all/any")


def normalized_rule_notification_emails(rule: RuleOut) -> list[str]:
    """Return de-duplicated non-empty notification recipients for ``rule``."""
    seen: set[str] = set()
    recipients: list[str] = []
    for raw in rule.notification_emails:
        email = raw.strip()
        if email == "" or email in seen:
            continue
        seen.add(email)
        recipients.append(email)
    return recipients


def rule_has_device_transition_condition(rule: RuleOut) -> bool:
    """Return whether ``rule`` fires on a device changing state, not on a steady state.

    Such rules need no window-open (eligibility) wake: the transition condition
    is false on every pass that a device change did not cause.
    """
    return any(isinstance(condition, DevicesAnyTransitionedToStateCondition) for condition in rule.conditions.all)


class RuleReferenceIssueOut(BaseModel):
    """Broken reference from a rule definition to roster / geofence data."""

    detail: str
    kind: RuleReferenceIssueKind
    reference: str


class RuleStatusSummaryOut(BaseModel):
    """Per-rule status row for ``GET /v1/rules/status``."""

    condition_currently_true: bool
    conditions: list[RuleConditionStatusOut]
    enabled: bool
    id: str
    label: str
    last_error: str | None = None
    last_evaluated_at: str | None = None
    last_fired_at: str | None = None
    last_outcome: RuleEvaluationOutcome | None = None
    last_skip_detail: str | None = None
    last_skip_reason: str | None = None
    next_evaluate_at: str | None = None
    reference_issues: list[RuleReferenceIssueOut] = Field(default_factory=list)
    scheduled_detail: str | None = None
    triggers: list[RuleTrigger]


class RulesValidationOut(BaseModel):
    """Cross-reference check for file-backed rules against persisted data."""

    rules: list["RuleValidationOut"]


class RuleValidationOut(BaseModel):
    """Reference issues for one automation rule."""

    id: str
    issues: list[RuleReferenceIssueOut]


class RulesEvaluatorOut(BaseModel):
    """Evaluator heartbeat timestamps."""

    last_run_at: str | None = None
    next_sun_check_at: str | None = None


class RulesStatusOut(BaseModel):
    """Full Automations Status tab payload."""

    evaluator: RulesEvaluatorOut
    geofences: list[GeofenceOut]
    users: list[UserStatusOut]
    rules: list[RuleStatusSummaryOut]
    sun: "RulesSunOut"


class RulesSunOut(BaseModel):
    """Sunrise/sunset row for astronomical conditions."""

    is_dark: bool
    sunrise_at: str
    sunset_at: str


class VizioAuthTestIn(BaseModel):
    """Optional form override for ``POST /v1/settings/vizio/tvs/{device_id}/auth/test``."""

    token: str | None = Field(
        default=None,
        max_length=256,
        description="SmartCast auth token override; when omitted, CLI / env / database is used.",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )


class VizioAuthTokenSetIn(BaseModel):
    """Body for ``PUT /v1/settings/vizio/tvs/{device_id}/auth``."""

    token: str = Field(
        ...,
        min_length=1,
        max_length=256,
        description="SmartCast auth token from a completed pairing session.",
        repr=False,
        json_schema_extra=_WRITE_ONLY_SECRET,
    )


class VizioAuthTokenSetOut(BaseModel):
    """Confirmation after persisting an encrypted per-TV auth token."""

    configured: bool
    device_id: str
    restart_required: bool = Field(
        ...,
        description=("True when the running server could not hot-reload the Vizio manager after saving the token."),
    )


class VizioPairBeginIn(BaseModel):
    """Body for ``POST /v1/settings/vizio/pair/begin``."""

    host: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="TV host or ``HOST:PORT`` (default port 7345).",
    )


class VizioPairBeginOut(BaseModel):
    """Pairing challenge returned after ``pairing/start`` succeeds."""

    device_id: str = Field(..., description="Stable id (normalized MAC when known).")
    challenge_type: int
    pairing_req_token: int


class VizioPairCancelIn(BaseModel):
    """Body for ``POST /v1/settings/vizio/pair/cancel``."""

    device_id: str = Field(..., min_length=1, max_length=128)
    challenge_type: int
    pairing_req_token: int = Field(..., repr=False, json_schema_extra=_WRITE_ONLY_SECRET)


class VizioPairCompleteIn(BaseModel):
    """Body for ``POST /v1/settings/vizio/pair/complete``."""

    device_id: str = Field(..., min_length=1, max_length=128)
    pin: str = Field(..., min_length=4, max_length=8, repr=False, json_schema_extra=_WRITE_ONLY_SECRET)
    challenge_type: int
    pairing_req_token: int = Field(..., repr=False, json_schema_extra=_WRITE_ONLY_SECRET)


class VizioPairCompleteOut(BaseModel):
    """Confirmation after persisting an encrypted per-TV auth token."""

    configured: bool
    device_id: str
    restart_required: bool = Field(
        ...,
        description=("True when the running server could not hot-reload the Vizio manager after pairing."),
    )


class VizioTvSettingsOut(BaseModel):
    """One known Vizio TV row for the settings UI."""

    device_id: str = Field(
        ...,
        description="Stable id (normalized MAC when known; legacy host or host:port otherwise).",
    )
    mac: str | None = Field(
        default=None,
        description="Normalized MAC address when resolved; used to locate the TV after DHCP changes.",
    )
    host: str
    port: int
    display_name: str | None = None
    auth_configured: bool
    auth_source: VizioAuthSourceOut
    updated_at: float | None = Field(
        default=None,
        description=(
            "Epoch seconds the TV's stored token was last written; null when no database row exists. The token "
            "itself is write-only and never returned."
        ),
    )


class VizioTvsSettingsOut(BaseModel):
    """Known Vizio TVs and Fernet key status for the settings UI."""

    secrets_key_configured: bool = Field(
        ...,
        description="True when a valid Fernet key is available for encrypted storage.",
    )
    secrets_key_source: SecretsKeySourceOut = Field(
        ...,
        description="``env`` → ``DOMESTI_BOT_SECRETS_KEY``; ``file`` → ``domesti-bot.config.json``.",
    )
    tvs: list[VizioTvSettingsOut] = Field(default_factory=list)


class SecretsKeyStatusOut(BaseModel):
    """Which key generation the stored secrets are under (counts only; ``GET /v1/settings/secrets-key``)."""

    configured: bool = Field(..., description="True when a valid Fernet key (list) is available.")
    source: SecretsKeySourceOut = Field(
        ...,
        description="``env`` → ``DOMESTI_BOT_SECRETS_KEY``; ``file`` → ``domesti-bot.config.json``.",
    )
    generation_count: int = Field(..., description="How many keys are listed (newest first).")
    rows_total: int = Field(..., description="Stored secret rows.")
    rows_current: int = Field(..., description="Rows already encrypted with the newest key.")
    rows_on_older_generation: int = Field(
        ...,
        description="Rows encrypted with an older listed key; run ``rotate-secrets`` before dropping that key.",
    )
    rows_unreadable: int = Field(..., description="Rows no listed key can decrypt (re-enter them or add the key).")


class SettingsCredentialsTestOut(BaseModel):
    """Result of a read-only Settings credential probe."""

    detail: str
    ok: bool
    source: SettingsCredentialsTestSource | None = None


class SettingsLocationIn(BaseModel):
    """Writable home coordinates for ``PUT /v1/rules/settings/location``."""

    home_label: str | None = Field(
        default=None,
        description="Optional display label for home (map tooltip / status).",
    )
    lat: float = Field(
        ...,
        ge=-90.0,
        le=90.0,
        description=(
            "Home latitude. Together with ``lon``, this is the origin for haversine "
            "distance features. ``lat=0`` and ``lon=0`` together mean home is not "
            "configured."
        ),
    )
    lon: float = Field(
        ...,
        ge=-180.0,
        le=180.0,
        description=(
            "Home longitude. Together with ``lat``, this is the origin for haversine "
            "distance features. ``lat=0`` and ``lon=0`` together mean home is not "
            "configured."
        ),
    )
    timezone: str = Field(
        ...,
        min_length=1,
        description="IANA timezone for schedules and astronomical windows at home.",
    )
    wifi_home_geofence_id: str | None = Field(
        default=None,
        description=(
            "When set, low-accuracy OwnTracks WiFi (conn=w) reports whose coordinates "
            "lie within this geofence radius plus 20% slack reconcile home presence "
            "without firing an enter edge. When unset, geofences containing settings "
            "lat/lon are used."
        ),
    )
    wifi_home_presence_enabled: bool = Field(
        default=True,
        description=(
            "When true, low-accuracy WiFi fixes within home geofence radius + 20% "
            "sync inside state without low-accuracy GPS enter/leave edges."
        ),
    )


class SettingsLocationOut(SettingsLocationIn):
    """Configured **home** point for astronomy, maps, and distance-based features.

    ``lat`` / ``lon`` are the house coordinates (not a geofence center). Vacation mode
    and min-distance conditions must use :func:`app.home_location.resolve_home_location`.
    Both coordinates exactly ``0.0`` is the unconfigured sentinel (fail closed).
    """

    @computed_field
    @property
    def home_configured(self) -> bool:
        """True when lat/lon are not the ``0.0``/``0.0`` unconfigured sentinel."""
        return not (self.lat == 0.0 and self.lon == 0.0)


class SensorCollectionConfigIn(BaseModel):
    """Body for ``PUT /v1/sensor-collection/sensors/{device_id}/{sensor_key}``."""

    enabled: bool = Field(..., description="When false, no new samples are written.")
    interval_s: int = Field(
        ...,
        description="Sample interval seconds (preset: 5 / 15 / 30 / 60 / 300).",
    )


class SensorCollectionRetentionIn(BaseModel):
    """Body for ``PUT /v1/sensor-collection/retention``."""

    max_age_days: float = Field(
        default=60.0,
        allow_inf_nan=False,
        description=(
            "Keep samples newer than this many days. Ignored when unlimited (may be 0); must be > 0 when limited."
        ),
    )
    unlimited: bool = Field(
        default=False,
        description="When true, samples are never pruned by age.",
    )

    @model_validator(mode="after")
    def _require_positive_days_when_limited(self) -> Self:
        if not self.unlimited and self.max_age_days <= 0:
            raise ValueError(f"Expected retention max_age_days > 0 when limited, got {self.max_age_days}")
        return self


class SensorCollectionRetentionOut(BaseModel):
    """Effective sensor-sample retention policy."""

    max_age_days: float
    unlimited: bool


class SensorCollectionRetentionPrunePreviewOut(BaseModel):
    """How many samples a proposed retention policy would delete."""

    samples_to_prune: int = Field(..., ge=0)


class SensorCollectionSampleOut(BaseModel):
    """One persisted sensor reading point."""

    recorded_at: float = Field(..., description="Unix epoch seconds when sampled.")
    unit: str | None = Field(default=None, description="Unit label when known.")
    value: float = Field(..., description="Numeric reading (occupancy is 0/1).")


class SensorCollectionSamplesOut(BaseModel):
    """Samples for one sensor within a chart window."""

    as_of: float = Field(
        ...,
        description="Unix epoch seconds used as the chart window end (server clock).",
    )
    device_id: str
    points: list[SensorCollectionSampleOut] = Field(default_factory=list)
    sensor_key: SensorCollectionKey
    window: SensorChartWindow


class SensorCollectionSensorOut(BaseModel):
    """One collectible sensor with config and latest sample summary."""

    device_display: str = Field(
        ...,
        description="Human-visible ``preferred_label (mac)`` via format_device_display.",
    )
    device_id: str
    display_name: str
    enabled: bool
    family_id: DeviceFamilyId
    interval_s: int
    last_sample_at: float | None = None
    last_value: float | None = None
    sensor_key: SensorCollectionKey
    unit: str | None = None


class SensorCollectionSensorsOut(BaseModel):
    """Catalog of collectible sensors for Automations → Data."""

    sensors: list[SensorCollectionSensorOut] = Field(default_factory=list)


class ArrivalGraceSettingsOut(BaseModel):
    """Top-level late-arrival grace config in ``automation-rules.json`` (domesti-bot#1034).

    A late arrival (someone enters the home geofence while the evening window is open: from sunset plus
    ``window_start_offset_minutes`` until midnight, the window ``after_sunset`` with ``window_end: midnight``
    defines) starts a ``grace_s`` period in which the rules that turn lights off because an EP1 reads
    "clear for N minutes" are held. A later arrival restarts it. After it ends, the clear streak counts
    from the end of the period or from the last occupied reading, whichever is later.
    """

    enabled: bool = True
    grace_s: float = Field(
        default=1800.0,
        ge=0.0,
        description="Seconds after a late arrival during which EP1 'clear for N minutes' rules are held.",
    )
    window_start_offset_minutes: int = Field(
        default=0,
        description="Minutes after sunset (negative: before) at which the evening window opens, until midnight.",
    )


class VacationModeSettingsOut(BaseModel):
    """Top-level vacation-mode latch config in ``automation-rules.json``.

    When ``enabled`` is true, the process arms after configured users remain
    far from home for ``hysteresis_s``, and disarms when any of those users is
    inside the home geofence. Operator-specific users / distances / recipients
    belong in the gitignored operator bundle (#465); tracked examples use
    placeholders.
    """

    enabled: bool = False
    hysteresis_s: float = Field(
        default=1800.0,
        ge=1.0,
        description="Arm dwell seconds while every user_id stays far from home.",
    )
    min_distance_m: float = Field(
        default=80_000.0,
        gt=0,
        description="Haversine meters from configured home; AND across user_ids.",
    )
    min_location_accuracy_m: int = Field(
        default=50,
        ge=1,
        description="Reject fixes with worse horizontal accuracy (fail closed).",
    )
    notification_emails: list[str] = Field(default_factory=list)
    notify_on_transition: bool = Field(
        default=True,
        description=(
            "When true, email notification_emails on arm and disarm edges. "
            "Anomaly device emails while armed are unaffected."
        ),
    )
    user_ids: list[str] = Field(default_factory=list)


class VacationModeSettingsStatusOut(VacationModeSettingsOut):
    """Vacation-mode config plus the live sticky latch bit."""

    armed: bool = Field(
        default=False,
        description="True when the persisted vacation latch is currently armed.",
    )


class VacationModeTestEmailIn(BaseModel):
    """Body for ``POST /v1/rules/settings/vacation-mode/test``."""

    kind: VacationModeTestEmailKind = Field(
        default=VacationModeTestEmailKind.ARM,
        description=(
            "Which sample to send: arm / disarm transition bodies, or a device "
            "anomaly sample. Does not flip the latch or change device state."
        ),
    )


class VacationModeTestEmailOut(BaseModel):
    """Result of a vacation-mode sample test email (does not flip the latch)."""

    message: str
    ok: bool


class VisitorModeDeviceOut(BaseModel):
    """One row of the visitor mode checklist: a device automations may or may not turn off."""

    available: bool = Field(
        default=True,
        description="False for a saved device that is not in the live roster.",
    )
    compact_icon: str | None = Field(default=None, description="Compact tile icon key, when the device is live.")
    device_id: str = Field(
        ...,
        description="Normalized device id: the MAC address (a Tailwind door is its hub MAC and door id).",
    )
    family_id: str = Field(..., description="Device family the device belongs to.")
    id: str = Field(
        ...,
        description="Family-qualified key ``family:device_id`` that the selection is saved and sent back as.",
    )
    is_light: bool = Field(
        default=False,
        description="True when the device looks like a light (the default selection).",
    )
    is_new: bool = Field(
        default=False,
        description="True for a light discovered after the selection was saved; it is selected until the next save.",
    )
    kind: str | None = Field(default=None, description="``switch``, ``speaker`` or ``door`` when the device is live.")
    label: str = Field(..., description="Human-friendly device name; the id for an unavailable device.")
    selected: bool = Field(
        default=False,
        description="True when visitor mode will not let automations turn this device off, pause it or close it.",
    )


class VisitorModeSettingsIn(BaseModel):
    """Body for ``PUT /v1/rules/settings/visitor-mode``; send either field or both."""

    enabled: bool | None = Field(default=None, description="Turn visitor mode on or off; omit to leave it unchanged.")
    selected_device_ids: list[str] | None = Field(
        default=None,
        description=(
            "Family-qualified device keys (``family:device_id``) automations must not turn off; omit to keep the "
            "saved selection. Send with shown_device_ids."
        ),
    )
    shown_device_ids: list[str] | None = Field(
        default=None,
        description=(
            "Family-qualified keys of the checklist rows that were on screen when the selection was made. A device "
            "not listed here is new, not unchecked, when it is next seen. Required with selected_device_ids."
        ),
    )

    @field_validator("selected_device_ids", "shown_device_ids", mode="after")
    @classmethod
    def _require_family_qualified_keys(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and not all(is_visitor_device_key(raw) for raw in value):
            raise ValueError("Expected each device as family:device_id with a known family, got an unknown entry")
        return value

    @model_validator(mode="after")
    def _require_one_field(self) -> Self:
        if self.enabled is None and self.selected_device_ids is None:
            raise ValueError("Expected enabled or selected_device_ids, got neither")
        if (self.selected_device_ids is None) != (self.shown_device_ids is None):
            raise ValueError("Expected selected_device_ids and shown_device_ids together, got one of them")
        return self


class VisitorModeSettingsOut(BaseModel):
    """Visitor mode switch, the effective selection and the checklist rows."""

    devices: list[VisitorModeDeviceOut] = Field(default_factory=list)
    enabled: bool = False
    protected_device_count: int = Field(
        default=0,
        ge=0,
        description="Selected devices that are in the live roster.",
    )
    selection_saved: bool = Field(
        default=False,
        description="False until the operator saves a selection; the lights are pre-selected until then.",
    )
    updated_at: str | None = Field(default=None, description="ISO-8601 UTC of the last change, when there was one.")


def normalized_vacation_notification_emails(
    settings: VacationModeSettingsOut,
) -> list[str]:
    """Return de-duplicated non-empty vacation-mode notification recipients."""
    seen: set[str] = set()
    recipients: list[str] = []
    for raw in settings.notification_emails:
        email = raw.strip()
        if email == "" or email in seen:
            continue
        seen.add(email)
        recipients.append(email)
    return recipients


AllConditionsCondition.model_rebuild()
AnyConditionsCondition.model_rebuild()
RuleConditionsOut.model_rebuild()
RuleConditionStatusOut.model_rebuild()
RuleOut.model_rebuild()
RulesStatusOut.model_rebuild()
