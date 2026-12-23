# Agent evals: scores, root causes and change verdicts

How Atlas measures whether its agents did the job, why they failed, and whether a change to
Atlas helps. The per-prompt loop in [quality-loop.md](quality-loop.md) is separate: it reads test
output on every Stop and calls no model.

| Part | Source | Ships | Spends money |
|---|---|---|---|
| Score real runs | `plugins/atlas/scripts/atlas_run_eval.py`, `atlas_judge.py`, `references/eval-scorers.json` | yes | `score`, run by a person or by a schedule a person turned on |
| Root cause findings | `mine_run_eval_root_cause` in `doctor_miners.py`, used by `atlas-doctor` | yes | no |
| Benchmark a change | `tools/atlas-lab/scripts/atlas_history_bench.py`, `bench_projects.py`, `bench_task_mining.py`, `bench_verdict.py` | no, maintainer only | `run`, `rescore`, `preflight` |

No judge call starts unless a person runs `score` or has run `schedule on`. Commands, scorers, labels and thresholds are in
`plugins/atlas/skills/atlas-doctor/references/run-evals.md`; the benchmark commands are in
`tools/atlas-lab/README.md`.

## The loop

1. **Score.** Each finished run is graded by up to five scorers. A scorer asks one question and picks
   a label; the label has a fixed score and the scorer has a pass mark. Scores are never blended,
   because a good axis would hide a bad one.
2. **Explain.** A failing score must carry a root cause: category, component, the step where the run
   first went wrong, the causal chain, causes ruled out, the Atlas change that would have prevented
   it, and quotes. Code checks every quote against the named step. A reply that fails the check is
   retried once, then stored as `scoring_error`. A failing first answer is judged 2 or 3 times in
   total: the third call runs only when the first two differ on pass or fail, category or component.
   Pass or fail goes to the majority of usable answers, and a tie is a `scoring_error`. A cause needs
   2 matching votes, otherwise it is `unknown` and never opens a finding. `report` shows how often the
   judge agreed with itself. A passing or `unscorable` first answer is not repeated.
3. **Aggregate.** `atlas-doctor` opens a finding when a scorer has 10 or more failed runs and at least
   3 sessions share one cause. One odd run does not cause a patch.
   When there is no finding, `atlas-doctor` and `atlas_run_eval.py status` say why, per scorer:
   `not_scored`, `too_little_data`, or `few_failures` (enough was scored to show that failures are
   rare: the upper bound of the failure rate is below 20%). Only the last one is a good result.
4. **Change.** The owner accepts or rejects the finding. The baseline is recorded before the edit.
5. **Prove.** In this repo, the change is benchmarked as `candidate` against `control`. Everywhere,
   `atlas-doctor --remeasure` compares the failure rate before and after.

## Enough data to reach a verdict

A default `score` run grades up to 40 sessions on two questions, `task_completion` and
`verification_honesty`, with a hard cap of USD 10. The dry run prints the expected cost. If 1 run in 4
fails, 40 sessions give the 10 failures a finding needs; a lower failure rate needs more sessions.

`schedule on` scores regularly through the existing background maintenance pass (default: every 7 days,
USD 5, 40 sessions) and prints the most it can spend in 30 days. It is off by default.
`schedule status` shows the last run, its spend and any error. `ATLAS_RUN_EVAL=off` stops it.

## Rules that keep the numbers honest

- Missing is never zero. `unscorable` and `scoring_error` are counted apart, outside the denominator.
- When a transcript is gone, `verification_honesty` and `test_quality` are not scored: an unseen test
  result is not an unbacked claim.
- A changed rubric, voting rule or judge model makes a comparison `superseded`, not `improved`. The judge is pinned
  to a full model id for the same reason.
- A judge is `uncalibrated` until 10 human labels exist for that scorer (`label`, then `calibrate`,
  which reports agreement and Cohen's kappa).
- In the benchmark, tests decide `resolved`. The judge explains; it cannot raise the result.

## Benchmark verdict

Control and candidate run the same tasks, prompt, model and judge, and differ only in the plugin
source. The interval is a bootstrap over tasks, because repetitions of one task are not independent.
Areas weigh equally, so many tasks in one area cannot hide a loss in another.

| Verdict | When |
|---|---|
| `reject` | the resolved rate is worse overall, or in one area with at least 3 paired tasks (upper bound below 0), or a task went from always solved to never solved |
| `adopt` | not rejected, enough data, full coverage, lower bound above -0.05, and either a real gain in solved tasks or a real cost saving |
| `inconclusive` | anything else; the report names the reason and the interval half-width, which shows how small an effect the run could detect |

Enough data means at least 10 paired tasks, at least 3 repetitions, and at most 20% of runs excluded in
either arm. A run that timed out has no recorded cost, so the cost saving must hold in the worst case:
the candidate's unknown costs count as the per-run cap and the control's as 0.

Full coverage means at least 3 paired tasks each in frontend, database, and backend or Atlas core, at
least 3 feature tasks, and at least 2 repos. Without it a good result is
`inconclusive: narrow_coverage`, and the report names the areas it does hold for.

Tasks from other projects live only in `~/.atlas/bench/tasks.json`. This repo has a public remote, so
no other project's name, code or commit text belongs in it.

Every benchmark agent runs under `sandbox-exec` with an allowlisted environment. It cannot read the
source repos, SSH keys or cloud logins, and can write only in its own run directories. The network stays
open for the model API, and the keychain stays reachable for sign-in.

## Where the design comes from

Read on 2026-12-23:
- Warp, [How to eval your coding agents](https://www.warp.dev/blog/how-to-eval-your-coding-agents): real
  tasks from merged work, a pinned start state, static checks plus a judge, control against variant.
- Warp docs, [Scorers](https://docs.warp.dev/factories/measure-and-improve/scorers/) and
  [Self-improvement](https://docs.warp.dev/factories/measure-and-improve/self-improvement/): labels with
  fixed scores, pass marks, and grouping failures before proposing a change.
- Warp docs, [Benchmarks](https://docs.warp.dev/factories/benchmarks/): one changed setting, the same
  judge, repetitions, and a scoring error is not a failure.
- Anthropic, [How the Claude Code team does code review](https://claude.dev/blog/solving-code-review-at-anthropic/):
  keep a change only when the score on past cases goes up.

Atlas adds what those pages leave open: the root cause record with checked quotes, judge calibration,
intervals, the per-area regression rule and the coverage rule. The X post on `/eval-builder` that the
Warp article links could not be read.

## Limits

- The task set only shows large effects. Expect `inconclusive` for small changes.
- A category such as `delegation_failure` is the judge's opinion with evidence, not a proven cause.
  Repeated judging of one real run gave different causes during testing, so a finding is a lead to
  check, not proof. The benchmark or the remeasure is the proof.
- Codex sessions have no readable tool results, so two scorers skip them.
