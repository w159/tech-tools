# Loop mode (atlas-orchestrate): the loop matcher

Loaded when the user says "loop until", "run repeatedly", "every N minutes", "sweep a backlog" or "recurring task".

A **loop** is a reusable, parameterized iterative workflow: a body of work plus a **cadence** that decides how it repeats. This skill does not invent a loop from scratch each time. It reads a curated library, matches the user's task to the closest loop by its `when-to-use`, presents the top candidates, then **instantiates** the chosen one by filling its inputs and dispatching it on the right cadence.

Your job is selection and instantiation, not improvisation. Push the per-loop detail into the loop files; keep this file about routing.

**Elicitation:** present the top loop candidates under `DECISION NEEDED:` at the top of the reply (numbered options, best match first, default named), then end the turn; no free-form prose question. If the chosen loop has a cadence or bound the task did not fix (interval, max iterations, dry-run threshold), fold it into the same round as a second question with concrete option values. One round total; discoverable inputs (paths, test commands, current failure count) are detected, never asked.

## The three cadences

Every loop runs on exactly one cadence. The cadence decides who drives the repetition.

The full loop library, the cadence selection rule, the current catalog by category, and
the rules for adding a new loop are documented in `references/loop-library.md`. A
scaffold for a new loop spec is in `loop-spec-template.md`. Read the reference before
adding a loop to `loops/` or when a task's cadence is not obvious.

| Cadence | Who repeats it | How you instantiate it |
|---|---|---|
| **interval** | A timer | An Atlas loop with `every`: `/atlas-loop every 5m --until '<check>' <task>`. It runs in Claude Code, omp and Pi. |
| **self-paced** | The check, after every round | An Atlas loop without an interval: `/atlas-loop --until '<check>' <task>`. The next round starts as soon as the last one ended without passing. |
| **fan-out** | Parallel subagents, once or per wave | Run as a Workflow: dispatch N independent subagents in one message, then an adversarial `atlas:verifier` pass. No timer; the "loop" is the wave plus its verification, repeated until the queue is drained. |

When in doubt: a *time-driven* poll or recurring check is **interval**; an *until-converged* refine is **self-paced**; a *breadth-first sweep* of independent items is **fan-out**.

## Atlas loops

`scripts/atlas_rounds.py` keeps one loop per session, the same in Claude Code, omp and Pi, and the card shows it. The person types `/atlas-loop ...`; you start one yourself with

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_rounds.py" start --until '<check>' [--every 5m] [--max 10] [--for 2h] [--agent <role>] "<task>"
```

and end your turn. Atlas sends each round as a turn of its own.

- **The check decides, never your word.** `--until` is a command that exits 0 only when the task is done. The script runs it after each round, and the Stop gate must have nothing open. It may look, never write: anything the git rules refuse is refused here.
- **It always ends**: met, out of rounds (`--max`, 10; 50 with an interval) or time (`--for`), or stuck (`--stall`, rounds in a row that changed neither the files nor the check: 2, or 12 with an interval; a watch without a check has none). It pauses when a turn is stopped, fails or ends on a question, and when the session closes; `/atlas-loop resume` goes on.
- **It approves nothing.** A round passes every gate an ordinary turn passes, and a push, merge or migration still needs the owner's own message.
- A timed loop with nothing to prove (a watch) needs `--max` or `--for` in place of `--until`.
- `--agent <role>` gives each round to one fresh worker, for long loops whose context would fill this session.
- A check that failed and later passed is kept as a lesson (`atlas_lessons.py`).

Claude Code and omp have a `/loop` and a `/goal` of their own. Use those only when the user names them: they judge by the transcript or a command alone, know no Stop gate and are not shared between tools. omp runs one kind at a time.

## How you run

1. **Read `loops/INDEX.md` first.** It is the compact catalog (id, category, cadence, one-line when-to-use, file). This is progressive disclosure: never preload the individual loop files; the index is enough to choose.
2. **Match the task to a loop** by its `when-to-use` line. Score on intent, not keywords: does the user's recurring/iterative need fit this loop's trigger?
3. **Present the top 1-3 candidates**, each with a one-line rationale stating why it fits and what cadence it runs on. If exactly one is an obvious fit, lead with it and name the runner-up only if it is close.
4. **Confirm the pick** (a single line is fine), then **read that one loop file** for its full steps and template.
5. **Instantiate it.** Collect the loop's declared `inputs` from the user or the environment (ask only for what you cannot discover). Then:
   - **interval / self-paced** -> fill the loop file's `/atlas-loop` line with the resolved inputs, start it with `atlas_rounds.py start` and end your turn.
   - **fan-out** -> fill the loop's Workflow shape (the per-subagent spec and the verifier pass) and dispatch the first wave.
6. **State the stop condition** before the loop starts running. Every loop must know when it is done (a met condition, a drained queue, a green check, or an explicit iteration cap). A loop with no stop condition is a defect.

## No-args behavior

If this skill is invoked with **no task** (bare invocation, or "what loops do you have"), do not guess. Read `loops/INDEX.md` and **list the available loops grouped by category**, one line each (id - when-to-use - cadence). Close with a prompt: "Name a task and I will match it to a loop." Do not instantiate anything.

## Instantiation rules

- **Inputs are explicit.** Each loop file declares an `inputs` list in its frontmatter. Resolve every input before running. Prefer discovery (read the repo, the manifest, the failing command) over asking; ask only for genuinely unknowable values (a target URL, an interval preference, a budget).
- **Interval choice is deliberate.** Pick the cadence interval from the task tempo, not a default. A deploy poll is minutes; a backlog sweep that hammers an API needs a longer gap or rate awareness. State the interval and why.
- **Fan-out stays bounded.** Cap concurrent subagents (~4-6 in flight) and close a wave with a test run where a test can express the check, and with an independent verifier where none can, before spawning dependents. For parallel items reuse the atlas squad (`atlas:explorer`, `atlas:implementer`, `atlas:verifier`, etc.) rather than generic agents when the work is code.
- **Destructive loops gate.** If the chosen loop writes files, runs a migration, pushes, opens a PR, sends a message, or writes to a shared system, surface the blast radius and stop for approval before the first mutating iteration. Read-only loops (status polls, discovery sweeps) may run freely.
- **Do not simulate the timer or the rounds yourself.** Once the loop has started, end your turn: Atlas owns the cadence. In a run that ends with its turn (`-p`, print mode) no loop can run: work in the current turn up to the stop condition or a cap, and say so.

## Composing and extending

- A loop file is a template, not a cage. If the best-fit loop is 80% right, instantiate it and note the one deviation rather than forcing a worse match.
- If no loop fits, say so plainly, then offer the closest one as a starting point or propose a new loop (a new `loops/<id>.md` following the existing frontmatter shape: `id`, `name`, `category`, `cadence`, `inputs`). The `<id>` must be a filesystem-safe slug (lowercase, only `a-z 0-9 - _`; no colon, slash, or space - see the slug rule in `${CLAUDE_PLUGIN_ROOT}/skills/atlas-orchestrate/references/docs-ssot.md` "Naming conventions"), or the repo cannot be checked out on Windows. Adding a loop means adding its row to `loops/INDEX.md` too.
- Loops compose: a `fan-out` sweep can feed a `self-paced` refine on the survivors. When you chain loops, name the handoff (what the first loop produces, what the second consumes).

## First move

Read `loops/INDEX.md`. If the user named a task, match and present the top candidates. If they did not, list the library grouped by category and ask for a task.

## Loop files

`loops/INDEX.md` indexes the library. Each loop is one file in `loops/`; read the one you matched. SKILL.md names every loop file.
