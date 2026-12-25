# Feature flow

Apply the operating contract (`${CLAUDE_PLUGIN_ROOT}/references/operating-contract.md`) to this mode.

Build the feature described in `$ARGUMENTS` end to end: backend and frontend, with proof.

Inputs to read from `$ARGUMENTS`: the feature (what it does, for whom), acceptance criteria (specific and testable), stack (frontend framework, backend framework, datastore, auth), and constraints (auth model, data sensitivity, performance targets, anything regulated). If a required input is missing or ambiguous, ask once for it, then proceed.

## Workflow

The full end-to-end workflow (spec -> tests -> impl -> verify, one
failable check per phase) lives in `references/feature-workflow.md`.
Follow it in order; each phase's check must pass before the next.

## Pre-flight
- Read the existing backend layout (routes, services, models, config) and frontend layout (components, pages, hooks, utils) and match it. Do not invent a new structure.
- Look up any unfamiliar API, framework, or SDK via Context7 (or Microsoft Learn for Microsoft services) before using it. No memory-based API calls.

## Pick the shape: loop or single pass
- If this work is recurring or iterative (a sweep across many endpoints or screens, a build-fix cycle, an until-dry discovery pass, a migration, or a review round), read `references/loop.md` (loop mode) to select and instantiate the best-fit loop from the loop-library, then run that loop. Otherwise build it in a single pass.

## Build in one loop (parallel only where independent)
Build the layers in order in this conversation: map where the new endpoints, models and UI belong, then the API surface, services and data access, then the UI against them. When backend and frontend share no files and the contract between them is written down, they may run as two parallel slices (`WHY: parallel`). Close with a test run where a test can express the check, and with an independent atlas:verifier in a fresh context where none can, before integrating results.
- atlas:verifier: independently confirm each claim.
- atlas:ui-runtime-tester: confirm live UI behavior in the browser.

## Build rules
- Backend: validate all inputs; handle the error path; do not hardcode secrets, because they leak through the repo (read from env, add keys to .env.example); verify DB writes by reading them back; test the auth path, not just the happy path.
- Frontend: handle loading, empty, error, and success states; inline validation on inputs, not only on submit; mobile-first responsive; one design system (use the project's; a common default is Tailwind plus shadcn/ui).

## VERIFY (evidence required)
- Hit each endpoint with curl. Show the exact command and the actual response body, including one error-path call (bad auth or invalid input).
- Read back at least one DB write to prove it persisted.
- Visit each route after hot reload: confirm the console is clean and the route renders. Demonstrate all four UI states.

## REPORT
- Endpoints added, each with a sample curl call and its response.
- UI states demonstrated and the route each was shown on.
- Tests run and their output.
- Files changed (paths) and a short diff summary.
