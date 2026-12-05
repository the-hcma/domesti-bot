# Plan: mainline the rule engine

This document describes how to evolve domesti-bot from its **partially implemented** rule-engine scaffolding into a production-ready automation layer. The **first production automations** (file-backed, no rule SQLite yet):

> When **Henrique or Kristen** **arrives home** after sunset, turn on **Front door lights**, **Garage**, and **Garage outside lights**, and email **github@hcma.info**.
>
> When **Kristen arrives at** or **leaves** the **west-point** geofence, email **github@hcma.info** (no device actions).

See **`automation-rules.json.example`** at the repo root (copy to **`$XDG_CONFIG_HOME/domesti-bot/automation-rules.json`**, usually `~/.config/domesti-bot/automation-rules.json`).

The rule engine UI lives on the **desktop web surface only** (☰ menu, viewport wider than the compact/mobile breakpoint). Mobile/PWA users keep the tile dashboard; they do not get rule editing in v1.

**Strategic shift:** server-side **global automation evaluation** currently lives in [my-tracks](../my-tracks) (`GlobalAutomationRule`, `_evaluate_global_automations_for_user`). That logic — geofence conditions, multi-user AND semantics, edge-triggered firing — **moves entirely into domesti-bot**. my-tracks becomes a **location ingest + map/tracking** service: MQTT → SQLite → presence webhook relay. Geofence **definitions** also move to domesti-bot (with a Leaflet + OpenStreetMap editor modeled on my-tracks’ `/geofences/` page).

**Nomenclature:** presence automation uses **user** + **location** terms (`user_id`, `user_ids`, `users_inside_geofence`, …) — see `.cursor/rules/presence-user-location-nomenclature.mdc`.

**my-tracks pairing and relay (canonical):** see [`docs/MY_TRACKS_INTEGRATION_PLAN.md`](MY_TRACKS_INTEGRATION_PLAN.md) for HTTPS public URLs, domesti-bot-initiated pairing, live vs test webhook paths (`/v1/webhooks/location_update` and `/v1/webhooks/location_update/test`), manual roster/geofence sync, verify roundtrip, and the emergency location-update switch. Sections below that describe a roster **push** webhook are superseded by manual **pull** sync in that plan unless noted otherwise.

**Delivery order:** Phase 1 (desktop Automations UI + mocks) is **largely shipped**. Phase **2a–2d** (file-backed evaluator, scheduled rules, dwell, device-state, once-per-day cap) are **shipped** — operators use `automation-rules.json` + restart. **Phase 2b** (SQLite rule CRUD + in-UI edit) is the next major track.

---

## Agreed design: file-backed evaluator (no rule persistence yet)

### Rule bundle file

| Item | Choice |
| --- | --- |
| **Path** | Operator file: `$XDG_CONFIG_HOME/domesti-bot/automation-rules.json` (usually `~/.config/domesti-bot/…`; override with `DOMESTI_AUTOMATION_RULES_FILE`). Committed template: `automation-rules.json.example` at the repo root. |
| **Schema** | Same JSON shape as `RuleOut` / `RuleConditionOut` in `web/src/types.ts` (mirrors future Pydantic models). |
| **Device targets** | Top-level `"device_id_resolution": "mac"` — `device_id` is the normalized MAC (or Tailwind `{hub_mac}:{door_id}`). Display names are UI-only; Automations warns on leftover labels. |
| **Geofences** | Loaded from existing SQLite (`rule_geofences`) by `geofence_id` (`house`, `west-point`, …). Operators define fences in Automations → Geofences; the bundle only references ids. |
| **Sunset** | `settings_location` block in the bundle (lat/lon/timezone) until `GET/PUT /v1/rules/settings/location` exists; evaluated with **`astral`**. |
| **UI workflow** | **Inspect** rule wiring in Automations (read-only detail panel). **Persist** by editing `automation-rules.json` + restart — no in-UI save until Phase 2b SQLite CRUD. |

### Evaluation model (location-driven edges)

**Shipped today:** `edge_true` rules fire on **geofence enter/leave transitions** when a live location update arrives on `POST /v1/webhooks/location_update`. **`scheduled`** rules (Phase 2c) re-evaluate when `next_evaluate_at` is due (evaluator loop sleeps until the earliest due time, capped at 60s for housekeeping). See [Phase 2c](#phase-2c--scheduled-rules-and-device-state-conditions-shipped).

Rules fire on location ingest as follows:

1. On ingest for user `P`, compute `now_inside` per enabled geofence (haversine; same math as `presence_store.geofence_ids_containing_location`).
2. Compare to in-memory `was_inside[P, geofence_id]`; detect **enter** and **leave**.
3. For each enabled rule, consider only rows where `P` appears in the relevant geofence condition.
4. **Enter** rules: `users_inside_geofence` + `trigger: edge_true`.
5. **Leave** rules: `users_outside_geofence` + `trigger: edge_true` (single user listed).
6. Evaluate remaining conditions at event time (`after_sunset`, nested `any`/`all`).
7. Respect `cooldown_s`, `min_location_accuracy_m`, and optional `accuracy_edge_grace_s`.
8. Run `device_actions` (Kasa `turn_on`, …) via `DeviceManagersState`; send email when `notify_on_fire` using persisted SMTP settings.

**Important:** Rule 1 uses `conditions.all: [after_sunset, { type: any, conditions: [henrique inside house, kristen inside house] }]`. The evaluator must treat the geofence half as an **arrival edge for the user whose location update just arrived**, so someone already home before sunset does not trigger lights when sunset passes.

### In-memory evaluator state (acceptable until rule persistence)

- Per `(user_id, geofence_id)`: previous inside flag; outside-since timestamp for enter debounce (shipped).
- Per `(user_id, geofence_id)`: **inside-since** timestamp for dwell conditions (**Phase 2c**).
- Per rule: `last_fired_at` for cooldown; per scheduled rule: `next_evaluate_at` (**Phase 2c**).
- Pending `device_actions` with `delay_s > 0` (in-memory queue mirrored to SQLite `rule_deferred_device_actions`; reloaded on restart).
- Lost on restart (re-entering a geofence after restart may re-fire if cooldown expired).

### Production rule ids (in `automation-rules.json.example`)

| `id` | Summary |
| --- | --- |
| `evening-arrival-home-lights` | Henrique **or** Kristen enters `house` after sunset → three Kasa `turn_on` + email |
| `evening-lights-off-both-home` | Dark + either arrives (edge): schedule `turn_off` 10 min later (example / operator) |
| `evening-interior-lights-on-anyone-home` | Scheduled + **once per day**: anyone home after sunset → interior lamps `turn_on` (example) |
| `weekday-morning-basement-lights` / `weekend-morning-basement-lights` | Scheduled 8:30 weekdays / 8:55 weekends: anyone home → basement lights `turn_on` (example, disabled) |
| `daytime-arrival-basement-lights` | Arrival edge after those same morning clocks until 7:00 PM → basement lights `turn_on` (example, disabled; closes the empty-house gap before a fixed 9:00 AM start) |
| `away-pause-media` | Scheduled every 10 min: both outside `house`, any listed Sonos speaker or Vizio TV on → `pause` / `turn_off` + email (example) |
| `hdhomerun-nightly-power-cycle` | Scheduled 4am (example, **disabled**): Kasa `turn_off` then `turn_on` with `delay_s=60` |
| `kristen-west-point-arrive` | Kristen enters `west-point` → email only |
| `kristen-west-point-leave` | Kristen leaves `west-point` → email only |

### Asyncio runtime (evaluator)

Rule evaluation runs on the **asyncio event loop** shared with FastAPI — no threads, no blocking `time.sleep` in the hot path.

| Piece | asyncio shape |
| --- | --- |
| **Lifecycle** | `RuleEvaluator` registered in the FastAPI lifespan (`app/api/app.py`): construct on startup, `await evaluator.close()` on shutdown. |
| **Location ingest** | After `upsert_user_location`, schedule `asyncio.create_task(evaluator.handle_location_update(...), name="rule-eval-location")` so webhook handlers return quickly. |
| **Device actions** | `await` existing async manager methods (`KasaDeviceManager.turn_on`, …) via the same paths as `/v1/ui/*`. Optional per-action `delay_s` (0–86400): omit/0 runs on fire; `>0` enqueues a deferred dispatch at `fire_time + delay_s`. The queue is persisted in SQLite (`rule_deferred_device_actions`) and reloaded on startup, so a follow-up step still runs after a restart mid-delay (a due action waits for device discovery to finish rather than being dropped); it is cancelled if the rule is missing or `enabled=false`. Never `asyncio.sleep` on the fire path. `notify_on_fire` / cooldown / daily cap apply to the rule fire only. Fire emails include a **Timing** block (noticed / fired / reaction) when epochs are known (#696); delayed-sequence emails reuse the original fire’s noticed/`fire_at`/`fire_source` from `rule_pending_fire_notifications`. |
| **Email** | `await` async SMTP send helper (or `asyncio.to_thread` around the stdlib client if the helper stays sync). |
| **Sunset boundary** | Optional `asyncio` background task with `await asyncio.sleep(interval)` for status/logging only — **not** for firing `edge_true` rules at sunset (location edges only). **Phase 2c** extends this tick to evaluate `scheduled` rules. |
| **Concurrency** | One `asyncio.Lock` (or per-user lock) inside the evaluator so overlapping locations for the same user serialize edge detection. |

### Relationship to `app/rule_engine.py`

The production path **extends** the object model you already started — it does not throw it away.

| Existing (`app/rule_engine.py`) | Production use |
| --- | --- |
| `Device`, `setLocation` | Tests, simulations, future REPL helpers |
| `Geofence` + UTM distance | Hermetic unit tests (`test_rule_engine.py`); **not** the live ingest path |
| `Condition` | Pattern for predicates; JSON rules compile into callables in `rule_conditions.py` |
| `AsyncCallableAction` + `SwitchDevice` | How PR-A3 fires Kasa `turn_on` / Tailwind `open` |
| `Rule`, `RuleEngine` (stubs today) | Filled in by `RuleEvaluator` (PR-A4) — edge detection, cooldown, dispatch |

Live evaluation uses **SQLite geofences** + **`presence_store` haversine** (same math as user status), not the in-memory UTM `Geofence` class. Sunset uses **`astral`** + `settings_location` from the bundle.

### Automations UI: inspect vs edit

| Phase | Rules tab / Status tab behavior |
| --- | --- |
| **A1b (done #222)** | Rules list from `GET /v1/rules`; read-only cards (no Add/Edit/Delete). |
| **A1c (shipped)** | **Click a rule** → read-only **inspector** (`web/src/rule-inspector.ts`): conditions, device actions, cooldown, cron / daily-cap flags, notify email, trigger — view only, no Save. |
| **A2 (shipped)** | Status tab per-condition ✓/✗ from **`GET /v1/rules/status`** (Python). Client `web/src/rules-evaluate.ts` **removed** — no browser-side rule evaluation. |
| **Phase 2b (next)** | In-UI rule **edit** + SQLite persistence for rule definitions (replaces file-only workflow). |

Until Phase 2b, operators change rules by editing `automation-rules.json` and restarting the server.

### Module layout (next implementation PRs)

```
~/.config/domesti-bot/automation-rules.json   # operator copy (XDG; or DOMESTI_AUTOMATION_RULES_FILE)
automation-rules.json.example                 # committed template at repo root
app/automation_rules_loader.py # parse + validate bundle; serves GET /v1/rules
app/rule_conditions.py         # astral + geofence conditions; feeds GET /v1/rules/status
app/rule_actions.py            # Kasa/Tailwind dispatch + SMTP notify (shipped)
app/rule_evaluator.py          # asyncio edge + scheduled evaluation, cooldown, dispatch (shipped)
```

Hook: end of `apply_location_update_webhook()` after `upsert_user_location`, with `app.state.device_state` for actuators. Optional slow asyncio tick for logging only — **not** for firing rule 1 at sunset.

---

## Current state

### What exists today

| Area | Status | Location |
| --- | --- | --- |
| Location-aware `Device` base type | Implemented | `app/rule_engine.py` |
| Actuator hierarchy (`SwitchDevice`, `DoorDevice`, `SpeakerDevice`) | Implemented; wired to Kasa / Tailwind / Sonos managers | `app/rule_engine.py`, `app/*_device_manager.py` |
| `Geofence` (circle, UTM distance, **all** devices must be inside) | Implemented | `app/rule_engine.py` |
| `Condition`, `Action` / `CallableAction` / `AsyncCallableAction` | Implemented (predicate + device effect bindings) | `app/rule_engine.py` |
| `Rule`, `RuleEngine` | **Empty stubs** (`class Rule: pass`) | `app/rule_engine.py` |
| Live location ingest (my-tracks relay) | **Done** | `POST /v1/webhooks/location_update` |
| Geofence + user roster (SQLite) | **Done** | `app/rules_store.py`, `app/api/rules_routes.py` |
| SMTP settings + test send | **Done** | `app/smtp_service.py`, `app/api/smtp_routes.py` |
| Automations UI — rules list from bundle | **Done** (#222) | `web/src/rules-dialog.ts`, `web/src/rules-data-source.ts` |
| Automations UI — read-only rule inspector (click → wiring) | **Done** | `web/src/rule-inspector.ts`, `openRuleInspector` in `rules-dialog.ts` |
| Rule bundle template + loader | **Done** (#222) | `automation-rules.json.example`, `app/automation_rules_loader.py` |
| Server condition evaluation + `GET /v1/rules/status` | **Done** | `app/rule_conditions.py`, `app/rules_status.py` |
| Client TS rule evaluation | **Removed** | (was `web/src/rules-evaluate.ts`) |
| File-backed rule evaluator (asyncio) | **Done** | `app/rule_evaluator.py` — `edge_true` + `scheduled` |
| Scheduled rules, dwell, device-state, once-per-day | **Done** (Phase 2c–2d) | `schedule_cron`, `users_inside_geofence_for_s`, `devices_any_on` / `all_on`, `fire_once_per_local_day` |
| Rule SQLite persistence + in-UI edit | **Deferred** (Phase 2b) | Rule **definitions** still file-only; geofences/users already in SQLite |
| Hermetic tests beyond geofence distance | Minimal (`test_rule_engine.py`; `RuleEngine` test is a placeholder) | `tests/python/test_rule_engine.py` |

### What my-tracks has today (to migrate or sunset)

| my-tracks feature | Location | Fate |
| --- | --- | --- |
| `Waypoint` geofence CRUD + Leaflet/OSM map UI | `web_ui/templates/web_ui/geofences.html`, `Waypoint` model | **Definitions move to domesti-bot**; my-tracks page eventually read-only or removed |
| `GlobalAutomationRule` (all inside / all outside → email or webhook) | `app/models.py`, admin panel, `_evaluate_global_automations_for_user` | **Sunset** — replace with domesti-bot rules + device actions |
| Per-user `TransitionAction` (enter/leave → email) | `geofences.html` automations card | **Out of v1 scope** for domesti-bot; stays in my-tracks until a later email-action PR or stays permanently for tracking-only alerts |
| `setWaypoints` device sync | `CommandPublisher.set_waypoints` | **Keep in my-tracks**; optional pull from domesti-bot export API (phase 2) |
| Server-side geofence state (`_get_user_geofence_state`) | `app/mqtt/plugin.py` | **Sunset for automation**; may remain for my-tracks map display until waypoints are fully deprecated |

### Key design choices already baked in

1. **People vs actuators share a type hierarchy** — plain `Device` is for location users (phones, tags); subclasses add `turn_on`, `open`, etc. Tracked users are *not* discovered on the LAN; their coordinates arrive via API.
2. **Geofence `is_inside(devices)` uses AND semantics** — every member of the set must be inside the circle. That matches the “both Henrique and Kristen” requirement without extra composition logic.
3. **Distance math uses pyproj UTM** — WGS84 lat/lon → meters via `EPSG:4326` → `EPSG:32618` (UTM zone 18N). This is correct for the current home coordinates in tests but must become **zone-aware** before rules ship for arbitrary locations.
4. **SQLite is the persistence home** — discovery cache, UI preferences, and encrypted secrets already live in one file (`device_discovery_store` / `app/db/`). Rules, geofences, and tracked users should extend that database, not introduce a second store.

### Gaps to close (remaining)

**Phase 2b — rule definition persistence (primary gap):**

- SQLite tables + API for automation **rules** (geofences/users/roster already persisted).
- In-UI rule edit / enable / add / delete — replaces `automation-rules.json` + restart for rule wiring.

**Optional / later (not blocking operators):**

- Persist geofence **dwell** clocks (`inside_since` / `outside_since`) across restart — **shipped** via `rule_user_geofence_state` (#316 history backfill interim; follow-up PR persists transition rows directly).
- Device-state conditions for Tailwind / Google Cast (Kasa, Sonos, and Vizio ship today).
- `edge_false` trigger variant; rule fire history UI; mobile editor — see [Future extensions](#future-extensions-out-of-scope-for-initial-mainline).

**Shipped (formerly listed here):** read-only inspector (A1c), server status (A2), action dispatch (A3), location + scheduled evaluator (A4), Phase 2c–2d scheduled/dwell/device/once-per-day.

---

## Target architecture

```mermaid
flowchart TB
  subgraph mytracks [my-tracks]
    MQTT[OwnTracks MQTT]
    SAVE[save_location_to_db]
    PRES_RELAY[presence relay POST]
    ROSTER_RELAY[user roster POST]
    MQTT --> SAVE --> PRES_RELAY
    USER_CHG[User or device change] --> ROSTER_RELAY
  end

  subgraph api [domesti-bot HTTP API]
    WH_PRES["POST /v1/webhooks/location_update"]
    WH_ROSTER["POST /v1/rules/users/sync"]
    GEO_CRUD["/v1/rules/geofences"]
    RULE_CRUD["/v1/rules"]
    RULE_STATUS["GET /v1/rules/status"]
  end

  subgraph runtime [Server runtime]
    REG[UserLocationRegistry]
    STORE[(SQLite rules tables)]
    EVAL[RuleEvaluator loop]
    SUN[SunTimesService]
    ENG[RuleEngine]
    DM[DeviceManagersState]
  end

  subgraph ui [Desktop web UI]
    MENU["☰ → Rules"]
    EDITOR[Rule + geofence editor]
    STATUS[Presence + last-fired panel]
  end

  PRES_RELAY --> WH_PRES
  ROSTER_RELAY --> WH_ROSTER
  WH_PRES --> REG
  WH_ROSTER --> STORE
  REG --> EVAL
  GEO_CRUD --> STORE
  RULE_CRUD --> STORE
  STORE --> ENG
  SUN --> EVAL
  EVAL --> ENG
  ENG --> DM
  MENU --> RULE_CRUD
  EDITOR --> RULE_CRUD
  STATUS --> RULE_STATUS
  STATUS --> REG
```

### Runtime responsibilities

| Component | Role |
| --- | --- |
| **UserLocationRegistry** | In-memory map `user_id → {lat, lon, accuracy?, received_at}`. Validates staleness; exposes read API for evaluator and status endpoint. Optionally mirrors the latest location to SQLite for restart survival. |
| **SunTimesService** | Given home coordinates (from settings or first geofence), computes today’s sunset (and optionally civil/nautical twilight). Cached per calendar day; recomputed shortly after local midnight. |
| **RuleEngine** | Loads enabled rules from SQLite, binds conditions to registry + sun service + geofences, resolves action targets to concrete manager calls. |
| **RuleEvaluator** | **asyncio** service: `create_task` on each location update, optional slow `asyncio.sleep` tick for status only, reload on bundle file mtime change (future). Implements **edge detection** and **cooldown**. |
| **Device action dispatcher** | Thin adapter: `turn_on_switch(backend, canonical_key)`, `open_door(...)`, etc., reusing the same code paths as `/v1/ui/*` handlers. |

---

## Domain model

### Tracked users

Users are **not** LAN devices. They are logical identities located by external pushes.

```python
# Conceptual fields (persisted + in-memory)
user_id: str          # stable slug, e.g. "henrique", "kristen"
display_name: str            # "Henrique", "Kristen"
tracking_device_label: str   # "Henrique's iPhone" — primary reporting device in my-tracks
enabled: bool = True
last_lat: float | None       # from presence webhook only
last_lon: float | None
last_accuracy_m: float | None
last_received_at: float | None   # monotonic or UTC epoch
```

- **Roster source of truth is my-tracks** — domesti-bot does **not** offer add/edit/delete for users in the desktop UI. my-tracks pushes the catalog via `POST /v1/rules/users/sync` whenever users or owner-linked devices change (see below). Operators may also click **Sync from my-tracks** in the Users tab, which calls `POST /v1/rules/users/sync` and pulls the same snapshot from my-tracks’ read API (fallback when a webhook was missed).
- **Presence webhook is separate** — `POST /v1/webhooks/location_update` updates coordinates only for **known** `user_id` rows. Reject unknown IDs with `404` (do not auto-create from GPS alone — roster must exist first).
- **Staleness**: a user with no location within `PRESENCE_STALE_AFTER_S` (default 30 minutes) is treated as **not home** for geofence conditions (configurable per user later).

### Geofences

Persisted circles; evaluator uses the same math as today’s `Geofence` class.

```python
geofence_id: str             # slug, e.g. "house"
label: str                   # "House (250 m)"
center_lat: float
center_lon: float
radius_m: float              # meters
```

**UTM zone selection (required before general use):** replace the module-level `EPSG:32618` constant with zone selection from center longitude (`utm_zone = int((lon + 180) / 6) + 1`, northern hemisphere → `32600 + zone`). Keep a small helper `utm_transformer_for_lat_lon(lat, lon)` used by both `Device` and `Geofence`.

### Rules

Serializable, versioned documents. Start with a **structured JSON schema** stored in SQLite (one row per rule); avoid embedding Python lambdas (today’s `Condition(lambda: …)` pattern is test-only).

#### Example: “Arrive home after dark”

```json
{
  "id": "arrive-home-lights",
  "label": "Welcome home — lights + garage",
  "enabled": true,
  "trigger": "edge_true",
  "cooldown_s": 300,
  "conditions": {
    "all": [
      {
        "type": "users_inside_geofence",
        "geofence_id": "house",
        "user_ids": ["henrique", "kristen"]
      },
      {
        "type": "after_sunset",
        "offset_minutes": 0
      }
    ]
  },
  "actions": [
    {
      "type": "turn_on",
      "targets": [
        {"family_id": "kasa", "device_id": "192.168.1.42"},
        {"family_id": "kasa", "device_id": "192.168.1.43"}
      ]
    },
    {
      "type": "open",
      "targets": [
        {"family_id": "tailwind", "device_id": "main-garage"}
      ]
    }
  ]
}
```

#### Condition types (v1)

| `type` | Parameters | True when |
| --- | --- | --- |
| `users_inside_geofence` | `geofence_id`, `user_ids[]` | Every listed user has a **fresh** location reading and is inside the geofence (AND). Replaces my-tracks `CONDITION_ALL_INSIDE`. |
| `users_outside_geofence` | `geofence_id`, `user_ids[]` | Every listed user is outside or stale/unknown (AND). Replaces my-tracks `CONDITION_ALL_OUTSIDE`. |
| `users_arrived_together` | `geofence_id`, `user_ids[]` (two or more), `max_gap_s` (default 60, 1–3600) | Every listed user is inside **and** their observed arrival times for the geofence are within `max_gap_s` of each other, in either order. An arrival is read from each user's stored fixes that are accurate to the rule's `min_location_accuracy_m` (so each rule judges arrivals by its own limit): it is the first fix of the run of inside fixes that ends now, and counts only when an accurate fix outside the geofence came right before that run. A history that starts inside, such as someone who has been home for hours or a restart that finds a person already home, leaves the arrival unseen, so they are never "together" with a new arrival. The history reaches back ten minutes, so a phone that reported nothing outside the geofence in that time (asleep, or reporting rarely) also leaves its arrival unseen and the rule does not fire. A fix whose accuracy circle straddles the geofence edge counts as neither inside nor outside, so jitter at the edge does not create a new arrival. Unknown geofence, a user with no location, a low-accuracy fix or an unseen arrival is unmet, never "together". The status detail reports the observed gap (for example "Henrique and Kristen arrived at House 30 sec apart (limit 1 min)"). For an edge-triggered rule each listed user's enter edge can trigger the rule, and unlike the plain geofence rows (which stand for the triggering edge) it is always checked against the current state, so the rule fires only on the second person's edge and only when both arrived within the gap. |
| `users_together` | `user_ids[]` (two or more), `expected` (default true), `min_confidence` (default 0.8, above 0.5 up to 1), `near_m` (default 30, at most 10000), `far_m` (default 150, greater than `near_m`, at most 10000) | Confidence, from the users' stored location tracks, that they have been travelling together (see *Design: travelling together*). With `expected` true it is met when the confidence and the last minute alone both reach `min_confidence`; with `expected` false it is met when both are at most `1 - min_confidence` (clearly apart). In between, and whenever there is too little good data, it is unmet in both forms, so a rule never acts on a guess. The one exception is a user whose fixes are all too coarse for the accuracy limit: when the newest of them is still clearly far from the other user (beyond both accuracy circles and the ground a car could have covered since each fix, by at least `far_m`), the pair is apart rather than unknown, so a phone on Wi-Fi hundreds of kilometers away does not block rules that need "not together" (domesti-bot#890); a coarse fix near the other user stays unknown. The other exception is a phone that keeps re-sending one old fix: when at least two reports with distinct report times in the last hour carry the same fix (same time and position), no newer location contradicts that position (including a later report at another position, whatever its accuracy), every matching report has a present, finite, non-negative accuracy, the newest report is at most 20 minutes old and that position is clearly far from the other user (same distance test, but the silent phone's own reach is zero because it has not moved), the pair is apart however old the fix is (domesti-bot#896); a single report, an older report or a nearby position stays unknown. Every pair of listed users must satisfy it. A steady check (like `users_arrived_together`), not an edge: pair it with a geofence entry to act on arrival. |
| `users_inside_geofence_for_s` | `geofence_id`, `user_ids[]`, `min_inside_s`, optional `max_inside_s` | **Phase 2c.** Every listed user is inside **and** has been continuously inside for at least `min_inside_s` seconds (AND). With `max_inside_s` (greater than `min_inside_s`) it is unmet once a user has been inside longer than that, so a rule meant for a fresh arrival cannot fire for someone who has been inside for hours. |
| `devices_any_on` | `devices[]` (`family_id`, `device_id`) | **Phase 2c.** At least one listed device reports on/playing: Kasa `is_on`, Sonos `is_playing`, or Vizio cached power — all from `DeviceStateWatcher`. |
| `devices_all_on` | `devices[]` | **Phase 2c.** Every listed device reports on/playing (same cache sources as `devices_any_on`). |
| `after_sunset` | `offset_minutes` (default 0) | Local time ≥ sunset + offset for home coordinates. |
| `before_sunrise` | `offset_minutes` | For future “leave home” / morning rules. |
| `all` / `any` | nested condition lists | Boolean composition. |

#### Action types (v1)

| `type` | Targets | Maps to |
| --- | --- | --- |
| `turn_on` | `{family_id: "kasa", device_id: host}` | `KasaDeviceManager.turn_on` / device alias resolution |
| `turn_off` | same | `turn_off` |
| `turn_on` | `{family_id: "vizio", device_id}` | Vizio SmartCast `turn_on` |
| `turn_off` | `{family_id: "vizio", device_id}` | Vizio SmartCast `turn_off` |
| `open` | `{family_id: "tailwind", device_id}` | `GotailwindDeviceManager.open` |
| `close` | same | `close` |
| `pause` | `{family_id: "sonos", device_id}` | Sonos `pause` |
| `resume` | `{family_id: "sonos", device_id}` | Sonos `resume` |

Actions run **sequentially** in list order; a failure logs and continues (one bad switch must not block the garage).

#### Trigger semantics

| `trigger` | Behavior | Shipped? |
| --- | --- | --- |
| `edge_true` | Fire when the composite condition transitions **false → true** on a **location ingest** that includes a matching geofence edge for the updating user. Arrival / departure use case — prevents re-firing every poll while someone remains inside. | **Yes** |
| `scheduled` | Re-evaluate on a cron schedule while enabled; fire when all conditions are met and cooldown allows (repeat while still true unless `fire_once_per_local_day` is set). Requires `schedule_cron` on the rule (5-field cron; timezone from `settings_location.timezone`). Evaluated via **`croniter`**. | **Yes** (Phase 2c) |

Store per-rule state: `last_condition_value: bool` (reserved — not used yet), `last_fired_at: float | None`, and for `scheduled` rules `next_evaluate_at: float | None`. When `fire_once_per_local_day` is true (scheduled only), derive “already fired today” from `last_fired_at` in `settings_location.timezone` (no extra persisted field required).

**Cooldown** (`cooldown_s`): after a successful fire, suppress re-fire even if the edge re-occurs (e.g. GPS jitter briefly shows someone outside, then inside again).

**Accuracy edge grace** (`accuracy_edge_grace_s`, optional integer seconds): when a location update would match a geofence edge (enter or leave) or the user already satisfies the geofence side of the rule, but `min_location_accuracy_m` rejects the fix, the evaluator registers an in-memory deferred edge for up to this many seconds (omit or null to disable). On **every** subsequent location update for that user — including updates with **no** geofence transition — it retries when accuracy improves, the user still satisfies the deferred edge (inside for enter, outside for leave), and all other conditions plus cooldown pass. State is lost on restart. Diagnostic logs: `deferred edge registered`, `deferred edge fired` (fire line includes `source=deferred`), `deferred edge expired`, `deferred edge cancelled` (user left the geofence before accuracy recovered).

**Unknown-togetherness edge grace** (same `accuracy_edge_grace_s`): when a geofence edge evaluation fails only because a `users_together` verdict is *unknown for missing peer data* — a peer in the pair has no usable fix, its newest usable fix is older than the estimator's freshness window, or the last-minute window has too few paired instants (`TOO_LITTLE_COVERAGE`, typically after a brief reporting gap or dropped coarse fixes while both phones are still fresh) — the evaluator registers the same kind of deferred edge (log `reason=togetherness_unknown`) instead of dropping the edge, and asks for a fresh location (location-request reason `togetherness_unknown`) from the user whose track the estimate blames (`unknown_track`: no good fix, or a stale one) — the edge's own user included (domesti-bot#970), since a stale arriving phone is the one that must report — and from any other user of the pair whose newest fix is also missing or older than the freshness window (the estimate names only the first such track), or, when both tracks are fresh but thin (`TOO_LITTLE_COVERAGE`), from the other users of the pair. The deferred edge is retried on a location update from **any** user the rule references, not just the edge's owner, and fires only if every condition is met before the grace expires, so an edge that resolves to genuinely unmet never acts. A *known* verdict (together or apart) settles the condition immediately and never defers. Field cases: 2026-10-19 Henrique arrived while Kristen's newest usable fix was 1 min 56 s old (stale peer); 2026-10-25 they arrived together but Kristen's phone briefly reported only coarse network fixes that the estimator dropped, leaving too-little last-minute coverage at Henrique's enter — without this grace both garage entry rules skipped and never retried.

**Persisted evaluation outcome**: every recorded fire, conditions-not-met skip, daily-cap skip and deferred-edge registration also writes `last_evaluated_at`, `last_outcome` (`fired` / `skipped` / `deferred`), `last_skip_reason` and `last_skip_detail` (capped at 1000 characters) to `automation_rule_state`, exposed as `last_evaluated_at` / `last_outcome` / `last_skip_reason` / `last_skip_detail` on each rule in `GET /v1/rules/status`. This survives log rotation, which otherwise erases the `[rules] fired` / `[rules] skipped` evidence within hours.

---

## my-tracks integration (primary caller)

Location delivery is **webhook-based**. The initial producer is **[my-tracks](../my-tracks)** (`~/work/ai/my-tracks`), which already ingests OwnTracks `_type: location` messages over MQTT, persists `Location` rows, and evaluates `GlobalAutomationRule` geofence conditions server-side.

### Why not reuse `GlobalAutomationRule` webhooks?

my-tracks today can POST a webhook when a **geofence condition transitions** (see `fire_global_automation_webhook` in `my-tracks/app/notifications.py`). That payload is **event-shaped**, not location-shaped:

```json
{
  "rule_name": "Both home",
  "condition": "all_inside",
  "waypoint": { "label": "Home", "lat": 41.19, "lon": -73.88, "radius": 250 },
  "users_state": { "henrique": "inside", "kristen": "inside" },
  "triggered_by": "kristen",
  "timestamp": "2026-06-09T23:15:00Z"
}
```

That pattern is insufficient for domesti-bot’s rule engine because:

1. **No per-update coordinates** — domesti-bot cannot run its own geofence math or share one geofence definition with sunset rules.
2. **No sunset dimension** — my-tracks does not evaluate astronomical conditions; domesti-bot must combine “both inside” with `after_sunset` locally.
3. **Fires only on geofence edges** — a webhook arrives when my-tracks decides the rule met, not on every GPS update; domesti-bot would inherit my-tracks’ edge semantics and duplicate geofence config.

**Conclusion:** my-tracks needs a **presence relay** (new feature in that repo) that POSTs each accepted location update to domesti-bot. domesti-bot owns geofence definitions, rule evaluation (replacing `GlobalAutomationRule`), sunset checks, and device actions. The global-automation webhook path is **not** extended — it is **sunset** once domesti-bot is live.

### User identity mapping

| my-tracks | domesti-bot |
| --- | --- |
| `User.username` (e.g. `henrique`, `kristen`) | `user_id` |
| `User.get_full_name()` or profile display name | `display_name` |
| Primary `Device` label for that owner (e.g. phone name) | `tracking_device_label` |

**Roster is webhook-driven** — my-tracks POSTs the full user catalog (or deltas) to domesti-bot; operators do not hand-create rows in the Automations hub. Until the roster webhook has run at least once, presence ingest for that `user_id` returns `404`.

### User roster sync (my-tracks → domesti-bot)

Distinct from the **presence** webhook (GPS location updates). This endpoint owns **who exists** and how they are labeled.

```
POST /v1/rules/users/sync
Content-Type: application/json
X-Domesti-Api-Key: <shared secret>
```

**Body** (`UsersSyncOut`) — full-catalog snapshot (simplest v1 contract):

```json
{
  "synced_at": "2026-06-09T23:00:00Z",
  "source": "my-tracks",
  "users": [
    {
      "user_id": "henrique",
      "display_name": "Henrique",
      "tracking_device_label": "Henrique's iPhone",
      "enabled": true
    },
    {
      "user_id": "kristen",
      "display_name": "Kristen",
      "tracking_device_label": "Kristen's iPhone",
      "enabled": true
    }
  ]
}
```

| Field | Source in my-tracks |
| --- | --- |
| `user_id` | `User.username` |
| `display_name` | `User.get_full_name()` or profile name |
| `tracking_device_label` | Label of the owner’s primary tracking `Device` (most recently seen, or admin-selected) |
| `enabled` | `User.is_active` (and device not disabled) |

**Responses:**

- `204 No Content` — roster replaced/merged; `users_sync.last_synced_at` updated.
- `422` — duplicate `user_id`, empty slug, or malformed body.

**When my-tracks should POST:**

- On startup (if URL configured) — seed domesti-bot after deploy.
- When a `User` is created, renamed, deactivated, or deleted.
- When an owner-linked `Device` is added, renamed, or becomes the primary tracker.

Suggested settings (Django / env):

| Setting | Purpose |
| --- | --- |
| `DOMESTI_BOT_USERS_SYNC_URL` | e.g. `http://192.168.1.10:8003/v1/rules/users/sync` |
| `DOMESTI_BOT_API_KEY` | Same shared secret as presence relay |

Implementation mirrors the presence relay (`urllib` POST, 5s timeout, log + swallow failures).

**Operator fallback (domesti-bot):** `POST /v1/rules/users/sync` triggers a pull from my-tracks’ export API (companion PR **M1b**). The desktop **Sync from my-tracks** button calls this; mock Phase 1 uses `syncUsersFromMyTracks()` against an in-memory catalog.

### my-tracks relay hook (companion PR in my-tracks)

Add a server-side relay invoked from `save_location_to_db` **after** the `Location` row is created (same call chain as `_evaluate_global_automations_for_user`):

```python
# my-tracks/app/mqtt/plugin.py — after location save, when device.owner is set
if device.owner is not None:
    _evaluate_global_automations_for_user(device.owner)
    relay_presence_to_domesti_bot(device.owner, location)  # new
```

Suggested settings (Django / env):

| Setting | Purpose |
| --- | --- |
| `DOMESTI_BOT_PRESENCE_WEBHOOK_URL` | e.g. `http://192.168.1.10:8003/v1/webhooks/presence` |
| `DOMESTI_BOT_API_KEY` | Sent as `X-Domesti-Api-Key` (my-tracks’ existing global-automation webhook does **not** send this header today — the relay must) |

Implementation mirrors `fire_global_automation_webhook` (`urllib` POST, 5s timeout, log + swallow failures so a down domesti-bot never blocks location ingest).

### Relay payload (my-tracks → domesti-bot)

my-tracks should POST JSON on **every** saved location update for watched owners:

```json
{
  "user_id": "henrique",
  "lat": 41.194085,
  "lon": -73.888365,
  "accuracy_m": 12,
  "timestamp": "2026-06-09T23:14:58Z",
  "source": "my-tracks",
  "device_id": "pixel7",
  "mqtt_user": "henrique"
}
```

| Field | Source in my-tracks |
| --- | --- |
| `user_id` | `device.owner.username` |
| `lat` / `lon` | `Location.latitude` / `Location.longitude` |
| `accuracy_m` | `Location.accuracy` (omit when null) |
| `timestamp` | `Location.timestamp` as ISO-8601 UTC (same format as global-automation webhooks) |
| `device_id` | `Device.device_id` (debug only; not used for rule identity) |

**Accuracy alignment:** my-tracks may filter poor fixes via `LocationQualitySettings` before save. domesti-bot applies its own optional `minimum_accuracy_m` on ingest as a second line of defense.

**Staleness alignment:** my-tracks treats “no location on record” as `unknown` → outside for `all_outside` rules. domesti-bot treats missing or stale fixes as **not inside** for `users_inside_geofence` (equivalent for the arrival scenario).

### End-to-end path for the motivating rule

0. my-tracks → `POST /v1/rules/users/sync` → domesti-bot `rule_users` rows (`henrique`, `kristen`).
1. Phone → OwnTracks → MQTT → my-tracks `save_location_to_db`.
2. my-tracks → `POST /v1/webhooks/location_update` → domesti-bot `UserLocationRegistry`.
3. domesti-bot evaluator runs (presence-triggered + 60s sun tick).
4. When `henrique` + `kristen` both inside `house` **and** `after_sunset` → edge false→true → Kasa `turn_on` + Tailwind `open`.

Geofence circles are configured **once** in domesti-bot (operator UI with map). my-tracks no longer owns automation geofences.

---

## Sunsetting my-tracks global automations

### Principle

**One evaluator, one geofence catalog, one rule store** — domesti-bot. my-tracks stops deciding when “both users are home”; it only forwards GPS location updates.

### my-tracks code to remove (after domesti-bot is live)

| Item | Action |
| --- | --- |
| `GlobalAutomationRule` model + migration to drop table | Delete after data migrated or abandoned |
| `_evaluate_global_automations_for_user` call in `save_location_to_db` | Remove |
| `fire_global_automation_webhook` / `send_global_automation_email` for global rules | Remove (per-user transition email may stay) |
| Admin panel “Global Automation Rules” section | Remove |
| `docs/GLOBAL_AUTOMATIONS_PLAN.md` | Archive; point to domesti-bot `RULE_ENGINE_PLAN.md` |

### my-tracks code to add (replacement)

| Item | Action |
| --- | --- |
| `relay_presence_to_domesti_bot(owner, location)` | POST every saved location update to `/v1/webhooks/location_update` |
| `relay_users_roster_to_domesti_bot()` | POST catalog snapshot to `/v1/rules/users/sync` on user/device changes + startup |
| `DOMESTI_BOT_PRESENCE_WEBHOOK_URL`, `DOMESTI_BOT_USERS_SYNC_URL`, `DOMESTI_BOT_API_KEY` | Settings |
| Deprecation notice on `/geofences/` automations that pointed at global rules | Banner: “Home automations moved to domesti-bot” |

### Feature parity matrix

| my-tracks `GlobalAutomationRule` | domesti-bot equivalent |
| --- | --- |
| `CONDITION_ALL_INSIDE` + waypoint | `users_inside_geofence` condition |
| `CONDITION_ALL_OUTSIDE` + waypoint | `users_outside_geofence` condition (v1 — see conditions table) |
| `ACTION_WEBHOOK` → domesti-bot | **Removed** — domesti-bot fires device actions directly; no webhook round-trip |
| `ACTION_EMAIL` | Future domesti-bot notification action, or keep email alerts in my-tracks for tracking-only |
| `last_condition_met` edge guard | `automation_rule_state.last_condition_bool` |
| Re-evaluate on each location save | `RuleEvaluator` on presence webhook + 60s tick |
| Unknown location = outside | Stale / missing location = not inside (same effective behavior for arrival rules) |

### Cutover checklist

1. Export / recreate geofences in domesti-bot (import API or manual draw on map).
2. Enable my-tracks **user roster** webhook (or run one-time sync); verify `GET /v1/rules/users` lists `henrique` / `kristen`.
3. Recreate rules in domesti-bot UI (lights + garage + sunset).
4. Enable my-tracks **presence** relay; verify `/v1/rules/status` shows live locations.
5. Disable / delete `GlobalAutomationRule` rows in my-tracks.
6. Deploy my-tracks PR that removes `_evaluate_global_automations_for_user`.
7. (Optional) Point my-tracks `setWaypoints` sync at domesti-bot geofence export.

---

## Geofence definitions (migrated from my-tracks)

### Canonical store: domesti-bot

my-tracks `Waypoint` fields map to domesti-bot `rule_geofences`:

| my-tracks `Waypoint` | domesti-bot `rule_geofences` | Notes |
| --- | --- | --- |
| `label` | `label` | Display name (“Home”, “Office”) |
| — | `geofence_id` | Stable slug for rules (`house`) — **new**; my-tracks used integer PK |
| `latitude` / `longitude` | `center_lat` / `center_lon` | WGS84 |
| `radius` (metres) | `radius_m` | Circle only in v1 (matches both codebases) |
| `rid` (OwnTracks UUID) | `owntracks_rid` (optional column) | Preserve for device-sync export; nullable |
| `user` (FK) | — | domesti-bot is single-household; no per-user geofence ownership in v1 |
| `is_active` | `enabled` | Soft-disable without breaking rules |

**Distance math:** domesti-bot uses UTM (pyproj); my-tracks uses Haversine in `_get_user_geofence_state`. Both are circle-in-metres — results should agree within ~1 m for home-scale radii. Add a cross-repo golden test with the coordinates from `test_rule_engine.py` / my-tracks fixtures.

### One-time import

`POST /v1/rules/geofences/import` (operator-only, PR1 or PR6):

```json
{
  "geofences": [
    {
      "geofence_id": "house",
      "label": "Home",
      "center_lat": 41.194072,
      "center_lon": -73.888325,
      "radius_m": 250,
      "owntracks_rid": "uuid-from-my-tracks"
    }
  ]
}
```

Alternative: CLI/script run once against my-tracks Postgres/SQLite — out of band, not required for v1.

### OwnTracks device sync (my-tracks keeps this)

Phones can still show geofence circles via my-tracks `setWaypoints`. domesti-bot exposes read-only export for my-tracks to pull:

```
GET /v1/rules/geofences/export/owntracks
```

Response rows match `Waypoint.as_device_sync_row()` shape: `{desc, lat, lon, rad, tst}`. my-tracks admin “Sync to device” calls domesti-bot instead of local `Waypoint` rows once migration completes. **Phase 2** — not blocking rule engine v1.

---

## HTTP API

All routes below require `X-Domesti-Api-Key` when `DOMESTI_API_KEY` is set (same as existing protected routes). Presence ingest is **high sensitivity** — mandatory on `--listen-all` deployments where my-tracks posts from another host.

Prefix: `/v1/rules` for rule CRUD; `/v1/webhooks/*` for my-tracks pushes (user roster + location updates).

### User roster sync (primary — my-tracks)

```
POST /v1/rules/users/sync
Content-Type: application/json
X-Domesti-Api-Key: <shared secret>
```

**Body** (`UsersSyncOut`): see [User roster sync](#users-sync-my-tracks--domesti-bot) above.

**Responses:**

- `204 No Content` — catalog stored; `users_sync.last_synced_at` set from `synced_at` or server time.
- `422` — validation error (duplicate ids, empty slug).

**Side effect:** upsert/replace rows in `rule_users`; remove users absent from the snapshot only when `replace: true` is set in the body (default `true` for full snapshot). Disabled users remain in the DB but are excluded from rule editor pickers.

**Read-only in UI:** the desktop Users tab lists rows and last sync time; it does not expose create/edit/delete forms.

### Operator sync fallback

```
POST /v1/rules/users/sync
```

Pulls the same roster snapshot from my-tracks (server-side HTTP to my-tracks export API). Returns `MyTracksUsersSyncOut`:

```json
{
  "source": "my-tracks",
  "last_synced_at": "2026-06-09T23:00:00Z",
  "user_count": 2,
  "webhook_ready": true
}
```

`GET /v1/rules/users/sync-status` returns the same shape without mutating.

Phase 1 mock: `getMyTracksUsersSync()` / `syncUsersFromMyTracks()` on `MockRulesDataSource`.

### Presence webhook (location fixes — my-tracks)

```
POST /v1/webhooks/location_update
Content-Type: application/json
X-Domesti-Api-Key: <shared secret>
```

**Body** (`PresenceWebhookIn`):

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `user_id` | string | yes | Stable slug; matches my-tracks `User.username` |
| `lat` | float | yes | WGS84 |
| `lon` | float | yes | WGS84 |
| `accuracy_m` | float | no | Horizontal accuracy in meters |
| `timestamp` | string \| float | no | ISO-8601 UTC string (preferred — matches my-tracks) or Unix epoch; default server receipt time |
| `source` | string | no | `"my-tracks"` |
| `device_id` | string | no | Ignored for evaluation; logged at DEBUG |
| `mqtt_user` | string | no | Ignored for evaluation; logged at DEBUG |

**Responses:**

- `204 No Content` — accepted; evaluator scheduled.
- `404` — unknown `user_id` (when auto-register is off).
- `422` — out-of-range lat/lon or malformed timestamp.

**Side effect:** update `UserLocationRegistry`, persist last location, `asyncio.create_task(evaluator.request_evaluation(reason="presence"))`.

Idempotency: duplicate posts with the same or older `timestamp` may be ignored (optional optimization in PR2); always accept strictly newer fixes.

### REST presence ingest (secondary — manual / curl)

For operator debugging and integration tests without my-tracks:

```
PUT /v1/presence/{user_id}
```

Same body fields as the webhook (except `user_id` comes from the path). Same responses.

Optional batch endpoint:

```
POST /v1/presence/batch
```

Body: `{ "updates": [ { "user_id", "lat", "lon", ... }, ... ] }` → `204`.

### Geofence CRUD

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/v1/rules/geofences` | List |
| `POST` | `/v1/rules/geofences` | Create |
| `PUT` | `/v1/rules/geofences/{geofence_id}` | Update |
| `DELETE` | `/v1/rules/geofences/{geofence_id}` | Delete (409 if referenced by enabled rules) |

### Users (read + sync — roster owned by my-tracks)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/v1/rules/users` | List with last known location (no history) |
| `GET` | `/v1/rules/users/sync-status` | Last roster sync metadata (`MyTracksUsersSyncOut`) |
| `POST` | `/v1/rules/users/sync` | Pull roster from my-tracks export API (operator / UI button) |

Manual `POST` / `PUT` / `DELETE` on users are **not** exposed in v1 — use my-tracks as the editor and the roster webhook (or sync fallback) as transport.

### Rule CRUD

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/v1/rules` | List summaries |
| `GET` | `/v1/rules/{rule_id}` | Full document |
| `POST` | `/v1/rules` | Create |
| `PUT` | `/v1/rules/{rule_id}` | Replace |
| `DELETE` | `/v1/rules/{rule_id}` | Delete |
| `POST` | `/v1/rules/{rule_id}/enable` | Enable |
| `POST` | `/v1/rules/{rule_id}/disable` | Disable |

Validation errors return `422` with actionable detail (e.g. `"Expected kasa device_id, got unknown host 10.0.0.99"`).

### Operator status (UI + debugging)

```
GET /v1/rules/status
```

Returns:

- `users[]` — id, label, last location, age, inside_geofences[]
- `geofences[]` — id, label, center, radius
- `rules[]` — id, label, enabled, `condition_currently_true`, `last_fired_at`, `last_error`
- `sun` — `sunset_at`, `sunrise_at`, `is_dark` (for home location)
- `evaluator` — `last_run_at`, `next_sun_check_at`

Does **not** require device discovery to be complete (like settings routes) — rules can be edited while discovery runs, but **actions** are skipped until `device_state` is ready.

### Home location / sun settings

```
GET/PUT /v1/rules/settings/location
```

Body: `{ "lat", "lon", "timezone": "America/New_York" }` — drives sunset calculation. Default: center of the `"house"` geofence if set, else unset (sun conditions fail closed with a clear status error).

---

## Persistence (SQLite)

Add tables via `app/db/models.py` + `bootstrap_schema` (additive only).

| Table | Purpose |
| --- | --- |
| `rule_users` | user_id PK, display_name, tracking_device_label, enabled, updated_at |
| `rule_user_last_location` | user_id PK, lat, lon, accuracy_m, received_at, source |
| `rule_user_geofence_state` | `(user_id, geofence_id)` PK, was_inside, outside_since, inside_since, last_location_received_at, updated_at — geofence edge/dwell transition state |
| `users_sync` | singleton: last_synced_at, source (`my-tracks`) |
| `rule_geofences` | geofence_id PK, label, center_lat, center_lon, radius_m, enabled, owntracks_rid (nullable), updated_at |
| `automation_rules` | rule_id PK, label, enabled, trigger, cooldown_s, conditions_json, actions_json, updated_at |
| `automation_rule_state` | rule_id PK, last_condition_bool, last_fired_at |
| `automation_settings` | singleton: home_lat, home_lon, timezone |

Access through a facade module `app/rules_store.py` (mirrors `device_discovery_store` pattern).

---

## Rule evaluation loop

### Lifecycle

1. **Startup** (in FastAPI lifespan, after discovery succeeds or in parallel — evaluator can idle until `device_state` exists):
   - Load geofences, users, rules from SQLite into `RuleEngine`.
   - Start `RuleEvaluator` asyncio task.
2. **On presence update** — synchronous registry write, then `evaluator.request_evaluation(reason="presence")`.
3. **Periodic tick** — every 60s, re-check conditions (sunset boundary, stale presence). **Today:** timestamp bookkeeping only. **Phase 2c:** evaluate `scheduled` rules whose interval has elapsed.
4. **On rule/geofence CRUD** — reload in-memory snapshot (debounced 500ms).

### Edge detection algorithm

```
for each enabled rule with trigger edge_true:
    current = evaluate_conditions(rule)
    previous = rule_state.last_condition_bool
    if current and not previous:
        if cooldown_elapsed(rule):
            await execute_actions(rule)
            rule_state.last_fired_at = now
    rule_state.last_condition_bool = current
```

### Action execution

- Gate on `app.state.device_state is not None` (log debug skip if discovery incomplete).
- Reuse UI dispatch helpers where possible (`find_kasa_by_host`, `bulk_*` internals) to avoid divergent behavior.
- Log one line per fire: `[rules] fired rule_id=arrive-home-lights actions=3 duration_ms=…`.
- Record `last_error` on partial failure without crashing the evaluator.

### Sunset implementation

Add runtime dependency **`astral`** (small, well-typed, no network) via `uv add astral`.

```python
from astral import LocationInfo
from astral.sun import sun

def is_after_sunset(lat: float, lon: float, tz: ZoneInfo, offset_minutes: int) -> bool:
    ...
```

Compute `sunset` local time; compare `datetime.now(tz)`. Cache `(date, lat, lon, tz) → sunset_dt` for the day.

---

## Desktop web UI

Mobile (`isMobileFormFactor()` / viewport ≤ 768px) **does not** show Rules menu entries or editors. Desktop ☰ menu gains a **Rules** item between Settings and About.

### UI-first: mock data layer (Phase 1)

Before any `/v1/rules/*` routes exist, the web bundle implements the full operator surface against a **typed mock store** in TypeScript. This de-risks UX review (tabs, map draw, rule builder, device pickers) without waiting on SQLite or the evaluator.

**`RulesDataSource` interface** (`web/src/rules-data-source.ts`) — one method per future API call:

| Method | Future HTTP | Mock behavior |
| --- | --- | --- |
| `getStatus()` | `GET /v1/rules/status` | Return fixture below |
| `listGeofences()` / `saveGeofence()` / `deleteGeofence()` | geofence CRUD | In-memory array; map UI reads/writes same store |
| `listUsers()` | `GET /v1/rules/users` | In-memory catalog |
| `getMyTracksUsersSync()` | `GET …/users/sync-status` | Fixture `last_synced_at` |
| `syncUsersFromMyTracks()` | `POST …/users/sync` | Replace from `my_tracks_user_catalog` |
| `listRules()` / `saveRule()` / `setRuleEnabled()` / … | rule CRUD | In-memory |
| `getSettingsLocation()` / `saveSettingsLocation()` | settings location | Fixture home pin (41.194072, -73.888325) |
| `listActionDevices()` | `GET /v1/ui/state` (kasa + tailwind) | **Try live** `UIStateOut` when discovery ready; else mock switches/doors |

**`MockRulesDataSource`** — seeded from `web/src/rules-mock-fixtures.ts` with the motivating scenario:

- Users: `henrique`, `kristen` (Henrique at home coords, Kristen 5 min ago outside).
- Geofence: `house` — 250 m circle at test coordinates from `test_rule_engine.py`.
- Rule: `arrive-home-lights` — both inside + after sunset → two Kasa hosts + one Tailwind door (disabled by default in mock so clicks are safe).
- Status: `is_dark: true`, `condition_currently_true: false`, sample `last_fired_at`.

Mutations update the in-memory store for the browser session (no `localStorage` in v1 — refresh resets). A small **“Mock data”** pill in the Rules dialog header makes the pre-backend state obvious to operators.

**`HttpRulesDataSource`** — added in the wire-up PR; same interface, real `fetch` + `X-Domesti-Api-Key`. Selection at bootstrap:

```typescript
// web/src/rules-data-source.ts — async factory
export async function createRulesDataSource(): Promise<RulesDataSource> {
  try {
    const res = await fetch("/v1/rules/status", { headers: api.authHeaders() });
    if (res.ok) return new HttpRulesDataSource(api);
  } catch { /* server down or route missing */ }
  return new MockRulesDataSource();
}
```

Default **mock on** until `GET /v1/rules/status` exists (404/503 → mock). Optional `esbuild` `define` (`DOMESTI_RULES_FORCE_MOCK=1`) for CI Playwright runs. No `localStorage` toggle — keeps behavior predictable.

**Phase 1 exit criteria:** desktop ☰ → Rules opens a fully interactive hub (all tabs, map draw, rule editor, enable toggles) with no new Python modules beyond what already ships.

### Information architecture

```
☰ Menu
├── Automations       (new — opens Automations hub dialog; first item)
├── Settings          (existing — Tailwind token)
└── About             (existing)
```

Dialog title: **Automations**. Internal tabs use **Rules** (not “Automations”) for the rule list/editor tab.

### Rules hub (modal / full-height dialog)

Use the existing `settings-dialog` visual system (`app/api/static/index.html` CSS) for consistency.

**Tabs or sections:**

1. **Status** (default tab)
   - User cards: name, last seen (“3 min ago”), map pin or lat/lon text, badges for which geofences they’re inside.
   - Sun row: “Sunset 7:42 PM — dark now” / “Light until 7:42 PM”.
   - Rule cards: name, enabled toggle, “conditions met” indicator, “last fired 2h ago”.

2. **Rules**
   - List of rules with enable/disable, edit, delete.
   - “Add rule” → editor (see below).

3. **Geofences** — Leaflet + OpenStreetMap editor (desktop; port UX from my-tracks `/geofences/`)
4. **Users** (read-only)
   - Sync status row: user count, last synced time, **Sync from my-tracks** button (`POST /v1/rules/users/sync`).
   - List: display name, `user_id`, tracking device label; mini OSM map per person (latest location + geofences).
   - No add/edit forms — roster arrives via `POST /v1/rules/users/sync` from my-tracks.

### Rule editor (desktop)

Form-driven builder mapping to the JSON schema (no raw JSON textarea in v1 unless “Advanced” accordion):

| Section | Controls |
| --- | --- |
| Name | text |
| Trigger | select: “When conditions become true (arrival)” |
| Who | multi-select users |
| Where | select geofence |
| When | checkbox “Only after sunset” + optional offset minutes |
| Actions | repeatable rows: action type × device picker (populated from `/v1/ui/state` kasa/tailwind lists) |
| Cooldown | number (seconds), default 300 |

**Device picker** loads discovered devices from `UIStateOut` — editor disabled with hint until discovery completes.

### Geofence map editor (desktop — parity with my-tracks)

Port the interaction model from `my-tracks/web_ui/templates/web_ui/geofences.html` into TypeScript under `web/src/`. This is **not** a separate page — it lives inside the Rules hub **Geofences** tab as a wide panel (dialog `max-width` bumped to ~900px when that tab is active).

**Dependencies** (`web/package.json`):

- `leaflet` + `@types/leaflet` — same 1.9.x line as my-tracks
- Tiles: `https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png` (no API key; LAN-only usage is fine)

**Draw flow** (identical state machine to my-tracks):

1. **Idle** — existing geofences rendered as `L.circle` overlays; table below map.
2. **Draw new** — “Draw geofence” → click map for **center** → mousemove rubber-bands radius → second click fixes radius → form opens with lat/lon/radius pre-filled → operator enters label + slug (`geofence_id`) → `saveGeofence()` on data source (mock in Phase 1).
3. **Edit** — table row “Edit” loads circle on map, highlights row, form pre-populated → save via data source.
4. **Cancel** — Escape or Cancel clears preview layers.

**Map chrome:**

| Element | Source |
| --- | --- |
| Initial center / zoom | `getSettingsLocation()` home lat/lon, else first geofence, else world |
| Home pin (🏠) | `automation_settings` — same as my-tracks `user_profile.home_*` |
| User markers | Status tab / geofence tab: latest location per user as small dots (distinct color from geofence circles) |
| Fit bounds | All enabled geofence circles (+ home) on load |

**Not ported from my-tracks** (different product surface):

- “Sync to device” / `setWaypoints` — stays in my-tracks until export API (phase 2).
- Per-user Django form POST — domesti-bot uses JSON API + fetch.
- Per-user `TransitionAction` email rules on the geofences page.

**Theming:** reuse domesti-bot CSS variables (`--accent`, `--card-bg`, `--border`) for map toolbar buttons and circle stroke color so the map matches the tile dashboard in light/dark mode.

**Mobile:** geofence tab hidden on compact layout (same gate as Rules menu) — editing geofences requires desktop.

### Polling

- **Mock (Phase 1):** no background poll; status refreshes on tab focus and after local mutations.
- **Live (Phase 2+):** Status tab refreshes every 10s via `HttpRulesDataSource.getStatus()`.
- No optimistic UI required for v1 (low frequency).

### TypeScript modules

Split when `main.ts` grows:

- `web/src/rules-mock-fixtures.ts` — seed data for motivating scenario
- `web/src/rules-data-source.ts` — `RulesDataSource`, `MockRulesDataSource`, `HttpRulesDataSource`
- `web/src/rules-dialog.ts` — hub + rule editor DOM (depends only on `RulesDataSource`)
- `web/src/geofence-map.ts` — Leaflet setup, draw state machine, circle layer sync
- `web/src/types.ts` — `RuleOut`, `GeofenceOut`, `RulesStatusOut`, etc. (mirror future `schemas.py`)

---

## Code organization (Python)

| Module | Responsibility |
| --- | --- |
| `app/rule_engine.py` | Core types: keep `Device`, geofence math, condition evaluation primitives; flesh out `Rule`, `RuleEngine` |
| `app/rules_conditions.py` | Deserialize JSON conditions → evaluators |
| `app/rules_actions.py` | Deserialize actions → async dispatcher |
| `app/rules_store.py` | SQLite CRUD facade |
| `app/presence_store.py` | In-memory + persist latest location |
| `app/sun_times.py` | Astral wrapper |
| `app/rule_evaluator.py` | Background loop, edge detection, cooldown |
| `app/api/rules_routes.py` | FastAPI router (`/v1/rules`, `/v1/presence`) |
| `app/api/schemas.py` | Pydantic models (extend) |

`RuleEngine` public API sketch:

```python
class RuleEngine:
    def evaluate_rule(self, rule_id: str) -> bool: ...
    async def fire_rule(self, rule_id: str) -> FireResult: ...
    def reload_from_store(self) -> None: ...
```

---

## Phased delivery (stacked PRs)

Two phases: **(1) web UI with mocks** — validate UX end-to-end in the browser; **(2) backend** — implement the API/evaluator the UI already expects, then swap `MockRulesDataSource` → `HttpRulesDataSource`.

```mermaid
flowchart LR
  subgraph phase1 [Phase 1 — Web UI]
    M[Mock fixtures]
    UI[Rules hub + map + editor]
    M --> UI
  end
  subgraph phase2 [Phase 2 — Backend]
    API["/v1/rules/*"]
    ENG[RuleEngine + evaluator]
    API --> ENG
  end
  UI -.->|wire-up PR| API
```

---

### Phase 1 — Web UI (mocked data)

No new Python rule modules in this phase (existing tile server unchanged except static CSS/HTML tweaks).

#### PR1 — `feat/rules-ui-types-and-mocks`

- `web/src/types.ts` — `RuleOut`, `GeofenceOut`, `UserOut`, `RulesStatusOut`, … aligned with planned Pydantic models.
- `web/src/rules-mock-fixtures.ts` — Henrique/Kristen/house/`arrive-home-lights` seed.
- `web/src/rules-data-source.ts` — `RulesDataSource` + `MockRulesDataSource` (in-memory CRUD).
- Unit-free; `pnpm run typecheck` only.

#### PR2 — `feat/rules-hub-desktop-ui`

- ☰ **Rules** menu item (desktop only; hidden on compact/mobile).
- Rules hub dialog: **Status**, **Rules**, **Users** tabs wired to mock data source.
- Rule list + enable toggle + **rule editor** form (users, geofence select, after-sunset, device action rows).
- Device picker: use live `/v1/ui/state` when discovery ready, else mock device list from fixtures.
- “Mock data” pill in dialog header.
- `settings-dialog` CSS extensions in `index.html`.
- Playwright: Rules menu absent ≤768px; hub opens and shows seeded rule.

#### PR3 — `feat/geofence-map-ui`

- `pnpm add leaflet` + `@types/leaflet`.
- `web/src/geofence-map.ts` — draw/edit state machine ported from my-tracks `/geofences/`.
- **Geofences** tab: OSM tiles, circle overlays, draw toolbar, table, user dots from mock status.
- Wide dialog layout when Geofences tab active (~900px).
- Playwright: draw mode adds `crosshair` class; seeded `house` circle renders (tile fetch not asserted in CI).

**Phase 1 milestone:** merge PR1–PR3 → operators can click through the full rules UX on the LAN dashboard with zero backend work.

---

### Phase 2a — File-backed evaluator (shipped)

Ship production automations from `automation-rules.json` **before** SQLite **rule** tables or in-UI rule CRUD. **Status:** core track **complete** (A1–A4 + inspector). Rule definitions remain file-backed until Phase 2b.

#### PR-A1 — `feat/automation-rules-bundle` (merged #221)

- `automation-rules.json.example` + gitignore `automation-rules.json`.
- `conditions.any` / `conditions.all` nested types in `web/src/types.ts`.
- Update this plan + `MY_TRACKS_INTEGRATION_PLAN.md` D4 pointer.

#### PR-A1b — `feat/rules-ui-json-bundle` (merged #222)

- `app/automation_rules_loader.py` + Pydantic `RuleOut` schemas.
- `GET /v1/rules`, `GET /v1/rules/{id}`, `GET /v1/rules/settings/location`.
- Automations UI reads the bundle (read-only Rules tab; pill shows `automation-rules.json`).
- Nested `all`/`any` rule summaries in `web/src/rule-summary.ts`.

#### PR-A1c — `feat/rules-ui-read-only-inspector` (shipped)

- Read-only **inspector** (`openRuleInspector` in `web/src/rule-inspector.ts`): conditions (nested `all`/`any`), device actions, cooldown, accuracy threshold, cron / `fire_once_per_local_day`, notify email, trigger, rule id.
- **Rules** tab (read-only / file-backed mode): click rule card → inspector. **Status** tab: click rule name → inspector.
- No Save, no enable toggle, no Add/Delete in read-only mode — file bundle remains source of truth until Phase 2b. (Mock data source still exposes the Phase 1 editor for local UI dev.)

#### PR-A2 — `feat/rule-conditions-and-astral` (shipped)

- `astral` sunset; `app/rule_conditions.py` — geofence (haversine + SQLite), sunset, nested `any`/`all`.
- `GET /v1/rules/status` — `RulesStatusOut` (users, geofences, per-rule condition rows, sun row, scheduled detail).
- Removed `web/src/rules-evaluate.ts`; Status tab polls server only.

#### PR-A3 — `feat/rule-actions-dispatch` (shipped)

- `app/rule_actions.py`: label → device resolution, Kasa actions, SMTP rule notifications.

#### PR-A4 — `feat/rule-evaluator-location-ingest` (shipped)

- `app/rule_evaluator.py` — asyncio `RuleEvaluator` (lifespan + background tick + `create_task` on ingest).
- Hook after `upsert_user_location`; edge + cooldown + `last_fired_at` persistence; accuracy grace deferrals.
- Hermetic tests for production rule shapes (arrival, west-point, scheduled).

### Phase 2b — Rule definition persistence (deferred — next major track)

**Note:** Geofence CRUD, user roster sync, and presence ingest **already ship** via `rules_store` and related routes. Phase 2b here means persisting **automation rule rows** (conditions, actions, triggers) and wiring the Automations UI Save/Edit/Delete to HTTP — not re-building geofences/users.

Pydantic schemas in `app/api/schemas.py` **match** the TypeScript types from PR1. The wire-up PR is the contract gate.

#### PR4 — `feat/rules-persistence-and-geofence-utm`

- UTM zone auto-selection (replace hardcoded 18N).
- SQLite tables + `rules_store` for geofences (`owntracks_rid`, `enabled`) and `rule_users` + `users_sync` metadata.
- Geofence CRUD API; optional `POST /v1/rules/geofences/import`.
- `GET /v1/rules/users` + sync-status (read-only roster).
- Hermetic tests; Haversine-vs-UTM spot-check with my-tracks coordinates.

#### PR5 — `feat/users-sync`

- `POST /v1/rules/users/sync` — full-catalog snapshot from my-tracks.
- `POST /v1/rules/users/sync` + `GET …/sync-status` (operator pull fallback).
- Persist `tracking_device_label`, `users_sync.last_synced_at`.
- Hermetic tests: unknown user rejected by presence ingest until roster webhook runs.
- **Companion (my-tracks):** `feat/domesti-users-sync` (startup + user/device hooks).

#### PR6 — `feat/presence-webhook-ingest`

- `UserLocationRegistry` + `POST /v1/webhooks/location_update` + `PUT /v1/presence/{id}` (debug).
- Parse ISO-8601 `timestamp` (my-tracks format).
- **Companion (my-tracks):** `feat/domesti-presence-relay` after PR5 roster is live.

#### PR7 — `feat/sun-times-service`

- `uv add astral`
- `automation_settings` + `GET/PUT /v1/rules/settings/location`
- `SunTimesService` + frozen-clock tests.

#### PR8 — `feat/rule-engine-core`

- Rule tables + `RuleEngine` condition evaluation (geofence + sunset + boolean ops).
- Rule CRUD API; **no firing yet**.
- Extend `test_rule_engine.py` for Henrique+Kristen scenario.

#### PR9 — `feat/rule-evaluator-and-status-api`

- `RuleEvaluator` asyncio task + action dispatcher.
- `GET /v1/rules/status` (shape matches `RulesStatusOut`).
- Simulated presence + `SimulatedSwitchDevice` tests.

#### PR10 — `feat/rules-ui-http-wire-up`

- `HttpRulesDataSource` implementation.
- Default to HTTP when `GET /v1/rules/status` returns 200; remove or dim “Mock data” pill.
- Import flow: optional button in Geofences tab calling `POST …/geofences/import` (paste JSON).
- End-to-end: edit rule in UI → persists across server restart.

#### PR11 — `docs/rules-operators-guide`

- my-tracks roster + presence webhook env vars, cutover checklist, API key on LAN.

### Phase 2c — Scheduled rules and device-state conditions (shipped)

**Motivating automation A (shipped, migrated to `edge_true`):** during dark hours (sunset→sunrise via `any[after_sunset, before_sunrise]`), when **either** Resident A or Resident B **arrives** home (`edge_true` + `users_inside_geofence` in an `any`), schedule `turn_off` of the arrival lights **10 minutes later** (`delay_s=600`). Complements `evening-arrival-home-lights` (which turns them on on arrival). Example rule: `evening-lights-off-both-home` in `automation-rules.json.example`.

**Motivating automation B (shipped — Phase 2d):** after sunset, if **either** Resident A or Resident B is currently inside the home geofence, turn on **Kitchen lamp**, **Living room lamp**, and **Living room lamp2** — but **at most once per local calendar day** (0 or 1 fires per evening; no repeat until the next day even if the cron keeps ticking). See [fire_once_per_local_day](#design-fire_once_per_local_day-on-scheduled-rules-shipped).

This class of automation is **not** representable with `edge_true` + location-ingest alone:

| Requirement | `edge_true` (shipped) | `scheduled` + cooldown (shipped) | Gap |
| --- | --- | --- | --- |
| `after_sunset` | Yes | Yes | — |
| User(s) inside home (steady state) | Only on **enter** edge | Yes (`users_inside_geofence` on each tick) | — |
| Both users inside for **> N minutes** | No | Yes (`users_inside_geofence_for_s`) | — |
| Lights **are on** / **off** predicates | No | Yes (`devices_any_on` / `devices_all_on`) | — |
| Re-check every **15 minutes** | No | Yes (`schedule_cron`) | — |
| **At most one fire per local day** | No (edge per arrival) | No (rolling `cooldown_s` only) | **`fire_once_per_local_day`** (shipped) |

#### Design: `scheduled` trigger (shipped)

Per-rule cron expression (required when `trigger` is `scheduled`):

```json
{
  "trigger": "scheduled",
  "schedule_cron": "*/15 * * * *"
}
```

Use standard **5-field cron** (`minute hour day month weekday`). The home timezone from `settings_location.timezone` in the rule bundle anchors evaluation (same clock as `after_sunset` / local-time conditions). **`croniter`** computes the next fire time.

Semantics (shipped):

- On each evaluator tick (sleeps until the earliest `next_evaluate_at` or **60s** max idle), consider scheduled rules whose `next_evaluate_at <= now`.
- Build `RuleEvaluationContext` (presence, sun, geofences, `geofence_inside_since`, device cache) from `app.state.device_state` when needed.
- If **all** conditions are met and `cooldown_s` has elapsed → run `device_actions` / `notify_on_fire` (same dispatcher as `edge_true`).
- Set `next_evaluate_at` to the next `croniter` match after `now` regardless of fire outcome (housekeeping cadence).
- Fire log includes `source=scheduled` (mirrors `source=deferred` on accuracy grace).
- `min_location_accuracy_m` and `accuracy_edge_grace_s` apply to presence reads used in dwell / inside checks on scheduled ticks (same as location path).

Scheduled rules are explicitly timer-driven and may read device cache without any webhook.

Default repeat semantics: **while conditions stay true**, a scheduled rule may fire again on a later cron tick once `cooldown_s` elapses. For **at most one fire per local calendar day**, use `fire_once_per_local_day` (below).

#### Design: `fire_once_per_local_day` on scheduled rules (shipped)

**Problem:** Operators want “turn the lights on when someone is home after sunset” without re-firing every 15 minutes all evening. A long `cooldown_s` (e.g. 86400) is a poor substitute — it is a **rolling** window, not aligned to local midnight, and can still allow two fires in one calendar evening if timing lines up badly.

**Solution:** optional boolean on `RuleOut`, **only valid when `trigger` is `scheduled`**:

```json
{
  "fire_once_per_local_day": true
}
```

- **Default:** `false` (omit field) — preserves today’s repeat-while-true + `cooldown_s` behavior.
- **When `true`:** after a successful fire, suppress any further fires until the **next local calendar date** in `settings_location.timezone` (same IANA zone as `after_sunset` / cron). Cron evaluation **continues** (`next_evaluate_at` still advances); only the **fire** path is gated.
- **“Local day” boundary:** midnight in `settings_location.timezone` (00:00:00 → next day). Compare `date(last_fired_at)` vs `date(now)` in that zone.
- **State:** reuse persisted `last_fired_at` from `rule_fire_state` / `_RuleRuntimeState`; no new SQLite column required for v1.
- **Restart:** if `last_fired_at` falls on **today** (home tz), treat as already fired today — still 0–1 fires per day across restarts.
- **Interaction with `cooldown_s`:** both must pass. For once-per-day rules, set a modest `cooldown_s` (e.g. 300) to debounce double-fires on the same tick; the daily cap is the real guard.
- **Status API:** when capped, condition rows still evaluate live; add rule-level detail such as `Already fired today (next eligible after local midnight)` on the scheduled rule summary or a dedicated status field.
- **Logs:** `[rules] scheduled evaluate rule_id=… met=true` then `reason=daily_cap` with `last_fired_local_date=…` when skipped.

**Evaluator change (summary):** in `_evaluate_scheduled_rules`, after `evaluation.all_met` and before `_cooldown_elapsed`, if `rule.fire_once_per_local_day` and `last_fired_at` is the same local date as `now`, skip fire (log `daily_cap`).

**Schema / validation:**

- `fire_once_per_local_day: bool | None` on `RuleOut` (default `false`).
- Reject `fire_once_per_local_day: true` when `trigger` is not `scheduled`.
- Web: `web/src/types.ts`, rule inspector read-only checkbox/label.

**Example bundle rule (operator shape — home geofence + roster ids from production `automation-rules.json`):**

```json
{
  "id": "evening-interior-lights-on-anyone-home",
  "label": "Turn on interior lamps when anyone home after sunset (once per day)",
  "enabled": true,
  "trigger": "scheduled",
  "schedule_cron": "*/15 * * * *",
  "fire_once_per_local_day": true,
  "cooldown_s": 300,
  "min_location_accuracy_m": 50,
  "notify_on_fire": false,
  "conditions": {
    "all": [
      {
        "type": "after_sunset",
        "offset_minutes": 0,
        "window_end": "midnight"
      },
      {
        "type": "any",
        "conditions": [
          {
            "type": "users_inside_geofence",
            "geofence_id": "hcma-250m-around-home",
            "user_ids": ["hcma"]
          },
          {
            "type": "users_inside_geofence",
            "geofence_id": "hcma-250m-around-home",
            "user_ids": ["kristen"]
          }
        ]
      }
    ]
  },
  "device_actions": [
    { "family_id": "kasa", "device_id": "Kitchen lamp", "action": "turn_on" },
    { "family_id": "kasa", "device_id": "Living room lamp", "action": "turn_on" },
    { "family_id": "kasa", "device_id": "Living room lamp2", "action": "turn_on" }
  ]
}
```

**Expected behavior:**

1. After local sunset, every 15 minutes the rule is **evaluated**.
2. If **either** `hcma` or `kristen` is inside `hcma-250m-around-home` (last stored location, accuracy gate applies), conditions are met.
3. On the **first** such tick with no fire yet **today**, run the three `turn_on` actions (and email if `notify_on_fire`).
4. Later ticks the same evening: `met=true` but **skipped** (`daily_cap`) until after local midnight.
5. Next evening: eligible again (0 or 1 fire).

**Contrast with `evening-arrival-home-lights` (`edge_true`):** arrival rule fires on **enter** after sunset (good for garage approach lighting). This rule covers “someone is **already** home when evening starts” or “arrived earlier” without requiring a fresh geofence edge — but only **once** per night.

**Contrast with `evening-lights-off-both-home`:** off rule fires on **arrival edge** during dark hours and schedules `turn_off` 10 min later (`delay_s=600`); on rule uses **anyone home** + **once per day** — complementary, not duplicate.

**Not in scope for Phase 2d:** `fire_once_per_local_day` on `edge_true` (edge + daily cap is a different product); persisting “fired date” separately from `last_fired_at` (derive from timestamp unless we later need “fired today but rolled back”).

#### Design: geofence dwell — `users_inside_geofence_for_s`

```json
{
  "type": "users_inside_geofence_for_s",
  "geofence_id": "hcma-250m-around-home",
  "user_ids": ["hcma", "kristen"],
  "min_inside_s": 600
}
```

True when every listed user is currently inside **and** `now - inside_since[user, geofence] >= min_inside_s`.

**Evaluator state:** `_geofence_inside_since: dict[tuple[str, str], float]` — mirror of shipped `_geofence_outside_since` used for enter debounce. Updated on every location ingest when inside/outside flips; cleared on leave.

**Persistence:** `rule_user_geofence_state` in the discovery SQLite file stores `(user_id, geofence_id) → was_inside, outside_since, inside_since`. The evaluator loads this on startup and upserts on every edge-accuracy transition. Rows missing on first boot are backfilled once from scoped location history.

**Live gap reconcile:** when edge-accuracy location ingest shows a user outside but in-memory `outside_since` is newer than history implies (webhook gaps, coarse GPS), the evaluator expands `outside_since` from history before evaluating enter edges.

**Startup seed:** load persisted rows; backfill missing keys from history; no full per-user history walk on every restart once rows exist.

**Restart behavior:** dwell and outside debounce clocks survive restart via `rule_user_geofence_state` (history backfill only for pairs without a persisted row).

**Location history pruning:** `prune_user_location_history` runs after each stored webhook and when retention settings change. It deletes rows from `rule_user_location_history` only — it never reads or rewrites `rule_user_geofence_state`. Dwell/edge columns are updated on live edge-accuracy ingest (`_persist_geofence_transition_state`), so `outside_since` / `inside_since` captured at transition time survive routine prunes while the server is ingesting locations.

**Known gap (offline + pruned history):** History backfill and live gap reconcile only see readings still retained (`max_age_s` ∪ `min_keep_count`). If the evaluator was down long enough that no row was persisted (or the row is stale vs. the latest reading) *and* the true inside/outside streak started before that window, restart cannot reconstruct the full streak.

**Implications when the gap bites:**

- **Enter-edge rules (`edge_true`, e.g. arrive-home):** `outside_since` may be missing or anchored only to the oldest retained outside reading inside the window, not the real leave time. Enter debounce (default 300s away before an enter edge counts) can be **too short** — the first good-accuracy inside fix after restart may fire the rule even when the user was only briefly outside or the GPS point is a boundary flutter, not a genuine return from a trip.
- **Inside-dwell rules (`users_inside_geofence_for_s`):** `inside_since` may be seeded to a recent inside reading (or left unset until the next dwell-eligible fix) instead of the true arrival. Scheduled rules that require “inside for N minutes” can **delay** until N minutes elapse from the reconstructed timestamp, even if the person has been home much longer.
- **Status / operator visibility:** `/v1/rules/status` dwell detail (e.g. “inside 3 min (need 10 min)”) can **under-report** how long someone has actually been home after a bad restart seed.
- **Leave edges:** less common, but a stale `was_inside` vs. latest geometry mismatch can produce a spurious leave transition on the first edge-accuracy update after restart, then a debounced re-enter — usually visible as a flicker in transition logs, not a second device action if cooldown/debounce still apply.
- **When risk is low:** evaluator running continuously while locations ingest; persisted rows updated on each edge-accuracy transition; default retention (24h ∪ 20 readings) usually covers debounce/dwell lookbacks once rows exist.
- **When risk is elevated:** prolonged outage or `--no-rules` deploy gap across a real leave/return; first boot with an empty `rule_user_geofence_state`; tightening retention (shorter `max_age_hours` / smaller `min_keep_count`) while the server is stopped.

Not addressed in code today. Optional future hardening: snapshot streak anchors before aggressive retention changes, reconcile persisted rows on prune, or refuse to shrink retention while geofence rows reference timestamps outside the new window (tracked here for operators).

Status API: condition row detail like `hcma inside 12 min (need 10 min)` / `kristen outside`.

#### Design: reading-kind subscribe contract (#670 / #672)

Authoritative subscribe contract for **reading-kind** wakes (numeric sensor samples). Implementation shipped in #668 / #673; this section closes the remaining #670 acceptance (non-EP1 out of scope + full subscribe shape).

**Subscribe contract:** a rule “subscribes” to readings of kind **K** for device **D** during window **W** when **all** of the following hold:

1. `enabled: true`
2. `triggers` includes `device_state` (reading wakes do **not** need `schedule_cron` / `scheduled`; prefer omitting both)
3. Conditions include `ep1_reading_compare` on device **D** with `metric` = **K** (the compare may nest under `any` / `all`; an optional activation window must be **top-level** — see below)
4. Optional activation window **W** — one of:
   - **Top-level** `local_time_window` (not nested under `any` / `all`; nested windows are rejected at validation): eligibility wake at today's `start_hhmm` (same idea as astronomical sunset eligibility). Outside the window the condition fails, so reading wakes cannot fire the rule. If the process starts while the window is already open, eligibility evaluates promptly (not deferred to tomorrow's `start_hhmm`).
   - Astronomical daylight eligibility (`daylight` / sunrise–sunset style gates): same one-shot eligibility pattern as other `device_state` daylight rules — no hand-rolled cron.
5. After eval, caps still apply: `fire_once_per_local_day`, `cooldown_s`, etc.

**Wake routing table** (when a rule uses `triggers` including `device_state`):

| Wake source | Matched rules |
| --- | --- |
| Bool transition (occupancy / switch / door / …) | Enabled `device_state` rules that watch the device via matching **bool** conditions (`devices_all/any_in_state`, `devices_any_in_state_for_s`, `devices_any_transitioned_to_state`) — including mixed rules that also have `ep1_reading_compare` |
| EP1 reading push (`illuminance` / `temperature` / `humidity`) | Enabled `device_state` rules with `ep1_reading_compare` on that device **and** the same `metric` |

**`ignore_expected_device_changes` (opt-in, default false; #694):** when true, a **bool** `device_state` wake skips fire if `is_expected_device_change(family, device)` is live for the waking device (same store vacation anomaly uses for UI/rule actions). Reading-kind wakes are unaffected. Existing rules keep prior behavior until they set the flag.

**`dry_run` (opt-in, default false):** a rule with `dry_run: true` evaluates and fires exactly as it would live (same conditions, cooldown, daily cap and held-off handling) but runs no device action and enqueues no delayed one. It requires `notify_on_fire`, because the email is the only output: the subject is "domesti-bot rule fired (dry run): <label>", the body says no device was changed and lists what it would have done (for example "Open Kristen's side (Tailwind)", with the delay for delayed actions), and the footer is `Sent by: domesti-bot · Rule <rule-id> (dry run)`. Use it to watch a new rule on real events before letting it act; remove the flag to go live. The Automations editor keeps the flag when a dry-run rule is saved, and the inspector shows it.

**Garage door on arrival (#833):** `automation-rules.json.example` ships three rules, disabled and `dry_run`, that open the garage door on the side of the car being driven. If Henrique and Kristen enter the house geofence within 60 s of each other (`users_arrived_together`, edge-triggered, so it fires on the second person's enter) Kristen is assumed to be driving and her door opens. Otherwise a `dwell_satisfied` rule per person fires once that person has been inside for 60 s while the other has been outside for more than 5 minutes (`users_outside_geofence_for_s` with 301 s, one second past the end of the inclusive 300 s window), and opens their own door. The alone rules use `max_inside_s: 300`, so they act only while that person has been inside for 60 to 300 s: without the bound, someone who has been home for hours (for example after the other person left) would satisfy "inside 60 s, other outside" on their next location report and open a door for nobody. The price is that they need a location report inside that window. Requiring the other person to have been outside for longer than the whole window also means a person who leaves soon after a joint arrival cannot make the one who stayed open a second door. At most one rule acts per arrival: when the other person is inside, the alone rules are unmet and, once the gap passes 60 s, so is the together rule. The together rule reads each user's arrival from their last ten minutes of stored fixes and needs an accurate fix outside the geofence before the inside ones (#847). Which one acts depends on the order the server receives the two reports, so a delayed report from the second person lets the first person's rule act. A stale or low-accuracy location for the other person is read from the last good fix, which is usually outside, so the heuristic can pick the wrong side. Each rule opens a door only when it is closed. With `dry_run` the email names the door it would have opened and nothing moves. `tests/python/test_garage_arrival_scenarios.py` runs the example rules end to end.

**Detection → action lag from INFO logs (#699):**

1. `[device] state-transition family_id=… device_id=… metric=bool prior=… current=…` — true prior≠current bool flips on the wake notifier (all families that call `note_bool_transition`; first-sample seeds are silent; numeric reading wakes are not logged at INFO to avoid illuminance floods).
2. `[rules] dwell-streak family_id=… device_id=… state=… since=…` when the evaluator starts/resets a device bool dwell streak; `[rules] dwell-streak-reset …` when the streak is dropped (unknown/reconnect).
3. Existing `[rules] dwell-satisfied evaluate` / `[rules] fired` lines — correlate with streak `since` and the transition timestamp to split sensor→streak≈0, streak→satisfied≈`min_duration_s`, and satisfied→fire (evaluator queue).

Occupancy entity pushes **never** emit a reading wake — they only go through the bool path. The first known occupancy sample after notifier (re)start seeds a bool-rule evaluation **only when** `on_bool_seed` is configured (server runtime always configures it; no vacation anomaly on seed). Later samples invoke `on_bool_transition` for **both** `true → false` and `false → true` (and `true/false → None` / reconnect unknowns when the prior was known); the server schedules rule eval on every such transition and vacation anomaly only on real prior→current transitions. Lux wakes therefore do not re-evaluate occupancy-only rules, and vice versa. Reading wakes fire only when the numeric sample **changes** (the first sample seeds without waking; reconnect replays of the same value are ignored).

A rule may combine bool conditions and `ep1_reading_compare` (including on the same EP1 device): a reading wake matches via the reading branch and a bool wake via the bool branch; each wake still evaluates the **full** condition tree.

**Out of scope (closes #670 “other families” AC):** only **EP1** currently streams numeric sensor readings into `DeviceRuleWakeNotifier.note_reading`. Families that expose on/off / playing / door state feed **bool transitions** into the notifier for live tiles and vacation anomaly. **Bool device-state rule predicates** today accept Kasa, Sonos, Vizio, EP1 occupancy, and Tailwind open/closed; Google Cast (`androidtv`) is rejected at validation (`supported_by_family` is false for every condition state). None of the non-EP1 families produce reading-kind wakes. When a future family streams numeric samples, the extension recipe is: push via `note_reading` (generalize the metric enum as needed), add a compare condition type plus a `rule_watches_*` filter parallel to `ep1_reading_compare`, and extend this table. Until then, non-EP1 reading sources are intentionally out of scope.

**Motivating rule** (`daylight-dark-house-lights-on` in `automation-rules.json.example`): `triggers: ["device_state"]` + `daylight` + `ep1_reading_compare` — no `*/5` cron, no hand-rolled schedule. For evening clock windows, pair the same reading compare with a top-level `local_time_window` instead of `daylight` (prefer window eligibility over `schedule_cron`).

#### Design: stay out of the way after a manual off — `device_not_manually_off_within`

```json
{
  "type": "device_not_manually_off_within",
  "device": { "family_id": "kasa", "device_id": "<mac>", "display_name": "Master bedroom light" },
  "window_s": 3600
}
```

Met unless a person turned the device off through domesti-bot (the web UI or the CLI/REPL) less than `window_s` seconds ago. Put it next to a rule that turns a light on so the rule does not fight someone who just switched the light off.

- **What counts:** a turn-off issued from the UI (per-tile toggle) or the CLI/REPL. The time is stored in the `device_manual_off` SQLite table, so a restart inside the window does not forget it. A second manual off restarts the window; a manual turn-on clears it.
- **What does not count:** rule actions, the per-family and global bulk "turn off everything" buttons, and changes made outside domesti-bot (a wall switch, the vendor app). domesti-bot does not watch for those.
- **Family:** Kasa only for now, since that is the only family whose UI and CLI turn-offs are recorded. Other families are rejected at validation.
- **Fails closed:** the condition is unmet while discovery is not ready and when the device reference does not resolve to a discovered device (stale or misspelled), so a rule whose action still reaches the light cannot turn it on inside the window. A resolved device with no record is met.
- **Not a `device_state` watch:** it does not count as a device reference for the `device_state` trigger, which needs a bool-state or EP1 reading condition to wake on. Its device reference is still validated, so an unknown or stale device shows up as a reference issue.
- **Status text:** "Master bedroom light was turned off by hand 22 min ago; waiting 38 min more".
- **No wake at the end of the window, on purpose:** it is an instant gate and adds no wake of its own. A rule blocked by it is simply not re-checked when the window ends, so "stay out of the way" lasts until the rule's next real trigger: the next cron time of a `scheduled` rule, the next edge of an `edge_true` rule, the next dwell of a `dwell_satisfied` rule. Re-checking at `last_manual_off_at + window_s` would turn the light back on an hour after someone switched it off, which is the surprise this condition exists to prevent.
- **Held-off notice (domesti-bot#838):** when a trigger fires a rule and this condition is the only thing that is not met, the `[rules] skipped` log line uses `reason=held_off_manual_off` (other blockers keep `reason=conditions_not_met`), and a rule with `notify_on_fire` also emails its `notification_emails` the reason: what triggered it, which device was turned off by hand and when, how much of the window is left, and that the rule acts again only on its next trigger. The subject is "domesti-bot rule held off: <label>" and the footer is `Sent by: domesti-bot · Rule <rule-id> (suppressed)`. One notice goes out per rule per manual-off episode, so an edge rule with GPS jitter does not send a burst: the newest manual-off time mailed for each rule is kept in the `rule_held_off_notice` table (one row per rule, pruned to the current rule set), so a restart does not repeat it, and a newer turn-off is mailed again. A failed send is retried no sooner than five minutes later and never aborts evaluating other rules. Holds nested inside `all` or `any` groups count too, when nothing else blocks the group. For an edge-triggered rule the geofence rows describe the trigger itself, so they never count as other blockers. The mail does not say whether the turn-off came from the UI or the CLI because only the time is stored.

#### Design: device-state conditions

```json
{
  "type": "devices_any_on",
  "devices": [
    { "family_id": "kasa", "device_id": "Front door lights" },
    { "family_id": "kasa", "device_id": "Garage outside lights" }
  ]
}
```

- **`devices_any_on`:** met when **any** listed device is on or playing (motivating rule: turn off if either arrival light is still on, or pause media when everyone is away).
- **`devices_all_on`:** met when **all** listed devices are on or playing (future “all clear” rules).

Reads **cached** state from `DeviceStateWatcher` / manager objects — Kasa `is_on`, Sonos `is_playing`, Vizio `ui_power_state()` — same source as the tile UI, not a live LAN round-trip on every tick. If `device_state` is `None` (discovery incomplete), condition is **unmet** with detail `discovery not ready`.

**Shipped families (bool device-state predicates):** Kasa, Sonos, Vizio, EP1 occupancy, and Tailwind open/closed. Google Cast is not a device-state predicate (validation fails for `androidtv`).

#### Design: react to a device turning on — `devices_any_transitioned_to_state` (#848)

```json
{
  "type": "devices_any_transitioned_to_state",
  "devices": [{ "family_id": "kasa", "device_id": "<mac>", "display_name": "Basement bottom of stairs" }],
  "state": "on"
}
```

Met only on the `device_state` pass caused by a listed device changing **into** `state` from the opposite state (off → on, closed → open, clear → occupied, paused → playing). Motivating rule: a basement light is switched on by its own presence sensor, which domesti-bot cannot read, so the only signal is the light's power state; when it turns on between 06:30 and 09:30 or between 19:00 and 22:00, turn on the lamp and LEDs too. Pair it with a top-level `local_time_window` (or an `any` of several) and `turn_on` actions.

- **Where the change comes from:** the family's polling watcher calls `DeviceRuleWakeNotifier.note_bool_transition`; a real prior ≠ current change reaches the runtime as a `DeviceBoolTransition`, which `RuleEvaluator.schedule_device_state_change(..., transition=...)` keeps per device until its (coalesced) evaluation runs and puts on `RuleEvaluationContext.device_transition`. A newer change for the same device replaces one that was not evaluated yet.
- **What never satisfies it:** the first reading after a restart (seed wake), a change from or to an unknown reading, reading wakes, scheduled / eligibility / dwell passes, and the Status tab (which shows "Waiting for … to change to on").
- **Re-fire:** every new off → on change inside the window fires again (subject to `cooldown_s` and `fire_once_per_local_day`). A light the sensor switches off after vacancy and back on at the next detection fires each time.
- **Rule shape (validation):** at most one such condition, at the top level of `conditions.all`, and `triggers` must be exactly `["device_state"]`. These rules get no window-open eligibility wake: a light already on when the window opens must not fire. Because of that, they may nest `local_time_window` conditions under an `any` (for example 06:30–09:30 or 19:00–22:00, and a window may cross midnight), and the rule fires when the change happens inside any of them. Nothing else about window shape is relaxed: top-level windows are AND-ed, so a second top-level `local_time_window`, or a sun-anchored condition next to a window, is still rejected.
- **`ignore_expected_device_changes`:** set it to true so a turn-on that domesti-bot itself caused (UI toggle, another rule) does not cascade; sensor and wall-switch changes are never "expected" and still fire.
- **Latency and missed pulses:** detection lags the physical change by up to one poll interval (`DOMESTI_STATE_POLL_INTERVAL_S`, 10 s by default) plus the device refresh time. A Kasa device listed in an enabled transition rule is polled every 5 s (`FAST_POLL_INTERVAL_S` in `app/fast_poll_targets.py`) while that rule's `local_time_window` gate is open, which brings the lag down to about 5 s plus the refresh time. The rules are re-checked every 5 s, so a window that opens is noticed within one tick, and a rules file that fails to load keeps the last good rules in use against the clock. Outside the window, with the rule disabled, or for any other device, the global interval applies unchanged. Only `local_time_window` gates are read for this (top level, or under `all` or `any`); any other kind of time gate counts as open, so a sun-anchored rule polls fast all day. A pulse shorter than the poll interval is still never seen. A device that turns on and back off between two polls is never seen. Correlate `[device] state-transition` with `[rules] fired` to measure the lag (#699).

#### Design: travelling together — `users_together` (#856)

Two phones in one car report at different moments, and at about 20 m/s consecutive fixes are 200 to 400 m apart, so comparing the latest fix of each user says nothing about proximity. The condition works on tracks instead (`app/users_together.py`, a pure module): it drops low-quality fixes first, interpolates each user's position to common instants, and scores how close the users were over the last 1, 5 and 10 minutes.

- Quality first: a fix is dropped, and never used to bracket an interpolation, when its accuracy is missing or worse than the rule's `min_location_accuracy_m`, when a value is not finite or the coordinates are out of range, when it shares a time with a more accurate fix, or when it is a spike (both neighbors imply more than 50 m/s after discounting what the two accuracy circles explain, with at least a second between fixes). The home-WiFi exception that lets a poor fix count as "inside" for the geofence conditions does not apply here. A cluster of two or more consecutive bad fixes is not detected as a spike; the accuracy filter is the main protection.
- Interpolation: every 10 s, ending at the anchor (the latest instant both users are covered), each user's position is estimated linearly between the two good fixes that bracket the instant. There is no extrapolation past a user's newest good fix, no bridging of a gap longer than 45 s, and each user's newest good fix must be at most 45 s old. The anchor can lag the present by up to that freshness limit, and the status shows the distance at the anchor.
- Closeness per instant is 1.0 within `near_m` plus the two fixes' accuracies and falls linearly to 0 at `far_m` plus the same accuracies, so the ramp keeps its width when the accuracies are large.
- Windows of 1, 5 and 10 minutes each give a coverage (usable instants over sampled instants) and a mean closeness. A window below 50% coverage is unknown, not "apart", and is left out of the average. The confidence is the weighted mean (0.5, 0.3, 0.2) of the known windows; the windows overlap, so they are averaged and never multiplied.
- The 1-minute window has to be known and itself reach the minimum, so a long shared history cannot hide a recent separation, while a pickup a few minutes ago still counts. Between the "together" and "clearly apart" thresholds the condition is unmet either way.
- The status line reports the confidence and the three window values, the distance at the anchor, the age of each user's newest fix, how many low-quality fixes were ignored and the threshold, so a wrong decision can be diagnosed. The Automations editor does not model this condition (file-backed rules are read-only there).
- Breadcrumbs (#860): for every pair that an enabled rule's `users_together` condition lists, the evaluator re-estimates the pair when either user reports and leaves one INFO line when an episode begins and one when it ends (`grep '\[rules\] together' domesti-bot.log`). An episode begins when the pair is together (the same test as `expected: true`); the line gives the confidence, the 1, 5 and 10 minute closeness, the distance, the fix ages and `since`, when the evidence says the togetherness really started (`horizon_capped=true` means it reaches back at least ten minutes). It ends only when the data supports it: the last minute is known and clearly apart (at most `1 - min_confidence`). The weighted 5 and 10 minute windows stay high for minutes after a real separation, so they are not part of that test, and the end line dates the end at the estimated start of the separation (`ended=`, when the closeness fell below one half, the middle of the near-to-far ramp, whatever `min_confidence` is) next to the moment it was noticed (`detected=`). The dead zone does not end an episode, and neither does missing or stale data; those evaluations are counted in `unknown_evaluations`. Pairs are tracked per judgment: the same two users judged by rules with different `min_confidence`, `near_m`, `far_m` or `min_location_accuracy_m` keep separate episodes, and the lines carry `near_m` and `far_m`. State is in memory: after a restart the first evaluation of a pair that is already together says `first_sight=true`, and a pair stops being tracked (its open episode is forgotten without an end line) when no enabled rule lists it or one of its users is not in the roster. Nothing is persisted and no rule behavior changes.
- Fire emails: the notification of a rule with a met top-level `users_together` or `users_arrived_together` condition carries that condition's status line, taken from the evaluation that made the rule fire (not a later one), so the operator can check the decision from the mail alone (for example "USER-A and USER-B: confidence 0.97 (1 min 0.99, 5 min 1.00, 10 min 1.00), 2 m apart at the latest shared fix, newest fixes 3 sec and 4 sec old, needs 0.80"). The line goes after the open-door and EP1 reading line that the mail already had. Known limit: the geofence condition of an entry rule adds no line, so the mail does not say which geofence or how far from it the entering user was.
- Entry rules (sample bundle, `garage-entry-*`): `edge_true` rules with `users_inside_geofence` for one user plus `users_together` open the garage door at the geofence entry itself, with no dwell hold. Entering together opens Kristen's side (she is assumed to be driving, as in the `garage-arrival-*` samples) and is decided on Henrique's entry, so a slow phone for him delays the door until his own first inside fix; entering alone (`expected: false`) opens the entering user's own side. Each also requires its door to be closed and has a 10-minute cooldown. They ship enabled (live), and the slower `garage-arrival-*` dwell samples stay as the alternative (disabled and dry-run). `tests/python/test_garage_entry_scenarios.py` drives them with two phones in one moving car, one phone arriving alone, a slow driver phone and a quiet other phone. Known limits: the other phone's newest good fix must be at most 45 s old, so a phone that stopped reporting leaves the entry undecided and nothing opens, unless its newest coarse fix is clearly far away, it keeps re-reporting the same old fix far away and so is treated as not having moved, it reported on the home Wi-Fi while the arriving user was far from the reported position, or it has reported only from the home Wi-Fi for at least five minutes and the arriving user's newest good fix, at most 300 s old, was never near it (all four in `users_together`, and they settle `expected: false` whatever the fix's age, except that the last needs the arriving fix within 300 s), or the pair was close for the whole minute before it went quiet and it went quiet at most 180 s ago, which settles `expected: true` (carried history, below); nothing checks that the user is in a vehicle, so a walker re-entering the radius can open a door, limited only by the cooldown.
- Apart without a current fix (#906): a stale or sparse track used to leave the pair unknown, and an arrival rule then waited out its grace with nothing to act on. Two rules now settle it, both in `app/users_together.py`. (1) Home Wi-Fi: when one user's newest report (at most 20 minutes old, a re-sent old fix counts) was made on that user's configured home Wi-Fi (`TrackFix.home_wifi`, set by `_track_for_user` from the user's `home_wifi_ssid` and only when the reported coordinates also lie in the Wi-Fi-home area, so a phone re-sending an old fix from elsewhere cannot supply a separation; the report also needs a usable accuracy) and the other user's fresh good fix is not on that network, and that user was at least `far_m` away (beyond both accuracy circles) from the reported position when that newest report was made, the pair is apart (`ApartBasis.HOME_WIFI`): nobody arrives in the same vehicle as a person who is already home. Where the other user was when the newest report was made is the good fix closest in time to it, which must be within 5 minutes of it (otherwise there is no telling and the pair stays unknown, and so it does when two fixes are equally close and either is near; the evaluator reads about ten minutes of history, so a newest report older than about 15 minutes cannot be judged). Only the newest report is judged (domesti-bot#940): a phone that is still on the home Wi-Fi at its newest report, which may be re-sending one old fix and so has not moved, did not leave with anyone. An earlier version required the other user to have been far away at every report of the unbroken run, and a run reaching back past the evaluator's ten minutes of track vetoed it (field case 2026-11-06 21:23 EST: two re-sent 32-hour-old 100 m fixes from the home Wi-Fi, 4 and 19 minutes before the arrival, left both garage entry rules unknown until the grace expired); dropping the position check altogether was rejected after a backtest found a pair 14 m apart in one car called apart when one phone joined the home Wi-Fi in the driveway (2026-10-13 17:06 EDT). If the peer's periodic report lands while the arriving user is already within about 250 m, the check vetoes and the arrival falls back to unknown, which fails safe. How far the two are now does not matter (domesti-bot#932): the first version also required the current distance to the reported position to be at least `far_m`, which failed exactly when it mattered, because the closer an arriving user got to a phone at rest at home, the less the evidence counted. (2) Not recently close: when an estimate would be unknown because a fix is stale or the tracks are too sparse, the pair is apart unless the two users were within `far_m` (plus accuracies) at some moment of the last `recent_close_window_s` (300 s), with each user's track interpolated across any gap between fixes (two phones in one moving car reporting once a minute still track each other) and the newest good fix carried forward only after it has passed (`ApartBasis.NOT_RECENTLY_CLOSE`). Neither new basis ends a together episode in the breadcrumbs: they rest on missing or stale data, so they count as unknown evaluations there. A user with no good fix at all stays unknown, so does a pair where a newer fix that quality filtering dropped may put one user near the other (or has no accuracy to rule that out), and so does a pair that was close inside the window, which is why a phone silent for between 180 s and five minutes leaves the entry undecided (until the five minutes pass), while one silent for over five minutes counts as not together (the accepted trade-off: the driver's own rule fires). The status line names the basis. No age cap is placed on the re-sent fix of the stationary-peer exception (decision recorded with #906): across 24 hours of stored history, 31 episodes of a phone re-sending a fix that was already 10 minutes old or more (up to 15 hours) ended with the next new fix within 100 m in 26 cases and farther only when the phone had just left (230 to 473 m), and no phone travelled any distance while only re-sending. The age of the fix does not predict the error, the lag between leaving and the first new fix does, and a cap would break the correct overnight case. Revisit with new data if a wrong `apart` shows up; the status line names the basis. The simulated garage scenarios keep full location history, because their clock is years in the past and the default 24-hour window would prune everything but the newest 20 readings.
- Resident home phone (#966): the home-Wi-Fi basis above wants the arriving user's fix at most `freshness_s` old and judges "was near when reported" against `far_m` less both accuracy circles, so a batched fix 55 s old, 177 m out and 27 m accurate, against a phone that had been on the home Wi-Fi for half an hour, stayed unknown until the deferred edge expired (field case 2026-11-22 7:39 PM EST, the Kristen's side entry rule). `ApartBasis.RESIDENT_HOME_PHONE` (`_apart_by_resident_home_phone`) settles it, only where the estimate would otherwise be unknown or rest on a stale or missing fix (no good fixes, a stale fix, too little last-minute coverage), never in place of a fresh measured verdict, and ahead of the stationary-peer, not-recently-close and carried-history fallbacks. One phone is resident when its newest report is a home-Wi-Fi report at most 300 s old (`_HOME_WIFI_TRACK_TOLERANCE_S`) with a usable accuracy, and every report of the last 20 minutes was on the home Wi-Fi with a position, the oldest and the newest at least `_RESIDENT_HOME_PHONE_S` (300 s) apart (one lone report is not a span) and no two neighbouring reports more than `_RESIDENT_REPORT_GAP_S` (960 s) apart (a phone that fell silent and reported from home again may have left and come back with the other user): nobody travels with a person who has been home for minutes. A phone whose newest report is older than 300 s (an idle phone reports about every 15 minutes) is left to the home-Wi-Fi basis, because it may have left with the other user since. The other user then needs a good fix off the home network at most 300 s old, no newer fix that cleaning dropped, and no measured fix, the coarse ones included, within `near_m` of the resident phone once both accuracy circles are subtracted (a missing accuracy counts as near). `near_m` replaces `far_m` here because the wide margin exists for a home phone that joined the Wi-Fi only at the arrival (the 2026-10-13 driveway case), and a phone with five minutes of history has not. The home-Wi-Fi basis keeps precedence, and the tracker counts the new basis as an unknown evaluation like the other two evidence-light bases. Back-test over the retained 24 hours (591 report instants, the evaluator's track construction): 28 verdicts moved to the new basis (23 from `not_recently_close`, 5 from `stale_fix`), all with the other user between 180 m and 45 km from a phone at home on the Wi-Fi, none from a together verdict, and the 7:39:32 PM EST arrival moved from `stale_fix` to apart.
- Carried history (domesti-bot#932): when an estimate would still be unknown (a stale fix or too little last-minute coverage) after the apart rules above, and the pair was clearly together until a moment ago, the verdict is carried forward (`TogetherBasis.CARRIED_HISTORY`). Conditions, all in `_together_by_carried_history`: the newest instant both users have a good fix (the anchor) is at most `carry_window_s` (180 s) before now; each user has at least 3 good fixes in the 5 minutes before it and at least one inside the last minute, so a long gap is never bridged between old points; neither user's newest report is a fresh (at most 20 minutes old) home-Wi-Fi report, because a phone that goes quiet on the home Wi-Fi is at rest at home, not in a car; every sampled instant of the last minute before the anchor, with each user's position interpolated across any gap and the newest fix held only after it has passed, has closeness of at least one half and their mean reaches `carry_min_confidence` (0.9); and no fix that quality filtering dropped puts a user clearly (`far_m` beyond the accuracy circles) away from the other, unless that user has good fixes within 60 s on both sides of it that are themselves not clearly away from the other (a phone that keeps reporting and drives away is never exempted; field case 2026-11-21 19:10 EST: a 200 m network fix 650 m off lay between two good fixes that showed the phones side by side, and cancelled the carry for the whole 120 s grace, so no garage door opened). The estimate carries that mean as its confidence, and `carry_min_confidence` is raised to the rule's own `min_confidence` when that is higher than 0.9: a carried verdict is known, so one that fell short of a stricter rule would settle the condition as unmet and lose the deferred edge that an unknown verdict keeps. `distance_now_m` of a carried estimate is the distance at the anchor, not now, because nothing is known about the quiet phone after it. The usual cause is a phone that goes quiet when the car stops: field case 2026-11-04 8:14 PM EST, Kristen's phone stopped reporting after 8:14:54 while Henrique's kept reporting, both had been about 10 m apart for ten minutes, and the three entry rules expired unfired. The carry applies only when the evaluation is a geofence edge (`carry_enabled`, set by `_together_pairs` from `ctx.triggered_by`); scheduled, device-state and dwell passes treat the same pair as unknown, because waiting for a quiet phone is only an option at an edge. The status line says why: a phone that went quiet, or both phones reporting with a last minute too sparse to compare, followed by the distance at the anchor and the count of low-quality fixes ignored. Like the apart bases it is evidence from missing data, so the breadcrumbs ignore it (it neither starts nor ends an episode and counts as an unknown evaluation), and the status line says the phones are assumed to still be together. Accepted trade-off: a real separation inside the last 180 s before the silence, or a person leaving the car at the moment their phone goes quiet, still reads as together for that long; the dropped-fix check and the closeness requirement are the only guards.
- Expiry log (domesti-bot#932): `[rules] deferred edge expired` now carries `reason=` (what the edge was waiting for, for example `togetherness_unknown` or `location_accuracy`) and `since_report_s=` (seconds from the location report that registered the edge to the expiry), so one line explains a missed arrival.
- Limits: the interpolation history the evaluator reads reaches back ten minutes, so the oldest part of the 10-minute window is thin when a user's newest fix is old; reports for the repeated-fix stationary exception reach back `STATIONARY_REPORT_WINDOW_S` (one hour), so location history retention shorter than that leaves the exception without evidence and the pair stays unknown; an edge rule evaluated at the entry of one user can find the other user's newest fix older than 45 s while the pair was close within the last five minutes, in which case it does not fire, and it gets a second chance only when the other user enters (by then the first user may be quiet too); an `edge_true` rule with no geofence entry never fires from a location update; the defaults are proposals to tune from trial-mode notifications; the score is a confidence, not a calibrated probability.

#### Example bundle rule (target shape)

```json
{
  "id": "evening-lights-off-both-home",
  "label": "Turn off arrival lights when dark and either arrives (10 min later)",
  "enabled": true,
  "triggers": ["edge_true"],
  "cooldown_s": 300,
  "min_location_accuracy_m": 50,
  "accuracy_edge_grace_s": 120,
  "notify_on_fire": false,
  "conditions": {
    "all": [
      {
        "type": "any",
        "conditions": [
          { "type": "after_sunset", "offset_minutes": 0, "window_end": "midnight" },
          { "type": "before_sunrise", "offset_minutes": 0, "window_start": "midnight" }
        ]
      },
      {
        "type": "any",
        "conditions": [
          { "type": "users_inside_geofence", "geofence_id": "house", "user_ids": ["user-a"] },
          { "type": "users_inside_geofence", "geofence_id": "house", "user_ids": ["user-b"] }
        ]
      }
    ]
  },
  "device_actions": [
    { "family_id": "kasa", "device_id": "02:00:00:00:00:01", "action": "turn_off", "delay_s": 600 },
    { "family_id": "kasa", "device_id": "02:00:00:00:00:03", "action": "turn_off", "delay_s": 600 }
  ]
}
```

**Expected behavior:** during dark hours, when either resident arrives home (`edge_true`), schedule `turn_off` of the arrival lights 10 minutes later (`delay_s=600`); 5-minute cooldown suppresses repeat fires if both arrive close together.

#### Example: away media rule (`away-pause-media`)

```json
{
  "id": "away-pause-media",
  "label": "Pause Sonos and turn off TV when Henrique and Kristen are away from home",
  "enabled": true,
  "trigger": "scheduled",
  "schedule_cron": "*/10 * * * *",
  "cooldown_s": 300,
  "min_location_accuracy_m": 50,
  "notify_on_fire": true,
  "notification_email": "github@hcma.info",
  "conditions": {
    "all": [
      {
        "type": "users_outside_geofence",
        "geofence_id": "house",
        "user_ids": ["henrique", "kristen"]
      },
      {
        "type": "devices_any_on",
        "devices": [
          { "family_id": "sonos", "device_id": "Kitchen" },
          { "family_id": "sonos", "device_id": "Living Room" },
          { "family_id": "sonos", "device_id": "Master Bedroom" },
          { "family_id": "vizio", "device_id": "Kitchen TV" }
        ]
      }
    ]
  },
  "device_actions": [
    { "family_id": "sonos", "device_id": "Kitchen", "action": "pause" },
    { "family_id": "sonos", "device_id": "Living Room", "action": "pause" },
    { "family_id": "sonos", "device_id": "Master Bedroom", "action": "pause" },
    { "family_id": "vizio", "device_id": "Kitchen TV", "action": "turn_off" }
  ]
}
```

**Expected behavior:** every 10 minutes, when **both** users are outside the home geofence and **any** listed Sonos speaker is playing or the Kitchen TV is on → pause all three speakers, turn off the TV, send email. Device labels must match the tile UI (`preferred_label`).

#### Evaluator changes (summary)

```
RuleEvaluator
├── on_location_update()     → edge_true + update inside_since / outside_since maps
└── _periodic_loop()         → every 60s:
        expire stale deferred edges (existing)
        for each scheduled rule due:
            evaluate → maybe fire → advance next_evaluate_at
```

Diagnostic logs: `[rules] scheduled evaluate rule_id=… met=true|false`, `[rules] fired … source=scheduled`.

#### Stacked implementation PRs

| PR | Scope | Depends on |
| --- | --- | --- |
| **PR-C1** `feat/geofence-inside-dwell` | `_geofence_inside_since` on ingest; `users_inside_geofence_for_s` condition + status detail; tests | — |
| **PR-C2** `feat/scheduled-rule-trigger` | `trigger: scheduled`, `schedule_cron`, `croniter` dependency, periodic evaluation path, `source=scheduled` logs | C1 optional but recommended first |
| **PR-C3** `feat/device-state-rule-conditions` | `devices_any_on` / `devices_all_on`; pass device cache into evaluation context on scheduled (and status) path | device discovery ready |
| **PR-C4** `docs/scheduled-rules-example` | `automation-rules.json.example` entries + rule inspector read-only fields | C1–C3 |
| **PR-C5** (operator) | Add production rules to server `automation-rules.json` | C1–C3 merged |
| **#322** `feat/sonos-vizio-rule-devices` | Sonos/Vizio `devices_any_on` / `all_on`; Vizio `turn_on` / `turn_off` dispatch | **Merged** |
| **PR-C6** `feat/scheduled-fire-once-per-day` | `fire_once_per_local_day` on scheduled rules; evaluator daily cap; status detail; example `evening-interior-lights-on-anyone-home` | C2 (shipped) |

Recommend landing **C1 → C2 → C3** as a small stack; C4 can ship with C3 or immediately after. **C6** is independent once scheduled evaluation is on `main`.

#### Edge cases (decide in implementation)

| Case | v1 behavior |
| --- | --- |
| Process restart | Dwell clocks reset (in-memory); scheduled `next_evaluate_at` resets to `now` on boot |
| User leaves before `min_inside_s` | Dwell condition unmet; `inside_since` cleared on leave |
| Stale GPS while sitting at home | Scheduled tick uses **last stored** location; acceptable if my-tracks keeps relaying periodic fixes |
| Lights turned on manually after auto-off | Next scheduled tick can fire again if cooldown elapsed (unless `fire_once_per_local_day`) |
| One person home, other away | `users_inside_geofence_for_s` with both listed → unmet |
| Discovery not ready | Device conditions unmet; log at debug |
| `fire_once_per_local_day` + already fired today | `met=true` but skip fire until next local date; log `daily_cap` |
| `fire_once_per_local_day` + restart same evening | `last_fired_at` on today's local date → still capped |
| `fire_once_per_local_day` + never met until 11:55pm | Fires once that tick; further ticks before midnight capped |
| `fire_once_per_local_day` + conditions true before sunset | Unmet until `after_sunset`; first eligible tick after sunset may fire |

#### UI / schema

- Extend `RuleOut` / `web/src/types.ts`: `trigger: "scheduled"`, `schedule_cron?: string` (required when `scheduled`; 5-field cron).
- **Phase 2d:** `fire_once_per_local_day?: boolean` (scheduled only; default false).
- Rule inspector: show cron schedule, dwell conditions, device predicates, daily-cap flag (read-only until Phase 2b edit).
- Runtime dependency: **`croniter`** (shipped in C2).
- Validation: valid `schedule_cron` expression; `min_inside_s >= 1`; device ids validated like `device_actions`; reject `fire_once_per_local_day` on non-scheduled triggers.

### my-tracks companion stack (separate repo — after domesti-bot PR5 roster webhook)

| PR | Branch | Contents |
| --- | --- | --- |
| M1 | `feat/domesti-users-sync` | `POST /v1/rules/users/sync` on startup + user/device changes; export API for domesti-bot sync pull |
| M1b | (same PR or follow-up) | `GET /api/.../users/export` for domesti-bot `POST …/users/sync` |
| M2 | `feat/domesti-presence-relay` | `POST /v1/webhooks/location_update` from `save_location_to_db` (after roster webhook verified) |
| M3 | `feat/domesti-geofence-export-pull` | Optional: fetch `GET …/export/owntracks` for `setWaypoints` |
| M4 | `chore/sunset-global-automations` | Remove `GlobalAutomationRule`, evaluator, admin UI; deprecation banners on `/geofences/` |

---

## Testing strategy

| Layer | What to test |
| --- | --- |
| Geofence math | Existing tests + zone-boundary case |
| Condition eval | Both inside / one outside / stale user / before vs after sunset (mock clock) |
| Edge trigger | Sequence: A outside → A inside → B inside ⇒ fires once; staying inside does not re-fire |
| Cooldown | Second edge within window suppressed |
| Scheduled + daily cap | Same local date: second eligible tick skipped with `daily_cap` |
| Scheduled + daily cap | New local date: may fire again when conditions met |
| API | `httpx.AsyncClient` per endpoint; auth header |
| Actions | Mock managers; assert `turn_on` / `open` called with canonical keys |
| UI (Phase 1) | Mock hub CRUD; Rules menu hidden on mobile; geofence draw mode; map at 1024px |
| UI wire-up (PR9) | Mock → HTTP; persisted rule survives restart |
| Geofence import | Round-trip my-tracks `Waypoint` JSON → domesti-bot row |
| Integration | `@pytest.mark.integration` optional: real LAN switch with rule disabled by default |

**No `time.sleep` in tests** — use injected clock + short `asyncio` condition waits.

---

## Security and operations

- **Presence API is spoofable** on an open LAN — treat `DOMESTI_API_KEY` as mandatory for `--listen-all` deployments (already warned in launcher).
- **Do not log raw coordinates at INFO** — DEBUG only, or log user id + age.
- **Rate-limit** presence ingest (optional v1.1): max N updates per user per minute to prevent flapping.
- **Fail closed**: if home location unset, `after_sunset` rules evaluate false and surface a warning in `/v1/rules/status`.
- **Discovery dependency**: actions wait for `device_state`; status and CRUD work immediately.

---

## Example end-to-end flow

1. Operator creates geofence `house` (41.194072, -73.888325, 250 m) in the Automations hub. operators sync users `henrique`, `kristen` via `POST /v1/rules/users/sync` (or operator clicks **Sync from my-tracks**).
2. Operator sets `DOMESTI_BOT_USERS_SYNC_URL`, `DOMESTI_BOT_PRESENCE_WEBHOOK_URL`, and `DOMESTI_BOT_API_KEY` on my-tracks; enables both relays.
3. Operator creates rule “Welcome home — lights + garage” with conditions (both inside `house`, after sunset) and actions (two Kasa hosts, one Tailwind door).
4. Kristen’s phone reports GPS → OwnTracks → MQTT → my-tracks saves `Location` → POST webhook: `{"user_id":"kristen","lat":41.1941,"lon":-73.8884,"timestamp":"2026-06-09T00:15:00Z","source":"my-tracks"}`
5. At 8 PM (after sunset), Henrique’s location update also lands inside the fence → domesti-bot evaluator sees both inside → edge false→true → Kasa `turn_on` ×2, Tailwind `open` ×1 → log `[rules] fired arrive-home-lights`.
6. Both remain home for hours — my-tracks keeps relaying fixes, but domesti-bot **does not re-fire** (edge semantics + cooldown).
7. Desktop Status tab shows last fire time and current user positions.

---

## Future extensions (out of scope for initial mainline)

- `edge_false` trigger variant (explicit departure edge); `users_outside_geofence` condition ships in v1 but departure **actions** may follow later.
- **`scheduled` rules, geofence dwell, device-state conditions, `fire_once_per_local_day`** — **shipped** (Phase 2c–2d).
- Rectangular geofences, multi-zone OR semantics.
- Email notification action (replaces my-tracks global automation email).
- my-tracks `GET /export/owntracks` consumer for phone `setWaypoints` sync.
- Sonos pause/resume and Vizio turn on/off in rule device actions — **shipped** (#322).
- Google Cast (Android TV) actions and device-state conditions (manager temporarily disabled).
- Rule history log table + UI timeline.
- WebSocket push to UI instead of 10s status polling.
- Mobile rule editor (explicitly deferred).
- REPL commands mirroring rule CRUD (`rules list`, `presence set henrique …`).

---

## Open decisions (resolve before Phase 2 PR7)

| Question | Recommendation |
| --- | --- |
| my-tracks `GlobalAutomationRule` after cutover? | **Removed** — domesti-bot evaluates; my-tracks relays presence only. |
| my-tracks `Waypoint` table after cutover? | **Deprecated for automation**; optional mirror via export API for device sync. |
| Canonical geofence editor? | **domesti-bot** desktop map UI (Leaflet/OSM). |
| Auto-register unknown user IDs on ingest? | **No** by default; opt-in env flag. |
| Store presence history? | **No** in v1 (latest location only). |
| Duplicate `setLocation` naming? | Add `set_location` alias; deprecate camelCase in a follow-up. |
| One rule engine per process? | **Yes** — singleton on `app.state.rule_evaluator`. |
| Timezone source? | Explicit `automation_settings.timezone` (IANA string); default from geofence locale or `America/New_York` for migration. |

---

## Success criteria

### Phase 1 (UI mock) — complete after PR3

1. Desktop ☰ → Rules opens the full hub (Status, Rules, Geofences, Users) with seeded Henrique/Kristen scenario.
2. Operator can draw/edit geofences on the OSM map and build a rule in the form builder; changes persist for the browser session.
3. Playwright layout tests pass; no new Python rule code required.

### Full mainline — complete after PR9 + my-tracks M1/M3

1. my-tracks relays locations via `POST /v1/webhooks/location_update` on each GPS location update.
2. Henrique + Kristen + house + after-sunset fires once on arrival and actuates real Kasa + Tailwind devices.
3. Rules, geofences, and users survive server restart (SQLite); UI uses `HttpRulesDataSource`.
4. my-tracks `GlobalAutomationRule` path is disabled.
5. Hermetic CI covers evaluation, edge detection, API routes, and UI wire-up; pyright clean.
