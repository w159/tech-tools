# Phase 0: Discovery

Discovery runs FIRST, before any data entry, and has two jobs: regenerate the coverage
matrices from live frontend source, and probe the REAL client contract so the swarm later
grades the surface the client actually reads. It is dispatched as an atlas:explorer subagent
with references/roles/cartographer.md as the prompt prefix.

Why phase 0 exists: the previous run wrote a value to a backend table, read it back, saw
HTTP 200, and declared COMPLETE - while the value the CLIENT reads on the dashboard was null
for all personas and the app showed "needs work." Discovery captures the real primary-write
call so the scripted driver mirrors it instead of guessing.

## Finding the dev URL and API base (0a, 0b)

Dev URL (0a):

Read the repo to discover how and where the app is served in development:
- Check `package.json` scripts (dev, start, serve), `vite.config.ts` / `next.config.js` /
  `angular.json` / `webpack.config.js`, `.env.development`, `.env.local`, `.env`,
  `firebase.json` / `vercel.json` / `netlify.toml`, and any CI scripts that launch the app.
- Extract the hostname and port (e.g. `localhost:5173`, a Firebase Hosting preview URL, a
  Cloud Run URL from `.env.development`).
- If the dev URL cannot be determined from the repo alone, ask the user for it once and
  record it in `RUN_DIR/notes/discovery.json` as `"dev_url_source": "user-provided"`.
- Target the dev environment only, never production, because the swarm writes test data.

API base (0b):

Read the repo to discover the API base URL used by the frontend:
- Check `frontend/src/utils/api.ts` (or equivalent), `.env.development`, `.env`,
  `vite.config.ts` proxy/rewrite rules, `next.config.js` rewrites, and any config files
  that set `VITE_API_URL`, `REACT_APP_API_URL`, `NEXT_PUBLIC_API_URL`, or equivalent.
- If the app is a SPA with a backend-for-frontend on the same host, the API base may be
  relative (e.g. `/api`); record that.
- If the API base cannot be determined from the repo alone, ask the user for it once.

Run these two before the steps below.

## What discovery does

1. Coverage cartography. Scan the frontend router file and pages directory for routes and all
   of the frontend source for user-editable fields. Rebuild the canonical route-matrix.csv and
   field-matrix.csv in .atlas/evidence/claude_testers/coverage/, diff against the previous run, and copy
   both into RUN_DIR/coverage/ with two extra columns: status (init untested) and evidence_ref.

   Start by locating the router (look for router.tsx, App.tsx, routes.ts, or equivalent) and
   the pages directory (pages/, views/, screens/). Then scan the full frontend source for
   editable inputs: JSX input/select/textarea, form library fields (react-hook-form
   register()/Controller names, Formik field names, VeeValidate fields, Angular FormControl
   names), and custom widget components.

2. Live-contract probe. Read the frontend source to capture how the real client SETS and READS
   the primary onboarding/profile record. Start at the setup/onboarding wizard entry point -
   look for components whose names include Setup, Onboarding, Wizard, or Profile in the
   frontend source tree. Trace each form submission to its API client call. Capture:
   - the primary write endpoint + HTTP method + payload field names,
   - the read-back endpoint the client uses to display the submitted values,
   - the API client module (look for api.ts, apiClient.ts, http.ts, or equivalent under
     frontend/src/utils/, frontend/src/services/, or frontend/src/lib/),
   - whether any key value is sent explicitly or assumed derived from another field (verify
     from source; never assume the backend derives a value it does not).
   Cite file:line for every claim; write "unknown" rather than guess.

## Outputs (all under RUN_DIR/coverage/)

- route-matrix.csv  - run-local copy, status + evidence_ref columns added.
- field-matrix.csv  - run-local copy, status + evidence_ref columns added.
- contract-snapshot.json - the live client contract the scripted driver mirrors:
  {
    "dev_url": "<discovered or user-provided>",
    "api_base": "<discovered or relative path>",
    "primary_write": {"endpoint": "...", "method": "...", "payload_fields": [...]},
    "secondary_writes": [...],
    "primary_read": {"endpoint": "...", "fields": [...]},
    "derived_fields": {},
    "source_refs": ["file:line", ...]
  }

The canonical matrices in .atlas/evidence/claude_testers/coverage/ are also overwritten with the fresh
scan, and COVERAGE-NOTES.md gets the scan date + per-app_area counts.

## Downstream dependency

contract-snapshot.json is the source of truth for the scripted-persona role:
the primary write and the read-back assertion both use the call it names. If the probe could
not resolve the real call (values are "unknown"), that is a blocker for data entry - the
driver cannot mirror a call it does not know. Resolve it before running phase 2.

## Caching

Under coverage=smoke the matrices may be reused from a recent run if the frontend has not
changed since (a docs-only diff). The live-contract probe still runs unless a
current contract-snapshot.json already exists for an unchanged frontend. When in doubt, re-probe.
