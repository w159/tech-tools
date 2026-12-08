# Atlas Command Center: API contract

Every route the Command Center UI calls. JSON bodies below are trimmed copies of real responses from an isolated dashboard (a read-only backup of the real `~/.atlas` database); paths are shortened to `~`.

Conventions
- `GET` routes accept `?project=<root|all>` unless noted. Mutations (`POST`, `PUT`) need `X-Atlas-Token` (the `<meta name="atlas-token">` value the page receives after the owner opens the launch URL; scripts read the owner-only `dashboard-<port>.token`) and `Content-Type: application/json`. Failures return `{ok:false, error, why, do}`.
- Token is also required for GETs that expose terminal output or message text: `/api/v2/stream` (header, or a single-use `?ticket=`; see below), `/api/v2/irc`, `/api/v2/channels[/<name>]`.
- Stream auth: send `X-Atlas-Token`, or for `EventSource` (no custom headers) call `POST /api/v2/stream/ticket` with the token header and open `/api/v2/stream?ticket=<ticket>`. A ticket works once and expires after 30 seconds. `?token=` is rejected on the stream and on the terminal websocket. The terminal websocket takes only a ticket from `POST /api/v2/term/ticket`. The dashboard access log replaces `token` and `ticket` query values with a placeholder.
- `todos`, `irc`, `health`, `improve` are SSE topics on `GET /api/v2/stream` (event name = topic, data = the same body as the GET). A topic is re-sent only when its body changes, ignoring volatile fields (`fetched_ms`, `updated`, `last_ok`, `last_ts`, `now`, `generated_at`, `age_seconds`, `idle_seconds`, `preview`).
- Timestamps are ISO-8601 UTC strings.

## Routes the UI calls

| Area | Route |
|---|---|
| Live push | `GET /api/v2/stream` (SSE: `todos irc health improve`, `route_error`, `tick`) |
| Channels | `GET /api/v2/channels`, `GET /api/v2/channels/<url-encoded name>?since=&limit=`, `POST /api/v2/channels {channel,to,body,from,project}` |
| Channel (legacy, unchanged) | `GET /api/v2/irc`, `POST /api/v2/irc` |
| Work board | `GET /api/v2/todos`, `POST /api/v2/todos {op,...}` |
| Overview / Activity / Health | `GET /api/v2/overview`, `GET /api/v2/activity`, `GET /api/v2/health` |
| Projects / Improve / Prefs | `GET /api/v2/projects`, `GET /api/v2/improve` (+ `POST finding|remeasure|selffix`), `GET|PUT /api/v2/prefs` |


## GET /api/v2/health (G3)

Per subsystem: `{id,label,status,measured,reason,detail,last_ok,last_fail,evidence[],history[],history_source,history_reason}`.

- `measured:false` means the source does not exist yet: `status` is `unknown`, `detail == reason`, and `last_ok`, `last_fail`, `history` are `null`. Any other row is measured and never `unknown`.
- `last_ok` is a real time or `null`; it is never invented. gate = newest non-denied `tool_calls.ts`; mux = newest `runs.ended_at` of worker runs; db and dashboard = the time of this response (the check ran live); doctor = newest findings activity; chronicle = newest `ingest_files.updated_at`; hooks = newest hookstate `last_run`; memory = newer of `MEMORY.md` mtime and the memory_capture hook; nudge = newer of the stamp file and the nudge hook; connectors = newest tool call on a configured connector.
- `last_fail` is the newest silent failure for that subsystem in the window (connectors: newest errored call ever).
- `history`: 10 `{t, ok, fail}` buckets across the window (`t` = bucket start); `history_source` says what ok and fail count. `null` with `history_reason` where no timestamped source exists (dashboard log, MEMORY.md, nudge stamp).
- Gate history counts allowed calls as ok and gate denials as fail; denials are enforcement, not faults, and never change the status.
- `checked_at`, `window_seconds` are top level.

```json
{
  "checked_at": "2026-10-07T06:11:19+00:00",
  "window_seconds": 604800,
  "subsystems": [
    {
      "id": "gate",
      "label": "Gates & denies",
      "status": "ok",
      "measured": true,
      "reason": null,
      "detail": "22368 tool calls allowed; 817 denied, 43 gate blocks enforced in window",
      "last_ok": "2026-10-07T05:37:37+00:00",
      "last_fail": null,
      "evidence": [
        "Grep x346: Grep: Atlas enforcement: use lean-ctx ctx_search instead of grep — write JSON args to the device xd://mcp__lean_ctx_ctx_search (e.g. {\"pattern\": \"...\", \"path\": \"...\"…",
        "Bash x225: Bash: Atlas enforcement: this bash command only reads files, so use lean-ctx ctx_shell instead (write JSON args to the device xd://mcp__lean_ctx_ctx_shell; lean-ctx …"
      ],
      "history": [
        {
          "t": "2026-09-30T06:11:19+00:00",
          "ok": 622,
          "fail": 0
        },
        {
          "t": "2026-09-30T22:59:19+00:00",
          "ok": 747,
          "fail": 0
        },
        {
          "t": "2026-10-01T15:47:19+00:00",
          "ok": 65,
          "fail": 3
        },
        {
          "t": "...",
          "ok": "...",
          "fail": "..."
        }
      ],
      "history_source": "tool_calls: allowed (ok) vs denied by a gate (fail = enforcement, not a fault)",
      "history_reason": null
    },
    {
      "id": "dashboard",
      "label": "Dashboard daemon",
      "status": "ok",
      "measured": true,
      "reason": null,
      "detail": "serving; log clean",
      "last_ok": "2026-10-07T06:11:19+00:00",
      "last_fail": null,
      "evidence": [
        "dashboard.log: 1869187 bytes, modified 2026-10-07T05:22:01+00:00"
      ],
      "history": null,
      "history_source": null,
      "history_reason": "dashboard.log lines carry no timestamps"
    }
  ]
}
```

Real run, 7d window, all 11 subsystems (status, measured, last_ok, last_fail, history):

| id | status | measured | last_ok | last_fail | history |
|---|---|---|---|---|---|
| hooks | fail | True | 2026-10-07T05:44:37+00:00 | 2026-10-07T03:18:06+00:00 | 10 buckets, 322 events |
| gate | ok | True | 2026-10-07T05:37:37+00:00 | None | 10 buckets, 23185 events |
| dispatch | warn | True | 2026-10-07T05:44:19+00:00 | 2026-10-06T09:05:26+00:00 | 10 buckets, 344 events |
| mux | ok | True | 2026-07-06T12:46:28+00:00 | None | 10 buckets, 0 events |
| dashboard | ok | True | 2026-10-07T06:11:19+00:00 | None | dashboard.log lines carry no timestamps |
| db | ok | True | 2026-10-07T06:11:19+00:00 | None | 10 buckets, 23185 events |
| connectors | warn | True | 2026-09-30T15:13:24+00:00 | 2026-09-30T15:13:24+00:00 | 10 buckets, 8 events |
| memory | ok | True | 2026-10-07T05:08:57+00:00 | None | MEMORY.md keeps only its latest modification time |
| nudge | ok | True | 2026-10-07T05:08:57+00:00 | None | the nudge stamp keeps only the latest time |
| doctor | ok | True | 2026-10-07T05:15:04+00:00 | 2026-10-06T23:58:25+00:00 | 10 buckets, 72 events |
| chronicle | ok | True | 2026-10-07T05:44:37+00:00 | None | 10 buckets, 538 events |

## GET /api/v2/overview: per-KPI series (G5)

Every KPI carries `series` (counts per bucket, aligned with `trend.labels`) and `series_kind`. `trend.kpi_series` holds the same arrays by id. `todos_blocked` has `series:null` (the board keeps only current state). `silent_failures` counts atlas tool faults per bucket (the other sources are not time-bucketed); `findings_open` is findings raised per bucket (an open-count history does not exist).

```json
[
  {
    "id": "runs",
    "label": "Runs",
    "value": 269,
    "delta": 1181.0,
    "status": "ok",
    "hint": "orchestrator and worker runs in window",
    "series": [
      0,
      18,
      88,
      93
    ],
    "series_kind": "count per bucket"
  },
  {
    "id": "dispatches",
    "label": "Dispatches",
    "value": 344,
    "delta": null,
    "status": "ok",
    "hint": "subagent dispatches in window",
    "series": [
      0,
      23,
      240,
      67
    ],
    "series_kind": "count per bucket"
  }
]
```

## Channels

Storage lives in `atlas_todo` (registry, members, board-by-owner); `atlas_dash_irc` adds presence and todo views. Main channel `<folder>@<branch>` (detached HEAD: `@<short-sha>`; non-git: folder only); each orchestrating lead gets `<main>/<lead>`, with its subagents as members parented to it.

`GET /api/v2/channels?project=` returns `{channels:[{name, kind:"main"|"lead", parent, lead, members:[{name, kind:"lead"|"subagent", parent, pane_id, state, last_seen}], project, branch, created, last_activity}]}`, main first then its lead subchannels. `pane_id`/`state` come from the live tmux colony list (null when the member has no pane). When `project` names one project and it has no registry yet, the deterministic main channel is created (idempotent).

`GET /api/v2/channels/<encodeURIComponent(name)>?since=&limit=` returns `{channel, messages:[{id,ts,from,to,body,kind,status,channel_name,...}], more, board:{owners:[{owner,role,parent,counts,last_note,items:[todo views]}], counts}}`. `members[].last_seen` is the time of the member's newest message in this channel. Notes written before channels existed (no channel field) belong to the main channel.

`POST /api/v2/channels {channel, to, body, from?, project?}` (`from` defaults to `human`; a subagent can post to main, a human to any channel) returns `{ok, delivered, message, next}`. `to` is `all` or an agent name; a named idle claude/omp pane is typed into with the same guards as `/api/v2/irc`, otherwise the note is queued on the board. 404 `no_such_channel`, 400 `channel_required`.

## Terminal (`atlas_dash_term.py`, 13.0.0)

`GET /api/v2/term/seats?project=<root>|all` returns `{ok, machine, clock, spaces:[{id, name, kind:"colony"|"host", seats:[{address, name, role, runtime:"claude"|"omp"|"codex"|"shell", state, pane, target, kind:"pane"|"shell"|"tui", project, cwd, started_at, last_activity}]}]}`. Colony seats come from `atlas_colony_model.snapshot`, lead first. Each colony space ends with `shell@<space>` (`kind:"shell"`, cwd = project root); the host space carries `shell@host` and `tui@host` (`kind:"tui"`). A seat whose pane is gone keeps its row with `state:"ended"` and `target:null`.

`POST /api/v2/term/ticket {kind, target?, project?, cols, rows}` (needs `X-Atlas-Token`) returns `{ticket, expires_in: 30}`. `GET /api/v2/term/ws?ticket=<t>` accepts a ticket once and burns it; the server sends a first frame within 1 s of upgrade. `kind=shell` forks `$SHELL -l` (fallback `/bin/zsh`, then `/bin/sh`) with `TERM=xterm-256color`. The old `token=` query form is rejected (`bad_token`); only tickets are accepted. A PTY with no client frames for `ATLAS_TERM_IDLE_S` (default 900) closes with code 1000 reason `idle`.

## Behavior knobs and verified writes (13.0.0)

Every knob in `GET /api/behavior` carries `kind` (`toggle|select|number|text|model|url|command`), `options` (`[{value,label,hint}]` for `select`), `range` (`{min,max,step}` for numbers, enforced on write), `effect` (one sentence), `applies` (`now|next-session|dashboard-restart`), `scope` and `layers` (`{live_env, store, claude_settings, omp_config, shell_rc}`, each `{supported, value}`).

`POST /api/behavior {updates:{KEY:value}}` returns `{ok, key, wanted, layers:[{layer, wrote, got, ok}], applies}`; `ok` is false when a written layer does not read back equal. An out-of-range number returns HTTP 400 `{ok:false, error:"out_of_range", key, range:{min,max,step}}`. `ATLAS_OPTIMIZE_CMD` needs `confirm:true` (409 `needs_confirm`, command echoed). Model-kind knobs are checked against the local model list (400 `unknown_model` with the closest matches). Shell-scope knobs write `claude_settings` (`~/.claude/settings.json` `env`), `omp_config` (`~/.omp/agent/config.yml` `env`) and `shell_rc` (`~/.atlas/env.sh` between `# >>> atlas managed >>>` and `# <<< atlas managed <<<`, plus one guarded `[ -f ~/.atlas/env.sh ] && . ~/.atlas/env.sh` line in `~/.zshenv`).

## Ollama (`atlas_ollama.py`, 13.0.0)

Uses `OLLAMA_HOST` or `ATLAS_OLLAMA_URL`. Mutations need the token and `Content-Type: application/json`.

| Route | Result |
|---|---|
| `GET /api/v2/ollama/models?scope=local\|cloud\|all&sort=latest\|size\|name\|popular&q=` | `[{name, tag, family, params, size_bytes, modified_at, cloud, running, context, quant, popularity_rank?}]`; `cloud` = tag ends `:cloud` or size unknown; `popular` ranks come from a library fetch cached 10 min in `~/.atlas/ollama-library.json` (rank null on failure) |
| `GET /api/v2/ollama/status` | `{reachable, version, ps}` |
| `POST /api/v2/ollama/pull {name}` | starts a background job, returns its id |
| `GET /api/v2/ollama/jobs/<id>` | progress lines and state of a pull job |
| `DELETE /api/v2/ollama/models/<name>` | removes a model; needs `confirm:true` |

## Not in scope here / known limits

- Colony workers on the tmux transport are not listed as panes; they appear through their board tasks and channel messages.
- `parent_pane` stays `null` until the launcher records it.

## Integrations (`atlas_dash_integrations.py`, logic in `atlas_integrations.py`)

All subprocesses are argv lists (no shell) with timeouts and a 1 MiB output cap. GETs are read-only and never spawn a mutating process; POSTs need `X-Atlas-Token`. Atlas never installs or configures anything: absent tools report `installed:false` with the upstream install command. Errors are `{ok:false, error, ...}` with the HTTP status noted below.

| Route | Result |
|---|---|
| `POST /api/v2/open-editor` | Body `{path, line?}`. Detached `tode --goto <abs>:<line\|1>:1` for a file, `tode <abs dir>` for a folder; same known-root and realpath validation; `tode` absent -> 424. tode's code-server URL/port is never read, returned or proxied. 200 `{ok, launched, path}`. |
| `GET /api/v2/deck` | Captain's Deck is a read-only Firstmate kanban. No `~/firstmate`, no `~/.treehouse/*/*/firstmate` and no `FM_FLOW_HOMES` -> `{available:false, reason:"Firstmate not installed", installed, enabled, install_cmd, homes:[]}`. With homes and the plugin present: `{available:true, homes, discovered}` where `discovered` is the output of the documented probe `scripts/kanban-view.sh --homes`. |


### UI usage notes (Command Center)

- Reads are cached 5 s client-side (`integrations.js`): `GET integrations` (Settings card, Overview row), `GET deck` (Integrations card). Recheck buttons bypass the cache.
- `POST open-file` is sent as `{path: <absolute, normalized client-side>, root, placement: "split", line?|range?}`; `root` is the agent cwd (inspector, fleet), the channel's `project` (channel and colony lenses). Success is a toast; 424 reads `install_cmd` from the error body and shows it in a modal; 403 `unknown_root` / `path_outside_root`, 404 `not_found`, 400 `not_a_file`, 429 `duplicate_viewer` and 502 `open_failed` map to plain-language toasts (backend `why` / `detail` appended).
- `POST open-editor` is sent `{path}` (a folder, the agent cwd or thread cwd) or `{path, line}`; 424 shows the tode install command.

