---
name: atlas-ux-test
description: "Runs UX persona swarms or browser smoke checks on a diff. Use when a full UI/UX pass or persona testing is needed, or when changed routes need a browser check (dogfood)."
when_to_use: "persona testing, UX swarm, full UI pass, fuzz the forms, dogfood this change, smoke test, check changed routes, console errors, does it load"
allowed-tools: Read, Glob, Grep, Bash, Agent, Task, AskUserQuestion
---


# UX Test Swarm

**Who runs this:** Do the work yourself in this conversation. Where an atlas skill says to dispatch `atlas:explorer`, `atlas:implementer` or another role, load that role's method (`skills/atlas-orchestrate/references/procedures/<role>.md`) and do the step here. Send it as a subagent only for a reason, written as a line in the brief: `WHY: parallel` (independent slices at the same time), `context` (bulky output, you need only the answer), `check` (fresh eyes on finished work) or `asked` (the user asked). `atlas:verifier` and `atlas:ui-runtime-tester` stay subagent calls and need no reason. Whoever does the work, something else checks it: a test the hooks re-run, or the verifier. The personas and roles here are independent slices: send them with `WHY: parallel`.

This skill is the single authority for the UX test swarm. It orchestrates persona generation,
scripted data entry, real-browser walks, fuzzing, and an independent calc oracle, then
enforces three hard gates before reporting a verdict.

**Elicitation:** if discovery cannot settle the target unambiguously - multiple runnable
apps in the repo, an already-running instance vs a fresh boot, prod-like vs local URL -
ask ONE AskUserQuestion (denied: `DECISION NEEDED:` at the top of the reply, numbered options, default named, then end the turn) naming the real candidates before the swarm launches. Fold in a
tier question (full swarm - recommended pre-release - vs smoke-tier persona walk) when
the ask did not fix it. Everything the live app can reveal (routes, forms, stack) is
discovered by the cartographer phase instead of asked, because the repo answers it more reliably.

You orchestrate and verify only. Do not navigate the app, enter data, or edit app source
yourself, because browser and data work belongs to the role agents and an orchestrator
that touches the app breaks the evidence trail. The swarm DETECTS and REPORTS app bugs with evidence; it never fixes
`frontend/`/`backend/` code. Your only writes are under the run dir (`docs/claude_testers/run-*/`).

## Contents

- [Why this exists](#why-this-exists)
- [Invocation options (args -> env knobs)](#invocation-options-args---env-knobs)
- [Coverage tiers (which phases run)](#coverage-tiers-which-phases-run)
- [Lifecycle (6 phases, in order)](#lifecycle-6-phases-in-order)
- [Phase 0 - discover the app (non-negotiable)](#phase-0---discover-the-app-non-negotiable)
- [Agent roster](#agent-roster)
- [The three hard gates (synthesis-reporter enforces)](#the-three-hard-gates-synthesis-reporter-enforces)
- [Run setup](#run-setup)
- [Driver script](#driver-script)
- [Browser delegation](#browser-delegation)
- [References (loaded on demand)](#references-loaded-on-demand)
- [Reporting back](#reporting-back)

## Why this exists

A prior run declared "COMPLETE" on HTTP 200 writes while the field the client reads was null
for every persona. Every rule below makes the swarm grade the surface the CLIENT actually
reads (incident detail: `references/discovery.md`).

## Invocation options (args -> env knobs)

Parse `key=value` args from the user prompt. Apply defaults for anything omitted, then map
to env knobs passed to `scripts/ux-swarm-driver.sh`.

| Option | Values | Default | Env knob |
|---|---|---|---|
| `users` | integer or preset 6/12/24 | `12` | `COUNT` |
| `coverage` | `smoke` / `standard` / `full` | `standard` | `COVERAGE` |
| `profile` | `valid` / `mixed` | `mixed` | `PROFILE` |
| `speed` | `fast` / `thorough` | `fast` | `FAST` (fast -> `FAST=1`) |
| `seed` | integer | random | `GEN_SEED` |

Conflict rule: `smoke` caps users at 2. If the requested `users` exceeds a tier cap (e.g.
`users=24 coverage=smoke`), the coverage cap wins for the user count and you WARN in the
run log (`notes/`) so the discrepancy is visible.

## Coverage tiers (which phases run)

Default is `standard`.

- `smoke`: Discover (cached ok) + Generate (cap users at 2) + Enter data + Verify accuracy.
  No browser walk, no fuzz. Fast sanity check.
- `standard`: smoke phases + Browser walk WITH screenshots over key routes
  (route-matrix priority >= high) + completion metric. No fuzz.
- `full`: standard + Fuzz/boundary + accessibility (axe) scan + every route and every
  field in the matrices.

## Lifecycle (6 phases, in order)

```
0. Discover -> 1. Generate users -> 2. Enter data (scripted) -> 3. Walk UI (browser) ->
4. Fuzz/boundary [full only] -> 5. Verify accuracy (calc oracle) -> 6. Synthesize + gate
```

Each phase records start/end epoch into `RUN_DIR/notes/timing.json`. A phase with no work
for the chosen tier is recorded as `skipped`, so the report shows the gap instead of hiding it.

## Phase 0 - discover the app (non-negotiable)

Before any data entry, phase 0 discovers the target app from the repo. Do not use
baked-in URLs or endpoint constants, because they go stale. All values come from reading the repo. Target the dev
environment only, never production, because the swarm writes test data.

Read `references/discovery.md` now and do the cartographer step from it. It holds the
steps 0a dev URL, 0b API base, 0c save/read-back contract probe, 0d coverage cartography,
and the `coverage/contract-snapshot.json` shape. All downstream phases consume that
snapshot. If any field in it is `"unknown"`, that is a blocker for data entry; resolve it
before running phase 2. Cite `file:line` for every claim; write `"unknown"` rather than guess.

## Agent roster

The skill dispatches atlas agents, pasting the matching `references/roles/<role>.md` file
into the dispatch prompt (with the usual `GOAL:`/`SCOPE:`/`TOOLS:` envelope from
`${CLAUDE_PLUGIN_ROOT}/skills/atlas-orchestrate/references/subagent-kit.md`). Run independent
personas and roles in parallel: one message, multiple Agent dispatches.

| Role file | Agent | Runs in tiers |
|---|---|---|
| `references/roles/cartographer.md` | `atlas:explorer` | all (phase 0) |
| `references/roles/scripted-persona.md` | `atlas:test-engineer` | all (phase 2) |
| `references/roles/browser-persona.md` | `atlas:ui-runtime-tester` | standard, full (phase 3) |
| `references/roles/fuzz-boundary.md` | `atlas:ui-runtime-tester` | full only (phase 4) |
| `references/roles/calc-verifier.md` | `atlas:verifier` | all (phase 5) |
| `references/roles/synthesis-reporter.md` | `atlas:verifier` | all (phase 6) |

Reconcile every agent claim against the evidence files it cites before accepting it. A
claim with no resolvable evidence path is not a result.

## The three hard gates (synthesis-reporter enforces)

G1 CLIENT-SURFACE SUCCESS. A persona counts as "setup complete" ONLY when the
profile/setup-status endpoint the client reads returns a fully populated record AND, in
standard+/full, a screenshot shows the dashboard cards resolving. HTTP 200 on a write is
necessary but not sufficient, because a write can return 200 and still store wrong data. "Route visited" is not "client sees correct data".

G2 EVIDENCE-COMPLETE. Every bug entry carries: before + after screenshot path, repro
steps, expected-vs-actual, Nielsen severity, route + selector, persona id. Missing any
field rejects the entry and flags the run. User-stories and persona-feedback each link at
least one screenshot.

G3 ACCURACY. Every client-facing number is independently recomputed (pseudo-oracle) AND
checked against at least one metamorphic relation. Any mismatch beyond a 1-cent tolerance
is a Blocker. Release gate: zero unresolved Nielsen-4 (Blocker) and zero accuracy
mismatches.

Headline metric = completion rate (personas meeting G1 / total). Counts in every report
match the files on disk; the synthesis reporter recounts them.

## Run setup

1. Run phase 0 (discover) first. All URLs and contracts come from discovery, not from
   constants in this file.
2. Create the run directory and resolve the knobs by running
   `COUNT=<users> COVERAGE=<coverage> PROFILE=<profile> FAST=<0|1> GEN_SEED=<seed> bash "${CLAUDE_SKILL_DIR}/scripts/ux-swarm-driver.sh" <RUN_DIR> <REPO_ROOT>`
   filling each variable from the options table above: the value the user passed, else the
   default (`COUNT=12 COVERAGE=standard PROFILE=mixed FAST=1`, `FAST=0` when speed is
   `thorough`, and omit `GEN_SEED` when no seed was passed so the driver picks a random one), with `RUN_DIR=docs/claude_testers/run-YYYYMMDD[-nn]`. If `run-YYYYMMDD` exists for
   today, suffix `-02`, `-03`, and so on (the unsuffixed dir is the day's first run). The
   driver creates `coverage/ harness/ evidence/ notes/ reports/` and writes
   `notes/phase-plan.json`; follow that plan.
3. If a previous run exists, read its `reports/bug-log.md` (and `coverage-report.md` where
   present) first; those findings become explicit regression targets in the agent briefs.
4. Dispatch the role agents per the roster, one wave per phase in the plan (parallel within
   a wave). The scripted-persona agent writes any data-entry or persona-generation script
   it needs under `RUN_DIR/harness/`; nothing is read from outside the plugin or the run dir.
5. Use the templates in `${CLAUDE_SKILL_DIR}/templates/` for every deliverable
   (`RESULTS-SCHEMA.md`, `bug-report.md`, `user-story.md`, `persona-feedback.md`,
   `feature-request.md`, `run-summary.md`).

No agent deletes data it did not create. The user purges test accounts; you do not delete them, because the accounts may hold data you did not create and only the user can judge what is safe to remove.
List the test accounts created (`notes/test-accounts-created.txt`) when you report back.

## Driver script

`scripts/ux-swarm-driver.sh` sets up the run directory, maps the user-supplied
env knobs to the resolved values, applies tier caps, and emits the phase plan
for the chosen tier. The skill invokes it at the start of a run; the script
does not dispatch agents (the skill does that in one parallel message). The
script is read-only with respect to the app: it writes only under `RUN_DIR`.

## Browser delegation

Phases 3 (browser walk) and 4 (fuzz) delegate all browser work to `atlas:ui-runtime-tester`
agents, one per persona or route; this skill never navigates the app itself. Each agent is a
full browser session and a full context, so that cost adds up: small tiers group several
routes per agent instead of one agent per route. The `smoke`
tier runs no browser walk. Read `references/webapp-testing-integration.md` before
dispatching them: it holds the boundary, the brief passed to each agent and the headless
fallback.

## References (loaded on demand)

- `references/discovery.md` - phase 0 (read when phase 0 starts): 0a dev URL, 0b API base,
  cartographer + live-contract probe; the `coverage/contract-snapshot.json` output.
- `references/personas.md` - persona generator contract, discovery-driven schema, profile/seed
  semantics, user-count presets.
- `references/data-entry-contract.md` - the canonical ordered API contract the scripted
  role obeys.
- `references/evidence-severity.md` - evidence requirements, Nielsen 0-4 severity, the
  bug/story/feedback template required fields.
- `references/accuracy-oracle.md` - metamorphic relations, Decimal/cents rules, the
  compare-to-displayed-number rule.
- `references/reporting.md` - deliverable shapes, completion-rate headline metric,
  count-reconciliation gate, timing rollup format.
- `references/webapp-testing-integration.md` - the browser delegation boundary
  (headless Playwright fallback included), and what atlas-ux-test
  passes down to each ui-runtime-tester agent.
- `references/roles/<role>.md` - the six folded agent prompts (see roster above).
- `scripts/ux-swarm-driver.sh` - run-directory setup and phase-plan emission
  for the chosen tier.
- `templates/` - deliverable shapes (results schema, bug report, user story, persona
  feedback, feature request, run summary).

## Reporting back

Lead with the synthesis reporter's verdict and headline completion rate, name the single
most important finding, and point to `RUN_DIR/reports/` by path. If the verdict is
INCOMPLETE, dispatch targeted agents to close the named gaps and re-run synthesis; do not
report a run as done with open gaps.

## Merged mode: dogfood (diff scope)

`dogfood [smoke] [PR number, branch, or current] [--port PORT] [--fix-budget N]` drives the branch or PR diff in a live browser: full mode repairs genuine breaks in a bounded loop, smoke mode only reports Pass, Fail or Skip per route. Procedure: `references/dogfood.md` (sub-references under `references/dogfood/`); port helper `scripts/resolve-port.sh`.

## Merged-mode reference files

- `references/dogfood/fix-loop.md`
- `references/dogfood/phases.md`
- `references/dogfood/pipeline-mode.md`
- `references/dogfood/report-template.md`
- `references/dogfood/route-and-report.md`
- `references/dogfood/smoke.md`
