# Dashboard API & Workboard v2

## Contents

- [Access](#access)
- [Request guard](#request-guard)
- [Static UI routes](#static-ui-routes)
- [Legacy routes (v1)](#legacy-routes-v1)
- [v2 routes](#v2-routes)
- [Live stream (SSE)](#live-stream-sse)
- [Pages](#pages)
- [Preferences file](#preferences-file)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Design system](#design-system)
- [Connector credentials](#connector-credentials)
- [Daemon and DB pinning](#daemon-and-db-pinning)

Atlas ships a **single shared loopback dashboard** ("Atlas Workboard") for all concurrent coding-agent terminals. One daemon serves one static single-page UI (`scripts/dashboard_ui/`) and one JSON API. Source of truth for every fact below: `scripts/atlas_dashboard.py` (HTTP layer, guard, SSE, legacy routes), `scripts/atlas_dash_work.py`, `scripts/atlas_dash_irc.py`, `scripts/atlas_dash_colony.py`, `scripts/atlas_dash_term.py` and `scripts/atlas_dash_insights.py` (v2 `ROUTES` tables), `scripts/dashboard_ui/js/` (client).

The old single-file inline-HTML page (`UI_HTML`) no longer exists. The UI is the static bundle under `scripts/dashboard_ui/`, served from `/` and `/ui/*`. See `docs/architecture/atlas-workboard.md` in the repository for the product overview.

## Access

Default URL (port from `ATLAS_DASHBOARD_PORT`, default `7421`):

```text
http://127.0.0.1:7421/
```

The bare URL answers `401 launch_required`: loopback is not a trust boundary on a shared host, so `GET /` is served only to a caller that already holds the per-daemon secret. Open the **launch URL** instead (`http://127.0.0.1:7421/?launch=<token>`): the daemon trades it for an `HttpOnly; SameSite=Strict` cookie and redirects to `/`, so the secret does not stay in the address bar. `atlas_dashboard.py launch` and `url` print it, and `ensure` returns it as `url`.

- Open it **once**. Every terminal that activates atlas shares the same page.
- `session_boot.py` (SessionStart) runs `atlas_dashboard.py ensure` and injects the bare URL plus the `atlas_dashboard.py launch` command into boot context (the token never enters the model context). It does **not** open a browser.
- Disable auto-start with `export ATLAS_DASHBOARD=off`.

```bash
python3 plugins/atlas/scripts/atlas_dashboard.py ensure   # start if needed, print result JSON (`url` is the launch URL)
python3 plugins/atlas/scripts/atlas_dashboard.py status   # snapshot JSON to stdout
python3 plugins/atlas/scripts/atlas_dashboard.py url      # print the launch URL if the port is open (exit 1 without a token file)
python3 plugins/atlas/scripts/atlas_dashboard.py launch   # print the launch URL for --port N
python3 plugins/atlas/scripts/atlas_dashboard.py stop
python3 plugins/atlas/scripts/atlas_dashboard.py serve [--port N] [--host H] [--foreground] [--allow-remote]
```

`ensure`, `url` and `launch` print the owner token (it is the `?launch=` value of the launch URL), so run them in the owner's terminal and do not paste their output into a chat or a log.

`serve` refuses a non-loopback `--host` unless `--allow-remote` is passed. PID/log: `~/.atlas/dashboard.pid`, `~/.atlas/dashboard.log`. Token file: `~/.atlas/dashboard-<port>.token`, mode 0600 (under `ATLAS_HOME` when set), removed when the daemon exits. If `serve` cannot write it, it exits 1 before listening (fail closed: no daemon serves a token nobody can read).

## Request guard

Every route and every method passes `Handler._guard` first. Order and failure codes:

| # | Check | Applies to | Failure |
|---|---|---|---|
| 1 | `Host` header must be `127.0.0.1:<port>` or `localhost:<port>` | all | `403 bad_host` |
| 2 | `Content-Type` must be `application/json` (charset suffix ignored) | every method except `GET`/`HEAD` | `415 unsupported_media_type` |
| 3 | If an `Origin` header is present it must be `http://127.0.0.1:<port>` or `http://localhost:<port>` | all | `403 bad_origin` |
| 4 | `X-Atlas-Token` must equal the per-daemon secret (constant-time compare) | every mutation (`POST`/`PUT`), `/api/v2/stream`, and the sensitive GETs below | `401 bad_token` |

`GET /` (and `/index.html`, `/dashboard`) has its own gate, after the checks above: it needs the secret as the `?launch=` value, the `atlas_dash` cookie, or the `X-Atlas-Token` header, else `401 launch_required`.

- `/api/health` and `/health` are **Host-checked only** (no token) so hooks and `ensure` probes keep working.
- **Sensitive GETs** that require the token (regex `_SENSITIVE_GET`): `/api/v2/stream`, `/api/v2/irc`, `/api/v2/<segment>/transcript`, and `/api/sessions/<id>/transcript`.
- **Token source:** `DASH_TOKEN = secrets.token_urlsafe(32)`, regenerated every daemon start. The server substitutes it into `index.html` (placeholder `__ATLAS_TOKEN__` in `<meta name="atlas-token" content="...">`; if the placeholder is missing it injects the tag after `<head>`) only for a caller that already holds it, so an anonymous `GET /` no longer yields the token. The browser client sends it as the `X-Atlas-Token` header on every request. `EventSource` cannot set headers, so the browser calls `POST /api/v2/stream/ticket` (with the header) and opens `/api/v2/stream?ticket=<ticket>`. A ticket is single-use and expires after 30 seconds. Non-browser callers do not scrape `GET /`: they read the owner-only token file (`cat ~/.atlas/dashboard-7421.token`) and send it as the `X-Atlas-Token` header, which also opens `GET /`. Example: `T=$(cat ~/.atlas/dashboard-7421.token); curl -s -H "X-Atlas-Token: $T" -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:7421/api/v2/stream/ticket`. `?token=` is rejected on the stream and on the terminal websocket, which takes only a ticket from `POST /api/v2/term/ticket`. The access log redacts `token` and `ticket` query values.
- A `401 bad_token` means the page predates the daemon: reopen the launch URL (`atlas_dashboard.py launch`) to get a fresh cookie and token; a script re-reads the token file.
- `OPTIONS` returns `204` with `Allow: GET, HEAD, POST, PUT` and **no** CORS headers, so cross-origin pages are blocked by the browser.
- Mutating bodies must be a JSON object, at most 4 MiB (`413 body_too_large`), else `400 invalid_json` / `400 bad_length`.
- Error envelope for guard and v2 failures: `{"ok": false, "error": "<code>", "why": "<reason>", "do": "<next step>"}`. v2 success bodies from mutations carry `ok: true` plus `state` (refreshed counts or board) and `next` (human hint).
- Static responses carry `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- Loopback bind only. GET responses never echo secret values, because a page or log can leak them.

## Static UI routes

| Method | Path | Behavior |
|---|---|---|
| GET, HEAD | `/`, `/index.html`, `/dashboard`, `/dashboard/` | `dashboard_ui/index.html` with the token injected, for an owner only (`?launch=`, cookie or header; else `401 launch_required`). `404 ui_missing` if the bundle is absent. |
| GET, HEAD | `/ui/<path>` | Static file under `dashboard_ui/`. Rejects `..`, dotfiles, backslashes, NUL, and symlink escape. MIME from a fixed table (`.html .css .js .mjs .json .svg .png .jpg .jpeg .ico .woff2 .txt .map`). |
| GET | `/assets/mark.svg`, `/assets/logo.svg` | Inline brand mark SVG. |
| GET | `/assets/hero.jpg`, `/assets/hero.png` | Marketplace `img/` hero if present (under 3.5 MB), else generated SVG placeholder. |

## Legacy routes (v1)

These live in `Handler._legacy_get` / `Handler._legacy_post`, are dispatched **after** the v2 table, and keep their original shapes. Query param `project_id` is the numeric `projects.id`. Logic beyond sessions lives in `scripts/atlas_control.py`.

### GET

| Path | Purpose | Response keys |
|---|---|---|
| `/api/health`, `/health` | liveness (no token) | `ok, service, url, pid, db_path, script, version, time` |
| `/api/status[?project_id=]` | full snapshot | `snapshot()` payload |
| `/api/projects` | project list | `ok, projects` |
| `/api/sessions[?project_id=&limit=]` | sessions across agents (default limit 40) | `ok, sessions` |
| `/api/sessions/{id}` | session detail (tools, prompts, dispatches) | `ok, session, ...` ; `404 session_not_found` |
| `/api/connectors` | connector env coverage, no secrets | `ok, connectors, user_config, settings_path` |
| `/api/connectors/export` | `.env` template, secrets blanked | `ok, text, env_path` |
| `/api/behavior` | `ATLAS_*` knobs as `{groups, advanced, paths, hidden, note}` (`advanced` is always `[]`; 66 typed knobs in seven groups, 7 plumbing keys in `hidden`); each knob and `ATLAS_*` var shows value, source (process > store > claude settings > default), reached harnesses, default, `file:line` ref and last-changed | `ok, ...behavior_state()` |
| `/api/ecosystem` | installed plugins, MCP servers, atlas hook wiring, skills/agents/output styles | `ok, ...ecosystem_inventory()` |
| `/api/findings` | doctor findings | `ok, findings` |
| `/api/runs[?limit=&project_id=]` | recent runs / run health (default limit 20) | `ok, health` |
| `/api/todo?project_id=` | durable todo board `<project>/.atlas/.run/todos.json` | board payload; `400 unknown_project` |
| `/api/agents?project_id=` | agent roster: plugin agents plus same-name overrides in `<project>/.claude/agents/`; without `project_id` it returns the plugin roster (the UI shows it when no projects are registered) | roster payload; `400 unknown_project` |
| `/api/sessions/<id>/transcript`, `/api/v2/<id>/transcript` | the session's durable transcript (the original recorded file, see `ATLAS_SOURCE_TRANSCRIPT`) | transcript payload |
| `/api/agents/{name}?project_id=` | one agent's effective body (override wins) | content payload |
| `/api/memory` | shared memory snapshot from `~/.atlas/memory/` | `ok, ...load_snapshot()` |

### POST (legacy)

| Path | Body | Behavior |
|---|---|---|
| `/api/connectors/env` | `{"updates": {key: value}}` | allowlisted credential writes (userConfig keys or UPPER env keys); `400 updates_required` |
| `/api/connectors/import` | `{"text": "KEY=VALUE\n..."}` | bulk `.env` paste, same allowlist; `400 no_assignments_found` |
| `/api/connectors/test` | `{"name": "<connector>"}` | start the connector bundle and complete an MCP handshake |
| `/api/behavior` | `{"updates": {ATLAS_KEY: value}}` | allowlisted writes to the atlas settings store `<ATLAS_HOME or ~/.atlas>/settings.json` (`{env, changed}`, atomic, 0600) and Claude `settings.json` `env`; the omp hook bridge exports the store into hook env; empty value removes the override; one bad key rejects the batch; `ATLAS_HOME`, `ATLAS_DB` and `ATLAS_DASHBOARD_PORT` return 400 `read_only`; survives a daemon restart; every knob applies on the next hook run (see "How a saved knob reaches a running session") |
| `/api/mcp/toggle` | `{"name", "enabled"}` | enable/disable one server via `disabledMcpServers` |
| `/api/mcp/add` | server config object | user-scope server in `~/.claude.json` |
| `/api/mcp/remove` | `{"name"}` | remove a user-scope server |
| `/api/plugins/toggle` | `{"key", "enabled"}` | `enabledPlugins` (atlas cannot disable itself) |
| `/api/todo` | `{"project_id", "action", "id", ...}` | `action` in `add` (origin `manual`, never blocks the gate), `claim` (`owner`, `force`), `complete` (`owner`, `evidence`), `reopen`, `remove`; else `{"ok": false, "error": "unknown_action"}` |
| `/api/agents` | `{"project_id", "action", "name", "content"}` | `action` in `save` (writes `<project>/.claude/agents/<name>.md`, frontmatter required, safe names only) or `reset` (deletes the override) |

Unmatched paths return `404 {"ok": false, "error": "not_found", "path": ...}`. There is no legacy `PUT`.

## v2 routes

Modules are mounted by `_mount_v2_routes()` at import time. Each exposes `ROUTES = [(method, regex, handler)]`; the regex is matched with `fullmatch`. A module that fails to import is skipped and recorded in `V2_MOUNT_ERRORS`; it never stops the server. A handler exception becomes `500 {ok:false, error, why:"the route raised an exception", do:"check dashboard.log"}`.

Common query param `project`: omitted or `all` means every project; otherwise a numeric project id or an absolute project root path. Handlers receive a `ctx` (`.query`, `.json()`, `.groups`, `.db()`, `.project_root(param)`).

Each module's route list is in the [route inventory](#route-inventory-all-routes-one-line-each); `/api/v2/stream` is handled directly by `Handler.do_GET`.

### Todos (`atlas_dash_work.py`) and IRC (`atlas_dash_irc.py`), regex unanchored in source

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/v2/irc` * | `?project=&since=&agent=&limit=200` (limit clamped 1-1000) | `{messages:[Message], agents[], channels[], more}`. `since` is a message id (`m...`) or an epoch; with it the OLDEST `limit` messages after it come back and `more` says newer ones remain |
| POST | `/api/v2/irc` | `{project (required), to ("all" or agent), body, from ("human")}` | `{ok, delivered, message, next}`. The message is always recorded on the board; the named worker's PostToolUse hook (`hooks/worker_inbox.py`) delivers it. `400 unknown_project`/`body_required`/`invalid_to` |
| GET | `/api/v2/todos` | `?project=` (required) | `TodosState` (below). `400 unknown_project` |
| POST | `/api/v2/todos` | `{project, op, id?, ...}` | `{ok, state: TodosState, next: "<op> applied"}`. `op` in `add, update, status, remove, claim, assign, move, reorder`. Errors: `404 not_found`, `409 claimed_by_other / not_claim_owner / already_completed`, `400` otherwise, `500 todo_write_failed` |

\* token required (sensitive GET).

Todo op fields: `add` (`content`, `phase?`, `owner?`); `update` (`content?`, `phase?`, `owner?`); `status` (`status` in `open|in_progress|done|blocked`, `evidence?`); `claim` (`owner`, `force?`); `assign` (`owner`); `move` (`phase`); `reorder` (`phase`, `ids[]` of existing items in that phase); `remove`.

Shapes:

- **Message**: `{id, ts, from, to, body, kind: irc|note|exit|system, status: queued|read|delivered|refused|undeliverable, tracked, run, project, channel ("all" or "@<agent>")}`. `status` is only meaningful for a `human` message to a named agent: `queued` = on the board, waiting for the worker's PostToolUse hook (`hooks/worker_inbox.py`) to drain it; `read` = the hook drained it; `undeliverable` = still `queued` after 900 s.
- **TodosState**: `{project, phases:[{name, items:[{id, content, status: open|in_progress|done|blocked, phase, owner, claimed_by, updated, origin, evidence}]}], counts:{open,in_progress,done,blocked}, updated}`.

### Colony and terminal (`atlas_dash_colony.py`, `atlas_dash_term.py`)

The colony transport is tmux (session `atlas-<run>`, one window per worker) or `claude --bg` without tmux; see `docs/architecture/atlas-colony.md`. The live card grid and interactive attach live on the Terminal page (`#/terminal`, `js/pages/terminal.js`).

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/v2/colony` | `?project=` | The lead and workers of the selected project |
| POST | `/api/v2/colony/<member>/send` | `{text}` | Records the message on the board; the worker's PostToolUse hook delivers it |
| POST | `/api/v2/colony/<member>/kill`, `pause`, `resume`, `cancel` | `{}` | Acts on one member through tmux |
| GET | `/api/v2/term/snapshot`, `/api/v2/term/capture`, `/api/v2/term/seats` | query | Colony cards, one pane's captured text, and the seat list |
| POST | `/api/v2/term/ticket` | `{}` | One-use ticket for the PTY websocket |

Every POST needs `X-Atlas-Token` through the central guard.

### Insights and prefs (`atlas_dash_insights.py`, anchored regexes)

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/v2/projects` | none | `{projects:[{root, name, last_active, runs_7d, agents_active, todos:{open,done}, health: ok\|warn\|fail\|idle, failures_7d, findings_open}], findings_open}`. Only projects with runs in 7 days; max 500 |
| GET | `/api/v2/overview` | `?project=&window=7d` (`<n>h\|d\|w`) | `{kpis:[{id,label,value,delta,status,hint}], attention:[{id,severity,project,title,detail,count,first,last,action:{label,target}}], recent_runs[], trend}`. KPI ids: `runs, dispatches, silent_failures, findings_open`, plus `todos_blocked` when a project is selected |
| GET | `/api/v2/health` | `?project=&window=7d` | `{subsystems:[{id,label,status,detail,last_ok,last_fail,evidence[]}], silent_failures[], successes[]}`. Subsystem ids: `hooks, mux, dashboard, reaper, db, connectors, doctor, chronicle`. The `reaper` row is `ok` with detail `no reaper failures since the dashboard started`, or `warn` with detail `<n> recent failures, newest: <ExcClass>: <message>`, `last_fail` the newest failure time and `evidence[]` one line per failure, newest first: `<iso time> reap <project root>: PermissionError: [Errno 1] Operation not permitted`. In-memory ring of the last 20 (`atlas_dash_insights.REAP_FAILURES`, entries `{ts,path,error,message}`), filled by `atlas_dashboard._reap_warn` on every reaper exception; cleared on dashboard restart |
| GET | `/api/v2/activity` | `?project=&since=<epoch\|ISO>&kind=&group=project\|kind\|agent&q=&limit=200` | `{groups:[{key,label,count,last,items:[{id,ts,kind,project,agent,title,detail,status,count,ref:{table,id}}]}]}`. Duplicates collapse unless `noise.collapse_duplicates` is false. `400 bad group` |
| GET | `/api/v2/improve` | `?project=` | `{loop:{stages:[observe,mine,propose,apply,remeasure]}, findings[], ledger[], nudges, lessons, scores:{labels,series}, by_rule[]}`. Finding ids are `doctor:<n>` or `ledger:<id>` |
| POST | `/api/v2/improve/finding` | `{id: "doctor:<n>", status: open\|accepted\|fixed\|dismissed\|wontfix, note?}` | `{ok, state:{id,status,db_status,note}, next}`. Only doctor findings are settable; ledger entries are append-only (`400 unsupported finding`). `404 no such finding`, `503 findings store unavailable` |
| POST | `/api/v2/improve/remeasure` | `{id: "doctor:<n>"}` (`?project=` optional) | `{ok, state:{id,current,resolved}, next}`. `422 cannot measure`, `503 doctor unavailable` |
| GET | `/api/v2/prefs` | none | the prefs object (see [Preferences file](#preferences-file)) |
| PUT | `/api/v2/prefs` | partial prefs object | `{ok, state, prefs, next}`; `400 invalid prefs` on unknown key or bad value, `500` when the file cannot be written |

### Stream

| Method | Path | Behavior |
|---|---|---|
| GET | `/api/v2/stream` * | `text/event-stream`, `?project=` optional, `?token=` accepted here only. See [Live stream](#live-stream-sse) |

### Route inventory (all routes, one line each)

`atlas_dash_work.ROUTES` (2): `GET /api/v2/todos`, `POST /api/v2/todos`.

`atlas_dash_irc.ROUTES` (5): `GET /api/v2/irc`, `POST /api/v2/irc`, `GET /api/v2/channels`, `POST /api/v2/channels`, `GET /api/v2/channels/<name>`.

`atlas_dash_colony.ROUTES` (6): `GET /api/v2/colony`, `POST /api/v2/colony/<member>/send|kill|pause|resume|cancel`.

`atlas_dash_term.ROUTES` (4): `GET /api/v2/term/snapshot|capture|seats`, `POST /api/v2/term/ticket`.

`atlas_dash_insights.ROUTES` (9): `GET /api/v2/projects`, `GET /api/v2/overview`, `GET /api/v2/health`, `GET /api/v2/activity`, `GET /api/v2/improve`, `POST /api/v2/improve/finding`, `POST /api/v2/improve/remeasure`, `GET /api/v2/prefs`, `PUT /api/v2/prefs`.

`atlas_dashboard.Handler` direct (1 v2 + 18 legacy + static): `GET /api/v2/stream`; legacy GET `/api/health`, `/health`, `/api/status`, `/api/projects`, `/api/sessions`, `/api/sessions/{id}`, `/api/connectors`, `/api/connectors/export`, `/api/behavior`, `/api/ecosystem`, `/api/findings`, `/api/runs`, `/api/todo`, `/api/agents`, `/api/agents/{name}`, `/api/memory`; legacy POST `/api/connectors/env`, `/api/connectors/import`, `/api/connectors/test`, `/api/behavior`, `/api/mcp/toggle`, `/api/mcp/add`, `/api/mcp/remove`, `/api/plugins/toggle`, `/api/todo`, `/api/agents`.

## Live stream (SSE)

`GET /api/v2/stream[?project=<root|id>][&ticket=<ticket>]` keeps one connection per browser and replaces the old fixed-interval polling as the primary update path.

- Headers: `Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-store`, `Connection: close`, `X-Accel-Buffering: no`.
- First frame: `retry: 3000` (the browser reconnects after 3 s).
- Every **5 s** (`SSE_TICK_S`) the server re-runs four topic routes in-process (`SSE_TOPICS`: `todos`, `irc`, `health`, `improve`) and emits a topic **only when its snapshot hash changed** (SHA-256 of the sorted JSON):

| Event name | Source route | Data |
|---|---|---|
| `todos` | `GET /api/v2/todos` | the `TodosState` |
| `irc` | `GET /api/v2/irc` | the IRC payload |
| `health` | `GET /api/v2/health` | the health payload |
| `improve` | `GET /api/v2/improve` | the improve payload (loop stages, findings, ledger, by-rule, improvements, scores); the Improve page re-renders only when `data.findings` is present |
| `tick` | (always) | `{"ts": <epoch seconds>}` every cycle |

- A `: heartbeat` comment line is written every **15 s** (`SSE_HEARTBEAT_S`) to keep proxies and the socket alive.
- Frames are `event: <name>\ndata: <compact JSON>\n\n`. Topics whose route returns non-200 are skipped for that cycle.
- The `project` query param is forwarded to the topic routes; `/api/v2/todos` therefore only emits when a project resolves.

**Client fallback** (`js/api.js`): if `EventSource` is unavailable, or after two consecutive errors, the client switches to **polling every 8 s** (`pollMs`, default 8000) and shows "Polling every 8s" in the topbar; it keeps retrying SSE (reopen after 5 s when the source closes) and returns to "Live" on the next `open`. Polling is the degraded mode, not the normal one. Pages receive `onEvent(name, data, ctx)`; a `health` event also refreshes the attention badge (debounced 1.5 s).

## Pages

Hash-routed single page (`#/<page>[#anchor][?k=v]`, plus `?lens=<lens>`), default `#/overview`. Page modules are `js/pages/<id>.js` (`agents`, `activity`, `channels`, `colony`, `health`, `improve`, `projects`, `settings`, `terminal`; `overview` is built in; `work.js` is the Board lens content). There are no `herd`, `work` or `irc` page modules: `ALIASES` in `js/app.js` redirects `herd` and `console` to `terminal`, `work` and `board` to `agents?lens=board`, and `irc` and `channel` to `channels`. A route with no module renders "This page is not available in this build.":

| Group | Page id | Label | Reads | Writes |
|---|---|---|---|---|
| Observe | `overview` | Overview | `overview` (7d), attention list | none |
| Observe | `activity` | Activity | `/api/v2/activity` | `PUT prefs` (saved views, filters) |
| Observe | `health` | Health | `/api/v2/health` | none |
| Operate | `agents` (lens `roster`, default) | Roster | `todos`, `irc`, `channels`, `projects` (shared store) | none |
| Operate | `agents` (lens `board`) | Board | `todos` | `POST todos` (all ops) |
| Operate | `agents` (lens `channel`) | Channel | `channels`, `channels/<name>`, `irc` | `POST channels` |
| Operate | `colony` | Colony (the lead and workers of the selected project) | `colony` | `POST colony/<member>/send`, `kill`, `pause`, `resume`, `cancel` |
| Operate | `terminal` | Terminal (live tmux panes) | `term/snapshot`, `term/capture`, `term/seats` | `POST term/ticket` |
| Improve | `improve` | Self-improvement | `/api/v2/improve` | `improve/finding`, `improve/remeasure` |
| Configure | `projects` | Projects | `/api/v2/projects` | `PUT prefs` (pinned/hidden projects) |
| Configure | `settings` | Settings | `prefs`, `projects`, legacy `/api/behavior`, `/api/ecosystem`, `/api/connectors`, `/api/projects`, `/api/agents`, `/api/agents/{name}` | `PUT prefs`; legacy `POST /api/behavior`, `/api/plugins/toggle`, `/api/mcp/toggle`, `/api/connectors/env`, `/api/connectors/test`, `/api/agents` |

Chrome: project switcher (persists `default_project`), connection indicator (`Live` / `Polling every 8s`), attention badge ("N need attention" or "All clear", severity from the overview `attention` list, click opens `overview#attention`), theme and density toggles, command palette, toasts, drawer, modal. Behavior, Ecosystem, connectors (credential entry, test, enable), and the Agents override editor are sections of **Settings**; see [Connector credentials](#connector-credentials).

## Preferences file

`~/.atlas/dashboard-prefs.json` (`$ATLAS_HOME/dashboard-prefs.json` when `ATLAS_HOME` is set). Written atomically (temp file + replace in the same directory). A missing or corrupt file falls back to defaults.

| Key | Default | Rule |
|---|---|---|
| `theme` | `"dark"` | `dark`, `light`, `system` |
| `density` | `"comfortable"` | `comfortable`, `compact` |
| `default_project` | `"all"` | `"all"` or an absolute project root |
| `pinned_projects`, `hidden_projects`, `muted_kinds`, `muted_projects`, `nav_order` | `[]` | list of up to 200 unique non-empty strings (each up to 1024 chars) |
| `saved_views` | `[]` | up to 50 of `{id, name (1-80), page (^[a-z][a-z0-9_-]{0,31}$), params{}}` |
| `refresh_seconds` | `8` | integer 2-3600 by the API (the Settings field limits input to 2-300) |
| `noise` | `{collapse_duplicates: true, min_severity: "info"}` | `min_severity` in `info`, `warn`, `fail` |

Unknown keys and invalid values are rejected with `400 invalid prefs`. The browser also mirrors `theme`, `density`, and `default_project` in `localStorage["atlas.dashboard.prefs"]` so the first paint is correct before the API answers.

## Keyboard shortcuts

Ignored while typing in an input, textarea, select, or contenteditable (the typing guard of the UI); `Ctrl/Cmd+K` and `Esc` always work.

| Keys | Action |
|---|---|
| `Ctrl/Cmd + K` | Command palette |
| `/` | Focus the page search field, else open the palette |
| `g` then `o` / `a` / `l` / `h` / `i` / `p` / `,` | Overview / Agents / Activity / Health / Improve / Projects / Settings |
| `g` then `d` / `s` / `w` / `c` / `n` / `x` | Agents / Improve / Board lens / Colony / Channel lens / Colony (`x` is a second chord for the same page) (chord window 1.5 s) |
| `Esc` | Close palette, then modal, then drawer |
| `?` | Shortcut list |

## Design system

`dashboard_ui/css/tokens.css` is binding for every page module (dark first; light via `[data-theme="light"]`; also follows `prefers-color-scheme`; density via `[data-density]`; durations drop to 0 under `prefers-reduced-motion`). `theme-boot.js` applies the stored theme before paint.

| Group | Tokens |
|---|---|
| Surface | `--bg --surface-1 --surface-2 --surface-3 --border --border-strong --overlay --shadow` |
| Text and accent | `--text --text-dim --accent --accent-ink --focus` |
| Status | `--ok --warn --fail --info --working --idle` |
| Spacing (4 px scale) | `--s-1 --s-2 --s-3 --s-4 --s-5 --s-6 --s-8 --s-10` |
| Radius | `--r-1 6px --r-2 10px --r-3 14px` |
| Type | `--font-sans --font-mono --fs-xs --fs-sm --fs-base --fs-lg --fs-xl --fs-kpi --lh` |
| Layout | `--sidebar-w 224px --topbar-h 48px --content-max 1320px` |
| Density-controlled | `--pad-card --pad-row --gap --ctl-h` (compact tightens all four) |
| Motion | `--dur-fast --dur --ease` |

Dark values: `--bg #0e1213`, `--accent #2fbd9f`, `--ok #3fb950`, `--warn #e0823c`, `--fail #f8514f`, `--info #a690f7`, `--working #f2c14e`, `--idle #7d8c94`.

Stylesheets: `tokens.css`, `base.css`, `components.css`, `pages.css`, `pages-insights.css`.

Components (`js/components.js`): `StatusDot`, `Badge`, `Card`, `Kpi`, `Table`, `Tabs`, `Drawer` (`openDrawer`, `closeDrawer`, `hasOpenDrawer`), `Modal` (`openModal`, `closeModal`, `hasOpenModal`), `confirm`, `toast`, `toastError`, `EmptyState`, `CommandBlock`, `Sparkline`, `LineChart`, `BarChart`, `Timeline`, `Terminal`, `LogView`, `FilterBar`, and the helper `stripAnsi`. DOM helpers (`js/dom.js`): `h`, `s`, `icon`, `iconNames`, `clear`, `debounce`, `fmtDuration`, `fmtRelative`, `fmtTime`, `fmtNumber`, `normStatus`, `statusLabel`. The API client (`js/api.js`) exports `api` (`get`, `post`, `put`, `stream`, `hasToken`, `mode`) and `ApiError`.

## Connector credentials

The credential and agent-override APIs below are unchanged and still enforced by the guard (Content-Type, Origin, token). The v2 Settings page uses them directly through `api.post`, so the `X-Atlas-Token` header is carried automatically:

- **Credential form** (per connector): secret keys render as `type="password"` inputs and are never pre-filled. The page shows only `set` / `missing` (plus the source) for a saved key, never the value, and sends only the fields you changed to `POST /api/connectors/env`. Unsaved edits trigger a dirty-draft guard (prompt on reload/close and when leaving Settings through the sidebar). **Test** calls `/api/connectors/test`; the enable switch calls `/api/mcp/toggle`.
- **Agents editor**: pick a registered project and an agent; **Save override** and **Reset** call `POST /api/agents` (`action` `save`/`reset`). The legacy agent routes take the numeric `projects.id` from `GET /api/projects`, not the v2 root path.
- The same routes stay callable directly (the caller must hold the token from the served page) and `/plugin config` still works.
- `POST /api/connectors/env` body `{"updates": {"auvik_api_key": "..."}}` (userConfig keys or UPPER env keys). The connectors belong to armada, so it writes, in order: `~/.claude/settings.json` `pluginConfigs["armada@tech-tools"].options`; the armada plugin root's `.env` (found by `armada_root.py`; atlas's own root if armada is not installed); `~/.atlas/credential_marks.json` set-markers (key names and timestamps, never values).
- Allowlist: keys from armada's plugin `userConfig` (the connectors), atlas's own `userConfig`, and `.env.example`. When reading, values saved under atlas (`atlas`, `atlas@tech-tools`) are still honored, and armada's saved value wins. GET routes report set/missing and source only, not values.
- Reload Claude Code after saving so MCP servers re-read credentials.
- **Test** starts the connector's own entry point (`mcp/<name>/server.mjs` under node, or the vendored Python project under `uv run`) with its resolved `${user_config.*}` environment and completes an MCP `initialize` + `tools/list`. It proves the connector runs; vendor credentials are proven only by a live call to the connector's `*_status` tool.
- Bulk export marks a set secret on its own comment line, not inline, so the value never appears in the export.
- Full flow and E2E matrix: `references/connector-config-flow.md`.
- Behavior writes go to the atlas store `<ATLAS_HOME or ~/.atlas>/settings.json` and to `~/.claude/settings.json` `"env"` (where Claude hooks read); omp sessions get the store through the hook bridge. Atlas refuses to disable itself; use `claude plugin disable atlas` from a terminal.
- Daemon isolation: `ensure`/`serve` refuse a temp env on the shared port 7421 (`temp_env_on_shared_port`); a healthy daemon on a different DB is never replaced (`port_held_by_other_db`); `stop_daemon` kills only its own pidfile pid or a same-DB listener; `session_boot` skips under a temp HOME.
- The Settings Integrations tab lists atlas MCP connectors with health, configured state and missing env var names (never secret values).
- Agent overrides: `project_id` resolves to the registered `root_path` first, so the server never reads agent files from client-supplied paths.

## Daemon and DB pinning

- The dashboard serves `ATLAS_DASHBOARD_DB` or `~/.atlas/atlas.db`, not an ambient pytest `ATLAS_DB`, so a test run cannot swap the live data.
- `ensure` restarts the daemon if health or status reports a different `db_path`.
- It does **not** re-ingest transcripts on every request (avoids locking hooks out of the DB).
- v2 insight routes never run `atlas_db.init` per request; missing tables degrade to empty data.

## How a saved knob reaches a running session

A Settings save writes `<ATLAS_HOME or ~/.atlas>/settings.json` `env`. Each of the 17 hook entry points in `hooks/hooks.json` calls `apply_store_env()` (`scripts/atlas_env.py`) before its other imports, which overlays that `env` onto the process environment; the saved value wins over the value exported at session start, so the next hook run in a live Claude Code session sees it. The omp bridge (`omp/hook-bridge.ts`) prefers the store over the exported variable and reads its knobs per call through `atlasKnob()` (`omp/knobs.ts`, re-exported by `hook-bridge.ts`), which re-reads the store on every call: `ATLAS_HOOK_BRIDGE`, `ATLAS_BRIDGE_HOOK_TIMEOUT_S`, `ATLAS_WORKER_MAX_TOKENS`, `ATLAS_ADVISOR_GATE`, `ATLAS_STOP_BRIDGE`, `ATLAS_INGEST`, `ATLAS_STYLE`, `ATLAS_LEAN_SHELL`, `ATLAS_MANDATES`, `ATLAS_GATES`, `ATLAS_CHANNELS`, `ATLAS_TRIPWIRE_HARD` and `ATLAS_GATE`. The store path prefers the injected env's `ATLAS_HOME`, then `process.env`, then `~/.atlas`. Not routed: `ATLAS_STATUSLINE` (registered once at omp load) and `ATLAS_WORKER_SCHEMA` (no catalog entry). The rendered output style block is frozen per session, so an `ATLAS_STYLE` change shows at the next session start or switch. Plugin and MCP switches edit Claude Code's `settings.json`, which Claude Code reads at start. The page has five tabs (Dashboard, Behavior, Models, Integrations, Agents); see `docs/plans/2026-10-22_settings-tabs-plan.md`.
