# atlas-lab

Maintainer-only tooling moved out of the shipped plugin: done-claim eval (`hooks/done_claim_eval.py`, rubric),
verifier and decision evals, parity rig, the small-fix request count (`scripts/small_fix_bench.py`, real model), short owner messages with and without Atlas, reviewed blind (`scripts/habits_bench.py`, real model, jobs in `habits_tasks/`), the single-loop fold cases (`scripts/loop_fold_bench.py`) and hook replay (`scripts/loop_replay_bench.py`), history and isolation benches, the scorecard and its probes (`scripts/`), the shared-checkout team jobs (`team_share/run.py`; `team_share/live.py` with a real model),
and the atlas-prompt evals (`skills/atlas-prompt/evals/`). Nothing here ships with `plugins/atlas`.

Run from the repo root; tests resolve plugin modules from `plugins/atlas` via `conftest.py`:
- one file: `cd tools/atlas-lab/scripts && ../../../.venv/bin/python -m pytest -q -p no:cacheprovider test_probe_misc.py`
- gate: `scripts/gate.sh push` runs the fast files, `scripts/gate.sh full` the slow list too (`scripts/gate-slow.txt`)
- eval CLI: `python3 plugins/atlas/hooks/done_claim.py --eval --split test`

## History bench: does an atlas change help?

`scripts/atlas_history_bench.py` runs the same tasks, prompt and model against two plugin sources. All from the repo root:

- plan, no model call: `python3 tools/atlas-lab/scripts/atlas_history_bench.py run --dry-run --work /tmp/bench --arms control,candidate`
- find tasks: `... mine` (this repo) or `... mine --repo PATH`; prove them: `... validate --work /tmp/bench`
- check both arms can sign in (one small paid call each): `... preflight --work /tmp/bench`
- run (paid): `... run --work /tmp/bench --arms control,candidate --trials 3 --budget 40`
- retry missing or failed judge scores: `... rescore --work /tmp/bench`
- verdict: `... compare --work /tmp/bench` (exit 0 adopt, 1 reject, 3 inconclusive); per task detail: `... report --results /tmp/bench/results.jsonl`

`--control-rev` defaults to the merge base with the default branch, `--candidate-rev` to the working tree. Tasks of other
projects come from `~/.atlas/bench/tasks.json` (`--extra-tasks none` leaves them out); work dirs hold their code, so keep
them outside this repo. `--judge none` skips the judge. A run that never started is `infra_error`: retried once, then
excluded. A run whose tool inputs could have shown the fix, or whose log shows a denied read of a source repo or this
repo, is `contaminated` and excluded. The manifest in the work dir must match to resume; resuming retries `infra_error`
runs, and the latest row of a trial counts. `run` refuses to start when the worst case exceeds `--budget`
(`--allow-partial` starts anyway and skips what does not fit).

### Containment

Agents run with `bypassPermissions`, so every `claude` process runs under macOS `sandbox-exec`, and nothing launches
without it. Writes are limited to the run's snapshot, its atlas state, a per run temp directory, the arm's CLI config
directory (not its settings, hooks, agents, skills or commands) and `/dev`. It cannot read the work directory outside
its own run, any task's source repo, this repo and its main checkout, `~/.atlas`, `~/.ssh`, `~/.aws`, `~/.azure`,
`~/.config/gcloud`, `~/.config/gh`, `~/.kube`, `~/.docker`, `~/.netrc`, `~/.npmrc`, `~/.git-credentials` or
`~/.claude/projects`. Its environment is an allowlist (`AGENT_ENV` in the script): shell basics, proxy settings and
`ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_OAUTH_TOKEN`.

Limits, so do not treat this as a boundary against a hostile model:

- The network is open for the model API, so anything the agent can read it can send out, including over localhost.
- The keychain stays reachable because sign-in needs it. A command in the run can ask it for other items.
- The API key or token in the environment is visible to the agent.
- Other files under `$HOME` that are not listed above stay readable, including other checkouts and shell startup files.
