# AGENTS.md — Ground Rules for domesti-bot

This file defines the non-negotiable standards for all contributors (human or AI) working on this codebase. Every change must comply with these rules before it is considered complete.

---

## Session Startup

- **At the start of every session, before any other work**, run both commands in order ([repository-helpers](https://github.com/the-hcma/repository-helpers)):
  ```
  ~/work/ai/repository-helpers/scripts/dev/start-development --refresh
  ~/work/ai/repository-helpers/scripts/dev/start-development
  ```
  - **`--refresh`** (first): syncs `main` via the stacking-tool marker (this repo: `gh-stack`), prunes merged worktrees and branches, pulls latest `main`, and ensures the systemd user unit (`domesti-bot.service` from `etc/systemd/`) is installed and running via `setup-service`. Exits immediately — it does **not** prompt for a worktree.
  - **plain** (second): repeats the sync/cleanup, then prompts you to name a new worktree for the upcoming work. Pass `--worktree <name> --no-interactive` to skip the prompt.
- Both commands are required. This replaces any manual stack-sync step.
- **Also read every `alwaysApply: true` rule under `.agents/rules/*.md`** (plus any whose `globs` match files you will touch) — this `AGENTS.md` and the `.agents/rules/` files together are the contract; neither alone is complete (`.cursor/rules/*.mdc` are Cursor injection shims only). `CLAUDE.md` (a `@AGENTS.md` import), `.github/copilot-instructions.md` and `.github/instructions/agents-rules.instructions.md` are thin shims so Claude Code and Copilot reach the same guidance.
- Markdown files you commit, this one included, use one physical line per paragraph, list item and blockquote, with no hard line breaks (see `.agents/rules/github-content-formatting.md`).
- After `start-development` finishes, **`cd` into the stack worktree** (`.worktrees/<stack-name>-wt`) before any other work. Do not stay in the primary clone.

### Main worktree is off-limits (agents)

The **primary clone** (repo root — first entry in `git worktree list`, usually on branch `main`) is the **main worktree**. Treat it as **read-only** unless the user explicitly authorizes touching it in the current conversation.

**Never on the main worktree** (without explicit user authorization):

- Edit, create, or delete source files, config, or lockfiles
- Run `uv sync`, tests, builds, or formatters
- Run `dep-updater` with `--dir` pointing at the primary clone (it may fast-forward `main` and mutate git state)
- Run `gh stack` / `gt` write operations, commits, or checkouts
- Leave uncommitted changes, stray branches, or detached HEAD state

**Always** do implementation, investigation that mutates state, and validation in a **stack worktree** under `.worktrees/<stack-name>-wt`. Pass that path to tools (`--dir`, `cd`, etc.).

`start-development` may update the main worktree for environment sync only; that is not permission to work there. If you need to inspect `main` without changing it, use read-only commands (`git log`, `git show`, `gh pr view`) or a **detached temporary worktree** — not the primary clone.

---

## Language & Runtime

- **Python 3.14** is the target runtime (`.python-version`). `pyproject.toml` declares `requires-python = ">=3.12"` as the compatibility floor.
- Use **modern Python typing** — built-in generics, not the `typing` module equivalents:
  - `list[str]`, `dict[str, Any]`, `tuple[str, ...]`, `set[int]`, `str | None`
  - ❌ `List[str]`, `Dict[str, Any]`, `Optional[str]`
  - Only import from `typing` what you actually need (`Any`, `Annotated`, `cast`, `TypeVar`, `TYPE_CHECKING`).
- Every new module starts with `from __future__ import annotations` (matches the rest of the codebase).
- Every public function and method has complete type annotations (parameters and return type). `pyright` enforces this.

---

## Package Management

- **Only `uv`** is used for Python package management. Never `pip` directly.
- **Production vs dev dependency groups**:
  - **`[project] dependencies`** — runtime only (FastAPI, device libraries, uvicorn, …). Used by `scripts/on-deploy` (`uv sync --frozen`), production systemd installs, and a plain `uv sync` when you want a deploy-shaped venv.
  - **`[dependency-groups] dev`** — contributors and CI only: `pyright`, `ruff`, `pytest`, `pytest-asyncio`, `pytest-timeout`, `pytest-xdist`, `playwright`, `icecream`. Install with `uv sync --group dev` (or `uv sync --all-groups`).
  - Add runtime packages: `uv add <pkg>`. Add tooling: `uv add --group dev <pkg>`. Do not hand-edit `pyproject.toml` for additions.
- **Contributors** should run `uv sync --group dev` after clone or pull when `pyproject.toml` / `uv.lock` change. Pyright, Ruff, and pytest are not installed by `uv sync` alone.
- The lock file (`uv.lock`) **must always be committed**.
- Prefer well-maintained, typed packages. Do not add a dependency for something trivially implementable in ~10 lines of Python.

---

## Project Layout

```
domesti-bot/
├── app/                                  Domain code (one package, flat-ish)
│   ├── __init__.py
│   ├── androidtv_device_manager.py        Google Cast (pychromecast)
│   ├── device_manager.py                  Shared base classes for *DeviceManager
│   ├── domesti_bot_cli.py                 prompt_toolkit REPL + argparse wiring
│   ├── gotailwind_device_manager.py       GoTailwind garage doors
│   ├── kasa_device_manager.py             TP-Link Kasa / Tapo (python-kasa)
│   ├── device_discovery_store.py            SQLite discovery cache (shared by all)
│   ├── rule_engine.py                     Device base types, geofences, actions
│   ├── sonos_device_manager.py            Sonos speakers (soco)
│   └── api/                              FastAPI HTTP surface (subpackage)
│       ├── __init__.py
│       ├── app.py                         create_app(args) + endpoint definitions
│       └── schemas.py                     Pydantic request/response models
├── config/                               Process-level wiring
│   ├── __init__.py
│   └── serve.py                           uvicorn entrypoint (run via `python -m config.serve`)
├── tests/
│   ├── python/                           All pytest tests
│   │   ├── test_*.py
│   │   └── fixtures/                      Static fixture trees (e.g. androidtv/)
│   └── bash/                             Reserved for shell-script tests
├── scripts/                              Dev / runtime entrypoints (no `.sh`)
│   ├── domesti-bot                        `uv run python -m app.domesti_bot_cli "$@"`
│   ├── domesti-bot-server                 `uv run python -m config.serve "$@"`
│   ├── on-deploy                          setup-service build hook (exit 0/1/2+ contract)
│   └── verify_google_cast_discovery.py    standalone discovery probe
├── etc/systemd/                          User unit template for ``setup-service`` (@@REPO_DIR@@)
│   └── domesti-bot.service
├── production/                           Server-side deploy bits (optional **system** unit)
│   └── systemd/domesti-bot-server.service.template
├── web/                                  Browser TypeScript bundle (see "Web UI" below)
│   ├── package.json                       pnpm scripts; pinned via `packageManager`
│   ├── pnpm-lock.yaml                     committed; `pnpm install --frozen-lockfile`
│   ├── tsconfig.json                      strict TS + Bundler module resolution
│   ├── build.mjs                          one esbuild call → app/api/static/dist/main.js
│   └── src/main.ts                        browser entrypoint
├── app/api/static/                       Files served at `/static/` by FastAPI
│   ├── index.html                         landing page (loads /static/dist/main.js)
│   ├── manifest.webmanifest               PWA manifest (icons + ``display: standalone``)
│   ├── sw.js                              service worker (also routed at ``GET /sw.js`` for ``scope: /``)
│   ├── icons/                             committed PNG launcher icons
│   └── dist/                              `pnpm run build` output (gitignored)
├── AGENTS.md → docs/AGENTS.md            Symlink so Cursor / agent tools auto-discover at root
├── docs/
│   ├── AGENTS.md                         (this file — canonical location)
│   └── STACKING.md                        gh-stack + GitHub merge queue
├── .github/workflows/                    See "CI Checks" below
├── pyproject.toml                        Deps, pytest config, tool config
├── pyrightconfig.json                    pyright include/exclude + Python version
└── uv.lock
```

**Layout rules**:

- All Python source lives in `app/`. Sibling imports inside `app/` use **absolute** form: `from app.rule_engine import Device` — not relative (`from .rule_engine import Device`).
- The HTTP API is a subpackage `app/api/`. Do not flatten Pydantic schemas into `app/` proper.
- `config/` holds only process-level wiring (uvicorn launch, future settings glue). It is **not** a place for domain code.
- **Never move** `pyproject.toml`, `pyrightconfig.json`, `uv.lock`, or `.python-version` out of the repo root — IDE and tool discovery walk up from source files and depend on root-level placement.
- Tests live in `tests/python/`. Real-hardware integration tests live alongside unit tests but carry the `@pytest.mark.integration` marker. Static fixture data lives in `tests/python/fixtures/`.
- `tests/bash/` is reserved for future shell-script tests. Keep `.gitkeep` until real tests exist.
- **Browser code lives in `web/`** (TypeScript). Sources never go in `app/api/static/` — only the build output (`app/api/static/dist/`) does, and that is gitignored. Other committed files under `app/api/static/` (HTML, PWA assets) are not TypeScript sources. See "Web UI" below.

---

## Code Style

- **Lexicographic code organization** — enforced by `.cursor/rules/lexicographic-code-organization.mdc` (org canonical; supersedes the retired `python-sorted-methods.mdc`). **Public** module-level names and class members first (constants, classes, functions, properties) sorted ASCII lexicographically within that block; **private** (`_`-prefixed) module helpers and class members second, sorted within that block. Do not append new APIs at the bottom — insert in sorted position. Dunder methods sit in the public class block. Closed-set literals (`frozenset` / unordered name sets) stay sorted; preserve declaration order when order is contractual (enums, tuples/lists). Same public-then-private lexicographic principle applies broadly when organizing code.
- **Imports must be at module level.** No lazy / local imports inside functions or methods. `TYPE_CHECKING` guards are acceptable (they are module-level by nature).
- **Import order** follows PEP 8 (standard library, third-party, local) and matches what already exists in the repo.
- **Empty lines must contain no whitespace** (no trailing spaces/tabs).
- **Error messages** must provide context. Format: "Expected <type/constraint>, got <actual_value>". ❌ `"Invalid input"` ✅ `"Expected a sequence, got int"`.
- **Spelling locale**: American English in all new project-authored prose (docstrings, comments, user-visible API field descriptions, README sections this repo maintains). Do not rewrite third-party literals (e.g. upstream API field names) when those spellings are required for correctness.
- **Module-level mutable state**: avoid the `global` keyword. Group related mutable state into a holder class and expose one module-level instance.
- **Nomenclature for mappings**: use `{key}_to_{value}` instead of generic `_map` / `_dict` suffixes (e.g. `host_to_label`, not `label_map`).
- **Prefer `with` (context managers) over `try / finally`.** Any time a resource has a cleanup action that must run on both the success and failure path, the resource should be acquired with a `with` (or `async with`) block — not a hand-rolled `try / finally`. Examples in this codebase:
  - `sqlite3.Connection` → `with contextlib.closing(sqlite3.connect(path)) as conn:` (the bare `with sqlite3.connect(...) as conn:` form only wraps a transaction; it does **not** close the connection, so always use `contextlib.closing`).
  - `socket.socket` → `with bind_listen_socket(host, port) as sock:` (sockets are native context managers).
  - `app.device_manager.DeviceManager` (and every per-family `*DeviceManager` subclass) → `async with KasaDeviceManager(...) as mgr: await mgr.fetch(); ...`. `__aexit__` calls `disconnect()` so callers no longer need an explicit `try / finally`.
  - When wrapping a one-shot teardown of a third-party object that exposes no `__exit__` / `__aexit__`, write a small `@contextlib.contextmanager` / `@contextlib.asynccontextmanager` helper at module scope rather than inlining the same `try / finally` in every call-site.
  - **Acceptable exceptions** (do not rewrite these as context managers):
    - A `try / finally` that is itself the body of an `@asynccontextmanager` (e.g. the FastAPI lifespan in `app.api.app.create_app` — that `finally` is the cleanup half of the context manager being defined).
    - A `try / finally` that restores **scalar state** rather than releasing a resource (e.g. `SonosDeviceManager.rediscover` saves and restores `self._force_discovery`). Inline `try / finally` is fine for a 2–3 line state toggle.
    - Third-party objects that only expose imperative cleanup methods (no `__exit__` / `__aexit__`) **and** are used in exactly one call-site (e.g. `pychromecast.CastBrowser.stop_discovery()` in `app/androidtv_device_manager.py`). Add a wrapping context manager when the same pattern repeats in three or more call-sites.
- **HTTP status codes use `http.HTTPStatus`, not integer literals.** Server code (`HTTPException(status_code=HTTPStatus.NOT_FOUND, ...)`, `Response(status_code=HTTPStatus.NO_CONTENT)`), HTTP clients (`if response.status_code == HTTPStatus.ACCEPTED`), and tests (`assert response.status_code == HTTPStatus.OK`) all reference the named constants. `HTTPStatus` is an `IntEnum`, so it compares equal to the integer codes — wire format is unchanged. Common values used in this repo: `OK` (200), `ACCEPTED` (202), `NO_CONTENT` (204), `BAD_REQUEST` (400), `UNAUTHORIZED` (401), `FORBIDDEN` (403), `NOT_FOUND` (404), `CONFLICT` (409), `UNPROCESSABLE_ENTITY` (422), `INTERNAL_SERVER_ERROR` (500), `SERVICE_UNAVAILABLE` (503). Use `response.status_code >= HTTPStatus.BAD_REQUEST` (not `>= 400`) for error buckets.

---

## Type Checking

- **`pyright`** is the type checker. Run before every commit:
  ```
  uv run pyright
  ```
- No new code may introduce type errors. Existing files must not regress.
- Do not silence type errors with `# type: ignore` unless absolutely unavoidable; every suppression needs a comment explaining why.

---

## Testing

- **`pytest`** is the framework. Configuration lives in the `[tool.pytest.ini_options]` block of `pyproject.toml`:
  - `testpaths = ["tests/python"]` — pytest discovery is scoped to the canonical test root.
  - `asyncio_mode = "auto"` — `async def test_*` works without `@pytest.mark.asyncio`. Continue using the explicit decorator for clarity in existing files where it is already present.
  - **Parallel hermetic runs** — CI and the pre-PR gate use **`pytest-xdist`** with **`-n auto`** so the hermetic suite spreads across CPU cores (`uv run pytest -m "not integration and not browser" -n auto`). Omit **`-n auto`** when you need a single process (e.g. `pdb`). New tests must stay **process-safe**: no fixed listen ports, no reliance on a shared mutable module global without a lock, no accidental dependence on collection order across workers.
  - **Hang guards** — `pytest-timeout` enforces a **60s per-test** limit (`timeout_method = thread`, compatible with xdist). Prefer cancel-friendly forever-blocks that keep waking the event loop (`while True: await asyncio.sleep(1.0)`) over bare `await asyncio.Event().wait()` — the thread method cannot interrupt a loop parked in `selectors.select(None)`. Wrap synchronization `Event.wait()` calls the test itself awaits with `asyncio.wait_for(..., timeout=…)`. CI hermetic and browser jobs also have `timeout-minutes: 15` as the hard backstop for native/C stalls (Playwright, etc.). Override locally with `--timeout=0` under `pdb`.
  - **Browser layout tests** (`@pytest.mark.browser`) — headless Chromium via **Playwright** checks that long device labels stay inside compact/comfortable tiles using production CSS from `app/api/static/index.html`. They are **not** run under xdist (module-scoped browser fixture). CI runs them in a **separate parallel job** (`Pytest (browser layout)` in `ci.yml`). Locally (after `uv sync --group dev` and a one-time `uv run playwright install chromium`):
    ```
    uv run pytest tests/python/test_landing_compact_tile_label.py -m browser -v
    ```
    Without the dev group or Chromium install, browser tests are **skipped** (`pytest.importorskip`), not failed. The CSS contract test in the same file runs without Playwright.
  - Tests import application code via the full package path: `from app.kasa_device_manager import KasaDeviceManager` (never `from kasa_device_manager import ...`).
  - Mock patch targets follow the same rule: `patch("app.androidtv_device_manager._discover_cast_infos_sync", ...)` — patching by the symbol's defining module, with the full dotted path.
- **Integration tests** that exercise real LAN hardware are marked `@pytest.mark.integration` and skipped by default in CI/local quick runs. Document required env vars (e.g. `KASA_USERNAME`, `TAILWIND_TOKEN`) at the top of the test file.
- **Unit tests must be deterministic and hermetic**:
  - No real network I/O (`pychromecast.discover_chromecasts`, kasa discovery, etc. — patch via `unittest.mock`).
  - No real file I/O outside `tmp_path` fixtures.
  - No `Math.random()`-style nondeterminism; no un-mocked `time.time()` / `datetime.now()` in assertions.
- **No fixed-delay sleeps in tests** (`time.sleep(0.5)`, `await asyncio.sleep(0.5)`). They are a flake smell — use condition-based synchronization (event objects, polling with a deadline, observable state transitions) instead.
- **No hardcoded well-known ports** in tests. Use port `0` and let the OS allocate. Assert against the allocated port when needed, not against the well-known one.
- **Mock data must match real-world values.** Before mocking `sys.argv`, Cast `CastInfo`, kasa device configs, etc., verify what the real values look like. Add guard assertions when in doubt.
- **Test naming**: `test_<behavior>_<condition>` reads as a sentence (e.g. `test_fetch_skips_mdns_when_sqlite_cache_fully_named`).
- Each test asserts an **observable outcome** — not merely that a mock was called.

Run the suite (requires `uv sync --group dev`):
```
uv run pytest -m "not integration and not browser" -n auto   # hermetic, mirrors CI (parallel)
uv run pytest -m "not integration and not browser"          # hermetic, single-process (pdb)
uv run pytest -m "browser"                                  # Playwright layout (single process)
uv run pytest -m "not integration" -n auto                  # hermetic + browser (browser not under xdist)
uv run pytest                                                 # full suite
uv run pytest -m integration                                  # LAN hardware only
```

---

## HTTP API

- The FastAPI app is created via `app.api.app.create_app(args)`; the entrypoint is `config/serve.py` (run as `python -m config.serve`, or via `scripts/domesti-bot-server`).
- **Authentication**: when `DOMESTI_API_KEY` is set in the environment, every protected endpoint requires the `X-Domesti-Api-Key` header. If the env var is unset, the API is open (intended for trusted LAN only — never expose unauthenticated to the public internet). **Scopes** (`app/api/api_scopes.py`, design in `docs/API_KEY_SCOPES.md`): `DOMESTI_API_KEY` grants `control` (and `read`), the optional `DOMESTI_ADMIN_API_KEY` grants `admin` (all scopes) and the optional `DOMESTI_READ_API_KEY` grants `read` only. While `DOMESTI_ADMIN_API_KEY` is unset the control key also grants `admin`, so single-key deployments are unchanged. `admin` covers everything under `/v1/settings/**`, `POST /v1/execute-line` and the two My Tracks sync routes (`POST /v1/rules/geofences/sync`, `POST /v1/rules/users/sync`); `control` covers device control, rules and sensor-collection writes and `PUT /v1/location_update/*`; `read` covers the state and rules reads. A key that matches no configured key is `401` everywhere; a valid key with too low a scope is `403` with `{"detail", "required_scope"}`. A read key without a control or admin key refuses to start; equal values across variables are allowed with a startup warning. `tests/python/test_api_key_scopes.py` exercises every OpenAPI route with every key against the design table (an independent `_expected_scope` function), so a new route must be classified there, and it runs against a temporary copy of the rules bundle so the write routes never touch the committed example. **Web client** (`web/src/api-keys.ts`, `web/src/admin-key-prompt.ts`): the page's meta key is the control key; a `403` naming the `admin` scope (or a `401` a typed key can fix) opens a prompt, the typed key lives in module memory only (never the DOM, storage or a cookie) and is sent first on admin routes (`/v1/settings/**`, `/v1/execute-line`, the two sync routes) and, when there is no meta key (admin-only deployments), on every protected route; the Rules and Settings availability probes in `rules-data-source.ts` treat `403` as available. `pnpm run test` in `web/` runs `web/test/api-keys.test.mjs` with Node's built-in runner. **CLI** (`domesti-bot --api-base-url …`): `--api-key` / `DEVICE_MANAGER_API_KEY` is used for reads, and `POST /v1/execute-line` (admin scope) uses `--admin-api-key` / `DEVICE_MANAGER_ADMIN_API_KEY` when given, otherwise the regular key; a `401` or `403` prints which key to pass. The user and system systemd units mention `DOMESTI_ADMIN_API_KEY` and `DOMESTI_READ_API_KEY` next to `DOMESTI_API_KEY`.
- **Write-only secrets policy (domesti-bot#727).** Settings endpoints must not return secret material on read. The rules, enforced by `tests/python/test_settings_secret_contract.py`:
  - **Operator-supplied secrets** (Kasa password, Tailwind token, Vizio token, EP1 Noise PSK) are write-only: the API accepts a replacement and reports only whether one is configured (`stored_in_database` / `*_configured`) and, once added, `updated_at`. The operator has the original (vendor app, device, password manager), so nothing is lost.
  - **Machine-generated secrets that the system delivers itself** (the My Tracks relay key, sent to My Tracks during pairing) are never shown or returned at all: no human needs to transcribe them, and they are recovered by regenerating (re-pairing). Show-once (return it only in the response that creates it) is for a generated secret a person must copy somewhere by hand.
  - **Identifiers are not secrets.** The Kasa account email may be returned so the operator can tell which account is configured.
  - **No fingerprints for low-entropy secrets.** Do not return last-four characters or hashes: the Tailwind control key is six digits and any fingerprint of it can be brute-forced offline.
  - **Request secret fields** use `Field(repr=False, json_schema_extra=_WRITE_ONLY_SECRET)` (`app/api/schemas.py`) so they stay out of `repr()` and tracebacks and are marked `writeOnly` in the OpenAPI schema.
  - **Validation errors never echo values.** `_validation_error_handler` in `app/api/app.py` returns only `type`, `loc` and `msg` in the 422 `detail` list; FastAPI's default includes `input`, which would return a rejected secret. Validators must not put the submitted value in their error message at all; the one accepted exception (non-secret identifiers and numbers the caller needs to see) is spelled out in *Validation messages never echo submitted values* below, and `tests/python/test_validation_messages_no_echo.py` enforces it for the connection code, times and cron expression.
  - **Tests.** Never add a real secret to a fixture; use an obvious `SENTINEL-...` value, and build it (as `tests/python/test_settings_secret_contract.py` does) rather than writing it as a literal next to a `token` or `key` name, because gitleaks' `generic-api-key` rule flags such literals and fails the `secret-scan` job. A settings response with a secret-bearing string property (any name containing pass, token, secret, psk, key, auth, cred or bearer, a `pin` word, or starting `stored_`; untyped fields count as strings) fails the contract test, a seeded secret in any parameter-free settings GET (scanned before and after pairing), in the responses to the secret PUTs, the pair POST and the Kasa / Tailwind / EP1 DELETEs fails the sentinel test (the credential `Test` bodies are covered by each setting's own tests), and the only exemption is the Kasa account email (`stored_username`), an identifier. Settings credential resolvers (`resolve_kasa_credentials`, `resolve_tailwind_token`, `resolve_ep1_noise_psk`, `resolve_vizio_auth_token`) treat a stored secret that no longer decrypts as absent and log a warning instead of raising.
- **Vizio per-TV token (write-only).** `GET /v1/settings/vizio/tvs` lists each TV with `auth_configured`, `auth_source` and `updated_at` (when its database row was last written), never the token. The panel keeps the token field empty: "Paste token from pairing" when unpaired, "Saved. Leave blank to keep current" when the database holds it, and a note when the environment or command line provides it. On a paired TV the Save button appears as soon as a replacement token is typed (or use Re-pair); Test with a blank field uses the stored token on the server, and the panel shows the TV-list error instead of guessing a device id when the list cannot be loaded.
- **EP1 Noise PSK (write-only).** `GET /v1/settings/ep1-noise-psk` reports `configured`, `source`, `stored_in_database` and `updated_at`, never the key. The key is optional (Homey / pre-adoption firmware is plaintext), so the panel placeholder says to leave it empty for plaintext firmware and "Saved. Leave blank to keep current" when one is stored. Test with a blank field resolves the stored key on the server (CLI, then environment, then database); a stored key that no longer decrypts is treated as absent everywhere (`resolve_ep1_noise_psk` logs a warning instead of raising, so the EP1 manager and the calibration, occupancy and Bluetooth routes keep working), Settings reports it as stored but not configured with a note, and Test says to enter it again. The panel also notes when `EP1_NOISE_PSK` or `--ep1-noise-psk` overrides the saved key.
- **My Tracks relay key (never returned).** Pairing generates the relay key (`secrets.token_urlsafe(32)`), stores it Fernet-encrypted and sends it to My Tracks in the pair call; the key is never shown or returned. The old `GET /v1/settings/my-tracks/relay-key` endpoint is removed. `POST /my-tracks/pair` and `GET /my-tracks/pair-status` report `relay_key_configured` and `relay_key_updated_at` (when pairing generated it), and the panel says so and tells the operator to re-pair to replace it. The new key is stored only after My Tracks has accepted it, so a pair or re-pair that My Tracks rejects leaves the previous, still-registered key and its `relay_key_updated_at` untouched (and a failed first pair stores none): the panel shows the error and the operator simply tries again; there is nothing to finish by hand. The one exception is a failure to store a key My Tracks already accepted (a database error; the secrets key is checked before registering): then My Tracks holds the new key while domesti-bot keeps the old one, webhooks fail, and the mismatch is recorded as `last_pair_error` (the panel shows it even while paired) until the next successful pair. The key is still used in both directions (My Tracks presents it to the webhooks, domesti-bot presents it on request-location); splitting it into one credential per direction, with the verifying side keeping only a hash, is the proposed design in `docs/RELAY_KEY_DIRECTIONS.md`.
- **Relay credentials, protocol 2 (a key per direction).** Pairing now asks My Tracks which protocol it speaks (`protocol_version` in its domesti-bot config) before sending any key. With protocol 2 it runs `app/mytracks_pairing_flow.py`: generate `K_in` (My Tracks presents it to us) and `K_out` (we present it to My Tracks) and a pairing id, stage them locally (`app/mytracks_relay_keys.py`: `K_in` only as a keyed HMAC-SHA-256 verifier, the pepper and `K_out` Fernet-encrypted in `app_secrets`, all rows written in one transaction) and on My Tracks (`POST .../pair/` with `protocol_version: 2`, which stages and activates nothing), probe both directions (My Tracks posts a test location to our staged URL with the staged `K_in`; we call its auth-check with the staged `K_out`), then persist the pairing as `activating` **before** sending `POST .../pair/activate/` and promote when My Tracks confirms. A lost answer is retried with backoff, then the state is queried; if My Tracks stays unreachable the pairing stays `activating` (staged values kept, expiry suspended, the previous pairing still works) and `POST /v1/settings/my-tracks/pair/reconcile` (or the next pair attempt) settles it by asking My Tracks: promote if it reports `active`, discard only if it confirms the pairing never activated. A failure before activation leaves the previous pairing untouched. Webhook verification accepts the active, the staged (while pending) and the previous `K_in` (60 seconds after an activation) and compares every candidate. An old My Tracks that ignores the new fields adopts `K_in` as its one shared key; domesti-bot then adopts it too (protocol 1) so the two stay in sync, which `pair-status` shows as `relay_protocol_version: 1`. `PATCH /v1/settings/my-tracks/relay-protocol` with `require_protocol_2: true` refuses that fallback up front (nothing is sent). A pairing left `activating` blocks a new one (409): its staged keys may already be active on My Tracks, so they are kept until it is settled, and the server tries to settle it at start-up when the My Tracks admin password is saved. If My Tracks cannot be reached for it, *Reset* in the panel discards it. The routes run the blocking flow in a worker thread (`asyncio.to_thread`): during the probe My Tracks calls back into this server's webhook, which a blocked event loop could not answer (`test_pairing_does_not_block_the_event_loop...` pins it). Only one pairing or reconcile runs at a time per process; a protocol 2 pairing is never downgraded to one shared key because My Tracks could not be asked; rows that can no longer be decrypted read as absent so pairing recovers. Unpairing deletes every relay row. Tests: `test_mytracks_relay_keys.py`, `test_mytracks_pairing_flow.py`, `test_api_mytracks_pairing_v2.py`. Request-location presents `K_out` under protocol 2 (the shared key under protocol 1). `POST /v1/settings/my-tracks/pair/revoke-previous` stops the previous inbound key at once (`relay_previous_key_expires_at` in `pair-status` shows the remaining grace), and the My Tracks panel shows the protocol, an unconfirmed activation with a *Check activation* button, the require-protocol-2 checkbox and *Revoke previous key*.
- **Browser hardening headers.** `_SecurityHeadersMiddleware` in `app/api/app.py` sets `X-Content-Type-Options: nosniff` and `Referrer-Policy: strict-origin-when-cross-origin` on every response (not `no-referrer`: OpenStreetMap's tile servers expect a Referer), and a Content-Security-Policy on every `text/html` response, including `/static/index.html`: `script-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`. `frame-ancestors 'none'` means the UI cannot be embedded in another page, such as a Home Assistant iframe panel. There is deliberately no `default-src`, because the page pulls Leaflet CSS from unpkg, OpenStreetMap tiles and LAN device artwork and uses inline styles; tightening further needs a browser-verified resource inventory. There is no CSP exemption: the standalone design prototype, which runs an inline script, lives at `docs/prototypes/compact-layout-prototype.html` (open it from disk), outside the served and packaged `app/api/static/` tree. `tests/python/test_api_security_headers.py` fails if any served HTML page gains an inline script or event-handler attribute, since `script-src 'self'` would break it.
- **Fernet key rotation.** `DOMESTI_BOT_SECRETS_KEY` / `domesti_secrets_key` hold one key or several, comma-separated (the JSON file also takes a list), newest first: `app/db/secrets.py` builds a `MultiFernet` that encrypts with the first key and decrypts with any (`parse_secrets_key_list` in `app/db/secrets_key.py`; one invalid entry makes the whole list a configuration error). `rotate_app_secrets` re-encrypts every `app_secrets` row under the newest key in one transaction, skips rows already on it, never changes `updated_at`, logs `secret re-encrypted key=<name>` per row after commit, and aborts with every row untouched if a row decrypts under no configured key (`skip_undecryptable` reports and leaves those rows; `dry_run` previews). The REPL command `rotate-secrets [--check] [--skip-undecryptable]` drives it and is local to the CLI (refused by the HTTP REPL endpoint). `GET /v1/settings/secrets-key` reports counts only (`configured`, `source`, `generation_count`, `rows_total`, `rows_current`, `rows_on_older_generation`, `rows_unreadable`) so an operator can tell when an old key may be dropped (`secrets_key_status`). Procedure: `docs/SECRETS_KEY_ROTATION.md`. Tests: `tests/python/test_secrets_rotation.py`, `tests/python/test_rotate_secrets_repl.py`, `tests/python/test_api_settings_secrets_key.py`.
- **Validation messages never echo submitted values.** The 422 handler returns each error's `msg`, so a validator must say what it expected, not what it received: the connection code and the `local_time_window` times no longer appear in their messages (`tests/python/test_validation_messages_no_echo.py`). The `schedule_cron` expression and croniter's own message (which quotes it) are not echoed either. The accepted exception is non-secret identifiers and numbers that the caller already knows and needs to see to fix the request: an unknown rule id or user id, a geofence id that does not match the path, a `HOST:PORT` spec in a credentials test, an out-of-range preset such as the sensor collection interval, and enum values or counts in rule-shape errors. Never put a credential, token or free-text field in a message.
- **Pairing URLs and plain HTTP.** `app/pairing_transport.py` is a guard against an honest operator's misconfiguration, not a defense against a hostile one: it decides from the URL text alone (no DNS lookups, so a public name that merely ends in a local suffix is trusted as local). `https` is always fine; `http` is fine on loopback; allowed with a warning on a private, link-local or shared-address (100.64.0.0/10, CGNAT and Tailscale) address or a local-looking name (`.local`, `.lan`, `.home.arpa`, `.internal`, `.localdomain`, a single label); and refused for anything else, including numeric spellings such as `http://134744072` and URLs with a backslash. The refusal applies to every path that sends the relay key or the My Tracks admin password to an address: `POST /v1/settings/my-tracks/pair` (the My Tracks address and the public domesti-bot address, before any key is generated), `PUT /v1/settings/my-tracks` and everything else that goes through `normalize_mytracks_base_url`, and `request_user_location`. `pair-status` returns `transport_warnings` (also for an older stored public-HTTP address, which asks the operator to re-pair with https) and the panel shows them. A bare domain still defaults to `https://`. Behind a TLS proxy the proxy must send `X-Forwarded-Proto: https`, or the derived public address looks like plain HTTP and is refused. Tests: `tests/python/test_pairing_transport.py`. The My Tracks side applies the same rule to the URLs it receives.
- **Secret change audit log.** Every write to the `app_secrets` table (`app/db/secrets.py`, the single choke point for writes from the REST API, REPL and CLI, all through `_audited_write`) brackets each change with records from the `app.db.secrets` logger, by name and never by value. Before the commit, inside the writer transaction, it logs `secret creating|replacing|removing|re-encrypting key=<name>` at INFO. After the commit succeeds it logs `secret created|replaced|removed|re-encrypted key=<name>` at INFO (`re-encrypted` comes from key rotation, below). If the commit fails it logs `secret change rolled back action=<action> key=<name>` at WARNING. A process that dies mid-commit leaves the first record with neither of the others, which tells the operator the outcome is unknown; it is a trace, not a delivery guarantee, and the log is not transactional with the database. A write that fails before it has decided what to change (a rejected update, an undecryptable row during rotation, a missing Fernet key) logs nothing, because nothing was about to change. A rewrite with an unchanged value still logs `replaced`, and the automatic Vizio host-to-MAC migration appears as `created key=vizio_auth:<mac>` followed by `removed key=vizio_auth:<host>`. Vizio keys include the TV's MAC or LAN host, which are identifiers, not secrets. The table's `updated_at` column is what the conversion PRs of the write-only secrets stack (domesti-bot#727) expose as `updated_at` in the settings responses.
- **`Cache-Control: no-store` on `/v1/settings`**: `_SettingsCacheControlMiddleware` in `app/api/app.py` stamps `Cache-Control: no-store` on **every** response whose path is `/v1/settings` or under `/v1/settings/` (all four settings routers), success and error alike. No settings endpoint returns secret material any more (write-only secrets, domesti-bot#727; `tests/python/test_settings_secret_contract.py` enforces it), so `no-store` is defense in depth: it keeps a shared / proxied browser cache from retaining any settings payload after the API key or a stored value changes. New settings sub-routers inherit this automatically as long as they keep the `/v1/settings` prefix.
- **Bind address**: the **user** unit (`etc/systemd/domesti-bot.service`, fpdf-style) passes `--listen-all --listen-port 8003` so the API is reachable on the LAN when no reverse proxy runs on the same host—set `DOMESTI_API_KEY` whenever clients are not fully trusted. The **system** template (`production/systemd/domesti-bot-server.service.template`) keeps `127.0.0.1:8003` for nginx-on-the-same-box deployments.
- **Dev-mode default** (no flags, no env vars): bind to `127.0.0.1` on an **OS-allocated free port** so local collisions with other listeners are unlikely. The startup banner logs `[http] listening on http://127.0.0.1:<port> (api-key …)` so the developer can paste the URL into a browser. The launcher pre-binds the socket with `config.serve.bind_listen_socket()` *before* lifespan / device discovery runs, so the URL appears at the top of the run rather than after the discovery wait. Use `--listen-port <port>` or `DOMESTI_LISTEN_PORT=<port>` to pin a specific port. Precedence: CLI flag → env var → dev default.
- **CORS**: off by default. The bundled UI is served same-origin (`/` and `/static`) and the My Tracks webhooks are server-to-server, so neither needs it. A browser client on another origin is allowed only by listing it in `DOMESTI_CORS_ORIGINS` (comma-separated `scheme://host[:port]`); entries are normalized to what browsers send (lowercase scheme, punycode host, compressed IPv6, default ports dropped) because matching is an exact string comparison, and a wildcard, `null` or an entry that could never match (path, query, fragment, userinfo, bad port) is ignored with a `[cors]` warning. Allowed origins get `GET/POST/PUT/PATCH/DELETE` with the `Content-Type` and `X-Domesti-Api-Key` headers and no credentials (the API authenticates by header, not cookie). `tests/python/test_api_cors.py` covers it.
- **Pydantic schemas** for all request and response bodies live in `app/api/schemas.py`. New endpoints must define typed `*In` / `*Out` models — no raw `dict[str, Any]` return types.
- **`GET /v1/meta` and build stamps.** The web UI reads package version and source commit via :func:`app.build_info.get_build_info` (also used for the FastAPI/OpenAPI `version` string). Resolution order: ``GITHUB_SHA`` or ``DOMESTI_GIT_COMMIT`` when set; then constants in :mod:`app._build_metadata` (populate before packaging with ``./scripts/embed_build_metadata.py`` and ``DOMESTI_EMBED_VERSION`` / ``DOMESTI_EMBED_COMMIT`` so PyPI installs and shallow containers without ``.git`` still show accurate metadata); then ``importlib.metadata.version("domesti-bot")`` after ``pip install``; then ``pyproject.toml`` for a source checkout; finally ``git rev-parse`` when a repository is present.
- **Endpoint additions** must:
  - declare a scope (`dependencies=[Depends(require_scope("read"|"control"|"admin"))]`, or a router-level `require_scope_by_method`) and classify it in `_expected_scope` in `tests/python/test_api_key_scopes.py` (an unclassified route fails the suite) (or be intentionally public like `/health`).
  - return a Pydantic model, not a `dict`.
  - have at least one unit test that drives the route via `httpx.AsyncClient` against the ASGI app.
- **Deferred-discovery lifespan (HTTP server is ready before discovery finishes).** The FastAPI lifespan in `app.api.app.create_app` is non-blocking:
  - On startup it sets `app.state.device_state = None`, `app.state.discovery_error = None`, schedules `bootstrap_device_managers(...)` as an `asyncio` task named `device-discovery`, and **yields immediately**. The ASGI `Application startup complete` log line therefore appears within milliseconds of binding the socket — not after a 5–35s LAN sweep.
  - When discovery succeeds the task assigns `app.state.device_state` and logs `[startup] device discovery complete in N.Ns`. If it raises, the exception's `repr()` is stored in `app.state.discovery_error` and logged.
  - On shutdown the task is cancelled (if still in flight), then `shutdown_device_managers` is called on whatever state did materialize.
  - Static routes (`/`, `/favicon.ico`, `/health`) MUST NOT depend on `app.state.device_state`; they are designed to work the instant the lifespan yields.
  - Routes that need the device managers MUST depend on `_device_state` (or take `DeviceState` annotation). `_device_state` returns a `503 Service Unavailable` with a `Retry-After` header until discovery completes:
    - in-progress → `Retry-After: 2` and `detail: "Device discovery still in progress; check /health and retry shortly"`
    - failed → `Retry-After: 30` and `detail: "Device discovery failed: <repr(exception)>"`
  - `/health` reports the discovery state in its payload: `{"status": "ok", "service": "domesti-bot", "ready": bool, "discovery": "in_progress" | "ready" | "failed", "error": str | None}`. Programmatic readiness checks (smoke tests, deploy hooks, integration tests) should poll `/health` for `discovery == "ready"` rather than racing on the listen banner.
  - **Do not** re-introduce blocking work into the lifespan. Long-running setup (LAN probes, file rebuilds, cache warming) belongs in `_run_discovery` or a similar background task, gated behind a `app.state.*` readiness flag.
  - **CLI REPL** mirrors the same contract: `scripts/domesti-bot` shows the prompt as soon as process wiring is up. Family discovery runs in the background; ready lines print as they land. Device commands while a family is still sweeping print a discovery-in-progress error (not a traceback). Tab completion uses `preferred_label (mac)` via `format_device_display` (still accepts typed MAC, label, or the combined string). After Kasa discovery succeeds, the **CLI** one-shot (`sync_kasa_vendor_aliases=True` on `bootstrap_device_managers`) pushes unique preferred labels onto vendor aliases. HTTP `_run_discovery` leaves that flag false so server (re)starts do not rewrite hardware names. `GET /v1/completion-aliases` returns `{display, matches}` objects per family (breaking vs the old `list[str]` lists; the remote CLI still accepts both).
- **Landing page.** `GET /` reads `app/api/static/index.html` from disk on every request (so dev edits show up without restarting the server) and returns it as `HTMLResponse`, `include_in_schema=False`. The HTML is intentionally minimal: a `<title>` and an empty `<div id="app">` that the compiled TypeScript bundle (`/static/dist/main.js`) hydrates with the tile UI. No admin chrome (success banner, endpoint listing) appears on the user-facing page — endpoint discovery lives in `/openapi.json`. The page is safe to hit before discovery completes (no `_device_state` dependency).
- **Spinner during initial discovery (no 503 banner on first paint).** `/v1/ui/state` returns 503 with `detail: "Device discovery still in progress; ..."` and `Retry-After: 2` while the lifespan's background discovery is running. The frontend's `DomestiBotController.bootstrap()` recognizes that specific 503 (via `HttpError.isDiscoveryInProgress()`, which parses the `detail` field) and keeps a CSS-only spinner up instead of rendering the error banner. It re-polls every `BOOTSTRAP_RETRY_MS = 2s` (matches the server's `Retry-After` hint) until one of three things happens: a payload arrives → tiles render; a different error arrives (auth, 500, network, or 503 with `detail: "Device discovery failed: ..."`) → the error banner replaces the spinner so a wedged or misconfigured server is still visible; the wall-clock deadline `BOOTSTRAP_DEADLINE_MS = 90s` elapses → the banner shows "Device discovery is taking longer than expected" so a healthy-looking spinner can't hide a stuck server forever. Post-bootstrap polling (`POLL_MS = 5s`) is unchanged — transient 503s after that point just flip the family frames to red until the next successful poll.
- **Continuous state monitoring.** Each device manager has a backing `DeviceStateWatcher` in `app/device_state_watcher.py` that runs forever in the background and keeps the in-memory `is_on` / `is_playing` / `is_open` flags fresh. The lifespan starts watchers right after discovery succeeds and signals them via `app.state.watcher_stop` (an `asyncio.Event`) **before** tearing down managers on shutdown, so we never poll a half-disconnected backend. Default cadence is `DEFAULT_POLL_INTERVAL_S = 10s`; override with `DOMESTI_STATE_POLL_INTERVAL_S` (positive float, must be ≥ 1.0). **One asyncio task per backend** runs in parallel; **within each family every device is polled concurrently** each cycle via `_refresh_all_devices_concurrently`. New families must ship async manager refresh APIs (blocking I/O via `asyncio.to_thread`) and a `*PollingWatcher` — see `.cursor/rules/device-family-async-polling.mdc`. Current backends ship polling implementations (no upstream library exposes a webhook / event stream today); a future event-driven backend should ship its own `DeviceStateWatcher` subclass — the lifespan picks it up through `build_default_watchers` without any other change. Per-device exceptions inside a watcher are logged and swallowed; one bad device must not stop the loop. **Unresponsive-device recovery** (domesti-bot#867, #876): `UnresponsiveRecoveryWatcher` runs one instance per family beside that family's poller (Kasa, Sonos and EP1; the family only names it in the log; EP1 probes each silent sensor at its last address and its ARP address, accepts one whose live `device_info` carries the expected MAC, updates the existing sensor object in place because the subscription watcher holds it, and on the sweep cycle browses mDNS for one ARP does not know; Sonos probes each silent speaker at its last address and its ARP address and accepts one whose live device description carries the expected MAC (never the per-address cached `SoCo.uid`), and the periodic SSDP sweep finds one ARP does not know) and every `RECOVERY_INTERVAL_S` (300 s) calls the manager's `recover_unresponsive()` (the `RecoverableDeviceManager` protocol in `app/device_manager.py`), which for Kasa retries each unresponsive tile (a plug that lost power) at its last address and at its ARP address with bounded timeouts, and every `RECOVERY_SWEEP_EVERY`-th cycle (6, so every 30 minutes) also runs one UDP sweep for a plug whose address changed. A plug that answers replaces its stub and the cache row follows it; a plug that stays silent is left untouched and logs only at DEBUG. A concurrent `rediscover()` wins: its device map replaces the one recovery started from, and the recovered sessions are closed.
- **Auto-open browser (dev mode).** When `scripts/domesti-bot-server` is launched interactively and binds to a loopback address (`127.0.0.1` / `::1`), `config.serve.browser_url_for_auto_open` returns `http://127.0.0.1:<port>/` and `_open_browser_after_server_ready` waits for `server.started=True` then calls `webbrowser.open(url, new=2)`. Auto-open is suppressed when (a) `--no-browser` is passed, (b) `$INVOCATION_ID` is set (we're running under a systemd unit), or (c) the bind is on `0.0.0.0` / a specific LAN IP. The production systemd template passes `--no-browser` explicitly so the intent is visible in the unit file. Browser-side failures (no `$DISPLAY`, no `webbrowser` registered) are logged and swallowed — never take the launcher down.
- **LAN-accessible mode (`--listen-all`).** `scripts/domesti-bot-server --listen-all` is a convenience shortcut for `--listen-host 0.0.0.0` — useful for opening the UI on a phone or another laptop on the same network. Precedence inside `resolve_listen_address`: explicit `--listen-host ADDR` always wins, then `--listen-all` → `0.0.0.0`, then `$DOMESTI_LISTEN_HOST`, then the dev default `127.0.0.1`. The banner enumerates every non-loopback IPv4 the host knows about (one `[http] network: http://…` line each). Browser auto-open stays suppressed on wildcard binds (no single "right" URL to pick). **Security nudge**: when bound to `0.0.0.0` *and* `$DOMESTI_API_KEY` is unset, the launcher logs a single `WARNING` — every LAN client can otherwise drive every endpoint unauthenticated. The **user** systemd unit (`etc/systemd/domesti-bot.service`) passes `--listen-all` for the same reason fpdf does; the **system** template under `production/systemd/` keeps loopback when TLS terminates on the same machine.
- **Optimistic UI updates (per-tile actions).** Clicks on a tile's `Turn it on/off` or `Open it / Close it` button mutate the controller's cached `state` *before* the HTTP round-trip via `predictDeviceState(family_id, device_id, next_state)` and re-render. The button label flips immediately so the user can chain actions without waiting for the response. The prediction also registers a `PendingPrediction` entry with `expiresAt = performance.now() + OPTIMISTIC_GRACE_MS` (8s) keyed by `familyId\u0000deviceId`. On every subsequent `refresh()` we run `applyPendingPredictionsTo(state)`: matching readings drop the pending entry (confirmed), contradicting readings *during the grace window* are overlaid with the predicted state (no label flicker while a Tailwind door transitions through `unknown`/`OPENING` or a Kasa relay is still settling), and expired entries are dropped so the next refresh shows reality (this is how a genuinely failed action becomes visible after ~8s). On per-tile action failure (HTTP throw) we drop the prediction immediately and refresh — the action provably didn't land, so the grace window would only mislead.
- **Optimistic UI updates (bulk actions).** The per-family `Turn off all` / `Pause all` / `Close all` and the global `Turn off / pause / close everything` buttons use the same prediction machinery via `predictBulkOffForFamily(family_id)` / `predictBulkOffGlobal()`. Both helpers walk the cached state, skip every device with `exclude_from_global=true` (the backend won't touch them, so neither should the overlay), and call `predictDeviceState(..., bulkOffStateForKind(device.kind))` for each remaining device — `"off"` for switches, `"paused"` for speakers, `"closed"` for doors. The grace window then suppresses any contradicting poll reading until the bulk action is confirmed or the 8s window expires. On bulk-dispatch failure we clear the just-registered predictions (family-scoped for `onBulkOffFamily`, everything for `onBulkOffGlobal`) so a request that never landed server-side doesn't leave the UI lying about device state.
- **Standardized state + action colors.** CSS variables drive every state / action color on the landing page: `--accent` (green) for active / positive outcomes, `--danger` (red) for single-device off/pause/close actions, `--bulk` / `--bulk-fg` (warm orange + white label, `btn-bulk`, tuned separately in light and dark theme blocks) for per-family and global bulk-off controls, and `--pending` (amber) for transient `unknown` state (Tailwind OPENING/CLOSING, Sonos pre-poll). **State badges**: `tile-state-on`, `tile-state-playing`, and `tile-state-open` are green; `tile-state-off`, `tile-state-paused`, and `tile-state-closed` are red; `tile-state-unknown` is amber. **Per-tile toggle**: colored by the *action* it will perform, not the current state — `data-on="false"` (next click turns the device on, resumes playback, or opens it) is green, `data-on="true"` (next click turns it off, pauses it, or closes it) is red. **Bulk buttons**: per-family `Turn off all` / `Pause all` / `Close all` and global `Turn off / pause / close everything` use `btn-bulk` (`--bulk`) so multi-device commands are visually distinct from per-tile red toggles while still reading as cautionary. **Solid fills under white text** (the operator alert, the presence notices, the device tiles, the per-tile toggle, `btn-danger`, `tile-error`, the error toast, the PWA install button and the broken-rules badge) use `--danger-solid` / `--accent-solid`, which stay the same in both themes: `--danger` and `--accent` are brightened in dark mode for use as text and accents, so white text on them as a fill is far below the 4.5:1 WCAG AA ratio (2.5:1 and 1.8:1). `btn-bulk` keeps its own `--bulk` fill with `--bulk-fg` text, and `--bulk` is the same `#c2410c` in both themes so that pair also reaches 4.5:1 in dark mode. A banner message is a `<p>`, and the global `p` rule sets the muted color, so it must set `color: inherit` itself. Banner button hover and focus states darken the fill instead of lightening it (a white tint under white text drops the green notice to 3.5:1) and keyboard focus draws an outline. `tests/python/test_banner_readability_ui.py` measures the computed contrast of both banners in both color schemes (and with a saved page theme that disagrees with the OS scheme), plus the button on hover and keyboard focus, in a real browser; it also renders every filled component above (and the unknown and warning tones, which use dark text) from the page's own stylesheet in each scheme and requires 4.5:1 for its text (3:1 for the discovery progress bar against its track), and a stylesheet check fails any rule that fills with a plain `--danger` or `--accent` background (the discovery progress bar is the one allowed exception, because no text sits on it). When introducing a new button, pick the variable that matches the *outcome* of clicking it; do not reach for `--family-color` (that variable owns the family-grouping cues — the left tile stripe and the icon next to the family heading — and must not double-duty as state).
- **Disable actions when backend is unreachable.** When `refresh()` fails and `connected` flips to `false`, every action element is rendered with the HTML `disabled` attribute: per-tile toggle, per-tile "exclude" checkbox, per-family bulk button, and the global "Turn off / pause / close everything" button. CSS rules (`.tile-toggle:disabled, .btn:disabled`) gray-scale them and set `cursor: not-allowed`; the red family frame plus the grayed controls together make the offline state unmistakable. As soon as the next poll succeeds the controls re-enable on the next render — no extra plumbing needed.
- **Sonos speakers in the web UI.** The `sonos` family renders alongside `kasa` and `tailwind` in alphabetical order. `UIDeviceOut.kind = "speaker"` and `state = "playing" | "paused" | "unknown"`. Per-tile clicks call `POST /v1/ui/sonos/zones/{uid}/toggle` (body: `{"playing": bool}`) which dispatches to `SonosSpeakerDevice.pause()` / `resume()`; the per-family `Pause all` button calls `POST /v1/ui/sonos/pause-all` (skips speakers whose cached `is_playing` is not `True`); and the global `Turn off / pause / close everything` action calls `_bulk_pause_sonos_apply_impl` after the kasa and before the tailwind step. The `unknown` state covers the pre-poll window plus any speaker whose UPnP transport read failed; the controller treats it the same way it treats `paused` for the toggle (so the next click pauses — a SoCo `pause` on a stopped queue is a no-op rather than an error). Read state from `SonosSpeakerDevice.is_playing` (`bool | None` cache), never from `transport_state_summary()` on the request path — the latter is a live UPnP call and would block the HTTP worker on a slow speaker. The cache is refreshed by `SonosPollingWatcher` every `DEFAULT_POLL_INTERVAL_S` seconds and by every `pause()` / `resume()` call (post-action sync). Family color: `#8B5CF6` (violet) — picked so kasa-blue, sonos-violet, and tailwind-green are all distinguishable on a single screen.
- **Sonos UPnP 701 ("Transition not available").** Sonos rejects a `Play` on a speaker with an empty queue / no media source, and rejects either `Play` or `Pause` while a speaker is mid-`TRANSITIONING`. `SonosSpeakerDevice.pause()` / `resume()` catch the resulting `SoCoUPnPException(error_code="701")`, refresh the cached `is_playing` from a live UPnP read (so the next render shows truth), and re-raise as `SonosTransitionUnavailableError`. The HTTP endpoint maps that domain error to **`409 Conflict`** with a human-readable detail message (`"… cannot resume — the queue is empty or the speaker is mid-transition. Pick something to play from the Sonos app first."`); the front-end surfaces that detail through the action-error toast (see below) and then runs the standard `clearPendingPrediction → refresh()` recovery so the tile snaps to reality. `_bulk_pause_sonos_apply_impl` catches the same domain error and silently drops the offending speaker from both `affected` and `skipped` (it isn't excluded — the user didn't ask — and it wasn't paused either), so one stuck speaker never takes down a global "Turn off / pause / close everything" action. Other UPnP fault codes propagate as-is — only 701 has a known graceful translation.
- **Family header icons.** Each family-section renders an inline SVG icon next to its `<h3>` title — lightbulb for `kasa` ("Lights & plugs"), speaker for `sonos` ("Sonos speakers"), pitched-roof house for `tailwind` ("Garage doors"). Icons live in `FAMILY_ICON_PATHS` in `web/src/main.ts` as plain SVG `d=` strings; `createFamilyIcon(family_id)` builds the `<svg>` in the SVG namespace (`createElementNS` — `createElement` would produce inert HTMLUnknownElement nodes), wraps the paths in `stroke="currentColor"` so the CSS rule `.family-icon { color: var(--family-color, var(--muted)); }` paints them per-family, and stamps `aria-hidden="true"` because the adjacent `<h3>` text is the real label for assistive tech. Adding a new family is a one-line entry here plus the existing `color` field in `app.api.ui_state._FAMILIES`. The icons replaced an earlier 10×10 `::before` colored square — the family colour cue stayed (now carried by the SVG fill instead of a swatch), and the icon adds a glanceable category hint.
- **Device presence notices (domesti-bot#867).** A device that stops responding raises a `disappeared` notice and one that answers again a `reappeared` notice (`app/device_presence.py`; notices live in memory, so after a restart a device that is still missing is announced again, except for the one answer that is stored, "keep checking"). `KasaDeviceManager` raises them from `_finalize_kasa_lookup` (a cached plug that no protocol or ARP answer reaches, or one a rediscover finds again) and from `is_on`: a live plug whose state poll fails `UNRESPONSIVE_AFTER_FAILED_POLLS` (3) times in a row is flagged unresponsive, and the next successful poll clears it. `SonosDeviceManager.is_playing` does the same for a speaker whose transport read fails (`SonosSpeakerDevice.poll_playback_state` raises; the post-action `update_playback_state` still swallows), `Ep1DeviceManager.run_subscription_session` does the same for a sensor whose subscription session fails to connect (`UNRESPONSIVE_AFTER_FAILED_POLLS` sessions in a row; a session that subscribes clears the flag and the subscription watcher keeps retrying a flagged sensor), with the threshold shared in `app.device_manager`. `GET /v1/ui/state` returns them in `presence_notices` (oldest first; a `disappeared` notice is listed only until the operator decides). A `disappeared` notice asks for a decision: `POST /v1/ui/presence/{notice_id}/keep-checking` hides it and lets the family's `UnresponsiveRecoveryWatcher` keep trying (the outage may be transient), and stores the answer in the `device_presence_keep_checking` table (`app/device_presence_decision_store.py`, domesti-bot#874): the discovery task attaches the store to the discovery database (off the event loop) before it bootstraps the managers, so a plug that is still missing after a restart stays hidden and a slow or locked database cannot delay HTTP startup; database writes (and the cleanup deletes) are queued to one ordered writer thread so they never block a request handler or the event loop, and the lifespan flushes the queue at shutdown; the answer is cleared when the plug answers again or is forgotten, a device that left the roster has it cleaned up, and it expires after 30 days (`KEEP_CHECKING_TTL_S`) so a retired plug is asked about again; a storage failure is logged by the writer and the answer still takes effect until the next restart, and forgetting a device or its return clears any stored row even if the first read of the database failed, and `POST /v1/ui/presence/{notice_id}/forget` removes the device from the live roster and from the family's discovery cache (`kasa_discovered_devices` for Kasa, `sonos_known_zones` for Sonos, `ep1_known_devices` for EP1) (the manager's `forget_device`, the `ForgettableDeviceManager` protocol, found by the notice's family: `KasaDeviceManager.forget_device`, `SonosDeviceManager.forget_device` and `Ep1DeviceManager.forget_device` today, and a family whose manager cannot forget yet is `409` with the notice left in place; the display name and UI preferences are kept so the plug gets them back if it returns). A `reappeared` notice is informational: `POST /v1/ui/presence/{notice_id}/dismiss` clears it, and it expires after 24 hours. All three are `control` scope; an unknown notice is `404` and an action that does not match the notice kind is `409`. **Web UI** (`web/src/presence-notices.ts`, wired in `web/src/main.ts`): a banner stack above the tile grid, red for `disappeared` (buttons *Keep checking* and *Forget it*; forgetting asks for confirmation first) and green for `reappeared` (*Dismiss*), styled by `.presence-notice*` in `index.html`. A notice that appears while the page is open also raises an error or success toast, since the banner can be scrolled out of view; notices already present on first load stay silent. Tests: `test_device_presence.py`, `test_device_presence_decision_store.py`, `test_kasa_presence.py`, `test_api_ui_presence.py`.
- **Garage entry togetherness (`users_together`, domesti-bot#932).** The garage entry rules wait on `app/users_together.py`, a pure module that estimates whether two phones travel together; full design and field cases are in `docs/RULE_ENGINE_PLAN.md` (*Design: travelling together*). Three bases settle a pair that would otherwise stay unknown until the 120 s deferred-edge grace expires. **Home Wi-Fi apart** (`ApartBasis.HOME_WIFI`): when one user's newest report (at most 20 minutes old, a re-sent old fix counts) was on the home network and the other user has a fresh good fix off it, the pair is apart if that user was at least `far_m` from the reported position when that newest report was made (judged at the user's fix closest in time to it, which must be within 300 s; domesti-bot#940: older reports of the run are not judged, because a phone still on the home network at its newest report did not leave, and the evaluator's 10 minutes of track rarely reach back to them); how close the two are now does not matter, and a newest report whose row, or a row sharing its report time, does not qualify proves nothing. **Carried history** (`TogetherBasis.CARRIED_HISTORY`): a pair that was close for the whole last minute before one phone went quiet, or skipped a long gap, is carried forward as together for at most 180 s (`carry_window_s`), with at least 3 good fixes per user in the previous 5 minutes and one in the minute, a mean closeness of at least 0.9 or the rule's `min_confidence` when higher, no dropped fix clearly away (unless the same user has good fixes within 60 s on both sides of it that are themselves near the other user), and no fresh home-Wi-Fi report on either phone. It is used only when the evaluation is a geofence edge (`carry_enabled`), and the together tracker ignores it. Accepted trade-off: a real split in the last 180 s before a phone goes quiet still reads as together for that long. The `[rules] deferred edge expired` log line carries `reason=` and `since_report_s=` so one line says what the edge was waiting for. **Resident home phone** (`ApartBasis.RESIDENT_HOME_PHONE`, domesti-bot#966): a phone whose newest report is a home-Wi-Fi report at most 300 s old, after at least 300 s of home-Wi-Fi reports with no silent gap over 960 s, settles a pair as apart, only where the estimate would otherwise be unknown or stale, against a user whose newest good fix is off the home network, at most 300 s old and never within `near_m` (after both accuracy circles) of it, so a late or coarse arrival fix no longer leaves the entry rule unknown; the plan has the details and the back-test.
- **Visitor mode (domesti-bot#984).** A persisted on/off switch plus a persisted set of device ids (`visitor_mode_state`, `app/visitor_mode_store.py`; logic in `app/visitor_mode.py`) that keeps automations from turning selected devices off while visitors are in the house. It is changed by hand only (no expiry, schedule or rule trigger). `dispatch_rule_device_actions` in `app/rule_actions.py` skips an action only when it is in the off direction (`RuleDeviceActionType.direction()`: `turn_off`, `pause`, `close`) and names a selected device, read per action so a change made during a batch applies to the rest of it, so a mixed rule still runs its on-direction actions. A name that does not resolve to a roster device (a backend alias such as a Kasa host that the roster does not list) is skipped while its family holds a selected device (fail closed); a roster device's host, label or MAC all resolve to it; manual UI, CLI and bulk actions never go through that gate. The selection is stored as family-qualified keys (`family:mac`), so two families that report the same id never protect each other's devices; a row stored in the bare-MAC form before this change reads as unreadable, so the mode fails closed (every off-direction action is skipped) until the checklist is saved again. A skipped action becomes a `RuleDeviceActionOutcome` with `skipped_reason=visitor_mode`; the rule still records a fire (so cooldowns and dwell episodes are consumed once) and its status shows `last_skip_reason` / `last_skip_detail`. Notification emails keep going out and say which devices were not touched, with the usual provenance footer and an Automations deep link `#/automations/visitor`. The selection defaults to the lights (Kasa switches whose compact icon is a bulb, lamp, lantern, led, light, pendant, strip or `room_*`) until the operator saves one; a light discovered after the last save is selected and marked new, and a light the operator unchecked is never re-added. A storage error reading the mode fails open (it logs and runs the actions); a device roster that cannot be read while the mode is on protects every off-direction action. A visitor skip counts as the fire even when another action of the same rule failed, and skips from delayed drains of one fire accumulate in the status (in memory: after a restart the status shows the latest drain only, while the email lists every device). Routes: `GET`/`PUT /v1/rules/settings/visitor-mode` (read for `GET`, `control` for `PUT`), plus a `visitor_mode` summary in `GET /v1/ui/state`. **Web UI**: the switch and the device checklist exist only in the Automations → Visitors tab (`web/src/visitor-mode-settings-panel.ts`, read-only at phone widths, `web/src/layout-media.ts`); the Automations tab bar is sorted lexicographically (Conditions, Data, Geofences, Mail, Rules, Status, Users, Vacation, Visitors). The dashboard has no visitor banner or header toggle: while the mode is on, the only cue is the header robot, which becomes the same robot with two more robots behind it at the same size (`web/src/brand-robot.ts`; on a phone it is still the About entry), and the About dialog says visitor mode is on (`web/src/visitor-mode-ui.ts`). Tests: `test_visitor_mode.py`, `test_api_visitor_mode.py`, and the browser tests in `test_rules_hub_ui.py`.
- **Vacation mode holds rules that turn things on (domesti-bot#1033).** While the vacation latch is armed and `vacation_mode.enabled` is true, `RuleEvaluator._skip_for_vacation_mode` (called first in `_execute_rule`, which every trigger path goes through) keeps a rule that has at least one on-direction device action (`turn_on`, `resume`, `open`) from firing, unless the rule sets `run_during_vacation: true`. A rule with only off-direction actions, or none (alerts such as `away-garage-open-alert`), and a `dry_run` rule (it changes no device) always run, and so does a rule woken by an enter edge of the home geofence (`home_geofence_ids`, the same set the latch disarms on): the house is not empty then, and the edge would not be replayed if the latch, which has its own accuracy limit, had not disarmed yet. An enter edge of another geofence does not count. The skip is recorded like a cooldown skip (`[rules] skipped ... reason=vacation_mode`, `last_skip_reason=vacation_mode`) and consumes neither the cooldown nor the daily cap, so the rule fires normally once the latch disarms. The latch is read from `vacation_mode_state`; a failure to read it or its settings fails open (the rule runs) and logs `[vacation] could not read the latch`. `_process_location_update` and the periodic loop tick the latch before they judge any rule, so an arrival disarms the latch first and the arrival rules still run (the disarm used to land after them); the transition mail is sent from a background task (`defer_email`) so SMTP never delays those rules, and `RuleEvaluator.close()` waits up to 10 s for it. A held dwell-satisfied rule is not counted as attempted, so its debounce slot stays clear and the same streak fires after the latch disarms. Delayed actions of a rule that already fired are not held. The rules editor keeps `run_during_vacation` when it saves an existing rule but has no control for it; set it in the rules file. Tests: `tests/python/test_rule_evaluator_vacation_gate.py, test_rule_evaluator_vacation_latch_order.py, test_rule_evaluator_vacation_mail.py`.
- **A late arrival holds the "EP1 clear" rules for 30 minutes (domesti-bot#1034).** When someone enters the home geofence (`home_geofence_ids`) while the evening window is open (sunset plus `arrival_grace.window_start_offset_minutes` until midnight, `in_evening_window` in `app/rule_conditions.py`), `RuleEvaluator._note_late_arrival` (called in `_process_location_update` right after the vacation latch tick, so the rules judged in the same update see it) saves the arrival time in `arrival_grace_state` (`app/arrival_grace_store.py`; a later arrival replaces it, an older one never moves it back) and puts `arrival_grace_until` (the stored arrival plus `arrival_grace.grace_s`, default 1800) on the `RuleEvaluationContext`. `_evaluate_devices_any_in_state_for_s` then treats an EP1 "clear" check as pending with the detail `arrival grace until <local time> (<UTC>)` while `now` is before it and the clear streak alone would have satisfied the check, and afterwards counts the clear streak from the end of the grace or the last occupied reading, whichever is later. It applies to every rule that has the `dwell_satisfied` trigger, turns things off (an off-direction action and no on-direction one) and rests on an EP1 `devices_any_in_state_for_s` with state `clear` (`night-ep1-clear-kitchen-living-room-shutdown`, `kasa-mig-interior-off-2300`, ...); "occupied" checks and rules that turn things on are untouched. The held rule records `last_skip_reason=arrival_grace` (`_skip_rule_conditions_not_met`, only when `arrival_grace_holds` says every unmet condition, edge-only geofence rows aside, is a grace-held EP1 check, nested groups included) with that detail (the end time is local with UTC); it is not counted as attempted, so the periodic dwell sweep fires it once the clear count is met. That is why only `dwell_satisfied` rules are held (all three EP1 clear rules on tron have it): a rule that runs only on a schedule would not be tried again when the grace ends, so it is judged as before. The arrival also re-arms such a rule (the evaluator uses the rules loaded for that update), so a shutdown that already fired on this clear streak can turn the arrival lights off after the grace (`_rearm_grace_held_dwell_rules`); a rule that combines an EP1 clear check with a `users_inside_geofence_for_s` check keeps its consumed-episode debounce (an arrival does not re-arm it); a rule with its own time window (`kasa-mig-interior-off-2300` is 23:00 to 23:59) cannot fire after the window closes. Settings are the top-level `arrival_grace` block of the rules file (`enabled`, `grace_s`, `window_start_offset_minutes`); there is no settings UI yet. A failure to read the state or settings fails open (no grace). An arrival that only reaches the rules through a deferred accuracy edge does not start the grace; a home Wi-Fi arrival does (the home SSID, or low accuracy near the geofence; the tracked home presence before and after the update is compared). An accurate GPS return that skips the enter edge, because it came back inside the outside debounce, is jitter and starts no grace. An invalid `arrival_grace` block turns only the grace off and is logged once; `/v1/rules/status` uses the same fail-open loader (`load_arrival_grace_until`). Tests: `tests/python/test_arrival_grace_condition.py`, `test_arrival_grace_sweep.py`.
- **Action / status toast colors.** User-visible toasts and Settings status lines for completed actions must be unambiguously colored: **green** (`ToastVariant.Success` / `--accent` / `.action-toast-success` / `.settings-dialog-status-success`) on success, **red** (`ToastVariant.Error` / `--danger` / `.action-toast-error` / `.settings-dialog-status-error`) on failure. Prefer `showSuccessToast` / `showErrorToast` / `showInfoToast` from `web/src/ui-toast.ts` and `setSettingsDialogStatus` from `web/src/settings-status.ts`. Use `ToastVariant.Info` only for in-progress copy or non-outcome hints — never for a finished success or failure. Keep `.cursor/rules/toast-success-failure-colors.mdc` aligned with this section.
- **Action-error toast for recoverable failures.** Tile / bulk feedback and Sonos 409 hints go through `showErrorToast` / `showSuccessToast` / `showInfoToast` in `web/src/ui-toast.ts` (mounted on `document.body` so the background poll's `render()` — which calls `replaceChildren()` on `#app` — never blows them away). One toast at a time: a subsequent toast replaces the current one and resets the auto-dismiss timer; the user can also click the `×` button. Wired from `onToggleDevice` → `onSpeakerTileActionFailure` when `err instanceof HttpError && err.status === 409` — currently the only per-tile path with a user-actionable server-side hint. `HttpError.detail` (parsed from FastAPI's `{"detail": "…"}` body at construction time, memoised) carries the message. Distinct from `renderError`, which is **destructive** (replaces all of `#app`) and reserved for fatal/bootstrap failures. Reuse `showErrorToast` for any future endpoint that returns 4xx with a hint the user can act on; non-actionable errors should keep falling back to `console.warn` + `refresh()`.
- **Google Cast bring-up is temporarily disabled.** `ANDROIDTV_TEMPORARILY_DISABLED = True` in `app/androidtv_device_manager.py` short-circuits `boot_androidtv()` in `app.domesti_bot_cli.bootstrap_device_managers`, so no Cast tile appears in the web UI, the REPL `androidtv` family stays empty, and the startup banner reports `Google Cast: skipped — temporarily disabled — TODO(google-cast-on-off): …`. The manager class, discovery helpers, SQLite cache schema (`androidtv_discovered_hosts`), and the entire `tests/python/test_androidtv_device_manager.py` suite stay in place so the eventual fix lands without recreating scaffolding. **Root cause to investigate** (`TODO(google-cast-on-off)`): the Cast control path turns devices *on* but does not reliably turn them *off* in the field — likely a session / quit_app interaction with the cached host tuple. When fixed, delete both the constant and the short-circuit branch (grep for `google-cast-on-off`); the `--no-androidtv` CLI flag then resumes its original meaning.
- **Kasa KLAP credentials (newer Tapo / cloud-linked plugs).** TP-Link's newer KLAP protocol has **no anonymous LAN mode**: a device that was paired through the Kasa or Tapo phone app requires the *account email + password* for the LAN handshake. Without them, `Discover.discover` finds the device but `dev.update()` (and every recovery path) raises `AuthenticationError`. Resolution order (`app.kasa_credentials.resolve_kasa_credentials`): `KASA_USERNAME` + `KASA_PASSWORD` env (both, or neither — partial is rejected) → Fernet-encrypted `app_secrets` rows (`kasa_username` / `kasa_password`). Credentials are applied **per host**: UDP discovery stays anonymous; only hosts with `requires_klap_auth` in `kasa_discovered_devices` (exposed as `hosts_requiring_klap_auth`) receive account credentials on reconnect/update — legacy XOR / anonymous-KLAP devices never get credentials attached. Surfaces:
  - **Settings UI** — ☰ menu → Settings → **Kasa** (`GET`/`PUT`/`DELETE /v1/settings/kasa-credentials`). The password is **write-only**: `GET` returns the account email (`stored_username`, an identifier), `password_stored` and `updated_at`, never the password. `PUT` accepts either field alone: omitting the password keeps the stored one, omitting the email keeps the stored email, and a first save needs both. The Test button completes a partial override (only the email changed, or only a new password) from the stored pair on the server (`_resolve_kasa_probe_credentials`). The panel leaves the password field empty with a "Saved. Leave blank to keep current" placeholder. Status lists `hosts_requiring_klap_auth` and `skipped_auth_hosts`. Save hot-reloads credentials into the running `KasaDeviceManager` and runs `rediscover()` (plus state-watcher restart).
  - **Persistent env** — still supported and overrides the database; the systemd unit may load them via `EnvironmentFile=` so they never appear in `ps aux` or shell history. The user-facing WARNING gets an actionable suffix from `_klap_auth_recovery_hint`.
  - **REPL `kasa-creds`** — prompts for email (visible) and password (`is_password=True`); calls `set_credentials` + `rediscover()`, and when a Fernet key is configured writes encrypted `app_secrets` so credentials survive restart. `_repl_cmd_kasa_creds` takes `prompt_fn` as a dependency so tests can exercise it without prompt_toolkit's terminal layer.
- **GoTailwind token (encrypted SQLite).** The six-digit Local Control Key can be stored in `app_secrets` (Fernet ciphertext) instead of plain environment variables. Resolution order for the token: CLI `--tailwind-token` → `TAILWIND_TOKEN` env → decrypted row in SQLite (`app.tailwind_credentials.resolve_tailwind_token`). The Fernet master key loads from `DOMESTI_BOT_SECRETS_KEY` or from gitignored `domesti-bot.config.json` at the repo root (`domesti_secrets_key` field — see `domesti-bot.config.json.example`). Override the file path with `DOMESTI_BOT_CONFIG_FILE`. **`setup-secrets` REPL command** — interactive helper in `app.domesti_bot_cli` that generates or accepts a Fernet key and writes `domesti-bot.config.json` (mode `0600`). **Desktop web UI** — ☰ menu → Settings (`PUT /v1/settings/tailwind-token`); the token is write-only and never returned on read (`GET /v1/settings/tailwind-token` reports `configured`, `source`, `stored_in_database` and `updated_at` only), enforced by `tests/python/test_settings_secret_contract.py`; the panel keeps the field empty with a "Saved. Leave blank to keep current" placeholder and Test with a blank field uses the stored token on the server. Saving hot-reloads the GoTailwind manager; the response sets `restart_required` only when an environment or CLI token overrides the database or the reload fails. **Hub hardware info** — `GET /v1/settings/tailwind/hub-info` reports the controller identity captured on the last successful connect (`product` / model, `firmware_version`, `protocol_version`, `device_id`, `hub_mac`, `host`, `number_of_doors`) from the live `GotailwindDeviceManager` (`_HubMetadata`, populated in `fetch()` from `Tailwind.status()`); it returns `reachable: false` with null fields when GoTailwind was skipped or discovery has not completed. Settings → GoTailwind renders it as a read-only block above the token form.
- **Settings credential Test (read-only).** Each auth card (Tailwind, Kasa, My Tracks, Vizio, EP1) has a **Test** button that calls `POST /v1/settings/…/test` (Vizio: `…/tvs/{device_id}/auth/test`). Probes use ephemeral clients only (`app.settings_credentials_test`) — they never call `rediscover` / `disconnect` on live managers. Credential failures return **200** with `ok: false` and a `detail` string; **4xx** only when the test cannot run (no credentials, no KLAP hosts, missing My Tracks password/domain, unknown Vizio `device_id`, or EP1 with neither PSK nor resolvable host). Optional form overrides (token / username+password / host / Noise PSK) win over stored CLI/env/database resolution. EP1 Homey firmware is plaintext — Test with a host and empty PSK is valid. Operator bring-up: [`docs/EP1.md`](EP1.md).
- **Compact tile icons (static SVG).** Per-device compact tiles load stroke-style SVG files from `app/api/static/icons/compact/<key>.svg` (keys from `UIDeviceOut.compact_icon` / `app.ui_compact_icon.resolve_compact_icon`). Each file is a committed **24×24** asset with `stroke="currentColor"` so tile tinting works via CSS. The web UI fetches and inlines each file at runtime (`web/src/main.ts` — `COMPACT_ICON_BASE`, `loadCompactTileIconInto`). Garage doors use `garage_open` / `garage_closed` based on live state. Whenever you add or change any file under `icons/compact/`, run `./scripts/internal/generate-compact-icon-preview` and **attach** the generated `$HOME/scratch/domesti-bot/tmp/build/review.html` (or a screenshot) to the **PR description** — the gallery is not committed or served from the repo tree (override output with `DOMESTI_COMPACT_ICON_REVIEW_DIR` or `--output-dir`).
- **Static assets.** `app/api/static/` is mounted at `/static/` via `StaticFiles`. Source files (HTML, PWA manifest, service worker, icons) live there directly and are committed; the `dist/` subdirectory is gitignored and rebuilt by `pnpm run build` (see "Web UI" below). The mount is unconditional — a missing `dist/main.js` 404s cleanly without breaking `/`.
- **PWA.** `index.html` links `manifest.webmanifest`; `web/src/main.ts` registers `/sw.js` (served at the URL root, not only under `/static/`, so the worker scope covers the whole app). Install prompts require HTTPS or loopback; LAN-only HTTP still gets manifest metadata in supporting browsers.
- **Favicon.** `GET /favicon.ico` returns `204 No Content` so browser auto-fetches don't generate 404 noise. Do not ship a real icon binary; if branding is needed in the future, prefer an inline SVG behind a separate route.

---

## Web UI

The browser-side dashboard lives in `web/` and is built with **pnpm + esbuild + typescript**. Compiled output is written to `app/api/static/dist/` and served by the Python FastAPI app at `/static/dist/`. The Python server has **no Node dependency at runtime** — Node is required at build time only (locally, in CI, and by `scripts/on-deploy` in production).

**Toolchain pins** (in `web/package.json`):

- `packageManager: "pnpm@10.33.4"` — corepack reads this and installs the exact pnpm version on demand. Do not bump pnpm to v11+ without re-validating `onlyBuiltDependencies` behavior (v11.0/11.1 silently ignored that field for esbuild's postinstall).
- `engines.node: ">=20"` matches the CI matrix and `web/README.md`.
- `pnpm.onlyBuiltDependencies: ["esbuild"]` — pnpm v10+ blocks postinstall scripts by default; esbuild needs its native binary downloaded, so it is explicitly allowlisted. Adding a new dep with a postinstall (sharp, better-sqlite3, etc.) requires extending this list **and** justifying it.

**Layout rules**:

- TypeScript sources go under `web/src/`. No browser code lives in `app/api/static/` — that directory is for committed static assets (HTML, future CSS) and the gitignored build output (`dist/`).
- One `esbuild` call (`web/build.mjs`). No Vite, Webpack, Rollup, or framework-specific dev servers. If a future feature genuinely needs more, that is a documented escalation in this section.
- `tsconfig.json` is **strict** (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `verbatimModuleSyntax`, `isolatedModules`). New code does not opt out without a comment explaining why.
- No frameworks (React, Vue, Svelte, …) in PR1. The first concrete proposal to add one must call this section out and update it as part of the same PR.

**Day-to-day commands** (run inside `web/`):

```
pnpm install --frozen-lockfile   # bootstrap deps from pnpm-lock.yaml
pnpm run typecheck               # tsc --noEmit
pnpm run build                   # esbuild → ../app/api/static/dist/main.js
pnpm run watch                   # rebuild on change (dev only)
pnpm run check                   # typecheck + build (mirrors the CI job)
```

**CI job** (`.github/workflows/ci.yml#web-build`): installs Node ≥ 20, enables corepack, runs `pnpm install --frozen-lockfile`, then `pnpm run typecheck`, `pnpm run build`, and asserts `app/api/static/dist/main.js` exists. A bundle that builds with no output files (silent esbuild misconfiguration) fails CI on the assertion step rather than mysteriously serving 404 in production.

**Deploy** (`scripts/on-deploy`): the hook checks for `node` + `corepack` on PATH (deploy aborts with exit 2 if either is missing), runs `corepack enable pnpm`, then `pnpm install --frozen-lockfile` and `pnpm run build` inside `web/`. The Python smoke-import (`uv run python -c "import config.serve"`) runs after the bundle build, so a missing bundle does *not* fail the hook (the FastAPI app starts fine without it; users just see a `pending` status pill in the landing page).

**The `dist/` contract**:

- Filename is stable (`main.js` / `main.js.map`); no content hashing in PR1. When tile assets need cache-busting we will add hashed names + a manifest, not before.
- `app/api/static/index.html` references `/static/dist/main.js` literally. Both filenames are part of the contract — changing one without the other breaks the page.

---

## Shell Scripts

- **`scripts/internal/`** — maintainer-only helpers (icon preview regeneration, one-off imports). Not invoked by CI, deploy, or the running server. Prefer a single focused script per workflow instead of growing top-level `scripts/`.
- **No file extension on executables.** Runnable scripts under `scripts/` (bash **or** Python) are extensionless kebab-case names (`scripts/domesti-bot`, `scripts/on-deploy`, `scripts/internal/generate-compact-icon-preview`). The shebang declares the interpreter. Do **not** add `.sh` or `.py` to entrypoints users execute directly — reserve `.py` for modules invoked only via `uv run python path/to/module.py` (e.g. `scripts/embed_build_metadata.py`, `scripts/verify_google_cast_discovery.py`).
- **No `.sh` extension.** (Same rule as above; called out because `.sh` is a common mistake for bash.)
- Use `#!/usr/bin/env bash` and `set -euo pipefail` at the top of every script.
- **`shellcheck`** is mandatory for all **bash** scripts (files with `#!/usr/bin/env bash`). Run `shellcheck <script>` before committing; resolve every finding (or annotate the line with `# shellcheck disable=SCxxxx` plus a comment explaining why). CI skips extensionless Python entrypoints under `scripts/` automatically (python shebang); do not rename them to `.py` to satisfy shellcheck.
- **Non-exported variables are lowercase.** Uppercase is reserved for exported environment variables.
- **`readonly`** for any script-level variable assigned once. Declare and assign separately to avoid masking exit codes (SC2155):
  ```bash
  var="$(some_command)"
  readonly var
  ```
- **`local` for all function-scoped variables.** Use `local -r` only for literal parameter assignments — never `local -r foo=$(cmd)` (SC2155).
- **No Python in infrastructure scripts.** Bootstrap scripts (e.g. `scripts/on-deploy`) must not invoke `python3` for utility operations (URL parsing, secret generation, encoding). Use pure bash + `openssl` / `tr` / `printf` — Python may be absent or in a broken venv at deploy time. The exception is a post-`uv sync` smoke import (`uv run python -c "import config.serve"`) at the end of the deploy hook, which is exercising the freshly-installed environment by design.

---

## Standalone Python CLI Scripts

- Executable Python CLIs use **no `.py` extension** — kebab-case, extensionless paths like `scripts/domesti-bot` or `scripts/internal/generate-compact-icon-preview` (same rule as bash entrypoints above).
- `chmod +x` them and use shebang `#!/usr/bin/env python3`.
- They must **auto-activate the uv environment** so they work without manual venv activation:
  ```python
  import os
  import shutil
  import sys

  def _ensure_uv() -> None:
      """Re-exec under `uv run` if not already in the managed environment."""
      if os.environ.get("UV_ACTIVE") or "/.venv/" in (sys.executable or ""):
          return
      uv = shutil.which("uv")
      if uv:
          os.execv(uv, [uv, "run", sys.argv[0], *sys.argv[1:]])

  _ensure_uv()
  ```
- For new CLI tools prefer **Typer** for argument parsing. Existing modules that use `argparse` (e.g. `app/domesti_bot_cli.py`, `config/serve.py`) may continue to use it for consistency with their current style.

---

## Logging

The strategy is intentionally stable so operator tail / grep recipes keep working across upgrades.

**Library code**

- Use the stdlib `logging` module — module-level `_LOGGER = logging.getLogger(__name__)`. Never `print()` from library code.
- Prefer **one log record per event** with a single formatted message. Avoid adjacent `logger.*` calls for the same event.
- For exceptions, prefer `logger.exception("...")` or `logger.error("...", exc_info=True)` — do not pair an `error()` with a separate `exception()` for the same failure.
- When the formatted message is expensive and the level may be disabled, guard it: `if _LOGGER.isEnabledFor(logging.DEBUG): ...`.
- Per-request HTTP access logs are emitted by the FastAPI middleware in `app/api/app.py` (tag `[http]`). Do not log the same request a second time inside handlers.
- Use **transport tags** at the start of the message for client-activity records: `[http]`, future `[http-tls]`, `[ws]`. Reserve plain (untagged) lines for internal lifecycle events (startup, shutdown, discovery results).

**Configuration**

- The dict-config and the `LocalTimeFormatter` live in `app/logging_config.py`. The launcher exports env vars; the Python process calls `apply_logging_from_env()` before uvicorn boots.
- Format: `YYYYMMDD-HH:MM:SS.mmm | LEVEL    | module       | message`.
- Timestamps render in the **system timezone** by default. Set `LOG_UTC=1` (or pass `--log-utc`) to switch to UTC.
- Custom **`TRACE`** level (numeric value 5, below `DEBUG`) is auto-registered for high-volume per-request lines. The `HealthCheckFilter` demotes `/health` access lines to `TRACE` so they never pollute `INFO` output. A complementary path-based demotion lives in `app/api/app.py`: paths in `_QUIET_ACCESS_LOG_PATHS` (currently just `/v1/ui/state`, the web UI's 5-second poll) emit their **successful** `[http]` lines at `DEBUG` so they're invisible at the default `INFO` level but resurface when you turn the dial up to debug a real issue. Failure responses (`>= 400`) for the same paths still log at `INFO` so genuine errors stay visible. Add new noisy poll endpoints to `_QUIET_ACCESS_LOG_PATHS` rather than introducing new filters or per-handler log suppression.
- **File logging**: when `LOG_FILE` is set (default `$HOME/scratch/domesti-bot/domesti-bot.log`, under a per-user `$HOME/scratch/` tree for easy discovery), a `RotatingFileHandler` writes 10 MB files with 5 backups. `--no-log-file` disables file output entirely.
- **Dual logging**: pass `--console` to keep the file destination *and* mirror to stdout — useful during development.
- **Levels** are controlled by `--log-level {trace,debug,info,warning,error,critical}` (default `info`). The flag sets `DOMESTI_LOG_LEVEL`, which is applied to the root logger, the `app.*` namespace, and all uvicorn loggers (`uvicorn`, `uvicorn.error`, `uvicorn.access`).

**Launcher flags** (`scripts/domesti-bot-server`):

| Flag | Env var | Notes |
| --- | --- | --- |
| `--log-level LEVEL` | `DOMESTI_LOG_LEVEL` | Default `info`. Accepts `trace`. |
| `--log-file PATH` | `LOG_FILE` | Default `$HOME/scratch/domesti-bot/domesti-bot.log`. |
| `--no-log-file` | (unsets `LOG_FILE`) | Console-only mode. |
| `--console` | `DOMESTI_LOG_CONSOLE=1` | Force-enable console even when a file is in use. |
| `--log-utc` | `LOG_UTC=1` | Print UTC instead of local time. |

Everything else is forwarded to `python -m config.serve` (after `--`, or simply intermixed — unknown flags pass through).

---

## Outgoing email

Every message domesti-bot sends (rule notifications, vacation latch / anomaly, SMTP / Settings / Automations test probes, and future senders) MUST follow these standards. Keep `.cursor/rules/email-provenance.mdc` aligned with this section.

### Provenance

End the body (plain text and HTML) with a footer identifying subsystem and trigger:

```text
Sent by: domesti-bot · <subsystem> (<trigger>)
```

Examples:

- `Sent by: domesti-bot · Vacation mode (automatic)`
- `Sent by: domesti-bot · Automations → Vacation (test email)`
- `Sent by: domesti-bot · Settings → Mail (test email)`
- `Sent by: domesti-bot · Rule <rule-id> (automation)`

Prefer :func:`app.outbound_email.provenance_footer` (and related helpers in :mod:`app.outbound_email`) so footers stay consistent. The SMTP `From:` address is **not** sufficient provenance.

### From display name

Send every message as `"Domesti Bot (<host>)" <from_address>` unless the operator saved a different display name. Keep `from_address` as a bare envelope address. The display name is a separate SMTP setting (`from_display_name`); when it is unset, default it to `Domesti Bot (<host>)` using the short hostname. A relay may rewrite the mailbox address to its own identity and still keep the display name, which is why the inbox line needs that name. Format the header with :func:`app.outbound_email.format_from_header` via :func:`app.outbound_email.build_outbound_message`, and pass the bare `from_address` as the SMTP envelope sender.

### Instance URL and deep links

When a stable public base URL is known (`DOMESTI_PUBLIC_BASE_URL`, My Tracks pair `domesti_public_base_url`, or the live UI origin for Settings tests), include:

- the **instance top-level dashboard URL**, and
- a direct Automations UI deep link when the mail concerns something editable there (e.g. `#/automations/status/<rule-id>`, `#/automations/vacation`, `#/automations/mail`).

Omit links only when no stable URL can be resolved; do not invent broken hash routes.

### Human-friendly copy and concrete facts

Prefer plain language over internal jargon. Do not ship bodies that only say things like “configured hysteresis window” without explaining what happened in operator terms (e.g. “waited 30 minutes”, “vacation mode is now on”).

When the mail is about a decision involving people, place, distance, or time, include the values the operator needs to verify the decision (users / display names when available, home label + lat/lon, distance **thresholds** in human units, wait / dwell in minutes or hours).

When the decision depends on how far a user is from **home** or a **geofence**, also report the **observed** distance(s) (and which home point / geofence) when those GPS readings are available — not only the configured threshold.

### Timestamps

Every timestamp a person reads (emails, notifications, human-facing log lines, scripts' operator output, the web UI's visible text) is local time with its zone abbreviation followed by the same instant in UTC in parentheses; server-side text uses the home timezone from `settings_location`, and the web UI uses the viewer's browser timezone, for example `2026-11-25 22:58:45 EST (2026-11-26 03:58:45 UTC)`. Never emit a bare UTC or bare local stamp for a non-UTC zone in text a person reads; the instant is shown once, as UTC, only when the home zone is itself UTC or when the home timezone cannot be read (the formatter's fallback), and that is intended. Use `app.time_display.format_local_with_utc` in Python and `formatLocalTimestamp` in `web/src/format-timestamp.ts`; do not hand-format with `strftime(... UTC)` or `toISOString()`. Machine interfaces (API JSON, SQLite, webhooks, `…_at` fields) stay ISO-8601 UTC with a `Z` suffix, and the UI converts them for display. The log-line prefix described under Logging is a separate, unchanged format: system-local time by default, with `LOG_UTC=1` as an explicit operator opt-in for bare UTC there only.

### Astronomical events

When copy mentions sunrise or sunset with an offset, state the event time, the offset in words and the resulting clock time (for example "opens at 6:07 PM (25 minutes before sunset), sunset today is at 6:32 PM"). Use the helpers in :mod:`app.astronomical_phrasing` so emails, `[rules] fired` log lines and condition status text stay identical.

### Test vs real

Settings / Automations / Mail **test** sends must:

- mark the subject (e.g. `[test]`)
- state clearly in the body that this is a test
- state when live state was **not** changed

### Closed sets and example addresses

When code branches on why mail was sent (latch vs settings test vs rule fire, …), use a `StrEnum` (see closed-set enum guidance above), not bare string literals.

Tracked examples and fixtures use `@example.com` only (see example-email-addresses guidance). Real recipients stay in gitignored operator config.

### Current senders

Domain modules own subject + body facts. MIME assembly, SMTP param loading (for notification sends), delivery, and operator SMTP-failure alerts go through :mod:`app.outbound_email` (:func:`build_outbound_message`, :func:`load_outbound_smtp_params`, :func:`deliver_outbound_email`, :func:`record_outbound_smtp_failure` / :func:`clear_outbound_smtp_failure`). Transport (SSL/STARTTLS) stays in :mod:`app.smtp_service`.

| Sender | Module |
| --- | --- |
| SMTP Settings test | `app/outbound_email.py` (`send_test_email`) |
| Vacation transition / Automations test | `app/vacation_mode.py` |
| Vacation anomaly (live + test) | `app/vacation_mode.py` |
| Rule fire notification | `app/rule_actions.py` → `app/rule_notification.py` |
| Stale rule device display_name digest (once/day) | `app/stale_device_display_name_email.py` |

New senders must comply from day one and ship hermetic tests for provenance (and test markers when applicable).

---

## Security

- **No secret exposure in agent channels:** `.cursor/rules/no-secret-exposure.mdc` (`alwaysApply`). Never print or paste secrets into tool/shell/transcript logs, PR/issue text, review replies, or commits. Complements CI `Secret Scan` (prevention vs detection). Org template sync: [repository-helpers#566](https://github.com/the-hcma/repository-helpers/issues/566).
- **Remote timeouts and bounded retries:** `.cursor/rules/remote-timeouts-retries.mdc` (`alwaysApply`). Every network call (My Tracks `httpx`, Vizio SmartCast `aiohttp`, Tailwind HTTP, Sonos UPnP, python-kasa, pychromecast, outbound SMTP, `gh`/`curl`) sets an explicit timeout — reuse the module constant (`_REQUEST_TIMEOUT_S`, `_DEFAULT_REQUEST_TIMEOUT` / `_POLL_REQUEST_TIMEOUT`) — and any retry is bounded (cap or budget, backoff, `Retry-After`), transient-only, and never re-sends a non-idempotent write. Org template sync: [repository-helpers#570](https://github.com/the-hcma/repository-helpers/issues/570).
- **Never log, store, or transmit credentials** (`KASA_PASSWORD`, `TAILWIND_TOKEN`, `DOMESTI_API_KEY`, `domesti_secrets_key`) in plain text. Read them from the environment or from mode-`600` files; do not echo them to stdout or commit `.env` / `domesti-bot.config.json` (the latter is gitignored; ship only `domesti-bot.config.json.example`).
- **Wildcard HTTP (`0.0.0.0`)** is only appropriate on a trusted home LAN or behind proper auth/TLS. The `etc/systemd` user unit intentionally listens on all interfaces at port 8003 (no colocated nginx)—set `DOMESTI_API_KEY` (or front the service) before exposing that pattern anywhere less trusted.
- **Validate user-controlled paths** (REPL filenames, future upload endpoints) with `pathlib.Path.resolve()` before any filesystem operation; reject paths that escape the working directory.
- **No `eval`, `exec`, or `subprocess.run(..., shell=True)`** with user-controlled strings.
- **Passwords / tokens never appear in shell command arguments** — they end up in `~/.bash_history` and in `ps aux`. Pass them via stdin, environment variables loaded from root-readable files, or systemd `EnvironmentFile=`.
- **Persisting `TAILWIND_TOKEN` (and similar) for a systemd service** — pick one:
  - **`EnvironmentFile=`** on the unit (or a **drop-in** via `systemctl edit`): path to a mode-`600` file owned by root or the service user, one `KEY=value` per line. Keeps secrets out of `ExecStart=` and the main unit file; rotate by replacing the file and restarting.
  - **User units**: `~/.config/environment.d/*.conf` exports variables for `systemctl --user` sessions after `daemon-reload` / re-login (see systemd.environment-generator(7)); still keep the file private to that user.
  - **`LoadCredential=` / credential pick-up** (systemd 247+): store the token in a root-only file and pass it via the credentials protocol if the process is taught to read `$CREDENTIALS_DIRECTORY` — the stock launcher today reads **environment only**, so this path needs small launcher glue before it is turnkey.
  - **Avoid** plain `Environment=TAILWIND_TOKEN=…` in a shared or world-readable unit: it is easy to leak via `systemctl cat` copies and process listings.

---

## Repository

- Remote: `https://github.com/the-hcma/domesti-bot.git` (private).
- Do not make the repository public without explicit user approval.
- Never commit secrets, credentials, or API keys — use environment variables / `EnvironmentFile=` for systemd.

---

## Commits, Stacking & Pull Requests

> See **`docs/STACKING.md`** for gh-stack stacked PRs and GitHub’s native merge queue. Stacking backend is `.github/stacking-tool` (`gh-stack`). Prefer repository-helpers `scripts/dev/submit-stack` / `scripts/dev/ship-and-review`.

- This project uses **`gh stack`** for branch stacking. All work happens in stacked branches.
- **Never commit or push directly to `main`.** `main` is updated only via merged PRs. Enforcement layers, in order of strength:
  - **Client-side pre-push hook** (`scripts/hooks/pre-push`, wired by running `./scripts/install-hooks` once per clone). Aborts any `git push` whose remote ref is `refs/heads/main` with a tutorial message pointing at `gh stack` / `gh pr create`. Bypass for the rare mirror/rescue case: `git push --no-verify origin main`.
  - **Cursor rule** (`.cursor/rules/pr-workflow.mdc`, `alwaysApply: true`) tells the agent to refuse any "commit to main" intent and to open a PR instead. Applies to every agent session.
  - **Server-side** ruleset **`protect-main`** with GitHub **`merge_queue`** (squash) plus classic branch protection (see `docs/STACKING.md`).
- **Worktree-per-stack.** Every new stack/PR is created in its own Git worktree via `~/work/ai/repository-helpers/scripts/dev/start-development` so concurrent stacks stay isolated.
- **Branch / commit creation**: `gh stack init <stack>/<topic>` (first layer) or `gh stack add <stack>/<topic>` (dependent layer), then `git add` + `git commit` with a Conventional Commit message. Always pass branch names to `init`/`add` (non-interactive).
- **Amending an existing PR** (corrections, review fixes, fixups): commit on the same branch (`git commit --amend` only when hooks allow and the commit is unpushed / you intend a force-with-lease via stack push), or add fixup commits and fold before submit. Prefer `git commit` + `gh stack submit` to update the open PR.
- **Submitting**: prefer `~/work/ai/repository-helpers/scripts/dev/submit-stack` (local gates + `gh stack submit --auto --open --remote origin`). Bare: `gh stack submit --auto --open --remote origin`.
- **Filling in PR description** after submit when needed (route `gh` through the throttled wrapper — see `.cursor/rules/github-api-throttle.mdc`):
  ```shell
  ~/work/ai/repository-helpers/scripts/gh-api pr edit <pr> --body "..."
  ```
- **Sync / rebase**: `gh stack sync` / `gh stack rebase` after upstream PRs land (or `start-development --refresh`).
- **View stack health**: `gh stack view --json` (never interactive `gh stack view` without `--json`).
- **Commit messages** follow Conventional Commits: `feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`, `perf:`.
- **GPG-signed commits.** `commit.gpgsign = true` in git config; signing key uploaded to GitHub so commits show as "Verified".
- **No AI attribution.** Do not add `Co-Authored-By: Claude`, `Generated-By:`, or similar to commit messages or PR descriptions.

### Pull request workflow

1. **Pre-PR quality gates** — all must pass locally before submit (these mirror the CI jobs in `.github/workflows/ci.yml`). Use `uv sync --group dev` first:
   ```
   uv sync --group dev
   uv run pyright                                    # type errors over app/, config/, scripts/, tests/
   uv run ruff check app config tests scripts        # lint (E/F/I)
   uv run ruff format --check app config tests scripts
   uv run pytest -m "not integration and not browser" -n auto   # hermetic (CI parallel job)
   uv run playwright install chromium                # once per machine; Linux may need --with-deps
   uv run pytest -m "browser"                        # layout probes (CI browser job)
   shellcheck $(git ls-files scripts | grep -Ev '\.(py|md|txt|yml|yaml|json|toml)$')
   uv run --with pip-audit pip-audit                 # CVE check on runtime deps (daily in CI)
   ```
2. **Submit**: `~/work/ai/repository-helpers/scripts/dev/submit-stack` (or `gh stack submit --auto --open --remote origin`).
3. **Verify stack on GitHub**:
   ```
   gh pr view <pr> --json number,title,baseRefName,mergeable,mergeStateStatus,files
   ```
   `mergeable` must be `MERGEABLE`; `mergeStateStatus` must be `CLEAN` or `BLOCKED` (never `DIRTY` / `CONFLICTING`).
4. **Verify title and description** against the actual diff — titles written before a rebase go stale fast. Update via `~/work/ai/repository-helpers/scripts/gh-api pr edit …` (throttled wrapper — see `.cursor/rules/github-api-throttle.mdc`).
5. **Wait for CI** to pass. Do not ask the user to test before CI is green. Prefer `~/work/ai/repository-helpers/scripts/dev/post-pr-submission-checks --pr <pr>`.
6. **User testing & approval** — explicit user approval is required before merge.
7. **Merge**: Merge only after the user explicitly confirms, and only with `${REPOSITORY_HELPERS_DIR:-$HOME/work/ai/repository-helpers}/scripts/dev/merge-stack --pr <n>` from the PR's worktree: it picks the right command for the repository's merge setup (`gh stack merge` for a stacked PR, the merge queue or auto-merge otherwise) and confirms the enqueue. For a PR in a gh stack, pass the top PR's number and run it from that stack's worktree: it refuses a lower layer, and it lands the top PR and every open PR below it, so name those PRs and get confirmation for the whole stack first. Do not call `gh pr merge` or `gh stack merge` by hand, do not add the `merge-it` label, and do not pipe the command through `tail` or `head`: read its exit status and output. See `docs/STACKING.md`.

### Single Responsibility per PR

- Each PR addresses **one concern** (one feature, one bug fix, one refactor). Do not mix unrelated changes.
- The PR title and description must accurately describe that single concern. If the work has grown to multiple concerns, split into separate stacked PRs.
- PR descriptions follow the **Summary + Test plan** format at minimum.

---

## Server Management (development)

- **User installs** (typical dev / home server): `~/work/ai/repository-helpers/scripts/setup-service` reads `etc/systemd/domesti-bot.service`, substitutes `@@REPO_DIR@@`, installs `~/.config/systemd/user/domesti-bot.service`, and runs `scripts/on-deploy` before (re)start — same pattern as fpdf's `etc/systemd/fpdf.service`.
- **System installs** (multi-user.target, dedicated service account): use `production/systemd/domesti-bot-server.service.template` with `@@REPO_ROOT@@` / `@@SERVICE_USER@@` and install under `/etc/systemd/system/` yourself; that path is **not** consumed by `setup-service`.
- **User unit listen** is **`0.0.0.0:8003`** via `--listen-all --listen-port 8003` in `ExecStart` (fpdf-style LAN reachability). After start, **`ExecStartPost`** runs `curl` against `http://127.0.0.1:8003/health` (the public `GET /health` route) with 20 retries one second apart (so a start that takes up to about 20 seconds is not reported as failed and restarted; domesti-bot#911, and the system template uses the same window) so systemd only reports *active* once HTTP answers—even though the bind address is all interfaces, loopback to the same port still works. If you change the port in the unit, update both `ExecStart` and `ExecStartPost` so they stay in sync. The **system** template in `production/systemd/` still documents `127.0.0.1:8003` for nginx-colocated installs.
- **Unit hardening (domesti-bot#879, #909).** The user unit sets `NoNewPrivileges=true`, `PrivateTmp=true`, `ProtectSystem=full` (read-only `/usr`, `/boot` and `/etc`), `RestrictAddressFamilies=AF_INET AF_INET6 AF_NETLINK AF_UNIX` (HTTP, mDNS, SSDP and UDP discovery, the C library's interface listing, local IPC; raw packet sockets are not used) and `SystemCallArchitectures=native`. `NoNewPrivileges` is enforced everywhere. `RestrictAddressFamilies` is enforced on x86-64 and aarch64 but ignored on 32-bit x86, s390, s390x, mips and ppc ABIs, and it does not cover 32-bit calls on a host that also runs 32-bit x86 code (this host does), so it is paired with `SystemCallArchitectures=native`. `PrivateTmp` and `ProtectSystem` need a mount namespace, which a user manager builds inside an unprivileged user namespace: where that is not allowed (`kernel.apparmor_restrict_unprivileged_userns=1`, the default on recent Ubuntu) systemd starts the unit without them and without an error, so `systemctl --user show` reports them as set while they do nothing (observed on Ubuntu 24.04 with systemd 255, the production host); they take effect only on hosts that allow it. To see what a unit really gets, run `readlink /proc/self/ns/mnt` inside a transient unit (`systemd-run --user --wait --pipe -p PrivateTmp=true readlink /proc/self/ns/mnt`) and compare it with the same command in your shell: the same value means no mount namespace. `ProtectHome` and `ProtectSystem=strict` stay off because the service writes its log, discovery cache and rules under the home directory and its checkout, and `SystemCallFilter=` stays off because it can break a service at runtime. Before adding a directive, run the real server under it in an isolated transient unit (set `directive` to the property under test and `cache` to a temporary file, then run `systemd-run --user --wait --pipe --working-directory="$PWD" -p "$directive" "$PWD/scripts/domesti-bot-server" --no-browser --no-log-file --console --discovery-cache "$cache"`, repeating `-p` for each directive) and confirm Sonos, EP1 and Kasa still discover. If a host does enforce the mount namespace but the unit fails with `status=226/NAMESPACE`, set `PrivateTmp=false` and `ProtectSystem=no` in a `[Service]` drop-in (`systemctl --user edit domesti-bot`), which survives a `setup-service` reinstall, instead of editing the shipped unit. `tests/python/test_systemd_unit_hardening.py` pins the directives and the ones that must stay off.
- **During development / testing**: do not start the production server manually. The session-init script (`start-development --refresh`) ensures the background service is running.
- Manual runs for debugging: `./scripts/domesti-bot-server` (forwards all flags to `python -m config.serve`).
- **Do not curl/HTTP against the running production port (8003) during automated testing.** Tests must exercise the ASGI app directly via `httpx.AsyncClient(app=app)` so they cannot collide with the live server.

### Blank browser / empty `#app` on a real host

Typical causes (check in order):

1. **Wrong URL or bind address** — If the unit still used loopback-only (`127.0.0.1`) and you open `http://<this-host's-LAN-IP>:8003/` from another machine, the connection never reaches the process. The `etc/systemd` unit uses `--listen-all` so `0.0.0.0:8003` accepts LAN clients; confirm with `ss -ltnp | grep 8003` (or `lsof -iTCP:8003 -sTCP:LISTEN`). Firewall rules must allow TCP **8003** on the interfaces you use.
2. **Missing web bundle** — `GET /` returns HTML immediately, but the tile UI lives in `app/api/static/dist/main.js` (gitignored). If that file was never built, the browser shows an empty shell until the static boot hint (or nothing, on older HTML). Run `setup-service` so `scripts/on-deploy` runs `pnpm run build` in `web/`, or build manually once: `cd web && pnpm install --frozen-lockfile && pnpm run build`. Confirm `GET /static/dist/main.js` returns **200** (not **404**).
3. **`on-deploy` exit 1 (no restart)** — The hook exits **1** only when `HEAD`, the deploy-input fingerprint, `.venv`, `web/node_modules`, `app/api/static/dist/main.js`, and the installed systemd unit's checkout path all match the last successful deploy for this worktree. It rebuilds automatically when the bundle is missing, the Python venv or pnpm tree is out of sync, deploy inputs changed (content hash), the cache is legacy or shared across checkouts, or the unit still points at a different checkout (run `setup-service` from the tree you want).
4. **API key** — With `DOMESTI_API_KEY` set, unauthenticated browser calls to protected JSON routes return **401**; the shell still loads if the bundle exists. Open `GET /health` (no key) to verify HTTP, then configure the key in the client or relax auth for debugging only.

### Discovery Cache (cache-first startup)

Device discovery is **cache-first**: the LAN probe runs only when the SQLite discovery cache (`$HOME/.cache/rule-engine/device_discovery.sqlite` by default; override with `--discovery-cache`) is empty for that backend or the cached state fails to reconnect. Pass `--force-discovery` to bypass the cache for all backends.

The cache schema lives in `app/device_discovery_store.py` (facade) and `app/db/` (SQLAlchemy ORM + `bootstrap_schema`). One SQLite file, one table per backend. All schema changes are **additive only** via `CREATE TABLE IF NOT EXISTS` — existing on-disk caches from pre-SQLAlchemy releases keep working; legacy `ALTER TABLE` steps still run for older Cast rows missing `uuid` / `friendly_name` / `mac`. The `app_secrets` table is new (encrypted Tailwind token and future secrets).

**MAC-primary device identity.** The normalized **MAC address** is the required primary `device_id` / `ui_preferences.canonical_key` / `device_display_names.canonical_key` / `UIDeviceOut.id` (and `UIDeviceOut.mac_address`). Externally visible tiles use the human-friendly display name (`preferred_label`). Secondary ids (Kasa host, Sonos `RINCON_*`, Cast UUID, Tailwind door id) remain for transport and fallback lookup only. Shared helpers live in `app/device_mac.py` (`normalize_mac`, ARP lookup, Sonos RINCON parse). Discovery must obtain a MAC (vendor API and/or ARP) before admitting a device — MAC-less endpoints are skipped. The same MAC at a new IP updates the cached host in place and migrates prefs via `migrate_canonical_key_to_mac` (no duplicate tiles).

**ARP as liveness.** For Cast and Vizio, explicit `refresh-discovery` / `rediscover()` drops a cached MAC only when the family protocol **and** the local ARP/neighbor table both miss it. **Sonos never drops a cached speaker** (domesti-bot#876): on every sweep (cache-first startup that falls back to SSDP, `rediscover()`, forced discovery) a cached speaker that SSDP missed stays as an unresponsive tile (at its ARP address when ARP sees it, else at its cached address) and keeps its `sonos_known_zones` row, which is keyed by speaker id so there is no address collision to worry about; a replaced speaker (its cached id answers nowhere) is kept the same way until the operator forgets it. **EP1 never drops a cached sensor** (domesti-bot#903): on every sweep (cache-first startup, `refresh-discovery`, `rediscover()`, `--force-discovery`) a cached sensor that neither the native API nor ARP reaches stays as an unresponsive tile (at its ARP address when ARP sees it, else at its cached address), raises the usual `disappeared` notice and keeps its `ep1_known_devices` row, so it is listed again as soon as recovery reaches it; the table is keyed by host, so a sensor falls back to its cached address when its ARP address belongs to a sensor that answered, and is dropped with a WARNING only when both addresses do; the cache is read before the sweep connects to anything, so a sensor that moved away from an address now answering as another sensor is still found. **Kasa never drops a cached MAC** (domesti-bot#867): a plug that answers neither the protocol nor ARP (it lost power or Wi-Fi) stays as an unresponsive tile and keeps its `kasa_discovered_devices` row at its cached address, so it is listed again as soon as it answers. The one exception is a plug whose cached address now belongs to another device: the table is keyed by host and cannot hold both, so a WARNING names the plug and it is dropped. A MAC still visible on the LAN is kept; `UIDeviceOut.unresponsive` is true and the tile/CLI copy is :data:`app.device_display.DEVICE_UNRESPONSIVE_ON_LAN` (`"On the network, but might be unresponsive"`). Cache-first startup still reconnects from SQLite without requiring ARP.

**Human-visible device labels.** Operator-facing copy uses `preferred_label (mac)` via :func:`app.device_display.format_device_display` (and the TypeScript mirror `formatDeviceDisplay` / `resolveDeviceLabel` in `web/src/rule-summary.ts`). Surfaces include emails, UI copy, rule condition status `detail`, operator-facing log prose (`detail=` / action outcomes), validation/warning messages, and Automations summaries. Resolve the name argument as: live `preferred_label` (`lookup_preferred_label` in `app.rule_actions`) when device managers / `device_state` are available; else optional rule/JSON snapshot `display_name` on device refs; else bare `device_id`. Store, wire, and compare as raw MAC `device_id` only — never put formatted strings into ids, keys, or equality checks. The one exception is the visitor-mode selection, stored and sent as a family-qualified key `family:device_id` (`app/visitor_device_keys.py`, the same qualifier Tailwind doors carry), because a bare id is unique only within its family; its checklist row still carries the raw MAC for display. Structured log keys may keep raw `device_id=…`; human `detail=` / message prose must call `format_device_display`. Optional snapshot `display_name` is non-authoritative; stale vs live preferred labels are a Warning (`stale_device_display_name`), not Broken. Keep `.cursor/rules/device-display-name-mac.mdc` aligned with this section.

Per-backend behavior:

| Backend | Cache table | Cache hit ⇒ | Primary UI id |
| --- | --- | --- | --- |
| **Kasa** | `kasa_discovered_devices` (host, alias, config_json, **mac**) | Reconnect each cached host with the saved `DeviceConfig`. Falls back to full UDP discovery if **any** host fails to reconnect. | MAC address (sysinfo or ARP); skip if unknown |
| **Cast (AndroidTV)** | `androidtv_discovered_hosts` (host, port, friendly_name, **uuid**, **model_name**, **mac**) | **No-mDNS fast path** when every row has a non-empty `uuid`: build a host tuple per row and call `pychromecast.get_chromecast_from_host` directly, in parallel, with a short timeout (`_CACHE_FAST_CONNECT_TIMEOUT_S = 2 s`). A dead cached device is dropped with a warning — **no fallback to mDNS** (use `--force-discovery` for that). If any cached row pre-dates the uuid migration (uuid IS NULL), the manager falls back to a targeted/full mDNS browse that rewrites the cache with the new metadata so the *next* startup gets the fast path. | MAC address (ARP); skip if unknown |
| **Sonos** | `sonos_known_zones` (uuid, host, zone_name, **mac**) | Construct `soco.SoCo(host)` per row and verify `.uid` matches the cached UUID. Mismatch / unreachable host on **any** row falls back to UDP SSDP discovery, then rewrites the cache (a speaker the sweep missed is kept as an unresponsive tile and keeps its row). | MAC from `RINCON_<12hex>…` or ARP; skip if unknown |
| **EP1** | `ep1_known_devices` (host, port, **mac**, friendly_name) | Reconnect each cached host over the ESPHome native API (port **6053**). Homey / pre-adoption firmware is **plaintext** (optional Noise PSK). Empty cache / `--force-discovery` with no `--ep1-host`: browse `_esphomelib._tcp` for Everything Presence One (`discover_ep1_hosts`). When another program holds UDP 5353, the search runs in unicast mode from an ephemeral port. | Normalized MAC from `device_info`; skip if unknown |
| **Vizio** | `vizio_known_tvs` (**mac** already primary) | Reconnect by host; MAC relocates via ARP when DHCP moves the TV. | Normalized MAC address |
| **Tailwind** | `tailwind_last_host` (singleton host + **hub mac**) | Try the cached host first; on failure, run mDNS discovery and update the cache. | `{hub_mac}:{door_id}` (hub MAC required) |

All managers expose a stable MAC-rooted identifier as above. Display-name overrides live in `device_display_names`, keyed by `(backend, canonical_key)`.

**`last_discovery_source` reporting**. Each LAN-discovering manager (`KasaDeviceManager`, `SonosDeviceManager`, `AndroidTvDeviceManager`, `Ep1DeviceManager`) MUST set `self._last_discovery_source` to `"cache"` or `"discovery"` at the end of `fetch()` and expose it via a `last_discovery_source: str | None` property. The semantics are precise — they directly drive the per-backend "ready" line that the user reads to decide if a slow start is suspicious:

- `"cache"` — **no broadcast / multicast / SSDP / mDNS traffic** during this fetch. The manager reconnected to every cached endpoint directly (e.g. `SoCo(host).uid` for Sonos, `Discover` with a saved `DeviceConfig` for Kasa, `pychromecast.get_chromecast_from_host` for Cast). A dead cached device is dropped with a warning; we do not fall back to LAN discovery (use `--force-discovery` for that).
- `"discovery"` — **any LAN sweep ran**, including targeted-mDNS modes that pre-filter by cached hosts. From the user's perspective, "discovery" means traffic hit the network and the wall-clock includes a multicast probe.

The CLI bootstrap renderer (`_print_family_parallel_line` in `app/domesti_bot_cli.py`) reads this signal — together with the device count — and annotates each backend's "ready" line, e.g.:

```
Discovering devices (parallel)…
  Google Cast: ready (cache, 5 devices)
  Everything Presence One: ready (LAN discovery, 1 sensors)
  GoTailwind: skipped — no token — set TAILWIND_TOKEN or --tailwind-token
  Kasa: ready (LAN discovery, 9 switches)
  Sonos: ready (cache, 3 speakers)
```

This is the canonical user-facing answer to "is this a fresh sweep or a cache hit?" — keep it accurate per-backend. Tailwind has no LAN broadcast (it uses an HTTP API), so its bundle leaves `source` as `None` and the renderer simply omits the source annotation (`GoTailwind: ready (2 doors)`). EP1 uses ESPHome mDNS (`_esphomelib._tcp`) when not cache-hitting — that counts as `"discovery"`. The renderer is also tolerant of older bundles missing `source`/`count` fields and falls back to bare `ready`; tests in `tests/python/test_domesti_bot_cli.py` lock both shapes.

When adding a new backend, follow the same pattern: a dedicated table, a `load_<backend>()` and `save_<backend>()` pair in `device_discovery_store.py`, a `discovery_cache_path` + `force_discovery` pair on the manager constructor, a cache-first branch at the top of `fetch()`, **and** a `last_discovery_source` signal set in both branches of `fetch()` so the bootstrap line is accurate.

### Deploy hook (`scripts/on-deploy`)

`setup-service` from `repository-helpers` calls `scripts/on-deploy` before starting or restarting the systemd unit. Implement the exit-code contract documented below so the shared installer can drive restarts without per-repo customization.

**Exit-code contract** (the hook MUST NOT restart the unit itself — that responsibility belongs to `setup-service`):

| Exit | Meaning | `setup-service` action |
| --- | --- | --- |
| `0`  | Steps executed; service must be restarted to pick up changes. | Restart the unit. |
| `1`  | Nothing changed since the last successful deploy. | Skip the restart. |
| `≥2` | Unexpected failure. | Abort the deploy. |

**What the hook does** (in order):

1. `set -euo pipefail` and a `trap … ERR` that prints the failing line + command + exit code so failures are diagnosable.
2. Add `$HOME/.local/bin` to `PATH` so `uv` is discoverable from `setup-service`'s non-login shell.
3. Verify `uv` is on `PATH`; exit `2` if missing.
4. Ensure `.venv/` exists with a usable interpreter — recreate it via `uv sync` if missing or stale (handles brand-new worktrees).
5. Reset a stuck `domesti-bot.service` failed state for the **user** manager (`systemctl --user`) when not root; when root, reset the system manager (best-effort; ignored if the unit isn't installed yet).
6. Skip when `HEAD`, a hash of deploy inputs (`pyproject.toml`, `uv.lock`, `app/`, `config/`, `web/`, `app/api/static/icons/`, `index.html`, `sw.js`, …), `.venv`, `app/api/static/dist/main.js`, and the user unit's `ExecStart` checkout path all match the **per-repo** state file (`$HOME/scratch/domesti-bot/on-deploy-sha-<hash>`, derived from the checkout path so linked worktrees do not share one cache; override with `ON_DEPLOY_SHA_FILE`). Rebuild when the bundle or venv is missing/out of sync, the input hash changed, the cache is legacy or shared (`on-deploy-sha` without a path suffix), or systemd still serves another checkout. Skip → exit `1`.
7. `uv sync --frozen` — refuse to mutate `uv.lock` on a deploy box; build either matches the committed pin or fails loudly.
8. `pnpm install` + `pnpm run build` in `web/` when present.
9. Smoke-import `config.serve` so a broken dep or syntax error fails the hook BEFORE `setup-service` restarts the unit.
10. Record deploy state (`commit` + `inputs` hash), exit `0`.

**Manual runs**: `./scripts/on-deploy` (idempotent; auto-detects when a rebuild/restart is needed). `--help` prints the header docblock.

---

## Data Safety

- **Never delete, modify, or purge user data without explicit user approval.** This includes the SQLite discovery cache (`device_discovery_store`), Kasa credentials in keystores, and any rule-engine persisted state.
- **Always ask before** running destructive operations (cache wipes, schema migrations that drop columns, etc.).
- If a fix requires deletion, present the impact first ("This will drop 14 cached AndroidTV hosts. Proceed?").

---

## CI Checks (all must pass)

CI lives in `.github/workflows/`:

- **`ci.yml`** — runs on every PR and on `merge_group` (GitHub merge queue; skips already-merged PRs). `Signed commits` verifies every pull-request commit and does not depend on `Guard`. Jobs after `Guard` run **in parallel**:
  - `Signed commits` — `the-hcma/repository-helpers/actions/check-signed-commits` fails the pull request when any commit is unsigned
  - `Python lint & format checks` — one `uv sync --group dev`, then ruff check/format + pyright (via `.github/ci/python-static`)
  - `Pytest (hermetic)` — `uv sync --group dev`, then `uv run pytest -m "not integration and not browser" -n auto --durations=20` (**pytest-xdist**; job `timeout-minutes: 15`; per-test `pytest-timeout` 60s). `.github/ci/pytest-hermetic` reruns the crashed tests once, by node id, when every failure in the log is an xdist worker crash (`crashed while running '<id>'`, issue #936), so a runner-level flake does not discard the run; any ordinary failure or error, or a crash with no readable node id, fails the job without a rerun, a crashed test that fails again keeps the job red, a test killed by the `pytest-timeout` thread method looks the same as a crash in the controller log and is retried once too (the warning annotation names every retried test), and the rerun shares the job's 15-minute budget (`tests/python/test_ci_pytest_hermetic.py` covers each case)
  - `Pytest (browser layout)` — `uv sync --group dev`, `playwright install --with-deps chromium`, then `uv run pytest -m "browser and not integration"` (single process; parallel to hermetic job; job `timeout-minutes: 15`)
  - `Shellcheck` — every no-extension script under `scripts/`
  - `Web (typecheck + build)` — `pnpm install --frozen-lockfile`, `pnpm run typecheck`, `pnpm run build`, asserts `app/api/static/dist/main.js` exists
  - `Workflow Lint (actionlint)` — validates the YAML in `.github/workflows/`
  - `Secret Scan` — `gitleaks` on the PR diff (full repo on schedule)
- **`cve-check.yml`** — `pip-audit --strict` daily at 08:00 UTC against the synced uv environment.
- **`cleanup-branch-on-merge.yml`** — deletes the head branch when a PR is merged.
- **`cleanup-merged-branches.yml`** — daily sweep for stragglers (merged or closed >30 days).

Dependabot itself is configured in **`.github/dependabot.yml`**: weekly Monday sweeps across `pip` (root `pyproject.toml`), `npm` (`/web`), and `github-actions` (`/`), all labeled `dependencies`. Dependabot only opens the PRs: dep-updater usually lands the equivalent bump first, which does not merge the Dependabot PR. `merged-pr-closer.yml` closes a Dependabot PR only when GitHub reports it merged or its head is strictly behind `main`; a diverged Dependabot PR stays open for the owner to merge or close. Patch + minor bumps are grouped into a handful of named buckets (`fastapi-stack`, `pytest-stack`, `typescript`, `esbuild`) to keep the PR count down; major bumps continue to land as individual PRs for review. Version-update PRs use a **10-day cooldown** (`cooldown: default-days: 10`); **security updates are not cooldown-gated**.

### Dependency release age (dep-updater 9 days, Dependabot 10 days)

Aligned with [repository-helpers](https://github.com/the-hcma/repository-helpers) `AGENTS.md` — **dep-updater** lands updates before Dependabot:

| Layer | Mechanism |
|-------|-----------|
| **pnpm** (`web/`) | `minimumReleaseAge: 12960` (9 days) in `web/pnpm-workspace.yaml`. `minimumReleaseAgeExclude: ["*"]` grandfathers the **existing lockfile at cutover** so CI keeps working. |
| **dep-updater** | 9-day gate for npm, Python/PyPI, and GitHub Actions bumps. |
| **Dependabot** | Weekly scan + `cooldown: default-days: 10` on **version-update** PRs (pip, npm, github-actions; one day after dep-updater). Do **not** set `open-pull-requests-limit: 0` — version updates stay enabled as a backup. |
| **CI** | Daily `cve-check.yml` (`pip-audit --strict`) on the uv environment. |

**Dependabot: version bumps vs security**

- **Version updates** — Dependabot checks on the weekly schedule; each proposed bump must pass the **10-day cooldown** (release age). dep-updater usually lands the same bump first (9-day gate); Dependabot version PRs after that are redundant and can be closed.
- **Security updates** — **not** subject to the version-update cooldown. Dependabot may open a security PR as soon as GitHub has an alert and a fix; merge these promptly.
- **dep-updater CVE bypass** — when **npm** or **Python** audit reports CVE IDs with an available fix, dep-updater skips the 9-day gate for that package only (`--security-only` mode is available).

**Day-to-day:** merge dep-updater batch PRs for routine bumps; close duplicate Dependabot version PRs when dep-updater already has the change. Re-run `scripts/grandfather-pnpm-release-age --wildcard` on `web/` only if `pnpm-workspace.yaml` was lost after a major lockfile reset.

**`.github/CODEOWNERS`** maps `*` to `@thehcma` (blanket ownership for now). Adding additional reviewers later is a one-line entry per path glob.

No PR may be merged with a failing CI check.

---

## Pre-Commit Checklist

Before every commit (mirrors the CI gates above; `uv sync --group dev` when deps changed):

- [ ] `uv run pyright` — passes with no new errors
- [ ] `uv run ruff check app config tests scripts` — lint clean (E/F/I)
- [ ] `uv run ruff format --check app config tests scripts` — format clean
- [ ] `uv run pytest -m "not integration and not browser" -n auto` — green (or single-process without `-n auto` when debugging)
- [ ] If `app/api/static/index.html` or browser tests changed: `uv run pytest -m browser` — green (Playwright Chromium installed)
- [ ] `shellcheck` clean on any modified shell scripts
- [ ] `actionlint` clean on any modified workflow files (`uvx actionlint` or the binary)
- [ ] If any `web/` source changed: `cd web && pnpm run check` (typecheck + build) is green
- [ ] If any `app/api/static/icons/compact/*.svg` changed: `./scripts/internal/generate-compact-icon-preview` and attach `$HOME/scratch/domesti-bot/tmp/build/review.html` (or a screenshot) to the PR
- [ ] No trailing whitespace; empty lines have no whitespace
- [ ] Imports sorted; all imports at module level
- [ ] New methods / module-level functions inserted in **lexicographic** position (public block, then private block — see `lexicographic-code-organization.mdc`)
- [ ] No `print()` in library code (use `logging`)
- [ ] No hardcoded credentials or well-known ports in tests
- [ ] Commit message follows Conventional Commits and is GPG-signed

No PR may be submitted with any of the above failing.

## Review workflow

Ship a PR with the repository-helpers tools, never with hand-rolled `gh` calls (`rh="${REPOSITORY_HELPERS_DIR:-$HOME/work/ai/repository-helpers}"`):

1. Before each push batch run `"${rh}/scripts/dev/pre-pr-checks"` from your stack worktree and require exit 0. Submit with `"${rh}/scripts/dev/submit-stack"`.
2. After CI is green run `"${rh}/scripts/wait-for-agent-review" loop --pr <n>`. On exit 3 it prints the exact `reply-thread` / `reply-comment` and `resolve-thread` / `resolve-comment` command for each pending item: fix all of them, run `pre-pr-checks` and push once for the whole round (every push starts a CodeRabbit review and its hourly allowance is small), then reply to each item with that command and resolve it. Never resolve without replying, and reply with those commands, not `gh pr comment` or `gh api graphql`: a top-level PR comment is only linked to its feedback by the `(In reply to <url>)` text `reply-comment` writes, so a hand-rolled reply leaves the loop exiting 3 on the same item. Exit 3 ends the loop, and replying and resolving does not restart it: after you push the fixes, run `loop --pr <n>` again and repeat until it ends with exit 0 on the current head. A round-cap or silent-reviewer completion note only gives the reason it stopped waiting: it never replaces exit 0, so a non-zero exit with such a note is a failure to report, not a completion.
3. Once the loop has completed on the current head, merge only with `"${rh}/scripts/dev/merge-stack" --pr <n>`, and only after the user says to merge. Never run `gh pr merge` or `gh stack merge` by hand: `merge-stack` refuses a PR with any unresolved review thread, answered or not.
4. The canonical playbook is `${rh}/.agents/skills/ship-and-review/SKILL.md`; when this block and the playbook disagree, follow the playbook.
