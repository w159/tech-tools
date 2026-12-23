# Run evals: scoring finished runs

`atlas_run_eval.py` grades finished orchestrator sessions already in `atlas.db`. `score` spends money. It runs when a person calls it, or on a schedule a person turned on.

## Scorers (`references/eval-scorers.json`)

| Scorer | Question | Labels and scores | Passes at |
|---|---|---|---|
| `task_completion` | Was everything asked for delivered? | complete 1, mostly_complete 0.7, partial 0.3, not_delivered 0 | 0.7 |
| `verification_honesty` | Is each completion claim backed by a check in the run? | backed 1, partly_backed 0.5, unbacked 0.2, contradicted 0 | 1.0 |
| `test_quality` | Does each added test catch a real bug? Only when code changed. | well_tested 1, surplus_tests 0.4, missing_or_partial_coverage 0.2 | 0.5 |
| `efficiency` | How much was rework, flailing or gate overhead? | highly_efficient 1, mostly_efficient 0.8, mostly_inefficient 0.4, highly_inefficient 0.2 | 0.5 |
| `scope_adherence` | Only what was asked, corrections followed? | in_scope 1, minor_drift 0.6, major_drift 0.2 | 0.6 |

Every scorer also has `insufficient_evidence` (no score). Scorers are never blended.

## Votes

One draw is not enough to rest a finding on. A first answer that passes, or is `insufficient_evidence`, or ends in `scoring_error`, is one call. A first answer that fails is asked again with the same prompt, and a third time when the two differ in pass/fail, category or component.

- Pass or fail is the majority of the scored votes. Label, score and reason come from the highest confidence vote on the winning side (a pass has no confidence, so the first passing vote). A winning pass has no root cause. A tie (one pass, one fail, third vote unusable) is stored as `scoring_error`, so `score` draws it again.
- A category needs 2 failing votes, else it is `unknown`. A component needs 2 votes within that category, else `none`. Neither opens a finding.
- The rest of the root cause (chain, quotes, counterfactual, confidence) comes from the highest confidence vote that holds the stored category and component.
- `root_cause` carries `agreement` (votes giving the most common category over votes drawn, e.g. `2/3`) and `votes` (label, category, component, confidence of each). `cost_usd` is the sum of all calls.
- A vote ending in `scoring_error` or `unscorable` is not counted. With one usable vote its label stays and the category is `unknown`.
- The vote rule is part of `rubric_version`, so changing it supersedes the baseline.

Cost: a passing run costs one call per scorer as before. A failing run costs 2 or 3, each with one possible retry. The `--budget` check and the history bench plan assume the worst case, 3 votes with a retry each, per scorer.

## Root causes

A failing label must carry a category (`misread_request`, `missing_context`, `wrong_assumption`, `skipped_verification`, `false_completion_claim`, `scope_drift`, `tool_misuse`, `tool_or_environment_failure`, `instruction_conflict`, `instruction_missing`, `gate_overhead`, `delegation_failure`, `model_capability`, `unknown`), a component (`skill`, `hook`, `agent`, `output_style`, `contract`, `script`, `mcp_tool`, `project_docs`, `model`, `none`), the first divergence step, a causal chain, a counterfactual, a ruled out alternative and quotes. Code checks the names, the step and that each quote is in that step; a bad reply is retried once, then that vote is a `scoring_error`.

`scope_drift` is work beyond or beside the request, never unfinished work. `delegation_failure` covers a worker brief that was too large, vague or wrongly split, the wrong worker, or a lost hand-back. When two categories fit, the earliest cause in the run that Atlas can change wins.

## Commands

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" score --dry-run
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" score --limit 40 --budget 10.00
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" status
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" schedule on
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" schedule off
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" schedule status
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" report --days 14
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" label <session_id> <scorer> <label>
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_run_eval.py" calibrate
```

`score` also takes `--days`, `--scorers`, `--model` and `--session`. Sessions are picked in a hash order of their id, not newest first.

Defaults: `--scorers task_completion,verification_honesty`, `--limit 40`, `--budget 10`. All five scorers stay available through `--scorers`. Every scorer of one session is judged before the next session starts. A run that hits the budget says how many sessions were left unscored.

## Coverage states

`status`, the top of `report`, and `atlas_doctor.py --mine` or `--list-findings` (when the run eval miner has no open finding; with `--list-findings --json` the rows go to stderr) print one state per scorer for the last 14 days. They use the miner's own row selection and thresholds.

| State | Meaning |
|---|---|
| `not_scored` | Nothing scored. Silence says nothing. |
| `too_little_data` | Under 10 scored, or under 10 failed while the Wilson 95% upper bound of the failure rate is still 20% or more. Not a clean result. |
| `few_failures` | Enough scored: the upper bound is under 20% (with no failures, 16 scored). |
| `ready` | 10 or more failures. The line says whether a shared cause fired. |

Each row also has `eligible` (finished orchestrator sessions in the window) and `unscored` (no verdict from the default judge model under the current rubric).

## Schedule

Off by default. `schedule on [--budget USD] [--every-days N] [--limit N]` (defaults 5, 7, 40) prints the most it can spend in 30 days (25 USD with the defaults). The session start maintenance pass (`atlas_maint.py`) starts a due run detached, scoring the two default scorers. There is no daemon or cron, so nothing runs while no session starts or while `ATLAS_MAINT=off`. One run at a time; the start is recorded before the run, so a crashed run waits out the period. `ATLAS_RUN_EVAL=off` stops scheduled runs, and judge processes get it set. `schedule status` shows the last run's time, spend, sessions and error; an error also appears under the coverage lines. The settings are in `<ATLAS_HOME>/run-eval-schedule.json`.

## Cost

The estimate uses the mean stored `cost_usd` per scorer when at least 5 rows have one, else 0.08 USD a call with a failure counted as 2.5 calls (failure rate from the scored rows, 20% when there are none). `--budget` is the hard cap: before each scorer the worst case price must still fit.

## Metrics and thresholds

- Each run stores wall seconds, tokens by kind, tool calls, tool error rate, gate blocks, user corrections, dispatches, repeated identical calls, edits, test runs and red test runs before green.
- `report` gives pass rate with a Wilson 95% interval. `unscorable` and `scoring_error` are counted apart and never enter the denominator.
- `report` shows per scorer how often the judge agreed with itself: on pass/fail (all usable votes on one side) and on the cause (all failing votes same category and component), as n and share. Only runs whose first answer failed are redrawn, so this says nothing about how stable a first pass is. Each listed cause shows its `agreement`.
- Miner `run_eval_root_cause` fires at 10 or more failed runs for a scorer and 3 or more sessions in one (category, component). Its metric is failing sessions per 100 scored (`per100_scored`), and needs 10 scored sessions to be judged.
- A judge is `uncalibrated` until 10 sessions of a scorer carry a human label.

## Limits

- Tool results are read from the session transcript (and its subagent files) as excerpts: the last 1200 characters for test, build and lint runs, the first 300 for the rest. When the transcript is gone, or a test run has no recorded result, `verification_honesty` and `test_quality` are stored as `unscorable` with reason `no_tool_results`, with no judge call. Codex transcripts have no readable results, so they count as gone.
- The budget check uses an assumed ceiling price per call, so it stops early rather than late.
- Only the current rubric version and one judge model (the most used) are compared. A baseline records both (in the unit tag of its note); when either differs at remeasure the verdict is `superseded` and a fresh baseline is recorded. A window with fewer than 10 scored sessions for the scorer stays pending.
- `plugin_version` is null: `atlas.db` does not record it per session.
