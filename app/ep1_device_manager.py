"""Everything Presence One (EP1) device manager via ESPHome native API.

Cache-first host reconnect; occupancy + climate/light readings from a short
``subscribe_states`` dump during :meth:`Ep1DeviceManager.fetch`. Long-lived
subscriptions are owned by :class:`~app.device_state_watcher.Ep1SubscriptionWatcher`
via :meth:`Ep1DeviceManager.run_subscription_session`.

Homey / pre-adoption stock firmware speaks the ESPHome native API in
**plaintext** (no Noise PSK). Encrypted firmware is optional: pass a PSK when
the device has ``api.encryption`` enabled.
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import ipaddress
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

from aioesphomeapi.client import APIClient
from aioesphomeapi.model import (
    BinarySensorInfo,
    BinarySensorState,
    EntityInfo,
    EntityState,
    SensorInfo,
    SensorState,
)
from zeroconf import ServiceStateChange, Zeroconf
from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

from app import device_discovery_store
from app.device_display import format_device_display
from app.device_enums import DeviceConditionState, DeviceFamilyId, Ep1EntityRole
from app.device_mac import lookup_ip_via_arp_for_mac, mac_alive_on_lan, try_normalize_mac
from app.device_manager import (
    UNRESPONSIVE_AFTER_FAILED_POLLS,
    AlreadyInitializedError,
    DeviceManager,
    NotInitializedError,
)
from app.device_presence import DevicePresenceStore, device_presence_store
from app.ep1_credentials import resolve_ep1_noise_psk
from app.ep1_header_freshness import EP1_HEADER_EXPECTED_REFRESH_PERIOD_S
from app.rule_engine import Device

_LOGGER = logging.getLogger(__name__)

DEFAULT_EP1_API_PORT = 6053
DEFAULT_EP1_ZEROCONF_TIMEOUT_S = 8.0

# ESPHome native API mDNS type (Homey / HA / stock EP1 installer).
_EP1_MDNS_TYPE = "_esphomelib._tcp.local."
_EP1_NAME_MARKERS = (
    "everything presence one",
    "everything-presence-one",
    "everything smart technology.everything presence one",
)
_ENTITY_NAME_ALIASES: dict[Ep1EntityRole, tuple[str, ...]] = {
    Ep1EntityRole.HUMIDITY: ("humidity", "humidity_sensor"),
    Ep1EntityRole.ILLUMINANCE: ("illuminance", "illuminance_sensor"),
    Ep1EntityRole.OCCUPANCY: ("occupancy",),
    Ep1EntityRole.TEMPERATURE: ("temperature", "temperature_sensor"),
}
_RECOVERY_ATTEMPT_TIMEOUT_S = 15.0
_STATE_COLLECT_TIMEOUT_S = 8.0


class Ep1DiscoveryError(RuntimeError):
    """No Everything Presence One responded on the LAN within the discovery window."""


async def discover_ep1_hosts(*, timeout: float = DEFAULT_EP1_ZEROCONF_TIMEOUT_S) -> list[tuple[str, int]]:
    """Browse ``_esphomelib._tcp`` for Everything Presence One nodes.

    Returns ``(host, port)`` pairs (IPv4 preferred). Raises
    :class:`Ep1DiscoveryError` when none are found before ``timeout``.
    """
    found: dict[tuple[str, int], None] = {}
    done = asyncio.Event()
    zc = _open_zeroconf()
    pending: set[asyncio.Task[None]] = set()

    async def resolve_service(service_type: str, name: str) -> None:
        info = AsyncServiceInfo(service_type, name)
        await info.async_request(zc.zeroconf, 3000)
        if not _is_ep1_service(info):
            return
        addr = _pick_ep1_host_address(info)
        if addr is None:
            return
        port = int(info.port) if info.port else DEFAULT_EP1_API_PORT
        found[(addr, port)] = None
        done.set()

    def on_service_state_change(
        zeroconf: Zeroconf,
        service_type: str,
        name: str,
        state_change: ServiceStateChange,
    ) -> None:
        if state_change not in (
            ServiceStateChange.Added,
            ServiceStateChange.Updated,
        ):
            return
        task = asyncio.create_task(resolve_service(service_type, name))
        pending.add(task)
        task.add_done_callback(pending.discard)

    browser = AsyncServiceBrowser(
        zc.zeroconf,
        _EP1_MDNS_TYPE,
        handlers=[on_service_state_change],
    )
    try:
        deadline = time.monotonic() + float(timeout)
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            # Keep browsing briefly after the first hit so siblings can appear.
            wait_s = min(remaining, 0.75 if found else remaining)
            try:
                await asyncio.wait_for(done.wait(), timeout=wait_s)
            except TimeoutError:
                if found:
                    break
                continue
            done.clear()
            if found and time.monotonic() + 0.5 >= deadline:
                break
        if not found:
            raise Ep1DiscoveryError(
                f"No Everything Presence One found on the LAN within {timeout}s "
                "(set --ep1-host / EP1_HOSTS or run on the same subnet)."
            )
        return sorted(found)
    finally:
        await browser.async_cancel()
        await zc.async_close()
        for task in list(pending):
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)


class Ep1Device(Device):
    """Read-only room occupancy sensor with cached climate / light readings."""

    __slots__ = (
        "_host",
        "_humidity_pct",
        "_illuminance_lx",
        "_last_heard_at",
        "_mac_address",
        "_occupancy_bool",
        "_port",
        "_readings_updated_at",
        "_temperature_c",
    )

    def __init__(
        self,
        identifier: str,
        *,
        display_name: str | None = None,
        host: str,
        port: int = DEFAULT_EP1_API_PORT,
        mac_address: str | None = None,
    ) -> None:
        super().__init__(identifier, display_name=display_name)
        self._host = host.strip()
        self._port = int(port)
        self._mac_address = mac_address
        self._occupancy_bool: bool | None = None
        self._temperature_c: float | None = None
        self._humidity_pct: float | None = None
        self._illuminance_lx: float | None = None
        self._last_heard_at: float | None = None
        self._readings_updated_at: float | None = None

    @property
    def host(self) -> str:
        return self._host

    @property
    def humidity_pct(self) -> float | None:
        return self._humidity_pct

    @property
    def illuminance_lx(self) -> float | None:
        return self._illuminance_lx

    @property
    def last_heard_at(self) -> float | None:
        """Unix epoch of last subscription activity (connect / state / heartbeat)."""
        return self._last_heard_at

    @property
    def mac_address(self) -> str | None:
        return self._mac_address

    @property
    def occupancy_state(self) -> str:
        """Wire value: ``occupied``, ``clear``, or ``unknown``."""
        if self._occupancy_bool is True:
            return DeviceConditionState.OCCUPIED.value
        if self._occupancy_bool is False:
            return DeviceConditionState.CLEAR.value
        return "unknown"

    @property
    def port(self) -> int:
        return self._port

    @property
    def readings_updated_at(self) -> float | None:
        return self._readings_updated_at

    @property
    def temperature_c(self) -> float | None:
        return self._temperature_c

    def apply_entity_state(
        self,
        *,
        occupancy: bool | None = None,
        temperature_c: float | None = None,
        humidity_pct: float | None = None,
        illuminance_lx: float | None = None,
        updated_at: float | None = None,
    ) -> None:
        """Merge one or more reading fields into the in-memory cache.

        Only advances :attr:`readings_updated_at` (and :attr:`last_heard_at`)
        when at least one field is supplied. Unknown (``None``) arguments leave
        the prior cache untouched.
        """
        applied = False
        if occupancy is not None:
            self._occupancy_bool = occupancy
            applied = True
        if temperature_c is not None:
            self._temperature_c = temperature_c
            applied = True
        if humidity_pct is not None:
            self._humidity_pct = humidity_pct
            applied = True
        if illuminance_lx is not None:
            self._illuminance_lx = illuminance_lx
            applied = True
        if applied:
            at = updated_at if updated_at is not None else time.time()
            self._readings_updated_at = at
            self._last_heard_at = at

    def has_any_reading(self) -> bool:
        """True when at least one occupancy / climate / light field is known."""
        return (
            self._occupancy_bool is not None
            or self._temperature_c is not None
            or self._humidity_pct is not None
            or self._illuminance_lx is not None
        )

    def merge_readings_from(self, other: Ep1Device) -> None:
        """Copy endpoint + known sensor fields from ``other`` without replacing ``self``.

        Fields that are unknown on ``other`` are left unchanged on ``self``. Callers
        that require a live sample (e.g. :meth:`Ep1DeviceManager.refresh_device_readings`)
        must reject empty snapshots before calling this.
        """
        occupancy: bool | None
        if other.occupancy_state == DeviceConditionState.OCCUPIED.value:
            occupancy = True
        elif other.occupancy_state == DeviceConditionState.CLEAR.value:
            occupancy = False
        else:
            occupancy = None
        self.set_endpoint(host=other.host, port=other.port)
        if other.mac_address is not None:
            self.set_mac_address(other.mac_address)
        if (
            occupancy is None
            and other.temperature_c is None
            and other.humidity_pct is None
            and other.illuminance_lx is None
        ):
            return
        # Preserve the freshest subscription heartbeat across one-shot merges
        # (``apply_entity_state`` would otherwise rewind ``last_heard_at``).
        prior_heard = self._last_heard_at
        self.apply_entity_state(
            occupancy=occupancy,
            temperature_c=other.temperature_c,
            humidity_pct=other.humidity_pct,
            illuminance_lx=other.illuminance_lx,
            updated_at=other.readings_updated_at,
        )
        best = prior_heard
        for candidate in (other.last_heard_at, self._last_heard_at):
            if candidate is not None and (best is None or candidate > best):
                best = candidate
        self._last_heard_at = best

    def note_heard(self, *, at: float | None = None) -> None:
        """Record subscription activity without requiring a reading change.

        Used for connect success, every ``subscribe_states`` callback, and the
        quiet-room heartbeat so header freshness does not false-trip offline
        merely because mmWave / climate values are unchanged.
        """
        self._last_heard_at = time.time() if at is None else at

    def set_endpoint(self, *, host: str, port: int) -> None:
        self._host = host.strip()
        self._port = int(port)

    def set_mac_address(self, mac: str | None) -> None:
        self._mac_address = mac


class Ep1DeviceManager(DeviceManager[Ep1Device]):
    """Discover / reconnect EP1 sensors and cache occupancy + climate readings."""

    def __init__(
        self,
        *,
        configured_hosts: Sequence[tuple[str, int]] | None = None,
        discovery_cache_path: Path | None = None,
        cli_noise_psk: str | None = None,
        noise_psk: str | None = None,
        force_discovery: bool = False,
        state_collect_timeout_s: float = _STATE_COLLECT_TIMEOUT_S,
        api_client_factory: Callable[..., APIClient] | None = None,
        zeroconf_discovery: bool = True,
        zeroconf_timeout: float = DEFAULT_EP1_ZEROCONF_TIMEOUT_S,
        zeroconf_discover_fn: Callable[..., Awaitable[list[tuple[str, int]]]] | None = None,
        presence_store: DevicePresenceStore | None = None,
    ) -> None:
        self._configured_hosts = [(h.strip(), int(p)) for h, p in (configured_hosts or ()) if h.strip()]
        self._discovery_cache_path = discovery_cache_path
        self._cli_noise_psk = cli_noise_psk
        self._noise_psk = (noise_psk or "").strip() or None
        self._force_discovery = force_discovery
        self._state_collect_timeout_s = float(state_collect_timeout_s)
        self._api_client_factory = api_client_factory or APIClient
        self._zeroconf_discovery = bool(zeroconf_discovery)
        self._zeroconf_timeout = float(zeroconf_timeout)
        self._zeroconf_discover_fn = zeroconf_discover_fn or discover_ep1_hosts
        self._devices: dict[str, Ep1Device] = {}
        # Consecutive failed subscription sessions per MAC; see :data:`UNRESPONSIVE_AFTER_FAILED_POLLS`.
        self._failed_sessions: dict[str, int] = {}
        # MACs the operator forgot; a watcher stops for these (and only these), because the roster is
        # briefly empty during a rediscover and "not in the roster" alone would end every watcher.
        self._forgotten: set[str] = set()
        self._sweep_error: str | None = None
        # The roster before a rediscover, which stands in for the discovery cache when that is disabled.
        self._previous_rows: list[tuple[str, int, str | None, str | None]] = []
        self._presence = presence_store if presence_store is not None else device_presence_store
        self._clients: list[APIClient] = []
        self._fetched = False
        self._last_discovery_source: str | None = None

    @property
    def devices(self) -> list[Ep1Device]:
        if not self._fetched:
            raise NotInitializedError("Ep1DeviceManager.fetch() has not completed")
        return sorted(self._devices.values(), key=lambda d: (d.preferred_label.lower(), d.identifier))

    @property
    def last_discovery_source(self) -> str | None:
        return self._last_discovery_source

    @property
    def sensors(self) -> list[Ep1Device]:
        """Alias for :attr:`devices` (occupancy sensors)."""
        return self.devices

    @property
    def sweep_error(self) -> str | None:
        """Why the last :meth:`fetch` could not search the LAN, or ``None``."""

        return self._sweep_error

    @property
    def zeroconf_timeout(self) -> float:
        return self._zeroconf_timeout

    async def disconnect(self) -> None:
        clients = list(self._clients)
        self._clients.clear()
        for client in clients:
            try:
                await client.disconnect(force=True)
            except Exception:
                _LOGGER.debug("EP1 client disconnect failed", exc_info=True)

    async def fetch(self) -> None:
        if self._fetched:
            raise AlreadyInitializedError("Ep1DeviceManager.fetch() already completed")
        self._sweep_error = None
        psk = self._resolved_noise_psk()
        # Taken before any connect: a cache-first upsert can overwrite a row whose host now answers as another sensor.
        cached_rows = (
            device_discovery_store.load_ep1_devices(self._discovery_cache_path)
            if self._discovery_cache_path is not None
            else []
        )
        targets, used_cache_only = await self._resolve_targets()
        if self._sweep_error is not None and self._discovery_cache_path is None:
            cached_rows = self._previous_rows
        if not targets:
            self._fetched = True
            if self._force_discovery:
                await self._retain_cached_devices(cached_rows)
                if self._discovery_cache_path is not None:
                    device_discovery_store.save_ep1_devices(
                        self._discovery_cache_path,
                        [
                            (device.host, device.port, device.mac_address, device.display_name)
                            for device in self.devices
                        ],
                    )
            self._last_discovery_source = "discovery" if self._devices else None
            return
        if psk is None:
            _LOGGER.info("EP1 connecting without Noise PSK (plaintext Homey / pre-adoption firmware)")

        connected_any = False
        for host, port in targets:
            try:
                device = await self._connect_and_read(host=host, port=port, noise_psk=psk)
            except Exception as exc:
                _LOGGER.warning("EP1 connect failed for %s:%s: %s", host, port, exc)
                continue
            if device is None:
                continue
            connected_any = True
            self._devices[device.identifier] = device
            # A sensor that answered the sweep starts a fresh streak; one the sweep did not touch keeps its own.
            self._failed_sessions.pop(device.identifier, None)
            self._forgotten.discard(device.identifier)
            self._announce_responsive(device)
            if self._discovery_cache_path is not None and not self._force_discovery:
                device_discovery_store.upsert_ep1_device(
                    self._discovery_cache_path,
                    host=device.host,
                    port=device.port,
                    mac=device.mac_address,
                    friendly_name=device.display_name,
                )

        # Cache-first startup keeps a silent cached sensor too; a forced sweep rewrites the whole cache below.
        kept = await self._retain_cached_devices(cached_rows)
        if self._discovery_cache_path is not None and not self._force_discovery:
            for device in kept:
                device_discovery_store.upsert_ep1_device(
                    self._discovery_cache_path,
                    host=device.host,
                    port=device.port,
                    mac=device.mac_address,
                    friendly_name=device.display_name,
                )

        self._fetched = True
        if self._discovery_cache_path is not None and self._force_discovery:
            device_discovery_store.save_ep1_devices(
                self._discovery_cache_path,
                [(device.host, device.port, device.mac_address, device.display_name) for device in self.devices],
            )
        # A search that could not run is not a LAN discovery, whatever targets were then used.
        source = "cache" if used_cache_only or self._sweep_error is not None else "discovery"
        if connected_any or self._devices:
            self._last_discovery_source = source
        else:
            self._last_discovery_source = None

    async def forget_device(self, mac: str) -> bool:
        """Remove the sensor with ``mac`` from the manager and the discovery cache.

        The operator chose to clean up after a sensor that stopped responding
        (domesti-bot#876). Its display name and UI preferences are kept, so a sensor
        that is added back later gets its name and settings again. Returns ``False``
        when no such sensor is known.
        """

        wanted = try_normalize_mac(mac)
        target = self._devices.get(wanted) if wanted is not None else None
        if wanted is None or target is None:
            return False
        # Persist first: a storage failure then leaves the roster and the notice as they were.
        if self._discovery_cache_path is not None:
            device_discovery_store.delete_ep1_device(self._discovery_cache_path, mac=wanted)
        self._devices.pop(wanted, None)
        self._failed_sessions.pop(wanted, None)
        self._forgotten.add(wanted)
        self._presence.forget(DeviceFamilyId.EP1.value, wanted)
        _LOGGER.info("EP1: forgot %s", format_device_display(wanted, target.preferred_label))
        return True

    def forgotten(self, device: Ep1Device) -> bool:
        """True once the operator forgot ``device``'s sensor and it has not been discovered again."""
        return device.identifier in self._forgotten

    def owns(self, device: Ep1Device) -> bool:
        """True while ``device`` is the manager's live object for its MAC (not forgotten or replaced)."""
        return self._devices.get(device.identifier) is device

    async def rediscover(
        self,
        *,
        hosts: Sequence[tuple[str, int]] | None = None,
    ) -> None:
        """Force a fresh LAN probe (optional ``hosts`` override).

        The resulting roster replaces the prior map and SQLite rows. On
        ``fetch`` failure the previous map is restored so a thrown error does
        not wipe a working roster mid-outage.
        """
        previous_devices = dict(self._devices)
        previous_fetched = self._fetched
        previous_source = self._last_discovery_source
        await self.disconnect()
        self._previous_rows = [
            (device.host, device.port, device.mac_address, device.display_name) for device in previous_devices.values()
        ]
        self._devices.clear()
        self._fetched = False
        previous = self._force_discovery
        previous_hosts = self._configured_hosts
        self._force_discovery = True
        if hosts is not None:
            self._configured_hosts = [(h.strip(), int(p)) for h, p in hosts if str(h).strip()]
        try:
            await self.fetch()
        except Exception:
            self._devices = previous_devices
            self._fetched = previous_fetched
            self._last_discovery_source = previous_source
            raise
        finally:
            self._force_discovery = previous
            if hosts is not None:
                self._configured_hosts = previous_hosts

    async def reload_from_cache(self) -> bool:
        """Replace the in-memory sensor map from SQLite only (never mDNS)."""

        if self._discovery_cache_path is None:
            _LOGGER.debug("EP1 reload_from_cache: no discovery cache path")
            return False
        if not self._fetched:
            _LOGGER.debug("EP1 reload_from_cache: manager not initialized")
            return False
        cached = device_discovery_store.load_ep1_devices(self._discovery_cache_path)
        if not cached:
            self._devices.clear()
            self._last_discovery_source = "cache"
            _LOGGER.info("EP1 reload_from_cache: empty cache; cleared device map")
            return True

        psk = self._resolved_noise_psk()
        previous_devices = dict(self._devices)
        self._devices.clear()
        for host, port, _mac, _name in cached:
            try:
                device = await self._connect_and_read(host=host, port=port, noise_psk=psk)
            except Exception as exc:
                _LOGGER.warning("EP1 reload_from_cache connect failed for %s:%s: %s", host, port, exc)
                self._devices = previous_devices
                return False
            if device is None:
                self._devices = previous_devices
                return False
            self._devices[device.identifier] = device
        self._last_discovery_source = "cache"
        _LOGGER.info(
            "EP1 reload_from_cache: replaced device map from cache (%d sensor(s))",
            len(self.devices),
        )
        return True

    async def recover_unresponsive(self, *, sweep: bool = False) -> tuple[str, ...]:
        """Reconnect unresponsive sensors that answer again; return the recovered MACs.

        A sensor that lost power or moved address stays in the manager as a silent tile
        (domesti-bot#876). Each one is probed at its last known address and at the address ARP
        reports for its MAC; a sensor that answers with the expected MAC is updated in place (the
        subscription watcher holds the object) and the discovery cache follows it to the new
        address. A sensor that still does not answer is left exactly as it was. With
        ``sweep=True`` one mDNS browse also looks for sensors ARP does not know. A sensor
        that a concurrent :meth:`rediscover` replaced meanwhile is left to that result.
        """

        stubs = {mac: device for mac, device in self._devices.items() if device.unresponsive}
        if not stubs:
            return ()
        recovered: dict[str, Ep1Device] = {}
        tried: set[tuple[str, int]] = set()
        await asyncio.gather(*(self._recover_stub(mac, stub, recovered, tried) for mac, stub in stubs.items()))
        if sweep and self._zeroconf_discovery and len(recovered) < len(stubs):
            await self._sweep_for_unresponsive({m: s for m, s in stubs.items() if m not in recovered}, recovered, tried)
        # Judged now, with no await since the last probe finished: a session that revived the stub
        # while recovery was probing keeps its own result.
        back: list[str] = []
        for mac, snapshot in recovered.items():
            stub = stubs[mac]
            if self._devices.get(mac) is not stub or not stub.unresponsive:
                continue
            if self._discovery_cache_path is not None:
                try:
                    device_discovery_store.upsert_ep1_device(
                        self._discovery_cache_path,
                        host=snapshot.host,
                        port=snapshot.port,
                        mac=mac,
                        friendly_name=stub.display_name or snapshot.display_name,
                    )
                except Exception:
                    _LOGGER.warning("EP1: could not save the new address of %s", mac, exc_info=True)
                    continue
            stub.merge_readings_from(snapshot)
            stub.set_unresponsive(False)
            self._failed_sessions.pop(mac, None)
            self._announce_responsive(stub)
            back.append(mac)
        return tuple(sorted(back))

    async def refresh_device_readings(self, identifier: str) -> None:
        """Re-read one device in place (Settings test / ``read-ep1`` / one-shot paths).

        Updates the existing :class:`Ep1Device` so subscription watchers that
        already hold the object keep seeing live readings.
        """
        device = self._devices.get(identifier)
        if device is None:
            raise KeyError(identifier)
        psk = self._resolved_noise_psk()
        snapshot = await self._connect_and_read(
            host=device.host,
            port=device.port,
            noise_psk=psk,
        )
        if snapshot is None:
            raise RuntimeError(f"EP1 refresh failed for {identifier}")
        # Occupancy is the live contract for ``read-ep1``; climate-only / empty
        # collects must not advance ``readings_updated_at`` over cached values.
        if snapshot.occupancy_state not in (
            DeviceConditionState.OCCUPIED.value,
            DeviceConditionState.CLEAR.value,
        ):
            raise RuntimeError(f"EP1 refresh collected no occupancy reading for {identifier}")
        device.merge_readings_from(snapshot)

    async def run_subscription_session(
        self,
        device: Ep1Device,
        *,
        stop: asyncio.Event,
        on_reading_updated: Callable[[Ep1Device, Ep1EntityRole], None] | None = None,
    ) -> None:
        """Connect, ``subscribe_states``, and wait until ``stop`` or disconnect.

        One session only — callers (the subscription watcher) own reconnect
        backoff between sessions. Never blocks the event loop on LAN I/O
        beyond awaited aioesphomeapi coroutines. ``noise_psk`` may be empty for
        plaintext Homey firmware.

        ``on_reading_updated`` receives ``(device, role)`` when an entity state
        was applied (:class:`~app.device_enums.Ep1EntityRole`).
        """

        psk = self._resolved_noise_psk()

        disconnected = asyncio.Event()

        async def _on_stop(_expected_disconnect: bool) -> None:
            disconnected.set()

        client = self._api_client_factory(
            device.host,
            device.port,
            password=None,
            noise_psk=psk,
            client_info="domesti-bot",
        )
        self._clients.append(client)
        try:
            try:
                await client.connect(on_stop=_on_stop, login=True)
                entities, _services = await client.list_entities_services()
            except Exception:
                self._record_failed_session(device)
                raise
            key_to_role = _entity_key_to_role(entities)

            def _on_state(state: EntityState) -> None:
                # A sensor the operator forgot mid-session must not update or wake any rule.
                if self.forgotten(device):
                    return
                # Always bump liveness — ESPHome may omit unchanged entities.
                device.note_heard()
                role = _apply_entity_state_to_device(
                    device,
                    state,
                    key_to_role=key_to_role,
                )
                if on_reading_updated is not None and role is not None:
                    on_reading_updated(device, role)

            client.subscribe_states(_on_state)
            # Arm liveness only once the subscription is registered — not on bare connect.
            device.note_heard()
            self._record_successful_session(device)
            stop_task = asyncio.create_task(stop.wait())
            disc_task = asyncio.create_task(disconnected.wait())
            heartbeat_stop = asyncio.Event()

            async def _quiet_room_heartbeat() -> None:
                """Keep last_heard fresh while the session stays up with no deltas.

                Stops when the outer session ends *or* ESPHome reports disconnect,
                so a hung TCP session does not keep painting the header green.
                Inner wait tasks are always cancelled in ``finally`` so a stop-path
                cancel of this heartbeat does not orphan ``disconnected.wait()``.
                """
                while not heartbeat_stop.is_set() and not disconnected.is_set():
                    stop_wait = asyncio.create_task(heartbeat_stop.wait())
                    disc_wait = asyncio.create_task(disconnected.wait())
                    try:
                        done, _pending = await asyncio.wait(
                            {stop_wait, disc_wait},
                            timeout=EP1_HEADER_EXPECTED_REFRESH_PERIOD_S,
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        if done:
                            return
                        device.note_heard()
                    finally:
                        for task in (stop_wait, disc_wait):
                            task.cancel()
                        for task in (stop_wait, disc_wait):
                            with contextlib.suppress(asyncio.CancelledError):
                                await task

            heartbeat_task = asyncio.create_task(_quiet_room_heartbeat())
            try:
                done, _pending = await asyncio.wait(
                    {stop_task, disc_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                del done
            finally:
                heartbeat_stop.set()
                heartbeat_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await heartbeat_task
                for task in (stop_task, disc_task):
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
        finally:
            await self._discard_client(client)

    def _announce_responsive(self, device: Ep1Device) -> None:
        notice = self._presence.note_reappeared(
            device_id=device.identifier,
            family_id=DeviceFamilyId.EP1.value,
            host=device.host or None,
            label=device.preferred_label,
        )
        if notice is not None:
            _LOGGER.info(
                "EP1: %s is responding again", format_device_display(device.identifier, device.preferred_label)
            )

    def _announce_unresponsive(self, device: Ep1Device) -> None:
        notice = self._presence.note_disappeared(
            device_id=device.identifier,
            family_id=DeviceFamilyId.EP1.value,
            host=device.host or None,
            label=device.preferred_label,
        )
        if notice is not None:
            _LOGGER.warning(
                "EP1: %s stopped responding", format_device_display(device.identifier, device.preferred_label)
            )

    async def _probe_for_mac(self, host: str, port: int, expected_mac: str) -> Ep1Device | None:
        """Connect to ``host`` and return its snapshot only when it is the sensor with ``expected_mac``."""

        snapshot = await self._probe_host(host, port)
        # The MAC comes from the live device_info, so another sensor at a reused address is rejected.
        if snapshot is None or snapshot.identifier != expected_mac:
            return None
        return snapshot

    async def _probe_host(self, host: str, port: int) -> Ep1Device | None:
        """One bounded connect and read; ``None`` when nothing usable answers."""

        try:
            return await asyncio.wait_for(
                self._connect_and_read(host=host, port=port, noise_psk=self._resolved_noise_psk()),
                timeout=_RECOVERY_ATTEMPT_TIMEOUT_S,
            )
        except Exception:
            _LOGGER.debug("EP1: recovery probe of %s:%s failed", host, port, exc_info=True)
            return None

    def _record_failed_session(self, device: Ep1Device) -> None:
        if not self.owns(device):
            return
        failures = self._failed_sessions.get(device.identifier, 0) + 1
        self._failed_sessions[device.identifier] = failures
        if failures >= UNRESPONSIVE_AFTER_FAILED_POLLS and not device.unresponsive:
            device.set_unresponsive(True)
            self._announce_unresponsive(device)

    def _record_successful_session(self, device: Ep1Device) -> None:
        if not self.owns(device):
            return
        self._failed_sessions.pop(device.identifier, None)
        device.set_unresponsive(False)
        self._announce_responsive(device)

    async def _recover_stub(
        self,
        mac: str,
        stub: Ep1Device,
        recovered: dict[str, Ep1Device],
        tried: set[tuple[str, int]],
    ) -> None:
        hosts = [stub.host]
        arp_host = await asyncio.to_thread(lookup_ip_via_arp_for_mac, mac)
        if arp_host and arp_host not in hosts:
            hosts.append(arp_host)
        for host in hosts:
            tried.add((host, stub.port))
            snapshot = await self._probe_for_mac(host, stub.port, mac)
            if snapshot is not None:
                recovered[mac] = snapshot
                return

    async def _sweep_for_unresponsive(
        self,
        missing: dict[str, Ep1Device],
        recovered: dict[str, Ep1Device],
        tried: set[tuple[str, int]],
    ) -> None:
        try:
            found = await self._zeroconf_discover_fn(timeout=self._zeroconf_timeout)
        except Ep1DiscoveryError as exc:
            _LOGGER.debug("EP1: recovery sweep found nothing: %s", exc)
            return
        except Exception:
            # The sensors the direct probes already recovered must still be committed.
            _LOGGER.warning("EP1: recovery sweep failed", exc_info=True)
            return
        for host, port in found:
            if (host, port) in tried:
                continue
            tried.add((host, port))
            # One connection per discovered host, matched against every missing MAC.
            snapshot = await self._probe_host(host, port)
            if snapshot is not None and snapshot.identifier in missing and snapshot.identifier not in recovered:
                recovered[snapshot.identifier] = snapshot

    def _cache_targets(self) -> list[tuple[str, int]]:
        if self._discovery_cache_path is None:
            return []
        rows = device_discovery_store.load_ep1_devices(self._discovery_cache_path)
        return [(host, port) for host, port, _mac, _name in rows]

    async def _retain_cached_devices(
        self, cached_rows: Sequence[tuple[str, int, str | None, str | None]]
    ) -> list[Ep1Device]:
        """Keep every cached sensor the sweep missed as an unresponsive tile (domesti-bot#903).

        ``cached_rows`` is the cache as it was before the sweep connected to anything. A sensor
        that still answers ARP is kept at its ARP address. One that answers nothing (powered off,
        or off Wi-Fi) is kept at its cached address: switching a sensor off must not remove its
        tile or its cache row, so the sweep never rewrites the cache without it. The one
        exception is a sensor whose every candidate address now belongs to a sensor that
        answered: the table is keyed by host and cannot hold both, so a WARNING names the
        missing one and drops it. Returns the sensors it kept.
        """

        kept: list[Ep1Device] = []
        seen = {device.mac_address for device in self._devices.values() if device.mac_address}
        taken_hosts = {device.host for device in self._devices.values()}
        for host, port, mac, name in cached_rows:
            mac_n = try_normalize_mac(mac or "")
            if mac_n is None or mac_n in seen:
                continue
            # The ARP address comes first: a sensor that moved is found there even though its old address is taken.
            arp_ip = await asyncio.to_thread(lookup_ip_via_arp_for_mac, mac_n)
            on_lan = arp_ip is not None or await asyncio.to_thread(mac_alive_on_lan, mac=mac_n, host=host)
            device = Ep1Device(
                mac_n,
                display_name=name,
                host=host,
                port=port,
                mac_address=mac_n,
            )
            kept_host = next(
                (candidate for candidate in (arp_ip, host) if candidate and candidate not in taken_hosts), None
            )
            if kept_host is None:
                _LOGGER.warning(
                    "EP1: %s was last seen at %s, which now belongs to another sensor; dropping it",
                    format_device_display(device.identifier, device.preferred_label),
                    arp_ip or host,
                )
                # Gone for good: forget_device needs a roster entry, so a notice left here could never be cleared.
                self._failed_sessions.pop(mac_n, None)
                self._presence.forget(DeviceFamilyId.EP1.value, mac_n)
                continue
            device.set_endpoint(host=kept_host, port=port)
            device.set_unresponsive(True)
            self._devices[device.identifier] = device
            self._announce_unresponsive(device)
            kept.append(device)
            seen.add(mac_n)
            taken_hosts.add(kept_host)
            _LOGGER.info(
                "EP1: %s is %s but the native API is silent; keeping as unresponsive",
                format_device_display(device.identifier, device.preferred_label),
                "on the LAN (ARP)" if on_lan else "not on the LAN (powered off?)",
            )
        return kept

    async def _collect_states(
        self,
        client: APIClient,
        *,
        key_to_role: dict[int, Ep1EntityRole],
    ) -> dict[Ep1EntityRole, EntityState]:
        if not key_to_role:
            return {}
        collected: dict[Ep1EntityRole, EntityState] = {}
        done = asyncio.Event()

        def _on_state(state: EntityState) -> None:
            role = key_to_role.get(state.key)
            if role is None:
                return
            collected[role] = state
            if set(key_to_role.values()) <= set(collected):
                done.set()

        client.subscribe_states(_on_state)
        try:
            await asyncio.wait_for(done.wait(), timeout=self._state_collect_timeout_s)
        except TimeoutError:
            _LOGGER.debug(
                "EP1 state collect timed out after %.1fs (got %s)",
                self._state_collect_timeout_s,
                sorted(collected),
            )
        return collected

    async def _connect_and_read(
        self,
        *,
        host: str,
        port: int,
        noise_psk: str | None,
    ) -> Ep1Device | None:
        """One-shot connect + state dump; always disconnects before returning."""

        client = self._api_client_factory(
            host,
            port,
            password=None,
            noise_psk=noise_psk,
            client_info="domesti-bot",
        )
        self._clients.append(client)
        try:
            await client.connect(login=True)
            info = await client.device_info()
            mac_raw = (info.mac_address or "").strip()
            mac = try_normalize_mac(mac_raw) if mac_raw else None
            if mac is None:
                _LOGGER.warning("Skipping EP1 at %s:%s — no usable MAC on device_info", host, port)
                return None

            friendly = (info.friendly_name or info.name or "").strip() or None
            entities, _services = await client.list_entities_services()
            key_to_role = _entity_key_to_role(entities)
            states = await self._collect_states(client, key_to_role=key_to_role)

            device = Ep1Device(
                mac,
                display_name=friendly,
                host=host,
                port=port,
                mac_address=mac,
            )
            occupancy = _occupancy_from_state(states.get(Ep1EntityRole.OCCUPANCY))
            device.apply_entity_state(
                occupancy=occupancy,
                temperature_c=_float_from_sensor_state(states.get(Ep1EntityRole.TEMPERATURE)),
                humidity_pct=_float_from_sensor_state(states.get(Ep1EntityRole.HUMIDITY)),
                illuminance_lx=_float_from_sensor_state(states.get(Ep1EntityRole.ILLUMINANCE)),
            )
            return device
        finally:
            await self._discard_client(client)

    async def _discard_client(self, client: APIClient) -> None:
        if client in self._clients:
            self._clients.remove(client)
        try:
            await client.disconnect(force=True)
        except Exception:
            _LOGGER.debug("EP1 client disconnect after failure failed", exc_info=True)

    def _initial_targets(self) -> list[tuple[str, int]]:
        """Return hosts to probe without mDNS.

        With ``force_discovery``, only configured CLI/env hosts are used (cache
        ignored). Otherwise prefer the discovery cache, then configured hosts.
        """

        if self._force_discovery:
            return list(self._configured_hosts)
        cached = self._cache_targets()
        if cached:
            return cached
        return list(self._configured_hosts)

    def _resolved_noise_psk(self) -> str | None:
        if self._noise_psk is not None:
            return self._noise_psk
        psk, _source = resolve_ep1_noise_psk(
            cli_psk=self._cli_noise_psk,
            cache_path=self._discovery_cache_path,
        )
        return psk or None

    async def _resolve_targets(self) -> tuple[list[tuple[str, int]], bool]:
        """Return ``(targets, used_cache_only)``.

        Cache-first when rows exist and ``force_discovery`` is off. Otherwise
        configured hosts, then ESPHome mDNS for EP1 when zeroconf is enabled.
        Force discovery with no LAN hits falls back to the discovery cache so
        ``rediscover`` / ``refresh-discovery`` cannot wipe a working roster.
        """

        if self._force_discovery:
            if self._configured_hosts:
                return list(self._configured_hosts), False
            if self._zeroconf_discovery:
                discovered = await self._search_lan()
                if discovered:
                    return discovered, False
            cached = self._cache_targets()
            if cached:
                return cached, False
            if self._sweep_error is not None and self._discovery_cache_path is None:
                return [(host, port) for host, port, _mac, _name in self._previous_rows], False
            return [], False

        base = self._initial_targets()
        used_cache_only = bool(self._cache_targets()) and bool(base)
        if used_cache_only:
            return base, True
        if base:
            return base, False
        if not self._zeroconf_discovery:
            return [], False
        return await self._search_lan(), False

    async def _search_lan(self) -> list[tuple[str, int]]:
        """mDNS search for sensors; an empty list when nothing answers or the search cannot run.

        A socket error must not stop known sensors from reconnecting, so it is recorded in
        :attr:`sweep_error` for the caller to report.
        """

        try:
            return list(await self._zeroconf_discover_fn(timeout=self._zeroconf_timeout))
        except Ep1DiscoveryError as exc:
            _LOGGER.info("%s", exc)
        except OSError as exc:
            self._sweep_error = f"Could not search the LAN for new sensors: {exc}."
            _LOGGER.warning("EP1: %s", self._sweep_error)
        return []


def _apply_entity_state_to_device(
    device: Ep1Device,
    state: EntityState,
    *,
    key_to_role: dict[int, Ep1EntityRole],
) -> Ep1EntityRole | None:
    """Apply ``state`` to ``device``; return the role applied, or ``None``."""
    role = key_to_role.get(state.key)
    if role is None:
        return None
    if role == Ep1EntityRole.OCCUPANCY:
        occupancy = _occupancy_from_state(state)
        if occupancy is None:
            return None
        device.apply_entity_state(occupancy=occupancy)
        return role
    value = _float_from_sensor_state(state)
    if value is None:
        return None
    if role == Ep1EntityRole.TEMPERATURE:
        device.apply_entity_state(temperature_c=value)
        return role
    if role == Ep1EntityRole.HUMIDITY:
        device.apply_entity_state(humidity_pct=value)
        return role
    if role == Ep1EntityRole.ILLUMINANCE:
        device.apply_entity_state(illuminance_lx=value)
        return role
    return None


def _entity_key_to_role(entities: Sequence[EntityInfo]) -> dict[int, Ep1EntityRole]:
    key_to_role: dict[int, Ep1EntityRole] = {}
    for entity in entities:
        role = _role_for_entity(entity)
        if role is None:
            continue
        try:
            key_to_role[int(entity.key)] = role
        except (TypeError, ValueError):
            continue
    return key_to_role


def _float_from_sensor_state(state: EntityState | None) -> float | None:
    if not isinstance(state, SensorState):
        return None
    if getattr(state, "missing_state", False):
        return None
    value = state.state
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_ep1_service(info: AsyncServiceInfo) -> bool:
    """True when an ``_esphomelib._tcp`` record looks like an Everything Presence One."""
    props = info.properties or {}
    project = _mdns_prop_text(props, "project_name")
    friendly = _mdns_prop_text(props, "friendly_name")
    server = str(info.server or "").lower()
    name = str(info.name or "").lower()
    blob = f"{project} {friendly} {server} {name}"
    return any(marker in blob for marker in _EP1_NAME_MARKERS)


def _mdns_prop_text(properties: object, key: str) -> str:
    if not isinstance(properties, dict):
        return ""
    needle = key.lower()
    for raw_key, raw_val in properties.items():
        kn = raw_key.decode() if isinstance(raw_key, bytes) else str(raw_key)
        if kn.lower() != needle:
            continue
        if raw_val is None:
            return ""
        if isinstance(raw_val, bytes):
            return raw_val.decode(errors="replace").lower()
        return str(raw_val).lower()
    return ""


def _normalize_entity_token(value: str) -> str:
    return value.strip().lower().replace(" ", "_").replace("-", "_")


def _occupancy_from_state(state: EntityState | None) -> bool | None:
    if not isinstance(state, BinarySensorState):
        return None
    if getattr(state, "missing_state", False):
        return None
    return bool(state.state)


def _open_zeroconf() -> AsyncZeroconf:
    """mDNS client for one search, without UDP 5353 when another program holds that port.

    Unicast mode asks from an ephemeral port and the sensors answer it directly, so it
    does not need the shared multicast port.
    """
    try:
        return AsyncZeroconf()
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        _LOGGER.info("EP1: UDP 5353 is held by another program; searching from an ephemeral port instead")
        return AsyncZeroconf(unicast=True)


def _pick_ep1_host_address(info: AsyncServiceInfo) -> str | None:
    raw_addrs = info.parsed_scoped_addresses()
    if not raw_addrs:
        return None
    for raw in raw_addrs:
        try:
            ip = ipaddress.ip_address(raw)
            if ip.version == 4:
                return str(ip)
        except ValueError:
            continue
    return raw_addrs[0]


def _role_for_entity(entity: EntityInfo) -> Ep1EntityRole | None:
    tokens = {
        _normalize_entity_token(getattr(entity, "name", "") or ""),
        _normalize_entity_token(getattr(entity, "object_id", "") or ""),
    }
    tokens.discard("")
    for role, aliases in _ENTITY_NAME_ALIASES.items():
        if not tokens.intersection(aliases):
            continue
        if role == Ep1EntityRole.OCCUPANCY and not isinstance(entity, BinarySensorInfo):
            continue
        if role != Ep1EntityRole.OCCUPANCY and not isinstance(entity, SensorInfo):
            continue
        return role
    return None
