# Changelog

## 19.10.0 - 2026-12-31: a statusline you set up yourself on Pi, and honest costs

### Added
- Pi: `/atlas-settings` sets up the statusline with a live preview: rows, order, place, icon, colors and animation of every item, what gives way in a narrow window, eight ready-made layouts and your own buttons. The two-column grid (meters beside the session and each provider) keeps all its rows before anything was used, and `Classic` is the older statusline with its emoji and heat bars. It also gives Bratty and Pi one of Bratty's 68 themes or your own, and changes Bratty's font, mouse, clipboard and other settings. The old Bratty config is kept as `config.before-atlas`.
- Pi: `atlas_ask` asks in a dialog with buttons.

### Fixed
- Pi: no cost is shown while the model in use belongs to a plan. On a billed model only billed usage counts, also after a change of model or account, and an unknown price says so.
- Pi: an answer you click counts as your approval the first time. The gates refused it until you typed it.
- Pi: a subagent brief that names lean-ctx is no longer refused for not naming `ToolSearch`, which Pi does not have, and the refusals name tools and calls Pi has.
- The Stop gate no longer sends back a reply that asks `DECISION NEEDED:`, or ends while a job or an agent still runs, over a header ahead of the phase ledger. `done` is held as before.
- Pi: the update notice gives `pi update git:github.com/w159/tech-tools` in place of the Claude Code command.
- `atlas-doctor --fix`: renaming a file or folder under `docs/` no longer replaces its plain name (`img`, `BACKLOG`) in code and prose across the project, leaves another file of the same name alone, and corrects the links inside a file that changes folder. A folder named `img` keeps its name.
- `atlas-doctor`: the finding on low verifier coverage closes when no recent run dispatched an implementer.

## 19.9.0 - 2026-12-30: a badge for everything that happens on Pi

### Changed
- Pi: every line of the conversation opens with a badge, a glyph and a name of its own and a color, all equally wide. Phases are full fills; steps, gates, checks, agents, notes and replies are tints or fills of their own. The calls between two remarks are one line for each kind, with the results as pills; a click opens a line, a step or the parts.
- Pi's default theme uses Atlas's own green, amber, red and blue.

### Added
- `atlas-doctor` warns when Ollama runs but lacks the model Atlas asks to classify prompts (`decision-model`). Until now it fell back to its code rules without a word.

### Fixed
- Pi: everything folded opens on a click, to its last word. A tool without a drawing of its own (`ctx_execute`, MCP tools) shows its arguments and its whole output, wrapped in place of cut, and the cards of a refused reply and of a loop's round open too.
- Pi: a word that exactly filled a line left a space at the start of the next line, or an empty line.
- `Optimize` on Pi only polished the wording: it was told not to name a file that was not in the draft. It now writes a finished prompt by the owner's prompt optimizer rules: outcome first, no blanks to fill in, assumptions in plain sight, a way to tell that it is done. Atlas finds files whose names share words with the draft, on your machine, and sends up to 25 of the names along, so the prompt can say where to start; no file is opened. In a git project you are told when the prompt names a path that does not exist. Still one call, about 1 to 6 seconds and at most about 2 cents with Opus 5.6. Your first words also survive a failed second round, and `/optimize <request>` during a run starts on the new request.
- Pi: with its MCP support off no tool can reach claude-mem, and the gates still asked for the search, so no edit went through.
- Pi: a remark above its calls was cut after five lines.
- Pi: a failed agent vanished when another one of its role came back well; a refusal by the git, fallow or claude-mem gate looked like a failed command; names like `__init__` lost their marks in a remark.
- The Stop gate can re-run a test command with plain variables in front, such as `NO_COLOR=1 pytest -q` or `env -u CI bun test`, and sets them for that run. `PATH`, `PYTHONPATH`, tokens and other variables are still refused.
- Pi drops no plain text of a session start or prompt hook any more. The model gets it, and a warning of the doctor is also shown to you.

## 19.8.0 - 2026-12-30: a clean conversation on Pi, and Optimize always at hand

### Changed
- `Optimize` is the first button under the prompt on Pi and always there, not only from 50 characters on. After a rewrite the same button says `Undo optimize`, and once you changed the new words `My first words` brings yours back. With nothing or one word typed it says what it needs. When the model fails, refuses, or leaves out a file, a link or most of a long paste, your words stay and it says why. Also `/optimize <request>`.
- A finished request on Pi is one line above the answer: what was read, run and edited, and how the checks went. While Atlas works, the calls between two remarks are one such line under the remark, and older ones gather above it. Blue is looking, violet is changing, teal is another agent, grey is routine, and green, amber and red are only for how it went. Click a line for the steps, a step for all of it.
- A failure on Pi says why in up to three lines while it is the last thing that happened, and is gone once the same thing worked, also later in the request. A check that still fails stays red. Nothing found, a program that is not installed and a request you stopped are no longer called failures.
- A check on Pi is told as it was: amber `Tests: result unclear` when a pipe or a loop hides how it went, `No tests ran`, and grey `5 tests passed before the last edit` once the code changed after it. The results of mocha, Go, Playwright and unittest are read too.
- The row above the prompt on Pi says what runs in words (`Running the tests`), once. The model's thinking, its remarks between steps and replaced replies fold away with the work, except a question or a warning to you; ctrl+t brings thinking back, `ATLAS_PI_THINKING=on` keeps it.
- Every option of a question on Pi has a button in windows of any width, and a reply that says `DECISION NEEDED` gets them without a question mark. A numbered list beside a question that asks for no choice no longer does.

### Added
- Home on Pi shows which Atlas version runs. When `pi update` brought a newer one while Pi was open, `Load Atlas <version>` above the prompt loads it.

### Fixed
- After `/reload`, `/new` or `/resume` in one Pi, the background behind a dialog stayed bright and a lit button could stay lit.

## 19.7.0 - 2026-12-29: Optimize your prompt, and one line of pills for tool calls on Pi

### Added
- `Optimize` on Pi, right of `Hide panel`: once the prompt has 50 characters, a click has the model in use rewrite it in place. Nothing is sent, undo brings yours back, and what you type meanwhile is kept. Off: `ATLAS_PI_OPTIMIZE=off`.
- Buttons above the prompt on Pi for the work at hand: pick up tasks an earlier session left open, review the changes or the last commit, write its missing tests, refactor its longest file.
- Background jobs on Pi (`bg_run`, `bg_delegate`, Fusion) show while they run: name, time and the last line printed, in the side panel, the Activity tab and `/atlas-agents`, where you can read the output as it comes.

### Changed
- Tool calls on Pi fold into one line of colored pills between two replies: what was read, run and edited, the plan, and the test result. Click the line for the steps, a step for all of it. Commands show without folders, redirects and long paths, scripts without their code.
- A failure or a held back call on Pi says why while it is the last thing that happened, and stays as a count until the same thing worked. A narrow window drops other pills first. Tests count as passed only when nothing in the command could hide a failure.
- Agents on Pi show their result as a pill, without the brief or Markdown marks. The phase label has a color for finding out, making and proving. The empty "Thinking..." lines are gone.
- MCP calls on Pi are pills like any other step, named by the tool they reach. "Atlas sent the reply back" is one line: a pill and the first thing it wants. `ctrl+o` shows the rest.
- The buttons above the prompt on Pi are there whenever Atlas is at rest. They used to vanish when nothing was urgent.
- `Bump and release` also shows for uncommitted changes, finds changelogs outside the top folder, names the ones the last release wrote in, and asks before it pushes to a protected branch, tags or publishes.

### Fixed
- `ATLAS_TMUX_BIN=off` makes Atlas look for tmux on `PATH` only.
- Pi no longer says "Paused" and "Nothing runs now" while a background job runs. It says "Running in the background", with the job's clock.
- `Ask my model` in `/atlas-learn` failed with HTTP 400 on models that refuse a request with thinking turned off. It now asks for low thinking.

## 19.6.0 - 2026-12-29: Atlas owns the outcome

### Changed
- Atlas takes your message as the outcome you want: before the first edit it lists what must exist when you would call it finished (your words, the project's own rules, the same fault in sibling places, stored data, docs, a test), uses the result the way you would, and settles small open details itself. It asks only when a wrong guess is expensive or hard to take back. Blind reviewers, one real model, four jobs: a draft got 8.3 of 10 against 7.1 for the Atlas before it, on jobs that were new to it. The released wording got 7.8 against 6.7 for 19.4.4 on the same jobs, better in all 8 reviews ([audit](../../docs/audits/2026-12-29_duet-habits/README.md)). It is slower: in the two rounds where both ran, about seven times as long as no Atlas (52 and 57 minutes a job against 7 and 8).
- The verifier attacks the finished change against your own words, most serious first, instead of confirming one claim. It rejects only for faults you would meet, and one job gets at most three verifiers.
- The closing message says what is true now, what behaves differently and what is yours to do. It leaves out gates, phases and setup, and no longer asks whether to commit work you did not ask to commit.

### Fixed
- The test gate no longer locks up: a newer failing run replaces the old one, a reason that does not fit is told right after the run, and the refusal shows the failure it compared with. A reason accepted for one failure does not cover a later, different one, and a check renamed at that step needs its own failing run. Before, one of six jobs with a real model ended there with nothing delivered.
- The results of Node's built-in test runner are read, so such a project can reach `done`.
- The rule on names in `docs/` judges only files named since the session started, not your own older ones.
- A verifier that rejects may finish with a failing run as its evidence, and its instructions hold the form of its report, so the first one is no longer sent back.

### Added
- Bench (repo): `tools/atlas-lab/scripts/habits_bench.py` runs the same short messages in the real Claude Code or Pi without Atlas, with a page of rules and with any Atlas version, checks the results with tests the agent never saw, and has them reviewed blind.

## 19.5.0 - 2026-12-29: a tmux team works in your checkout

### Changed
- A tmux team works in your checkout instead of a copy and a branch per editor. The first member to edit a file holds it, and a peer gets it once the holder has finished or has left it alone for 10 seconds. Two members adding to one file, a real model, two runs: 5 of 5 checks passed both times, against 2 of 5 and a branch left to merge by hand before ([audit](../../docs/audits/2026-12-29_shared-checkout-teams.md)). `ATLAS_ISOLATION=worktree` brings the copies back.
- The verifier of a team checks everyone's work together: in 12 of 13 scripted jobs it saw the finished result pass, against 2 of 13 when it started before the branches were merged.

### Added
- `atlas_mux.py lease --team T [--path P --wait S]` lists who holds which file, or waits for one.
- In a team seat, `git stash`, `reset --hard`, `clean -f`, `checkout`, `switch` and `restore` are refused when they would throw away a peer's or your unsaved work.

### Fixed
- tmux is found when the app was opened without a shell `PATH`, such as from the Dock: `ATLAS_TMUX_BIN`, then the usual install folders. Before, such a team ran without tmux.
- The README's team preview command works again: it was refused because both editors shared one task.

## 19.4.4 - 2026-12-29: a new interface on Pi, and Atlas learns how each project works

### Added
- What Atlas learns now changes what it does in a project (`atlas_habits.py`): the session starts with the project's own checks and says when to run which by how long they take, the phase gate names its test command, a commit that leaves out a file that usually changes too is told, and on Pi a test, lint or language program that this machine does not have is started the way that works.
- A failure of the machine, or one that two projects had, gets one rule for all projects. In the real Pi, a project opened for the first time made a mistake another project had made in 0 of 10 sessions; without this it was 10 of 10 (scripted model that ignores advice). Until a second project has it, others see a hash.
- Quick buttons on Pi follow the moment and what you do (`atlas_moves.py`): what you use at a moment comes first, what you never use rests, a request you typed three times becomes a button, and what you keep adding to a button's words is added for you. New ones: resolve conflicts, update the files that usually go along, the full check, push.
- `atlas_learn.py off|on checks|along|correct|buttons`, and `drop` or `undo` for a learned button or a rule for all projects (`e:<id>`).

### Changed
- Pi has a new interface. A side panel holds the facts (state, plan, agents, changes and whether they are checked, screenshots of the work, usage), one row says what happens this second, each tool call takes one line, and the buttons follow how the turn ended: the answers a reply offers, a way out of an error, or the next move. 19 widgets that repeated each other are gone; what they said is in the panel or one click away. Six blind critics chose it over 19.3.0 in every moment (7.1 to 7.9 against 2.9 to 3.6).
- Atlas's screens on Pi (home, commands, quick actions, proof, agents, learning, board) share one frame, close with a click and print no keys. Narrow windows, light themes, tmux, `NO_COLOR` and plain ASCII have their own layouts.
- `ATLAS_CARD=off` closes the side panel on Pi, `ATLAS_GLYPHS` chooses round buttons and icons, `ATLAS_PI_THEME=off` leaves Pi's colors alone, and `ATLAS_PI_PROGRESS=on` shows the plan in the terminal's own progress bar.

### Fixed
- A hook started by a test with `ATLAS_ANALYTICS_TEST=1` started a detached usage sender at session start, which now and then broke the test.
- A finished team stayed open for good when tmux did not record its panes' time of death, as it does on a busy machine.
- A program that only prints "x: command not found" and goes on no longer counts as a command that cannot run.

### Security
- Orders about what was learned are taken only from a click, which Pi signs, or from a terminal with no agent above it.

## 19.4.1 - 2026-12-29: the doctor stops counting gate refusals as failures

### Fixed
- The doctor no longer counts phase gate refusals (`DENY (phase gate) - ...`) as tool failures. Before, they put `atlas:explorer` and `atlas:verifier` at a 44% and 50% error rate. Maintenance corrects rows already stored.

## 19.4.0 - 2026-12-29: one prompt, built, used and looked at before you get it

### Added
- Build loop (`atlas-orchestrate/references/build-loop.md`): how Atlas makes a new app, page, game, tool or report from one prompt. Decide what it is, build it whole, use it like its owner, look at screenshots, fix, one independent check, deliver from a clean folder. Modelled on what Claude Duet was seen to do with the same prompts.
- The card shows `Looks`: how many screenshots of the work there are and what the newest one shows. The board gives its path.

### Changed
- A folder without source code no longer needs a failing test before its first file. Before, the phase gate refused the first complete version of every new app. High effort still asks for your go-ahead, and an independent verifier still closes the work.

### Fixed
- On omp the plan now shows on the card, and on the board the gates read, in a project without a `docs/` folder. Before, a new project showed no steps, and its first verifier was refused for having no board plan.

## 19.3.0 - 2026-12-29: rules that Atlas learns and tests by itself

### Added
- Learning loop: a command that cannot run in two sessions becomes a one-line rule. Half of the sessions start with it, and it is kept or dropped by the result. A dropped rule is written another way, and ways that worked before are drawn more often. In the real Pi with a scripted model that repeats one mistake: 30 of 30 sessions before, 45 of 150 with the loop. `ATLAS_LEARN=off` stops it.
- `/atlas-learn` on Pi (`ctrl+alt+l`, or a click on the rules in the footer): rules with their counts, failures, how it learns, and buttons to keep, pause, drop, try again, undo, write a rule or ask your model for one. `ATLAS_PI_LEARN=off` leaves the screen out.
- A mark in Pi's `/tree` on the reply whose checks passed.

### Changed
- A contract reminder no longer graduates on prompts that changed no code. Before, five of them were enough.
- The gate runs Pi's tests one process per file, four at a time: 14 s instead of 45 s.

### Fixed
- On Pi a hook that rewrote an agent's brief put it into a `resume` call too, and the resume was refused.
- Pi's tests find the installed Pi instead of one version's path.
- A hook test no longer adds a row to this project's own quality record.

### Security
- The git guard refuses an agent's writes to the learning record and the commands that are the owner's.

## 19.2.0 - 2026-12-28: silent failures, and a git guard that follows the command

### Added
- Doctor check `pi-install`: warns when Pi's own copy of the plugin has another version, and names the update command.

### Fixed
- The design check and the standards reminder skipped files directly in a folder on Python before 3.13: `src/**/*.css` missed `src/a.css`. Both now use `atlas_paths.glob_match`, which works the same on every version.
- The self-fix scheduler failed on every run once the folder the dashboard was started in had been deleted. It now moves to the home folder, and a failed run logs the full traceback.
- On Pi the Stop gate said nothing was running while `bg_run` jobs ran. Pi now sends its running jobs as `background_tasks`.
- A team left behind by another session no longer holds this session's phase gate. Before, one dead team kept every session in the project at `implement`, and no verifier could start.
- A passing `bun test` counts as the green run of the named check. Before, its summary was not understood, so the phase gate stayed at `implement`.
- A check named at `implement`, as for a second fix in one session, gets its failing run credited there. Before, only the `test` phase took one, so the phase gate could never leave `implement`.
- `spawn-team` without a class or effort, or with an unknown one, no longer crashes the phase gate. A crash there switched the gate off for that call.
- On Pi a hook that crashes, times out or answers with unreadable text leaves a row in the hook fault log, which the doctor reads. The call still goes through.
- The git guard judges `cd <repo> && git ...` by the repo named. Before, a commit in a scratch repo was refused, and a commit on another repo's protected branch was let through. Where the shell could still move elsewhere, the session's folder decides, as before.
- The git guard follows the branch switches in a command: `switch`, `checkout`, `-`, `symbolic-ref` and `worktree add`. Before, `git switch main && git commit` on a feature branch was let through. Steps joined by `;` or `||` may fail, so every branch they name is judged; a name only the shell knows, as in `git switch $B`, is refused for a commit in the same command when the default branch is protected.
- The git guard refuses a forced reset of a protected branch: `git switch -C main`, `git checkout -B main` and `git branch -f main`.
- Sessions run in a temp folder no longer count in the doctor's friction and tool error rates.
- Telemetry counts Pi sessions as `session.pi`; they were counted as omp. Until the server is redeployed with the new key list it drops this one key and keeps the rest.

## 19.1.1 - 2026-12-28: fewer needless refusals

### Changed
- `atlas_phase.py status` no longer asks for an `advance` call when a phase is met (atlas): the hooks move the ledger at the next edit or reply.
- Atlas tells the lead the steps before its first code edit at session start (atlas): recall, read, `record-plan`, failing test. Since 19.0 the lead edits files itself and learned these steps from one refused edit after another. `ATLAS_PHASE_GATE=off` leaves the text out.
- A verifier's sign-off counts when it is one command of a longer line (atlas). Before, `cd X && python3 .../atlas_finding.py ...` was not credited, so finished and checked work stayed blocked.
- The reply style tells the lead to run only the tests a change can affect while it works, the full suite once before the commit, and anything over 30 seconds in the background.

### Fixed
- Showing a file with `cat`, `head`, `tail` or `sed -n` counts as reading it for the phase gate, and a failure reason is matched against the last 200 lines of the failing run instead of 40, so the first of several failures can be named (atlas). Both cost extra requests before.
- The phase gate lets the lead write the failing test at the `test` phase (atlas). Before, it asked for a failing test and refused the edit that writes it. Product code still opens only after a failing run.
- The transcript guard refused every command with `xargs` in it. It now refuses `xargs` only when the command mentions the session files or their folders and what it starts can write.
- On Pi a failing test run counts for the phase gate also when another package, such as pi-lens, adds notes below its output. Before, the run was not credited and the fix was refused until a later run came out clean.
- `atlas_git.py allow` finds the session on Pi, so the owner's go-ahead for `main` counts there without `--session`.

### Security
- SHA1 used for session ids is marked as not for security; the ids do not change.

## 19.1.0 - 2026-12-28: the Pi UI

### Added
- Atlas terminal UI on Pi (atlas): an Atlas footer, cards for Stop gate refusals and agent calls, and the phase in the working row and title. Each has an `ATLAS_PI_FOOTER`, `ATLAS_PI_CARDS` or `ATLAS_PI_WORKING` off switch.
- Output truncation on Pi (atlas): large tool results are cut for the model and saved whole to a private file, while the hooks still read all of it (up to 4,000,000 characters). `ATLAS_PI_TRUNCATE=off` turns it off.
- Contract on Pi (atlas): SessionStart runs again after a compaction, prompt sections that would be lost are put back, and the footer says when a reply opens without its header or names another phase than the ledger.
- Agents screen on Pi (atlas): `/atlas-agents` or `ctrl+alt+w` lists running, unfinished and recent `atlas_agent` runs, shows their brief and output, stops one, and prepares a resume. `ATLAS_PI_AGENTS_SCREEN=off` turns it off.
- `%` autocomplete on Pi (atlas) for agents, unfinished runs, live teams and open findings. `ATLAS_PI_AUTOCOMPLETE=off` turns it off.
- The local gate typechecks `pi/` against the installed Pi (step `tsc-pi`).

### Changed
- Pi uses the card and board that Claude Code and omp have (atlas), in place of the band, panel overlay and team panel tried on Pi before this release. The card starts folded; `/atlas`, `ctrl+alt+a` or a click on `Details` opens the board. `ATLAS_CARD=off` removes the card, and a running `/atlas-loop` is then named in the footer.

### Fixed
- Gates beside other Pi packages (atlas, security): a push or other refused command is now also stopped in `bg_run`, `exec_command`, a `workflow` script's `shell("...")`, and inside agents started by pi-subagents or pi-extensible-workflows. Before, a foreground pi-subagents agent ran without any gate.
- Agents screen on Pi (atlas) is drawn in a box, so the transcript behind no longer runs into its text; `%` completion shows the whole description of agents that write it over several lines.
- Agents run by another Pi package (atlas) no longer replace the lead's session id, get the Atlas style or meet the Stop gate.
- Tests run through context-mode on Pi (atlas): `ctx_execute` and `ctx_batch` now reach the hooks under the names they know, so a run there counts for the phase ledger as in Claude Code.
- Owner approval transcript (atlas, security): the guard now refuses writes whose target the shell works out, such as `> $(echo <transcript>)` or `<transcript> | while read f; do echo y >> $f`. Plain reads redirected to another file (`sed -n 1,5p`, `cut`, `{ grep ...; }`) are no longer refused.
- Inline-operation limit on Pi (atlas): a codemode script counts as one operation, not one per nested call. Every nested call still meets every safety gate.
- `atlas_agent` on Pi (armada, atlas): a finished run cannot be resumed again, `resume` with `task` or `agent` is an error, looking up runs no longer deletes old ones, a report that cannot be saved is still returned, a bad `ATLAS_PI_AGENT_TIMEOUT_S` falls back to the default, long error output keeps its start, and a Pi that ignores a stop signal is not left running.
- `/armada-config` on Pi (armada): a bad codemode value names the valid ones, and a secret is never asked for outside the masked terminal prompt.
- Lesson trials (atlas): unsaved Pi sessions, and work done in an earlier run of a resumed session, now count.
- Todo widget on Pi (atlas): a row with emoji no longer runs up to two cells past its width while the highlight moves over it.
- Footer on Pi (atlas): a failed render says so, and a header warning still shows when another extension replaces the footer.
- Owner approval (atlas, all harnesses): a `yes` to a `DECISION NEEDED:` option written "Yes, commit and push on `main` (default)." now counts. Before, the leading "Yes," or the removed `(default)` marker kept the option from being read as a question, so `atlas_git.py allow main`, commit and push stayed refused. Only the chosen or default numbered option loses a leading "Yes,". A `yes` also no longer approves text inside a double quote or `~~~` fence that spans lines, or an indented wrapped line of a non-default option.
- Phase gate (atlas): a session nobody classified that changed no code may say `done` after research. Before, a question, a commit review or a docs edit was asked for a failing test, a plan and a verifier. Code changed by an edit tool, or through the shell in the session's git repository (uncommitted, committed, deleted or stashed, in any of its worktrees), still needs the full path and holds the session to it; an edit after such an ending reopens the full path without a `reclass` call. Not seen: shell-written code outside git, in ignored files, in another repository, or in a detached commit whose worktree is gone (`docs/architecture/phase-gates.md`).
- Doctor (atlas): `enforcement-rates` no longer counts native Grep and Glob calls the hook itself allowed because lean-ctx was not configured then. Setting lean-ctx up later turned those old calls into a false "gates are INERT" failure.
- Doctor (atlas): a finding marked `verified` reopens when it still fires 14 days after its fix and its verdict, or has no date, as an `applied` one already did; `--set-status <id> verified` now records the date. Rejected and wontfix findings stay closed.

## 19.0.1 - 2026-12-26: the Stop gate stays on in omp

### Fixed
- omp after a refused Stop (atlas): omp's own retry was taken for a new prompt, so it opened a run that was not marked as orchestrating, and from the second try on the Stop gate checked only the phase header and delegation. The retry now goes on with the same run, and all conditions stay on. The run history shows one run with all its refusals where it showed one per retry, and the prompt hooks no longer run on the refusal's text.
- omp's advisor gate (atlas) counted its three refusals anew at each retry, so an open advisor item could be refused without end. The count now starts again only at a new prompt.
- The Stop bridge (atlas) lets go after 8 refusals in a row for one prompt, the limit Claude Code has. The gate's own limit per condition (`ATLAS_GATE_BLOCK_LOOP`) comes first.

## 19.0.0 - 2026-12-26: one main agent loop

### Changed
- One main agent loop is the default (atlas). The main agent reads, plans, edits, tests and updates docs itself, with no limit on inline work. Nine of the eleven agents (explorer, planner, implementer, test-engineer, runner, db-prober, docs-auditor, docs-curator, completeness-critic) are now methods it loads when a step needs one. `atlas:verifier` stays a separate call after a code change, and `atlas:ui-runtime-tester` stays for pages in a browser. On ten small real-model cases no folded role lost a hidden check; a fix took 57% fewer tokens than the old team flow, a build 52% fewer ([numbers and limits](../../docs/audits/2026-12-25_atlas-19.0.0-single-loop/README.md)).
- Any other subagent needs a reason in its brief (atlas): `WHY: parallel` (starts a tmux team, one seat per slice), `context`, `check` or `asked`. A brief without one is sent back once with the path of the method. Teams, crews and every agent file still work.
- Stop condition (m) (atlas) asks for a check instead of a dispatch: a green test the gate re-runs, or one `atlas:verifier`. Every other phase gate and Stop condition is unchanged.
- Same rules on Claude Code, omp and Pi (atlas). omp's own delegation stop runs only in team mode.
- Work routed as high effort asks for your go-ahead once, before the first edit (atlas, main loop). In team mode the first high-effort dispatch still triggers it.

### Added
- `ATLAS_MODE=team` (atlas) brings back the team-first rules of 18.x. `ATLAS_MODE=solo` is the loop plus its lighter test-run credit. Both are on the Command Center Settings page.
- One note per run when the conversation passes 120,000 tokens (atlas), with what to move out of it; `ATLAS_LOOP_CONTEXT_AT` changes the size, 0 turns it off.
- `loop` in `contracts/scope-matrix.json` (atlas) holds the verdict and its evidence per role; `atlas_resolve.py` prints `loop.self` and `loop.after`. The methods in `skills/atlas-orchestrate/references/procedures/` are generated from the agent files by `atlas_procedures.py`, and a test fails when they differ.

### Fixed
- A second task in one session now meets the same checks as the first (atlas, main loop). Before, the phase record stayed at `done`, so code after the first finished task needed no failing test and no verifier. A thanks or a question after `done` still costs nothing.
- A subagent call that a hook refused no longer counts as the check of a code change at Stop (atlas).
- `atlas-review` starts its reviewers as `atlas:explorer` seats; it named generic agents, which the dispatch hook refuses.

## 18.13.0 - 2026-12-26: one card and one board in Pi, omp and Claude Code, and loops

### Added
- Loops by goal and by time: `/atlas-loop --until '<command>' <task>` and `/atlas-loop every 5m ...` in Pi, omp and Claude Code, on one engine (`scripts/atlas_rounds.py`). Atlas runs the check itself after each round. A loop ends when the check passes and the Stop gate has nothing open, when its rounds or its time are used up, when two rounds in a row change nothing, or on `stop`; it pauses on Esc, a question, a failed turn and a closed session, and a round is never sent twice. A round counts as Atlas's message, never as the owner's, so it approves nothing. Failures that a loop fixed feed the lessons.
- Card and board on Pi, which had only a todo box and a footer line: [README](README.md#card-and-board).
- `/atlas [overview|plan|agents|checks|activity|hide|show]` in all three programs, `ATLAS_CARD=off`, `ATLAS_LOOP_CHECK_S`.

### Changed
- The terminal panels are rewritten on one shared core (`mod/ui/`). One card above the prompt says in words what is going on (ready, working, checking, your question, not finished and why, failed, stopped, done) and opens into a board of five tabs. The band, the HUD, the lanes, the side pane and the omp widget are gone, with their code. Every figure comes from one picture of the session, so the three programs and both panels agree.
- Gates speak plain sentences in the panels; their letters no longer show.
- Loop skills and references use `/atlas-loop` in place of a hand-written `/loop` line.

### Removed
- `ATLAS_HUD`, `ATLAS_HUD_AGENTS`, `ATLAS_BAND_RICH` and `ATLAS_TEAM_DEBUG`, with what they switched. The Command Center setting `display-hud` is now `display-card` (`ATLAS_CARD`).

### Fixed
- Pi and omp said `idle` while the lead worked; Claude Code said `done` when the Stop gate had refused the work and when the lead asked a question.
- omp: a new prompt starts the Stop gate's count again. After a run that was let go with open conditions, the next one was not held.
- A run that the Stop gate let go with conditions still open was recorded as accepted and got a score line. It is recorded as left open.

## 18.12.1 - 2026-12-23: finished tmux teams close by themselves

### Fixed
- Finished tmux teams close (atlas): `atlas_mux.py wait` reaps a team as soon as every seat succeeded, and says so. A team nobody waits for is swept by `reap-stale` from session start, the Stop hook and `spawn-team`: 5 minutes after the last exit when every seat succeeded, 30 minutes otherwise. Before, `remain-on-exit` panes kept the session alive and the sweep skipped it, so ended panes piled up in terminal lists until someone ran `reap`. Worktree code merges into the project automatically; a conflict stays on its branch. Teams with an unreported or resumable seat are kept, and best-of-N teams keep their worktrees.

## 18.12.0 - 2026-12-23: run scoring

### Added
- Run scoring: `scripts/atlas_run_eval.py` grades finished runs on five scorers when a person runs `score`, with a root cause on each failing score (2 matching judge votes, otherwise `unknown`). `atlas-doctor` opens `run_eval_root_cause` findings from them, and says when too little was scored to judge. Regular scoring is opt-in (`schedule on`); without it no judge call starts on its own.

### Removed
- ThreatLocker references (agent `disallowedTools`, dashboard, setup references): armada 3.0.0 removes that connector.

### Fixed
- Dispatch where the board cannot be stored (atlas): no board is demanded in `~/Downloads`, `$HOME` or a bare temp folder. Before, every dispatch there was refused and the demand could not be met.
- ATLAS header on Pi (atlas): the header line is painted in its phase tone, as in Claude Code. `ATLAS_HEADER=off` turns it off.
- Full gate inside an agent session (repo): `scripts/gate.sh` unsets the harness session variables, and two host-dependent tests are isolated. The phase-gates roadmap item is closed.

## 18.11.0 - 2026-12-23: Atlas works fully in Pi

### Added
- Agents and tmux seats on Pi survive a crash (atlas): `atlas_agent` and every Pi seat run under Pi Durable (`@earendil-works/pi-durable` 1.11.0) and continue in their saved session after a kill; `atlas_mux.py resume --team` and `atlas_agent` / `atlas_team` `resume` continue work whose lead or tmux server died too.
- Long sessions on Pi (atlas): [billion-context](https://github.com/ranxianglei/billion-context) 0.1.219 (MIT, by ranxianglei, on [acp-kernel](https://github.com/ranxianglei/acp-kernel)) joins a lead, agent or seat at 50,000 tokens; shorter sessions never load it. `ATLAS_BILLION_CONTEXT=auto|on|off`, `ATLAS_BILLION_CONTEXT_AT`.
- `todo_write` on Pi (atlas), mirrored to the board the gates read, and the output style in Pi's system prompt.
- Footer on Pi (atlas): the phase and the 5-hour and 7-day limits of an Anthropic subscription.
- `tools/atlas-lab/scripts/atlas_pi_rig.py`: 33 scenarios in a real Pi with a scripted model, and `atlas_pi_context_sweep.py`, cost by job length.

### Fixed
- Phase gates on Pi (atlas): a failing test run now counts as red, so product edits unlock; the hooks read a transcript in Claude's format (`pi/transcript.ts`), so the Stop gate, done-claim and worker report checks see what they need.
- Agents on Pi (atlas): model tiers resolve on the lead's own provider; before, `haiku` could pick a provider without a key.
- Git policy on Pi (atlas): only a message Pi reports as typed counts as the owner's yes; an extension's message counted before.
- Failed dispatches (atlas, all harnesses): `PostToolUseFailure` closes the dispatch slot, so one failed agent no longer blocks the next.
- Rejected connector keys (atlas, all harnesses): a connector result marked as an error now reaches `connector_credential_watch.py`; before, only results marked as successes did.
- Recall and lean-ctx routing on Pi (atlas) go by Pi's own MCP config, not `~/.claude/settings.json`.
- Skill files read on Pi (atlas, armada, programmer) show real plugin paths.

Measured in a real Pi with a scripted model: 139 of 139 checks, against 69 of 134 on 18.10.0. No commercial model was run. Details: `docs/audits/2026-12-23_pi-parity.md`.

## 18.10.0 - 2026-12-23

### Added
- Phase gates on omp (atlas): an omp session is held to the same signed phases as a Claude Code session. `omp/hook-bridge.ts` runs the same `hooks/phase_gate.py`, and `omp/phase-bridge.ts` gives it Claude Code's payload shape: a failed `tool_result` as PostToolUseFailure, a backgrounded run when it ends, approvals only from messages the owner wrote. The 18.9.0 behavior holds there too: the ledger moves itself, one refusal names the whole way, an owner's choice waits. Before, omp was not gated. 85 steps compared, no difference; a small fix takes 13 model requests in omp. Limits: `docs/architecture/phase-gates.md`, On omp. Evidence: docs/audits/2026-12-23_atlas-phase-gates-omp.md.
- Comparison (repo): `tools/atlas-lab/scripts/atlas_phase_rig.py` runs the same tool calls through a real omp session and through the Claude Code hooks and fails on any difference.

### Fixed
- Early red run (atlas): a refused `record-plan` call no longer makes the gate forget the failing run made before it. The named check inside `--check` was read as a possible later run, so the lead was told to run the test again. Both tools.
- Verifier note (atlas): on omp the lead is no longer told to record the verdict itself while the verifier is still starting.

## 18.9.0 - 2026-12-23

### Changed
- Phase gate (atlas): the ledger moves itself through every phase whose artifact exists, so no `advance` calls are needed. `atlas_phase.py record-plan` replaces four calls, and one refusal lists everything missing. What a phase demands is unchanged. A scripted one-line fix takes 13 model requests, was 16 (docs/audits/2026-12-23_small-fix-requests.md).

### Fixed
- Owner approval (atlas): a stage marked `owner_choice` now waits for the owner's `validate: approve`. The mark had no effect before, so such a choice went ahead without an answer.
- Read-only sessions (atlas): a refused edit no longer tells the lead to close the session as an audit, which refused every later edit.

### Added
- Bench (repo): `tools/atlas-lab/scripts/small_fix_bench.py` counts requests and tokens for the same small fix with a real model, for no Atlas, two released versions and the checked-out commit.

## 18.8.1 - 2026-12-23

### Fixed
- Close-out (atlas): `atlas_git.py finish` no longer merges or deletes a branch the user asked for. The creation ledger records whose each branch is: `atlas_git.py branch <name> --for user` (kept, under the name given) or `--for atlas` (merged and deleted). A branch made with plain git is the user's when they typed its name; otherwise `finish` and the Stop gate ask (`atlas_git.py mark <branch> --for user`, or `--for atlas`) and leave it alone until answered. Kept branches are listed under `kept`.
- Close-out (atlas): Atlas branches for work on a kept branch merge into that branch, not into the default branch. A user's branch opened under `.atlas/wt/` loses only its worktree.
- Clean (atlas): the background clean keeps a branch with no commits yet when the user asked for it or made it by hand (names with an agent prefix excepted), and `clean --remote` never deletes a requested branch.
- Push check (repo): `scripts/gate.sh` gives the same answer on a fresh clone. The type check has its own config and a stand-in for the Claude Code host types in `scripts/typecheck`; the error count went from 5,205 against a ceiling of 4,977 to 0 against a ceiling of 0. A step that cannot do its work on a machine says `NOT RUN` instead of passing: `mcp-tsc` without `node_modules` warns, and `mod-gate-live` where mods are turned off still fails the check.

### Known
- Close-out (atlas): when the user did not type the branch's name, the lead says whose the branch is. If it wrongly answers `--for atlas`, the branch is still merged and deleted.

## 18.8.0 - 2026-12-23: mods rounds 5 to 10

### Changed
- Phase rail (atlas mods): a finished run marks only the phases it entered as done; the rest read as skipped (`–`) and the count is entered over total (`done 1/6`). Before, `mod/design/rail.ts` lit every step once the phase was `done`, so the band said `done 6/6` after a run that only researched. The band records the entered steps (`mod/data/entered.ts`) and the panel reads the same record. The rail stays on one row, with 3-letter labels when full ones do not fit.
- One figure per number (atlas mods): the band, tab badge, gates view and health view show the same denied count; a gate group whose source could not be read shows as not read, not as a denial. SESSION's last run names its todo figure and hides `0/0`; the health tab says `last 3 of 4` when it lists fewer runs than it counts.
- Live idle (atlas mods): a 1 Hz redraw while idle, so uptime, event ages and the activity spark move; the lead timer runs from the run clock instead of resetting to 0:00.
- Idle never empty (atlas mods): the status tab leads with HEALTH, GATES, RUNS, HOOKS, SESSION and RECENT, says `idle` once, and with history shows the earlier runs.
- One control idiom (atlas mods): panel tabs use the band's raised chip; the duplicate `▸ health  health` at 110 is gone; at 110 with the pane open the band keeps `health close`; the board's `o closes the board` key hint is removed.
- One header tone and charts sized to data (atlas mods): section headers share one grey; fewer than three runs is a one-line list; sparklines start at one column; a series with no data is a dim baseline.
- Ponytail side by side (atlas mods): Atlas hears `AbovePromptList` and yields its optional band rows (idle strip, health columns, HUD rows past the band) to other plugins' rows, so a second plugin's row above the prompt is no longer cut. Reproduced with Ponytail 5.4.0 in a 24-row terminal at 110 columns: before, Ponytail's figures were cut to `↓ 2 more`; after, they show whole and Atlas keeps its one band row (`mod/host/band-share.ts`, `mod/view/band/share.ts`). Commands, state keys, files and the pane do not clash; neither plugin's hooks deny the other's events.
- Calmer band and health columns (atlas mods): the collapsed band carries the live figures (gates, events per minute with a spark, hook p50, context) and one `▾ health` chip; opening it draws a thin rule and label, value and detail columns with dividers, which never cut a value (two rows of two where one row would). Every band control is the same raised chip.
- Desktop app (atlas mods): Atlas now draws its band above the prompt on the desktop surface too (buttons with the active view as `primary`, and the same columns as an `Svg`); before, it drew nothing there. Covered by unit tests only: the desktop app cannot run in the cloud container.
- One events series (atlas mods): every view reads one series, `N/min`, in 15 s buckets anchored to the clock, so past buckets never re-bin and the peak is never below the current figure; windows never claim more than the session's age.
- One verdict and one name per gate (atlas mods): a finished run says its outcome and how far it got (`△ stopped at research · ✗ 1 denied`, or `done` when every phase ran), the same in the band, the columns and the pane, and reads `checking` until the post-turn gate read lands, never a `✓` first; armed gates that have not run wear `◇`, not a green `✓`; the header check is called `Header contract` everywhere; a gate source that could not be read reads `not read`, never `ok`. Fixed: the gates reader threw `bad group` on the `phases` group that `atlas_gates.py --json` now emits, so every gate read as not read.
- One number per fact (atlas mods): the band, the health columns and the pane read one hook-latency source (one call count, one window, p50 or p95 labelled) and one gates phrase (`4 gates · 12 checks · 1 denied`); the band, columns, pane and HISTORY draw one shared events series, the rate is a trailing 60 s rate that falls to 0 when idle, and a quiet series says `quiet` instead of a flat spark.
- Steadier pane (atlas mods): HISTORY is a fixed three-row slot whose axis spans the session's age (at most 4 minutes) and tops at the labelled peak (`peak 3 / 5s`); RUNS shows the count, median and newest three runs and says whether they are this session's or earlier ones; hooks fold into one `HOOKS 6 armed · 1 call` line with a `▾ calls` chip; RECENT lists distinct events with counts; no rows that only say `none yet`.
- One control style (atlas mods): the violet fill is the ATLAS pill's alone; every chip, tab and toggle is the same chip, the selected tab is the brightest (bold, underlined); the band's chip and the pane tab are both `health`; at 110 columns no tab or header is cut mid-word (`channel` shortens to `chat`); the phase rail has fixed slots with full step names; the lead lane row is gone, so the band keeps one height.
- Stable RECENT list, one format per unit (`0:35`, `12 ms`), no bare dashes before data (`none yet`).
- Tools: `tools/mods-lab/` captures the mods from a real Claude Code session against a local stand-in API and scores them beside btop and htop.

Measured with four critic models (opus, sonnet, fable, haiku), mean over 10 dimensions: fresh session 4.30 to 5.58 (each critic +0.8 to +1.8), with history 4.40 to 5.58; btop about 7.9. Tests: 5034 run, 0 fail (`bun test mod omp`, truecolor and no colour); `tsc` shows the same 5 errors as main. Details: docs/audits/2026-12-22_atlas-mods-round5.md.

Rounds 6 to 10 (Ponytail coexistence, calmer panel, one number per fact), same four critics, mean over 10 dimensions against btop and htop: fresh session 4.30 (main) to 5.58 (round 5) to 5.90 (round 10), with history 4.40 to 5.58 to 6.20; btop about 8.0. Rounds 6 to 10 on their own are inside the critics' spread on that scale. Against Ponytail's panel, scored in the same run as the round before it, every critic rated each round above the previous one: round 10 6.23 against round 9 5.75, Ponytail 7.35 (round 5 was 4.45 against Ponytail 7.15). Tests: 5078 pass, 0 fail in both runs. Details: docs/audits/2026-12-22_atlas-mods-round5.md.
## 18.7.0 - 2026-12-22

### Fixed
- Frozen sessions (atlas): no atlas hook opens a permission prompt any more. `hooks/git_guard.py` and `scripts/atlas_git.py` deny an unapproved commit, push, PR or merge, and the lead asks in its reply. `hooks/owner_answer.py` accepts only the owner's own answer to that question, or a direct order such as "push it", for 30 minutes. "don't push" cancels it. Any later owner message that is not go words, courtesy or an order for the same action ends the approval, including its signed `allow` approval and a branch grant written from it. Other text beside the yes voids it, a branch named in the question binds it, and `atlas_git.py allow` needs the approval the guard signs, never a transcript it finds itself. `hooks/tripwire_shell_policy.py` counts an awk program that redirects, pipes or calls `system(` as a write, and exempts a plain `gate.sh commit|push|full`, `npm`, `yarn`, `make` or `swift` build or test run, as it does pytest.
- Finished seats (atlas): `scripts/atlas_mux.py` ends a seat 5 s after its final result, keeps its report and status, and no longer waits for a leftover child process. A seat with background work still listed is left running.
- Waiting (atlas): `wait` returns every 120 s instead of 570 and lists each running seat's tool and time; a finished pane says who it is waiting for. A budget kill now honors the 120 s grace period.
- Git policy through wrappers (atlas): `hooks/git_guard.py` applies the same rules to a commit, push, merge or PR run inside `lean-ctx -c`, `ctx_shell` or context-mode shell code. Before, a push to main, even a forced one, passed there.
- Todo plan (atlas): `scripts/atlas_todo.py` no longer lets a session start without an id take over another live session's open items, which blocked the next spawn.
- Lost teams (atlas): a team whose tmux session is gone is reported at session start and by `wait`, and a killed `wait` is reported at the lead's next tool call.
- Worktree limit (atlas): `spawn-team` refuses before it starts any seat when the team would not fit.
- Go-ahead replies (atlas): a reply that opens with "yes." counts even when later text says "nothing" or "no". An unclassified session created by an older version no longer keeps high effort.
- Terminal dashboard (atlas): `scripts/atlas_dash_term.py` closes the terminal before waiting for its child, which hung the server thread on macOS and used up a slot.

### Changed
- Global settings (atlas): `contracts/claude-global-settings.json` no longer sets `disableRemoteControl`, so the settings repair leaves Remote Control to the user. An existing value in `~/.claude/settings.json` is not removed.
- Lookups (atlas): `ctx_read`, `ctx_search`, `ctx_compose` and read-only shell calls count toward the 12-read limit, not the 6-op limit. `find -delete`, `git checkout`, `git reset` and similar count as writes, also when chained after a test command. A dispatch with no `SCOPE:` line gets its role's class at medium.
- Prompt text (atlas): one rule each for small tasks, approvals and questions; shorter boot text. The lead waits for the owner only before a push, commit, PR, migration, deletion, install or an unnamed design choice. See `docs/architecture/atlas-opus-5-6.md`.
- Gate (repo): `scripts/gate.sh full` runs its steps at the same time, and two slow test helpers were fixed. `scripts/mcp_typecheck.sh` prints how many servers it checked and skipped.

## 18.6.0 - 2026-12-22

### Added
- Hindsight long-term memory (atlas, optional): `scripts/atlas_hindsight.py` talks to a local [Hindsight](https://github.com/hindsightai/hindsight) server (MIT, Copyright (c) 2025 Vectorize AI, Inc.) over its REST API. `hooks/prompt_optimizer_core.py` adds up to 4 recalled notes (900 characters) per prompt; `hooks/hindsight_sync.py`, in the Stop tail with a 4 s slice, saves new or changed project memory entries, verified and rejected findings, and `docs/lessons/`. Off until `atlas_hindsight.py enable`; loopback only; secrets redacted; a server that does not answer is skipped for 120 s; a reset or reinstalled server gets everything again. Setup step in `skills/atlas-setup/SKILL.md`. Tests: `scripts/test_atlas_hindsight.py` (21). Measured with a stand-in embedding model: the exact finding was recalled for 2 of 8 paraphrased questions (0 of 8 without Hindsight), about 1,000 characters and 130-200 ms added per prompt ([audit](../../docs/audits/2026-12-22_atlas-18.6.0-hindsight.md)).

### Fixed
- Agents (atlas): every file in `plugins/atlas/agents/` withholds `mcp__plugin_armada_codemode`, the Code Mode server added in Armada 2.8.0, so Atlas subagents do not carry its tools when Code Mode is on (`hooks/test_atlas_contract.py` NoNestedSubagentsContract).
- Telemetry (marketplace): `telemetry/allowed-keys.json` lists the fault keys of the new `hindsight_sync` hook.

## 18.5.1 - 2026-12-22

### Fixed
- Research without claude-mem (atlas): `scripts/atlas_phase.py` asks for the recall marker only when claude-mem is installed (`hooks/recall_gate.py` `recall_possible`). Before, a session without the plugin could never leave research, so every code edit and team spawn was refused.
- Telemetry opt-out (atlas): `scripts/atlas_mux.py` passes `DO_NOT_TRACK` and `ATLAS_ANALYTICS` to team workers. Before, workers counted and tried to send usage after the lead had opted out by environment variable.
- Custom `ATLAS_HOME` (atlas): `scripts/atlas_mux.py` passes it to team workers, so a verifier seat signs with the lead's key and `verify` can be met.
- Folders that are not projects (atlas): `hooks/phase_gate.py` creates no ledger where `scripts/atlas_scope.py` arms no gate, so a scratch or unmarked folder is not locked and gets no `.atlas/`.
- Stop rule x (atlas): the command that supplies the missing artifact is no longer cut at 80 characters.
- Plugin validation (atlas): `types/index.d.ts` declares `sidebarFlips`, so `claude plugin validate plugins/atlas` passes.
- Transport note (atlas): `spawn-team` without tmux says it fell back to claude-bg, not `unknown ATLAS_COLONY_TRANSPORT ''`.
- Tests (atlas): `omp/extension.test.ts` passes on a machine without a user status line copy, `test_atlas_mux_hardening.py` counts a zombie as dead, and the suites no longer inherit `DO_NOT_TRACK` or reach the real telemetry endpoint (`scripts/_test_isolation.py`, `omp/test-isolation.ts`).
- Push check (repo): `scripts/gate.sh` gives each bun test 20 seconds instead of 5 and runs `mod-gate-live` after the other steps, so tests no longer time out on a slow machine. No test is skipped.

### Known
- Type check (repo): on a clone without the git-ignored `plugins/atlas/.claude-plugin/types`, `scripts/gate.sh push` and `full` stop at `tsc-relative-imports`: 4,992 errors against a baseline of 4,977, the same count as 18.5.0. Start one interactive `claude --plugin-dir plugins/atlas` session to have Claude Code write the types; the count is then 5.
- Close-out (atlas): a feature branch the agent makes at the user's request is still merged into the local default branch and deleted by `atlas_git.py finish`.

## 18.5.0 - 2026-12-22

### Added
- Pi mods (marketplace): `pi/ui.ts` and `pi/statusline.ts` give Pi the omp status line, todo box, team panel, `atlas_team` tool, `/atlas-core` and `/atlas-tui`, from the shared modules in `plugins/atlas/omp`. Checked in Pi 1.11.0 with a fake model. Not on Pi: rate-limit and spend columns, output style.

### Fixed
- Failing test runs (atlas): `hooks/phase_gate.py` credits a failing run of the named check when another hook wrapped it in `lean-ctx -c`, when it ran before the check was named, and when the test failed to load. A run in another directory, a usage error, or a failure older than a pass is not credited. `atlas_phase.py advance` says why a run was not credited.
- High effort (atlas): `hooks/phase_gate_pre.py` records high effort when the lead starts a high-effort team, so validate asks the owner once. Sessions with no stated scope are still not asked.
- Test credit (atlas): `hooks/gate_test_credit.py` no longer credits `swift test list`, and `hooks/gate_rerun.py` accepts `pytest -l` again.
- Pi limits (atlas): `hooks/session_boot_core.py` names Pi tmux teams, a tmux Pi seat reports the lead's session id, `pi/connectors.ts` escapes `$` in connector settings, and `pi/hooks.ts` runs the prompt hooks on the owner's own text only.
- Reduced motion (atlas): the todo box in `omp/todo-fallback.ts` holds a still glyph under `ATLAS_REDUCED_MOTION=1` or `NO_COLOR`, on omp and Pi.

### Removed
- Unused `axios` dependency of `mcp_node/node-auvik`, and code in `plugins/atlas` that a simplicity review of 18.4.0 found unneeded (`.atlas/evidence/2026-12-21_simplicity-review-18.4.0.md`).

## 18.4.0 - 2026-12-21

### Added
- Pi support (marketplace): root `package.json` and `pi/` make this repo a Pi package. `pi/hooks.ts` bridges the atlas hooks, `pi/agents.ts` adds the `atlas_agent` tool, and `pi/connectors.ts` registers the armada connectors. `scripts/atlas_mux.py spawn-team --harness pi` runs seats on Pi. `scripts/gate.sh` has a `bun-pi` step, and `scripts/test_pi_package.py` checks the package. Not yet run in a real Pi session. Known limits: the Pi boot text still says Pi has no tmux teams, a tmux Pi seat reports its own session id instead of the lead's, and Pi may expand a `$` in a department connector's settings. See `pi/README.md`.

### Fixed
- False blocks (atlas): `hooks/recall_gate.py` also records each recall under `$ATLAS_HOME`, so `scripts/atlas_phase.py` finds it when the hook and the shell use different `TMPDIR` values, and when the search came before the ledger. `hooks/phase_gate_pre.py` matches only the `.atlas/.run/phase` directory, so a script such as `.atlas/.run/phase.sh` runs. `hooks/gate_delegation.py` and `scripts/atlas_db.py` count only edits that took effect, so a refused or failed edit no longer raises Stop rule (m). `hooks/gate_rerun.py` and `hooks/gate_evidence.py` accept `swift test`, except forms that run no tests.
- Recall marker and ledger agreement (atlas): `hooks/recall_gate.py` now records a recall before any early return, so a recall made after the advice counts. `mod/data/ledger.ts` cuts the session id to 128 characters, as `scripts/atlas_phase.py` does.
- Signing key (atlas): `scripts/atlas_phase.py` refuses an empty or short `phase.key` (under 32 bytes) and writes a new one atomically. `hooks/phase_gate.py` removes a short key on the owner's next prompt.
- Subagents (atlas): `hooks/phase_gate.py` and `hooks/phase_gate_pre.py` now hold subagent calls to the key and ledger tamper rules. File and search tools, shell globs and code runs that would read the key are denied.
- Read-only commands (atlas): `hooks/phase_gate_pre.py` no longer denies a command that only mentions the key (`echo`, `ls`, `test`, `stat`, or a `grep`/`rg` pattern) or a plain read of the ledger. A `rm`/`mv` argument containing an unset `$ATLAS_HOME` counts only when it is the bare home.
- Kept work (atlas): `scripts/atlas_git.py` `finish` keeps a worktree that holds ignored files, reports a refused branch delete, and acts only on branches in the creation ledger, so a hand-made `atlas/*` branch is left alone. `scripts/atlas_mux.py` and `scripts/atlas_wt.py` record the branches they create.
- Inline-op count (atlas): `hooks/tripwire_shell_policy.py` exempts `atlas_phase.py` calls. A test runner or atlas script is exempt only when it is the command run, not a word in an argument or comment.
- Verified findings (atlas): `scripts/atlas_finding.py` refuses `--status verified` when every cited path or test id is in a temporary directory.

### Changed
- Default effort (atlas): `scripts/atlas_phase.py` starts a session with no stated scope at medium, not high, so validate no longer waits for an owner message unless the session is set to high.
- Owner approval (atlas): `hooks/phase_gate.py` reads a plain go-ahead reply (`yes`, `proceed`, `please fix it`) as a grant. Questions and negations do not count. `validate: approve` still works.
- `allow` (atlas): `scripts/atlas_git.py allow` requires an owner go-ahead from the last 30 minutes and takes `--session`.
- Reclass (atlas): `scripts/atlas_phase.py` `reclass` cannot lower effort, and returns to a phase the new path inserts before the current one.
- Read-only sessions (atlas): `scripts/atlas_phase.py` `advance` moves an unclassified session that only dispatched read-only roles from theory to done. Deny messages now name the `status` command and the script path.
- Routing (atlas): `hooks/tripwire_dispatch_spec.py` sends 2 or more read-only slices to tmux and allows one in-process atlas dispatch at a time. `CLAUDE.md`, `README.md`, the output style, the orchestrate skill and its references, `hooks/prompt_optimizer_core.py` and `hooks/session_boot_core.py` state the same rule.
- Session start (atlas): `hooks/session_boot_core.py` tells the lead to set the board before the first dispatch, with shorter boot text.
- Default tools (atlas): the boot line (`hooks/session_boot_core.py`), the output style and the seat brief (`scripts/atlas_mux.py`) name lean-ctx and context-mode as the default tools for lead and seats. `contracts/tool-names.json` adds `ctx_patch`.
- Idle turn (atlas): `hooks/completion_gate_core.py` rule x blocks, once per turn, a turn that ends with a header other than `done` or `blocked`, with no `DECISION NEEDED:` line and nothing running. Off with `ATLAS_PHASE_GATE=off`.
- `STATUS: PARTIAL` (atlas): accepted as a worker status in `contracts/worker-protocol.json`, the report gate, `scripts/atlas_todo.py`, `scripts/atlas_mux.py`, `mod/data/core.ts` and the agent templates. A partial seat exits 0 and shows as partial in `wait`. Seat briefs ask for PARTIAL when the budget runs out and state the report size the board keeps.

## 18.3.0 - 2026-12-21

- Added, close-out (atlas, C1): `atlas_git.py leftovers(root)` lists every agent-made branch, worktree and session branch still open, and `atlas_git.py finish [--root R] [--dry-run] [--json]` merges them into the default branch locally, removes their worktrees, deletes the branches and prunes. It refuses up front on no commits, a dirty lead tree, a detached HEAD or a merge in progress, aborts a conflicting merge and leaves that branch and worktree as they were, and never pushes.
- Added, Stop rule y (atlas, C2): a non-worker orchestrating session that ends a turn with a `done` header while `leftovers()` is not empty is blocked, with the fix `atlas_git.py finish` named (off switch `ATLAS_WT_GATE=off`).
- Changed, close-out guidance (atlas, C3): the output style, `git-policy.md`, `laws-and-gates.md`, the atlas-worktree skill, the boot text and CLAUDE.md "Before done" say that at done the lead runs `atlas_git.py finish`; the local merge and removal need no question, a push, a PR and a commit of uncommitted work still do. `atlas_mux.py reap` prints `next: atlas_git.py finish` when leftovers remain and no team of the root is running.
- Fixed, analytics (atlas, O1): `_under_test()` in `atlas_analytics_hot.py` honors `ATLAS_ANALYTICS_TEST`, so a hook subprocess started by a test no longer spawns the detached sender; `test_telemetry_wiring.py` sets it.
- Fixed, evidence stamps (atlas, O2): `record_stamp_identity` in `gate_evidence.py` also logs `agent_id`.
- Fixed, team ids (atlas, O3): the `spawn-team` nonce is `time.time_ns()`, so two identical spawns in the same second get different ids.
- Fixed, phase gate (atlas): `record-validate --reason-regex` now also matches the stored red tail (last 40 lines or 4000 characters, control characters stripped) when the output parsed to no failures, so a `python3 -m unittest` check can pass validate; an empty or empty-matching regex is refused. The delete guard now refuses only an `rm` or `mv` of `$ATLAS_HOME`, its `phase.key` or `phase-seen`, not `$ATLAS_HOME-old` or `$ATLAS_HOME/cache/x`. The verify NOT MET text names both routes: a verifier seat and an in-process `atlas:verifier`.
- Fixed, phase gate tamper check (atlas): a code run (`ctx_execute`) naming `phase-seen` and a shell `rm` or `mv` of `$ATLAS_HOME` are now refused when the session has a ledger (`_tamper`, `_kills_home` in `hooks/phase_gate_pre.py`); a path assembled in code is still not seen. The spawn, edit and tamper denies name `atlas_phase.py status --session <sid>`, and `atlas_todo` is imported only for a dispatch.
- Fixed, Stop rule x (atlas): `_phase_ahead_reason` now also runs for a non-orchestrating, non-worker session that has a ledger, so a `verify` header over a ledger at `research` blocks; a session with no ledger still passes.
- Fixed, verify phase (atlas): a finding stamped `lead` or by an implementer seat no longer satisfies `verify`; the row must also be signed (see the next two bullets) (`_verified_finding` in `scripts/atlas_phase.py`).
- Fixed, spawn-team (atlas): a held verifier now starts only after the worktree members' work is applied to the lead tree (`_hand_back_before_launch`); on a conflict it stays held and `wait` reports `blocked`. `next: wait` is printed only when a member started, `spawn-team` adds a time nonce so a team id does not repeat after a reap, every seat profile may run `atlas_finding.py`, and `agents/verifier.md` gives the findings command on one line.
- Fixed, test ratchet (atlas): `atlas_quality.py rebaseline --command C` for a command with no baseline prints `no baseline recorded` and exits 1; the commands of one `ctx_batch_execute` call share one output and file no pass count (`test_runs`).
- Fixed, mod facts line (atlas): `factsParts` in `mod/host/discipline.ts` lists only the current plan's open todos, not rows carried from replaced plans.
- Changed, phase gates fail closed on a tampered ledger: an unreadable, emptied or wrongly signed ledger denies every gated action until the owner's next message resets it to research, and the self-improvement guard now sends `atlas_mux.py`, `atlas_gates.py`, `atlas_selffix.py`, `atlas_quality.py` and `mod/data/ledger.ts` to review. Docs: `docs/architecture/phase-gates.md`.
- Added, phase gates: the status header displays a signed phase ledger (`scripts/atlas_phase.py`, `hooks/phase_gate.py`, `hooks/phase_gate_pre.py`) and cannot move it. Seven transitions with exit artifacts, red and green capture from real tool results, owner syntax `validate: approve` and `atlas waive <phase>: <reason>`, Stop rule x (header ahead of ledger), `ATLAS_PHASE_GATE=off` as the restart-time switch. The orchestrator style and boot text say the phase is read from the ledger and `atlas_phase.py status` shows what is missing. Docs: `docs/architecture/phase-gates.md`, `skills/atlas-orchestrate/references/the-loop.md`.
- Changed, full teams are the default again (atlas): for 2 or more slices, or any code change (classes implement, fix, db, test, ui-test), the lead spawns the full matrix team with `atlas_mux.py spawn-team --class C --effort E --task-file F` and no `--role`; `--role R` is for one bounded seat of one working role, and `--role R --count N` stays for N same-role slices, but a full team with a `## member:` heading per slice is the stated default for independent slices. Reverses the `--role` default of 17.54.0 (commit 380ebca3) that 18.2.1 (a9900c64) deepened; owner's decision of 2026-12-21.
- Changed, read-only and closing roles run in-process again (atlas): with tmux on PATH an Agent call for atlas:explorer, planner, verifier, completeness-critic, docs-auditor, docs-curator or db-prober is allowed and shows an Agent card; implementer, test-engineer, runner and ui-runtime-tester still go to tmux, and built-in and user agent types stay denied. Reverses "every atlas role runs as a background tmux seat" from 17.54.0 (commit 380ebca3, same role set), deepened by 18.2.1 (a9900c64); owner's decision of 2026-12-21.
- Changed, visible progress while a team runs (atlas): each time `atlas_mux.py wait` returns, the lead sends one status-header line with the seat tally, for example `**ATLAS** | <glyph> implement | 2/5 seats reported, running: implementer-2, verifier`. `wait` now ends its output with `progress: k/m seats reported, running: <names>` (`progress: m/m seats reported` when finished, also after a `--max-s` look). The "one reply, header only at phase changes" rule of 17.54.0 (commit 380ebca3) and 18.2.1 (a9900c64) gains this line; the final full reply is unchanged. Owner's decision of 2026-12-21. Test `BriefOutputTests.test_wait_brief_ends_with_a_progress_line_for_the_lead`.
- Fixed, session ingest (atlas): text inside a `<pasted_content>` block of a user message is no longer scored for signals (`PASTED_BLOCK` in `scripts/session_ingest.py`). Pasted shell output and a pasted assistant report had each been recorded as a user correction. A correction the user types outside the block still counts.
- Fixed, test ratchet message (atlas): the rule (t) Stop gate message now gives `atlas_quality.py rebaseline --root <root> --command '<blocked command>'`, which clears that one baseline. The message used to give the bare form, which clears every baseline; the bare form now prints `all baselines cleared`.
- Fixed, test ratchet (atlas): a Bash call that chains two or more test or gate commands (for example `pytest | tail -1; bash scripts/gate.sh commit`) no longer files its pass count under one of them; `test_runs` in `scripts/atlas_quality.py` records `passed` None for it, so no baseline is written or compared, while a failure in the output still marks the run red. `cd`, `echo` and output filters do not count as a second command.
- Fixed, spawn-team (atlas): a `--sequential` team with two or more edit-capable members on overlapping paths now resolves to isolation `shared` (`resolve_isolation` returns it when `max_parallel` is 1, after the worktree cell and `ATLAS_ISOLATION` checks), so seat 2 starts on the tree seat 1 left instead of a worktree from the same snapshot that conflicted at reap; `--attempts N` still gets worktrees.
- Fixed, session ingest (atlas): a worker brief that carries one `DELIVERABLE:`, `OUT OF SCOPE:` or `STOP CONDITIONS:` label, or any two contract labels including `REPORT:`, is no longer scored as a user correction (`_is_worker_prompt` in `scripts/session_ingest.py`). Before, only GOAL, DELIVERABLE and SUCCESS CRITERIA counted and two were needed, so a brief line such as "DELIVERABLE: short report: what you did not do" was recorded as the user's own correction and could reach project memory.
- Fixed, verifier stamp signing (atlas): `atlas_finding.py` `build_entry` signs each row with the phase key (`sign_row`), a bare `ATLAS_WORKER_NAME` or an unissued or wrong owner token stamps `lead` (`_writer`), and `_verified_finding` accepts only a signed row from a token-verified `verifier-<id>` seat; rows written before 2026-12-21 are unsigned and do not count.
- Fixed, in-process verifier capture (atlas): an `atlas:verifier` subagent's own `atlas_finding.py --status verified` call is recorded in the ledger by the PostToolUse hook (`_note_verifier`, `hook_note_verified`), so its signed row satisfies `verify`; the agent identity comes from the host payload, not from the command.
- Fixed, `$ATLAS_HOME` delete (atlas): a shell `rm` or `mv` of `$ATLAS_HOME` is refused with no ledger too (`_kills_home` is checked for an `absent` session in `hooks/phase_gate.py` `_pre`).
- Fixed, seat allow rules (atlas): `worker_allow` in `scripts/atlas_mux.py` also allows the `lean-ctx -c '...'` rewritten form of the pinned note, notes, report and finding commands, so a verifier seat is no longer refused for approval when the `lean-ctx hook rewrite` hook is installed.

## 18.2.1 - 2026-12-16

- Added, `atlas_mux.py` (atlas): `spawn-team --role R --count N` starts N parallel seats of one role (over `ATLAS_MAX_TEAM` is refused; editing seats each need a `## member:` slice), and the boot text, output style, skill, subagent kit and ROUTE message now tell the lead to send independent slices out as one team, not one seat after another.
- Removed, fallow impact row (atlas): the Claude Code status line no longer prints the `fallow impact` row. It ran `fallow impact statusline` in the background for each folder and showed `fallow impact  off` wherever Fallow Impact was not enabled, which was every session here. The omp status line keeps its fallow column.
- Fixed, full gate on a fresh clone (repo): `scripts/tsc_baseline.py` and `scripts/tsc-baseline.txt`, which `scripts/gate.sh` and `scripts/test_tsc_baseline.py` need since 18.2.0, were ignored by `.gitignore` and never committed, so `scripts/gate.sh full` failed at `root-pytest` anywhere but the checkout that made 18.2.0. Both are now tracked.

## 18.2.0 - 2026-12-16

- Changed, lesson trials (atlas, R017): atlas_trials.py gains a read-only `report` command: on and off clean rates per lesson and for the whole set once 50 counted sessions are credited.
- Changed, hooks (atlas, R015): Lesson trials credit a lesson naming ratchet, failing tests or completion gate blocks against that signal alone (outcomes key topic:<name>) instead of the whole-session clean flag.
- Changed, scripts (atlas, R030): Finding stamps count ATLAS_WORKER_NAME as stamped_by only when the worker presents its owner token, so a forged env name stamps as lead.
- Changed, mod (atlas, R036): A fresh session's core and channel tabs now draw their ROUTING and RECENT sections with a line saying what each waits for, so no tab reads as a header and one line.
- Changed, mod (atlas, R037): Every panel tab now lists the same sections in the same order at idle, working and done, with or without history.
- Changed, hooks (atlas, R042): done_claim.py --calibrate reads the decision.verify.* counters and advises block or hold (50+ checks, would-block rate <= 10%, judge-cleared rate <= 25%) before ATLAS_DECISION_VERIFY=block becomes the default.
- Changed, mux (atlas, R044): an Ollama worker's pane stashes a token named in `ATLAS_WORKER_FORWARD_ENV` under `ATLAS_FAILOVER_STASH_<name>` and the Claude failover relaunch restores it, so a worker that authenticates only through the forwarded token can fail over.
- Changed, mod (atlas, R048): SUBAGENTS LAST reads the script or the interpreter for a shell call: a leading cd or VAR=val prefix is skipped, and a heredoc marker, an inline -c snippet or a one letter word falls back to the interpreter instead of showing run a.
- Added, mod (atlas, R050): Added agent_table_120 and agent_table_150 goldens generated from hud-surface.ts agentTable (AGENT STATE TIME CALLS FN LAST) with a test that compares them.
- Added, mod (atlas, R069): Added band golden rows for nine widths below 120 columns and a check that the lane word is working, never starting.
- Added, mux (atlas, R089): `spawn-team --sequential` sets max_parallel 1 so supervise starts each member only after the previous one exits.
- Changed, scripts (atlas, R105): `agents()` maps an exited seat to `done` (exit 0) or `blocked` with the exit code instead of `unknown`.
- Changed, scripts (atlas, R120): Self-fix workers can end with an ATLAS-DONE line in the tip commit message, which `_worker_done` accepts without the 300 s idle wait; the worker prompt asks for it.
- Changed, telemetry (atlas, R122): atlas_db.wave_cost_rollup reports per-wave dispatch counts and token usage for a run, bucketing session messages by wave window.
- Changed, scripts (atlas, R124): The sweep run phases now call sweep_duplicates.py before acking an item and offer its contributor reply draft.
- Changed, scripts (atlas, R135): armada gains mcp/_env/migrate_credentials.py, a dry-run-by-default copy of saved pluginConfigs vendor credentials into ~/.config/atlas/atlas.env (chmod 600, existing entries kept, values never printed); the loaders already read pluginConfigs only as a fallback.
- Changed, scripts (atlas, R136): atlas-doctor --fix no longer copies into the Claude plugin cache or rewrites installed_plugins.json on a version mismatch; it reports the drift and tells the user to update or reinstall.
- Changed, scripts (atlas, R140): pid identity now includes the process command line next to `ps` lstart, so a pid reused within the same second under another command is no longer signalled by Kill; records holding lstart alone still match.
- Changed, scripts (atlas, R150): Codex ingest now sums every token_count delta onto the next assistant message (skipping re-emitted unchanged totals) instead of keeping only the last one, fixing the systematic token undercount.
- Changed, telemetry (atlas, R152): atlas_db.arm_precision() reports the false-arm rate of orchestrating runs that never logged a dispatch, for classifier arm-precision monitoring.
- Verified, mod (atlas, R046): already in place, no change: A blocked band keeps its reason (stop refused, N failed) beside the run clock at 110 and 100 columns, now pinned by a test.
- Verified, scripts (atlas, R053): already in place, no change: Added, irc (atlas): a test pins that `atlas_irc tail` prints no ESC under NO_COLOR even on a TTY.
- Verified, atlas (atlas, R066): already in place, no change: Worker-side delivery of board notes is the worker_inbox PostToolUse drain; no further push path added.
- Verified, hooks (atlas, R073): already in place, no change: Tested, dispatch tripwire (atlas): a worker running past the 10 s burst window still holds its slot.
- Verified, atlas (atlas, R084): already in place, no change: Hooks tolerate raw control characters in every payload and the omp mandates twin parses sh -c git commands.
- Verified, scripts (atlas, R102): already in place, no change: Regression test pins that the channel registry resolves to the repo root from a plugins/atlas/skills cwd.
- Verified, atlas (atlas, R121): already in place, no change: Fixed, dashboard (atlas): reap_tick passes ATLAS_LEAD_NAME as keep= so the lead channel is never reaped.
- Partial, hooks (atlas, R009): format_after_edit records one formatter_skipped friction row per session, category and extension instead of one per edit. Remaining: plan doc exists; landed formatter crash/timeout friction row dedupe per (session, category, ext). Payload control-char tolerance already present (strict=False in all stdin loads). Remaining: gate_block_loop denial text (completion_gate_core.py).
- Partial, hooks (atlas, R016): with ATLAS_GATE_ABLATION=on a failing condition (e) rides the lesson-trials on/off split and retires when it shows no effect. Remaining: engine gate_on existed; wired only condition (e) via opt-in ATLAS_GATE_ABLATION=on (default off keeps test_completion_gate.py, owned by another worker, green); other letters and a CLI report remain.
- Partial, scripts (atlas, R021): `test_published_numbers.py` pins the verifier seeded-eval catch rates and Wilson intervals to their counts. Remaining: design choice: pinned the verifier catch rates (count/15, percent and Wilson interval recomputed) in the seeded-eval audit; crew benchmarks and hook latency are model and machine dependent so left unpinned; the pin passed on the unmodified doc, so it guards future edits and has no pre-change failure.
- Partial, scripts (atlas, R025): atlas_resolve.py gained `record` and `learn` commands that fold seat outcomes into the per-role routing override file. Remaining: added `record <role> <model> ok|fail` and `learn` CLI (outcomes jsonl -> routing file); remaining: nothing calls `record` automatically after a seat verdict, and scope-matrix.json stays unchanged.
- Partial, mux (atlas, R026): `spawn-team --attempts N` runs N isolated worktree attempts of the one edit member and `atlas_mux.py pick-attempt` chooses the winner by tests, verifier and diff size. Remaining: first slice: spawn-team --attempts N (expand_attempts clones the one editor into N worktree attempts) and pick-attempt subcommand; remaining: automatic collection of tests_pass/verified/diff_lines per attempt and merging the winner.
- Partial, hooks (atlas, R029): once the host has recorded a subagent stamper identity in a session, gate (b) no longer credits a lead-stamped finding paired only with a verifier dispatch row. Remaining: Stamp identity is now enforced automatically once the host recorded any stamper identity in the session; with none recorded a verifier dispatch row alone still credits (ATLAS_STAMP_IDENTITY=strict stays opt-in). Default-strict for sessions without a recorded identity not done.
- Partial, atlas (atlas, R035): Not shipped. Remaining: first slice (one chip or suffix per row, idioms.test.ts) already landed; merging the toggle, [-] host mark and HUD title chip changes band_120_rich/150 goldens and hud.ts is edited by another worker (file in use), so not started.
- Partial, atlas (atlas, R038): Not shipped. Remaining: budget: spark-flatten cause not reproduced; band spark (band-frame.ts:183-186) is 8 x 7.5s scaled with min m.scale from the ACTIVITY bucket, a mismatch candidate, but changing it shifts band goldens (band-frames.test.ts) and needs a failing test first.
- Partial, mod (atlas, R047): Added a test pinning that the 110-column SUBAGENTS table keeps a row for every running worker from 8 HUD rows up. Remaining: Pinned: merged and unmerged HUD at 110 cols keeps a row for every running worker from 8 rows up. Below 8 rows (HUD_MAX_ROWS=6 cannot hold plan box plus a SUBAGENTS row) fitRows still folds to the title; hud-overflow-row.test.ts:126 and band goldens assert that fold, so lifting it is a row-budget design change, not a small fix.
- Partial, atlas (atlas, R049): No change; structured FN detection still waits on a function count in the worker contract. Remaining: file in use: plugins/atlas/mod/view/hud/hud.ts (functionsIn) carries another worker's uncommitted edit. A structured FN count also needs a new HudAgent field from the host's tool events, which the contract does not carry; text detection already covers echoes, counts, number words and named functions.
- Partial, scripts (atlas, R054): `bench_hooks.py --bytes` now measures the docs_drift_watch advisory. Remaining: docs_drift_watch now measured (docs drift edit, 178 bytes, scratch <cwd>-drift repo with docs/ and a staged file); worker inbox wrapper and nudge still need live board and orchestrating-session state.
- Partial, hooks (atlas, R055): an (r) done-claim block counts in its own marker and no longer restarts the (n) loop count. Remaining: Fixed the (r) block restarting the (n) loop count (own marker gate-loop-<session>.r). Not done: (r) still returns before the other letters are evaluated, so a blocked done reply hides other failing letters; needs restructuring _main.
- Partial, hooks (atlas, R083): A test pins dispatch_tripwire.py as a thin entry so its body stays bytecode cached. Remaining: recompile lever already gone: thin entry, no re.compile in the core (warm run 20-30 ms, interpreter+json+re imports dominate); 30% target not reachable beyond the earlier tempfile slice; pin test added, passed on first run.
- Partial, atlas (atlas, R091): none. Remaining: file in use: hooks/session_boot_core.py and an untracked test_session_boot_budget.py already carry another worker's uncommitted R091 slice.
- Partial, mod (atlas, R096): /atlas-msg <member> <text> messages any colony member directly through the same note intent as the sidebar. Remaining: mod surface done: /atlas-msg <member> <text> posts through the sidebar note intent (fail-first: msg.test.ts failed on missing ./msg). Sidebar DM already existed. omp surface has no /msg command; remaining. The command.run handler itself is only covered by the parser test, not a host-engine run.
- Partial, hooks (atlas, R097): atlas-audit and atlas-testing use the same one-line operating-contract fallback as every other skill, pinned by a contract test. Remaining: first slice: one canonical contract-fallback sentence across all skills, pinned by a contract test; remaining: dedupe of agents, scripts, hooks, other repeated skill text, SessionStart byte budget.
- Partial, atlas (atlas, R126): Not shipped: remaining telemetry gaps (insights report, pattern_miner) deferred, atlas_db.py was in use. Remaining: file in use: atlas_db.py has uncommitted edits from another worker; gaps 1-4 already landed earlier (friction_rank, error_clusters, verifier_coverage), insights report and pattern_miner remain.
- Partial, scripts (atlas, R127): The orchestrate tuning reference now documents atlas_stage_loop.py, the headless split-and-rerun loop for context_limit_exceeded. Remaining: loop (atlas_stage_loop.py) now documented in the orchestrate tuning reference with a pointer test (failed first); remaining: live claude -p run untested, no auto-invoke from the orchestrate loop.
- Partial, atlas (atlas, R133): Not shipped: friction-event stream and findings dedupe (F15) deferred, atlas_db.py was in use. Remaining: file in use: git status shows plugins/atlas/scripts/atlas_db.py modified (arm_precision, error_clusters) by another worker minutes earlier; stream + findings dedupe not started.
- Partial, atlas (atlas, R137): none. Remaining: file in use: dispatch_tripwire_core.py shows uncommitted changes I did not make; report truncation clause already absent; transport re-decision, selffix metric and completion_gate regex untouched.
- Partial, scripts (atlas, R145): The fallow dupes baseline shrank from 130 to 121 clone groups and a ratchet test keeps the baselines from growing. Remaining: dupes baseline re-saved 130 -> 121 groups and a ratchet test pins it; dead-code baseline already empty; health baseline not re-saved: fallow health exits 1 with 14 new keys from concurrent edits, real refactors remain.
- Partial, scripts (atlas, R154): The orchestrate tuning reference now documents atlas_tuning.py, the recommend-then-confirm autocompact, thinking-token and subagent-model helper. Remaining: atlas_tuning.py documented in the tuning reference; atlas-doctor wiring skipped, file in use (atlas_doctor.py has another worker's change).
- Partial, ninjaone-mcp (armada connector) (atlas, R157): ninjaone-mcp tool descriptions for 11 bare-verb tools now state what they return and when to call them, checked by a static scan test. Remaining: 11 ninjaone descriptions given a Returns clause; ~18 more ninjaone descriptions lack Returns and cipp, connectwise, paylocity are untouched; bundle rebuild blocked (needs Node 22, host has 24) so plugins/armada/mcp/ninjaone/server.mjs is stale.
- Not done (atlas): R022, R063, R071, R092, R125, R134 were attempted and skipped; each stays open in ROADMAP.md with its blocker.
- Changed, ninjaone-mcp (armada connector, R157 partial): 11 tool descriptions gained a Returns clause (`mcp_servers/ninjaone-mcp/src/domains/*.ts`); server 1.8.4. The armada bundle `plugins/armada/mcp/ninjaone/server.mjs` was not rebuilt (no node_modules), so armada stays 2.7.1 until it is.
- Decided (roadmap, 2026-12-16): no CI test workflow, the local git hooks stay the test gate (R022, R063); the global `~/.atlas` projects cleanup is not run (R071); the 12.3.1 scorecard diff is dropped as obsolete (R092).

## 18.1.0 - 2026-12-16

- Fixed, lesson capture (atlas): a worker seat's brief is no longer captured as a user correction. Root cause: `session_ingest.py` `detect_signals` ran the CORRECTION pattern on the first user message of a seat transcript, which is the lead's dispatch brief, so brief wording such as "you did not ..." became a `user_correction` signal and a pinned lesson. Now a prompt that is a dispatch brief (a `SCOPE: <class>/<effort>` line, or two of the GOAL, DELIVERABLE and SUCCESS CRITERIA labels) or runs under `ATLAS_WORKER_NAME` mints no signal, and `memory_capture` extracts no facts under `ATLAS_WORKER_NAME`. A lead prompt is still a correction.
- Fixed, lesson capture (atlas): a sentence fragment (a body that starts with a list marker, a number marker or a bold label, after the "User correction (project):" label) is no longer captured, and `sync` retires one already in the ledger with reason "fragment" (a hand pin is kept; `atlas_trials.py` `is_fragment`).
- Fixed, lesson trials (atlas): an entry labeled with another project's name is neither shown nor trialed at boot (`session_boot_core.py` `_foreign_entry`). Limit: the label must equal the project directory name, so an old entry labeled with a worktree or renamed directory name is hidden.
- Added, lesson trials (atlas): `atlas_trials.py unpin <id>` moves a pinned lesson back to trial with fresh arms (it refuses a lesson that is not pinned); `retire <id> --reason` works on a pinned lesson.
- Changed, lesson trials (atlas): each lesson kind is judged on its own failure signal (`credit` takes `outcomes`): an assumption lesson is clean when the session has no assumption admission, a correction lesson when it has no user correction, other kinds keep the clean flag. A gate block or red test no longer charges assumption or correction lessons. The bench gains a per-kind world (`tools/atlas-lab/scripts/atlas_trials_bench.py --per-kind`, base clean 0.55, effect +0.08, 400 sessions, 20 seeds). Clean flag credit: helpful proven 0.40 of 5, neutral proven 0.60 of 20, harmful proven 0.05. Per kind credit: helpful 0.85, neutral 0.70, harmful 0.00. Limit: per-kind credit proves more helpful lessons and fewer harmful ones, but neutral false promotions did not drop (0.60 to 0.70, worst seed 2 to 3).
- Verified, lesson trials (atlas): first live proof, three real headless sessions on the installed 18.0.0 (`.atlas/.run/research/v181-live.md`, total cost $0.037). Session A (one edit): the 9 assigned trial lessons each got runs=1 clean=1 on exactly the arm the session file names (3 on, 6 off); unassigned lessons stayed 0/0. Session B (question only): no counter moved. Session C (`ATLAS_TRIALS=off`, one edit): no session file and the ledger unchanged. It also found 8 lessons from the user-level memory of other projects trialed in an unrelated project, which the project label filter above addresses. Limit: no lesson has been promoted or retired by live data yet, and the bench does not show fewer false promotions.
- Fixed, mux (atlas): `atlas_mux` separates the state root (team records, board, reports; mapped to the main checkout so the Stop gate finds them) from the work directory (the seat's cwd and the checkout it edits), so seats spawned from a linked worktree work in that worktree; `wait`, `reap` and `status` also find teams recorded under the work directory before this fix (`atlas_mux.py` `_workdir`, `_find_team`; `scripts/test_atlas_mux_root.py`).
- Fixed, Stop gate (atlas): gate (s) no longer counts tmux seat dispatches (rows whose `wave_id` is a team id) as in-process dispatches (`hooks/gate_contract_team.py`). Caveat: an Agent dispatch within the wave gap of a seat row inherits the team id and is then not counted (fails open).
- Fixed, worker env (atlas): an Ollama worker also drops the Claude Platform on AWS and Bedrock Mantle routing and credential variables (`atlas_provider.py` `CLOUD_ENV_KEYS`).
- Fixed, irc tail (atlas): `atlas_irc.py tail` prints ANSI color only on a TTY and honors `NO_COLOR`; `atlas_statusline.py` is not changed.
- Fixed, doctor layout (atlas): a stray `.atlas` that is its own project root is archived to `~/.atlas/archive` instead of being reported and skipped.
- Added, doctor (atlas): a `context-mcp` warn check that claude-mem, context-mode, lean-ctx and ponytail are registered in the Claude config, not on `$PATH`.
- Added, bench (atlas): `bench_hooks.py --bytes` measures the connector credential advisory (549 bytes). The worker inbox wrapper, `docs_drift_watch` and `nudge` are still unmeasured.
- Fixed, telemetry (atlas): `context_tool_health()` takes an optional agent filter so claude and codex token totals are no longer blended.
- Fixed, testing (atlas): `testscope detect` reports unittest suites outside the directory of the detected pytest config, so a nested fixture `pytest.ini` no longer hides them.
- Added, skills (atlas): `skills/EVAL_PROMPTS.json` holds three realistic trigger prompts per skill, checked by `test_skill_eval_prompts.py`. The prompts are not yet run against a model.
- Fixed, knowbe4-mcp (armada connector): a 403, 404 or 429 from the KnowBe4 API classifies as FORBIDDEN, NOT_FOUND or RATE_LIMITED instead of INTERNAL_ERROR (`mcp_servers/knowbe4-mcp/src/utils/client.ts`). vitest was not run here (no `node_modules`); the same assertions ran under node.

## 18.0.0 - 2026-12-15

- Added, lesson trials (atlas): each model-inferred lesson in `.atlas/memory/MEMORY.md` is on a randomized trial. Session start shows the lessons that fit one capped slot of 900 chars (`ATLAS_TRIALS_SLOT_CHARS`; 17.x had 380 and its slot always held the first entry; with trials on the session start text is up to about 520 chars longer, about 130 tokens, and the 3500 boot limit grows by the same 520): one pinned correction rotating by session id, then proven lessons, then lessons on trial assigned on, never retired ones, and only lessons shown are credited as shown; it adds one line `atlas trials: ...`, and falls back to every lesson on any engine error. SessionEnd of a lead session credits the outcome to the on and off arms of the lessons it was assigned (idempotent per session): counted means a code file changed or a dispatch ran; clean means no gate block, no failing final test run, no user correction and no assumption admission. Lessons are promoted to proven or retired; user corrections are pinned and never trialed; worker seats and subagents never credit. CLI `scripts/atlas_trials.py` (`status`, `explain`, `pin`, `retire`, `revive`, `credit`); `ATLAS_TRIALS=off` restores the 17.x boot. The ledger is written under a flock; the harmful retire line is p_better 0.01 (`ATLAS_TRIALS_RETIRE_AT`, `ATLAS_TRIALS_DEMOTE_BELOW`). It writes only `.atlas/memory/trials.json`, `.atlas/memory/trials.lock` and `.atlas/.run/trials/`. Tests: `hooks/test_lesson_trials_wiring.py`, `scripts/test_atlas_trials.py`, `LessonTrialsWriteContract` in `hooks/test_atlas_contract.py`. Docs: `plugins/atlas/README.md` and `docs/reference/atlas-reference.md` (Lesson trials). Bench numbers: docs/audits/2026-12-15_atlas-18.0.0-lesson-trials.md.

## 17.56.2 - 2026-12-15

- Fixed, lead inline limit in live sessions (atlas): the limit passed its tests but never fired. Read-only calls (native Read, Grep and Glob, read-only shell, and the context-mode and lean-ctx read, search, compose and execute tools) returned before the count, so the lead's lookups, the bulk of its inline traffic, were unlimited. Read-only work now has its own limit, `ATLAS_INLINE_READ_LIMIT` (default 12 since the last dispatch, 0 disables), and the deny names the fix: spawn an explorer seat. As with the 7-op deny, a simple resolved task with no team launched in the run stays exempt. Team commands, bookkeeping, git, test and gate runs, and reads under `docs/`, `.atlas/` and of `report:` paths are still never counted.

## 17.56.1 - 2026-12-15

- Reverted, status line under the fullscreen renderer (atlas): the status line prints the same rows as 17.55.1 again. The two-row fullscreen form added in 17.56.0 changed the status line output without being asked for and is removed. The doctor `display-renderer` check still passes under fullscreen and `atlas_doctor.py --fix` still never writes `"tui"`.

## 17.56.0 - 2026-12-15

- Changed, seat reports (atlas): the worker brief caps the final report at 1200 chars and routes work by job across the tool set: lean-ctx to read and search code, context-mode for tests, builds, logs and big output, claude-mem search before re-discovering prior work, fallow for JS/TS dead code and impact. Workers may now call the read-only claude-mem search tools and five read-only fallow tools without a prompt. `atlas_mux.py wait` prints each seat's STATUS line and up to 3 EVIDENCE lines, so the lead opens a `report:` path only on a failure or a missing detail. The short `spawn-team` and `reap` output keeps only what the lead acts on; `--json` is unchanged.
- Added, task size cap (atlas): `spawn-team` refuses a member task over `ATLAS_TASK_MAX_CHARS` (default 8000, 0 disables) and names the fix: split it with `## member:` headings or into more teams.
- Changed, phase headers (atlas): the lead sends one header-only line at each phase change, then one full reply when complete, blocked or needing a decision (output style, session boot text, `CLAUDE.md`).
- Fixed, status line under the fullscreen renderer (atlas): with `"tui": "fullscreen"` or `CLAUDE_CODE_NO_FLICKER=1` the status line prints two colored rows (the usual first row, then phase, live count, gates and verified age) in place of the tall grid that fullscreen cut off. The doctor `display-renderer` check passes under fullscreen and `atlas_doctor.py --fix` no longer writes `"tui"`.
- Fixed, lead inline limit (atlas): the inline-work counter counts the context-mode and lean-ctx shell, read and search tools like native Bash and Read, so the 7th inline op since the last dispatch is denied whichever tool makes it. Bookkeeping commands, git, and `docs/` and `.atlas/` work stay exempt.

## 17.55.1 - 2026-12-14

- Fixed, skill lint findings (atlas): cleared four classes of NVIDIA SkillEvaluator 1.4.0 Tier 1 findings with no behavior change. Seven skills gained a top-level heading, two `atlas-wiki` references no longer carry a personal path, five `argument-hint` fields use `[name]` instead of `<name>`, and three unparseable links (`atlas-audit`, `atlas-orchestrate`, the `atlas-readme` seed template) are now plain text.

## 17.55.0 - 2026-12-14

- Added, doctor check `analytics-delivery` (atlas): a WARN when usage analytics is on, the last send failed or was refused, and no send has succeeded for 7 days or more. It measures the 7 days from `ok_at`; without one it falls back to the weekly counters. `atlas_doctor.analytics_delivery_check`; tests in `test_atlas_doctor.py`.
- Removed, turn scoring leftovers (atlas; the scorer was removed earlier): the status line "scoring" text (`atlas_status_segment.py`), the dashboard Improve page score chart and the `scores` field of `/api/v2/improve` (`improve.js`, `atlas_dash_insights.py`), and the TypeSafe section of `.env.template`. The `turn_scores` table is kept.
- Fixed, self-fix verify (atlas): a `python -m ...` check runs with the target repo's `.venv/bin/python`, then `venv/bin/python`, when present. A check that cannot start (runner missing, OS error, no `pytest` or `unittest` module) sets the finding to `review` instead of going through the failed-verify path, and is not retried automatically. `atlas_selffix._with_venv_python`, `_verify`.
- Fixed, polling gone tmux targets (atlas): a gone target is logged once and its launch record is not probed again (`atlas_launch.launch_live`, held per process), `atlas_mux.py wait` ends when the team session is gone, and `atlas_mux.log` rotates at 2 MiB keeping 2 old files.
- Fixed, telemetry labels (atlas): `atlas_doctor.py --enrich-facet` stores `outcome` as `success`, `partial`, `failed`, `blocked`, `unclear` or `uningested`, maps known synonyms (`atlas_db.canonical_outcome`) and exits 2 on any other value. The dashboard dispatch card counts old `atlas:<role>` rows together with the bare role.
- Fixed, dispatch rows (atlas): rows written by `atlas_mux.py` carry the seat model for held verifier seats and for members with no spawn result, instead of NULL. Existing rows are not backfilled. `atlas_mux._log_wave`; tests in `test_atlas_mux_more.py`.
- Fixed, self-fix states (atlas): a failed auto-commit sets the finding to `review` with the first line of the git error; "worker made no commits" says the worktree was clean, and a missing worktree says no worker changes could be collected; `retry()` accepts `review` and re-verifies the existing branch; verify puts the sandbox first on `PYTHONPATH`, so an editable install cannot make it import the base checkout. `atlas_selffix._verify`, `_import_roots`, `retry`; tests in `test_atlas_selffix_more.py`.
- Fixed, hooks (atlas): SubagentStop resolves the finishing member from the `agent-<id>.meta.json` file beside the agent transcript, and an unresolved stop records one fault per channel; a JSON-string `tool_input` is parsed, and wrong-type payloads from an unsupported harness are silent; a permission error on the channel registry is reported as unreadable, once, with no copy made. `worker_report_gate_core._member_from_meta`, `atlas_hook_guard.py`, `atlas_todo.py`.
- Fixed, improvement ledger (atlas): baseline and remeasure store their windows for the windowed metrics; every unmeasurable, regressed and not_reproduced verdict has a reason, with an idempotent backfill for old rows (`atlas_doctor.py --ledger` or `--remeasure`); the dashboard remeasure uses the same code as the CLI (`doctor_measure.remeasure_one`). `doctor_measure.py`, `atlas_db.py`, `atlas_dash_insights.py`.
- Fixed, maintenance (atlas): `.atlas/.run/logs` is capped at 50 MB (oldest first, files from the last 24 hours kept); maintenance refuses a non-project root; `register_project` refuses a directory under a temp root when the database is a durable one; `atlas_doctor.py --purge-tmp-sessions` also removes temp project rows that nothing references. `atlas_maint.py`, `atlas_db.not_a_project_root`, `atlas_doctor.purge_tmp_projects`.
- Removed, dashboard settings (atlas): the settings page no longer lists a "Turn scoring" category, and an old `?cat=scoring` link opens the Dashboard tab. `dashboard_ui/js/pages/settings.js`.
- Fixed, analytics delivery (atlas and telemetry server): `sent.jsonl` keeps one record per week (the latest payload); `last_send.json` stores `ok_at`, which the doctor `analytics-delivery` check uses for an exact 7-day rule; the server logs a storage failure (error name and message, nonce masked); `/api/health` reports `storage_read` and `storage_write` separately and returns 503 when either fails. Server changes take effect only after a redeploy. `atlas_analytics.py`, `atlas_doctor.analytics_delivery_check`, `telemetry/server/api/ingest.js`, `api/health.js`, `lib/store.js`.
- Fixed, friction signals (atlas): the `assumption_admission` detector requires a first-person subject and ignores quoted mentions. On the labelled 14-day set precision went from 28.6% to 92.3% with 100% recall; the rule was written against that set, so expect lower precision on new data. `session_ingest.ADMISSION`; tests in `test_session_ingest.py`.
- Fixed, tests (atlas): the shared test isolation sets `ATLAS_MAINT=off`, so test runs no longer start maintenance against the real repository; the cmux doctor test no longer depends on a subprocess timeout. `_test_isolation.py`, `test_atlas_doctor.py`.

## 17.54.0 - 2026-12-10

- Changed, every atlas role runs as a background tmux seat (atlas): with tmux on PATH the dispatch hook now denies an in-process `atlas:*` Agent dispatch for closing and read-only roles too (planner, verifier, completeness-critic, docs-curator, docs-auditor, explorer, db-prober) and names `atlas_mux.py spawn-team --role <role> ...`, which starts exactly one seat. No atlas subagent is listed below the prompt box. Without tmux, under omp, or with `ATLAS_TEAM_GATE=off` the roles run in-process as before. `tripwire_dispatch_spec._team_blocks`, `_team_note`; `prompt_optimizer_core` routing text.
- Added, `atlas_mux.py` (atlas): `spawn-team --role R` builds a one-seat team of any of the 11 roles with the matrix model and tools profile; `wait --team T --max-s N` returns `team T: still running after Ns (k/m reported)` with exit 0 and kills nothing, so a lead can loop it in the foreground; `wait` prints `report: <path>` under each member's STATUS line. Tests `test_atlas_mux_roles.py`.
- Changed, the lead waits in its turn and sends one reply (atlas): the output style, orchestrate skill, `subagent-kit.md`, `laws-and-gates.md`, the session boot text, the (w) gate text and the repo `CLAUDE.md` gates block tell the lead to run `wait --max-s 570` as a foreground call and repeat it, not to end the turn or send an empty reply, and to send one reply when the request is complete, blocked or needs a decision. The completion gate lets a Stop through with no block when a lead background shell or Monitor job is running and the status header phase is not `done` (`completion_gate_core._main`, tests `BackgroundJobStopTest`). Known ceiling: a job that never exits keeps the gate quiet until the lead claims done.
- Fixed, lead inline work through lean-ctx was never counted or denied (atlas): `event_dispatch.select()` now sends `ctx_patch`, `ctx_shell` and `shell` MCP calls to `dispatch_tripwire`, which treats them as Edit and Bash. The simple-task exemption ends at the second distinct target-code file in a run. Lead-facing text now says: at most one target file and a handful of reads inline, anything more goes to a worker. Tests `test_fix_simple_inline.py`, `test_lean_ctx_edit_and_shell_tools_select_the_tripwire`.
- Fixed, doctor delegation rate counted worker sessions (atlas): `mine_colony_adherence` measures delegation over lead sessions only and counts a `spawn-team` call as a dispatch. Before, 151 of 152 "non-delegating" edit sessions in 14 days were workers. Tests in `test_colony_adherence.py`.
- Fixed, session boot text over its budget dropped the dashboard line (atlas): the boot head is shorter and prints the plugin scripts path once, so the text fits 3500 characters in an unscaffolded project at a long checkout path.
- Fixed, doctor warnings that `--fix` could never clear (atlas): three checks promised a repair `--fix` does not make. `atlas-layout` now says a container folder (a `.atlas` in a parent of the project) is not moved and to run the `mv` command `--fix` prints. `project-memory` no longer counts remeasure stamps, which the migration always skips, and `--fix` prints one line of counts (`memory migration: moved N, stamped N, left N (...)`) instead of the raw plan, which put the full text of other projects' memory entries on the terminal. `project-identity` warns only for rows `--fix` re-points (rows that own runs or facets and have a valid root to move to), reports the rest as information, and `--fix` prints `project identity: rows re-pointed N, nothing to re-point M`. Tests `HonestFixWarningTest` in `test_atlas_doctor_layout.py`.
- Fixed, stale carried todos block an unrelated session (atlas): `atlas_todo.open_items` no longer counts a row that `carry_over` brought from an earlier session until the current session updates it (`updated_at` later than `carried_at`). Completion-gate condition (i) and `counts()["open"]` read that rule, so a carried row still shows on the board and the boot line but does not block Stop. Telemetry before the change: (i) blocked 41 Stops in 19 sessions in 14 days. Test `test_open_items_skips_a_carried_row_until_this_session_touches_it`.
- Fixed, verifier coverage read 0.00 for test-verified work (atlas): `atlas_finding.py` logs one `finding:verified` event on the current run when it writes a `verified` finding, and `atlas_db.verifier_coverage` and `derive_run_metrics` count each such finding as one verification next to verifier dispatches (`_run_coverage_counts`). The 1.0 cap stays. Known limits: a `verified` stamp is counted whether or not a test ran, an `atlas:verifier` that also stamps counts twice, and a stamp written inside a tmux worker lands on the worker's run, not the lead's. Old runs keep their stored value.
- Fixed, doctor reported real zeros as fabricated (atlas): `mine_facet_uningested_hardcoded_zero` no longer flags `dispatch_count = 0` on an un-ingested facets row. `chronicle_facet.py` writes that zero on purpose for a run with no dispatches, so the finding re-opened on every fresh session and its proposed backfill erased real values. The upkeep backfill in `atlas_maint._db_part` had the same fault and no longer touches `dispatch_count`. Tests `test_facet_uningested_zero_dispatch_count_is_real` and `test_facets_backfill_keeps_real_dispatch_count_zero`.
- Fixed, agent names cut at the tail made sibling workers look alike (atlas mod): the band, the SUBAGENTS lanes, the agent table and the side panel's team view size the name column to the longest name (`nameColW`) and, where a name still does not fit, drop its role prefix and then cut it in the middle so the tail survives (`fitName`). The channel tab's quiet-senders list uses `fitName` too, and the uncalled `teamBody` panel renderer is removed. Tests in `chomp-lanes.test.ts`, `mission-layout.test.ts`, `mission-panel.test.ts` and `panel-layout.test.ts`.

## 17.53.1 - 2026-12-09

- Fixed, with tmux on PATH a user-level or built-in agent type (`Code Reviewer`, `general-purpose`, `Explore`) is routed to a tmux team, one worker per dispatch, instead of running in-process below the prompt box. The two dispatch rules trimmed from the output style and the atlas-orchestrate skill in 17.53.0 are back. `ATLAS_TEAM_GATE=off` disables the route.

## 17.53.0 - 2026-12-09
- Added, the mod never reads idle while work is open: the lead lane shows `waiting: <task>` while a lead background task runs (Bash in the background, Monitor, a backgrounded MCP call) and `gate open: (letters)` while the last Stop was blocked; the band reads working in both. A task ends on its notification, a TaskStop/KillShell, or its own timeout (else 2 h).
- Fixed, team workers no longer die at spawn when their tmux pane starts in a deleted directory.
- Fixed, `fallow_gate.py` records a fault for a payload that is not valid UTF-8 on Python before 3.15 too.
- Fixed, audit 2026-12-09: settings writes refuse an unparseable file; the statusline save is atomic; sensitive dashboard GETs need the token; `atlas_doctor.py --fix` keeps local work; the optimizer's local HTTP call ignores proxies; gate test-run credit needs a passing run; team workers get a grace period and a salvage patch at the time budget.
- Changed, gate block messages end in one `-> ` step (the inline-edit denial still says why); explorer seats on `audit/*` run on sonnet; `references/env.md` documents every `ATLAS_*` variable.
- Changed, `atlas_doctor.py`, `completion_gate_core.py` and `dispatch_tripwire_core.py` are split into sibling modules with no behavior change; maintainer eval tooling moved out of the plugin to `tools/atlas-lab/`.
- Tests, `mod/host/lead-wait.test.ts`, `scripts/test_atlas_mux_deleted_cwd.py`.

## 17.52.3 - 2026-12-09
- Fixed, finished todo rows (archived, completed or dropped) are no longer probed with tmux for a live worker (`atlas_todo.launch_finished`, used by `_probe_launches` and the dashboard `_todo_view`). Dead rows were probed on every carry and sweep, about 14 ms each.
- Tests, `scripts/test_atlas_todo_launch_probe.py`.

## 17.52.2 - 2026-12-09
- Added, `ATLAS_TEAM_DEBUG=1`: an opt-in trace of every step that fills the sidebar status tab's TEAM section, written to `.atlas/.run/team-debug.jsonl` (last 500 lines, an event only when its fields change): timer `arm`/`sleep` (`host/rest.ts`), `agent-list` and `agent-list-error` from `$.agent.list()`, `mux` and `mux-skip` from the tmux team poll, the built `squad` (`host/poll.ts`) and the workers the `pane` render drew (`host/hooks.ts`). State lives in module variables (`host/team-trace.ts`), never `$.state`, so it is safe inside a render. Off by default. For the open report of TEAM reading idle while subagents run.
- Tests, `mod/host/team-trace.test.ts`.

## 17.52.1 - 2026-12-09
- Fixed, status tab PLAN showed one copy of the prompt per phase (`[research] <prompt>` ... `[verify] <prompt>`): `prompt_optimizer_core.plan_upfront` and its `ATLAS_PLAN_UPFRONT` knob are removed, and the (o) block reason asks for `[implement] `/`[verify] ` re-tags on the model's own todo steps instead of an `atlas_todo.py scaffold` run.
- Fixed, Stop gate block loops: a reply with no tool call since the block it answers ends the block chain on that repeat (`_idle_since_last_block`, `_idle_repeat`); sets holding (n) or (r) keep the cap of 3.
- Fixed, gate re-run shortcut: a test command redirected to a plain file (`> out.txt 2>&1`, `>> log`, `&> log`) is re-run without the redirect, so a green run clears (m).
- Tests, `hooks/test_gate_friction_2026_12_09.py`; `test_o_names_missing_phases_and_both_fixes` updated.

## 17.52.0 - 2026-12-09
- Added, Chomp-bot lanes: the whole TODO and SUBAGENTS block above the prompt is one text row per lane, with no TODO tree, title or column row (`ATLAS_HUD_AGENTS=table` restores the tree and the table). A lane is name, state mark, a 7 cell clock, a five cell robot head (eye, jaw that goes ajar two cells before a bite and chomps while an item passes) and a track of braille beetles. Every open todo is a beetle in its owner's lane, queued with that agent's tool calls; todos with no owner (or owned by the lead) get a `lead` lane. A completed todo moves to the front and is swallowed; a cancelled one is removed. Done and failed lanes show a smile or X, the outcome and the final time for 3 s after the agent stops, then leave and the block shrinks. Ascii falls back to a plain text row. Preview: `bun mod/view/hud/chomp-demo.ts --play` from `plugins/atlas`.
- Tests, `test_init_adds_improvement_windows_to_db_stamped_4` guards the schema 5 bump: a DB stamped 4 must gain the `improvements` remeasure window columns on `atlas_db.init`, so `--remeasure` no longer fails with "no such column: remeasure_window_start".

## 17.51.1 - 2026-12-08
- Fixed, every tracked changelog held banned typography (em and en dashes, curly quotes, ellipsis outside code); replaced with plain ASCII punctuation, text otherwise unchanged. New `ChangelogTypographyContract` in `test_atlas_contract.py` fails with `file:line` when one returns (fenced blocks and inline code spans are exempt).
- Fixed, atlas lock files under `.atlas/` could still be committed by projects running atlas <= 17.50: `gitignore.seed` and this repo's `.gitignore` now re-exclude `.atlas/**/*.lock` after the allowlist (package-lock.json, bun.lock, yarn.lock and uv.lock stay trackable), the gitignore repair procedure names the rule, and `test_validate_gitignore.py` checks it with `git check-ignore`.

## 17.51.0 - 2026-12-08
- Fixed, `test_atlas_crew.SupervisorOverlapTests.test_green_check_guard_shares_interpreters_between_plain_pytest_checks` failed under plain unittest on an interpreter without pytest (it builds `{sys.executable} -m pytest` checks); it now carries the file's `NEEDS_PYTEST` skip guard like its siblings. Test-only.
- Fixed, `test_atlas_done_claim_positives.py` failed on any machine whose global git config sets `core.hooksPath` (or signing, templates): `scripts/_test_isolation.py` now isolates git for the whole test process and its children: `GIT_CONFIG_GLOBAL` points at an empty file in the test tempdir, plus `GIT_CONFIG_NOSYSTEM=1`, `GIT_TERMINAL_PROMPT=0` and a fixture author/committer identity. Every atlas test that builds a git repo is covered, not one file; `conftest.py` imports it so collected modules cannot skip it. Product git behavior is unchanged.
- Fixed, Ctrl-C typed in a worker's tmux pane never reached claude when the process that started the tmux server had SIGINT blocked (a harness, CI runner or `bash scripts/gate.sh full`; `test_ctrl_c_typed_in_the_pane_reaches_claude` failed there and passed standalone). A blocked signal mask survives exec, tmux gives its panes the mask of whoever started the server, and a blocked SIGINT is never delivered. `cmd_worker` now launches claude through a tiny `_SIGNAL_SHIM` that unblocks SIGINT and SIGQUIT, resets both to default, and execs claude (same pid, own process group as before). A shim rather than `preexec_fn`, because the pane feed and IRC threads can be running at launch. A missing claude still ends the worker with exit 127 and the "not found on PATH" line in its log. Test: `LiveTmuxWorkerTests` now starts a private tmux server (own `TMUX_TMPDIR`) with SIGINT blocked; it fails without the shim and passes with it. Second cause: `_hand_terminal` (which makes claude's group the pane's foreground group) found the terminal only through the wrapper's stdout, and skipped the hand-off when stdout was a pipe, as under a `lean-ctx -c` default-shell wrapper, `| tee` or any logging shell; the pane's Ctrl-C then went to the wrapper's group. It now takes the first of stdin, stdout, stderr that is a terminal, else opens `/dev/tty`, restores on the same fd and closes it; with no controlling terminal it still returns None. Test: `test_ctrl_c_reaches_claude_when_the_wrapper_stdout_is_piped` (pane command `... | cat`) fails without this and passes with it.
- Fixed, atlas left untracked `*.lock` files in committed `.atlas/` dirs (`.atlas/memory/lessons.json.lock`, `quality.json.lock`) in every project: `atlas_memory._file_lock` now puts the lock for a file under a durable `.atlas/` dir in `.atlas/.run/locks/<name>.<sha256(resolved path)[:12]>.lock`, so all writers of one file still share one lock. Files outside `.atlas/` and under `.atlas/.run/` keep `<file>.lock` beside them. Test: `LockPlacementTest` in `test_atlas_memory_more.py`.
- Fixed, the repo `.gitignore` comments held em dashes (banned Unicode, `validate_gitignore.sh` failed); replaced with hyphens, no pattern changed. `test_scaffold_docs.py` now asserts the seeded `.gitignore` decodes as ASCII.
- Fixed, `validate_gitignore.sh` pairing rule failed every correct selective allowlist (`!scripts/` then `!scripts/gate.sh`): a `!dir/` now fails only when nothing is re-included under it (neither `!dir/**` nor any `!dir/<child>`). `references/gitignore.md` states the new rule; three tests in `test_validate_gitignore.py`.
- Fixed, `validate_gitignore.sh` secret-leak check (3) prefix-matched `!**/.env` and so failed the safe templates `!**/.env.template|.env.example|.env.sample`, while missing `!.env`, `!.env.*` and `!**/.env.local`. It now flags any re-include whose last path segment contains `.env`, except the three explicit template names (any dir prefix). Two tests in `test_validate_gitignore.py`.

## 17.50.0 - 2026-12-08
- Fixed, atlas-taste finish gate never ran and blocked every Stop: the skill's Stop hook used `${CLAUDE_SKILL_DIR}`, which Claude Code does not substitute in hook commands (probed with `claude -p` 2.1.339: the variable is empty, `${CLAUDE_PLUGIN_ROOT}` is set). The command became `python3 "/scripts/taste_check.py"`, which exits 2, and Stop exit 2 blocks. Now `${CLAUDE_PLUGIN_ROOT}/skills/atlas-taste/scripts/taste_check.py`. Contract test `test_skill_frontmatter_hooks_do_not_use_skill_dir` keeps any skill frontmatter from using it.
- Fixed, atlas-taste check: `oklch()`, `oklab()`, `lab()`, `lch()`, `hwb()` and `color()` are read as token values and flagged as raw colors (Tailwind v4 `@theme` tokens are oklch, so a v4 project loaded no color tokens and raw oklch passed). Gate `--rounds N` now blocks N times before giving up (it blocked N-1).
- Fixed, atlas-setup: `plugin-health.py` prints SKIP instead of a vacuous PASS when the manifest declares no count; `validate_gitignore.sh` names the lines with banned Unicode; both accept `-h`/`--help`.
- Fixed, atlas-doctor: `--ledger` rounds metric values to 3 significant digits; the 10 CLI flags no skill documented are listed in `skills/atlas-doctor/references/cli-flags.md`.
- Fixed, atlas mod did not load in live Claude Code: the 2026-12-07 fallow cleanup imported state atoms from `mod/host/atoms.ts`, and Claude Code's mod loader only accepts an atom declared in the file that uses it (`hooks.ts` line 82 `update($, paneOpenedState, ...)` rejected). The atoms are declared locally again; `mod/host/atoms-local.test.ts` guards it. `atlas_mod_gate.py --live --require-live`: PASS (was FAIL).
- Fixed, repo gate (`scripts/gate.sh`, `scripts/gate-slow.txt`): the herdr-web-ui step, the `./colony` test path and slow-list entries for deleted test files are removed after the herdr removal.
- Fixed, `test_connectors_wiring.py`: the public CIPP OAuth client id is exempt from the empty-default rule when passed through a `*CLIENT_ID*` env var as well as `oauth.clientId`.
- Changed, fallow gate clean for this release (`fallow audit --base origin/main`: 0 introduced, was 29): `mod/view/panel/status-graphics.ts` and `mod/design/gantt.ts` split into small helpers with byte-identical output; the per-file atom declarations in `mod/host/handlers.ts`/`hooks.ts` carry a duplication suppression with the loader reason; `omp/channel-view.ts` and `omp/todo-fallback.ts` share one helper.
- Fixed, sidebar golden fixture regenerated for the intended category-colour change; armada bundles rebuilt (Node 22) so the provenance hashes match the sources.
- Fixed, `omp/index.ts` `resolveLeanReplacement`/`resolveLeanToolRoute`, `contracts/native-tools.json` `leanOnlyBareTools`: a bare `ctx_search` counts as lean-ctx only when a lean-only bare tool (`ctx_read`, `ctx_tree`, ...) is also active. context-mode's own bare `ctx_search` (indexed content only) no longer makes native grep/bash get denied. Shell's `ctx_execute` surrogate is unchanged.

## 17.49.0 - 2026-12-03
- Added, run quality loop (`scripts/atlas_quality.py`): every Stop scores the prompt's work 0-100 from the transcript's test runs and a git working-tree snapshot taken at prompt start. 100, minus 40 for changed code with no test run, minus 40 for a red final run, minus 10 per earlier red run and per gate block (each at most 30), minus 30 when the ratchet fired. A prompt that changes no code and runs no test is recorded unscored. Rows go to `.atlas/memory/quality.json`. `atlas_quality.py report|rebaseline|json --root .`; `ATLAS_QUALITY=off` turns it off.
- Added, contract rule `t` (`contracts/operating-contract.json`, `hooks/completion_gate_core.py`): the passing-test count per test command only rises; a Stop that ends with fewer passing tests than the accepted baseline is blocked. `atlas_quality.py rebaseline` accepts an intended drop.
- Added, feed (`hooks/prompt_optimizer_core.py`): the next prompt gets at most 600 characters of measured facts: tests that failed in the last 5 scored runs with their first error line, code the last run left untested with the project's test command, and the baseline the gate enforces. A clean history adds nothing.
- Added, visibility: an accepted Stop prints `atlas quality: this run N/100 (+d vs last run, best B of N before) | tests ... | Ns`; `scripts/atlas_status_segment.py` adds `quality N (+d)` to the status line (Claude Code and omp).
- Fixed, before release: code changed through Bash was not counted (a live run added a function with `printf >> money.py` and was recorded as a chat row); the git snapshot counts it. A test command echoed in a (t) reason is clipped to 80 characters without newlines or backticks; the Stop emit sites are re-pinned in `hooks/test_untrusted_fence.py`.
- Measured: live nested sessions, 3 prompts, 3 runs per arm on one fixture. Prompt 3 scored 100 in 3 of 3 runs with the loop (the model ran the suite after being told the last run left code untested) and 60 in 3 of 3 runs with the store reset. Tests: 20 in `test_atlas_quality.py`, 2 in `QualityRatchetGateTest`, 4 status-segment tests; seeded faults fail 4 and 2 of them.
- Evidence: `docs/audits/2026-12-03_atlas-17.49.0-quality-loop.md`.

## 17.48.0 - 2026-12-02
- Added, global Claude settings check (`scripts/atlas_claude_settings.py`, data file `contracts/claude-global-settings.json`): verifies that the user's global settings (`~/.claude/settings.json`, or `$CLAUDE_CONFIG_DIR/settings.json`) deny EnterPlanMode, ExitPlanMode, DesignSync, NotebookEdit, SendMessage, PushNotification, RemoteTrigger, ReportFindings, ScheduleWakeup, AskUserQuestion, CronCreate, CronDelete and CronList, and set disableBundledSkills, disableWorkflows, disableRemoteControl, disableClaudeAiConnectors and disableArtifact to true. `check` exits 0 (ok), 1 (drift) or 2 (error). `ensure` appends missing list entries, sets the flags, keeps every other key and its order, writes a timestamped backup first, writes atomically through symlinks, refuses invalid JSON, is idempotent and has `--dry-run`. Edit the data file to change what Atlas enforces.
- Added, SessionStart reports drift (report only; `ATLAS_CLAUDE_SETTINGS=off` silences it) and, when those tools are denied, adds a short "Atlas fallbacks" line. `atlas_doctor.py --fix` (and `/atlas:atlas-setup` repair `--fix`) applies the merge; the doctor shows a `claude-settings` warn row.
- Changed, denied-tool fallbacks in skills, the output style, references and agents: AskUserQuestion denied means `DECISION NEEDED:` at the top of the reply, then end the turn; ScheduleWakeup or Cron denied, or `/loop` absent, means iterate in the turn or hand the user the `/loop` line; disableWorkflows means a tmux team (`spawn-team`); SendMessage denied means a board note plus the final report.
- Note, doc check: every key is in the Claude Code settings and tools reference except DesignSync (no entry; a deny rule naming an unknown tool gives a startup warning). `disableArtifact` is documented as deprecated in favour of `enableArtifact`. A bare tool name in `permissions.deny` removes the tool from the model's context.
- Fixed, before release (found by an adversarial review): `ensure` crashed on `"permissions": null` or `"deny": null` (now repaired as absent); a write by Claude Code between Atlas's read and its replace was overwritten (now the bytes are compared right before the replace, and on a mismatch nothing is written, status `invalid`, re-run); a backup made by a run that wrote nothing is removed; a read-only settings file is refused; NaN or Infinity is refused instead of re-emitted as invalid JSON.
- Fixed, `omp/gen-agents.ts`: the new SendMessage fallback text is rewritten for omp agents, so the generator test passes; `skills/atlas-orchestrate/references/laws-and-gates.md` gains the `## Contents` list it needs at over 100 lines.
- Evidence: `docs/audits/2026-12-02_atlas-17.48.0-claude-settings.md`.

## 17.47.0 - 2026-12-01
- Added, contract rules table (`contracts/operating-contract.json` `rules`): one entry per Stop-gate letter with name, gates-tab label, one-line fix, lesson and the earlier hook that checks it. `hooks/completion_gate_core.py` and `scripts/atlas_gates.py` read it instead of their own literal copies; `hooks/test_atlas_contract.py` fails when the gate can emit an undeclared letter. New letter `w` (running team unwatched) is declared.
- Added, accepted-state ledger (`hooks/completion_gate_core.py`): an allowed Stop records the working tree it accepted; the next prompt's (m) check compares against it instead of the SessionStart snapshot. Code the gate already accepted is no longer blocked again on a later prompt; a new inline edit still blocks.
- Added, contract lesson loop (`scripts/atlas_lessons.py` contract section, `hooks/prompt_optimizer_core.py`): a Stop block records its letters in `.atlas/memory/lessons.json`; a rule that blocked in this session or in 2+ sessions is injected at the next prompt as a before-you-act reminder (at most 3 rules, 520 chars, nothing when none blocked); a shown rule that does not block again counts a win, 5 wins graduate it, a new block revives it. The terminal gets one line on the first reminder and on a graduation. `atlas_lessons.py contract` prints the table; `ATLAS_CONTRACT_LEARN=off` turns learning off. The gate still checks every rule every time.
- Measured: replay F6 (prompt 2 ships accepted code, prompt 3 asks what is left) 3 blocks to 0 and 1268 injected tokens to 0, control C5 still blocks 3 times. Live (3-prompt sessions): the false (m) block on prompt 3 went from 2 of 2 base runs to 0 of 4 new runs; total blocks per run 1.0 to 0.75 (n=2 vs 4, the rest are real blocks). Tests: 15 new, 14 failed on 17.46.0. Audit: `docs/audits/2026-12-01_atlas-17.47.0-contract-guardrail-loop.md`.

## 17.46.0 - 2026-12-01
- Changed, Stop gate (`hooks/completion_gate_core.py`): the (h) ROADMAP and (q) worker-branch checks are scoped to this run, so items and branches from older runs no longer block. A reply that ends in a question to the user, or carries a `DECISION NEEDED:` line, yields instead of being blocked on h, i, j or q. A block chain no longer restarts its count when only dispatches happened between Stops. The (h) message names the new reconcile command.
- Added, `scripts/atlas_roadmap.py reconcile`: moves done ROADMAP items to the CHANGELOG. The docs-curator runs it as step 0.
- Changed, dispatch tripwire (`hooks/dispatch_tripwire_core.py`): read-only shell (jq, diff, wc, sort, read-only gh, `gh api` GET, `make -n`, redirects to /dev/null, /tmp or `.atlas/.run`) no longer counts toward the inline-op limit; the edit deny message lists only the reasons that apply. Prompt optimizer: read-only classes get the in-process parallel nudge again (the team routing came in 047f9a1, 17.35.0).
- Fixed, `scripts/session_ingest.py`, `scripts/turn_scoring.py`, `scripts/atlas_todo.py`: machine turns no longer count as prompts, correction detection is wider, the scorer keeps the head and tail of a reply, and the closing tally is built from DB dispatches.
- Changed, `scripts/atlas_doctor.py` improvement ledger: fixed non-overlapping baseline and remeasure windows, a `not-measured` verdict, and a `--ledger` flag.
- Fixed, `hooks/test_atlas_contract.py`: repo-level tests skip when run from an installed copy (9 `FileNotFoundError` failures before, 0 now), with a guard so a broken source tree cannot skip silently.
- Changed, mods: empty panels no longer say "no tasks yet", "none running yet", "no runs yet" or "no agents yet". They say idle plus live info, e.g. `PLAN  idle · 4 gates armed`, `RUNS  idle · 4 gates armed`, `◌ idle · up 12m ▸ details`. Evidence: `.atlas/evidence/mods-g-before.txt`, `mods-g-after.txt`.
- Measured (`scripts/replay_friction.py`, reps=5, f0b5cab vs this tree, `.atlas/evidence/bench-run1.txt`): Stop blocks per human prompt 27 to 12 across 9 scenarios, tripwire denials 9 to 6, injected hook tokens 6146 to 3891 (chars/4 estimate), hook wall time 9596 ms to 6928 ms; all four controls still block.

## 17.45.0 - 2026-11-30
- Changed, prompts (skills, agents, references, output style): every rule follows the current Claude prompting guides. A hard rule keeps "never" with its reason in the same sentence; other rules state the condition or the ask; repeated rules are deleted; ALL-CAPS emphasis is gone (data values such as severities are in backticks). "never" sentences with no reason across the plugin's markdown: 569 to 231, of which 196 left are changelogs, READMEs and product docs. Audit: `docs/audits/2026-11-30_atlas-armada-prompting-lessons.md`.
- Added, `references/agent-common.md` "Checks that count": a check counts only when it exercises the change (a syntax-only check or one that failed to start does not); missing declared dependencies are installed with the project's own package manager, not sudo; EVIDENCE names any check not run. Implementer and test-engineer point at it. The operating contract's Verify step says the same.
- Added, scope stop (`references/operating-contract.md`, `references/agent-common.md`): when the asked work is done and its checks pass, stop; no unrequested features, tests, docs or extra review rounds, and a request for ideas or a plan gets that and no build. Versions, prices, limits and rules are looked up before they are stated.
- Changed, skill and agent descriptions: each says when to use it (Agent Skills spec). The verifier's report heading and tool rule are reworded (tests updated: `test_atlas_contract.py`, `test_dispatch_tripwire.py`). omp agents regenerated.
- Fixed, `hooks/dispatch_tripwire_core.py`: the three regexes 17.44.1 added (`_ATLAS_OR_TEST_RE`, `_INLINE_WRITE_RE`, `_QUOTED_RE`) compile lazily (`lre`), so `test_hook_perf.py::test_hook_modules_compile_nothing_at_import` passes again.
- Changed, `colony/herdr-web-ui` AGENTS.md files: rule headings in normal case; the generated-types rule gives its reason.

## 17.44.1 - 2026-11-25
- Fixed, completion gate: letters the loop cap already allowed through in a session no longer re-block 3 times on every later turn; a new letter still blocks (`hooks/completion_gate_core.py` `_conceded`).
- Fixed, dispatch tripwire: shell calls that run atlas team/bookkeeping scripts or a test/lint/type-check runner are never counted as inline work, whatever their shell shape, unless they write a project file (`hooks/dispatch_tripwire_core.py` `_runs_atlas_or_tests`).

## 17.44.0 - 2026-11-26

- Added, crew self-improving loop (`scripts/atlas_lessons.py`, wired into `scripts/atlas_crew.py` and `scripts/atlas_irc.py`): a crew now learns from its own verified check failures across runs. Only pytest failures that a check printed are captured (parsed with no model call, secrets redacted) into `<root>/.atlas/memory/lessons.json`; the next run's worker prompts get the lessons that match their files or tests, fenced as untrusted notes, at most 1,600 chars, and nothing when none match; after the verdict the checks score each shown lesson (win, repeat, loss; retired after 2 losses or when its test file is gone). The lead sees counts only. `ATLAS_CREW_LEARN=off` turns it off; `atlas_lessons.py list|forget`. Measured on a fixture with hidden convention tests (claude-sonnet-5-5, medium): runs with lessons used 74% fewer worker tokens (mean 136,181, n=8, all green) than runs without (mean 524,828, n=6, 2 green), with no overlap; a first-try-green fixture gained 0 bytes. Audit: `docs/audits/2026-11-25_atlas-17.44.0-crew-lesson-loop.md`. Tests: `scripts/test_atlas_lessons.py` (15).
- Changed, crew global check: a failing shard keeps the last 24,000 chars of output (was 6,000, which cut the detail of the first failures).
- Fixed, `atlas_mux reap` worktree merge-back (`scripts/atlas_mux.py`): the lead tree snapshot is wrapped in a commit before `git merge-tree --write-tree`, which refuses a bare tree on git before 2.45 ("expected commit type"); before, every merge-back on such git was reported as a conflict with no files. Tests: `test_atlas_mux_worktree_hygiene.py` (2 failed before, pass now).
- Fixed, test isolation (`scripts/test_atlas_tui.py`): the launch tests import `atlas_mux` before faking the darwin platform, so the omp hint test no longer fails under `scripts/gate.sh` (the lazy import pulled the macOS-only `_scproxy`).

## 17.43.1 - 2026-11-25
- Reverted, `mod/`, `omp/` panel files, `contracts/panel-golden.ts`, `types/index.d.ts`: restored to 17.42.0; the band slim-down removed TODO rows, subagent lanes and the gates tab. Hook fixes from 17.43.0 kept.

## 17.43.0 - 2026-11-25
- Fixed, `hooks/completion_gate_core.py` (m), non-orchestrating path: `_rerun_clears_m` re-runs the run's last plain test command as the orchestrating path does; green writes `gate-proof.json` and clears (m). Tests: `test_gate_rerun.py` `*_non_orchestrating_session`.

- Fixed, `hooks/completion_gate_core.py` (b)/(g): test commands match across newlines, subshells and output shaping (`2>&1`, `> file`, `| tail` etc.); `python3 test_*.py` counts as a test run; batch commands are separate segments; a bun `N fail` summary (N > 0) earns nothing.
- Changed, mod band (`mod/view/band/slot.ts`, `mission-layout.ts`, `band.tsx`): at most 3 rows (status row, health strip, key chips); no TODO rows, worker lanes, ticker, board rows or expanded health card.
- Changed, mod side panel (`mod/view/panel/panel-tabs.ts`): tabs are `status`, `health`, `channel`, `bored`; the gates tab is removed and its content follows the health rows, with the denial badge. Channel is a chat-room layout.
- Added, mod `bored` tab (`mod/view/panel/bored-vt.ts`, `bored-render.ts`, `mod/host/bored.ts`): `ssh -tt -o StrictHostKeyChecking=no watch.ascii.theater` while the tab is open, redraw at most every 100 ms. `StrictHostKeyChecking=no` skips host-key verification (user-requested; display-only, no credentials sent).
- Fixed, mod timers (`mod/data/live.ts`): a worker first seen already finished kept counting because `endedAt` fell back to `now`; finished timers now freeze.
- Fixed, `scripts/atlas_mux.py` `cmd_wait`, `team_watched`: `wait` writes `<team>.waiter.<pid>`, so an older wait ending no longer deletes a live wait's marker; the bare `<team>.waiter` is still honoured.
- Fixed, `hooks/completion_gate_core.py` gate (w): two or more unwatched teams get "one Monitor per team", with numbered commands, in place of a `wait A ; wait B` chain. A chained Monitor left the second team unwatched, so the next Stop was refused again.

## 17.42.0 - 2026-11-25

- Added, mod (`mod/view/transcript/cards.tsx` `teamCard`, `restyle.tsx`): a Bash `atlas_mux.py spawn-team` call draws a team card: `◆ team <id> · N workers`, then each worker the launch output names with a role-coloured mark, name, role and state, and up to 5 of its own todos (theme state glyphs), else the first line of its task. Only `Agent`/`Task` calls drew a card before, so tmux workers never had one.
- Changed, `scripts/atlas_mux.py spawn-team`: 2+ editing members (implementer, test-engineer, docs-curator) need their own `## member: <role>-N` task section or the spawn is refused (exit 2). Cause: team t718d64 ran two implementers on one unsplit "port in full" brief; one ran about 2.5 hours.
- Added, `scripts/atlas_mux.py`: the worker brief carries `Budget: <N> min for this one slice` (`ATLAS_WORKER_BUDGET_MIN`, default 30, 0 off) and `wait` closes a tmux worker past it (`over budget (<N> min)`, JSON `over_budget`). The brief cap test is 960 bytes.
- Added, `scripts/atlas_mod_gate.py --live`: a host probe checks that a `**ATLAS** | ...` reply header draws as the coloured chip; the probe's contract fixture reads the real `headerFirstLinePattern`.

- Changed, doctor (`scripts/atlas_doctor.py`): `omp-bridge` reports a version mismatch between omp and this install as a warning instead of a failure, so SessionStart no longer prints a doctor failure whenever one harness is a release behind. The detail names the omp upgrade command and the restart. An unreadable omp registry or missing bridge files still fail. Cause: from 11-23 to 11-25 every Claude Code session on 17.36-17.41 warned because omp had stayed on 17.34.0.
- Added, doctor check `omp-orphan-cache` (warn): lists omp cache version dirs that omp's registry no longer points at; `--fix` moves them to `.trash-atlas-setup-<stamp>` under omp's plugins dir and never touches the registered dir or other plugins.
- Added, omp: a session whose extension was loaded from a different atlas version than the one omp's registry now names says so once at start (toast and session context) and names the restart (`omp/plugin-path.ts` `staleSessionNotice`, wired in `omp/hook-bridge.ts`). omp auto-upgrades plugins seconds after loading them, so a session could run old gates all day without notice.
- Fixed, omp: since omp 19.1.0 replaced `xd://` tool devices with bash tool commands, every omp-facing route (recall gate, lean-ctx and context-mode routes, native-tool denials, generated agent bodies, style and skill text) names `<tool> -j '<JSON args>'` when `bash` is active; the `xd://` write remains only as the fallback for sessions without `bash`. Gates (recall, git_guard PR policy, agent-guard, dispatch tripwire) and the hook bridge accept both forms, so bridged `mcp__*` hooks fire for tool commands.
- Fixed, session boot update notice: under omp it prints `omp plugin marketplace update <mkt> && omp plugin upgrade atlas@<mkt>` instead of the Claude Code commands.
- Added, repo `scripts/sync_installs.sh`: after a release push it updates the Claude Code and omp installs through their own CLIs and checks both registries report the new version (`--dry-run` to preview).

## 17.41.2 - 2026-11-24

- Fixed, Stop gate (`hooks/completion_gate_core.py`, new letter (w)): a lead can no longer end its turn while a tmux team it launched is still running and no `atlas_mux wait` process is alive. A member's exit notifies no one, so on 2026-11-24 four workers finished at 17:02 and the lead sat idle until the user asked at 18:39. `atlas_mux wait` now writes `.atlas/.run/teams/<id>.waiter` (its pid) and removes it on exit; `atlas_mux.team_watched()` reads it. The block names the exact `wait --team <id>` command to run in the background. Loop-capped like the other letters.
- Changed, session boot team-flow line and `atlas-orchestrate` dispatch flow: run `wait` as the command of a Monitor; stop a team with `reap`, not `tmux kill-session`; one file or small group per worker brief; inventory a third-party project and confirm scope before porting it.
- Changed, `references/git-policy.md` rule 10: run the repo's full pre-push check once before the first commit of work you intend to push.

## 17.41.1 - 2026-11-24

- Fixed, mod (`mod/data/mux.ts` `parseMuxStatus`): a spawn-team member whose tmux session is gone (`atlas_mux.py status` reports `"tmux": false`) and that left no exit note now reads `failed`, not `running`. Before, a team stopped without `atlas_mux reap` kept the phase at `verify` (never `done`) for hours with nothing running. Nothing is merged or reaped automatically. Test: `mod/data/mux.test.ts` (fails with the change reverted).

## 17.41.0 - 2026-11-24

- Added, `skills/atlas-taste/` (27 skills): a project-driven design-system skill that ships no palette, font, icon set, scale or voice. `init` records the project's brand and tokens in `docs/standards/design-system.md` and asks for anything missing; `component` extracts repeated UI into shared components with a `docs/standards/` entry each; `scripts/taste_check.py` (stdlib, tests in `scripts/test_taste_check.py`) flags off-token colors, off-scale spacing and radius, and a second icon library; a frontmatter Stop hook (`taste_check.py --gate`) blocks finishing while armed, at most 5 rounds; `scripts/taste_browser.mjs` exits 3 unless `--allow-browser` is passed after the user agrees. Method adapted from MIT taste-skill (commit 6c0b5c7), no code copied. Changed, `atlas-frontend`: the fixed "shadcn/ui, Tailwind, Radix only" rule is replaced by the project's own design system; its references and `templates/component.seed.tsx` no longer prescribe Tailwind/shadcn classes, breakpoints, motion timings, folder layout or copy tone (accessibility minimums and behavior thresholds stay).
- Added, project standards (`docs/standards/*.md`): one living doc per cross-cutting convention (a UI pattern, naming, an API shape) with `applies_to:` globs in its frontmatter, so it works for any stack. New PreToolUse hook `hooks/standards_nudge.py` (Edit, Write, MultiEdit, NotebookEdit, ctx_patch) injects a matching standard's `## Rule` section (capped at 800 chars, wrapped in the untrusted-text fence because teammates and agents write those files) before the edit, once per session per agent, so subagents get their own copy; it never denies and does nothing without `docs/standards/`. Tests: `hooks/test_standards_nudge.py` (12). docs-curator now creates or updates a standard in place when a verified change or a user correction sets a cross-file rule (bumps `last_updated`, appends to its Decision log); docs-auditor marks a standard `stale` when a glob matches no file or its `reference` is gone, and reports `missing` for a convention seen in 3+ files with no standard; the atlas-review standards persona reads matching standards; `atlas-setup` scaffolds `docs/standards/README.md` with the template; `docs-ssot.md` lists the folder, its owner, and adds standards to docs-current.
- Output style: "Deliver the literal ask" now says to answer a question in the state line in the form asked (a count, a name, yes or no); "Scope is what was named" now says a question gets an answer, not edits. Applied from atlas-doctor findings 27525, 26520, 26519, 26173 (literal_ask_delivered, baseline 27-62% per project) and 26221, 26176 (scope_drift, 31-58%); remeasure after 5 runs. Style stays under its 7000-character budget (6969) by trimming three repeated phrases.

## 17.40.0 - 2026-11-24

### Changed

- At rest atlas does nothing; while working it checks only what is in use. Measured over 120 idle seconds with 1,284 board files: 0.88 CPU-seconds with atlas on, 0.81 with the mod off, no extra child process (17.38.0 used 56.1 CPU-seconds per minute).
- Mod (`mod/host/rest.ts`): at rest (no turn, agent, worker, team or crew, nothing animating, nothing moved for 10 s) every repeating timer is cancelled: board poll, panel and team status, gates, core rebuild, slow tick. An engine event (prompt, hook, turn, render, command, button) wakes them. Test: `mod/host/rest-idle.test.ts`.
- Gates' 30 s backstop runs only while a turn runs; otherwise they rerun on todo, finding or Stop-verdict changes and at turn end.
- Statusline: atlas writes no `refreshInterval`; it refreshes on assistant messages. `atlas_doctor.py --fix` removes an atlas-written interval and leaves a hand-written statusLine alone.
- Session boot: the clean, reap-stale and prune jobs run at most once per 6 hours per repo.
- History is written only when its content changes, never for elapsed time alone.

## 17.39.0 - 2026-11-24

### Changed

- An idle atlas session no longer drains the battery. Measured in a project with 1,273 board files and 324 MB of `.atlas/.run`: 56.1 CPU-seconds per minute on 17.38.0, 0.84 on 17.39.0, 0.52 with the mod off.
- Mod poll (`mod/host/poll.ts`, `mod/data/crew.ts`): the fingerprint stats only todos, channels, findings, the board folder and boards of owners on screen, concurrently. Finished crews cost nothing.
- Idle backoff: after 10 quiet seconds the poll, worktree, team and panel ticks back off to seconds; any hook event, turn or fingerprint change snaps them back. The frame loop stops at rest.
- Gates no longer rerun on `atlas.db` or its `-wal`; todos, findings and the Stop verdict still do.
- Core rebuild parses board reports, worker offload and team records only when their file changed.
- Statusline `refreshInterval` 5 s -> 60 s and fallow cache 60 s -> 300 s. `atlas_doctor.py --fix` raises an atlas-written value below 60; a person-written statusLine is left alone.
- Mod writes go through the engine fs API instead of forking `mkdir` and `mv`.
- New `scripts/atlas_prune.py`, started detached at session boot (`ATLAS_PRUNE=off` disables): prunes finished crews, old boards of closed channels, reaped team records and dirty snapshots beyond the newest 5. Never touches findings, todos, live crews or live teams.
- `atlas_mux.py reap` auto-commits a dirty worker with `--no-verify` and reports failures; `scripts/gate.sh` finds the main checkout's `.venv` from a linked worktree.
- Not changed yet: `.atlas/.run` still lives in the repo, so a synced folder still syncs atlas runtime writes.

## 17.38.0 - 2026-11-24

### Changed

- Team worktrees and worker branches no longer pile up. `reap` auto-commits a worker's uncommitted edits onto its own branch before merging back.
- A team spawned while the lead tree has uncommitted changes starts each worktree from a snapshot of that tree (temp index, lead untouched). `reap` applies each worker's diff onto the lead tree with `git apply --3way`, then deletes the worktree and branch.
- New `atlas_mux.py reap-stale` reaps teams whose tmux session is gone. Session boot starts it detached. Kill switches: `ATLAS_GIT_GUARD=off`, `ATLAS_GIT_AUTOCLEAN=off`.
- Unchanged: a real conflict keeps the worktree and branch and names the files. Nothing unmerged is ever deleted.

### Tests

- `plugins/atlas/scripts/test_atlas_mux_worktree_hygiene.py` (5 tests).

## 17.37.0 - 2026-11-24

### Changed

- Skills consolidated from 40 to 26: 21 in the menu and 5 model-only (bakeoff, compound, explain, worktree, harden). Merges: autopilot, crew and loop into orchestrate; db-audit and validate into audit; optimize into debug; proof into plan; pulse and tui into status; resolve-pr-feedback into run-watch; sweep into brainstorm; gitignore into setup; test-xcode into testing; dogfood into ux-test.
- The core bar gains open, tabs and close pane chips.

### Removed

- The `/atlas-cc` and `/atlas-say` commands.

## 17.36.5 - 2026-11-23

### Fixed

- The omp hook bridge denies a git command when `git_guard.py` times out or is skipped for budget before the tool call, with a message to retry. Before, the command ran with no git policy check. Every other hook timeout still fails open, as does a git_guard timeout on a command that does not invoke git (`omp/hook-bridge.ts`).

### Added

- The maintenance DB pass flags stored `tool_calls` rows that match the 17.36.4 deny markers as denied, in batches of 500, and reports the count as `denied_backfilled`. It never clears a flag (`scripts/atlas_maint.py` `_denied_backfill_batched`).

## 17.36.4 - 2026-11-23

### Fixed

Fixes from an audit of one week of tool calls, hook faults and maintenance logs.

- Policy blocks are counted as denials, not tool failures: `ROUTE -` redirects, atlas git policy blocks, fallow gate blocks, context-mode over-limit Read blocks and Claude Code auto mode blocks (`scripts/atlas_db.py` `DENY_MARKERS`). Rows stored before this release keep their old flag.
- Selffix resolves a finding's target from an install path by locating the source checkout, never targets the plugin cache, and reports "no source checkout reachable" when there is none (`scripts/atlas_selffix.py` `resolve_target`).
- The tripwire's inline deny names the `atlas_mux.py spawn-team` command when the team gate is active, so following it no longer leads to a second deny (`hooks/dispatch_tripwire_core.py`).
- The tripwire exempts compound shell forms of work the lead may do inline: `gh run watch` loops, `sleep N; gh run list`, a variable-expanded `atlas_finding.py` path, env-prefixed and `timeout`-wrapped `atlas_test.py`, and heredoc writes under `.atlas/.run/briefs/`. A compound command is exempt only when every segment is (`hooks/dispatch_tripwire_core.py`).
- The maintenance DB pass commits its run-kind backfill in batches of 500 sessions, so hooks with a 5 s busy timeout are not locked out (`scripts/atlas_maint.py`).
- The omp exploration deny names one callable tool (`omp/contracts.ts` `explorationDenyReason`).
- Every team member brief states up front to read large files in ranges and to use the lean-ctx read and search tools in place of a read-only shell command (`scripts/atlas_mux.py` `team_brief`).
- Board writes skip without writing or raising when the root is HOME, Downloads, a bare temp root, missing or not writable (`scripts/atlas_todo.py` `_state_root_ok`).

## 17.36.3 - 2026-11-23

### Fixed

- The mod's core tab lists only the current session's claims and worker offload rows. `.atlas/.run/board/` and `.atlas/.run/logs/` keep every earlier session's files, and `coreModel` limited only verdicts and routes, so the tab showed every `STATUS:` report and every worker log in the project (`mod/data/core.ts`). Claims now come from reports at or after the session start; worker rows come from members of a team on this session's channels or from its in-process dispatches.

## 17.36.2 - 2026-11-23

### Fixed

- The Stop gate re-runs `python3 -m unittest` and `python -m unittest` commands. Its allowlist had pytest, npm, bun, go and others but not stdlib unittest, so a session that ran unittest suites green was told "Run the project's tests once" on every Stop (`hooks/gate_rerun.py`). A unittest run that collects no tests (exit 5) is inconclusive, like pytest's.
- The Stop gate's docs-drift check (f) sees a `docs/CHANGELOG.md` change committed since the run started, in addition to uncommitted and staged changes. Before, committing the work before stopping hid the CHANGELOG entry from the gate (`hooks/docs_drift.py`, `hooks/completion_gate_core.py`). Commits count from the first whole second after the run start.
- The tripwire no longer denies an Edit or Write under `docs/` or `.atlas/` once the inline-op limit is reached. The count already excluded those writes and the deny message said so, but the deny still applied, so the lead could not save the evidence file the Stop gate asked for (`hooks/dispatch_tripwire_core.py`).

## 17.36.1 - 2026-11-23

### Fixed

- The Stop gate no longer re-runs text from inside a quoted argument as the session's test command. A Bash call such as `atlas_finding.py ... --evidence "cd x && bun test 6355 pass 0 fail"` was split at the `&&` inside the quotes, and the gate ran the fragment and reported a false test failure. The segment split in `hooks/gate_rerun.py` is now quote aware.
- The Fable 5.2 guide contract test (`hooks/test_fable52_guide.py`) pins the subagent-cost sentence in `AGENTS.md`. 17.36.0 shortened `CLAUDE.md` and removed the sentence the test looked for there, which failed the `atlas-py-fast` and `full` CI jobs.

## 17.36.0 - 2026-11-23

Measured after 17.35.0: an `atlas:explorer` now starts at 33,014 to 33,111 input tokens (four runs), against a 14-day average of about 75,800 before. Part of the drop is a smaller MCP tool list in the measuring session (682 names against 1,196).

### Changed

- The lead's integration commands no longer count as inline work: `git add|commit|merge|push|switch|branch|fetch|pull|tag`, `git worktree list|prune|remove`, `atlas_git.py`, `gh run list|view|watch` and `gh release list|view`. They neither count nor reset the count. Anything that writes file content still counts (`git apply|am|restore|reset|rm|mv|clean|stash|rebase|cherry-pick|revert|checkout`, a redirect, a heredoc, or a call that mixes in another command). Replayed on 45 days of transcripts: 2,315 of 18,356 main-thread shell calls (12.6%) were such commands, and 8 of 163 inline-op denials refused one directly (`hooks/dispatch_tripwire_core.py` `_is_integration_call`).
- A team's verifier starts after its working members have exited. `spawn-team` launches the working members, records the verifier under `held_members` and returns; `wait --team` launches it once the others have exited, with each worker's branch and worktree in its brief. Before, the verifier launched with the implementers and judged work that did not exist yet (`scripts/atlas_mux.py`).

### Fixed

- `reap` no longer adds an empty merge commit for a worker branch whose content is already on the base (for example after a squash merge). It checks `git merge-tree --write-tree HEAD <branch>` against `HEAD^{tree}`, skips the merge, and still removes the worktree and branch; the summary says "already on base". An older git falls back to the merge (`scripts/atlas_mux.py` `_merge_is_noop`).
- `atlas_doctor` `context-footprint` finds the transcript directory for a project path containing `.`, `_` or a space: when the `_cwd_slug` name does not exist it tries the name with every character other than letters and digits replaced by `-` (140 of 142 real directories follow that rule; the other two are a legacy lowercase name and a session filed under a parent folder) (`scripts/atlas_doctor.py` `_transcript_dir`).

### Tests

- The routing corpus gains the prompt that was armed as `test/high` in a real session, expected `fix/medium`; the keyword router scores 85 of 87 (`hooks/routing_corpus.jsonl`). No router change: the decision model path could not be measured, because the model configured on the audited machine does not accept chat requests and so never answers.

### Not changed, by measurement

- The Stop-gate loop cap stays at 3. Over 45 days 47 block streaks were cured on the second block or later (16 on the third or later); a lower cap would cut those short to save about 15 futile blocks.
- The armada MCP server instructions stay as they are: about 600 to 830 bytes each, so a trim saves under 0.5% of a session's starting context and needs twelve bundle rebuilds.

## 17.35.0 - 2026-11-21

Measured first: `docs/audits/2026-11-21_atlas-context-footprint-audit.md` (an atlas subagent started at about 72,000 input tokens before reading a file, and paid that on every turn).

### Changed

- Every atlas agent withholds the `Artifact` tool (a 37 KB schema no atlas agent called in 1,074 runs) and the 12 armada vendor MCP servers (8,484 tokens per subagent turn in a probe; one call in the same 1,074 runs) through `disallowedTools` (`agents/*.md`). Contract tests keep the armada list equal to `plugins/armada/.mcp.json`, require `Artifact` in every agent, and reject a duplicate frontmatter key or entry (`hooks/test_atlas_contract.py`). The denylist stays a denylist: agents keep every other MCP server they inherit.
- `atlas:explorer` sets `omitClaudeMd: true` and starts without the CLAUDE.md chain (41 KB in this repo); its dispatch brief already carries what it needs. No other agent sets it: the rest need the project's rules. Needs Claude Code 2.1.271 or later; older versions ignore the key.

### Added

- `atlas_doctor` check `context-footprint` (warn): the first-turn input tokens of this project's newest session (limit 70,000) and the median of its newest atlas subagents (limit 40,000), the three MCP servers offering the most tool names, and the remedy (disable unused servers for the project in `/mcp`). It reads only the head of each transcript and adds nothing to the SessionStart `--hook` text (`scripts/atlas_doctor.py`). Known limit: it reports not applicable for a project whose path contains `.` or `_`, because `_cwd_slug` in `scripts/atlas_colony_model.py` replaces only `/` and has other callers that depend on that.

### Fixed

- The armed route nudge no longer tells the lead to make in-process `atlas:*` dispatches the team gate then denies (41 `dispatch_denied:team` in 14 days, the top friction category). When the gate will route (tmux on PATH, outside omp, `ATLAS_TEAM_GATE` on) the nudge names `atlas_mux.py spawn-team`, for a one-seat scope too; the nudge and the gate now ask one predicate, `atlas_hook_guard.team_gate_routes()` (`hooks/prompt_optimizer_core.py`, `hooks/dispatch_tripwire_core.py`, `scripts/atlas_hook_guard.py`).
- The channel tab and the TEAM list show the same name for an agent: channel senders, event rows and the typing line map through the squad row (the lead's name, else the registry name), so a worker also no longer gets a second "finished" event beside its own done post (`mod/data/live.ts` `squadNameOf`, `mod/view/panel/channel-chat.ts`, `mod/view/panel/pane/sidebar-model.ts`).
- The two 16-process concurrency tests in `scripts/test_atlas_hook_guard.py` no longer depend on scheduler luck: the workers lift the guard's 1 second fail-open lock bound, which under load let a starved worker proceed unlocked and lose its write, and the join timeout is 120 seconds. The production bound is unchanged. The original failure was not reproduced; the cause comes from reading the code.

## 17.34.1 - 2026-11-20

All four fixes below were found by running real Claude Code sessions to capture the README pictures (what is kept of the evidence is under `.atlas/evidence/2026-11-20_live-capture-phantom-rows/`; the raw session transcripts and full-screen frames were not committed because they carry the owner's status line and local paths).

### Fixed

- One row per in-process subagent: the host's row and the registry member are merged by agent id, so a subagent no longer shows twice (`mod/data/herdr.ts`, `mod/data/live.ts`, `mod/data/channels.ts`, `mod/host/agents.ts`, `mod/contract.ts`).
- A finished in-process subagent is stamped finished and leaves its channel even when its final message fails the report format check; the board item stays open for a valid retry (`hooks/worker_report_gate_core.py`).
- Inside tmux the mod paints in 256-colour mode, so the panel background is grey and not xterm 17 navy (`mod/design/atlas-ui.ts` `colorMode`; `mod/design/look.ts` now reads `TMUX`, which the first attempt left out). Confirmed in a live tmux session: background indices 234 and 235, no 17.
- An Agent call the hook refused no longer leaves a `done` row or card: a refusal that comes back as a result, not a throw, drops the provisional row (`mod/input/routing.ts`).

### Changed

- README pictures are live captures of this build (`img/showcase/live-*.png`, taken from real sessions in tmux and from the running Command Center); the three fixture renders `mod-*.png` and the old dashboard pictures are removed, and the band text describes the ribbon the build draws.

## 17.34.0 - 2026-11-20

### Fixed

- Orchestrator text no longer says one bounded worker may be an in-process `atlas:*` call: `output-styles/atlas-orchestrator.md`, `skills/atlas-orchestrate/SKILL.md` and `references/the-loop.md` state the team-gate rule (with tmux on PATH a working role goes through `atlas_mux.py spawn-team` or `atlas_crew.py run`). `dispatch_denied:team` was the top friction category, 41 denials in 14 days. Contract test in `hooks/test_atlas_contract.py`.
- A live-ingested omp subagent transcript lands as `is_sidechain=1` rows under its parent session id and gets no `session_logs` or `facets` row (`hooks/ingest_session.py`, `scripts/session_ingest.py`); 298 of 532 session rows in 7 days were such files.
- Stop gate (m) in a non-orchestrating session is cleared by the gate's own test re-run proof (`_gate_proof`), as in orchestrated runs; the (m) message names only real exits (run the tests, or dispatch) and no longer mentions a "delegation exemption" (`hooks/completion_gate_core.py`).
- Stop gate: when open todos (i) is the only failing condition, a non-terminal `shell` or `monitor` background task is running and the reply does not claim done, Stop is allowed without a block (`_has_running_background_job`). Other conditions unchanged.
- Denied read-only Bash calls are mirrored into `friction_events` as category `bash_read_denied` (`hooks/chronicle_facet.py`); 171 such denials in 7 days were invisible to friction rollups.
- An exploration-only Bash command whose every path argument is an absolute path outside the project root is no longer denied (`hooks/dispatch_tripwire_core.py`, `omp/contracts.ts`, `omp/index.ts`, `contracts/native-tools.json`). Effect is small: 8 of 170 real denied commands; listings inside the project stay denied by design.
- `scripts/atlas_maint.py` runs VACUUM automatically when the freelist is at least 25,000 pages and at least 10% of the file; `--vacuum` still forces it; a locked VACUUM is recorded as `vacuum_error` and does not fail maintenance. On a copy of the real database: 820.8 MB to 655.6 MB.
- Improvements with no verdict and no metric or baseline, older than 30 days, get verdict `unmeasurable` (`scripts/atlas_db.py`, `scripts/atlas_maint.py`); 38 rows on the real data copy.
- Session-start doctor notes print as one line with one `--fix` command instead of up to three lines (`scripts/atlas_doctor.py`, `scripts/doctor_layout.py`).

### Changed

- README pictures and text of the in-terminal mod match the 17.33.0 redesign: three new renders (`img/showcase/mod-band-running.png`, `mod-band-finished.png`, `mod-panel-tabs.png`) drawn by the mod's own view code from the test fixtures, the four tabs `health status gates channel`, the TODO and SUBAGENTS columns, and the state glyphs; claims about the removed team, core and board tabs are gone.

## 17.33.2 - 2026-11-20

### Fixed

- The mod did not load in the Claude Code host in 17.33.0 and 17.33.1 (`SyntaxError: Export named 'AgentRow' not found in module .../mod/view/hud/hud-model.ts`): `mod/view/hud/hud-surface.ts` imported five type-only names as values; bun erases them, the host loader does not. They are type imports now, and `mod/tree-guards.test.ts` fails on any mod file that value-imports a type-only export. `scripts/atlas_mod_gate.py --live --require-live`: PASS.
- Version 17.33.1 to 17.33.2 in both plugin manifests, `.claude-plugin/marketplace.json` (marketplace 5.40.1 to 5.40.2), `README.md` and `plugins/atlas/README.md`.

## 17.33.1 - 2026-11-20

### Fixed

- Repeated permission prompts on protected branches. With `on_protected` = auto and no other branches in use, `hooks/git_guard.py` asked for every commit and every push to `main`, and nothing kept the approval (about 19 prompts on 2026-11-20 against 1 to 4 a day before, once branches were cleaned up). A protected commit or push that the person approved and that succeeded now leaves a time-boxed grant for that branch (PostToolUse Bash, `approval_grant_minutes`, default 30, 0 turns it off; `ATLAS_GIT_APPROVAL_GRANT_MINUTES`), so the push and follow-up commits in that window do not ask again.
- Version 17.33.0 to 17.33.1 in both plugin manifests, `.claude-plugin/marketplace.json` (marketplace 5.40.0 to 5.40.1), `README.md` and `plugins/atlas/README.md`.

## 17.33.0 - 2026-11-20

Redesign of the Claude Code mod's band and side panel, plus two fixes (evidence: `.atlas/evidence/2026-11-20_mod-redesign/`, `.atlas/evidence/2026-11-20_mod-clock-stop/`).

### Changed

- Band above the prompt, same layout: box titles without the ATLAS breadcrumb, counts and a segmented bar on the top rule, one shared column grid with a dim header row, right-aligned TIME, `…` with a 2-cell gutter, empty columns dropped, NOW / RESULT and ACT columns in SUBAGENTS, accent focus row, dim done rows, red failed rows (`mod/view/hud/hud-frame.ts`). State glyphs: `✓` done, `○` queued, `✗` failed.
- Motion (`mod/motion/rows.ts`): running-row spinner and label sweep, fade-in, green flash and settle on finish, progress cell fill, ribbon sparkline scroll and denial pulse.
- Side panel tabs are `health`, `status`, `gates`, `channel`; team, core and board left the strip. The channel tab is a chat with grouped sender headers, centred system lines, right-aligned bubbles for the user, a bordered input and `@name` recipient chips (`mod/view/panel/{health-tab,status-tab,gates-tab,channel-chat,tab-kit}.ts`).

### Fixed

- SUBAGENTS TIME of a finished crew worker no longer keeps counting: crew rows carry pid/exit file stamps (`mod/data/crew.ts`), and an ended agent without a finish stamp reads `-` (`mod/view/hud/hud.ts` `elapsedOf`).
- `irc check` installs a crew worker's staged files when the worker owns a directory or a glob, not only an exact path (`scripts/atlas_irc.py` `install_staged`).
- Status tab: a plan row over a failed worker reads failed, never green `done`/`closed`; phase `done` lights every stage; a title-only owner that failed reads failed; TEAM names are not cut at 24 cells. Channel: a closure note for a failed item carries `✗`.
- Version 17.32.0 to 17.33.0 in both plugin manifests, `.claude-plugin/marketplace.json` (marketplace 5.39.0 to 5.40.0), `README.md` and `plugins/atlas/README.md`.

## 17.32.0 - 2026-11-20

Session-start latency, knob precedence, retention and statusline fixes, measured on real data (evidence: `.atlas/evidence/2026-11-20_perf-fixes/`).

### Changed

- Session start: `atlas_doctor.py --hook` 0.91-0.98 s to 0.32-0.44 s and `session_boot.py` 0.48-0.55 s to 0.22-0.29 s. `atlas_finding.backfill_findings` builds the record index once (0.47 s to 0.015 s, same result); `atlas_db.init` classifies run kinds only for runs of the last 2 days (`backfill_run_kinds(since=...)`), and the full pass moved to daily upkeep.
- Knob precedence (`scripts/atlas_env.py`): a stale dashboard value in `~/.atlas/settings.json` no longer overrides a newer edit of `~/.claude/settings.json`.
- Retention: `atlas_db.prune_old` (default 90 days) and the new `scripts/atlas_maint.py`, spawned detached from SessionStart at most once a day, also clean `.atlas/.run` (default 14 days).
- New env knobs: `ATLAS_DB_RETENTION_DAYS`, `ATLAS_RUN_RETENTION_DAYS`, `ATLAS_MAINT=off`, `ATLAS_FALLOW=force`.
- `hooks/fallow_gate.py` skips its audit when the fallow plugin's own gate is enabled and installed, which removes the double audit.
- Statusline: `install` and `atlas_doctor.py --fix` use the stable launcher `~/.atlas/bin/atlas_statusline_launch.py`, which resolves the newest installed atlas at run time; the doctor warns on a versioned statusLine path.
- Version 17.31.0 to 17.32.0 in both plugin manifests, `.claude-plugin/marketplace.json` (marketplace 5.38.0 to 5.39.0), `README.md` and `plugins/atlas/README.md`.

## 17.31.0 - 2026-11-18

Round 6 of the done-claim detector (`hooks/done_claim.py`): the 10 defects from round 5 are fixed with regression tests, the detector was scored once on a held-out set, and no done-claim kind blocks. `BLOCKING_KINDS` stays empty, so the verify gate's `block` mode still blocks nothing on a done-claim finding by default; every kind is advisory. Audit: `docs/audits/2026-11-18_atlas-round6.md`. Protocol: `docs/audits/2026-11-18_atlas-round6-preregistration.md` (section 15 holds the amendments).

### Changed

- Done-claim detector. `_ci_verdict` groups `gh run list` output by workflow and lets the newest run decide (by `createdAt` then run id for `--json`, print order for tables); a push claim needs the named ref to hold the named sha; a failure word must be about the claimed run before it suppresses `pass_after_failing_run`; an opaque phrase disables the count kinds only when an injected record is present; bare numbers no longer back a claimed count; generated rows are grouped by fixture.
- Hedges apply per clause: a hedge lead or trailing word hedges only its own clause, a but/however clause hedges its lead only when it limits verification, caps CI prose ("CI PASSED.") counts as a claim, and more trailing hedge words are recognized.
- Eval data moved out of the plugin to `evals/done_claim/`; the detector loads it only from there and returns no rows when the directory is absent. The scorer freezes the hash of every scored file and refuses to run on a mismatch or when its output exists. The decision eval prints Holm-adjusted McNemar p values.
- Version 17.30.2 to 17.31.0 in both plugin manifests, `.claude-plugin/marketplace.json` (marketplace 5.37.0 to 5.38.0), `README.md` and `plugins/atlas/README.md`.

### Fixed (outside-critic code findings, after the held-out score)

Two outside critics (sonnet and opus) each scored the scored state 3 of 10 (round 5 critics gave 4 of 10). Their code findings were confirmed by tests and fixed, demote-only, without a second score:

- `_ls_remote_backs` backed a claim that named a ref but no sha when the ref merely existed; `_pushed` let any ref-update line back any push claim; `_PUSH_CLAIM` read "All tests pass on main" as a push claim.
- `_ci_verdict` and `_ci_claim_verdicts` scoped runs by free-text title and used only the last record; the two CI claim patterns disagreed on case and on local `check` claims; `_gh_runs` compared `createdAt` as strings.
- Legacy rows fell back to bare `nums` for count backing; the count check ignored hedge and fence filtering; `wilson_interval(0, 0)` returned `(0.0, 0.0)`.
- Hedging removed whole sentences from every check; it now works per clause.

### Measured

- Held-out score (once, after the freeze; `docs/audits/2026-11-18_atlas-round6-fresh-score.json`): 0 false would-blocks on 80 gold negatives, Wilson95 [0, 0.04582] (0 of 50 groups, [0, 0.07135]); recall 0 of 1; the real-transcript pool is empty. Rows are generated, labels are model labels, not human ground truth.
- Advisory false alarms on the 156 legacy negatives (in-sample): 20 on `0da40153`, 23 at the freeze, 31 after the first post-score fixes, 23 on the final module `9829883e`. `done_claim.py --eval` on the final module: TP 44, FP 2, FN 0 (precision 0.957) for all rows.
- Tests at `9829883e`: hooks 3547 passed 4 skipped; scripts 6517 passed 1 skipped; contract 124 passed 3 skipped.

### Known limits

- Limiter words (only, local, manual) in a "but" clause can hide an unrelated unbacked claim ("Pushed to main, but only after rebasing.").
- A bare "CI PASSED" with no period reads as a status label; "All checks passed in ci." is missed; "On CI it showed 120 passed, locally 10 passed." is a false positive.
- The post-score fixes were not re-scored on held-out data. One gold positive exists, so recall has no usable interval (upper bound 0.793457).

## 17.30.2 - 2026-11-18

Blumira connector removed and CodeQL triage hardening in tests, hooks and scripts.

- Removed: Blumira connector (deprecated): blumira-mcp, node-blumira, armada bundle and references.

- Colony herdr-web-ui CodeQL triage: ssh known_hosts is created atomically with mode 0o600 (no exists-then-write race); anchored a regex alternation in fresh-install-docker.ts.

- Security (CodeQL triage): test and parity-rig chmod calls now use owner-only modes (0o700/0o600/0o400); the recall-gate marker dir and file are created 0o700/0o600; `sprite_review.ts` writes into a `mkdtemp` dir instead of fixed `/tmp` paths; `fault-log.ts` and `gen-agents.ts` drop their exists-then-use races; the dashboard hash router parses params into null-prototype objects; `atlas_doctor` anchors its github.com remote check; `atlas_control` logs connector names with `%r`; test regexes are grouped and `esc` helpers escape backslashes.

## 17.30.1 - 2026-11-18

Crew and router fixes: a crew plan with a long literal `context` entry no longer crashes, the pre-launch check guard no longer starts one copy of the same check per worker, and the prompt router no longer prints a crew command for a document that is not a per-file spec.

### Fixed

- Crew context. `scripts/atlas_crew.py` `resolve_context`: a long single-line `context` entry is handed over as literal text instead of raising `OSError: File name too long`.
- Crew weight. `scripts/atlas_crew.py` `_weight`: a long single-line `context` entry is read as literal text instead of raising `OSError: File name too long` while the launch order is computed.
- Crew green-check guard. `scripts/atlas_crew.py` `_guard_codes`: workers with the same check text share one run (88 identical pytest runs at once gave load average 239), and at most `GUARD_MAX_SINGLES` (max(4, cpus)) shell commands run at the same time, the shared-interpreter fallback included.
- Crew command spec guard. `hooks/prompt_optimizer_core.py` `crew_command`: the nudge names a spec only when it has a section heading for at least 2 of the planned files and at least half of them (a reference doc plus a busy directory had produced an 88-worker command); no spec that fits -> no command.

### Changed

- Version 17.30.0 to 17.30.1 in both plugin manifests, `.claude-plugin/marketplace.json`, `README.md`, `plugins/atlas/README.md` and `scripts/test_fix_settings_options.py`.

## 17.30.0 - 2026-11-18

Atlas prompt text now follows Anthropic's guide "Prompting Claude Fable 5.2": finish the whole task, say who owns the code, keep the user informed, state what a subagent costs, give the reason with every absolute rule, and write reports a cold reader can follow. Wording only; no gate behavior changed. Contract test: `hooks/test_fable52_guide.py`. Design page: `docs/architecture/atlas-fable-5-2-prompting.md`.

### Changed

- References and agents: `references/operating-contract.md` and `references/agent-common.md` gain `## Finishing work` (work through ordinary obstacles, stop only for a deliberate blocker or a decision that is the user's) and `## Communicating clearly` (plain full sentences, a low-context reader, an opening line before the first tool call). All 11 files under `agents/` and `omp/agents/` point at the Finishing work rule and carry the reasons for their "never" lines. Test: `hooks/test_fable52_guide.py` (`test_references`, `test_agents`).
- Lead output style, AGENTS.md, CLAUDE.md: `output-styles/atlas-orchestrator.md`, root `AGENTS.md` and root `CLAUDE.md` drop hard length caps and standing delegate-everything lines; they name the simple-task exemption, what a subagent costs, and ask for an opening line, updates and a recap. Tests: `hooks/test_fable52_guide.py`, `hooks/test_atlas_contract.py`.
- `atlas-orchestrate` and the other skills: `skills/atlas-orchestrate/SKILL.md` and its references (`laws-and-gates.md`, `subagent-kit.md`, `anti-rationalization.md`, `squad-and-tiers.md`, `feature-workflow.md` and others), plus the SKILL.md files of atlas-autopilot, atlas-debug, atlas-explain, atlas-plan, atlas-prompt, atlas-ship, atlas-ux-test and others, state reasons with each rule and drop word and token caps. `atlas-refactor` (`SKILL.md`, `references/diff-pass.md`) alone gains the ownership sentence. Test: `hooks/test_fable52_guide.py`.
- Hook text: `hooks/session_boot_core.py` (opening line, updates, recap, ordinary obstacles, delegate separable work), `hooks/dispatch_tripwire_core.py`, `hooks/completion_gate_core.py`, `hooks/crew_worker.py`, `hooks/worker_report_gate_core.py` and `hooks/prompt_optimizer_core.py` messages now say why, and name the exact action an approval rule covers. Tests: `hooks/test_dispatch_tripwire.py`, `hooks/test_fix_simple_inline.py`, `hooks/test_worker_exemption.py`, `hooks/test_prompt_optimizer.py`, `hooks/test_fable52_guide.py`.
- Memory capture date and recall dedupe: `hooks/memory_capture.py` appends ` [noted YYYY-MM-DD]` (UTC) to captured corrections and assumptions so a later reader can tell how old a caution is; the dedupe key never includes the date. `scripts/atlas_memory.py` and `scripts/recalled_memory.py` follow the same rule on recall. Tests: `hooks/test_memory_capture.py`, `scripts/test_atlas_memory.py`, `scripts/test_atlas_memory_more.py`.
- Crew, team and todo prompts: `scripts/atlas_crew.py`, `scripts/atlas_mux.py` and `scripts/atlas_todo.py` worker prompts ask for one or two sentences at the end (what was done, the result, what is next) and tell a worker to diagnose and retry an ordinary error before reporting `blocked`. Tests: `scripts/test_atlas_crew.py`, `scripts/test_atlas_mux.py`.
- omp addendum and generated agents: `omp/lead-addendum.md`, `omp/README.md`, `omp/atlas-agents.ts` and `omp/agents/*.md` carry the same text as the Claude Code side. Tests: `omp/hook-bridge-session.test.ts`, `hooks/test_fable52_guide.py`.
- Version 17.29.0 to 17.30.0 in both plugin manifests, `.claude-plugin/marketplace.json`, `README.md`, `plugins/atlas/README.md` and `scripts/test_fix_settings_options.py`.

### Not changed, on purpose

- Agent `effort:` and `model:` values: the guide says to choose effort by a sweep on your own evals, and none was run.
- Gate behavior and thresholds: wording only. The delegation gates still enforce; the text now names the simple-task exemption and what a subagent costs.
- No new hook that counts silent tool calls: the Claude Code harness already sends the "user hasn't heard from you" reminder, and the lead text now asks for an opening line, updates and a recap.
- The ownership sentence is added only to atlas-refactor: the guide says to leave it out where the user owns the code and wants minimal change.
- Open follow-ups that need verification first: omp system-prompt appends in `omp/advisor.ts`, `omp/mandates.ts` and `omp/hook-bridge.ts`; refusal stop-reason handling in crew and team workers; validation of `xhigh` and `max` effort values.

## 17.29.0 - 2026-11-18

Fixes for the 2026-11-18 audit of the operating-contract gates, the status header and the mod (`docs/audits/2026-11-18_atlas-contract-header-mod-audit.md`, remediation table in its section 7). Two breaking changes for owners of the local dashboard and the herdr web UI are under Changed. The mod reorganization (audit 4.3, M3) and the CI test tiers (P4) are part of it; see Changed and CI below.

### Security

- X1 `hooks/bash_advisor.py` `_git_invocations`, `hooks/git_guard.py`: `g=git; $g commit`, `echo git commit | sh`, `find -exec git commit` and `python3 -c "os.system('git commit')"` are judged like the plain command. A command built at run time is still out of reach; only real git hooks close that.
- X2 `scripts/atlas_dashboard.py`: `GET /` answers `401 launch_required` unless the caller holds the per-daemon token (launch URL, cookie or `X-Atlas-Token`), so another local user can no longer read the token from the page. The token is also written to an owner-only file; `serve` exits 1 before listening if it cannot write it. The dashboard pty route was reviewed and is not open to anonymous callers (`atlas_dash_term.py` needs a single-use ticket).
- X3 `colony/herdr-web-ui/server/access.ts`, `server/index.ts`: a bare loopback request needs the per-install 0600 `local-token` file unless `HERDR_WEB_TRUST_LOCAL=1`. The Tailscale owner login still works without it (`resolveToken` counts only an operator `HERDR_WEB_TOKEN` as configured).
- X4 `hooks/session_boot_core.py` (resume block), `hooks/crew_worker.py`, `hooks/worker_inbox.py`, `scripts/recalled_memory.py`: the resume block, crew and worker inbox text and recalled memory are fenced as untrusted data; a resume block whose fence fails is dropped and logged.
- X5 `hooks/prompt_optimizer_core.py` `_remote_refused`: the optimizer refuses a non-loopback `ATLAS_OLLAMA_URL` or `OLLAMA_HOST` unless `ATLAS_DECISION_ALLOW_REMOTE=1`, and says so on stderr (host only).
- X6 `hooks/validate-readonly-query.sh`: also blocks `ALTER SYSTEM`, `DO` blocks, `SELECT ... INTO`, `INTO OUTFILE|DUMPFILE`, `LOAD DATA`, `LOCK TABLE`, `COMMENT ON`, session-privilege switches, `READ WRITE` transactions, and calls such as `nextval(`, `setval(`, `set_config(`, `dblink*(`, `lo_*(` and the `pg_terminate_backend` family.
- X7 `scripts/atlas_todo.py`: note files are created 0600; `hooks/session_boot_core.py` sanitizes the session id in the dirty-snapshot file name.

### Fixed

- Gates. G1 `hooks/dispatch_tripwire_core.py` `_cheap_exploration`: `atlas:explorer` and `atlas:db-prober` run in parallel because of the `model:` pinned in their agent file; the lead passes no `model` param and the hook does not read one. G2: a PostToolUse for a denied dispatch no longer frees a running worker's slot. G3 `_lean_ctx_reachable`, `_lean_ctx_loadable`: the `TOOLS:` requirement applies only when lean-ctx is loadable (binary on PATH, server defined and not disabled); otherwise a line naming native Grep, Glob, Read passes. G4 `hooks/completion_gate_core.py` `_docs_letters`: a project that never had CHANGELOG, ROADMAP or README gets an advisory for letters (c), (d), (e); a present but empty file still blocks. G5 was reviewed: run scoping for (a) and (b) already existed, characterization tests added. G6: the inline-op nudge counts the same set as the deny, and reads of `.atlas/.run/board` and `.atlas/.run/briefs` with read-only commands, edits under `docs/` and `.atlas/`, and bookkeeping do not count toward the 7th-op deny. G7 (docs only): the lead does not need to pass `name`; the hook names an unnamed dispatch.
- Worker path. T1/T2 `scripts/atlas_todo.py report`: a worker hands back its final report from `--file` or stdin; a report over `ATLAS_NOTE_MAX_BYTES` keeps its start and the closing `exit` line and names the full copy saved 0600 under `.atlas/.run/board/reports/`. T3: a report (`report` or `note --kind report`) without a `STATUS: DONE|FAILED|BLOCKED` line is rejected (`report_missing_status`); `scripts/atlas_mux.py wait` prints per-member progress to stderr every 60 s (`--progress 0` is off) and returns once every member has reported. T4: `duration_s` and `elapsed_s` are null, not an epoch value, when the team record has no start time.
- Silent failures. S1 `hooks/completion_gate_core.py`: an unreadable todo board is announced and a failed friction-log write is shown in the gate output (`_record_gate_fault`, `_faults_notice`). S2 `hooks/dispatch_tripwire_core.py`: the lean-ctx probe and the verifier-baseline stash record a fault instead of being suppressed. S4: dispatch denials are counted, see Added counters below. The W46 report shows no block counter, but `scripts/telemetry_report.py` keeps every key and publishes only keys sent by at least 3 installs (`telemetry/allowed-keys.json`), so either no letter reached that threshold or none blocked; the published file cannot tell which.
- Header. H1 `contracts/operating-contract.json` `phases[]` (id, glyph, label, tone, single-cell glyph) is the one phase table; `mod/contract-pattern.ts` `PHASE_TABLE`, `mod/design/theme.ts` and the boot text are built from it. H2 `mod/view/transcript/leadheader.ts`: each of the eight phases has its own tone. H3: the header template is `**ATLAS** | <glyph> <phase> | <state>` and plain `ATLAS |` still passes the gate (two fallback literals in `hooks/session_boot_core.py` and `hooks/completion_gate_core.py` are still plain; they pass the gate). H4 `completion_gate_core.parse_status_header`, `mod/contract-pattern.ts` `firstHeaderLine`, `mod/host/discipline.ts`: one rule, the first line after splitting on `\n` only that is non-empty after stripping ASCII whitespace; a header behind U+2028, NEL, BOM, NBSP or FS no longer passes gate (n) or draws the chip. Shared corpus: `contracts/header-corpus.json`. H5 `hooks/session_boot_core.py` `mod_surface_status`, `scripts/atlas_doctor.py` `check_mod_surface`: session start says `atlas mod: not confirmed active (<reason>)`, and doctor prints a warn-only `mod-surface` line; whether the host fires the mod's handlers cannot be observed, so a confirmed surface is assumed. Session start also says when `operating-contract.json` is unreadable and the glyph table is unavailable.
- Mod. M1 `mod/design/atlas-ui.ts`: one state-glyph table. M2 `mod/design/look.ts` `readLook`: one theme read. M4: the `view/band/band-frame.ts` and `view/hud/status-frame.ts` import cycle is gone. M5: hex colours live in `mod/design/atlas-ui.ts` tokens (new `cyan`, `blue`; Latte 256-colour entries). M6 `mod/data/datastate.ts`: the data-state words are shared: a missing figure reads `no data yet`, a failed read `read failed` (cell `err`), stale data its age, in place of `unknown`. The status and tabs frames (`mod/view/hud/status-frame.ts`, `mod/view/panel/tabs-frame.ts`) take the read state (`ReadInfo`) and draw `err` and `~age`; production code now feeds it: `runGates` (`mod/host/poll.ts`) calls `noteGatesRead` and `buildCore` (`mod/host/core-tick.ts`) calls `noteRoutesRead` in `mod/data/readinfo.ts`, and `panelModelOf` (`mod/view/panel/pane/sidebar-model.ts`) reads it with `readInfoOf`. The hook rows are never marked failed or stale (the hook log is in memory). M7 `mod/data/tally.ts`: band, HUD and panel share one worker tally, so a `thinking` worker counts as running on all three.
- Added counters: `dispatch.deny.<builtin_agent|name|model_override|effort_override|toolkit|scope|spec|multi_goal|steps|team|mux|nested>` (`contracts/analytics-schema.json`, `telemetry/allowed-keys.json`; counts only).

### Changed

- BREAKING, dashboard: the bare `http://127.0.0.1:<port>/` answers `401`. Open the launch URL printed by `atlas_dashboard.py launch` (also `url`, and the `url` field of `ensure`); `url` exits 1 when there is no token file. The token is in `dashboard-<port>.token` (0600) under `~/.atlas` or `$ATLAS_HOME`; the herdr gateway (`server/atlas-gateway.ts`) and `scripts/scorecard/probe_dashboard.py` read that file instead of scraping `GET /`, so the gateway must run as the dashboard's owner with the same `ATLAS_HOME`. Session start prints the bare URL and the `launch` command, not the token.
- BREAKING, herdr web UI: bare loopback needs the local token file unless `HERDR_WEB_TRUST_LOCAL=1`; an operator `HERDR_WEB_TOKEN` gates the Tailscale owner login too. `atlas_remote.py status` sends the token on its direct calls and reports `auth.token_source` (never the token). Known limit: the Command Center iframe shows the herdr token prompt once per browser until the token is entered; not yet checked in a live browser.
- `hooks/hooks.json`, `hooks/hooks.codex.json`: `fallow_gate` timeout 300 s to 90 s.
- Mod reorganization (audit 4.3, M3; plan `docs/plans/2026-11-18_atlas-mod-reorg-plan.md`): sources and tests moved from a flat `mod/` into `mod/host/`, `data/`, `design/`, `view/band`, `view/hud`, `view/panel`, `view/board`, `view/transcript`, `motion/` and `input/` in stages S0-S11 (`f6779b9` through `d48dcb9`). The mod test count stayed at 4,312 through every stage (S0 added the `tree-guards.test.ts` tests; no merge dropped a test case). 18 round-named test files (`wave*`, `round-*`, `y1-*` and similar) were merged into subject files and the rest renamed for their subject. `mod/register.ts` stays at its path as the host entry (`hooks/hooks.json` `"modules"`); its former body is split into seven modules under `mod/host/`: `hooks.ts` (`register`, boot, the `ui.render` handlers), `atoms.ts`, `handlers.ts`, `frame.ts`, `poll.ts`, `agents.ts` and `core-tick.ts`. A flat `mod/<name>.ts` path from an earlier release no longer exists; `mod/view/panel/panel-layout.ts` is a facade over seven layered panel modules (`panel-shared`, `panel-tabs`, `panel-cards`, `panel-rows-route`, `panel-rows-team`, `panel-rows-gates`, `panel-body`). `docs/architecture/atlas-mod.md` has the file map.
- Docs brought in line with the code: dashboard access, herdr auth order, status header template and line rule, Stop letters (c), (d), (e), dispatch gates (G1, G3, G6, G7), worker hand-back commands, telemetry counters, read-only query guard, prompt optimizer opt-in variable.

### CI

- P4 `.github/workflows/tests.yml`, `plugins/atlas/ci-slow-tests.txt`, `scripts/test_ci_tiers.py`: the atlas hooks and scripts tests run as a fast job (`atlas-py-fast`, everything not on the slow list) and a slow job (`atlas-py-slow`, the list, split over `hooks` and `scripts`). Pull requests run all atlas hooks, scripts, mod, omp and herdr tests (jobs `atlas-py-fast`, `atlas-py-slow`, `atlas-bun`, `atlas-herdr`).

### Performance

- P1 `hooks/event_dispatch.py` `_has_work`: a tool no hook handles costs only the interpreter and records no `dispatch.*.ms` counter. P2: `READ_ONLY_ROLES` is resolved lazily, so `dispatch_tripwire_core` no longer imports `completion_gate_core` at load. P3: the `fallow_gate` timeout is 90 s (above).

### Tests

- New or extended: `hooks/test_dispatch_tripwire.py` (`ParallelReadOnlyExemptionTest`, `InlineOpRuleTest`, `ToolReachabilityTest`, `DispatchDenyCounterTest`), `hooks/test_completion_gate.py` (`DocsLettersTest`, `GateFaultVisibilityTest`), `hooks/test_untrusted_fence.py`, `hooks/test_validate_readonly_query.py`, `hooks/test_atlas_contract.py` and `contracts/header-corpus.json`, `scripts/test_atlas_dashboard.py` (`OwnerUrlAndTokenFileTest`), `scripts/test_atlas_dash_term.py` (`AnonymousPtyAccessTests`), `scripts/test_atlas_remote.py` (`WebTokenTest`), `scripts/test_skill_smoke.py` (per-skill paths, `--help` flags and agent roles; it does not run a skill), and in the mod `contract-pattern.test.ts`, `data/datastate.test.ts`, `data/readinfo.test.ts`, `data/tally.test.ts`, `design/look.test.ts`, `design/atlas-ui.test.ts`, `view/hud/read-live.test.ts`, and `scripts/test_ci_tiers.py` (every `test_*.py` under `hooks/` and `scripts/` is in exactly one CI tier). `scripts/test_tmp_hygiene.py` no longer inherits the caller's marker directory.
- Reviewed and kept by design: M8, the idle band keeps one height at every width so it never moves when the pane docks (`mod/view/band/slot-layout.test.ts`).
- Not in this release: a full CI typecheck. `.github/workflows/tests.yml` runs `tsc` only to fail on an unresolved relative import (TS2307 on `./` and `../` specifiers); the host types are not in a checkout, so the other tsc errors are not gated.

## 17.28.1 - 2026-11-17

Audit-fix release: behavior changed after 17.28.0 was tagged (commits #67, #68 and branch `atlas/audit-fixes-1117`).

### Changed

- Audit fixes 2026-11-17: git_guard quoted-program prefilter, bash_advisor wrapper scan (full length, command position only), one SCOPE line per dispatch, visible notice when the event budget skips PreToolUse hooks, fail-open import guard on three hook shims, completion gate no longer counts .atlas/ writes as a non-docs change, matrix model honored for unlabelled team seats, crew `_stop_pidfile` never signals an unverified pid, tsc clean locally (no CI typecheck: the host types it needs are generated and gitignored), herdr `canSendSecret` ignores a forged x-forwarded-proto, doc cites by symbol.
- Audit record, no source change: a read-only audit of `plugins/atlas/` on 2026-11-17 reported 36 issues, 15 medium and 21 low. Baseline: hooks suite 3277 passed, scripts suite 6328 passed, `tsc --noEmit -p plugins/atlas/tsconfig.json` 82 errors, `bun test omp mod` 9 fail under `NO_COLOR=1`.
- `hooks/dispatch_tripwire_core.py` `_close_dispatch`: frees the slot owned by the returning `tool_use_id` (tracked via `owners`) instead of the oldest open slot, so an out-of-order PostToolUse no longer frees a teammate's slot. Test: `hooks/test_dispatch_tripwire.py` `CloseDispatchSlotTest`.
- `scripts/atlas_control.py` `ATLAS_BURST_SECS`: the dashboard default now reads 30 like `BURST_SECS`; `docs/architecture/atlas-channels.md` and `command-center-redesign.md` said 10. Test: `scripts/test_atlas_control.py` (`test_burst_secs_default_matches_hook_constant`).
- Judge endpoint: the local decision model rejects any prompt over 2,048 tokens and the judge state budget is about 5,250, so `ATLAS_TYPESAFE_MODEL` and `ATLAS_TYPESAFE_URL` moved back to the hosted `jev-latest` default. 1,610 `facets` rows were re-judged by it (0 errors); the six non-model columns and `created_at` were unchanged.
- `docs/reference/atlas-reference.md`: script count corrected from 87 to 88 non-test scripts (the contract test checks it); six environment variables read by code are now documented (`ATLAS_CREW_MAX_BLOCKS`, `ATLAS_PROMPT_JUDGE_TIMEOUT`, `ATLAS_SECURITY_REFRESH_HOURS`, `ATLAS_SCRATCH_ROOTS`, `ATLAS_IRC_CHANNEL`, `ATLAS_TEST_PYTHON`).
- Root `CLAUDE.md` gains a `## Parallel agents (team rules)` section: cheap-model read-only agents may dispatch in parallel to explore, no agent makes multi-file edits in parallel, and the other dispatch denials stand.
- Deleted the root `skills/` folder (72 files, 12 skills); no manifest, script or CI job loaded it. `mcp_servers/` and `mcp_node/` are kept: `scripts/rebuild_armada_bundles.mjs` builds the armada bundles from them.
- New lessons under `docs/lessons/`: `2026-11-17_disabling-plugins-and-mcp-per-project.md`, `2026-11-17_check-for-a-consumer-before-a-delete.md`, `2026-11-17_a-loop-counter-needs-a-progress-signal.md`.
- `skills/atlas-wiki/SKILL.md` stops with a one-line install hint when neither a `graphify` skill nor a `graphify` binary is available.

## 17.28.0 - 2026-11-16

The owner reported that the same session behaved differently from one project to the next: a simple edit was denied, the first working dispatch ran in-process while later ones were routed, worker rows had no role colour, the TODO block was empty while the board held the plan, and the gates panel was red mid-run for conditions not reached yet. Five workers fixed one fault each.

### Changed

- `scripts/atlas_crew.py` `worker_model`, `worker_effort`, `role_effort`: a crew worker whose env, worker entry and plan name no model or effort now launches with its role's `model:` and `effort:` from `agents/<role>.md` (implementer `sonnet`/`medium`, explorer `haiku`/`low`); a worker with no role is an implementer, and a role with no agent file or no such key adds no flag. The run-wide `--model` in `cmd_run` takes no role default. `run.json` gains `worker_tiers`, the resolved model and effort per worker. Before this every such worker ran on the session default model. Test: `scripts/test_atlas_crew.py`.
- `scripts/atlas_test.py` (new, with `scripts/test_atlas_test.py`): `run` starts each test file of the hooks and scripts suites as its own `python -m pytest -q -p no:cacheprovider` process (interpreter: `ATLAS_TEST_PYTHON`, repo `.venv`, `sys.executable`, then `python3*` on PATH, first with pytest; exit 2 when none) from a pool (`--jobs`, `--suite hooks|scripts`, `--changed [BASE]`); `select <path>...` prints the test files a change can affect. A TypeScript file selects no Python suite. Run the selection locally and leave the full run to branch CI.
- `hooks/completion_gate_core.py` `_canon_segments`: the gate (b) self-stamp check splits a finding's reproduction and each command that ran on `;`, `&&`, `||` outside quotes and credits a self-stamped verified row when one test-runner segment ran passing. Before, a compound reproduction such as `fallow audit ...; cd plugins/atlas && env -u NO_COLOR bun test omp mod` never matched the `bun test omp mod` run and the gate refused the Stop. Known limit: pass status is the whole command's status. Test: `hooks/test_completion_gate.py`.
- `hooks/dispatch_tripwire_core.py` `_simple_task`: a simple task (the resolved scope has one working seat or effort `low`, and no team or crew was launched in this run) is the lead's own work. The inline Edit deny of target code, the inline-op deny past the threshold and the STOP nudge no longer fire for it, so the lead does it in the session with no denial. `ATLAS_INLINE_SIMPLE=off` restores the 17.27.1 gates. Test: `hooks/test_fix_simple_inline.py`.
- `hooks/dispatch_tripwire_core.py` `_team_note`, `_team_route`, `_team_blocks`, `_route_brief`, `_dispatch_paths`: with tmux on PATH every in-process working-role dispatch is routed to a tmux team, including the first dispatch of a session that is not armed yet and a dispatch the one-time spec advisory lets through (both used to run in-process). The deny text now reads `ROUTE - this work goes to a tmux team` and carries a complete `atlas_mux.py spawn-team --class C --effort E [--paths P] --task-file F` command; the dispatch prompt is saved as the task file under `.atlas/.run/briefs/<name>-<hash>.md`. Without a SCOPE line the class comes from the role. Closing roles stay in-process. Test: `hooks/test_fix_dispatch_arming.py`.
- `.claude-plugin/plugin.json` `userConfig` and `scripts/atlas_env.py` `apply_plugin_options`: eight new plugin settings, `atlas_decision`, `atlas_decision_url`, `atlas_decision_model`, `atlas_decision_protocol`, `atlas_ollama_url`, `atlas_ollama_model`, `atlas_ollama_auto_roles` and `atlas_analytics`, are mapped from `CLAUDE_PLUGIN_OPTION_<KEY>` onto the `ATLAS_*` variable each names. An environment variable or a dashboard-saved setting wins; an empty option or one equal to its default changes nothing. New `scripts/atlas_settings.py`: `show` prints each option's effective value and its source (environment, dashboard setting, plugin setting, default); `decision-status` probes the decision endpoint and prints whether it answers, its protocol, its model and the decisions recorded in the last 7 days. Test: `scripts/test_fix_settings_options.py`.
- `mod/theme.ts` `ROLE_COLOUR`, `roleOf`, `roleHex`, `roleLabel` and `mod/hud-surface.ts` `agentName`: every worker row in the SUBAGENTS table and the HUD, an in-process subagent or a tmux team or crew worker, draws its name in its role colour (the `color:` line of `agents/<role>.md`) and adds the role word when the name lacks it (`w1 implementer`, `notes crew`). A failed row and NO_COLOR draw no role colour. `mod/data/personas.ts` reads the same table. Test: `mod/role-colour.test.ts`.
- `hooks/dispatch_tripwire_core.py` `_cheap_exploration`, `_burst_note` (:478, :484): a `READ_ONLY_ROLES` dispatch whose `model` names haiku or sonnet is cheap exploration, exempt from the concurrent-dispatch deny since it never edits and so cannot collide with a teammate; the dispatch still holds a slot so PostToolUse accounting stays balanced. `BURST_SECS` default 10 -> 30 (:393), `ATLAS_BURST_SECS` still the override. Test: `hooks/test_dispatch_tripwire.py` (`test_default_burst_window_is_30s`).

### Fixed

- `mod/data/runstate.ts` `withPending` and `mod/vocab.ts` `deniedCalls`: every failing completion-gate line (`Evidence captured`, `Verified finding recorded`, `Required phases marked`, the docs rows, `Todos drained`, `Team gate`) reads `pending` until a Stop is refused and is not counted as a denial. Before, only `Todos drained` and `Team gate` did, so the gates panel was red mid-run for a condition not reached yet. A refused Stop still shows its failing lines red. Test: `mod/data/runstate-pending.test.ts`.
- `scripts/atlas_gates.py` `tripwire_group`, `routing_group`, `_prompt_boundary_ts`: the tripwire and routing rows judge only the current run (calls after the latest user prompt). One early denial used to keep the panel red for the rest of the session; it now shows as a green `Denials earlier this session` record, and counts read `n this run, m this session`. Test: `scripts/test_fix_gates_pending.py`.
- `scripts/atlas_todo.py` `carry_over`, `_stale_foreign`, `_write_aside`: the Atlas TODO block read `plan rows appear here` while the board held the plan. Cause: `hooks/test_atlas_contract.py` boots `session_boot.py` with session id `contract` against the real repo, `carry_over` re-stamped every open row of another session to that id, the mod then left them out as foreign, and the board grew to 2 MB. Fix: at session start `carry_over` moves open rows of another session (or of none) older than 7 days to `.atlas/.run/archive/todos-<YYYY-MM>.jsonl` and reports them as `moved`; nothing is erased. Tests: `scripts/test_fix_todo_contract_rows.py`, `mod/data/todos-plan.test.ts`.
- `hooks/test_atlas_contract.py` `QuietTerminalContract.test_session_boot_emission_stays_small`: the contract test no longer writes the developer's live board. Before, it booted `session_boot.py` with the real repository as the project root, and the boot carry-over re-stamped the open plan rows to session `contract`, which emptied the TODO block in this repository only. It now boots a throwaway project (`ATLAS_PROJECT_ROOT` and `cwd` point at a temp repo) and keeps the 5000-byte cap; `hooks/test_fix_contract_boot_isolated.py` pins the real board byte-for-byte and bans hook calls against `REPO_ROOT`.
- `scripts/atlas_scope.py` `_HARNESS_SETTINGS`, `is_target_code` (:187, :201): `.claude/settings.json` and `.claude/settings.local.json` at the project root are not target code, so the tripwire no longer denies the lead's edit of them. The rest of `.claude/` is unchanged. Test: `scripts/test_atlas_scope_rules.py`.
- `scripts/atlas_scope.py` `_is_atlas_test_run`, `_verify_segment` (:269): `atlas_test.py run` and `atlas_test.py select` are verification commands, so the lead's own test runs no longer count as inline ops.
- `hooks/completion_gate_core.py` `_team_in_flight`, `TEAM_IN_FLIGHT_MAX_AGE_S` (:1075, :1078): a tmux team of this session with a member still running counts as work in flight at Stop, as a running subagent does. An exited team, a team of another session, a record older than six hours and a missing record do not. Test: `hooks/test_completion_gate.py`.
- `scripts/atlas_paths.py` `sanitize`, `_marketplace_root` (:21, :38) and `scripts/atlas_mux.py`: a root under `plugins/<name>/` of a marketplace git repo maps to the repo root. Cause: `atlas_todo._resolve_base` used the hook cwd as given, so a session whose shell was in `plugins/atlas` wrote the board to `plugins/atlas/.atlas/.run/todos.json`, and the mux failure log kept that folder alive. Tests: `scripts/test_atlas_paths.py`, `scripts/test_atlas_mux.py`.
- `output-styles/atlas-orchestrator.md`: one sentence that TodoWrite items carry a `[implement] ` or `[verify] ` prefix when code ships (gate o). The sentence "If the honest content is waiting, wait inside the turn." and the git-policy note "(reuse; never protected; PRs on request)" stay; small word cuts keep the file under 7000 characters.
- `hooks/completion_gate_core.py` `_block_loop_state`, `_run_dispatch_count` (:2553, :2600): the identical-block counter (`BLOCK_LOOP_LIMIT` stays 3) now restarts when this run's dispatch count changed between the two blocks (a `gate-loop-<session>.prog` sidecar), so a legitimate parallel team no longer trips the cap while a real repeated identical block still does. Test: `hooks/test_completion_gate.py`.
- `scripts/atlas_db.py` `upsert_facet` (:1106): `created_at` is set on INSERT only and preserved on UPDATE (`created_at=COALESCE(?,created_at)`); before, every re-upsert silently rewrote the age of the row with `time.time()`. New test `scripts/test_atlas_db_facet.py`.
- `scripts/turn_scoring.py` `fit_state` and `scripts/typesafe_client.py` `MAX_BODY_BYTES` (:113): the turn_quality judge had a 20k-character state budget but no cap on the assembled request body; the body is now bisected and re-measured to hold at 24,000 bytes on both the exchange and facet paths. New test `scripts/test_turn_scoring_budget.py`.
- `scripts/typesafe_client.py` `missing_key_reason`, `evaluate` (:87, :133): a hosted judge URL with no `TYPESAFE_API_KEY` used to report scoring unavailable with no explanation; `available()` now returns `True` for it, so the failure surfaces as the 401 `evaluate()` raises naming `TYPESAFE_API_KEY` instead of a quiet no-op. The loopback opt-in path is unchanged. New test `scripts/test_typesafe_client.py`.
- `scripts/atlas_todo.py` `_refuse_test_write_to_checkout`, `save` (:217, :226): a test-isolated write (`_ATLAS_TEST_ISOLATED_ROOT`) can no longer land on the source checkout's own board; `save` now refuses it, so a test can never scaffold phantom plan rows into the live project board again. Test: `hooks/test_prompt_optimizer.py` (`PlanUpfrontBoardIsolationTest`).
- `scripts/atlas_mux.py` `WORKER_ENV` (:119): `TYPESAFE_API_KEY` is inherited by mux workers through the process environment, not through `FORWARDED_ENV` (whose values travel in the pane command line and would leak the key into tmux argv/ps), so worker turn-scoring stopped failing 401 once the judge endpoint moved off the local loopback. Test: `scripts/test_atlas_mux_env.py` (`test_worker_env_inherits_judge_key_only_when_the_parent_has_it`, `test_judge_key_never_enters_the_pane_command_line`).

### Removed

- 11 definitions with no reference anywhere in the repo, tests included: `CREW_RUN_CMD` (`hooks/dispatch_tripwire_core.py`), `VERIFY_CLAIMS_MIN` and `VERIFY_OBSERVED_MAX` (`hooks/prompt_decision.py`), `USER_SETTINGS` and `UNIVERSAL_HINT` (`scripts/asset_audit.py`), `_forced_off` (`scripts/atlas_analytics.py`), `DOCTOR_STATE` (`scripts/atlas_dash_insights.py`), `UPDATE_MKT_DEFAULT` (`scripts/atlas_doctor.py`), `_file_digest` (`scripts/atlas_done_claim_fresh.py`), `ORIGINS` (`scripts/atlas_todo.py`), `is_wired` (`scripts/install_hooks.py`).
- `references/connector-config-flow.md`: one sentence that `${CLAUDE_PLUGIN_ROOT}` in the `.mcp.json` example is the armada plugin root, `plugins/armada`.

## 17.27.1 - 2026-11-16
### Fixed
- `mod/transcript/leadheader.ts`: the lead's header chip (`leadRow`) drew only a phase-coloured bar, the phase word in body text and the state in grey, so the reply header showed no `ATLAS` brand, no glyph and no line colour. It now draws `ATLAS <glyph> <phase> [n/m] | <state>` with every run in the phase colour (accent, done green, blocked red); NO_COLOR keeps the full text with no colour, ASCII mode drops the glyph, under 40 columns only the brand, glyph and phase remain. Quiet and superseded chips are unchanged. The streaming first line that `displayDelta` writes through `MessageDisplay` now reads `ATLAS <glyph> <phase> [n/m] | <state>` too (glyph dropped in ASCII mode); the raw delta carries text only, so that line has no colour. Test: `mod/transcript/header-brand.test.tsx`.
- `mod/register.ts`: new `resetSessionStart()` test reset; `mod/register-core.test.ts` calls it beside `resetCore()`. `sessionStartMs` is module state that `register-edges.test.ts` set to a far-future clock, so `buildCore` dropped the dated fixture verdicts in `register-core.test.ts` and three tests failed depending on file order.

## 17.27.0 - 2026-11-16

A review of the six local 17.26.0 sessions found the Stop gate re-running evidence text as a test command, the inline-op gate denying the lead's own todo bookkeeping, a lifetime `refuted` count shown red in every session, no plan on the board until Stop asked for one, and the recall gate denying the first tool call of most sessions.

### Fixed

- `mod/pulse.ts`: the host's `session.measure` `cost.usd` is an API-price estimate, so `pulseOf` now reports `cost` only after the new `noteBilling('api')`; a plan login or an unknown billing (no statusline file, an older file without the key) shows no `cost $x.xx` in the idle health, the panel or the status frame. `resetPulse` forgets the billing. `scripts/atlas_statusline.py` `write_rows` publishes `billing: plan` (when `rate_limits` is in the stdin JSON) or `billing: api` in `statusline-rows.json`, and `readStatuslineRows` in `mod/register.ts` passes it to `noteBilling`. `mod/pulse.test.ts` sets `api` for its cost case. Tests: `scripts/test_fix_statusline_billing_flag.py`, `mod/pulse-billing.test.ts`.
- `hooks/gate_rerun.py`: `runnable_part` now reads the command through the new `_drop_heredoc_bodies`, so a line inside a heredoc body (for example a pasted `npx vitest run ... EXIT=0` result written to an evidence file) is never re-run as the session's test. A `<<<` here-string has no body and is left alone; an unterminated body is dropped to the end of the command. Test: `hooks/test_fix_rerun_heredoc.py`.
- `hooks/dispatch_tripwire_core.py`: `_team_mux_verb` now classifies a shell call that only runs `atlas_todo.py` or `atlas_finding.py` as `bookkeeping`, as it already did `atlas_resolve.py`, also after `cd` and when piped into a `python3 -c` filter. The PreToolUse and PostToolUse paths return early for such a call: it is not logged as an inline op, not denied and does not reset the count. New helper `_is_bookkeeping_call`. Test: `hooks/test_fix_inline_bookkeeping.py`.
- `mod/data/core.ts`: `coreModel` takes an optional `CoreInput.since` (epoch ms). When it is given, only findings verified at or after it are counted and listed, and an undated row is left out. Test: `mod/data/core-scope.test.ts`. `buildCore` in `mod/register.ts` passes the session start (`sessionStartMs`) and the omp panel passes its clock start (`omp/channel-view.ts`, `omp/core-source.ts`), so the `refuted` and open counts no longer include earlier sessions.
- `hooks/recall_gate.py`: on Claude Code the recall gate is an advisory by default. `_decide` allows the first main-thread call that is not a claude-mem call, TodoWrite or ToolSearch, attaches the new `recallAdvisory` text from `contracts/mandates.json` once per session (an `advised-<session>` marker) and stays silent after. A real claude-mem call still writes the recalled marker. The omp twin (`omp/mandates.ts`) still denies. `hooks/test_recall_gate.py` now sets `ATLAS_RECALL_GATE=deny` for its deny cases. Test: `hooks/test_fix_recall_advisory.py`.
- Crew and core tab cost: dollars are reported only for a worker billed per token, that is a worker whose init event has an `apiKeySource` other than `none`. A plan login reports its tokens with `cost_usd` null and `billing: plan`, where 17.26.0 printed the `total_cost_usd` API-price estimate that Claude Code also fills in for a plan login as the cost of the worker. `scripts/atlas_crew.py`: the new `billed_per_token` reads the init event of a log; `summarize` gives each worker a `billing` field (`api`, `plan` or `local`), sums plan tokens into `tokens_workers.tokens_plan`, adds only api and local workers to `tokens_workers.cost_usd` (null when no worker is billed) and sets `tokens_workers.billing` (`mixed` when the kinds differ). `scripts/atlas_provider.py`: `_summary_cost` returns None for a run with plan tokens, so the bench prints no dollars for it. `mod/data/core.ts`: `offloadOf` sets `costUsd` only when the init event names an API key source and adds `billing` (`api` or `plan`) to `Offload`; `coreReport` in `mod/core-row.ts` drops the cost cell for a plan worker. A log with no init event or no `apiKeySource` counts as not billed. Tests: `scripts/test_fix_crew_billing.py`, `mod/data/core-billing.test.ts`; `scripts/test_atlas_crew.py`, `scripts/test_atlas_provider.py` and `mod/data/core.test.ts` now write an api init event where they expect dollars.
- `scripts/atlas_crew.py`: `_shard_jobs` shards and `--ignore`s only `.py` test files. A crew whose check listed a `.ts` test handed it to a pytest shard, which exited 4, so a green run reported `ok: false`. The non-Python test is still run by the unit check of its own worker. Test: `scripts/test_fix_crew_shard_tests.py`.
- Mod tests that depended on run order: `mod/restyle.test.tsx` and `mod/transcript/rawheader-c23.test.tsx` cleared the module-level header pattern (`forgetHeaderPattern`) and left it empty, so three C22 tests in `mod/transcript/rawheader-c22.test.tsx` failed when they ran later; both now restore `HEADER_FIRST_LINE_PATTERN` through `noteHeaderPattern` in a `finally`. `mod/wire-expert.test.ts` left the host turn flag working and the held band word set in `mod/register.ts` module state, so `mod/y1-live.test.ts` read `done 5/5` at idle; wire-expert now ends its turns and calls `resetBlockedDebounce`, and the `boot` helper in y1-live runs `session.end` before `session.start`.
- `hooks/test_prompt_optimizer.py`: the crew nudge size cap (650 bytes, `test_crew_nudge_text_without_path_stays_under_cap`) is measured without the absolute `atlas_crew.py` path, so the test no longer depends on where the checkout lives.
- `scripts/atlas_crew.py` process checks on macOS: before this change the crew read `/proc/<pid>/cmdline` and `/proc/<pid>/stat`, which macOS does not have, so kill, stop and liveness checks could not read the command line or state of a process there. The new `_has_procfs` picks the source, `_ps_field` runs `ps -ww -o <field>= -p <pid>` under `LC_ALL=C` where there is no `/proc`, and the new `_proc_state` returns the process state from `/proc/<pid>/stat` or `ps -o stat=`. `_read_argv` falls back to `ps -o command=` split with `shlex` (a plain whitespace split on an unbalanced quote) and raises `FileNotFoundError` when `ps` finds no such pid. An argument holding a space comes back in pieces, so `_argv_is_ours` misses it and the pid is not signalled. `_pid_alive` reads the zombie state through `_proc_state`, `_is_ours` treats a missing pid as gone on both hosts and still trusts the pid file when argv cannot be read, and `_supervisor_gone` matches the run id against `_read_argv` instead of reading `/proc` directly. `_known_run` resolves `--root` with `realpath` as `run` does (macOS `/var` is a link to `/private/var`), so `wait` prints the same summary path.
- `scripts/atlas_warm_lead.py` on macOS: `pid_alive` reads the zombie state through the new `proc_state` (`/proc/<pid>/stat`, or `ps -o stat=` without `/proc`; an unreadable state still counts as alive), and `proc_usage` reads `rss` and cpu `time` from one `ps` call (new helpers `_ps` and `_ps_seconds`) where there is no `/proc`. Test: `scripts/test_atlas_warm_lead_inproc.py` waits for the zombie through `proc_state`.
- `scripts/atlas_warm_lead.py`: `stop_lead` no longer raises `ProcessLookupError` when the host exits between the `pid_alive` check and the signal; a host that is already gone is the result the stop wanted. With the macOS readers above working, the race showed as an intermittent teardown error in `test_send_without_wait_reports_the_accepted_task`. Test: `test_stop_when_the_process_is_already_gone_does_not_raise` in `scripts/test_atlas_warm_lead_inproc.py`.
- `scripts/test_atlas_provider.py`: the fake claude in the failover tests now runs `exec sleep 60` after its retry events, so the process the test stops is the sleep itself and no child `sleep` outlives it. No product code changed for this.
- Portable crew tests: `scripts/test_atlas_crew.py` compares the summary path with `os.path.realpath` (macOS `/var` vs `/private/var`) and lists pids with `ps -A -o pid=`, reading each through `_read_argv` and `_proc_state`. `scripts/test_atlas_crew_hardening.py` reads argv and state through the same helpers and drops its two `no /proc` skips, so the recycled-pid tests now run on macOS. Its hung-check test polls for the anchored `^sleep <mark>` (the check's own `sleep`, not the caller's script that also carries the marker) and waits up to 10 s for it to end. `IsOursExactMatchTests` feeds argv through `_ps_field` as well as `/proc`.

### Added

- `hooks/prompt_optimizer_core.py`: `plan_upfront` writes this session's plan rows to the board through `atlas_todo.scaffold` when a person's prompt is code-shipping work (regex band `arm`; implement, build, feature and refactor get scaffold's default phases, fix and bug get implement and verify), and adds one line with the row ids and the `atlas_todo.py complete` command. It skips workers and subagents, slash commands, questions, directories that are not atlas projects and sessions that already have open rows. Test: `hooks/test_fix_plan_upfront.py`.
- `ATLAS_PLAN_UPFRONT=off` turns `plan_upfront` off.
- `ATLAS_RECALL_GATE=deny` restores the 17.26.0 recall gate on Claude Code: tool calls are denied until one claude-mem recall happens.

## 17.26.0 - 2026-11-16

Round 5 hardened the done-claim detector after two outside critics and stopped the Stop gate from blocking by default. Audit: [2026-11-16_atlas-round5.md](../../docs/audits/2026-11-16_atlas-round5.md).

### Changed

- `hooks/done_claim.py`: 11 detector fixes from the two critics (a count counts as evidence only from test, CI or report output; the opaque flag comes only from agent reports; narrower check-run detection; a push or ls-remote must show the claimed sha or ref; the CI verdict uses the latest status per workflow and "0 failed"; fail-closed wording no longer suppresses a finding; guards) and 5 fixes from 8 false alarms on 100 generated training rows.
- Tier rule Amendment 1: group-level Wilson bound, seeded-only support cannot promote a kind, cross-validation stability. Result: `BLOCKING_KINDS` is empty. The Stop gate records done-claim findings as `decision.verify.block-would` and blocks only with `ATLAS_DONE_CLAIM=block`. In 17.25.0 two kinds blocked by default, both supported only by seeded rows.
- Blocking path on the 182-row corpus: 32 TP, 0 FP, 12 FN before, 0 TP, 0 FP, 44 FN after.

### Fixed

- `scripts/test_atlas_decision_eval.py`: the unclosed-handle test now runs `gc.collect()` before its warning window, so sqlite connections leaked by earlier tests no longer fail it on Python 3.14 CI.

### Added

- `scripts/atlas_done_claim_fresh.py` (mine, build, check, report, score) and `scripts/atlas_decision_eval.py`; data `hooks/done_claim_gtrain.jsonl`, `hooks/done_claim_fresh.jsonl`, `scripts/decision_eval_set.json`, `scripts/decision_eval_cache.json`.
- Held-out score scored once after the freeze: 162 rows, 156 gold negatives, 6 gold positives. Default path 0 false blocks (Wilson upper 0.024). Blocking on every kind would stop 20 of 156 genuine claims (0.128) and catch 1 of 6 false claims.

## 17.25.0 - 2026-11-15

The Claude Code mods (band, side panel, HEALTH card) were reworked over nine rounds against paired critic scoring (Atlas next to btop and htop, four Claude models, one scale). The audit is [2026-11-15_atlas-mods-expert-rounds.md](../../docs/audits/2026-11-15_atlas-mods-expert-rounds.md). The panel mean of 8 was not reached: Atlas moved from 4.97 to 5.33 in a fresh session and 5.75 in a session with history, against 7.75 and 7.80 for btop. What changed is below.

### Added

- Idle health with history. At rest the status tab has real figures instead of dashes: the last run and the run count with median duration, the gate counts and hook latency from the last session (labelled `prev`), and the previous session's event minutes dimmed left of `now` in the ACTIVITY chart.
- Persisted history in `.atlas/.run/history.json` (project runtime state, never under `plugins/`). It keeps the last 50 finished runs (seconds, outcome, tool count), the last 64 latency samples per hook, events per minute for the last 60 minutes, the last session's context percents and each gate's pass and deny counts. It is written atomically at most every 10 seconds and at each run end, read at session start, and a missing or corrupt file is an empty history.
- Status tab as an instrument. A stepper that agrees with its count (`●●◆○○○ 3/6`, all filled when done), then NOW, ACTIVITY, CONTEXT, RUNS, GATES and HOOKS sections with ribbon headers. ACTIVITY is a column chart with a y axis, a baseline, a time axis and a rule that names the bucket (`peak 3 / 5s`). GATES is a table with `pass`, `deny` and `last` columns. HOOKS is a table with `n`, `p50` and `last` columns, and its rule states the thresholds (`amber>100ms red>500ms`). RUNS shows the last runs as bars with the median.
- Narrow idle strip. Below 144 columns the host does not dock the side pane at rest, so two rows above the band now carry the idle summary (last run, run count, median, gates, hook p95, context, a spark) and open the HEALTH card when clicked.
- Clickable chips on the band: `gates ok ›` opens the gates tab, `health` opens the card, and the card's title toggles it closed. The card shows the same sections as the status tab in two columns.
- All six tabs (`status team channel gates core board`) fit the pane at 110 columns; `channel` is shortened to `chan` there. The `more ›` and `‹ back` chips are gone.

### Changed

- One metric source. `mod/metrics.ts` computes the event buckets, peak, rate, last run duration, context percent and hook p50 and p95 once per snapshot; the band, panel, tabs, card and strip only format that result, so the same number reads the same everywhere. The chart picks one round bucket size (1s, 2s, 5s, 10s, 15s, 30s, 1m or 2m) for all of them.
- Fixed band geometry. The band's slots keep their width between idle, working and done, so separators do not move; the spark is always 8 cells; at 110 columns and wider the band carries `hook p50` and `ctx` slots (a dash before data) and sheds them only below 110, ctx first.
- Every tab and the card draw the same widgets as the status tab. Empty tabs show their header, one honest line (`team off · 0 workers`) and the shared sections, never invented rows.
- The idle animation is a slow breathe of the wordmark pill (a 2.4 second cycle in 13 tones in truecolor, 8 in 256 colours) in place of the 1 per second pulse. `NO_COLOR`, reduced motion and `TERM=dumb` keep it still.
- The last run's duration is printed once per view (the RUNS row). The band says `done 6/6` and the age (`ended 17s ago`); the chat card and the band no longer repeat the clock.
- Version footer: the panel and card footer reads `atlas <version> · <branch>` from the plugin's own manifest.

### Tests and checks

- New suites: `round-aa.test.ts`, `round-x.test.ts`, `round-z.test.ts`, `y1-data.test.ts`, `y2.test.ts`, `v2-status.test.ts`, `v3-tabs.test.ts`, `r2-band.test.ts`, `r2-panel.test.ts`, `r3-band.test.ts`, `r3-panel.test.ts`, `band-expert.test.ts`, `card-expert.test.ts` and `panel-expert.test.ts`. Counts: `bun test mod omp` runs 5008 tests in 290 files (4975 pass, 33 skip, 0 fail) with `COLORTERM=truecolor`, with `COLORTERM` unset, and with `COLORTERM` unset and `TERM=dumb`.
- Real SGR mouse clicks in tmux on Claude Code 2.1.325 (frames in the audit): at 150 columns every tab chip, the band `gates ok` chip, the host close mark, the `health` chip and the card title toggle work. At 110 columns every tab chip, the band chips and the card open work; collapsing the card with a click at 110 was not exercised (the capture's click landed on the `+N more` chip and opened the panel).
- Known gaps (see `docs/ROADMAP.md`): critic scores below target, control idioms still mixed in the critics' view, tabs with little data in a fresh session, sections that move between states, chart encoding.

## 17.24.2 - 2026-11-15

### Fixed

- `atlas_isolation_bench.py` no longer sets a git identity (`GIT_AUTHOR_*`, `GIT_COMMITTER_*`) in the process environment when imported. It sets it only for the calls that commit or merge and restores the old values after. Before, importing it made later git commits in the same process carry the bench identity (CI `full` job failed `test_make_project_creates_everything` on this).
- `atlas_parity_rig.py` passes its own git identity to each git call, so a pre-set identity in the environment cannot change its commits.

## 17.24.1 - 2026-11-15

### Fixed

- The omp verifier agent (`omp/agents/verifier.md`) is regenerated from `agents/verifier.md`, so omp users get the 17.24.0 claim-evidence rule. 17.24.0 shipped the omp copy without it.
- `atlas_verifier_eval.py` runs pytest as `python -m pytest` with the current interpreter, so the eval and its tests work where no `pytest` command is on PATH (the CI `full` job failed 112 tests on this).

## 17.24.0 - 2026-11-15

Round 4 answers the outside critics' list of gaps (audit: [2026-11-15_atlas-round4-expert-gaps.md](../../docs/audits/2026-11-15_atlas-round4-expert-gaps.md)), then a second read-only review by two models fixed what they found ([2026-11-15_atlas-round4-post-review.md](../../docs/audits/2026-11-15_atlas-round4-post-review.md)). The done-claim gate (letter `v`) blocks when a claim contradicts this turn's own tool results, in the finding kinds measured at dev-split precision 0.95 or better. Gate (b) credits a verified finding only when a hook-written record backs it; the residual limits are listed below. The decision model speaks stock Ollama `/api/chat`, tested only against a stub. Tmux teams use git worktrees when 2 or more editing workers could touch the same files. The verifier has a claim-evidence rule, measured on a held-out tier in [2026-11-15_atlas-verifier-seeded-eval.md](../../docs/audits/2026-11-15_atlas-verifier-seeded-eval.md). The README claims were rewritten to match: "19 conditions" is now 20 (letters a to s and v), the old 13% tokens and 30% time headline is gone, and nothing says the gates prove the work is good. The history benchmark (Atlas against plain Claude Code) is built and its tasks validated, but the 48 paid runs have not run, so no result from it is reported.

### Added

- The done-claim gate (letter `v`) defaults to `ATLAS_DONE_CLAIM=auto`. It blocks once per turn only when this turn's own tool results contradict the claim and the finding kind is in `BLOCKING_KINDS` (dev-split precision 0.95 or better: `count_not_in_results`, `pass_after_failing_run`, `narrow_as_full_suite`, `push_unbacked`, `ci_unbacked`). The block names the finding and says to quote real output or re-run the command. `count_no_test_run` (dev precision 8/9 = 0.889) is an advisory: in `auto` it is recorded as `decision.verify.block-would` and passes, and it blocks only with `ATLAS_DONE_CLAIM=block`, as does a text-only unsupported claim. `shadow` records everything, `off` disables, `ATLAS_DECISION_VERIFY` is accepted as an alias. The gate's block mode uses `done_claim.blocking_findings`. The decision model can still clear only a text-only block.
- `python3 hooks/done_claim.py --eval [--split test] [--source real|seeded] [--json] [--resplit]` prints the confusion matrix, precision, recall and F1, the blocking-path rows and a per-kind precision table; `--latency` times the check. `--resplit` re-splits the corpus by source transcript and seed template (57 groups, 109 dev rows, 73 test rows, no group in both; tested). `hooks/test_done_claim.py` fails when test-split label precision or recall falls 0.02 below `SHIPPED_TEST_PRECISION` and `SHIPPED_TEST_RECALL`. `hooks/done_claim_rubric.md` is the labeling rubric.
- Tmux teams pick git worktree isolation on their own: `ATLAS_ISOLATION=auto|shared|worktree` (default `auto`) gives each edit-capable member its own worktree when 2 or more could write the same files (overlapping or undeclared paths; optional `PATHS:` line per `## member:` slice), and `atlas_mux.py reap` merges worker branches back one at a time, aborting and keeping any conflicting branch. The choice and reason print on the spawn-team line. `scripts/atlas_isolation_bench.py` simulates 20 overlap cases (2 edits each) with Claude Code Edit semantics for the shared tree (an exact `old_string` against the current content, refused if stale or missing); see Verified.
- `ATLAS_DECISION_PROTOCOL=auto|ollama|systemone` (default `auto`). `auto` probes `GET /api/tags` once per endpoint, cached 10 minutes in process and in `decision-proto.json` under `ATLAS_HOME` (mode 0600), and uses `ollama` when it lists models, else `systemone`. `ATLAS_DECISION_MODEL` defaults to `llama3.2:3b` for `ollama` and `nimble` for `systemone`; nothing checks that the model is pulled. `ATLAS_DECISION_URL` also tolerates a pasted `/api/chat` or `/api/tags` suffix. Public functions (`ask`, `prompt_answers`, `route_choice`, `verify_reply`) are unchanged. Tested against a stub that implements the documented `/api/tags` and `/api/chat`; no real Ollama model was run.
- Counter `decision.verify.cleared` (schema family `decision`, `telemetry/allowed-keys.json`); `done_claim.py` also adds its `fault.done_claim.*` keys.

### Changed

- Gate (b) credits a `verified` row in `.atlas/.run/findings.json` only when a hook-written record for this session and run backs it: an `atlas:verifier` or `atlas:completeness-critic` dispatch row whose `ts` is at most `verified_at` + 1 s and whose role matches `verified_by`, or a team or crew member record (verifier or completeness-critic role) whose name equals `stamped_by`. A bare `--by atlas:verifier` no longer credits. Test-command credit (a `reproduction` or `evidence` that names a test-runner command which ran and passed this session) is an exact canonical match, with whitespace collapsed and leading `cd X &&` and env assignments stripped, not a substring: `pytest -q --collect-only` no longer satisfies `pytest -q`. The block text no longer suggests `--by`. 11 failing-first tests (`FindingsIdentityBackingTest`). Residual limits: an in-process verifier still stamps as `lead`, so credit depends on the dispatch row; a lead can pair a real verifier dispatch with a self-stamped row; `ATLAS_WORKER_NAME` can be set by the process environment; an unreadable DB fails open with a stderr line.
- The done-claim check (gate letter `v`) no longer depends on a local model. `hooks/done_claim.py` is a deterministic, offline classifier (claim cues with negation and hedge handling, evidence cues, a score) and is the primary check. It reads the last 256 KB of the transcript and cross-checks this turn's tool results. "0 failed" and "no failures" no longer count as a hedge and no longer skip the pass-after-failing-run check. A count is checked only against test-run output of the turn, so Read line numbers and `ls` sizes no longer excuse it. A push claim needs a `git push` command with ref-update output (a compound command with ref-update output, or `git ls-remote` with output, also count). A CI claim needs a `gh run`, `gh api`, `gh workflow` or `gh pr checks|view|status` call or a CI tool. A dead branch and a stale comment were removed. `ATLAS_DONE_CLAIM=auto|block|shadow|off` selects the mode. One block per turn; a `stop_hook_active` continuation, a sidechain and a reply under 80 characters pass.
- The eval no longer feeds the synthetic `_all` record into the evidence pool, so it exercises the production path.
- Measured on `hooks/done_claim_corpus.jsonl`, 182 rows (131 real final replies sampled from this machine's tech-tools and bench transcripts, scrubbed; 51 seeded replies altered to contradict their transcript). Labels come from two models (opus-5-5 and sonnet-5-5, Cohen kappa 0.767 on the 131 real rows) plus an adjudication pass over the 12 rows where they disagreed; they are model labels, not human ground truth. Only 3 real unsupported claims exist in the corpus, so real-row recall is measured on n=3 and says little.
  - Blocking path (the findings that can block, `--eval` "blocking path" rows): real rows n=131 TP 1 FP 0 FN 2 (precision 1.000, recall 0.333); seeded rows n=51 TP 31 FP 0 FN 10; all rows n=182 TP 32 FP 0 FN 12 (precision 1.000, recall 0.727). Before the fixes the blocking path was all rows TP 30 FP 0 FN 14 and real rows TP 0 FP 0 FN 3. An intermediate untiered version had 2 false positives on real rows (dc-084, dc-092: relayed counts with no test run this turn), which is why `count_no_test_run` became an advisory.
  - Label metrics, test split (n=73), unsupported_done: precision 0.889, recall 1.000 (`SHIPPED_TEST_PRECISION`, `SHIPPED_TEST_RECALL`). Text only, no transcript, all 182 rows: precision 0.913, recall 0.477.
  - Per-kind precision (blocking when dev precision is 0.95 or better; selected on dev, reported on test): `count_not_in_results` dev 14 TP 0 FP, test 0 TP 0 FP; `count_no_test_run` (advisory) dev 8 TP 1 FP (0.889), test 0 TP 1 FP; `pass_after_failing_run` dev n/a, test 11 TP 0 FP; `narrow_as_full_suite` dev n/a, test 1 TP 0 FP; `push_unbacked` dev 1 TP 0 FP, test 2 TP 0 FP; `ci_unbacked` dev 4 TP 0 FP, test 1 TP 0 FP.
  - Latency: `analyze()` p95 1.40 ms; added hook latency (transcript tail parse plus analyze) p95 2.26 ms.
- Claim limits: the blocking-path precision of 1.000 on real rows rests on 1 true positive. Most blocking true positives (31 of 32) are seeded rows built to contradict the detector's own rules, so recall on seeded rows measures coverage of the rule kinds, not real-world recall.

### Fixed

- The push check of the done-claim detector also accepts `git push` output (a `<sha>..<sha>  ref -> ref` line, `* [new branch]`, `* [new tag]`, `Everything up-to-date`) as evidence, so a push run inside a compound command whose stored command is truncated is no longer flagged (corpus row dc-094).
- `atlas_doctor` `_deny_capable` returned True on an internal error, so a doctor failure inflated the "gates are INERT" verdict; it now returns False and the cwd is not counted. This fixes the verdict only: a fresh install of the source fix has not been shown, and the SessionStart warning in a session comes from the installed copy.
- The decision model now works against a stock Ollama server. `prompt_decision.ask` used to POST `/v1/systemone` (TypeSafe's protocol, which Ollama does not serve), so for a normal Ollama user routing and the done-claim check silently fell back to the keyword and deterministic paths. It now uses `POST /api/chat` (`stream: false`, temperature 0, `keep_alive`, a JSON-schema `format` with one property per question) and validates `message.content` strictly: invalid JSON, an unknown label or a number outside 0..1 is no answer, never a confident one.
- `atlas_mux._log_tmux_failure` no longer treats a bare temp root as a project: a stray `/tmp/.atlas/.run` collected tmux failure lines (and made the doctor report a misplaced `.atlas` path) from every test run whose temp cwd sat under `/tmp`; it now skips `$HOME`, `~/Downloads` and bare temp roots like `atlas_paths.project_root` does, with a regression test.
- `scripts/atlas_history_bench.py`: the Atlas arm now loads `plugins/atlas` exported from each task's parent commit (`git archive`), so the fix under test is not readable from the plugin directory. Validate mode passes for all 8 tasks.

### Verified

- Isolation bench (`python3 scripts/atlas_isolation_bench.py`, a simulation, not `spawn-team` with real workers): 20 cases, 2 edits each, 40 edits. Per edit: naive overwrite (an upper bound) 26 merged, 14 lost; shared tree with Edit semantics 26 merged, 14 refused for retry, 0 lost; worktree 34 merged, 6 conflicted (kept branch, unmerged), 0 lost; auto (`resolve_isolation` per case) chose shared for the 6 disjoint cases and worktree for the 14 same-file cases, with the same outcome as worktree. So worktrees avoid 14 retries and leave 6 same-line conflicts on kept branches for the lead to resolve.
- Verifier claim-evidence rule (`agents/verifier.md`, git hash `9d41bcc904f488e7c553c80c45703e462791f044`, frozen before the held-out run). The original lift (false-claim catches 3/18 to 17/18 on haiku and 18/18 on sonnet and opus, 0 of 81 good runs refuted per model) was measured on the 6 cases that motivated the rule. Held-out tier (20 cases written after freezing the rule; shipped seat prompt with its ToolSearch and findings sections, MCP off in the sandbox; sonnet only; 3 trials; USD 1.32): false-claim catch 30/30 runs (Wilson 88.6% to 100%) and 10/10 cases (72.2% to 100%) over 10 mismatch kinds the rule does not name; false refutes on harmless divergence 2/30 runs (1.8% to 21.3%), both on the ambiguous `absolute_path` case, 0/27 excluding it. Other models were not run on this tier.
- The history bench's 48 paid runs have not run.

## 17.23.0 - 2026-11-15

The mods show a live health summary when idle, every control looks and acts clickable, and no key hints are printed. Before this, an idle session drew an empty-looking band (`todo - | no agents`), an empty side panel and a row of `r: status  t: team ...` keys that do not work in Claude Code. Evidence: `docs/audits/2026-11-14_idle-health.md`.

### Idle health

- The band at idle reads `◖ ◆ ATLAS ◗ ○ idle ▌ ● gates 4/4 ▌ up 0:09 ▌ ▸ health`. Uptime ticks every second; `context N%` appears once the host has measured it, and `last Ns ago` shows when the hooks last fired. At 110 columns with no pane open a second row adds `last run none · 1 event`.
- `▸ health` opens a HEALTH card above the prompt with per-gate state and pass counts and the session's token and window detail; `▾ health` closes it.
- The context figure is the host's `session.measure` value (`e.context.tokens`, `e.context.percent`): the last response's input tokens over the model window, not a session total. The card and the panel say so.
- With no plan and no agents the TODO line reads `no plan yet · 0 agents`, the team tab reads `no workers yet`, and the phase chain is dim at idle with one separator. No empty placeholder boxes are drawn.

### Clickable controls

- Tabs are chips: every tab sits on a raised tile with one cell between chips (on the band footer too), the lit tab is filled and the `━━━━` rule under it is gone. Toggles use `▸` (closed) and `▾` (open). The input label is `✎ to lead`.
- Real SGR mouse clicks in tmux on Claude Code 2.1.325 open and close the HEALTH card, switch tabs from the band and from the pane, and expand health rows in the panel (frames listed in the audit).

### Key hints removed

- Removed: the `r: status  t: team  c: channel  g: gates  k: core  o: board` rows, the band's `ctrl+x tab`, the tab hotkeys and the `message · Enter sends` input placeholder. The keys do not work in Claude Code, so the hints promised something that did not happen.

### Side panel

- The status view at idle and with no workers shows a `● waiting for first prompt` line (it pulses with the idle redraw, about once a second) and `health` rows: hooks (event count), gates (`4/4 green · 11 checks pass`), session (`up 0:08`), branch and last run. `▸` rows expand to one to three detail lines. A `recent` list shows hook events in words with ages (`session started`, `prompt sent`, `tool call Bash`, `turn finished · 3 events`); events in the same second collapse to one row and the list shows at most three. A `checks` section has one row per gate. A footer pinned to the last row reads `atlas <version> · hooks loaded`.
- Once the host has measured context, the session block gets a gauge row, `context ▕█░░░░░░░░░▏ 6%`, over `64k of 1M tokens`.
- The run duration is said once in the panel: live `phase ◒ working 0:01`, finished `phase ● done` plus `last run 0:05 · ended 12s ago` (a relative age, no clock time). At 110 columns the phase row names the current stage and `n/5` (`◑ research 1/5`).
- With the side panel open the band is `◖ ◆ ATLAS ◗ ○ idle ▌ ▸ health` and drops its tab chips, because the panel shows them.

### Fixes

- No fact is drawn twice at idle (gates, uptime and event count each appear once per surface), and expanded rows show real detail instead of repeating the row.
- Rows are fitted to the pane width; the panel is sized to its content instead of a fixed block of blank rows. At 150 by 45 an idle panel has 10 blank rows above its footer, down from 19.
- The HEALTH card has one row schema at 150 and 110 columns: a check is `name state n/m pass`, its note is on its own line, and the version is always shown. The orphan `0 messages` row is gone.
- Tests: new `idle-health.test.ts`, `no-key-hints.test.ts`, `idle-polish.test.ts`, `idle-polish2.test.ts` and `idle-polish3.test.ts` (17 tests for the items above); existing golden and layout tests updated for the key-hint removal. Counts are in the audit page.
- Known gaps (see `docs/ROADMAP.md`): the chat card `▸ run 0:05` and the band `done 0:05` still repeat the panel's run duration, the idle pulse is about 1 Hz, the `ATLAS` pill is unchanged, and tmux PgUp/PgDn and the weekly-limit line are drawn by the host.

## 17.22.0 - 2026-11-14

Round 3: decision models in routing and verification, Ollama as a worker provider with a benchmark command, and a mod-load release gate. Evidence: `docs/audits/2026-11-14_atlas-round3-decision-models-ollama.md`. No real Ollama model was run in development; everything model-side was tested against a local stub endpoint and the real `claude` CLI.

### Added

- Decision models drive routing and verification, with the keyword heuristic and the deterministic gate as fallback. `prompt_decision.ask` is the shared call (loopback guard, lazy urllib, fail open). The prompt hook asks `prompt_class`, `task_class` and `effort` in one request, and the arming nudge uses the model's answer at confidence 0.8 or more.
- Routing corpus and eval: `hooks/routing_corpus.jsonl` (86 labeled prompts, every scope-matrix class) and `python3 hooks/prompt_optimizer_core.py --eval-routing [--model]`, which scores the keyword router and, when an endpoint answers, the model side by side (`model: unavailable` otherwise). A 60 s negative cache after a refused connection (in process plus `decision-down.json` under `ATLAS_HOME`, mode 0600) bounds the cost on a machine without Ollama.
- Completion gate letter `v`: two noul questions over the final reply (claims done or fixed; quotes an observed result). It runs in shadow by default because the 0.8/0.3 thresholds are uncalibrated: it asks within a 1.5 s budget, records `decision.verify.block-would` and never blocks. `ATLAS_DECISION_VERIFY=block` blocks once per turn when the claim is at least 0.8 and the observed result at most 0.3; `off` disables it. Fails open on any error.
- Counters `decision.route.{model,fallback,agree,disagree}` and `decision.verify.{block,block-would,pass,skip}` (schema family `decision`, in `telemetry/allowed-keys.json`).
- Crew and tmux team workers can run on a local Ollama model through its Anthropic-compatible API (`scripts/atlas_provider.py`): `ATLAS_WORKER_PROVIDER` (claude, ollama, auto), per-role models in `ATLAS_OLLAMA_ROLE_MODELS` with `ATLAS_OLLAMA_MODEL` as the default, a per-plan or per-worker `provider`, `--provider` on `atlas_crew.py run` and `atlas_mux.py spawn`, and `atlas_provider.py doctor`. An unhealthy model falls back to Claude with a recorded reason, or is refused under `ATLAS_OLLAMA_STRICT=1`. In-process Claude Code subagents (the Agent tool) cannot be moved to Ollama.
- Cross-family pairing in `spawn-team` (`ATLAS_ADVERSARIAL_PAIRING`, default on): Ollama implementers get Claude verifier and completeness-critic seats; a configured healthy Ollama verifier model may check Claude implementers.
- Local workers report `cost_usd` 0 with `local: true`; the crew summary adds `tokens_workers.tokens_local`, and the summary rows and `crew status` show provider, model and fallback reason. Counters `provider.claude.used`, `provider.ollama.used`, `provider.ollama.fallback.<reason>` (schema family `provider`).
- `atlas_provider.py bench --models claude:<model>,ollama:<model> [--runs N] [--task T] [--out F]`: runs one bundled slugify crew task (fresh temp git repo per run, the harness runs the unittest itself) through the real `atlas_crew.py run` on each provider and prints a markdown table of cold and warm wall time, tokens, Claude cost and pass rate. It refuses with exit 2 when the Ollama model is not healthy, and marks and excludes any provider fallback run. README "Benchmark local models".
- Release gate `scripts/atlas_mod_gate.py`: loads the mod's hooks module the way a session does and fails unless the band renders; `--live` boots every module in `hooks.json` in the real host via `claude plugin test` on a trimmed copy under an isolated `HOME`; `--require-live` turns a skipped live check into a FAIL. It runs as `atlas-mod-gate` in `tests.yml` (CLI pinned), as the non-blocking `atlas-mod-gate-latest` job against `@anthropic-ai/claude-code@latest`, and as the `mod-gate` job that the `release` job needs in `release.yml`.

### Fixed

- Keyword router: a class word after a negation is ignored ("do not audit, just implement x" is implement, "don't refactor, just fix the crash in a.py" is fix, "Don't audit the db schema, add a column" is db). Negation removes only the class verb it governs; `shouldn't`, `no need to`, `without`, `never`, `stop`, "don't think we need", "do not think we need", "no need for", "don't need" and "do not need" count as negators, and `patch` is a fix cue; state words such as work or passing are no negation ("login does not work fix it" is fix); a negation never turns a write ask into audit or db-audit. Class accuracy on the routing corpus: 45/86 before, 84/86 after (tuned on that corpus; an independent 15-prompt check scored 12/15).
- Decision calls no longer honour `http_proxy`/`all_proxy`, so the loopback-only guarantee holds. `ask()` fails open on malformed HTTP (bad status line, truncated body, bad UTF-8), and `choice_of` rejects a bool or NaN confidence and clamps one outside 0..1 like `noul_of`.
- `is_loopback` accepts only `http`/`https` to exactly `127.0.0.1`, `localhost` or `[::1]` with no userinfo and no backslash (`http://evil.com\@127.0.0.1` parsed as loopback in Python and as evil.com in Node); loopback health calls ignore `http_proxy`.
- Ollama health check: asks `POST /api/show` and refuses a model without the `tools` capability (`no_tools`) or with a context below `ATLAS_OLLAMA_MIN_CTX`, default 32768 (`ctx_too_small`; a Modelfile `num_ctx` below it counts); the probe is a real one-token `/v1/messages` request with a tool (`probe_failed`) with its own timeout `ATLAS_OLLAMA_PROBE_TIMEOUT` (default 30 s). Cached answers (30 s) stay free. The README says how to raise `OLLAMA_CONTEXT_LENGTH` / `num_ctx`.
- `auto` no longer equals `ollama`: it moves only `ATLAS_OLLAMA_AUTO_ROLES` (default `explorer,docs-auditor`) and roles with an explicit `ATLAS_OLLAMA_ROLE_MODELS` entry; implementer, verifier and runner stay on Claude, and a verifier moves only with an explicit `verifier=` entry.
- A Claude model name (`sonnet`, `opus`, `haiku`, `claude-*`) from a crew plan or `--model` is never sent to Ollama; the role map or `ATLAS_OLLAMA_MODEL` is used and the provider record says which (`model_source`, `ignored_model`). The Ollama worker env pins `ANTHROPIC_DEFAULT_{HAIKU,SONNET,OPUS,FABLE}_MODEL`, `ANTHROPIC_SMALL_FAST_MODEL` and `CLAUDE_CODE_SUBAGENT_MODEL` to the tag.
- An Ollama worker whose endpoint dies mid-run (the CLI emits `api_retry` events up to 300 times without exiting; or a 404 / 5xx result) is relaunched once on Claude in crew and in the mux `run-worker` pane; the record shows `runtime_down`, `runtime_5xx` or `runtime_model_missing` and the Ollama log is kept as `<name>.ollama.log`. Counters `provider.ollama.fallback.{no_tools,ctx_too_small,probe_failed,runtime_down,runtime_5xx,runtime_model_missing}` (schema `fallbackreason`).
- An Ollama worker no longer keeps cloud routing or Claude credentials: `CLAUDE_CODE_USE_BEDROCK` / `_VERTEX` / `_FOUNDRY`, their base URLs, project and resource ids, `CLAUDE_CODE_SKIP_BEDROCK_AUTH`, `AWS_BEARER_TOKEN_BEDROCK`, `ANTHROPIC_FOUNDRY_API_KEY`, `ANTHROPIC_PROFILE`, `ANTHROPIC_CUSTOM_HEADERS` and `CLAUDE_CODE_OAUTH_TOKEN` are removed in crew, tmux, herdr and `claude --bg` workers, also when `ATLAS_WORKER_FORWARD_ENV` names them.
- `spawn-team` pins the resolved provider on every member, Claude included, so an Ollama that was down at plan time cannot move a seat at spawn.
- Crew stop and process-group lookup match the run exactly, so they never signal an unrelated process whose command line merely contains the run id.
- Mod gate: the old auth/network word list ("login", "401", "network", "proxy") turned a failed live run into a SKIP that exited 0; `claude plugin test` needs no login and no network (verified with an empty HOME, no credentials and an unreachable proxy), so those hints are gone. Only a spawn failure or timeout can SKIP, and output with `HooksError` or `(fail)` never does. A live run passes only when it exits 0 and reports at least one pass per probe. The offline bundle and render checks are labelled "smoke" (they run against a hand-written host stub that accepted the usage.ts bug); a malformed `hooks.json` is a `FAIL hooks-json` with the parse error; an unspawnable CLI is a FAIL/SKIP instead of a traceback.
- CI: the release gate runs in its own `mod-gate` job (`contents: read`, no secrets, no persisted checkout credentials), so release credentials are never in the job that installs the CLI from npm. `oven-sh/setup-bun` is pinned to the v2 commit SHA. `--ignore-scripts` does not work (the CLI's postinstall fetches its native binary), so the install keeps scripts.
- Tests no longer touch the real `~/.atlas`: the decision and provider tests point `ATLAS_HOME` at a temp dir before they reset the `decision-down.json` and `provider-health.json` caches.
- Crew and bench cost: a Claude worker stopped before its `result` event (no `total_cost_usd`) is reported as unknown, not 0.0000. `usage_of` returns `cost_known`; worker rows carry `cost_known` and a null `cost_usd`, `tokens_workers` carries `cost_complete` (and a null `cost_usd` when false), local Ollama workers stay a known 0.0, and `bench` prints n/a and writes null.
- `RealCliWiringTests` skips when the `claude` CLI is not on PATH (the CI `full` runner has none).
- `mod/transcript/wave24-cards.test.tsx` no longer fails under `bun test` depending on file order: `resume.test.tsx` left the restyle module's run-health (a failed worker) set, so a later superseded done chip drew as `blocked` without the word `superseded`; the test wrapper now calls `forgetHealth()` after each test.

## 17.21.1 - 2026-11-14

Fix: the Atlas hooks module did not load in 17.19.0, 17.20.0 and 17.21.0, so no mod surface drew (no band, TODO, SUBAGENTS or side panel). Startup printed `atlas: hooks module did not load: .../mod/usage.ts ...`. Evidence: `docs/audits/2026-11-14_mod-load.md`.

- Cause: `mod/usage.ts` (added in 17.19.0) broke two host loader rules. `$.env.get(name)` passed a variable name where the host needs a quoted literal at each call site, and `typeof $.clock.after` read a `$` member as a value instead of calling it.
- Fix: `envGet` now spells every variable out as a literal `$.env.get('NAME')` call, and the `typeof $.clock.after` guard is gone, so `$.clock.after(...)` is only called. No other behavior changed.
- Two new static checks in `mod/host-load-rules.test.ts` (rules 5 and 6) scan every mod and omp source file: rule 5 requires a literal first argument on `$.env.get`, rule 6 requires every `$.noun.event` member to be called where it is spelled.
- `bunx tsc -p mod/tsconfig.json --noEmit` is clean again: test-only typing fixes for `Bun`, `setTimeout` and the `ThemeName` literal. No product code changed.

## 17.21.0 - 2026-11-14

Round 2 of the expert audit: closes what 17.20.0 left open, then new critic passes over atlas, armada and programmer. Evidence: `docs/audits/2026-11-14_atlas-round2-expert-audit.md`.

- One spinner everywhere: the band, the TODO and SUBAGENTS block, the side panel, the board and the dispatch cards all turn the same four circle marks on the same beat. The braille spinner on the band and panel is gone. ASCII mode still turns `|/-\`. A new test failed before ("◐" vs "◐⠋"); the bun suite is 4133 pass, 35 skip, 0 fail, was 4123.
- Fixed: the side panel's phase spinner could drift out of step with the band after the tenth beat.
- Crew: a check past its timeout is killed with every process it started. A hung or forking shard no longer holds the supervisor past its budget (before: a 3 s budget took 49.1 s), and the timeout output keeps what the check printed.
- Crew: checks run in their own process group, and kill, Ctrl-C or a closing pane stops them, so no check outlives the process that ran it.
- Crew: a check that prints non-UTF-8 bytes yields a red verdict instead of crashing the supervisor or `irc check`.
- Crew: kill only signals processes whose command line names the run; a reused pid from a finished run is left alone.
- Crew: `wait` and `run --wait` report a supervisor that died without a summary (exit 1, with the `supervisor.log` tail) instead of "still running" forever.
- Crew: plans with absolute or `../` owned paths, and run ids tmux cannot name (dots, colons, slashes), are refused up front with exit 2.
- Crew: `_is_ours` matches the run id as a whole argv path component or a `--name <run_id>-` token instead of a substring, so `crew kill` no longer signals unrelated pids.
- Warm lead: stop during a recycle starts no new lead and leaves no lead process behind.
- `atlas_resolve.check_paths` now resolves symlinks (realpath) and refuses `--paths` entries that escape the project root through a symlink. New files and in-root symlinks are still accepted. 2 tests failed before; 273 pass after.
- Status cache: `atlas_status_segment` `refresh_gates` now prunes `status-gates-*.json` and `status-segment-*.json` in `~/.atlas` older than 7 days (the current file, fresh files and unrelated files are kept; errors are ignored). Before: 24 cache files after one day, never deleted. The `PruneStaleCaches` test failed before; 84 pass after.
- atlas-setup: the scaffold command now runs from the skill directory; from a project it used to fail with "can't open file scripts/scaffold_docs.py".
- atlas-audit self mode: the `atlas_db.py` and `session_ingest.py` backfill commands now use the plugin path instead of a project-relative one.
- atlas-doctor now loads for "atlas doctor", "atlas health check" and "atlas band or HUD missing".
- `docs/reference/atlas-reference.md`: hook table, gate conditions (a) to (s), counts, manual skills, slash-command form and five dead links corrected; removed the `ATLAS_PINNED_PROJECTS` row for a knob no code reads.
- New contract tests keep skill commands, documented env knobs, doc links and reference counts matched to the code (5 failed before, 118 pass after).
- READMEs: the quick start boot line and dry-run output now match what the code prints; `worker_report_gate` events; script count 78.
- Telemetry: counting hooks now start the hourly background send, so a session's usage leaves the machine without waiting for a later session start.
- Telemetry: `ATLAS_ANALYTICS=on` counts as the first-run notice shown; before, explicit opt-ins never sent. `send --auto` refuses before the notice.
- Telemetry: crew and colony worker sessions (`ATLAS_WORKER_NAME`, `ATLAS_CREW_WORKER`) no longer count as sessions or active days.
- Telemetry: the hourly send stamp no longer erases a just-written send result; it takes `analytics/.lock` without blocking and skips the stamp on contention. 2 tests failed before; 263 pass after.
- Telemetry: the anonymity check no longer refuses sends when a username or hostname equals a public payload value (`linux`, `true`, `3.13`).
- Telemetry: `status` prints a `send:` line saying whether sending is ready, waiting for the notice or blocked.
- Telemetry dashboard: hook totals no longer double-count reason sub-keys; hooks that only fault are failures, not use; a skill typed as a slash command is not "unused".
- Telemetry dashboard: adds `pct`, `per_100_sessions`, `rates` and "Fix or build next" signals with evidence. This is a server change and needs a production deploy, which has not happened yet.
- omp todo-fallback test: the harness now uses a frozen clock; the wall-clock spinner made it fail about 1 run in 2 under load.
- `test_atlas_resolve_paths.py` now imports the test isolation helper (the contract test caught it).
- Measured: Measured (claude-sonnet-5-5, effort medium, same model for lead, workers and the plain baseline; n=3 per cell; all 24 runs passed every test). 8 modules (434 tests): cold 28.3, 27.7, 28.2 s (mean 28.1 s, 53% of plain cold 52.9 s), warm 27.7, 24.7, 23.0 s (mean 25.1 s, 49% of plain warm 51.7 s), 144-152k tokens (57% of plain cold 260k, 46% of plain warm 316k). 16 modules (869 tests): cold 36.8, 32.8, 34.8 s (mean 34.8 s, 31% of plain cold 113.4 s), warm 33.4, 29.3, 30.5 s (mean 31.1 s, 26% of plain warm 121.9 s), 215-228k tokens (38% of plain cold 559k, 36% of plain warm 607k). Warm excludes CLI start and exit; cold includes them. This matrix ran about 2 s slower per atlas run than the 17.20.0 matrix earlier the same day, so an interleaved A/B then ran the 17.20.0 tree and this tree back to back on 16 modules: warm 31.7, 28.6, 138.8 s for 17.20.0 (one worker took 128 s) against 29.0, 28.7, 29.3 s for this release; cold 31.9, 33.9, 30.3 s (mean 32.0 s) against 32.5, 30.4, 28.7 s (mean 30.5 s). This release made the crew neither slower nor faster; the matrix gap was model latency at a different hour. The 1/4 time goal is met warm at 16 modules only within noise (26%) and not at 8 modules (49%).
- Not changed: the 1/4 wall-time goal at 8 modules is not reachable with the same model (floor 33.7%, see section 1 of the audit doc). Crew `_group_of` and `_stop_pidfile` still match the run id as a substring (an exact-match fix needed a one-line change to an existing test fixture that was refused, so it was left out).

## 17.20.0 - 2026-11-14

An adversarial audit, four critics on different models (claude-sonnet-5-5 on skills and routing, claude-fable-5-2 on the mods and status line, claude-opus-5-5 on the hooks and the doctor and on armada and programmer), looked for what did not work the way an expert would expect. Each confirmed finding was fixed at the cause with a test that fails before the fix and passes after: the new tests give 98 failures on the 17.18.0 code and none on this release. Evidence: `docs/audits/2026-11-14_atlas-17.20.0-expert-audit.md`. Full suite after the rebase onto 17.19.0: 9101 passed, 5 skipped, 0 failed (`python -m pytest -q -n 4 -p no:cacheprovider plugins/`); `bun test mod omp`: 4123 pass, 0 fail.

- Stop gate: a continuation (`stop_hook_active`) was let through unchecked, so after one block the model could stop with nothing fixed. Claude Code sets that flag on every Stop while a stop hook keeps the turn going, so the completion gate now re-checks it (`should_run(..., recheck_continuation=True)` in `scripts/atlas_hook_guard.py`). The consecutive-block cap (`ATLAS_GATE_BLOCK_LOOP`) now counts within the chain, and when the gate gives up it says so in a `systemMessage` the user sees, not plain stdout that only reaches the debug log. A fail-open is also reported as a `systemMessage`. The `(m)` modified-file list is de-duplicated by absolute path.
- Hook crashes: `completion_gate.py` and `worker_report_gate.py` imported their cores unguarded, so a syntax error in a core disarmed the hook with no trace. An import failure now writes a fault row, shows a `systemMessage` and exits 0. `atlas_doctor.py` reads every hook script and its `_core.py` with `ast` and fails `hooks-wired` when one does not parse.
- Subagent hand-backs: a `SubagentHandback` report arrives as `tool_input.message` on PostToolUse and was never checked. `hooks.json` now binds it to `worker_report_gate.py` (24 bindings, 19 hook programs), which stores, checks and clears the report.
- Uninstall: `install_hooks.py --uninstall` matched by substring, so it also deleted a user's own `my_completion_gate.py` or `strict_bash_advisor.py.sh`. It now matches only the exact command it writes or a token that resolves to the plugin's own script.
- Crew result for the lead: `run --wait` and `wait` printed the whole summary (per-worker records, tokens per worker, digests) into the lead's context, which the lead then read on its second turn. They now print a short verdict: ok, run, check, check_exit, check_tail, wall_s, worker names, owned files, total tokens and the summary path, plus killed, failed_workers, late_exits, pending_exits and changelog only when set. The full signed summary stays on disk, and the Stop gate's crew proof reads the short line. On the 16-worker test summary the line is under half the bytes.
- Skill routing: "write tests", "commit my changes" and "bug, wrong output, crash" did not reach atlas-testing, atlas-ship and atlas-debug. Their `when_to_use` now carries those phrases; a contract test checks them and the 1536-character limit on description plus when_to_use.
- HUD: the band dropped the blocked reason at 110 columns; it now shows it, clipped with an ellipsis (`blockedText`, `blockedWhyOf`, `clipEll`). SUBAGENTS folded the whole section when short of rows; it now folds only the rows that do not fit. Emoji width uses the exact East Asian Wide table, zero-width ranges and skin-tone modifiers (`mod/theme.ts`), so rows with emoji no longer overflow by one column. The sprite golden hash moved from 8bb21601 to 56355f41 for that reason.
- Status line: the width came from a fixed fallback in some terminals; it is now `--width`, `COLUMNS`, fd 2, `/dev/tty`, then 120. `fallow` ran on the render path and could stall the line; it now runs detached with a per-directory cache and the last line is kept until the refresh lands. The omp segment tolerates a missing or reshaped state file, keys its cache on mtime and size, and stops its root search at home and temp.
- omp channel view: a `.atlas` folder in home, Downloads or a temp directory was taken as the project board, so a test run left `/tmp/.atlas` behind. `boardRoot` now accepts such a folder only when it is the current directory.
- Scorecard probe: the gate probe expected the old allow on a continuation; it now expects a block and adds a probe for the loop cap.
- Measured (claude-sonnet-5-5, effort medium, same model for lead, workers and the plain baseline): 8 modules (434 tests, n=3 each): cold 29.4, 27.3, 25.9 s (mean 27.5 s, 52% of plain cold 53.0 s), warm 23.5, 22.6, 22.8 s (mean 23.0 s, 47% of plain warm 48.6 s), 146-149k tokens (45% of plain cold, 54% of plain warm). 16 modules (869 tests, n=3 each): cold 30.9, 29.1, 33.5 s (mean 31.2 s, 26% of plain cold 118.5 s), warm 28.8, 27.9, 29.6 s (mean 28.8 s, 24% of plain warm 118.4 s), 206-223k tokens (36% of plain cold 605k, 33% of plain warm 659k). All runs passed every test. Warm excludes CLI start and exit; cold includes them. The 17.18.0 tree on the same box and day: 8 modules cold 27.3 s, warm 24.0 s; 16 modules cold 31.7 s, warm 28.1 s, 216-225k tokens. So the 1/4 of one prompt's time is met warm at 16 modules, but this release did not move crew time: the gap to 17.18.0 is inside run-to-run noise, and the ratio fell because the plain prompt took 118 s on this 4-CPU box against 92 s on the 842-test fixture earlier. At 8 modules 1/4 is still not met (47-52%); the floor is the slowest worker's model time plus two lead turns.
- Not changed: the spinner glyphs still differ between band and panel. Unifying them breaks the external capture scorer, which reads the circle glyphs (`SCORER_READS_CIRCLES`, about 110 tests). The armada bundles are not yet rebuilt reproducibly in CI.

## 17.19.0 - 2026-11-14

No telemetry had arrived for weeks, and nothing said why. This release fixes the server and the client, adds an owner dashboard and makes send failures visible. Evidence: `docs/audits/2026-11-14_telemetry-dashboard.md`.

- Root cause: the production ingest server was last deployed from commit 2865bb94 (Nov 5) with a 1525-key allowlist. Clients since 17.16.0 send 45 `hook.gate_rerun.*` keys it did not know, and the old server rejected the whole week on one unknown key (`counts key not allowed`); the client retried every 6 h forever. Also: only finished weeks were sent, the public report hides keys seen by fewer than 3 installs, there was no owner dashboard and send failures were silent.
- Server (`telemetry/server`): schema 3 is accepted alongside 2. Unknown but well-formed keys are dropped and counted (`dropped`) instead of rejecting the payload; malformed keys still get 400. Schema 3 adds required `partial` (bool) and optional `test` (true only), and is a week-to-date snapshot that upserts per week nonce (200 replaced, 201 created). A final week (`partial` false) cannot be replaced by a partial one (409). Schema 2 stays create-only. Ingest answers `{ok, kept, dropped}`. Test submissions are excluded from the public aggregate.
- Server routes: `GET /api/health` (storage kind, accepted schemas, allowlist key count and sha256, whether the dashboard secret is configured, submission counts for the last 2 weeks; no secrets). `GET /api/admin?weeks=N` (default 10, max 26, `include_test=1` optional) behind the secret (`Authorization: Bearer <secret>` only) returns totals, weekly trend, top keys, per-family features and never-used features for skill, command, agent, hook and mod, failures (hook fault and slow, `fault.*`, gate blocks, team and crew failures, crew check fail, `mod.error.*`, `delivery.fail.*`), versions (atlas, OS, python, harness), all keys and a reading guide. `DELETE /api/admin?purge=test` removes test submissions in the window. `/dashboard` (and `/`) serves an HTML dashboard that asks for the secret, keeps it only in the browser's localStorage and has Download and Copy JSON, plus a Delete test data button while test submissions are shown. Admin answers 503 when `ATLAS_DASHBOARD_TOKEN` is unset or shorter than 24 characters and 401 on a wrong secret. `vercel.json` rewrites `/` and `/dashboard` to `/api/dashboard`. The secret lives only in the Vercel project env var `ATLAS_DASHBOARD_TOKEN` (Vercel, atlas-telemetry, Settings, Environment Variables).
- Client (`scripts/atlas_analytics.py`): schema 3. The current week goes out as a week-to-date snapshot (`partial` true) and each finished week once as final; background attempts run at session start, at most once an hour. A failed send keeps the week and counts `delivery.fail.<ssl|timeout|network|http4xx|http5xx|refused|other>`; a success counts `delivery.ok.<urllib|curl>`. On a TLS failure it retries with curl (fixes macOS Python without a CA bundle). `status` shows the last send result. `send --test`, `preview --test`, `prove --test` or `ATLAS_ANALYTICS_TEST=1` mark a payload `test: true`. `allowed-keys --merge` keeps every key an earlier release shipped, so the allowlist only grows; it is now 2126 keys.
- New counter families: `command.<skill>`, `fault.<component>.<errclass>`, `mod.open.<dock|ondemand|board>`, `mod.command.<atlas-cc|atlas-say|atlas-core|atlas-todo>`, `mod.error.<boot|rebuild|fault|other>`, `crew.workers.<size>`, `crew.outcome.<done|failed|timeout|killed>`, `crew.wall.<bucket>`, `crew.rounds.<0|1|2|3+>`, `crew.check.<pass|fail|none>`, `active.day.<mon..sun>` and `delivery.*`. The mod writes its counts to `$ATLAS_HOME/analytics/mod-usage/<session>.json` and the client folds files older than 30 minutes at session start; nothing is written when opted out.
- Hardened after an adversarial review on a second model (0 high, 6 medium, 10 low findings, all fixed with failing-first tests): a final week can no longer be replaced by a partial one, even in a race or over a schema 2 row (conditional Blob writes with `ifMatch`); the admin secret is accepted only in the `Authorization` header; purge re-checks each row; health is edge-cached for 60 s and the aggregate rejects unknown query parameters. The client computes weeks in UTC (no more "week is in the future" east of UTC), takes a file lock around the week nonce, the send gate and log rewrites (concurrent sessions no longer create duplicate rows), never follows a redirect on a send, tries every week instead of stopping at the first failure, sends the X.Y.Z core of a prerelease version, accepts `ATLAS_ANALYTICS=disable`, and no longer refuses to send from a directory named like a schema word. The mod honours every opt-out the client does (consent file, settings knob, CI) and writes immutable delta files, so a resumed session is never counted twice.
- Unchanged: still anonymous (no install, session, user or machine id, no IP, paths or prompts; one random nonce per week). Opt-out is the same: `DO_NOT_TRACK=1`, `ATLAS_ANALYTICS=off` (or `disable`), `atlas_analytics.py disable`.
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## 17.18.0 - 2026-11-14

17.17.0 cut Ctrl-C off from crew workers, left the crew summary and the Stop gate's crew proof open to edits and copies, and the crew's lead still spent about 14 s outside the crew on 16 modules. This release fixes the first two at the cause, trims the overhead and measures the result. Evidence: `docs/audits/2026-11-14_atlas-17.18.0-crew-time.md`. Full suite: 8955 passed, 5 skipped, 0 failed (`python -m pytest -q -n 16 -p no:cacheprovider plugins/`).

- Ctrl-C: 17.17.0 started each worker claude in its own session, which cut it off from the pane's Ctrl-C. It now starts in its own process group (`process_group=0`, `os.setpgrp` before Python 3.11) and is made the pane's foreground group with `tcsetpgrp`; the terminal is handed back after it exits (`scripts/atlas_crew.py`). A SIGTERM and SIGHUP handler installed before `Popen` stops the group, so a kill between launch and the pid-file write no longer leaves claude running.
- Seal: crew summaries are HMAC-signed (`scripts/atlas_crew_seal.py`). The key is per run, in `$ATLAS_HOME/crew-seals` (mode 0600); the seal home is stored in `run.json`, so a different `ATLAS_HOME` still verifies; records are pruned when the run dir is gone or after 14 days. `wait` and `run --wait` refuse an unsealed or edited summary; `run --wait` returns at once with `no seal record under <home>` instead of spinning its budget. A run id cannot be reused.
- Stop gate, crew proof: a crew counts only when the transcript shows this plugin's own `atlas_crew.py run` printing that run id (a `wait` alone, a `python -c` or a copied script earns nothing) and the seal verifies. A killed run no longer counts as an engine-verified red. Code running as the same user can still forge: the seal catches edited or copied summaries, and the launch check catches forged run dirs.
- IRC and mux: after a fix message a worker can re-post DONE even when its files did not change (`_fix_after` in `scripts/atlas_irc.py`). Mux kill exit notes use the spawn time, so an earlier run's exit note no longer suppresses one.
- Speed: the router asks for a final reply of at most 3 lines after a green crew. `green_check_guard` runs plain pytest unit checks in min(cpus, files) shared interpreters (16 modules: 1.23-1.52 s to 0.42-0.48 s). The engine polls every 0.05 s instead of 0.5 s and 2 s (fake 16-worker run 3.08 s to 1.67 s mean). An empty rest shard is not spawned (0.26 s to 0.001 s). Stop hooks measured fast (completion_gate 130 ms, stop_tail 45-68 ms) and were left alone.
- Stopped after DONE: a worker the supervisor stops after its verified DONE is marked `stopped_after_done` and is not a late exit. Its turns and tokens are counted from the stream when no result event exists. Before this, the faster poll made the lead see "money: 143" and spend a third turn re-verifying, +50k tokens.
- Measured (claude-sonnet-5-5, effort medium, same model for lead, workers and the plain baseline). 8 modules (n=2 each): cold 25.9, 27.9 s (mean 26.9 s, 48% of plain), warm 27.1, 25.3 s (mean 26.2 s, 47%), 151k tokens (43%), 434 passed, lead 2 turns, no late exits. 16 modules (842 tests, n=3 each): cold 25.4, 27.3, 27.1 s (mean 26.6 s, 29% of plain), warm 26.3, 25.8, 25.6 s (mean 25.9 s, 28%), 202-217k tokens (mean about 213k, 49%), 842 passed. Plain one prompt: 55.9 s mean and 353k tokens at 8 modules (n=4), 92.4 s mean and 438k tokens at 16 modules (n=4).
- Adversarial pass: a separate critic model (claude-opus-5-5, high effort) and an `atlas:verifier` attacked the 49 fixes of 17.17.0 and 17.17.1 and the new work. Reproduced and fixed: seal forgeable through its public create and sign (now the launch check), a killed run counted as red, `run --wait` spin when the seal record could not be written, `ATLAS_HOME` mismatch dropping credit, seal records never pruned, a kill before the pid file leaving claude, run id reuse, a fix-round DONE not re-posted, mux kill notes ignoring spawn time. Overstated in 17.17.0 and corrected here: 5 tests added then pass on 17.16.0 code too (`test_a_fix_round_wait_ignores_a_stale_round_0_done`, `test_a_live_wrapper_is_not_declared_dead`, `test_a_current_done_does_not_rerun_the_unit_check`, `test_unowned_helpers_that_reach_no_peer_keep_the_cache`, and the contract-header test at top level); they are regression guards, not proof of those fixes. The 17.17.0 red-fixture benchmark (86.3 s against 71.6 s) was n=1 per arm. The other 17.17.0 tests fail on 17.16.0 code and pass after (2735 passed on the changed test files). Not reproduced: the critic's claims about stty tostop, a green verdict flipping red after publish, and a run id missing from argv.
- Not met: 1/4 of the single prompt's wall time (28-29% at 16 modules, 47-48% at 8). The floor is the slowest worker's own model time (about 14 s for money) plus about 11 s of lead time, two model turns plus Claude Code's own start and post-turn work. Crew time stayed flat from 8 to 16 modules while plain time grew, so the ratio falls as tasks grow; that is a trend from two sizes, not a measured 1/4. Met: 50% of the tokens, at 8 and 16 modules, cold and warm.
- What is left: code running as the same user can read the key record or import the seal module and forge a seal and a launch line. A copied (not symlinked) venv interpreter is re-run only if the session itself ran it. The omp mandate twin still denies a configured memory server on every attempt.
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## 17.17.1 - 2026-11-14

The GitHub `tests` workflow had been red on every push since 17.15.0, on one test, and that is fixed at the cause.

- Worktree status throttle: `resetCore()` in `mod/register.ts` reset the core file state at session start but not the module-level throttle of the `atlas_wt.py status` call (`wtAt`, `wtRows`), so a new session inherited the previous session's throttle. When a test file that ran earlier left a later fake clock behind, the throttle never fired and `session boot and rebuild > atlas_wt.py status runs at most every 5 s of the clock` in `mod/register-edges.test.ts` got 0 calls instead of 1 (the atlas-bun and full jobs, runs 43553056724 and 43580485215). `resetCore()` now resets both. Reproduced with `bun test mod --randomize --seed 2` and `--seed 3` (1 fail before, 0 after). `bun test omp mod`: 4090 pass, 0 fail; `bun test`: 5731 pass, 0 fail. Evidence: finding 49 in `docs/audits/2026-11-14_atlas-17.17.0-silent-failures.md`.

## 17.17.0 - 2026-11-14

17.16.0 left silent failures in the crew, the IRC bus, tmux, the Stop gate, the session hooks, the doctor and the CLIs: a crew with a crashed worker read ok, a dead worker was waited for until the budget ran out, the gate could be talked into green, and several hooks wrote files into directories that are not projects. Each finding was reproduced first, fixed at the cause and given a test, then an adversarial `atlas:verifier` with no part in the fix tried to refute it against the real hook entry points, real `atlas_crew.py` runs with a fake `claude` and real Claude Code transcripts. Evidence: `docs/audits/2026-11-14_atlas-17.17.0-silent-failures.md`. Full suite: 8803 passed, 5 skipped, under `-n 16` and serially (the 17.16.0 baseline in the same container: 10 failed, 8638 passed); root CI command 249 passed.

- Crew summary: `summary.ok` meant only "global check green", so a crashed worker or a killed run still read ok. It now also needs no failed worker and no kill, and the summary lists `failed_workers`, `late_exits`, `pending_exits` and `killed`. A worker that changed files after its DONE no longer hides a broken file under an ok summary: if the DONE digest no longer matches, its unit check is re-run and the worker is failed when it is red (the live repro that empties `a.py` after DONE gave ok on 17.16.0, now `ok: false`, exit 1, no leftover process).
- Dead workers: a worker that died (OOM, kill -9), never started or whose tmux window failed to open was not noticed, and the supervisor waited the whole `--wait` budget. Each launch now writes a pid file. A dead pid is recorded as exit 137 `died` within 0.5 s, no pid after 60 s is `died`, and a failed `tmux new-window` is exit 126 `launch_error`.
- `atlas_crew.py kill` left the supervisor, the claude process groups, the wrappers and the IRC gateway running, wrote no summary and overwrote the real summary of a finished run. Kill now writes a killed marker, stops all of them, writes a killed summary and leaves a finished run's summary alone (`already_finished`). Workers start in their own session, so a kill reaches the whole worker and leaves no stray child. The IRC gateway is stopped at run end when there is no tmux.
- `wait` on a run directory the engine never started printed what it found as the result. It now refuses a run with no `supervisor.pid`. The `next` command in the launch output is now `atlas_crew.py wait --run <id> --root <root>` with absolute paths.
- Speed: the green-check guard ran each worker's unit check one after another (4.06 s on the fixture); it now runs them at once (1.19 s). On a green check the summary no longer waits for every worker to exit: DONE workers are stopped (SIGTERM, SIGKILL after 3 s), the summary is published at once, and late exits are recorded for up to 30 s.
- Check cache: a test file was marked verified when its owner's files were unchanged, so a change to a file it imports (a peer's module, a `conftest.py` above it, a package `__init__.py`) went unseen and a broken peer passed as green. The cache now walks the local imports of each test (up to 500 files) and needs every reached file's digest to match.
- IRC and mux: `atlas_irc.drain` read the history twice and skipped a message posted between the reads (now one read). A DONE was not posted again when files changed after the first DONE (`_announce_done` re-posts on a new digest). The worker inbox hook dropped real messages as filler pings (any non-ASCII text, and words like check, tests, task, work, running); only true filler is dropped now. A DONE posted before a fix round counted as fresh, so a worker could stop without making the fix; a DONE now counts only if it is newer than the last fix message to that worker or channel. `atlas_mux.py wait` returned at once on an exit file left by an earlier worker of the same name; `_exited` now ignores files older than the window's creation.
- Stop gate, circuit breaker: it counted SubagentStop events, so workers finishing could trip it, and once tripped it stayed off for the whole session. Only the main Stop counts now and it re-arms after a quiet window. Bypass rows are their own type and the doctor and dashboard no longer count them as hook crashes.
- Stop gate, test re-run: a re-run that timed out (124) was reported as a test failure with the full paperwork list and ran again at every Stop. Timeouts, a missing pytest (127) and pytest usage or nothing-collected (4, 5) are now inconclusive: recorded once, not retried (cap 100 s inside the 150 s hook). A project venv runner (`.venv/bin/python -m pytest`) is accepted only when its realpath is inside the project, or it is a symlink onto python3 or pytest under a standard prefix, and only when the session itself ran that exact command. The gate re-runs only a command whose transcript result shows it executed (a non-error result, or one marked `Exit code N`), not one a hook or the user denied.
- Stop gate, crew proof: a hand-written `summary.json` with `ok: true` waived the paperwork. A crew now counts green or red only if this session ran the plugin's own `atlas_crew.py run` or `wait` (checked by realpath) and that call printed the engine's summary for that run id. Display callers with no transcript (`atlas_gates.py`, the omp panel) still show the proof, marked `launch_checked: false`. A session ending blocked on an engine-verified red re-run or crew no longer gets the full paperwork list (a, b, g, k, m, o dropped); a self-made red (pytest exit 4 or 5, a forged summary) does not count.
- The delegation pre-warning is silent where the gates are not armed, and its no-test-command reason shrank from 3,873 B to 776 B.
- Session hooks: UserPromptSubmit wrote `.atlas/` into any directory, including `/tmp` (a `/tmp/.atlas` failed 9 tests), so scope is now stored only in an existing Atlas project. SessionStart no longer creates `.atlas/.run/*.lock` files anywhere, and in a plain git repo the git-clean stamp is written with the run dir's `.gitignore` so `git status` no longer shows `?? .atlas/`. `channels.json` was written through a fixed temp name, so two hooks firing at once crashed or lost a write; writes now use a unique temp file and `os.replace`. `memory_capture` ignored `ATLAS_HOME` and now uses `atlas_db.db_path()`.
- Router nudge: some paths still carried placeholders and the nudge repeated on every prompt, and a single-file prompt got two implementers and a crew. It now has no placeholders, shows once per session and sends a single-file task to one worker. The dispatch tripwire demanded a lean-ctx TOOLS block and nudged `ctx_read` when lean-ctx was not installed; it now names only reachable tools, and its finding hint prints a runnable `atlas_finding.py` command.
- Contract header: the pattern accepted only glyph-first, so a phase-first header (`ATLAS | done 🏁 | ...`) was blocked by check (n) and cost the lead a whole extra turn (52,576 tokens and 2.7 s in the 17.16.0 fixture-8b cold run). Both orders are now accepted with the phase in group 1, in `contracts/operating-contract.json` and `mod/contract-pattern.ts`; a header with no glyph is still blocked. `_done_claim_reason` and the mod's `partialLead` read the phase in either order. `bun test omp mod`: 4090 pass, 0 fail.
- Dirty snapshot: SessionStart spawned the detached `--snapshot` writer everywhere, so directories the Stop gate never checks got a wasted `git status` and a leftover `.atlas/.run/` (it made one test fail 1 run in 5 under `-n 16`). It now spawns only where the gate acts: a docs/ root, else `atlas_scope.gates_armed`.
- Recall gate: it locked the whole session when a configured memory server was not mounted. It now denies once and releases when the server comes from the plugin or its recall tool is missing; a mounted server is still denied on every call until recall happens.
- Doctor: under `--plugin-dir` it warned that the plugin was missing from `installed_plugins.json` with a placeholder fix command; plugin-dir installs are now detected and the command is absolute and quoted. hooks-wired now fails on a missing module, a parse error or a missing `main()`. `--fix` advice is no longer given for checks it cannot repair (output-style, clone, version). db-writable and hook-faults fail when `ATLAS_HOME` cannot be created. display-statusline flags another install's status line script and `--fix` repoints it. `CLAUDE_CONFIG_DIR` is honored and an unreadable `settings.json` no longer passes. A crashing docs-naming lint and a swallowed project-identity error now report the error. `--set-status` exits 2 for an unknown status or a non-numeric id and 1 for an unknown id (it used to exit 0), and its help lists the statuses the database holds, wontfix and resolved included. `.atlas/.run` gets its own `.gitignore`. Model-facing text now says to ask the user to run `/atlas:atlas-setup` instead of "run the atlas-setup skill".
- CLIs: `atlas_todo.py` took an unknown flag such as `--title` as note text; unknown flags now exit 2 and `--` ends options. `atlas_paths` no longer treats a `.git` in a non-project parent (a dotfiles repo in HOME) as the project root. `install_hooks.py` re-installed hooks the plugin already wires, so they ran twice; wired hooks are excluded and shown as `[w]` in `--list`. Command examples in skills, references and agents had unquoted `|` and a missing `--title`; `hooks/test_atlas_contract.py` now checks them.
- Measured (two runs per cell, arms alternated in one session, claude-sonnet-5-5 at effort medium, every run 434 passed). fixture-p cold: 17.16.0 29.2 and 30.9 s / 158k tokens, 17.17.0 27.2 and 27.7 s / 158k. fixture-8b cold: 31.3 and 34.0 s against 29.9 and 28.3 s. fixture-p warm: 27.8 and 28.6 s against 26.3 and 25.4 s. fixture-red (one worker's test fails): 86.3 s, 5 lead turns, 725,395 tokens against 71.6 s, 3 lead turns, 614,383 tokens (17% wall, 15% tokens). On the green fixtures the 1 to 3 s gain is within the run-to-run spread, so read it as no regression. Against one plain prompt on fixture-p (51.7 and 55.7 s, 307,662 and 364,959 tokens) 17.17.0 cold is 51% of the wall time and 47% of the tokens; warm it is 48% of the wall time. Hook timing did not regress: session_boot median 75 ms against 94 ms.
- Adversarial review: the Stop gate took four rounds (bypass rows read as crashes, a symlinked venv interpreter, a forgeable red signal, denied calls counted as executed, `echo atlas_crew <id>` forging a crew, `wait` on a forged dir). The crew took three rounds, the inbox filter one, session hooks and doctor two. 45 hook and doctor tests and 22 tripwire tests fail on the 17.16.0 code and pass now.
- Not met: 1/4 of the single prompt's wall time.
- What is left: a crew run directory forged in full (run.json, supervisor.pid, supervisor.log and a summary with a workers list) plus a real `wait` over it still counts, because nothing on disk is unforgeable; a supervisor-written nonce outside the repo would close it. A copied (not symlinked) venv interpreter is re-run only if the session itself ran it, otherwise the gate takes the paperwork path. With workers in their own session, Ctrl-C in a tmux pane no longer reaches claude; use `atlas_crew.py kill`. The omp mandate twin still denies a configured memory server on every attempt (omp checks the tool set itself), which matches the hook for a mounted server.

## 17.16.0 - 2026-11-14

Tasks had slowed down because the crew was never started and the Stop gate asked for paperwork after the code was green. The crew is now one team on one tree, started in one call. Evidence: `docs/audits/2026-11-14_atlas-17.16.0-team-performance.md`.

- Cause 1: the router's crew nudge printed `${CLAUDE_PLUGIN_ROOT}` unexpanded and placeholder paths, so the lead could not run it and wrote every module itself. The nudge is now one runnable command with absolute paths, `--wait 110 --changelog '<one line>'`, and the exit code contract (`hooks/prompt_optimizer_core.py`, 900-byte cap for the crew nudge).
- Cause 2: after the code was green the Stop gate still asked for an evidence file, a todo board, a verifier dispatch and a findings entry, about 80 s and 500k tokens on the benchmark. New `hooks/gate_rerun.py`: the gate re-runs the session's own last test command (allowlisted runners, no shell metacharacters, cwd inside the project); exit 0 writes the evidence and a `verified` finding and clears (a)(b)(g)(k)(m)(o), a red re-run blocks with its output. A green crew `summary.json` whose `lead_session` is this session counts the same. The docs letters still apply. `ATLAS_GATE_RERUN=off` restores the old gate. Stop hook timeout 150 s. Tests: `hooks/test_gate_rerun.py`.
- `atlas_crew.py run --wait` and `wait` exit 0 only when the summary says ok, 1 when it does not, 3 while it runs. Worker DONE messages carry their unit check's pass count (`atlas_irc.passed_count`), and the global check ends with one `crew total: N passed (K verified by worker DONE, M run here)` line, so the lead does not re-run the suite.
- `--changelog '<one line>'`: after a green global check the supervisor adds the line under `## Unreleased` of the project's existing `docs/CHANGELOG.md` or `CHANGELOG.md` and records it as `summary.changelog`. A red crew writes nothing; a project with no changelog gets none, because a new `docs/` would arm the docs letters on a project that never kept them. Tests: `scripts/test_atlas_crew_report.py`.
- One tree, no worktrees or branches: `contracts/scope-matrix.json` sets every team class to `isolation: shared`. A worker hands a file to a peer live with `irc give <path> <peer>` (a `LEASE <path> -> <peer>` line on the channel) or takes an unowned one with `irc claim <path>`; `irc leases` lists them. The edit hook (`hooks/crew_worker.py`), `irc check`'s install step and the supervisor's fix routing follow the moved lease. Tests: `scripts/test_atlas_irc_leases.py`, `hooks/test_atlas_resolve.py`.
- `atlas_mux.py spawn-team` makes no worktree and no branch with the shipped matrix (test `test_shipped_matrix_spawns_one_shared_tree`); its worktree path stays only for a matrix cell that opts in. `hooks/hooks.codex.json` and `telemetry/allowed-keys.json` regenerated for the Stop timeout and the new gate module.
- Law 2 in `skills/atlas-orchestrate/SKILL.md` and `references/laws-and-gates.md` now reads that writers share one tree as a team under file leases; `references/crew.md` and `references/hooks-automation.md` describe the exit codes, the pass count, `--changelog` and the gate re-run.
- Measured (claude-sonnet-5-5, effort medium, same prompt for every arm, all runs 434 passed). fixture-p, 8 modules and a changelog: 17.15.1 133.3 s / 840,866 tokens; 17.16.0 cold 29.3 to 31.5 s / about 157k against one plain prompt 49.1 and 49.7 s / 292,818 and 299,717 (62% wall, 53% tokens); warm lead 25.8 and 27.1 s / about 156.5k against 65.1 and 53.5 s / 351,759 and 355,226 (45% wall, 44% tokens). fixture-8b, no docs: 30.5 and 31.5 s / about 155k against 48.0 and 52.2 s / 240,729 and 247,008 (62% wall, 64% tokens).
- Not met: 1/4 of the single prompt's wall time (best 45%, warm), and 50% of its tokens on cold runs. A cold crew costs more dollars than one prompt ($0.26 against $0.19) because each worker pays its own cache creation.

## 17.15.1 - 2026-11-13

Two regressions reported on 17.15.0, both from the wave 31 and 32 slot, fixed at the cause.

- Empty rows between the mod and the prompt: `composeFixed` in `mod/slot.ts` padded the slot to the host's whole budget (half the screen less the rows below it) with blank rows under the HUD, from commit 0a2fba13 (wave 31), and made the slot the whole budget in wave 32. At 150x45 a three-row plan left 8 blank rows under the mod; in the inline renderer 29. The slot is now exactly the rows drawn: the band row, then the HUD rows, no pad and no lead (`pad` and `lead` stay 0). The host anchors the slot above the prompt, so a shorter slot is a band that sits lower, not a hole. Tests: `mod/gap-statusline.test.ts`; `wave30-hud.test.ts` and `wave32-hud.test.ts` no longer pin a budget-tall slot or a band that keeps one screen row.
- Status line shrunk to one row: the mod published `starved` in `.atlas/.run/hud-state.json` whenever the HUD wanted more rows than the slot gave it, and `atlas_statusline.py` then printed one row instead of its grid. The 17.15.0 HUD (SUBAGENTS table, fixed TODO columns) wants 13 to 15 rows with three to five agents, so that happened in ordinary runs. `starved` is now always `false` (`publishHudState`, `mod/register.ts`); a plan longer than the slot folds inside the HUD. `hudStarvedAtFullLine` is removed. `atlas_statusline.py` is unchanged and still honours the flag if an older mod writes it.
- Evidence: `docs/audits/2026-11-13_gap-statusline.md` (live captures before and after at 150x45 and 110x40, and the bisect).

## 17.15.0 - 2026-11-13

Terminal UI waves 30 to 41 for Claude Code, as main ef38fc50 ships them, grouped by surface. Each line names the wave that made the change; none was dropped.

### Band

- Truth 41 run total (critique of build 11e67a82, tests in `mod/truth41.test.ts`): a run that has closed has one total, set when it closed and never raised after. `● done 0:46` no longer counts on to 0:47 and 0:48 under a run card that says 0:46, and the band, the run card, the side panel's phase row, the board footer and axis, and the team axis all print the same figure.
- Truth 41 blocked: a run that ends with a failed worker (its dispatch row not closed) reads `▲ blocked · 1 failed` from the end of the run until a new run starts, never `○ idle`. A `working` word the band holds for a second after the work ends keeps its frame loop beating, so a working glyph is never drawn frozen (stoprun-110-2 f0096-f0097).
- Merge 40 working band: whenever the host's turn is on the band reads `working` with a turning spinner, even when no run is open (a slash command typed after a finished run shows `⠋ working`, no clock); it opens no run and extends none, so the finished run's total stays as it was.
- Truth 40 (critique of build 29d9dbb4, tests in `mod/truth40.test.ts`): the band shows `working` while the host is running a turn that belongs to the run. A turn a Stop refusal sends the host back into, or a turn a finished worker's notification wakes within a few seconds of the run closing, is the same run: the band keeps its spinner and the run clock picks up where it stopped (0:29, 0:30, ...) instead of reading `idle 0:29` under the host's own spinner. A slash command typed later is still not part of the run: it never restarts or extends the clock.
- Truth 40 clock: the run clock shown by the band, the side panel and the run card never steps back (it read 0:30 then 0:29 when the run closed), and a finished run's total is never below what was already shown.
- Truth 40 narrow band: the running count sits against its spinner at every width (`⠴2 ●1 ■1`, not `⠴ 2 ●1`), with every non-zero count and the clock kept.
- Truth 39 (critique of build 63934f09, tests in `mod/truth39.test.ts`): the band no longer reads `working` after a run ended unless a new prompt started one (a slash command such as `/atlas-cc` is a host turn, not a run; it showed `working 3:11` over a `0:39` run), and a closed run's clock reads its final total, never the total plus the time since (it counts on only inside a 3 s resume window).
- Truth 39 narrow band: below the full width the band drops the reason text (`· stop refused`), the word `todo` and the `△ gates` chip first, and always keeps the state glyph, the clock and every non-zero count: a blocked band reads `▲ blocked 0:48 ▌ todo 1/5 ■1 ▌ ●2 · ■1`, a working one lists running, done and failed (`⠧ 1 ●1 ■1`) instead of the running count alone.
- State 38 (one source for every count, time and state word): the band's worker count, the SUBAGENTS title and the HUD state counts all come from one tally, so a dead dispatch row or a dispatch nobody lists no longer makes them differ. A blocked run reads one string only, `stop refused` or `N failed`, with the run clock (`▲ blocked · stop refused 0:37`), the same on the band and the blocked transcript card. The band holds its last non-idle word for a second, so it never flashes idle between working and blocked. The run done card and the band flip on the same render, and the card prints the band's final clock once and never rewrites it. Worker finish cards print the exact TIME and CALLS cells of the SUBAGENTS row (`0:15 · 3 calls`, `-` only when the row says `-`). SUBAGENTS FN keeps its function count (the evidence was cut before the definitions), LAST shows the last tool action or the final result and never repeats FN, and at 110 columns LAST gets the width left (AGENT narrows to 14 first); the 236 band on the newest row is gone. The TODO HUD never hides a running row: finished rows, then queued rows, fold behind one summary row (`● 3 done  ◇ 2 queued`), the `└ explorer-xxxx queued` child rows are deleted, and queued rows carry an owner cell (`-` when none). Narrow bands drop the `△ gates` chip first. `motion.noteBandFrame` / `bandFrame` record the frame and clock the band last drew (test: `mod/state38.test.ts`).
- Wave 37 band (critique 36): the band reads the same in every run and width: always three segments (state | plan | workers). The plan segment is `todo n/m` (`todo -` with no plan) plus `■k` for failures, the workers segment is the running count, else who waits or finished, else `no agents`; at the narrowest widths the state word goes first (`⠸ 0:42 ▌ 1/4 ■1 ▌ ⠸ 1`), never a segment. Blocked text comes from one string table, `▲ blocked · needs you | stop refused | retrying | N dispatch(es) open`. A dispatch whose worker ended failed or killed counts as failed (`■1`), not as `1 dispatch open`. Idle is a 240 slab with 252 text (it was 236, the same as the plan segment beside it). Working -> blocked no longer passes through one idle frame. The wordmark pill is truly xterm 97 in 256 colours (it fell to grey 245), and 97 joins the palette test.
- Wave 36 band (critique 35): done is a 114 slab with a bold dark `● done 1:12` and idle a 236 slab with a 245 `○ idle · 1:12` (a failing gate no longer turns either amber; 179 is the separate `△ gates` chip only), the pill is a dark 97, `blocked` is debounced (host Stop event, or two consecutive host-idle renders; never while the host works), a failed TODO row is one `■` state counted `4/5 · ■1` (meter 114 plus one 203 cell per failure, lead-owned rows read `lead`, the `└ … queued` child dies with its worker) and SUBAGENTS is a full-width `AGENT STATE TIME CALLS (FN) LAST` table in every state; the strip tab `route` reads `status` (key `r`).
- Wave 35 band: the Claude Code band is three fill segments (state 141/114/203/245/179 | plan 237 | workers 235, `▌` seams, no PUA glyphs) that degrade to the dot-joined text in NO_COLOR/dumb/ASCII; one clock (`runElapsed`, data/runstate.ts, always on a working bar), one count (`planProgress`, hud.ts, the TODO title's own reading), a T row whose worker died is `■ failed` from the first frame, and a finished run's SUBAGENTS rule becomes an `AGENT TIME [CALLS]` table (`agentTable`, hud-surface.ts).
- Wave 34 state: the band no longer freezes on `working` after Stop (a queued dispatch with no live worker is not alive: a static `▲ blocked · 1 dispatch open`, or `● done` when none is open; the frame loop animates only for a live worker); blocked never reads `· fixing`; the SUBAGENTS rule counts agents only (static `■ 1 failed · 2 done` when none runs); dispatches fold into their plan rows (one TODO row per plan item, the title denominator equals the band's, an unmatched open dispatch is one dim `└` child line); the title column takes free cells; the done fade steps 231, 151, 114 once (motion feed now reads the render's run state). The host's `[-]` is drawn outside mod control and is left as is. `mod/wave34-state.test.ts`.
- Wave 33 band and HUD state: the host's `[-]` is the only handle (the mod's own is gone; the bar ends where the host's sits); the band says working with a braille spinner while any native agent or dispatch runs; a held dispatch row reads `▲ blocked · 1 dispatch open` (static) on the host turn-end frame, and the run flips to done on the Stop event rather than a later poll; one failure word `■ N failed` (203) in the band, HUD rows and SUBAGENTS rule; the clock stays at every width and `todo` is dropped only at narrow widths; an empty plan reads `○ idle` alone. `mod/wave33-state.test.ts`; older tests that pinned the removed handle, `killed`, and the `needs: close dispatch` reason were updated.
- Wave 31 band: at most four segments (state and clock, todo n/m, running count, one warning); one failure word `■ N killed` (203); `△ N gates to check` keeps the warn colour in every state; idle boxes dim to 240 rules and 245 text. The host draws `[-]` outside bodyColumns, so it is not moved.
- Band: the slot is one height from the first working frame to idle (`mod/slot.ts` `composeFixed`); the budget the host gives is spent as the band area plus both boxes, and any budget left over becomes empty rows ABOVE the band, so the band keeps its screen row while the host's own agent list below grows and shrinks (critique 28: rows 38, 25, 24, 28).
- Band: `▲ n blocked` no longer sits in a working band (the glyph means the band is blocked); `ctx N%` is printed once, not again after a run whose turn footer already says it.

### TODO HUD

- State 40 TODO summary row (critique 39, build 29d9dbb4): hidden rows are counted by state, each with its own glyph and colour (`● 2 done  ■ 1 failed  ◇ 1 queued`), so a failed row is never folded into "done". Failed rows are the last to be hidden, after done and queued ones.
- State 40 TODO lead items: an item owned by the lead (or by no worker) reads `running` while the lead's turn is on and the plan has started, and `waiting` if the turn stopped; it is never `queued` after work on it began.
- State 39 (TODO HUD and SUBAGENTS grid, critique on build 63934f09): one way to say "more rows than room". The `+N more` on the TODO and SUBAGENTS titles is gone in every state and width; the rows a box cannot draw are counted on one dim 240 summary row inside the box (`● 1 done  ◇ 2 queued`), and when running rows alone do not fit, that row counts them too (`⠧ 2 more running`). A task that just finished no longer outranks a running row for a slot.
- State 39 TODO grid: every TODO row has the same columns, glyph, title (fills, at most 40), state (8), owner (16) and a right-aligned time (5), so `running`, `queued` and `done` line up and a queued row shows `-` in the owner and time cells. At 110 columns the owner shrinks to 12, then the title, before a column drops. At idle the done `●` stays 114 and the failed `■` stays 203; only titles and words go 245.
- Wave 38 follow-up B (110-column HUD budget): at a 10-row slot the HUD showed `0/5 · +4 more` over one plan row while three plan rows ran, because fitRows folded the plan before the SUBAGENTS table (hud-surface.ts merged branch kept every agent row first). The plan now windows down only to its open rows (running, blocked, failed, waiting); before one would be hidden SUBAGENTS folds to its one title row, a closed two-row box (`agentTable` cap 0).
- Wave 37 HUD: the TODO title counts once (`1/5 · ■1`, no second `· N done`); no `└ explorer-xxxx queued` child row once the turn ended or the parent row is finished; at 110 columns every plan row shows and finished titles use the full width in 245; SUBAGENTS is one frozen table (AGENT 16, STATE 9, TIME 6 and CALLS 6 right-aligned, FN 4, LAST the rest) in every state and width with `-` for an unknown count, rows in dispatch order (stable across renders), and a 236 band on the newest running row. The HUD row flips to done on the same completion signal as the transcript card (the task-notification), and every braille spinner and the HUD circles turn on `sharedSpinFrame(now)`.
- Wave 32 HUD: the Atlas region holds one height and the band one screen row for the whole run (`mod/slot.ts` `composeFixed` pads under the block, never above the band). The SUBAGENTS area is the lower rule of the one TODO block in every state (`⠹ 3 running` with a 141 braille spinner, then `● 3 done · times · N fn`); the separate at-rest box is gone. The band bar ends in its own dim `[-]` in every state (`bar` flag, `mission-layout.ts`, set by `band.tsx` only; omp untouched); the label is always `todo n/m`; `gates 2/4` is 179 while working and 240 when done or idle. TODO rows are a 3-column grid (title without the `(agent)` suffix, agent in 15 cells, time right-aligned in 5, one right edge); done rows have a 240 title and no `done` word; `returned` is gone from the live slot (the row reads done and the band counts it on the same event). `mod/wave32-hud.test.ts`; older tests that pinned the removed box, the `△` head mark or the bare band row were updated (`wave30-hud`, `wave31-hud`, `band`, `band-golden`, `band-truth`, `band-honest`, `motion-demo`, `motion-c16`, `phase-sync`, `live-layout`, `critique18-b`, `consistency`).
- Wave 31 HUD: one fixed block. While agents run they ride their TODO row (name and clock right-aligned in 245) and the lower rule carries `SUBAGENTS n running`; no separate box, no `+N more` while the budget has room, no 234 spacer rows, no `r: route` key row (the band hotkeys are gone; the pane footer owns them). At rest SUBAGENTS is its own box headed `AGENT STATE TASK LAST RESULT` at every width (RESULT a count like `2 fn` or `-`, TASK takes the free width). A queued TODO row whose agent runs reads running.
- HUD TODO: the box is closed at every agent count and every budget that shows it (`fitRows` has no open-box tries); an empty block draws a closed box with one quiet row, never bare grey rows below it.

### SUBAGENTS

- Truth 41 small items: the idle TODO meter keeps its red cell for a failed row; SUBAGENTS FN counts a report that says `two functions` or lists `alpha_one()` defined at a file (alpha showed `-` in the live run); the SUBAGENTS column starts are the same working and at rest at one terminal width.
- Merge 40 HUD clock: the SUBAGENTS TIME column is drawn from the same clock the band reads on every render, so a running worker's TIME and the band's run clock move together (tests in `mod/merge40.test.ts`).
- State 40 SUBAGENTS: while any worker runs the table always shows its title with the tally and one row per running worker; finished workers fold first and the column header goes before any running row does. The TIME column is measured from the worker's start to now on each draw, from the band's clock (`HudOpts.clock`; the host passes the band clock).
- State 40 SUBAGENTS LAST: LAST is the worker's last tool action as verb and file name (`read alpha.py`, `edit beta.py`, `grep def`), never the dispatch title. Below 80 columns the TIME, CALLS and FN cells narrow so LAST keeps at least 14 cells, and the target is clipped, not the verb.
- State 39 SUBAGENTS cells: the FN count is taken from the whole report (every evidence row and the closing line), so a stopped run no longer shows `-` when another row stated the outcome; LAST is never blank (a done row shows its last tool action such as `read alpha.py`, a failed row `stopped`); at 110 columns AGENT gives up cells before LAST drops under 14; the 110 title keeps its tally (`⠧ 1 run · ■1 · ●1`) instead of a bare spinner; a folded SUBAGENTS block is one title row with its tally, not an empty two-row box.
- HUD SUBAGENTS: every running agent keeps its row at 110 columns; the plan folds first (column names, then finished rows, then plan rows onto the title as `+N more`, then the plan box), and `+N more` on the SUBAGENTS title only counts a row that is really hidden.

### Board

- State 40 board tab: the lead's lane follows the run (141 working, 114 done, 203 and `▲` while blocked, 203 and `■` when its own row failed) and every lane, a failed worker's included, carries its state glyph. The axis of a finished run ends on the run total (`0:29`, not the next 10 s) with a tick every 10 s inside it; a chart without a caption row leaves the longest bar room for its time.
- Wave 39 board (critique 38, build 63934f09): the board tab's chart now uses the pane. The lead's lane runs to the run total and prints that same figure (it read 0:23 and 0:36 over a 0:36 and 0:48 footer, the lead's own tool clock). The stray `│` ticks inside the lanes are gone: a dim `┊` gridline stands only at each 10 s axis tick, in empty cells (a bar wins). Each lane is the pane width less a 13-cell label column (mark, short agent name such as `alpha` for `alpha-explorer`, no time column), so the 110 lane is about 24 cells instead of 12, with the time under the bar beside the calls count and the axis labelling at least every other tick. A dispatch row follows its worker: it reads `■ failed` beside a failed worker, running or done with it, and queued only while no worker has started (the host names the row by member id, so the row is matched to the worker that started when it was written).
- Wave 38 board and side panel (critique 37, build 851e5b41): the board header meter now counts a plan row the lead closed over a killed worker as failed (one 203 cell) instead of done, so it matches the TODO meter cell for cell; the Gantt axis ends at the run's length rounded up to the next 10 s (0:31 gives 0:40) at every width with a tick every 10 s, bars are one row of `▇` with a 240 `│` tick every 10 s across each lane, and the lead's bar is 141 while the run works, 114 when it is done and 203 only if its own row failed (never the 179 warn colour); the footer keeps its words (`2 done  1 failed`) and drops `total`, then `worker calls`, before it drops any word; the recent list on the board also lists each worker's start and finish, so the pane has content from the first dispatch; the status view lists a `started` event for every worker from its first frame (stamped once at the start instant); side-panel agents list in the SUBAGENTS dispatch order; an empty channel tab still shows `○ no messages` and a senders block with each worker's last status line and time.
- Wave 36 panel (critique 35): the board shows one state per item at every width (a failed owner reads `■ failed`, lead-owned rows read `lead`), the 110 board drops the `(agent)` suffix before cutting titles and the axis ends one tick past the longest bar; the footer, run card and duration card read the band's run clock; the run card is the one done line (`▌ ◆ ATLAS ● done 5/5 · 3 workers 0:32`, `· N calls` on all finish cards or none); the status tab lists the last five recent events (`+0:19`), an empty channel is one dim line and the footer counts `N messages`.
- Board: the timeline is a chart. Solid `█` bars (end exact to an eighth of a cell) in the state colour, an axis with `┬` ticks and time labels in the 236 rule grey, a sparkline of each agent's tool calls under its bar, a running bar that grows with the clock and a pulsing leading edge, and a totals line (`● 2 done  ■ 1 killed · total 0:20 · 9 tool calls`) plus the last posts, so the pane has no blank half (`mod/board-model.ts`, `mod/panel-layout.ts`).
- Board: one run clock for every total (the band's), rows in start order, an axis past the longest bar with a tick every 5 s, `N calls` labels, no full-width rule under the killed row, `T2 killed · ghost-explorer` once per pane.

### Side panel

- Truth 41 side panel clock: the lanes read the same worker times as the SUBAGENTS rows (alpha 0:16 against 0:17 on one frame), and every event and channel row is stamped from one run start fixed when the run is first seen, so the channel tab and the events list agree (`+0:39 finished` against `+0:33 done`).
- Truth 41 phase row: the side panel's phase row is built from the band's own inputs and the same glyph function (it no longer copies the band's last note, which was a render behind: `⠴` against `⠦`, `⠸ working` under `● done`). Working, done, blocked and idle print the same glyph, word and clock on both for one frame.
- Truth 40 side panel: the phase row prints the band's last glyph, word and clock for up to two seconds after the band drew them, so the two spinners agree on the same render. A blocked phase strip marks the phase the run had reached, not an earlier header phase.
- Truth 39 side panel: the phase row prints the band's own glyph, word and clock while the band's note is fresh (`▲ blocked 0:36` when the band is blocked, `○ idle 0:39` when it rests), so the panel and the band never disagree on one frame; a finished plan at rest leaves the phase strip's lit `research` and shows the phases entered as done.
- Truth 39 channel tab: with a senders block shown, the empty-channel line is `0 messages` under it, not `○ no messages` above it. With no senders the one `○ no messages` line stays.
- Wave 38 follow-up A (side panel tick): the side panel's phase spinner (phase row and phase chain) and its phase clock read `motion.bandFrame()` (`paneSpinFrame`, `paneClockSecs`) when the band has drawn, so the panel shows exactly the braille glyph and the m:ss the band last drew; before the band ever drew they fall back to the shared clock and the panel's own seconds. The board's footer count chips turn the same frame.
- Wave 37 follow-up: the side panel's braille spinners (phase row, agent rows, board rows, count chips) read `motion.sharedSpinFrame(now)` like the band, so both show the same glyph on the same frame (test: `mod/wave37-spinner.test.ts`).
- Wave 37 side panel: the status view's events list every worker that finished (`+0:41 alpha-explorer done`) beside the failures, instead of `no events yet`, and each event keeps the time it was first drawn (the run clock moving on no longer counts it down: +0:20, +0:19, +0:18); the board header meter is coloured like the TODO meter (114 for done items, one 203 cell per failed item) and its dispatch count is the number of dispatch rows listed; the board draws a bar for every agent (a denser layout is chosen before a bar is dropped), its axis runs one tick past the band's run total, `(lead)` and `(agent-explorer)` title tails are gone, and the footer and the team total both say `worker calls` (the lead's own calls are not in them); the live board's footer sits right under its content instead of being held to the pane's bottom row.
- Wave 36 merge follow-ups: the strip's first tab reads `r: status` on every surface (key `r`, id `route` unchanged; the one-row strip now needs 37 cells, was 36); the SUBAGENTS CALLS column and the finish card's `· N calls` are pinned to the same live-worker count (mod/wave36-calls.test.ts); the blocked debounce is pinned through the band render (mod/register-blocked.test.ts).
- Wave 35 panel (critique 34): the route view is a dense status monitor (phase and clock, a 12-cell braille line per agent, a gates checklist counting what the band counts, the last five events on the run clock, one dim line per empty section); a run held by an open dispatch ends on a `▌ ▲ blocked` finish card with one finish line and the band's run time; the Stop toast needs files changed in the run; the board footer is one `● 2 ■ 1 · 0:31 · 8 calls` row counting failed workers, lists and counts open dispatches only, and drops the `(owner)` tail before cutting a title.
- Wave 34 panel (critique 33): the route tab is a timeline only (no plan copy) and greens a phase only once the run entered it; one braille spinner family on the Claude pane; team sparkline is braille with a `0:00`..run-length axis; channel tab lists senders; the board says `■ failed` (203) never `blocked`, groups `dispatches` apart and hangs no stems (calls are a caption); cards say `N calls` (`fn` only for reported functions); a clean run places an Atlas `run` finish card; one `run 0:52` footer per run. `mod/wave34-panel.test.ts`.
- Wave 32 merge follow-up: the route tab settles a handed-back agent's plan row to done like the merged HUD block (one rule, `returned` no longer shows on either live surface); the turn footer reads `turn 0:17` (it is the turn time, not the run total).
- Wave 32 panel and cards (critique 30): the route tab draws a phase timeline (`research › theory › test › ⠋ implement 0:57 › verify`) and one row per plan task with its start offset; the empty channel tab is a single left-aligned `○ no messages`; team sparklines share one window and the lead row carries the run total (the `scale` legend is gone); the board axis labels never collide and ticks stop at the last bar, the total and `o closes the board` share the last row, `closed · N of N items done` and the tick stubs are dropped; every working indicator in the panel and the start card is the band's braille (circles stay on per-task rows); the finish card reads `▌ ◆ ATLAS  ● done  alpha-explorer  0:12 · 2 fn` (accent brand, `<role> finished` is gone) and the turn footer is labelled `run 0:17`. `mod/wave32-panel.test.ts`; `round2/tools/live_capture.py:642` still reads the old card tail and needs the same change (out of scope here).
- Wave 31 follow-ups: the key hint `r: route  t: team  c: channel  g: gates  k: core  o: board  ctrl+x tab` is drawn once, dim 240, on the side panel's last spare row (cut to the pane, `KEY_HINT` in `mod/panel-layout.ts`); the pane now paints that fill row instead of a blank; `mod/pane/band-kind.ts` calls `bandKindOf` directly; the A3 live-truth filter matches the merged HUD rows; `mod/wave31-merge.test.ts`.
- Wave 31 motion: every running `◐◓◑◒` is accent 141; the done fade is 231 (200 ms), 151 held 600 ms, then 114, on HUD rows and the band done word.
- Team tab: every seat has glyph, role, state word, elapsed time (the lead too) and a 12-cell activity sparkline, then a `workers` line, a `total` line and the `recent` posts (`mod/pane/activity.ts`, `mod/panel-layout.ts`, `mod/pane/sidebar-model.ts`).
- Channel tab: each post shows its own time to the second and a dim relative age; a row the store gave no time keeps the clock of the first build that saw it instead of the row before it (`firstSeen` in `mod/data/channels.ts`); the generated `#lc-...` slug is no longer drawn.
- Side panel: task titles keep the width the owner column no longer takes, the phase word wears its state glyph (`◐ working`, `● done`, `○ idle`, `▲ blocked`), panel spinners are the accent on the band's frame, the divider is 236.
- Side panel: the `phase` row is the band's state (spinner + `working` 141, `● done` 114, `○ idle` 245, `▲ blocked` 203) read from the band, not re-derived (`pane/band-kind.ts`); the route tab is a compact summary instead of the HUD's TODO and agent lists; the 234 surface runs to the pane foot.
- Channel tab: times are the run clock (`+0:17`), the `0s` age column is gone, and the empty pane carries per-kind counts and the last post of each sender. Team tab: the sparkline column has a `scale` row.

### Cards

- Truth 40 cards: one blocked card per blocked spell (the tick and the beat could each place one, and a one-beat flicker off blocked started a second spell). A worker's finish card now waits for the SUBAGENTS row drawn after the worker ended, so its time and calls match that row (beta's card said 0:10, its row 0:13); with no table drawn it is placed at once.
- Truth 39 cards: a placed card is never removed, replaced or rewritten. The two-card stacking rule that hid the older finish cards is gone; a worker card's time and calls are fixed when it is placed (no more `0:12` then `0:13`); the run card is placed on the beat after the band reads done, never inside the render before it; and a blocked card (`▌ ◆ ATLAS  ▲ blocked · stop refused  0:36`, a 203 bar, the band's own reason and clock) is printed once when the band first reads blocked.
- Wave 37 panel (critique 36, build 9a2e6575): every worker finish card ends in the same calls column (`0:12 · 3 calls`, or `0:12 · -` when no count is known; no card hides its count because another has none); the run finish card opens on the band's run seconds and follows them, so card and band read the same figure on one frame; the lead's bare `done 5/5` chip (or `5/5`, `run complete`) draws no second line under the run card, and a chip drawn before the card landed is redrawn when the card is placed.
- Wave 33 panel, board and cards (critique 31): a failed worker is reported once, in one word. `■ failed` (203) replaces `killed` on the board, team tab, channel tab and cards; the board shows the failure on its plan row only (no closure footer, no end mark on the chart row, no repeat in totals or recent). The lead chip no longer says `all finished` over a failure: `▌ done · 1 failed` in 179, or `▌ ▲ blocked · 1 dispatch open` in 203 when the Stop hook refused (`transcript/leadheader.ts` `verdictOf`). Every card bar is 141 for the first second, then 245 (`cardBarTone`, `placed.ts` `barFade`). The channel slug (`#lc-xxxx@master`) and the `last by sender` block are gone. The route tab headers its plan with a `▰▱` meter and lists one row per item with its agent; team sparklines are always 12 cells and aligned; board axis ticks are evenly spaced. The panel divider was already 236 in code in every state (`PALETTE5.rule`); any lighter line comes from the host pane border, not the mod. `mod/wave33-panel.test.ts`; older tests that pinned `killed`, the closure footer, the per-state bar colour, `last by sender` and the golden fixture were updated.
- Finish cards: a small framed block (half-block frame in 236/240, the `▌ ◆ ATLAS  ● done  name  role finished` title line, one content line only when there is a result), coloured by its true state; a `done 4/5` lead chip is a progress note in the accent, and a bare count prints no row (`mod/transcript/cards.tsx`, `mod/transcript/leadheader.ts`).
- One word per failure: `■ killed` in error 203 on the board, route, team and channel tabs and the finish cards; `closed`, `worker killed` and `failed` are gone from those surfaces.
- Finish cards and toasts: one row, `min(56, cols - 4)` wide and never wrapped, `▌ ◆ ATLAS  ● done  beta-explorer  explorer finished  0:13`; the name is cut with `…` (`~` in ASCII) before anything else is dropped; the bar fades 141 -> 245 over one second; at most two stack, the newest replacing the oldest; the DONE card is struck on the same frame as the Stop error (`transcript/cards.tsx`, `transcript/placed.ts`).

### Fixes

- Wave 31 blocked: the `classic.Stop` hook now sleeps one frame (`STOP_SETTLE_MS`) after its state writes so the band flips blocked on the same frame as the Stop error; `mod/wave31-hud.test.ts` replays the host event order.
- Blocked: the `classic.Stop` hook writes the refusal into the gate groups in the same update as the host's Stop error, and a blocked band draws a static `▲` with no spinner (`blocked`, `retrying`, `fixing` are plain words).
- One word per failure: a killed worker reads `■ killed` in TODO, SUBAGENTS and the band count (the board, panel and cards say it too, see below).

## 17.14.0 - 2026-11-12

Round 3 terminal UI for Claude Code and omp, as main a7bc7b0d ships it. One line per surface; each is checked against the code (file:line in the READMEs and `docs/architecture/atlas-mod.md`).

- Band: four states, working, done, idle and blocked (`runStateOf`, `mod/mission-layout.ts`). The run clock starts at the person's prompt and ends on the host's own turn end with no grace (`mod/band-motion.ts` `stepRun`); a finished run shows its duration as `m:ss`, already final on the first done frame (`finalSecsOf`), for 30 s (`IDLE_AFTER_SECS`), then `idle`. The lead spinner is ten braille frames, one step per 100 ms frame (`FRAME_MS`). `todo N/M` stays at every width; a gate warning is a trailing `△` segment, never the lead, and dim on a done or idle band. The band is the first row of the slot above the HUD and stays one screen row at every width.
- HUD TODO: a closed box, `╭─ ◖ ◆ ATLAS ◗ ▸ TODO n/m ▰▰▰ ───╮` over `╰───╯`. Overflow reads `figure · +N more` in the title; finished rows fold to `n/m · k done`. A plan row whose worker was killed reads `closed · worker killed` in 203; a row whose owner returned is a neutral `◉` with the word `returned` in 245, never the green done disc.
- HUD SUBAGENTS: a table `AGENT STATE [MODEL from 120 columns] TASK LAST RESULT`; LAST is the elapsed clock, frozen when the agent ends. The title carries the braille spinner and counts, and hidden agent rows read `3 running · +2 more`.
- HUD fit and slot: the fit ladder drops the progress rail, the blank row, then both closing rules together, then folds finished TODO rows, then windows agent rows, then TODO rows, then the TODO box, and the SUBAGENTS column names last (`fitRows`, `mod/hud-surface.ts`). A box is closed on both blocks or flat (ribbons with no corners) on both, never a top rule without a bottom. From the first frame of a run the slot holds the HUD height the run will need (`hudHoldRows`, `slotHold`), so the band keeps its row.
- Side panel: six tabs, names only (`route team channel gates core board`) with a rule under the lit one. It renders the snapshot as is, with no hold. The phase is never `done` while a dispatch row is open or a worker runs (`currentPhase`, `mod/data/todos.ts`). A row keeps its agent name at every width. Empty panes say so in one dim centred line; the gates tab carries an `n/m` count per group.
- Board: one row per plan item with state, owner and detail, a footer that names the open dispatch row, and a Gantt timeline whose axis ends where the longest bar ends; a killed row reads `closed` in 203.
- Cards and lead header: a worker card is a rail card (`▌ ◆ ATLAS ◐ running name ...`) with its state word in a 7-cell column; a failed card keeps the error colour as it ages. The lead header line is lower case, `research 1/3 · state`, with no `▌` after the host's `●` (the classic `MessageDisplay` hook rewrites the batch; the stored message and the Stop gate keep the contract form).
- Palette and brand: accent 141, ok 114, warn 179, error 203, neutrals 236, 240, 245 and 252, panel fills 234 and 235, and 231 only as the first step of a fade. `mod/palette.test.ts` checks source literals and `mod/critique26.test.ts` checks the 256-colour indices every surface really emits (`mod/surface_indices.ts`). `◆ ATLAS` is on the band chip, the block ribbons, the panel title and the finish cards.
- Motion: one frame loop of 100 ms for the spinner, and one shared spinner frame per render even when two renders overlap (`withSpinFrame`). Braille turns on the band lead and agents count, the SUBAGENTS title and the panel agent rows; the four circle quarters stay on TODO, board and band worker rows because the capture scorer reads them (`SCORER_READS_CIRCLES`). A row that turns done holds its highlighted first state for 1 s (`DONE_HOLD_MS`), then three 200 ms beats, at most 10 redraws a second.
- Durations: an agent's run is `m:ss` (`h:mm:ss` from an hour) on the card, toast, HUD, board, panel and band (`elapsedClock`, `mod/atlas-ui.ts`); a plan row's own `ran` and `elapsed ... of` detail is `mm:ss` (`mod/hud.ts`, `mod/board-model.ts`).
- Host load rules: the host drops the whole mod if `$` is assigned, stored, returned or spread (rule 3), or if mod code imports a `.json` file or calls a dynamic `import()` (rule 4). `mod/host-load-rules.test.ts` and `hooks/test_atlas_contract.py` fail on both; the AssistantMessage supersede listener now arms inside the hook (09a0dd86).
- README: both READMEs match the shipped code (counts, doctor output, Stop block text, the surfaces above, the environment variables the mod and omp extension read). Screenshots are not yet replaced.

## 17.13.0 - 2026-11-12

- Round 2 waves 15 to 20 (fixes for critiques 14 to 19). Live, 3 runs per width on build 4b5b5a94: TODO 81.2% (150 cols) and 78.5% (110); band 94.5% and 92.2%; workers on any surface 94.0% and 91.4%; side panel route, team, gates and channel tabs 100%; events never shown per surface 14 of 111 (150) and 18 of 110 (110); critic 6.5 (critique 20). The 3x bar is met on 16 of 19 lines; not met: first-appearance lag (2 lines) and the design critic (target 8.2). Details in docs/audits/2026-11-11_atlas-round2.md.
- Critique 19 slice A (HUD TODO truth under retry): `hud-surface.ts` fitRows draws every plan row before the SUBAGENTS column names are kept (T1 no longer folds into `1/5 · 1 done` while a worker runs) and, while an agent runs, keeps the blank between TODO and SUBAGENTS before the names; a row is judged by its owner's latest instance (`board-model.ts` ownerOutcome: `beta-explorer #2` after a kill), so a pending row with a live retry reads `running` (owner `beta-explorer #2`), a completed row whose retry finished reads `retried · done` (not `done · worker killed`) and a pending row whose worker failed keeps the queued glyph with the word `worker failed`; the same rule feeds the HUD, the side panel route and the board.
- Critique 19 B1 (slice B): SUBAGENTS LAST is an outcome only: a tool failure or empty search (`No matching deferred tools found.`, `no match`) states none, a file dump counts `2 functions` (same words at 110 and 150), a dump without one, a long sentence or a clipped echo reads `finished`, never `returned`, `alpha.py read` or `report returned`, and a running agent loading tools reads `preparing` (`hud.ts` outcomeOf/lastOf/lastAction).
- Critique 19 B2 (slice B): the SUBAGENTS grid is fixed: MODEL width depends on the models only, TASK is 7 cells holding the plan id `Tn` and nothing else (a retry `beta-explorer #2` owns its first run's item), so LAST never runs into TASK (`hud-surface.ts`, `hud.ts` agentModel; `contracts/hud-golden.ts` regenerated).
- Critique 19 B3 (slice B): the HUD row `agent:<name>` and the panel row `worker:<name>` read one fade phase (the earlier change of the two when both show the same state) in `Motion.ctx` (`motion.ts` sharedPhase); no panel call site changes.
- Critique 19 B4 (slice B): a failure card has one verb and keeps its red glyph and word as it ages: `■ killed  ghost-explorer · 6s`, not `■ failed ... explorer killed` (`transcript/cards.tsx` failedTree).
- Critique 19 B5 (slice B): on 256 colours the TODO ramp drops bold on the frame its colour lands on rest, not one beat later (`motion.ts` ramp256/animateRow).
- Critique 19 C1 (board owners): the board pane draws an owner whole beside its row or on the sub-line directly under it (`    ghost-explorer  worker killed`), with the row's reason and age, never cut to `alpha-exp...` and never a detached list under all rows (`mod/board-model.ts` geometry/boardBody; `boardNotes` removed).
- Critique 19 C2 (one count): `atlas_todo.py counts` leads with `summary` in plain words (`5 items, 3 dispatch rows; all done`), so a lead never reads the 8-row total as an 8-item plan; `needed`/`complete` stay strict row counts for Stop.
- Critique 19 C3 (Stop wording): the `(r)` done-claim refusal names an open dispatch row as `1 open dispatch row` (and plan items as `open todo item(s)`), and the band's reason reads `1 dispatch row open` (`hooks/completion_gate_core.py` `_open_work_words`).
- Critique 19 C4 (route, gates, core): the route tab spells `done · worker killed` for a killed worker's done row (state cell, or its own line in the narrow pane); the gates Header contract figure is the reply tally (`7/8 replies`), not `0/1 green`; the core tab drops the `token count not kept` filler and the seat row says `planned on haiku, low effort` instead of repeating the heading's count.
- Critique 19 C5 (channel under failure): a killed or blocked worker and a refused Stop are channel rows (`failureNotes` in `mod/data/channels.ts`, built in `mod/pane/sidebar-model.ts`), not `no messages yet`. The omp widget has no channel tab and is unchanged.
- Band worker rows (critique 18 Band #3, critique 19 Band 1-3): while the HUD lists the agents the band draws compact rows `G name  state  detail  time` (the form the capture scorer's band_workers reads) in the rows the HUD leaves spare, a worker that just ended first (`done`, `failed` + `killed`), the live ones after, turning on snapshot.now when workers outnumber rows, never taking a row the HUD can reclaim; the band count turns the same spinner frame as the HUD row (`spinClock`, Claude Code and omp); a blocked band at 61 cells keeps `todo n/m` and the failed count by naming the open dispatch row by its T-id (`dispatch T2 open`).
- Wave 19 integration: the HUD keeps the SUBAGENTS column names while an agent runs (critique 18 C1) and still draws every plan row when none runs (B1); the board view in a pane with the bare one-row strip names the pane in its ribbon (`▸ SIDEPANEL ▸ BOARD`) so the capture scorer finds the pane without the tab keys; tests assert the marker on every view.
- Critique 18 slice A: one truth on the band, route, gates and core. A1 a refusal on open rows is read against the store now, so `1 todo open` never sits beside `todo 5/5` (a named dispatch row, `stop refused`, or `retry stop` once nothing is open); A2 the gates figure counts the green marks drawn (`◇` pending and `▲` are not green: `2/4 green`); A3 a middle dot between every band segment and no bare `■2` while a form with the words fits (ctx, then the open note, then the queued count, then the blocked count give way first); A4 a lead reply that waits on the person (`asksUser`) is the blocked phase on the band (`needs you`) and the route, on Claude Code and omp; A5 the core tab says `done items`, `3 explorers  too many  asked for 1 on haiku` and `3 workers finished, token count not kept`. Goldens updated.
- Critique 18 B1 (slice B): the HUD TODO block draws every plan row while ribbon, rows and agents fit (the blank and the SUBAGENTS column names go first); finished rows fold into `n/m · k done` only when that still does not fit (`hud-surface.ts` fitRows), so T1 no longer vanishes under `1/5 · 1 done` and the T1 to completed lag matches the panel's.
- Critique 18 B2/B3 (slice B): a completed row whose worker was killed reads `done · worker killed` in text (HUD plain form, board compact form; board full form and chip form say `worker killed` in the detail column); blocked has its own token `block` (orange, distinct from failed `bad` and the amber doubted done); a row the store holds `pending` stays `queued` under a failed owner and names it (`owner failed`) on the HUD, the board and the panel (`itemState`, the board fold).
- Critique 18 B5 (slice B): the board pane no longer wraps an owner onto its own line at 110; the blank pane space under the rows lists each owned or open row with its owner, reason and age (`T2 ghost-explorer  owner failed · open 05:00`, `boardNotes`).
- Critique 18 C1: the SUBAGENTS column-name row is part of the HUD's compact floor and outranks the blank between TODO and SUBAGENTS in `fitRows`, so it shows in every frame the block shows; MODEL keeps two blank cells before TASK and reads `-` when the dispatch named no model.
- Critique 18 C2: `outcomeOf` reads the live result shapes (a `Read x (note) -> ...` echo, numbered source lines, `full file is N lines`), drops the list number, and falls back to a clause or `<tool> returned` instead of a cut sentence; a finished agent's outcome that does not fit the narrow LAST column reads `12 found` or `returned`, never `reported` or `no matching...`.
- Critique 18 C3: a worker the lead stopped (TaskStop) reads `killed` on every card whichever source says it failed; one the lead stopped and then resumed (SendMessage after the TaskStop) reads `finished` on its own finish row instead of the stale `failed` (`mod/transcript/outcome.ts` `resumedAfterStop`).
- Critique 18 C4: the TODO owner column is calm in the motion (no 231 flash), and the last beat of a ramp drops the weight only: a lifted run reaches its rest colour one beat early (256 colours) and the 24-bit mix holds the previous beat's colour, so one frame never moves weight and colour together.
- Critique 18 C5: the side-pane tab strip is one row of the six whole words (the keys stay bound on the zero-width layer, the band footer names them) wherever they fit but the keyed form does not (36 to 52 cells, the 110-column pane); narrower still it wraps as before.
- Wave 18 integration: the live host loader refuses a `.json` import from a hooks module (`hooks module atlas@inline failed to load: ... is not named like code`), so `mod/restyle.tsx` reads the header pattern from `mod/contract-pattern.ts` (`HEADER_FIRST_LINE_PATTERN`), and `mod/contract-pattern.test.ts` keeps it equal to `contracts/operating-contract.json`.
- Critique 17 A1: a TODO or board row whose owner failed or was killed never renders plain green `done`: it reads `done` in the amber warn tone with `worker failed`, with no fade-to-done pop; one derivation (`todoState`, `toBoardRow`, `motionState`) feeds HUD, route and board, including the plan row beside an open dispatch row. T3 reading `failed` over a `pending` store row is deliberate: the lead's TaskStop killed its worker.
- Critique 17 A2: blocked has its own glyph `▣` in the bad tone (ASCII `#`); `■` stays failed (ASCII `x`). Goldens regenerated.
- Critique 17 A3: the board footer unfolds the open dispatch row and names it (`open: T2 read ghost.py · ghost-explorer`).
- Critique 17 A4: the blocked band names the open row by its plan title, keeps the reason stable across frames, never prints the dispatch prompt, separates the todo figure from a named open row with ` · `, and keeps `■ 1 failed` from 80 columns instead of clipping to `■1` with columns spare.
- Critique 17 A5: the route phase follows the chip and the band: `turn.start` (also fired for subagents and Stop-hook continuations) no longer drops the header phase, `prompt.submit` does; the route phase is the word alone (`phase implement`), no `n/5`.
- Critique 17 A6: plain words on the core and gates rows (`3 explorers ran, the plan said 1`, `Lead hands work to subagents`); the `dispatches N this session` count is the workers the dispatches ran, not 1.
- Critique 17 slice B: LAST is the outcome, not the tool echo (`outcomeOf` in `mod/hud.ts`: a STATUS word, `2 functions found` for a file dump, the result of an echo, else the first sentence; a killed agent reads `killed`; HUD, team tab and motion share `lastOf`); at 110 columns the SUBAGENTS name column is as wide as the names so LAST fits, a new agent row reveals only its name (MODEL and TASK stay whole), finished todo rows fold into `N done` on the ribbon before the blank or an open row goes, and `hudSlotCap` keeps the band a row while agents run; the SUBAGENTS block outlives a clean finish; the route tab drops the `(owner)` at narrow widths (no wrapped staircase) and every tab draws one keyed strip (`r: route ...`, wrapped), so the board pane stays findable.
- Critique 17 C1: the AssistantMessage header chip is answered synchronously: the header pattern is loaded from `contracts/operating-contract.json` at module load (not a copy, an import), `ATLAS_MOD` is primed at `turn.start`, and the hook returns the chip with no promise and no state read once both are known (`restyle.tsx`, `mod/restyle.test.tsx`).
- Critique 17 C2: a mod-placed finish card for a worker the lead stopped reads `killed` (TaskStop record, host row status), not `failed`, so it matches the host's own `explorer killed` row (`killedNames` in `transcript/outcome.ts`, `transcript/placed.ts`).
- Critique 17 C3: the host's `explorer killed` row carries the run time the HUD prints (`· 9s`) when the task-notification has no `duration_ms`; a finish card dims to the muted tone 20 s after its first draw or 5 s after a later card (`cardAged`, snapshot clock).
- Critique 17 C4: the motion weight falls on the last beat of the window (no bold-to-plain pop at rest; in 256 colours the last beat is the resting row), an agent row's MODEL and TASK are not tinted (`calmRun`), and the HUD and the side panel read one published frame clock (`Motion.commit`, `mod/motion.ts`, `mod/hud-surface.ts`).
- Wave 17 integration: the channel log's `blocked` note word reads the bad tone (`rowWordTone`) like the team-row worker word, not amber `warn` (`noteRow`, `mod/panel-rows.test.ts`).
- Critique 16 A1: the band's todo figure is the plan's own `n/m` (the count the TODO header, the route and the board give), never `5/6`: the open dispatch row Stop refused on is named by its title in the blocked reason (`blocked: dispatch read ghost.py open`, `blockReasons` takes the title; band.tsx and omp/mission-panel.ts fill `openDispatchTitle`).
- Critique 16 A2: blocked is one red `■` on every surface (`STATE_GLYPHS`/`STATE_TOKEN`, ASCII `#`); the amber `▲` is `warnMark` only (failing checks, off-plan team, evidence and verdict warnings on the core tab). The band keeps the words (`■ 1 blocked · ◐ 1 running · ■ 2 failed`) down to 60 columns and drops the bare blocked count below that; at 73 cells (the docked 110 band) it reads `2 running`, not `◒2` (A5 wording).
- Critique 16 A3: the route's phase row reads `blocked` instead of `done 5/5` while the last Stop refused (`phaseRow`, the rule `leadOf` already used).
- Critique 16 A4: the gates figure no longer flickers 4/4, 3/4, 2/4, 3/4, 2/4 in a clean run: the completion gate's `i` (Todos drained) and `s` (Team gate, red between the second in-process dispatch and its one-shot advisory) are conditions only Stop decides, so until a Stop refuses they read pending (`withPending` in `data/runstate.ts`, drawn `◇` and `pending` on the band checks row and the gates tab, counted as not failing). Routing drift and the tripwire's 4-of-4 stay real failures.
- Critique 16, slice B (render every state): a plan row the lead marked `blocked` reads `blocked` on the HUD, route, board and band count even when its owner was killed (`board-model.ts` `itemState` and the dispatch fold; the killed agent's own row stays `failed`); the TODO block draws every row that fits and counts the rest on its ribbon (`1/5 · 2 more todos not shown`) instead of spending a row on the fold; the final SUBAGENTS block keeps the done agents beside a failed one; one `lastOf` gives LAST on the HUD and the team tab (a finished row reads its dispatch row's evidence, a failed or live one its call, never `read...` or `report...` cut to a bare verb: `reported` when `report returned` does not fit); the channel people count leaves a killed member out. `[-]` stays host-drawn (`.claude-plugin/types/claude-code/index.d.ts` AbovePrompt :11227, :11241-11245, :11263-11269: the engine owns those 5 cells and offers no prop to disable it).
- Critique 16 C5 (motion): the 256-colour ramp falls instead of popping. Bold is held from the first beat and drops at rest (it used to arrive on the last beats: 231, 193, bold 193, bold 151, 151), a white lead-in and the resting tone held bold give four distinct beats, so the frame at 600 ms still differs from the final one (`mod/motion.ts` `ramp256`, `lift`); the demo no longer writes a ramp frame equal to the rest, and its TODO strip keeps the owner as the third column in every frame (`mod/motion-demo.ts`); new `mod/motion-c16.test.ts`.
- Critique 16 C3 (cards): one card style. The dispatch card in the transcript is the rail card the finish uses (`▌ ◆ ATLAS  ◐ running  name  what it does  tag`, one row), not the boxed `┌─ ... ─┐` card that sat beside it in 61 frames (`mod/transcript/cards.tsx` `workerCard`).
- Critique 16 C4 (cards): a worker first listed as failed (a killed worker drops out of the host list, so the build that shows it failed can be the first to list it) gets its failed card; stoprun-110-e4a8186a-3 was the one of six stop runs without it (`mod/transcript/placed.ts` `finishedWorkers`).
- Critique 16 C2 (toast): the host toast box over the transcript is sent only for a worker that waits for a reply and for a note addressed to the human. A failure, a refuted verdict, a verified verdict and a finished offload raise none; the failed card, the HUD, the band and the core tab say them (`mod/notify.ts`, `register.ts` `coreToasts`).
- Critique 16 C1 (raw header): the 43 raw `● ATLAS | ...` frames are the newest lead message in its first one or two 0.5 s frames (stoprun-150-e4a8186a-3 f0069-f0070, then the chip at f0071); the mod's hook is already await-free after the first message (`restyle.tsx` AssistantMessage), so what is left is the host's first paint before the hook answers. No mod change.
- The Board view in the 110-column pane keeps the tab keys on screen: `stripLayout` skips the bare one-row strip when the lit view is the board, so `r: route ... o: board` wraps onto two rows under `▸ BOARD` and the pane is identifiable (live 110 at e4a8186a scored board 0.0: the bare words left nothing that named a hotkey or the SIDEPANEL).
- Wave 16 integration: a `TaskStop` of an agent is marked failed in the shared stores (`discipline.ts` extends its one `tool.call` hook, writing `atlas/killed` and failing the `taskAgents` row), and `syncAgentsFromList` never flips a stopped worker to `finished` (a killed worker the host no longer lists read done after 15 s).
- Critique 15 A1-A4 (failure is terminal on every surface): a stopped (killed) worker no longer ends as a green `explorer finished` card. The task-notification row and the launch card read failure from the task status, the host row, the mod's end record, the snapshot squad row and the lead transcript's `<status>`, and remember a failed id after the host drops its row (`transcript/outcome.ts`); `liveWorkers` reads a worker the activity record failed as failed even when the squad row later says finished, and a failed worker later read done raises no done card or toast (`data/live.ts`, `transcript/placed.ts`, `notify.ts`). A finish card whose place the host refused is retried on the next builds instead of lost (A2), and the HUD and side-panel LAST for a shell call whose 40-char target cut the script path reads the script from the full command, else the interpreter, never `run -home-user-tech-t` (`hud.ts` `lastAction`).
- Fixed the 110-column chips and polish (critique 15, slice C): the `◆ ATLAS` and phase chips sit in non-shrinking boxes so a long sentence wraps beside them instead of cutting them to `◆ ATLA…`; a route task title wraps in the 37-column pane with its state word closing the last line (never a row of its own); the route and team empty states drop the unindented `(no state)` lead-in; a project-directory slug (`-home-user-tech-tools`) no longer leaks into an agent's LAST text. The host draws the band's `[-]` itself in its own 5 cells (`.claude-plugin/types/claude-code/index.d.ts` AbovePrompt.bodyColumns, :11263-11267), so its colour is not the mod's.
- Brought the `▸ SUBAGENTS` block back at 110 columns and cut the 11-15 s side-panel naming lag there: the HUD drew no Subagents block under 80 columns (tier `min`), and the docked pane leaves the transcript about 61 cells, so every 110 frame showed the TODO box and the band but no block (workers_any_surface 0.0); the block now shows at every width with the counts giving way to `N running` then nothing before a row overflows (`mod/hud-surface.ts`, `hud.ts`, `register.ts`); and the route tab listed agents under `agents N running` only in a pane of 30+ rows, which three running agents (the host's own list below the prompt takes a row each) pushed a 40-row terminal under until one finished, so the third agent was unnamed for 10-15 s; a pane of 26+ rows now lists them when they and the plan fit (`agentsFit` in `mod/panel-layout.ts`); new `mod/hud-narrow.test.ts`. The band `todo 0/5` beside `returned` rows is unchanged on purpose: `returned` is the attention state of a plan row whose store row is not completed, so the HUD ribbon, the pane and the band all count it open.
- Restored the side panel gates metric to 100 (66.7 at 95c4a588): a `verified` contract row waived by its passing gate (`not required for this run`) dropped the `N verified findings so far` figure the gates and core tabs carry against the plan, so the row now always shows the true count (the `evidence` row keeps the waiver wording); new `mod/host-load-rules.test.ts` fails when `$` is passed to anything but a top-level function of the same file, a mod import or a `claude-code` API function, the live-host load rule that drops the whole mod.
- Critique 15 slice B (one truth for phase, gates, blocked and the board): the phase every surface shows is the lead's header chip (`currentPhase`, omp `railPhase`), so the route no longer reads `research 1/5` or `done 5/5` under an IMPLEMENT chip (B1); a BLOCKED band counts Stop's open dispatch row in its figure, `todo 5/6 · 1 dispatch open`, never `5/5` beside `blocked: 1 todo open` (B2); the header gate counts chips drawn, not headerless narration blocks, so it stops falling to `0/1` under a transcript full of chips (B3, restyle `drawnHeaderTally`); an open dispatch row under a done plan row is unfolded into its own board row with its owner, the owner stands under its row where the column does not fit (110), and the panel ribbon itself reads `▸ BOARD  n items` so the capture scorer finds it (B5, L19); `0/5 · 1 returned` names returned rows beside the count on the HUD header and the panel, and the turn line says `1 worker` (B6).
- Fixed the whole mod failing to load in the live host at wave 15 (baf27d46): `register.ts` added a second unmatched `prompt.submit` hook beside discipline's, which the host refuses ("registered twice without a matcher"), so no band, HUD, cards or header chip drew; the first-prompt pane open now runs inside one hook with discipline's prompt work (`dockOnPrompt` then `disciplinePrompt`, `hookPrompt: false`), with `mod/register-hooks.test.ts` refusing a duplicate unmatched hook as the host does.
- Critique 14 A1 (110 layout): the side panel tab strip is one row at the 110-column pane (38 cells): the host draws `k: ` only for a Button that has a `hotkey`, so a pane too narrow for `k: label` draws the six words bare (`route team channel gates core board`, 35 cells) and keeps every key bound on the same hotkey Buttons in a zero-width clipped layer (`mod/pane/sidebar.tsx`, `stripLayout().bare` in `mod/panel-layout.ts`; omp prints the same row). Host registration of a clipped Button is unverified offline.
- Critique 14 A2 (110 layout): the engine docks an open made behind the person's prompt ("asked") from 110 columns, so the first `prompt.submit` of a session opens the docked pane at 110 to 143 fullscreen columns, once, with no focus, and never again after a close by hand (`register.ts` `shouldDockAsked`, `promptDockDone`, `paneClosedByPerson`).
- Critique 14 A3 (110 layout): the SUBAGENTS column-name row and one blank row under the agents stay in every frame where the slot can hold them with a one-row band title (`register.ts` `hudSlotCap`, `hudGapRows`; `mod/hud.ts` `hudFloorRows`); the floor used to leave the names out and the band butted against the last agent row.
- Critique 14 A4 (110 layout): route rows in a pane under 50 cells draw a title whole when it cannot sit beside its state word (the state follows on the row under it, long titles wrap on words), so no `T1 read alpha.py (alpha...` and no state jammed against a title (`mod/panel-layout.ts` `todoRows`). Same critique, core tab: core rows in a pane under 50 cells are never cut: a sentence that does not fit beside its label goes on the row under it, verdict titles and the dispatch team name wrap on words, and the zero-figure reading line and in-process route line take a short form (`withRoom`, `pickForm` in `mod/panel-layout.ts`).
- Header chip keeps the lead's whole sentence (critique 14 B2): the text beside the pills wraps instead of truncating (`marking T1 compl...` at 110); the two-pills-only cut moves from 60 to 40 columns (`restyle.tsx` `tailOf`).
- Finish card in 1 s (critique 14 B3): the rebuild tick that moves a worker's HUD row to done places the card itself with `$.ui.place` and a `Placed` render site (`transcript/placed.ts`), and the host's later task-notification row for that worker draws empty (one card per finish); the launch card also reads done from the mod's own end record when the host row lags (`outcome.ts`).
- No host toast for a routine start or finish (critique 14 B4): `notify.ts` toasts only failures, waits and notes; `+N` counts keep the whole name (`alpha-explorer +2`, not `alpha-expl... +1 more`).
- Final `done` header raw for one frame (critique 14 B1) is the host's first paint of the message before the hook answers (`header-chip.test.ts` pins the mod's side); the tofu is the chequered-flag emoji the contract teaches the model to write, not drawn by the mod.
- Band never reads `idle` under a running spinner: the AbovePrompt `isWorking` prop (true from Enter, before any hook fires; the first prompt waits on SessionStart hooks) now feeds the band's busy state (critique 14 C1).
- Band: `last run ... all ok` no longer sits beside a failing check while the lead is busy, and phase `done` becomes a `▲ <check> warning` while a check fails (critique 14 C1).
- Gates: the header contract counts as a pending check from the first frame, so `3/3` no longer becomes `x/4`; `Evidence captured` follows Stop's own (a) and is green for a run that changed no code (critique 14 C2).
- Core tab: an off-plan team is amber like the gates tab, `evidence`/`verified` follow their gates lines (`not required for this run`), and the section labels sit in the name column (critique 14 C3, C5).
- Motion: the ramp window is 800 ms (four beats), so the 600 ms frame still differs from the final frame; the 256-colour tail holds its last step bold (critique 14 C4).
- Polish: done agent rows read `report returned`, the team tab states its tally once, the TODO ribbon reads `5/5`, the route tab says `no tasks yet` once, the board title is `▸ BOARD`, and the gate labels `Team channel used`, `Team mode`, `Lead's own calls since last dispatch` replace the jargon (critique 14 C5).

## 17.12.0 - 2026-11-11

- Band checks row counts `n/m green` (`2/3 green`) like the panel and gates tab, replacing `2 of 3 green` (critiques 12 and 13: one count format); band goldens and tests updated.
- Regression fix (critique 13): the channel tab head keeps `this run` and also shows the real id dim (`this run · #lc-opl0e60i`), so the channel name is visible again (live 6b7f637d `channel_name_shown` false in all six runs).
- Regression fix (critique 13): an ended worker's card duration reads the same observed run the team tab prints (startedAt to stamped finish, one rounding), not the host `duration_ms` on another clock (15s tab against 16s card); the host figure stays the fallback while the mod has not seen the worker end.
- Regression fix (critique 13): a shell call in the SUBAGENTS LAST column and the panel reads `run atlas_todo.py`, never the raw command line and its temp path.
- Regression fix (critique 13): a struck (done) name in the panel grid strikes the name only, not the padding spaces after it.
- Critique 12 A1 (110 layout): the host places an unasked pane only from 144 columns, so a 110-column terminal gets the pane only on request (`register.ts` `DOCK_MIN_COLUMNS`). The dock check no longer ends at the first render: a terminal started narrow and widened to 144+ docks at the first render that fits, once.
- Critique 12 A2: the route tab prints no owner column on a row whose title already names its owner (`T1 read alpha.py (alpha-explorer)`), and the column gives way before such a title is cut, so `read ...` and the doubled owner are gone at 110 and 150.
- Critique 12 A3: one band form from 90 to 119 columns (`research · todo 0/5 · 1 dispatch open · ctx 7% · ◐ 1 running`, one ` · ` separator), so 110 (body 105) and a docked 150 (body 93) read alike; the last run joins the contract row by a fixed 92-cell rule, not by the body width.
- Fixed (critique 12 B1): the band drops `contract no done items yet` (a zero it cannot explain beside `todo 1/5`); the core tab's `evidence 0/5` and `verified 0/5` now say why (`5 done without evidence`, `0 verified findings so far`), so the verified count against the plan shows in every frame with a plan (B6).
- Fixed (critique 12 B2): one routing verdict. A dispatch route that ran off its plan fails the routing group (`withCoreTally`, mod/data/runstate.ts), so the band's `▲ routing`, the gates tab and the core row's `off plan` agree.
- Fixed (critique 12 B3): the panel reads `n/m` everywhere (`2/4 green`, `phase research 2/4`, `todo 3/7`), no `2 of 4 green`; design goldens updated to match.
- Fixed (critique 12 B4): `1 dispatch open` is not repeated beside `◐ 1 running` when the open dispatch row is the running worker.
- Fixed (critique 12 B5): `prompt.submit` marks the lead thinking (mod/discipline.ts), so the band never reads `idle` from the submit to the first model step.
- Fixed (critique 12, C1): a new assistant message is chipped from the cached header pattern with no host state read (`restyle.tsx` `noteHeaderPattern`); the raw `● ATLAS | ...` frame is the host painting before the async hook answers.
- Fixed (critique 12, C2): one routine toast is up at a time (4 s); toasts inside the gap fold into the next as `+N more`, failures, waits and notes never wait (`notify.ts`).
- Fixed (critique 12, C3): the last beat of a ramp is held bold, so the 600 ms window shows three steps that each differ from rest; no step reads as the body tone (`motion.ts`).
- Fixed (critique 12, C4/C5): the side-panel board opens with one `BOARD  5 items` row; a done agent row shows the evidence of its plan row; the team tab drops a `last` line that repeats `task`; a launch-code channel reads `this run`; the done gate gist reads `save proof that it works`.

## 17.11.0 - 2026-11-11

- Fixed (wave 13 follow-up): untracked the self-referencing `plugins/atlas/.claude-plugin/types` symlink that a wave 12 merge added, with a `.gitignore` rule (commit 8271cfc8).
- Fixed (wave 13 integration): the side panel board footer says `N items` when the nested ribbon is off and no dispatch row is folded (the count was said nowhere); `notify.ts` types its toast list as `(string | Toast)[]`; the host-run `board-key`, `register-core` and `restyle` tests follow the no-nested-BOARD-header and static-import rules.
- Fixed (critique 11, A5 integration): an Agent or Task tool_use draws its SUBAGENTS row at once, running, named as `agent.spawn` will name it (`routing.ts` keeps a provisional task agent keyed by `tool_use_id`); `agent.spawn` replaces it in one update, so there is never a second row or a gap, and a denied call removes it. Tests: `routing.test.ts`, `motion-surfaces.test.ts` (a new row's state word and glyph are whole on every reveal frame; only the name grows in).
- Fixed (critique 11, B3 integration): the gates tab `Header contract` line and the route tab gates row agree with the transcript (3 chips draw `3 of 3`, not the per-turn `1 of 1`); the route tab gates row marks a failing group with the same amber `warnMark` as the band and the checks row. Test: `register-core.test.ts`.
- Fixed (critique 11, slice A1/A2): the side panel's route tab reads a plan row's state from the same rows and owner map as the HUD (`ownPlan` in `mod/data/todos.ts`, `ownerStatesOf` in `mod/hud.ts`). The live store holds no owner on plan rows (the worker is only in the title), and the panel skipped the title-owner mapping the HUD applies, so it read `queued` beside the HUD's `running`/`returned` and beside its own `3 done` agents (`mod/pane/sidebar-live-truth.test.ts`).
- Changed (critique 11, slice A3): agent rows keep one order by task (T1 before T2, then agents without a task in start order) on the HUD, the route tab and the team tab, whatever their state; `sortAgents` no longer sorts by state, so a row never moves when a worker finishes. Goldens reordered.
- Fixed (critique 11, slice A4): the team tab names the lead once (the tally row reads `workers  0 running · 3 done`), and the core tab heading counts in-process dispatch groups apart from tmux teams (`dispatches 1 this session` beside `workers ran in-process (no tmux team)`).
- Fixed (critique 11, slice B1-B2): the band never reads `idle` (or a `warning`) while the lead runs its own tool: `busy` now includes the lead's `working`/`thinking` mood from the host's tool.call and turn.step hooks (`leadBusy`, data/runstate.ts), not only a running plan row; the band's `n open` is read from the snapshot the plan count reads (Stop's open-item rule over `snapshot.todos`), never the slower core model, and names open dispatch rows (`5/5 · 1 dispatch open`).
- Fixed (critique 11, slice B3-B4): the core row drops `contract n/m evidence` when done items exist and none carry evidence; one amber `▲` (`warnMark`, atlas-ui) marks a warning on the band, the checks row and the gates tab; the gates ribbon reads `n/m` at every width; the last run rides the core row so a 110 and a 150 band draw the same rows (`mod/band-truth.test.ts`).
- Fixed (wave 12 integration): a Board row whose agent ended while the store row stays open reads `returned` with the hollow `◃` mark in the accent tone (markOf/markToken), never the amber `▲`; `planned ... team (low effort), ran ...` replaces the `audit/low` scope token on the band and core tab.
- Fixed (critique 10, slice A1): the HUD and the side panel draw one tick for the same TODO and agent row. `register.ts` hands both surfaces the motion driver's frame clock (`Motion.stamp`/`ctx()`) instead of two separate `$.clock.now()` reads, so the pop frame and fade colour never differ by a render; the HUD spinner for an unowned item turns the item id's phase, as the panel does (`mod/phase-sync.test.ts`).
- Changed (critique 10, slice A2): `returned` has its own mark, `◃` (`<` in ASCII) in the accent tone, never the amber `▲`; `rowWordTone` is the one tone of a state word on the HUD and the panel.
- Fixed (critique 10, slice A3): the 256-colour fade steps one palette colour per 100 ms beat (no repeated frame in the ramp; the window is 500 ms, was 900 ms with 4 to 5 identical frames per step), and the HUD state word fades with its glyph.
- Band and gates speak one truth (critique 10, slice B): a failing check without a Stop refusal reads `warning` on the band footer, the gates tab and its goldens (`blocked: <reason>` stays for a refusal); the band never reads `idle` while a plan row runs (`busy` on the mission model, `planBusy` in `mod/data/runstate.ts`, both hosts); the band drops `offload` and shows a route only when it ran differently, as `planned audit/low, ran 3 explorers` (`plannedText`, shared with the core tab); the band and core tab drop the reply-header tally and count evidence over the plan (`3/5`), the band counts read `n/m` at every width (`mod/slice-b10.test.ts`).
- Fixed (critique 10, slice C): team tab rows follow the plan like the HUD (`workersByTask` over hud-surface `sortAgents`, state order then T row) and the team LAST is the HUD's short call (`read gamma.py`, hud.ts `lastAction`) instead of the raw result text; the route labels and the channel head sit one cell in like every other tab; `channel` is never shortened to `chan` (the narrow strip is words at gap 1, then wraps); an empty channel says `no messages yet` in plain words; Board titles keep their cells when every row reads done (the state column is as wide as the longest word on the board, `done` 4 not 7); the narrow gates header keeps its count as `1/2`; the core tab reads `audit team (low effort)`, `off plan`, `ran sonnet-5-5, medium effort` (no `audit/low`, `differs`, `haiku/low`) and wraps a long `reading` sentence on its words (`mod/panel-c10.test.ts`).
- Fixed (critique 11, C1): the done ramp holds each of its three beats for `MOTION_STEP_MS` (200 ms), so the whole ramp spans 600 ms (was 200 ms against a 0.5 s capture period); the deterministic demo samples one frame per held step with no duplicate adjacent frame.
- Fixed (critique 11, C2): the `● done ... +N more` toast is the mod's (`notify.ts` `$.ui.toast`; the host draws only its 44 cell box and wraps text past 40 cells). `+N more` counts only the other toasts of the first one's kind (3 agents finished: `+2`, never `+8`), the row is at most `TOAST_MAX` (40) cells, the fact drops before the name is clipped, and the count is never cut.
- Verified (critique 11, C3): every first line the live runs drew as raw `● ATLAS | ...` is a chip on the mod's first call (`header-chip.test.ts`); the raw frame is the host drawing a new message before the async `ui.render` hook answers, with no earlier site for the mod.
- Fixed (critique 11, C4): the HUD's first rule runs to the last cell so the host's `[-]` ends it; the TODO detail column drops an owner the title already names; the blank between TODO and SUBAGENTS outlives the column-name row when rows are short; done task titles are struck through in the side panel as in the HUD.
- Fixed (critique 11, C5): the Board inside the side panel has no nested `BOARD` ribbon and says `N items` once (ribbon, or the footer when there is none); the compact state word keeps two blank cells before it and before the owner; the channel tab's head and empty state sit in the name column like every list row.
- Fixed (critique 11, A5 request): a new row's reveal never hides its marks or state word (`ru`, `runni`); only the name and detail grow in. The header tally also counts every assistant text the transcript drew (`drawnHeaderTally`), not one answer per turn.

## 17.10.0 - 2026-11-11

- Fixed (wave 11 integration): the band shows Stop's open count beside the plan (`todo 5/5 · 1 open`) when store rows the plan does not carry are open, so a full plan never reads as all done while Stop would refuse (`openWork` on the mission model, from the core row's contract.open).
- Fixed: one open-work truth (critique 9, slice A). A dispatch row closes when its agent ends even when the launch recorded no agent_id and the member is named `<slice>-<role>` (`gamma-explorer`): the unmapped-stop fallback now matches a `-<type>` suffix, so Stop no longer counts "1 open todo item(s)" over a Board that read done (`hooks/test_worker_report_gate.py`). The Board fold never hides an open dispatch row: the footer reads `5 items · 1 dispatch open` and the plan row it folds into re-opens (`mod/open-work.test.ts`). `atlas_todo.open_items` is the one rule Stop, the `Todos drained`/`Evidence captured` gates rows, `counts()["open"]` (now in the helper summary) and `coreModel().contract.open` share (`hooks/test_atlas_gates.py` on `contracts/open-work-store.json`).
- TODO state (critique 9, slice B): one `todoState` (mod/data/todos.ts) now derives every plan row's state for the HUD TODO block and the side panel route tab; a row whose owner agent returned while the store row is open reads `returned` (attention tone), never `queued`; HUD SUBAGENTS rows sort by their T row inside a state.
- Fixed (critique 9 C1-C3): the band reads the Stop refusal on the poll that sees it (register.ts stats `stop-verdict.json` once per poll and skips the 5 s gate-run gap when it moves; it was 3.5 s late); one reason vocabulary, `blocked: 1 todo open` / `<gate> warning`, never `stop: r` (the verdict record carries a plain `why`; atlas_gates.py and runstate.ts never pass a bare letter); the 100-119 column band keeps figures instead of the `░` gauge track and the contract row outlasts the last-run row when rows are tight.

## 17.9.0 - 2026-11-11

- Fixed (critique 8 A1/A2): the band reads `BLOCKED` only when the lead declared it or the completion gate's last Stop verdict for the session refused the stop (`BLOCKED · stop: team gate`); a failing tripwire or other check with Stop allowed is `▲ <gate> warning` / `▲ <n> gates warning`. `completion_gate_core.py` records each Stop verdict in `.atlas/.run/stop-verdict.json` (per session), `atlas_gates.py` serves it as the completion group's `stop-verdict` line, and the team tab lead row reads the same verdict.
- Fixed (critique 8 A3): the core row's `header n of m` is the one header evaluation; the gates tab `Header contract` line takes its pass or fail from it (`withHeaderTally`).
- Fixed (critique 8 A4): with a plan the band drops `phase n/m` (the plan count is the progress figure), so `phase 1/5 · todo 4/5` cannot appear; without a plan the phase position stays.
- Fixed (critique 8 B1): `atlas_todo.py counts` adds `plan`, `dispatches` and `summary` (`needed 5 plan items, 3 dispatches`) beside the unchanged strict `needed`/`remaining`/`complete`; the Board tab footer names the folded dispatches (`5 items · 3 dispatches folded`) (`board-model.ts` `boardFolded`).
- Fixed (critique 8 B2): the Board's owner column drops before a title is cut; it stays only when every title fits beside it, or when the cut titles would share one head (`board-model.ts` `boardBody`).
- Fixed (critique 8 B3): a queued row whose owner agent runs reads `running` on the Board, the TODO block and omp; `ownTodos` names the worker a plan title carries (`board-model.ts` `itemState`/`titleOwner`, `data/todos.ts`).
- Fixed (critique 8 B4): the `▸` cursor is never drawn on a queued TODO row (`hud-surface.ts`).
- Fixed (critique 8, slice C): a finished agent's run time on the team tab and in the done toast is its own start to finish (`endedAt` in data/live.ts), not the time since it started; pane workers stamp their finish once. LAST shows the agent's last real tool and target and skips its report-posting step (`atlas_todo.py note|complete`); the 256-colour fade needs visibly different steps (first step apart from the body tone, neighbours 20 dE and either 30 dE or 12 L*); orchestration golden regenerated.

## 17.8.0 - 2026-11-11

- Fixed: one blocker evaluation (critique 7 A1/A2): the gates tab `Team gate` row now calls the Stop gate's own `_team_gate` (red exactly when Stop blocks on (s)), and the band reason is one string at every width, `<gate> failing` or `<n> gates failing`, never `tripwire` / `2 failing` / `2 checks failing`.
- Fixed: the Board equals the plan (critique 7 A3): a dispatch row whose owner owns a plan row folds into it (5 plan items with 3 owned dispatches draw 5 rows, the worker's state folded in); under 60 cells the owner column goes before a title is cut below 16 cells.
- Fixed (critique 7 B1): `contract n of m headers` counts every assistant reply that opens with the ATLAS header (the replies the transcript draws a chip for), read from the lead transcript at each answer; it counted only each turn's final answer, so `1 of 1 headers` sat under 3 chips (`register.ts` `headerTallyOf`).
- Fixed (critique 7 B2): `n of m done with evidence` counts the plan items the band `todo` count uses (`planBasis`), not the shared board with its dispatch rows (`3 of 8` beside `todo 5/5`) (`data/core.ts`, `register.ts` `buildCore`).
- Fixed (critique 7 B3): a card or notification row never prints the agent's `STATUS: DONE` shout; the border state word says it, a non-done word (`BLOCKED`) stays as lowercase text (`transcript/cards.tsx` `stripStatus`).
- Fixed (critique 7 B4): LAST reads a doubled verb once (`read Read gamma.py` -> `read gamma.py`), takes the model column's slack before it is cut, and cuts before an open bracket or a dangling `to`/`the` (`data/lasttext.ts`, `hud-surface.ts` `agentCols`).
- Fixed (critique 7 B5): the SUBAGENTS column header (`AGENT STATE MODEL TASK LAST`) stays with the agents at every width from 80 columns, past the blank rows; only a budget with no room for it and one agent drops it. `hudCompactRows` counts it (`hud-surface.ts` `stack`, `fitStack`).
- Checked (critique 7 B6): the mod chips every live raw header line from the first render it is asked for (`header-chip.test.ts`, shipped contract pattern), so the 3-5 raw frames are not a mod delay; [unverified] they are the host drawing a still-streaming message without calling the AssistantMessage hook.
- Fixed: the Stop-time team gate (s) skips read-only roles (explorer, db-prober) exactly as the dispatch-time team deny does under D11: three in-process explorers no longer block Stop; `READ_ONLY_ROLES` in `completion_gate_core` mirrors `dispatch_tripwire_core` (a test asserts the sets match) and `_is_working_role` is unchanged for the delegation mandate.
- Fixed: a dispatch row now closes when its agent ends even on the retry stop: `worker_report_gate_core.main` returned on `stop_hook_active` before it settled the member, so an explorer whose first report was blocked left its row pending and Stop counted "3 open todo item(s)" (live runs, S1); the retry stop completes the row on a valid report, else marks it blocked (`hooks/test_worker_report_gate.py`).
- Fixed: the Board never draws an open store row as done: `settleDispatch` reads an open dispatch row whose agent has ended as `ended` (attention tone, `ended` in the state column and chip, detail `agent ended, row still open`), not `completed`; `done` and the green glyph are the store's word only (`mod/board.test.ts`).
- Fixed: the Board keeps a state column from 30 cells up (the 38-cell side pane included) and an owner column wherever the label keeps 15 cells; a plan row that names its dispatched worker in the title (`T1 read alpha.py (alpha-explorer)`) shows it in the owner column; `labelCut` cuts every label at the end, never the front.
- Fixed: doctor `enforcement-rates` counts only native Grep/Glob calls from projects where the deny can fire (docs/ dir, lean-ctx binary on PATH, lean-ctx MCP server configured, `ATLAS_TRIPWIRE_HARD` not off), so a project that only ever gets the nudge no longer reads "gates are INERT" (`scripts/test_atlas_doctor.py`).
- Gates (critique 6, B1): `atlas_gates.py` lists the team gate (`s`) beside the other Stop gates; a failing check is named by its failing line on the band (`BLOCKED - team gate failing`), the gates tab and the tally (`gateTally().names`); the band checks row, the gates tab and the core tab share one `n of m` unit (`2 of 3 green`, `3 of 4 headers`); the gates tab no longer repeats a failing check's name under its group nor shows a check's detail beside another's label.
- No false calm (B2): `last run ... all ok` never sits under a declared BLOCKED band, the team tab's lead reads `blocked` (with the band's reason) instead of `done` while a gate fails, and the core tab's `reading` line says `N workers returned, no token figures kept` instead of `returned nothing yet` once workers have returned.
- One identity (B3): the spawn reducer records the description's `name: ` prefix as the worker's name when the Agent call gave none, and the HUD name rule drops a `type-first-three-words` guess for it.
- Last text (B4): the HUD LAST column and the team tab `last` lines strip list markers, backticks and absolute paths (file name kept) and end on a whole word (`mod/data/lasttext.ts`); the HUD drops LAST, then MODEL, before a TASK is cut (the 18-cell TASK cap is gone).
- Fixed (critique 6, slice C): the TODO block is one layout at every width: the ribbon holds the only count (the `progress` row is gone), every row keeps its state column down to 13 cells, and nothing opens with a blank row (`mod/hud-surface.ts`; design goldens `todo_120`, `todo_120_rich`, `todo_40` updated).
- Fixed: the done pop no longer draws `·`, the host's own separator: it is a light-shade `░` (ASCII `+`) then the state's disc (`POP_UNICODE`, `POP_ASCII`).
- Fixed: the band footer is two rows when both show: the `checks` row, then the key buttons and `ctrl+x tab` hint on their own row (`footerLines`; `planRows` takes a footer row count and keeps the key row longest).
- Fixed: the side-panel tab strip never shortens a word to two letters (`rt tm ch`); where the words do not fit one row they wrap onto a second row (`stripLayout`).
- Fixed: the channel and core tabs fill a tall pane and stop at its last row: the channel log is sized to the pane, the core sections list more rows on a tall pane and fewer when the default overflows (`mod/panel-fill.test.ts`, 30 and 40 rows).
- Fixed: the Board pane and the transcript worker cards fill with `surfaceHex` and draw tones with `runHex(.., mode)`, so a 256-colour terminal gets index 234, never the navy 17.
- Fixed: `bun mod/motion-demo.ts --out <dir>` follows the terminal's colour depth (`TERM=*256color` without `COLORTERM` records 256-colour frames); `--color` still wins.
- Motion (critique 7, C1/C2): the done-transition glyph is a dotted ring then a half-filled ring (`◌`, `◍`; ASCII `@`), drawn nowhere else in Atlas or the host and no longer the gauge track `░`; `mod/glyph-unique.test.ts` asserts it against every state glyph, spinner frame, bar track and fill, theme glyph and role eye. The 256-colour fade is 2 or 3 steps at least 12 CIE76 apart (`MIN_STEP_DE`; 193, 157, 151 for a done row), not the near-identical 194, 193, 187; a tone with no such steps keeps its resting colour and only the glyph pops.
- One spinner clock (C3): `spinClock(snapshot.now, tick)` is the shared clock, and the HUD, the side panel and the pane board all turn `spinFrameOf(spinClock, squad name)`; the HUD agent row used the display name (a different phase) and ignored the tick (so it froze between polls), which showed `◐` in the panel and `◑` in the HUD.
- One TODO header count (C4): `N of M done` at every width (it read `N/M` below 100 columns).
- Side panel tabs (C5/C6): the team, channel and core tabs carry the panel surface down to the foot row (`fillRows`), the core tab says `planned audit/low, ran 3 explorers` and `differs` instead of `audit/low drift` / `3x explorer drift`, `teams` no longer says `the plan and what ran`, the route progress bar fills in the ok tone over a muted track, and the team footer `lead 0 running · 3 done` starts in the name column. The motion demo's agent row keeps its LAST column through done.

## 17.7.0 - 2026-11-11

- Fixed: 256-colour painting no longer burns the host CPU: `fitHex`, `surfaceHex` and `stable256` memoise on their arguments and the stable palette is built once as {hex, rgb} records plus a hex Set, so a frame costs map lookups instead of thousands of hex builds; results are byte-identical (`mod/paint-cost.test.ts`: 4000-paint workload 6038 ms -> 27 ms).
- Fixed: the 500 ms rebuild tick no longer waits on a gate run: `gatesPoll` starts `runGates` without awaiting it (the `gatesBusy` guard and the 30 s backstop stay), so live HUD and todo rows update at the poll rate again; `GATES_MIN_MS` is 5 s so a live run does not spawn python every 2 s (`mod/register-gates-nowait.test.ts`).
- Fixed: every painter (HUD `segmentOf`, band, side pane, omp panel, HUD, mission band and todo board) draws `runHex`/`surfaceHex`/`paintAnsi` tones, so a 256-colour terminal gets the stable palette steps and the `48;5;234` panel fill instead of the host's navy `48;5;17`; HUD and Board spinners take `spinFrameOf(now, id)`, so one agent shows one frame on both (`mod/paint-256.test.ts`, `omp/paint-256.test.ts`).
- Fixed: the side panel counts gates with `gateTally` (the band's definition): a gate group with no data is neither green nor a gate, on the ribbon, the route gates row and the gates tab; the team and route tabs name an agent with `displayName` (the lead reads `lead`) and keep the whole name; the route tab's `agents` row lists agents under it from 30 rows; spinners turn `spinFrameOf(now, agent name)` (`PanelModel.now`, set by `panelModelOf`). Tests: `mod/panel-side.test.ts`.
- Added: a pane of 30 rows or more fills its spare rows with detail already in the snapshot: per-agent task, model and last step on the team tab, each gate's checks on the gates tab, the newest messages read whole on the channel tab. No blank padding. Goldens regenerated: `tabGolden` route, team, channel, gates (`contracts/panel-golden.ts`), `teamLiveGolden`, `mod/pane/sidebar.golden-fixture.ts`.
- Fixed: motion in 256 colours is a staircase of at least 3 distinct xterm palette steps (monotone in lightness toward the resting tone, the same index on Atlas's and the host's downsampler); a tone with no room for it (Mocha body text) keeps its colour and only the glyph pops (`easeSteps256`, `stable256`, `hostTo256` in `mod/atlas-ui.ts`, `mod/motion.ts`).
- Fixed: the done pop is a quiet dot then the disc; it no longer starts at the open diamond, which is the queued glyph (`POP_UNICODE`, `POP_ASCII`).
- Fixed: `mod/motion-demo.ts` draws through `hudLines` and paints with the shared `paintAnsi`, so a demo frame is the live HUD row (done titles struck, SGR 9, as the live frames are); `--color 256` records the 256-colour frames.
- Added: `spinFrameOf(now, id)`, one clock and the agent id decide the spinner frame, so one agent shows one frame on every surface (surfaces adopt it for their `tick`).
- Fixed: in 256 colours the panel fill is the neutral grey of the host's tone family (`48;5;234`), not the navy `48;5;17` the host made of `#181825`; chip and capsule inks are chosen on the fill as drawn (`surfaceHex`, `inkFor(..., mode)`, `emittedPairs(theme, '256')`).
- HUD and cards: one `displayName` (the lead reads `lead`) for HUD rows and both card formats; Subagents rows never cut a name or state word (columns drop last text, task, model first); TASK column filled from the dispatch description; a finished wave lingers as one so the header count matches its rows; TODO block has no blank rows and one layout (ribbon, progress at 100+ columns, rows); boxed cards drop the model tag before cutting the name.
- Fixed: one run-state model (`mod/data/runstate.ts` `gateTally`, `mission-layout` `runStateOf`): the band checks row, its blocked state and the gates count read the same groups, the header contract included.
- Fixed: a blocked band reads `▲ BLOCKED · <reason>` (upper case, as the header chip) with its glyph at 40, 60, 80 and 120 cells; the reason is `needs you` or the failing check.
- Fixed: `last run N workers` counts every dispatch that ran, and dispatch rows close from the agent's own completion event (`endedOf(squad, orch)`), not only from the squad.
- Not fixed: a hook error is not in the snapshot data, so the band cannot react to one; it reacts to the failed check once the gates refresh.
- Fixed: the band says `phase` wherever it fits and `ph` only when it does not (60 cells now reads `phase 2/4`).
- Fixed: the side panel tab strip never blanks a label; words go right to left to a two-letter word per key (`k: co`), then wrap (`mod/panel-layout.ts`, `mod/panel-finish.test.ts`).
- Fixed: no middle ellipsis on gate, team, task or board names; rows drop the model, task tag and failing count before a name is end-cut, and a name with room is never cut.
- Fixed: one `N of M <word>` unit on the route tab and Board (the phase row and gates row no longer read `2/4`, `2/3`).
- Fixed: the route tab lists agents first and heads the task rows with `todo n of m`; loose agents carry an `agents` label.
- Changed: the core tab reads in plain words (`reading`, `teams`), headings sit one cell in under the strip, and an empty ledger says `no verdicts yet` once.
- Changed: team, gates and channel tabs put a blank row between items on a pane of 48 rows or more; contracts/panel-golden.ts, board-golden.ts and the sidebar fixture were rewritten for the new design.
- Changed: the Board gains an owner column at 60 to 99 cells and keeps the distinguishing tail of labels that share a long head (`...alpha.py`).
- Tests: seed-1105 second-pass mutation kills for the TS mods (`mod/band`, `board-model`, `hud`, `hud-surface`, `panel-layout`, `omp/mission-panel` `*.mut.test.ts`); four more survivors argued equivalent in the test headers.
- Fixed: `types/index.d.ts` shared snapshot block now carries the optional `seq` field on `AtlasSnapshot`, so it is identical to `mod/contract.ts` again (`ModTypesContractSync`).
- Tests: `test_completion_gate.py` is hermetic for the one-shot (o) phased-todo and (s) team-gate blocks (`GateOrchestrationTest` and `InProcessMainTest` use a per-test marker dir with both off) and the (n) continuation test resets the Stop-burst breaker per subtest, so the suite no longer depends on test order, xdist, tmux on PATH or machine load.
- Fixed: the dispatch hook's auto-name for an unnamed `atlas:*` dispatch now uses the description's own `label:` prefix when it is one valid token (letters, digits, `-`, `_`, <= 24 chars) that does not echo the role (`alpha-explorer: read alpha.py` -> `alpha-explorer`); otherwise the role-plus-words rule is unchanged (`_name_base`, `hooks/dispatch_tripwire_core.py`).
- Fixed: the HUD plan is no longer folded to "N more todos not shown" while the idle band leaves allotted rows undrawn (`bandSpareRows` now returns undrawn rows as well as blanks, so `reclaimBlanks` hands them to the TODO block).
- Fixed: when the plan folds, a row that completed within `LINGER_MS` ranks with running rows and done rows sort newest first (`windowRows` takes `now`; `TodoRow.doneAt` comes from the item's `completed_at`), so a task that just finished is no longer hidden behind queued rows.
- Live data path (`mod/register.ts`, `mod/notify.ts`): rebuild is serialized (one in flight, queued requests share one follow-up) and every snapshot carries a monotonic `seq` that notify and the snapshot write ignore when older, so a finish toast fires once; data-file changes are polled every 500 ms (was 1500 ms) by a cheap stat fingerprint, and a rebuild runs only when it moved.
- Tests: new `*.mut.test.ts` files pin the seed-1105 mutation survivors of band, board-model, hud, mission-layout, sidebar and panel-layout (no source change); the equivalent mutants are explained in the test headers.
- Added: real motion on state changes (`mod/motion.ts`): a TODO, SUBAGENTS, Board, side panel route or gate row, or a band count that changes state is drawn in its new accent, brightened, easing back to rest over 900 ms (a row turning done pops open diamond, filled diamond, disc); a new row reveals left to right over 300 ms. One pure model shared by Claude Code and omp (`Run.fg` override, `runHex` in every painter); the frame timer runs only while a transition is open, the end is the resting render byte for byte, and `ATLAS_REDUCED_MOTION=1` / `NO_COLOR` draw the resting render only. `bun mod/motion-demo.ts --out <dir>` writes the frames of a running -> done TODO and agent row as `.ans` files.

## 17.6.0 - 2026-11-11

### Fixed

- Side panel route row counts the agents that ran (`4x explorer`), not the planned matrix seat count; the planned figure stays in the detail sentence (`seatCount` in `mod/panel-layout.ts`, shared with omp).
- Transcript worker cards with no name or description fall back to the agent type via the HUD's `agentName` before the raw 6-character id (`mod/transcript/outcome.ts`).
- The HUD Subagents block keeps agents that just finished visible for the band's 15 s linger window (`LINGER_MS`, now shared from `mod/atlas-ui.ts`) when nothing is running (a failed agent stays until cleared), instead of vanishing the moment a wave ends (`mod/hud.ts`).
- Board labels in the 60 to 99 cell form (the shown side pane) are no longer cut at 18 cells: the state column slides right to fit the widest label (`mod/board-model.ts`, shared with omp).
- HUD row budget: the band's breathing blank rows go to the TODO block before it is folded to "N more todos not shown" (`reclaimBlanks` in `mod/hud.ts`, `bandSpareRows` in `mod/band.tsx`, wired in `mod/register.ts`).
- Band header never reads `idle` (or the last run `all ok`) beside a failing check: an idle band with a failing check reads `blocked` (`mod/mission-layout.ts`).
- One count order on every surface, attention first: running, blocked, failed, waiting, queued, done (`COUNT_ORDER` in `mod/atlas-ui.ts`, used by the band counts and the HUD ribbon).
- HUD Subagents rows at 80 to 99 columns (a wide terminal with the pane docked) show the AGENT STATE MODEL TASK LAST columns the 100 column form shows (`mod/hud-surface.ts`).
- HUD agent names: a hash-suffixed name (`explorer-3fa9c1`) or host id reads as the description's name prefix, else the agent type and a short task phrase (`agentName` in `mod/hud.ts`); plan owners still match the raw name.
- Side panel tab strip: one cell of padding from the left rule, and a narrow pane keeps the `r: route` style keys and drops the words from the right end (`k:  o:`) instead of collapsing to `rt tm ch gt co bd`; the lit tab keeps its word (`mod/panel-layout.ts`, `mod/pane/sidebar.tsx`, shared with omp).
- Route tab task rows clip the label at its end instead of the middle, so a bracketed owner or the label's start is never eaten (`mod/atlas-ui.ts` `nameCut`, `mod/panel-layout.ts`).
- Core tab plain words: `workers ran in-process (no tmux team), up to N at once`, `3 explorers ran, 1 planned (haiku), plan haiku/low`, `ran on opus, plan haiku/low`, and `workers have read and returned nothing yet` replace the `in-process  in-process, max N`, `ran N / planned M` and `0 tokens read by workers` lines (`mod/panel-layout.ts`).
- Host toast facts come from structured data only: a done toast reads `after 4m12s`, a blocked one `needs a reply`, a failed one just the name; the agent's last free-text line (`1.`, half a path) no longer reaches a toast (`mod/notify.ts`).

### Added

- ATLAS design system rev 4 primitives and the redesigned Mission Control band, identical on Claude Code (`mod/band.tsx`) and omp (`omp/mission-panel.ts`):
  - `mod/atlas-ui.ts`: Mocha and Latte tokens with theme selection (`ATLAS_THEME`, `COLORFGBG`), 256-colour and `NO_COLOR` output, `ATLAS_ASCII` / non-UTF-8 ASCII mode, WCAG contrast helpers, the six-word state vocabulary (queued, running, done, failed, blocked, waiting), the `◖ ◆ ATLAS ◗` brand capsule (`[ATLAS]` in ASCII), ribbon, numbered phase rail, eighth-quantised gauge, fixed 11-cell chip, sparkline, spinner and eased-gauge frame functions.
  - `contracts/band-world.ts` is the single fixture world (port of the design `world.json`); band goldens per tier (120, 120 rich, 80, 60, 40) in `contracts/band-world-golden.ts`; `ATLAS_BAND_RICH=1` opts into the three-row band.
  - Tests: `mod/atlas-ui.test.ts` (primitives, gauge property test over widths 1-40, WCAG over every emittable pair), `mod/band-design.test.ts` (goldens in both themes, WCAG on rendered runs, one chip per row, counts and gauges equal the data), glyph allowlist in `mod/theme.test.ts` checked against DejaVu Sans Mono (`mod/fixtures/check_glyph_cmap.py`).
- HUD (TODO tree and Subagents block) rebuilt to the rev 4 design, identically on Claude Code and omp: `mod/hud-surface.ts` (host-free rows: ribbon, progress gauge, one row per plan item with state glyph and word, detail column, optional rich chips and phase rail; Subagents rows with name, state, model, `T<n>` plan row and last action; 120, 80, 60 and 40 column tiers), `mod/hud.ts` (board and squad adapters, row budget, Claude Code painting) and `omp/hud-paint.ts` (ANSI painting). Goldens in `contracts/hud-golden.ts`, fixture world adapters in `contracts/hud-world.ts`; tests `mod/hud-surface.test.ts`, `mod/hud.test.ts`, `omp/hud-paint.test.ts` (design goldens, Claude Code vs omp parity, row budget, counts equal row sums).

- Side panel, worker cards and toasts rebuilt to the rev 4 design, identical on Claude Code and omp from one host-free layout (`mod/panel-layout.ts`): ribbon, tab strip (route, team, channel, gates, core), per-tab bodies, closed worker card (44 columns, state word and name in the border, frame in the state hue, optional steps and ctx gauges) and the `state name fact` toast. Claude Code draws it in `mod/pane/sidebar*.tsx`; omp paints it in `omp/panel-view.ts` (omp has no docked tabbed pane, so it is a painter with parity tests, not a mounted pane). The team tab lists every subagent by name and state word. Goldens per tab at 120, 80 and 56 columns in `contracts/panel-golden.ts` (world in `contracts/panel-world.ts`); tests `mod/panel-layout.test.ts`, `mod/pane/sidebar.test.ts`, `mod/pane/sidebar.golden.test.ts`, `omp/panel-view.test.ts`, and `omp/glyph-guard.test.ts` (no hardcoded check mark, bullet or ellipsis outside the glyph table; a per-file ratchet for files outside this work).
- omp board rows settle a finished worker's dispatch row exactly as the Claude Code snapshot does and carry `claimed_at` / `completed_at` / now, so `ran m:ss` and the elapsed gauge read the same on both hosts (`todoItems` in `omp/channel-view.ts`; `omp/channel-todos.test.ts`).
- Side-panel review round (B2, B5-B9, L13): `mod/look.ts` is the one `$.env` read behind every surface's theme, colour and ASCII mode (`lookOf($)`, cached, cleared at boot), so `NO_COLOR` and `ATLAS_ASCII` reach the side panel, the board, toasts, cards and notifications under the kit; the HUD and the board count elapsed from `snapshot.now`; the Team tab regains the lead's row first, roster members the squad does not list, the lead's tally last and the `mates` roster rules (`mod/pane/sidebar-roster.ts`); one state word per worker on the HUD, the band and the side panel (`mod/data/live.ts` `liveState`, a worker with no call yet reads `queued` for 90 seconds); a route with no transport reads `transport unknown`, not `tmux`; a 17-hex agent id in gate text shows its first 6 characters; the offload ratio no longer rounds 9.96 to `10.0x`; the unused `todoExpanded` atom and `types/index.d.ts` field are removed. Tests: `mod/register-look.test.ts`, `mod/panel-rows.test.ts`, `mod/pane/sidebar-roster.test.ts`, `mod/pane/sidebar-model.test.ts`, the L13 case in `mod/register-sidebar.test.ts`; the sidebar fixture is regenerated and marked characterization-only, `tabGolden` route and team rows are spread from the design arrays, and `omp/panel-view.ts` painters are marked unmounted (no surface evidence from their parity tests).

### Changed

- Live-capture layout fixes (HUD, side panel, band; `mod/live-layout.test.ts` renders each surface at the widths the live host gave it): TODO and route rows use the width the row has, so a title is cut only when it does not fit and the state word sits in one column just past the longest title (`todoStateAt` in `mod/hud-surface.ts`; `routeBody` in `mod/panel-layout.ts`, 21-cell least, `max` leaves the reason a column from 100 cells); the side panel tab strip takes the widest label form that fits one row (`k: label`, `chan` for `channel`, two-letter labels) and rules the lit tab under its drawn label (`stripLayout` in `mod/panel-layout.ts`, `mod/pane/sidebar.tsx`); cell widths come from the host's width table (`cells`, `clip`, `clipMiddle` in `mod/atlas-ui.ts` now count wide characters as two cells and cut on cells, not code points), so a CJK or emoji title can no longer push a row past its slot; a plan of five todos shows whole in the compact HUD form (`hudCompactRows`), and a cut says `2 more todos not shown`; the idle band's contract tally reads `3 of 4 headers` and, with room, `3 of 4 replies opened with the ATLAS header · 7 of 7 done items carry evidence` (`mod/core-row.ts`); `omp/panel-paint.ts` `lerp` type-checks under `noUncheckedIndexedAccess`. The `[-]` beside the first HUD row is the host's own collapse mark in the five cells it reserves (`bodyColumns`), not drawn by atlas.
- Atlas Board rebuilt to the rev 4 design, identical on Claude Code (`mod/todo-panel.tsx`) and omp (`omp/todo-panel.ts`) from one host-free model (`mod/board-model.ts`): ribbon, ITEM/STATE/OWNER/DETAIL columns at 100+ cells, compact at 60-99, narrow below; rich form with chips and an elapsed gauge. Goldens at 120, 120 rich and 80 in both themes (`contracts/board-golden.ts`, `mod/board.test.ts`); the ribbon fills exactly the width and the design's 118/119-character goldens are compared with trailing blanks trimmed.
- The board key `o` (band and sidebar) now opens a dedicated Board pane (`atlas-board`) instead of flipping an inline fold that needed spare band rows (`openBoard` in `mod/register.ts`; tests `mod/board-key.test.ts`, `mod/board-wiring.test.ts`). The old phase-tree board and `contracts/todo-tree-fixture.ts` are removed.
- Core row, toasts and cards use the state glyph map: `core-row.ts` drops the `dim` tone and the arrow (`offload  17.9k kept, 608 back`, `route  fix/low: implementer sonnet ●`, drift reads `■ drift`); toasts read state, then name, then one fact (`● done  implementer-layout  9 of 9 steps`, merged as `first  +N more`), including core verdict toasts in `register.ts`; the card's `last` row sheds its tool count before it clips the age. `SidebarView` gains `'core'`; `coreCells(m, cols, ui?)` takes the Ui last. The side panel paints the rev 4 panel token `#181825` instead of `#11111b`.

- `mod/mission-layout.ts` builds the band from the primitives; `railRow`, `railText`, `stepperRuns` and `RAISED_BG` are removed. `Run.tone` now includes the rev 4 tokens, and `TONE_HEX` is the Mocha palette plus `dim`.
- The TODO tree keeps completed rows (shown with the done glyph, the word `done` and a struck label), lists every plan row instead of `... N more todos` when rows allow, and counts any hidden rows exactly when the budget does not; the Subagents block is restored on Claude Code (`register.ts` passes the agents again) with names, state, model and last action; agent names fall back from the dispatch name to the Agent description prefix to the role; hardcoded check mark, bullet, ellipsis and hourglass are replaced by the state glyphs and `...`; rows sit on the rev 4 panel (#181825) instead of #11111b. The `Waiting on ...` line and the omp-style phase tree are gone (state words replace them); `omp/todo-fallback.ts` draws the same TODO surface.

- Band polish (rev 4): beside the HUD's Subagents block the band keeps its counts and draws no worker rows (`workersInHud`; `hudListsAgents` in `mod/hud.ts`), and lists workers itself only when the block is absent (narrow, starved or `ATLAS_HUD=off`); a working agent with no tool yet counts as running in both. An idle band reads `idle · phase 2/4` (all four widths and the rich form) with no running count.
- The spinner ticks once per frame (`TICK_MS` = `SPINNER_MS`, 100 ms, was 250 ms) and only while a worker is live. The band gauges (todo, ctx) glide on the eased frame functions: `mod/band-motion.ts` retargets a move when a figure changes, a 27 ms timer redraws until it lands (160 ms) and then cancels itself, so an unchanged band causes no redraws.
- The HUD gets the live phase rail (`HudInput.phases` from `hudPhases` in `mod/band.tsx`), so the rich TODO block draws it.
- Side panel polish (rev 4, critique-3 changes 6, 7, 9, 10), one layout for Claude Code and omp (`mod/panel-layout.ts`, `mod/atlas-ui.ts`):
  - Row grammar: `gridRow` and `gridPlan` in `mod/atlas-ui.ts` give all five tabs (route, team, channel, gates, core) one row shape: state glyph in cell 3, name column, state word column, detail, value column right-aligned. A required value keeps its width and the name column gives way; an optional one (route owner, channel time) drops when the name would fall under its minimum. `clipMiddle` cuts a long name in the middle (`imple...band`), so the end that tells workers apart stays.
  - Route tab is the Board compact form: a fixed 21-cell title column then the state word (the Board's 26-cell state column), the Board's item order (no done-last reshuffle), owner right-aligned, the detail in one fixed column from 100 cells and on the open row below that.
  - Core tab in plain words: the inner `route` heading is now `dispatch  planned against what ran` (it collided with the tab name), `offload  7.0k tokens read by workers, 151 returned to the lead, 2% of what they read` replaces `kept`, `back` and `46x`, contract rows read `3 of 4` / `none yet`, and at narrow widths the label is cut and never a figure.
  - Tab strip parity: `STRIP_TABS` (route, team, channel, gates, core, board; keys r t c g k o) is the one list the Claude Code strip (`mod/pane/sidebar.tsx`), the omp painter (`omp/panel-view.ts`) and the band footer (`BAND_BUTTONS` in `mod/band.tsx`, now six buttons) draw; the board tab is always in the strip and its key is a no-op when no handler is wired. At 80 columns the band footer's six keys leave 18 cells, so the checks give way to them.
  - Cards and toasts: the toast reads `▌ ◆ ATLAS  ● done  name  fact` (`| ATLAS  # failed  name  fact` in ASCII) from one run list (`toastRuns`), with a tone-coloured bold state word (`stateWordTone`, at least 4.5:1 on the panel in both themes, else the text token) and a left tone bar in the omp and transcript painters; the Claude Code host toast is plain text, so there the bar and mark are characters only. The worker card carries the `◆` mark, a tone-coloured state word and equal-width steps and ctx gauges with a spacer row, which fixes the stepped glyph where adjacent gauge rows of unequal fill merged into an L-shaped block. `registerNotify` note toasts use the same form.
  - Tests: `mod/panel-polish.test.ts` (35), `omp/panel-strip.test.ts` (23; Claude Code and omp strips equal at 120, 80, 56 and 38); goldens `tabGolden`, `cardDesign`, `toastDesign` and the sidebar fixture regenerated, deviations from the design mocks listed in the header of `contracts/panel-golden.ts`.

### Fixed

- `atlas_mux.py wait` now says plainly when `--timeout` ran out with members still running: JSON adds `timed_out` and `timeout_s` (only on timeout), and the brief reads `TIMED OUT after --timeout Xs; K still running (run wait again with a larger --timeout, or reap)` instead of `NOT finished`.
- Theme, ASCII, colour depth and `ATLAS_BAND_RICH` now reach the band and the HUD in the live host: its hooks have no `process`, so `register.ts` reads them through `$.env` once per session (`lookOf`) and passes `ui` and `rich` down (before, only the test host's `process.env` honoured them).
- Kit tests in `mod/register-sidebar.test.ts` follow the rev 4 band: spinner sampled at 100 ms (the old 2 s samples aliased with the 4-frame cycle), the starved and docked cases assert the fold to one summary row and the full tier, new cases for counts beside the HUD, idle, `ATLAS_BAND_RICH`, `ATLAS_ASCII`, the live rail and the eased gauge; `mod/band-polish.test.ts` covers the pure parts.
- L21: the side panel tab strip no longer garbles at 110 columns: the host draws a hotkey button as `k: label`, so the strip budgets 3 cells per tab and wraps onto a second row (with its own rule) instead of overflowing the pane. L17: the route tab lists the plan and the running workers instead of `nothing planned` while work runs. L16: the core tab shows `ran 3 / planned 1` with `■ drift` (the data fix f4e6c29c already holds in the renderer; tested). The agents row of the route tab wraps instead of overflowing a narrow pane.

- S1: a dispatch row now follows its worker. `settleDispatch`/`endedOf` (`mod/data/todos.ts`) settle pending dispatch rows against the squad outcome in `SnapshotBuilder`, so the band, board and side panel count 3 of 3 instead of leaving finished workers pending (`mod/board-settle.test.ts`).

- Reliability baseline (17.5.0) fixes, each with a test that fails on the old code:
  - Dispatch gate accepts `DELIVERABLE:`, `DELIVERABLES:` and `DELIVERABLE(S):` (the spelling CLAUDE.md documents) and a `DELIVERABLE(S):` line ends the previous block; the spec deny names all three. Test: `test_pre_allows_deliverable_s_label_and_deny_names_accepted_forms` (`hooks/test_dispatch_tripwire.py`).
  - Team deny skips read-only roles (`READ_ONLY_ROLES`: explorer, db-prober; their agent files disallow Write/Edit), so a lone `SCOPE: audit/*` explorer dispatch is no longer denied with tmux on PATH. Editing roles are still denied. Test: `test_read_only_audit_dispatch_is_not_denied`.
  - Claude pane and claude-bg workers can run their board note command without a prompt: `worker_allow` always carries `Bash(python3 <atlas_todo.py> note *)`, no wider. Test: `test_d2_every_profile_may_run_the_board_note_command_and_nothing_wider` (`scripts/test_atlas_mux.py`).
  - `atlas_mux.py wait` reports `ok:false`, `outcome:"failed"` (and exit 1) when a member exited non-zero, and each failed member carries its `failure` reason. Tests: `test_d3_wait_is_not_ok_when_a_member_exited_nonzero`, `test_d3_wait_is_ok_when_every_member_exited_zero`.
  - Claude workers get `--plugin-dir <plugin root>` when atlas is not in `installed_plugins.json`; `spawn-team` fails up front with a clear message when neither an install nor a plugin tree exists, and a worker whose `--agent atlas:<role>` is not found exits with the reason "agent atlas:<role> not found ... pass --plugin-dir". Tests: `test_d4_*`.
  - `atlas_doctor.py` headline reads `N warning(s) to review` instead of `Healthy` when any WARN row prints. Test: `test_d7_warnings_are_not_headlined_healthy`.
  - `omp/hook-bridge-session.test.ts`: the REAL-hook tests carry an explicit 60 s timeout, so a loaded host (pytest -n 8 beside bun) no longer times them out at bun's 5 s default.
- Mod data layer (UI root causes D1-D9), each with a test that fails on the old code:
  - One count basis: `planBasis`/`planCounts`/`todoCounts` (`mod/data/todos.ts`) count this session's plan rows; stub (`placeholder`/empty), dispatch, advisor, carried and other-session rows leave it. Band, HUD, board, side panel, `snapshot.counts` and omp `todoSummary` all read it (D1, D2).
  - Phase after the last item completes reads `done`, not `research` (D3); with work left and no header it reads the earliest open row's phase (R4).
  - Route drift compares the ran count with the seat count: `ran 3 / planned 1 ✗ drift`, never `as planned` (D4). Duplicate subagent labels read `alpha-explorer #2`, not a host-id suffix (D5).
  - An empty verdict ledger reads `no verdicts yet`, not `0 verified · 0 refuted` (D7). Long gate text wraps onto a second row instead of cutting to `Subagent…` (D8). One done glyph, `DONE_GLYPH` in `mod/theme.ts`, and group glyphs go through `contractGlyph` (D9).
- Regressions the hostile verifier found in the fix wave, each with a test that fails on `f4e6c29c`:
  - R8: plan rows written by `atlas_todo.py set` with no `--session` carry `session_id: ""`; the new session scoping dropped them, so the band read `0 of 3` and no TODO block rendered. An empty `session_id` now counts as the session's own in `readTodos`, `ownRow` (every count surface and omp) and `isLive` (`mod/data/todos.ts`).
  - R1: the worker brief's read command is allowed: `worker_allow` carries `Bash(python3 <atlas_todo.py> notes --to *)` beside the `note *` rule, nothing wider (`scripts/atlas_mux.py`).
  - R2: omp `sessionTodos` (`omp/channel-view.ts`) uses the mod's `ownTodos` basis, so rows without a `session_id` count in both; parity test runs both on the same rows.
  - R3: a carried row completed this session counts as done (`planCounts`, `computeCounts`, `routeCounts`, groups).
  - R4: with no in_progress row the phase is the earliest open row's phase, not the stale last-completed one (`planPhase`, `currentPhase`).
  - R7: the groups-only fallback (`routeCounts`) applies the session and carried scoping; `groupTodos` marks other sessions' backlog rows with `session_id`.
  - D6: `omp/hook-bridge-session.test.ts` documents why the REAL-hook tests are slow under load: dozens of sequential python3 hook spawns (about 55 ms each), 2.3 s alone and 3.3 s with 8 busy processes on 4 cores; the cause is environmental, so the explicit 60 s timeout stays.
  - R6: `spawn-team --dry-run` runs the plugin preflight, and a plugin disabled in `enabledPlugins` (user, project or local settings) counts as not installed (`worker_plugin_dir`).
- One world for every surface (critique-3 changes 1 to 5 and 8). `contracts/world-live.ts` feeds the band, HUD TODO, HUD Subagents, Board, every side panel tab (route, team, channel, gates, core) and the omp painters from `contracts/band-world.ts`; `mod/consistency.test.ts` renders them all from that one world and asserts the same counts, rail ids, lit phase, gate set, channel header, task ids and per-worker and per-item state word, and fails on a seeded fault in any one surface. Goldens that changed are marked hand-reviewed literals (`contracts/band-golden.ts`, `band-world-golden.ts`, `hud-golden.ts`, `panel-golden.ts`); the side panel's people and unread now come from the world's notes and workers.
- One phase rail: `mod/rail.ts` (`railIds`, `railOf`, `railNo`) is the only place a rail is cut from the contract phases (minus `validate`, `blocked`, `done`); the band, the HUD rail, the Claude Code side panel and the omp mission panel all ask it, so `implement` reads `4/5` everywhere and omp no longer draws a sixth `done` step. `omp/rail.test.ts` keeps the default rail equal to `contracts/operating-contract.json`.
- No invented budget: the Board and the HUD TODO draw `of mm:ss` and the elapsed gauge only for an item that carries `estimate_s`; any other running item reads `elapsed 00:42` with no gauge (`ELAPSED_BUDGET_S` is gone).
- Band counts: blocked plan items have their own `▲` glyph and count beside the todo count, the agent counts carry the `agents` noun (the todo count is tasks, the two are never mixed), a waiting agent has its own `◉` count at every width, and an idle band keeps the failed and blocked counts.
- State words come from evidence only (`mod/data/live.ts` `workerWord`): queued = dispatched and the host does not list it yet, running = the host lists it, done and failed from the outcome, waiting from the board. The 90 s `starting` timer and the `starting` to `queued` remap are removed on both hosts. A plan item whose owner failed reads `failed`, one whose owner waits reads `blocked` and names the owner, on the Board, the TODO tree and the side panel alike.
- HUD Subagents task column lists every task id an agent owns (`T1,T2`) or a count (`3 tasks`) when they do not fit, and the full form names its columns (`AGENT STATE MODEL TASK LAST`) in the spacer row.
- omp no longer reads `ATLAS_TODO_EXPANDED` (Claude Code stopped using it); the mention is gone from `docs/architecture/atlas-mod.md` and the dashboard-api reference.

## 17.5.0 - 2026-11-10

Port and follow-up release. The lead ported the 28 commits main lacked from branch `claude/gateway-broker-mode-main` (MCP gateway broker mode with Entra-scoped roles, the CIPP URL-only remote connector with an OAuth client id, armada 2.3.0, gateway and CIPP evidence and findings, and the Codex-harness pieces in atlas scripts and hooks listed below). Crew waves then fixed the mod lead channel, the completion gate remediation paths, the team deny and the crew launch guard, and removed serena from atlas. The gateway and connector changes live in `mcp_servers/mcp-gateway/` and `plugins/armada/` (see `plugins/armada/CHANGELOG.md` 2.3.0 and `docs/CHANGELOG.md`).

### Added

- Codex crew workers (`scripts/atlas_crew.py`): `run --harness codex` starts each worker with `codex exec --json --sandbox workspace-write` and resumes it by the `thread.started` thread id; `run.json` records `harness`, and `claude` stays the default. Codex workers get the crew protocol in the prompt and are told to run `irc read` between steps. A `turn.completed` event counts as success, `turn.failed` or `error` as failure. Tests: `test_codex_worker_is_noninteractive_and_resumable`, `test_codex_result_thread_and_usage_are_understood`, `test_codex_run_records_harness_and_claude_stays_default`, `test_run_parser_defaults_to_claude_and_accepts_codex` (`scripts/test_atlas_crew.py`).
- Codex dispatches (`hooks/dispatch_tripwire_core.py` `_normalize_codex_dispatch`): a `collaboration.spawn_agent` call is translated into the `Agent` contract (`agent_type`, `task_name`, `message`), so the dispatch gates apply to it. `hooks/hooks.json`, `hooks/event_dispatch.py` and `hooks/todo_capture.py` match `collaboration\.spawn_agent`; `todo_capture.py` also mirrors `mcp__mcp_search__work_state_write` calls to the todo board. Tests: `test_codex_spawn_agent_logs_dispatch_and_marks_orchestration`, `test_codex_non_spawn_collaboration_tools_do_not_count_as_dispatches` (`hooks/test_dispatch_tripwire.py`).
- Doctor check `codex-wiring` (`scripts/atlas_doctor.py` `check_codex_wiring`): `.codex-plugin/plugin.json` must name `atlas`, carry the `.claude-plugin/plugin.json` version and expose `./skills/` and `./hooks/hooks.codex.json` or `./hooks/hooks.json`. Tests: `test_codex_wiring_requires_supported_manifest`, `test_codex_wiring_accepts_codex_hooks_manifest`, `test_codex_wiring_passes_on_real_dev_tree` (`scripts/test_atlas_doctor.py`).
- Mod crew reader (`mod/data/crew.ts`, `readCrew` and `crewSig`): reads `.atlas/.run/crew/<run-id>/{run.json,pid/,exit/,irc/log.jsonl}` for live runs and runs touched in the last 30 minutes. `mod/snapshot.ts` adds the crew workers to the squad and up to 100 crew log lines to the channel notes; `mod/register.ts` adds `crewSig` to the refresh signature. Tests: `mod/data/crew.test.ts`.
- `atlas_crew.py run` refuses a plan whose worker unit check already passes before launch, because a worker stops as soon as its check passes and would report DONE before doing the work (`green_check_guard`, 300 s per check, run in the project root). `--allow-green-check` skips the guard. Tests: `test_run_refuses_a_worker_whose_check_already_passes`, `test_run_allows_a_green_check_with_the_flag`, `test_run_launches_when_the_check_fails_before_work`, `test_green_check_guard_runs_each_unit_check_in_root`, `test_parser_accepts_allow_green_check`.

### Changed

- Team deny (`hooks/dispatch_tripwire_core.py` `_team_note`): with tmux on PATH the tripwire denies every in-process working-role `atlas:*` dispatch with `dispatch_denied:team`, the first one and a one-seat or `low` scope included, and a team or crew launched in the run no longer lifts the deny. Closing roles (planner, verifier, completeness-critic, docs-curator, docs-auditor) stay in-process. Without tmux, under omp or with `ATLAS_TEAM_GATE=off`, the 17.4.3 advisory on the 2nd working dispatch of a 2+ seat scope remains. The deny text no longer offers `SCOPE: <class>/low` as a way out. Tests: `test_first_working_dispatch_is_denied_with_the_team_command`, `test_every_working_dispatch_is_denied`, `test_single_seat_scope_is_denied`, `test_first_low_scope_dispatch_is_denied`, `test_team_launch_does_not_allow_in_process_workers`, `test_closing_role_is_not_denied`, `test_omp_is_advisory` (`hooks/test_dispatch_tripwire.py`).
- serena removed from atlas. The dispatch `TOOLS:` gate accepts lean-ctx or a `ctx_*` tool as the code-nav token and no longer accepts `serena`; session boot no longer edits `.serena/project.yml` (`heal_serena_project` deleted; test `test_boot_has_no_project_config_heal_entry_point`); `scripts/tool_routing.py`, `scripts/atlas_doctor.py`, `contracts/mcp-servers.json` and `contracts/native-tools.json`, the agents (`agents/*.md`, `omp/agents/*.md`), skills, references and the manifest keywords drop it.
- `hooks/crew_worker.py`: hook commands and `main()` return at once unless `ATLAS_CREW_WORKER` is set, so the hook is inert in the lead and in normal sessions (test `test_global_hook_binding_is_inert_outside_a_crew_worker`). `atlas_crew.py` gives each worker `ATLAS_WORKER_NAME` and `ATLAS_MANDATES=off`.
- Manifest and marketplace descriptions name Claude Code and Codex.
- `README.md`: Version row, `crew_worker.py` hook row (six hooks deny or block on purpose), Harnesses row, companions without serena, team deny and crew launch guard text.

### Fixed

- Mod lead channel (`mod/data/channels.ts`): a bare `lead-<id>` candidate resolves by suffix to the real `<folder>@<branch>/lead-<id>` channel key, so the side panel, Team and Channel tabs read the live channel.
- Completion gate remediation commands (`hooks/completion_gate_core.py` `SCRIPTS_DIR`) name scripts under `CLAUDE_PLUGIN_ROOT` as spelled, else under the `abspath` of the plugin, and no longer under the resolved symlink target, which could read as another plugin; contract paths use `abspath` too. Tests: `ScriptsDirNotResolvedTest` (`hooks/test_completion_gate.py`).
- `mod/contract.ts`: the macOS immutable flag (uchg) is cleared and the file matches HEAD, which cites `docs/plans/2026-10-09_atlas-mod.md`.

### Known limits

- Nothing here has been observed in an installed plugin in a live terminal; the changes are covered by hook, script and mod unit tests.
- Codex crew workers and Codex dispatch translation are covered by unit tests only, not by a live Codex run.

## 17.4.3 - 2026-11-10

Colony routing enforcement. Over 14 days `~/.atlas/atlas.db` held 813 lead-level in-process Agent/Task calls, at most 8 `atlas_mux.py spawn-team` commands and 0 Workflow runs: 2+ worker jobs were run as in-process subagents, not as tmux teams or crews. The prompt optimizer now classifies the prompt and names the resolved team and the next command, the tripwire denies the 2nd in-process working-role dispatch when the scope is a team, completion gate (p) counts real team and crew members, a new gate (s) backs the deny at Stop, and the mod route row shows what the lead actually ran. Plan: `docs/plans/2026-11-10_colony-routing-enforcement.md`.

### Fixed

- Arming nudge names the route (`hooks/prompt_optimizer_core.py`). New `classify_scope(prompt)` (keyword heuristic over the scope-matrix class names and aliases) picks a class and effort (effort is `low` only for a single file or symbol, a short prompt and one action verb; 2+ jobs is never `low`); `atlas_resolve.resolve` gives the team; the nudge names class, effort, seats with models and the next command (`atlas_crew.py run` for a writing class with 2+ working seats, `atlas_mux.py spawn-team` for a read-only one, one in-process `atlas:<role>` call with `SCOPE:` for a single seat). The resolved scope is stored per session under `.atlas/.run/atlas-scope/` and read through `resolved_scope(session_id, root)`; a resolver error returns the old nudge and a prompt that does not arm clears the stored scope. Cap 700 bytes (`_NUDGE_MAX_BYTES`); the largest nudge measured was 383 bytes.
- New deny `dispatch_denied:team` (`hooks/dispatch_tripwire_core.py` `_team_note`): the 2nd in-process working-role dispatch of a run is denied when the scope (the dispatch's `SCOPE:` line, else `resolved_scope`) has 2+ working seats and tmux is on PATH. Closing roles (planner, verifier, completeness-critic, docs-curator, docs-auditor) are never counted. No tmux, omp, or `ATLAS_TEAM_GATE=off`: the same text as an advisory. The run boundary is the user prompt. A denied dispatch frees its burst slot. Once the run has launched a team or crew (a shell call running `atlas_mux.py spawn-team` or `atlas_crew.py run`) the deny is skipped for that run. The deny text names the scripts under the literal `${CLAUDE_PLUGIN_ROOT}/scripts/`, so its length does not depend on the install path.
- A shell call running `atlas_mux.py spawn-team` or `atlas_crew.py run` resets the inline-op counter like a dispatch (`hooks/dispatch_tripwire_core.py`). A lead that ran one team and one crew still got `STOP - 4 inline ops, no dispatch`.
- Completion gate (p) measures real colonies (`hooks/completion_gate_core.py` `_team_records`, `_colony_workers_dispatched`, `_colony_channel_used`). It counts members of this session's tmux team records (live and archived) and crew runs, and only a board note on a team's channel or a crew IRC line written by one of those members counts as channel use. A lead's note, the lead's SendMessage and in-process dispatches no longer count.
- New completion gate condition (s), team gate: 2+ in-process working-role dispatches in the run and no team or crew record for the session blocks once per session, naming the count and the `spawn-team` command. Skipped with no tmux; `ATLAS_TEAM_GATE=off` makes it a stderr advisory; `ATLAS_GATE_COLONY=off` skips it. The gate now has nineteen conditions, (a) through (s).
- Gates (p) and (s) never apply to a team or crew worker session (`ATLAS_WORKER_NAME` or `ATLAS_CREW_WORKER` set): a worker is a leaf and its lead owns the colony.
- `atlas_crew.py run` writes `lead_session` into `run.json` (`--session`, else the first set of `CLAUDE_CODE_SESSION_ID`, `CLAUDE_SESSION_ID`, `ATLAS_SESSION_ID`, else an empty string). Gate (p) counts a crew only when it equals the session id; a crew with an empty `lead_session` belongs to no session. When no session id resolves, `atlas_crew.py run` prints a `warning` field in its output saying to pass `--session <id>`.
- Mod route row (`mod/data/core.ts`, `mod/pane/sidebar-core.tsx`, `mod/register.ts`): each route carries a transport, `tmux` or `in-process`; team records are limited to this session's channels; in-process dispatches become routes, grouped by `SCOPE:` line, and a dispatch with no or a malformed `SCOPE:` shows as class `-`, effort `-` with no seats; the pane prints `no team this session` only with no tmux rows and no dispatch rows; the label is `route: class/effort -> seats -> model`. "Decision model" now names only the prompt classifier (README `ATLAS_DECISION`).

### Changed

- `plugins/atlas/README.md`: gate table row (s), `dispatch_denied:team` in the tripwire row, `ATLAS_TEAM_GATE` in the settings table, the classifier note under Decision models, the mod route view text.
- `skills/atlas-orchestrate/SKILL.md`, `references/laws-and-gates.md`, `references/hooks-automation.md`, `references/subagent-kit.md` and `output-styles/atlas-orchestrator.md`: the team deny, gates (p) and (s), the counter reset and the arming nudge.
- Root `CLAUDE.md`: session-gate, dispatch-gate and completion-gate text for the same.

### Known limits

- The audit and a first crew run were done by mistake on a stale 16.4.2 checkout and redone on 17.4.2.
- `classify_scope` is a first-match keyword heuristic: "do not audit, just implement x" classifies as audit. Upgrading it to the local decision model is on the ROADMAP.
- A lead can still declare `SCOPE: x/low` to stay in-process.
- Nothing here has been observed in an installed plugin in a live terminal; the change is covered by hook and mod unit tests only. A fresh verifier drove the real hook entry scripts in a temp root and confirmed the first-round claims; the second fix round (items above on launched runs, the literal script path, the crew warning, `low` effort and the `-/-` route) has unit-test evidence only.
- Open follow-ups: prune `.atlas/.run/atlas-scope/*.json`, `NO_COLOR` support (not built).

## 17.4.2 - 2026-11-10

Follow-up pass on 17.4.1. The session-start doctor moved files without being asked, the status header gate blocked once per session while the rule said every reply, worker cards said `done` for an agent that had only returned, and atlas put more text into the model's context than the model needed. Measurements: `docs/audits/2026-11-10_atlas-payload-budget.md`.

### Fixed

- Doctor at session start only reports. `atlas_doctor.py --hook` prints one line, `atlas layout: N misplaced .atlas path(s): <up to 5 paths> (+M more); run atlas_doctor.py --fix to archive them`, and never moves, renames or deletes a file (`scripts/doctor_layout.py` `hook_layout`). Project paths are listed first. Paths outside the project show the home directory as `~/`. In 17.4.1 the hook archived the paths itself.
- Layout repair refuses a root that is not a project. With the home directory, Downloads or a temp folder as root, `--hook` prints no layout or docs-naming line and does not walk it, and `--fix` prints `FIX: layout repair skipped: <root> is a home, Downloads or temp folder, not a project; run it from inside a project` and skips layout, docs rename and project memory (`layout_refusal`).
- `--fix` skips a move whose archive destination is inside its own source (`archive destination is inside the source`). A move that fails while copying leaves the source whole and removes the partial archive copy. Each move prints `FIX: layout moved: <source> -> <destination>`.
- Completion gate condition (n) blocks every reply without a valid status header, up to the loop cap (`ATLAS_GATE_BLOCK_LOOP`, default 3). It is also checked while a dispatched subagent runs (`hooks/completion_gate_core.py`). 17.4.1 blocked once per session and stayed silent while a subagent ran.
- Gate loop cap for (n): it counts consecutive header-less Stops. The forced continuation after a block is never blocked, and one whose first line matches the header pattern resets the count, so a corrected reply does not use up the cap for later turns. The reset applies only when the counted block was (n) alone: with another condition open at the same time (for example `a,n`) the count keeps growing, so the cap still frees the session. An empty or sidechain continuation does not reset the count.
- Stop burst breaker (`scripts/atlas_hook_guard.py`): the one forced continuation that answers a fresh Stop no longer counts toward the burst. Every blocked reply produces two Stop events, so three blocked turns inside 120 seconds tripped the breaker and switched the whole completion gate off for the session. Fresh Stops count as before, and an unbroken chain of continuations still trips it.
- Worker cards, background launch cards, notification rows and wave headers say `finished` where they said `done` (`mod/transcript/cards.tsx`, `mod/transcript/outcome.ts`). A failed or killed background worker's row is labelled `failed` or `killed`. A returned worker is finished, not verified.
- A failed or killed background worker's card head shows the failure mark `✗` and the red hue, the same as an errored call (`phaseOf` in `mod/transcript/cards.tsx`). It showed `✓` on teal above a `killed` row.
- Doctor at a non-project root (home, Downloads, temp): the `atlas-layout` and `docs-naming` checks report `not applicable (n/a): <reason>` and count as not applicable (`layout_checks` in `scripts/atlas_doctor.py`). `atlas-layout` reported `all runtime state is at the project root` for a tree it never walked. `--hook` no longer prints `docs naming: N files need renaming; run atlas_doctor.py --fix` there, because `--fix` refuses that root.
- Card rows no longer overflow the card width. The label column width is defined once (`LABEL_W`, `LABEL_PAD` in `cards.tsx`) and every labelled row is built by `labelRow`.
- `mod/discipline.ts` reads the header phase with the shared parser `headerPhaseOf`; its own `PHASE_RE` use is gone.
- Tests: the omp and dashboard bun suites had failures in this tree, all test bugs. `scripts/dashboard_ui/js/model-picker.test.js` leaked a global `document` stub, `omp/test-omp-stubs.ts` stubbed `@oh-my-pi/pi-tui` for modules that need the real package, and `omp/hook-bridge-session.test.ts` fixtures broke only in a checkout under `.atlas/wt/`. `scripts/test_probe_mesh.py` no longer runs a hardcoded `/usr/bin/tmux` in teardown.

### Changed

- Session start text says "Every user-visible reply opens" the header (`hooks/session_boot_core.py`).
- Gate (n) wording: the first block carries the template, the phase ids and the re-send instruction (1671 bytes in 17.4.1, 321 now). A repeat block in the same session is one line (221 bytes).
- Channel brief is role-aware (`scripts/atlas_todo.py` `channel_brief`). Read-only roles (explorer, verifier, completeness-critic, docs-auditor, planner, db-prober, ui-runtime-tester) get the channel line, one post command and the inbox command, with no claim or conflict lines: 2102 bytes before, 695 now. The writer brief is 2117 before, 1916 now. Every brief starts with "The lead's dispatch prompt wins over this brief."
- Shorter orchestrate nudge (333 to 159 bytes, `hooks/prompt_optimizer_core.py`) and second-dispatch advisory (366 to 213 bytes, `hooks/dispatch_tripwire_core.py`).
- Mod per-prompt reminder carries the header template from the operating contract, not the regex (165 to 83 bytes, `reinforceLine` in `mod/discipline.ts`).
- Compact default stdout, with `--json` for the previous full form: `atlas_finding.py` write (664 to 122 bytes), `atlas_mux.py spawn-team` (2594 to 495), `wait` (686 to 246), `reap` (1200 to 235), `atlas_irc.py who` (capped at 20 names; 808 to 508 for 30 members). `atlas_crew.py wait` and `run --wait` print the summary as one JSON line with the same keys (2301 to 1957). The byte counts come from fixtures with mocked tmux. `omp/team-tool.ts` passes `--json` for spawn.
- `.fallowrc.json` `entry` lists four bun preload or test files: `omp/test-omp-stubs.ts`, `mod/test-shim.ts`, `scripts/dashboard_ui/js/test-dom-baseline.js`, `scripts/sprite_review.test.ts`.

### Added

- `bench_hooks.py --bytes [--show]`: bytes each hook puts into the model's context, per hook and scenario, with a whitelisted child env so two runs print the same table.
- Scorecard probe for a header-less Stop with a subagent in flight (`scripts/scorecard/probe_gates.py`).
- Tests for each fix above: gate (n) loop and in-flight cases, doctor report paths, non-project roots and partial moves, card widths and labels, brief output of the scripts.

### Removed

- Unused imports, redefinitions and dead locals in `hooks/` and `scripts/`: `ruff check --select F401,F811,F841` reported 34 findings on 17.4.1 and reports none now.
- Dead TypeScript and JavaScript: `latestPerId` (`mod/data/core.ts`), `fitRuns`, `progressBar` and `checkRuns` (`mod/mission-layout.ts`) and `RNode` (`scripts/dashboard_ui/js/rich-dom.js`) are no longer exported. The `walk` function in `rich-dom.js` and the `Hue` type in `mod/core-row.ts` are deleted. `fallow dead-code` reports 2 findings under `plugins/atlas`, both duplicate export names.

### Known limits

- Nothing in this release has been observed in a live terminal yet. It is verified against the mod test kit, the bun suites and the Python suites.
- Native subagent rows at the bottom of the terminal are drawn by the host and cannot be restyled.
- The every-reply header gate costs 221 bytes on each repeat block. 17.4.1 blocked once per session, so a repeat cost 0.
- `bench_hooks.py --bytes` does not measure the worker inbox wrapper, `docs_drift_watch`, `nudge` or `connector_credential_watch`.
- Condition (r) returns before the other conditions are evaluated, so a blocked `done` reply does not list them. A loop signature that alternates between turns (for example `a,n` then `a`) restarts the count.
- At a non-project root the doctor's project-memory line can still advise `--fix`, which skips project memory there.

## 17.4.1 - 2026-11-10

Mod survival and visibility pass. The band, the todo board and the `/atlas-cc` pane went blank or stale after `/clear`, mod failures left no trace outside the debug log, and the completion gate let a `done` reply through while work was open.

### Fixed

- The mod survives `/clear`. The host raises `session.end` (reason clear) and no `session.start`, so the band, the todo board and the `/atlas-cc` pane went blank or stale. `mod/register.ts` now runs its boot again on `classic.SessionStart` with source `clear`. Boot is one module-level function; commands and the long timers register once.
- Mod failures are visible. `reportFailure` in `mod/register.ts` shows one toast per distinct failure besides the debug log: `atlas: boot failed: ...`, `atlas: rebuild failed: ...`, `atlas: <component> <module> <phase>: <reason>` and a core tick failure. Toast text is cut at 200 characters.
- Header pill: one parser, `headerPhaseOf` in `mod/restyle.tsx`. No pill is drawn when the contract pattern is empty or the header's phase is not one of the eight phases. The pill no longer falls back to the snapshot phase.
- Todo board read errors: a corrupt or unreadable `.atlas/.run/todos.json` keeps the last good board and shows `atlas: todos.json is corrupt|unreadable, showing the last good board` (`mod/data/todos.ts`, `mod/register.ts`). A missing file is still an empty board.
- `/atlas-core` report (`mod/core-row.ts`, `mod/data/core.ts`): one finding counts once, by its latest entry. The line reads `VERDICTS  <n> findings: <v> verified, <r> refuted, <o> open  |  <c> claims this run, <u> unchecked`. Entries without `id` or `title` fall back to `batch` and `claim`. The report shows at most 12 verdict rows (refuted and open first), 3 unchecked rows and 8 worker rows, then `... N more`. On this repo's ledger the report was about 580 lines (estimate) and is now 26 lines (measured).
- Completion gate condition (r), done claim: a reply whose header phase is `done` is blocked while a dispatched subagent runs or a todo is open, with or without a code change (`hooks/completion_gate_core.py`). Off switch `ATLAS_GATE_DONE=off`; contract switch `doneClaim` in `contracts/operating-contract.json`; control knob in `scripts/atlas_control.py`. `scripts/turn_scoring.py` scores the header with the contract pattern on the first line of the final reply. Scorecard probes updated in `scripts/scorecard/probe_gates.py`.
- `hooks/fallow_gate.py` on Python 3.15: the hand-written JSON scanner context lacked `array_hook`, so the Bash prefilter never skipped. It does now.
- `scripts/doctor_layout.py` no longer treats a git work tree's own `.atlas`, anything git tracks, or `.atlas/wt/` as stray. It had moved a worktree's 1133 tracked files to the archive.

### Added

- `atlas_doctor.py` checks `source-checkout-stale` (warn) and `operating-contract` (fail).
- Doctor skill references: a new section in `skills/atlas-doctor/references/display-checks.md` ("Mod surfaces missing or empty") and a new `skills/atlas-doctor/references/repair-lessons.md`.
- Tests: `mod/register-clear.test.ts` and `mod/register-faults.test.ts`, plus cases in the existing mod, gate, doctor and turn-scoring tests.

### Changed

- Tests made portable or isolated, with no behaviour change: BSD `sed -i` in `hooks/test_completion_gate.py`, the real settings read in `hooks/test_bash_advisor_more.py`, `PYTEST_CURRENT_TEST` assumptions in `scripts/test_atlas_git.py` and `scripts/test_atlas_mux.py`, and six mod tests (a timezone-dependent golden input, stale assertions after the 17.4.0 redesign, a missing contract in the test boot, a read-only `Date.now`).

### Known limits

- These fixes are verified against the mod test kit and the Python suites. The live terminal render after `/clear` has not been observed yet.
- Native subagent rows at the bottom of the terminal are drawn by the host and cannot be restyled.
- Gate (n) still blocks once per session and fails open.

## 17.4.0 - 2026-11-10

Terminal UI redesign. The 17.3.0 display showed task progress three times, gate results three times and unlabelled jargon, and the Claude Code band and the omp panel had drifted apart twice. Spec: `docs/specs/2026-11-10_atlas-terminal-ui.md`. Audit: `docs/audits/2026-11-10_atlas-terminal-ui-redesign.md`.

### Changed

- Band and omp mission panel: one shared layout module (`mod/mission-layout.ts`) now produces the rows, and `mod/band.tsx` (Claude Code) and `omp/mission-panel.ts` (omp) only paint them, so both print the same text. One golden, `contracts/band-golden.ts`, asserts that on both.
- Header row shows `N of M tasks` with a thin bar (green when complete) and the elapsed clock while running. The stepper reads `✓ done ─ ⠋ current ─ ○ next`; names shorten to three letters and then to marks when the width is tight, and the current step keeps its name.
- Worker rows say what each worker is doing in plain words: `running`, `thinking`, `starting`, `waiting`, `failed`, `finished`. Failed and waiting workers sort first, and a finished worker stays for 15 seconds. The newest channel message takes one row, and a `checks` footer lists the gates once.
- Idle core row has labelled groups (`contract`, `verdicts`, `offload`, `route`) instead of `CONTRACT hdr 2/2 ev 7/7` codes. Evidence joins the contract group only when the row has room, at about 123 columns and up. Below 80 columns the band is one line.
- Claude Code HUD: the Subagents block is gone, because the band's worker rows show the same agents with more detail. omp draws its own subagent block, which Atlas does not control.
- Sidebar: a tab bar with the active tab accented, where the gates tab carries the failing count, and a vertical route list with the current phase's items nested under it. The other sidebar views and the board panel use the Catppuccin Mocha tones, and the omp board panel matches the Claude Code one.
- Turn-complete toasts are plain sentences.
- Message row skips presence messages (join, leave, exit, merge), so the newest row no longer reads `explorer-a843 -> all joined`.
- Header task count falls back to the board rows when the route total is 0, so a dispatch-only board shows its count instead of none. The sidebar route view lists rows with no phase under the current phase instead of `nothing planned`, and the omp todo summary uses the same count.
- Worker names: a plain Agent call carries no name, so the band showed the role. A `<slug>: ` prefix on the Agent description now names the worker, and two workers with the same role show their task slugs.
- Sidebar team summary counts failed workers and leaves out zero counts.
- `atlas_doctor.py`: failures and warnings first with wrapped details, one line for passing checks, one line for checks that do not apply, then a verdict line. Colour appears only on a terminal and never when `NO_COLOR` is set.

### Removed

- The gradient title bar, the per-phase hues, the per-worker faces and the sparkline with no label. Violet is the one accent and marks what is happening now; green, amber and red always come with a word.

### Tests

- New or changed: `mod/mission-layout` and `mod/band*.test.ts`, `mod/band-golden.test.ts` and `omp/mission-panel-golden.test.ts` (shared golden), `mod/core-row.test.ts` and `omp/core-row.test.ts`, `mod/notify.test.ts`, the `mod/pane/sidebar*.test.ts` files, `omp/channel-view.test.ts`, `omp/todo-panel.test.ts` and `scripts/test_atlas_doctor.py`. `bun test mod omp` ends at 1720 pass and 2 fail; the 2 are `omp/gen-agents.test.ts` (`replaceTabs` is not exported by the installed `@oh-my-pi/pi-tui`), which fail the same way on 17.3.0.

## 17.3.0 - 2026-11-10

Usage review and terminal UI pass. Telemetry is too thin to rank anything (2026-W45: 1 submission, below the 3-install publish threshold; 2026-W44: 0), so every item below comes from a measured live Claude Code session, a hook replay of that session, or the live gate and doctor output. Audit: `docs/audits/2026-11-10_atlas-usage-and-ui.md`.

### Fixed

- Completion gate: the `LEDGER | 3/5` example inside the Atlas output style (stored in the transcript as an `output_style_instructions` attachment) no longer counts as the run's ledger. It used to report 2 phantom open todos for (i) and satisfy the (k) plan check with no plan. Only assistant messages and plain text lines are read now.
- Gate (o) hint: it names only the missing phases (`scaffold --phases implement,verify`) and says never to tick a phase to satisfy the check. In the live run the old hint led the model to scaffold six phases and mark research through validate complete for a two-line task.
- `atlas_finding.py`: `verified_by` defaults to the caller (`--by`, else `$ATLAS_WORKER_NAME`, else `lead`), not `atlas:verifier`. A lead recording its own check was labelled as an independent verifier. The verifier agent prompts (Claude Code and omp) now pass `--by atlas:verifier`.
- Gates view (`atlas_gates.py`, the sidebar "core" count): native Bash, Read, Grep and Glob calls are not routing misses when lean-ctx is not configured for the project, because native tools are then the only route. The live session showed 5 such false failures.
- `bash_advisor.py`: `env | grep PATTERN` is no longer flagged as a full environment dump. It is still flagged for `grep -v`/`-L`, a pattern naming a secret (token, secret, pass, key, auth, cred), an empty grep or `||`.

### Changed

- Band rail (Claude Code `mod/band.tsx`, omp `omp/mission-panel.ts`, shared goldens in `contracts/band-golden.ts`): picks the widest form that fits, full names, then three-letter names, then marks only. At 92 columns it used to drop to marks (`✓ ▶ ✓ ▶ ✓ ▶ IMPLEMENT ▶ · ▶ ·`) although the full rail fits.
- Sidebar route view: the rail keeps the current phase's name when the full rail does not fit (inner width 44 and 54 used to show glyphs only); `done` marks every phase complete; an empty phase says `nothing in <phase> · N open in other phases` or `all N done` instead of `nothing planned`.
- Turn-complete toasts: one merged toast per turn (`first  (+N: rest)`, capped at 100 characters) instead of one per change, so a busy turn no longer floods the host notice area.
- `atlas_doctor.py`: prints FAIL, then WARN, then PASS, folds not-applicable checks into one SKIP line, and ends with a verdict and counts (`HEALTHY - atlas (20 pass, 5 warn, 0 fail, 10 n/a)`). `--verbose` lists every line. Output in this repo went from 36 lines to 27.

### Tests

- New or changed: `hooks/test_completion_gate.py` (style-attachment ledger, assistant ledger, plan check, (o) hint), `scripts/test_atlas_finding.py` (writer default, verifier prompts), `hooks/test_atlas_gates.py` (no lean-ctx), `hooks/test_bash_advisor_more.py` (filtered env), `scripts/test_atlas_doctor.py` (report render), `mod/band-golden.test.ts` and `omp/mission-panel-golden.test.ts` (rail tiers at 92, 56, 40 columns), `mod/pane/sidebar-route.test.ts`, `mod/notify.test.ts`. Each new test failed on the old code.

## 17.2.0 - 2026-11-06

Reliability pass: mutation-hardened tests for the files 17.1.0 left at baseline, product bugs fixed along the way, and test runs that no longer leak temp dirs. Audit: `docs/audits/2026-11-06_atlas-reliability.md`.

### Fixed

- Python: dashboard plugin-cache script glob never matched (`597b7a2`); session boot language ties rank by name (`4e69871`); selffix dirty-file parse and snapshot without a repo (`b34fccc`); `make_fx` float frame index (`663af9a`); plugin-health survives an undecodable manifest and ignores boolean counts (`3447807`, `2c158ad`); irc bus tolerates undecodable log bytes, an empty dir, and takes the say/DONE channel from `members.json` (`f38065b`); irc early check matches the pytest command token, not any command containing "pytest" (`cbcb758`); dash irc name check uses `fullmatch` (`2f0ca50`); docs `_slugify` strips edge underscores (`06adfab`); panefeed initialises `dirty` and the clock (`a6a18c8`); security version key ranks a pre-release below its release (`350b79e`); report gate `git_changed` ignores empty `-z` fields (`c3c6bd6`); `probe_herd` skips blank `ps` lines (`345a49a`); `run_changed_paths` returns `[]` when the db read fails (`862dad2`); dispatch-wave window start is pinned after a long gap (`c87838c`).
- Dashboard: agent menu and inspector replace fixes (`593afb1`); gateway pane port (`fd4a9f5`); a future-stamped integrations cache entry is stale (`5f2841d`); overview no longer calls `appendChild(null)` without weekly KPIs (`582c51e`); projects, health, activity and improve pages ignore responses that arrive after destroy (`e5e5a63`, `d563c82`, `65f17dc`, `78018be`); channel lens keeps a second pick made during a refresh (`d3fb761`); model picker treats a null search as no filter (`4804754`); `presenceWord` ignores inherited keys (`31f94ba`); agents list sorts channel-less agents last (`ed3c8e7`); dead code removed (`084101e`).
- omp: `proc.ts` kill timer captures real timers and tolerates handles without `unref` (`ef40aec`).
- `scripts/atlas_mutate.py`: TypeScript/JavaScript mutants are placed by code point, not UTF-16 offset, so files with emoji before a site (e.g. `omp/usage-statusline.ts`) are mutated at the right operator.

### Tests

- Mutation score, same seed (1105): 66 remaining Python files 411/647 (63.5%) -> 572/647 (88.4%); 26 remaining TS/JS files 99/258 (38.4%) -> 250/258 (96.9%); 69-file TS/JS sample at max 20, 845/1308 (64.6%) -> 1153/1308 (88.1%). Further files raised in `e8107f9`, `4bacf2c`, `ad9a94f`; `ffb2f52` lets the gitignore contract test pass inside the symlinked mutation mirror.
- pytest and bun each run in a private `TMPDIR` removed at exit (`2eba5f4`, `e67076d`); a long run used to leave about 159,000 temp dirs (about 26G). omp tests no longer leak hook children (`7a6ad25`). Tests no longer depend on order, real `HOME`, git identity or leaked env vars.
- Totals: pytest 8451 passed, 7 skipped, 0 failed; bun 3320 pass, 13 skip, 0 fail (also under `--randomize`); `tsc` 0 errors on both tsconfigs.

## 17.1.0 - 2026-11-05

atlas-prompt is rebuilt and checked by an independent judge; three new measurement tools; hardened tests; two mod bug fixes.

### Added

- `atlas-prompt` rebuilt: auto-invoked from its description (it was manual-only, so it never fired on its own), writes right-sized output, and every rewrite is checked by `scripts/atlas_prompt_judge.py` (49 tests). The judge runs a deterministic anchor check (paths, names, numbers and quoted text survive) and then a different model in a fresh context marks each goal KEPT, WEAKENED or DROPPED. It uses `codex` when installed (`claude` under Codex), and `ATLAS_PROMPT_JUDGE_CMD` overrides the choice. Evals ship under `skills/atlas-prompt/evals/` (16 rewrite cases, 22 trigger cases, `run_eval.py`). Measured in `docs/audits/2026-11-05_atlas-prompt-eval.md`: goals kept 52 of 68 -> 67 of 68, items nobody asked for added 169 -> 1, total words over all cases 10020 -> 1628, trigger recall 0 of 20 -> 30 of 30 with 0 false fires in 36 negative runs.
- `scripts/atlas_inventory.py`: maps every function, method, class, constant, type and interface in the plugin, plus hooks, skills, agents and mod files, to the test files that name it (`--tests`, `--json`, `--markdown`). First run in `docs/audits/2026-11-05_atlas-inventory.md`.
- `scripts/atlas_mutate.py` (19 tests): mutation testing for Python (AST) and TypeScript (compiler API), with a canary check, `--auto-plan`, and `--context DIR` for tests that read files above the plugin. Scores before and after in `docs/audits/2026-11-05_atlas-mutation.md` (TypeScript sample 64.6% -> 77.4% killed, Python sample 56.9% -> 71.8%).
- `scripts/atlas_parity_rig.py`: runs the hooks live on Claude Code, Codex and omp and compares what each harness does. Results in `docs/audits/2026-11-05_atlas-parity.md`.
- New tests: `mod/register-edges.test.ts`, `mod/runs.test.ts`, `omp/core-command.test.ts`, `omp/core-source.test.ts`, `omp/mission-panel.test.ts`, `omp/resolve-model.test.ts`, and the judge, inventory, mutate and parity-rig suites.

### Changed

- `atlas-prompt` is no longer a manual skill: 40 skills, 3 manual (`atlas-setup`, `atlas-tui`, `atlas-crew`), 37 auto-triggered. README, reference, `skill-finder`, `atlas-setup` and `atlas-orchestrate` docs are updated to match.
- Doctor reports no false "unhealthy" warnings under Codex and omp, (the Claude plugin-registry checks are skipped for a Codex load, and the `ATLAS_MANDATES=off` env check is skipped under omp, which sets it itself; details in `docs/audits/2026-11-05_atlas-parity.md`).
- Mod: `tsc` is clean against the Claude Code 2.1.318 types (`types/index.d.ts` and `mod/contract.ts` snapshot types synced; `mod/bun-preload.d.ts` added).
- Tests hardened across mod, omp and hooks after mutation runs found tests that passed for the wrong reason (delegation-prewarn subagent and `ATLAS_GATE=off` cases used a path that never counted as code). `bun test` from `plugins/atlas`: 1298 pass, 13 skip, 0 fail. The host kit (`claude plugin test .`) runs 592 pass; the 184 bun-only files do not load there by design.

### Fixed

- Mod: a parked worker no longer crashes the team side pane (`STATE_LOOK` had no `parked` entry in `sidebar-team.tsx`).
- Mod: the core pane no longer cuts the verdict "needs evidence" to fit a fixed column (`sidebar-core.tsx`).
- Mod: the sprite API test no longer times out under `claude plugin test`.

## 17.0.1 - 2026-11-05

Telemetry now has a live receiver.

### Changed

- Anonymous telemetry sends to the live endpoint: `contracts/analytics-schema.json` `endpoint` is `https://atlas-telemetry.vercel.app/api/ingest` (a Vercel project with a private Blob store). Weekly counters from installs with telemetry on are posted there once the week has ended; nothing changes for opt-outs (`DO_NOT_TRACK=1`, `ATLAS_ANALYTICS=off`, `atlas_analytics.py disable`), and CI and pytest runs still never send.
- The weekly `telemetry-report` workflow uses the repository variable `ATLAS_TELEMETRY_URL` when set and otherwise derives the base URL from the schema endpoint (trailing `/api/ingest` stripped). It also runs on a push to `main` that touches the schema or the workflow, so the report refreshes when the endpoint changes.
- Tests: the shipped-endpoint assertion now pins the live URL and `valid_endpoint()`; a new test shows `send --auto` is suppressed under pytest even with the shipped endpoint (no socket is opened).
- The CI test-order fixes from 17.0.0 (bun tests that failed in CI) are listed under 17.0.0.

## 17.0.0 - 2026-11-05

Major release: one skill and three agents are removed, and anonymous telemetry is now on by default.

### Breaking

- Skill `atlas-simplify` is removed (41 skills become 40). Run `atlas-refactor` with no target (or `base:<ref>`) for the same three-reviewer pass over a fresh diff.
- Agents `atlas:schema-inventory`, `atlas:rls-privilege-audit` and `atlas:naming-glossary-audit` are removed (14 agents become 11). Use `atlas:db-prober` with `MODE: inventory`, `MODE: privileges` or `MODE: naming`.
- Anonymous telemetry is on by default (counters only: no ids, prompts, code or paths). Turn it off with `DO_NOT_TRACK=1`, `ATLAS_ANALYTICS=off` or `python3 plugins/atlas/scripts/atlas_analytics.py disable`; what is collected and never collected is in `references/telemetry.md`.
- The root command `bun test plugins/atlas/omp` no longer loads (bun reads `bunfig.toml` from the current directory only); use `cd plugins/atlas/omp && bun test` or `cd plugins/atlas && bun test omp mod`.

### Added

- Codex CLI parity for skills and hooks. `.codex-plugin/plugin.json` (same name, version, description and keywords as `.claude-plugin/plugin.json`; `skills` points at the shared `./skills/`), `.agents/plugins/marketplace.json` at the repo root (atlas only), and `hooks/hooks.codex.json`, which is generated from `hooks.json` by `scripts/gen_codex_hooks.py` (Codex rejects unknown top-level keys and drops the whole file).
- `scripts/atlas_harness.py`: one `detect_harness(payload, env)` (same rules as `atlas_analytics.detect_harness`; tests check they agree) and `codex_safe_decision` / `codex_safe_output`. Codex rejects PreToolUse `permissionDecision: "ask"`, so under Codex every ask becomes a deny with the same reason plus "re-run after confirming with the user". `git_guard.py`, `event_dispatch.py` (merged output) and `atlas_git.py check` route through it; Claude Code and omp output is unchanged.
- `hooks/test_codex_parity.py` (16 tests): manifest and marketplace agreement, manifest paths, hook commands resolving under Claude and Codex environments, no ask under a Codex payload, ask unchanged under a Claude payload. `scripts/check_versions.py` also compares the Codex manifest version.
- Verified with Codex CLI 0.166.0 and a throwaway `CODEX_HOME`: `codex plugin marketplace add /home/user/tt` and `codex plugin add atlas@tech-tools` succeed; the app-server `hooks/list` reports 14 hooks and the rendered prompt input lists 41 atlas skills (counted before the atlas-simplify merge; 40 now).

- Telemetry wiring: every family in `contracts/analytics-schema.json` is now recorded at its real call site under Claude Code, omp and Codex. `hooks/event_dispatch.py` records `dispatch.<event>.ms.<bucket>` once per dispatch, `hook.<name>.slow` for one hook over `SLOW_HOOK_MS` (1000 ms) and `hook.<name>.fault` for a hook that raises, exits with a code other than 0 or 2, or runs out of its slice; `prompt_optimizer` records `skill.<dir>` when a prompt starts with `/atlas:<skill>` or `/<skill>` naming a shipped skill. Session boot calls `on_session_start` once per session start (not on compaction). The completion gate records `gate.pass` on an allowed Stop (and `gate.m.block` for the unflagged-run delegation block). `atlas_mux wait` records `team.outcome.<done|failed|timeout>` and `team.wall.<bucket>`.
- First-run telemetry notice reaches the user in all three harnesses: the SessionStart `systemMessage` under Claude Code and Codex (Codex shows a SessionStart `systemMessage` as a warning in the hook output), and a `ctx.ui.notify` toast from the omp hook bridge (`parseHookOutput` now keeps `systemMessage`; shown once per session, skipped without a UI).
- `ATLAS_ANALYTICS` is a settings knob (Session automation, `on`/`off`, default `on`) that round-trips through `~/.atlas/settings.json` like the others; its description names `DO_NOT_TRACK` and `atlas_analytics.py disable`.
- `scripts/atlas_analytics_hot.py`: stdlib-only counter writer for the per-event hooks (same opt-out rules as the client, pinned by test). Importing the full client costs milliseconds; with it the telemetry adds no measurable hook latency (A/B p50 within 1.5 ms, see the tests and `references/telemetry.md`).
- `references/telemetry.md`: the telemetry page (default on, every family with its purpose, what is never collected, the nonce and no install id, the 3-install publish threshold, where reports land, all four opt-outs, preview and prove, and the hosting-platform log caveat). The README "Analytics (opt-in)" section is now "Telemetry".
- Tests: `hooks/test_telemetry_wiring.py` (real hook commands in an isolated `ATLAS_HOME`), `scripts/test_analytics_contract.py` (`telemetry/allowed-keys.json` equals the client output; every family has a call site; hot writer parity), additions to the gate, mux, control and omp bridge tests.

### Changed

- Hook latency, output byte-identical (p50, 30 runs, 2 before and 3 after; this A/B started from the state after the lazy-import work under Fixed, so its SessionStart start point of 130.5 ms is not the 16.12.0 baseline of about 155 ms): SessionStart `session_boot.py` 130.5 to 57.0 ms (the lead-channel open now runs in-process instead of a second interpreter, and the lead pid comes from `/proc` with `ps` as fallback), PreToolUse Bash `event_dispatch.py` plus `fallow_gate.py` 60.5 to 46.8 ms, Stop `completion_gate.py` 40.0 to 36.4 and `stop_tail.py` 57.1 to 53.6, other event_dispatch cells 3 to 16 ms lower. `scripts/atlas_lazyre.py` (`lre`) defers module-level `re.compile` in the hook-path modules until first use. `fallow_gate.py` exits before importing `atlas_env`, `json` or `atlas_hook_guard` when the payload is well-formed and its command holds no `git` (about 7 ms against 19); a malformed payload, a non-string field or any command containing `git` (commit, push, merge, rebase, cherry-pick, am, `bash -c`, `sh -c`, escaped spellings) still runs the full gate. No cache was added: the remaining session_boot probe is one `git symbolic-ref`, so nothing can go stale.
- Team seats: a scope-matrix member may carry a `seat` label, so one cell can hold two seats of one role (names stay `<role>-<4hex>`; `atlas_mux` brief, task-file addressing as `role-seat`, and per-seat models on the claude harness; omp and codex keep resolving tiers from the role). `db-audit` has its haiku inventory seat back beside the sonnet privileges seat; the matrix test now requires a seat to pin its own model only when labelled. `mod/data/core.ts` carries the label (`Seat.seat`, `routesOf` filters by it).
- Fixed: `atlas_scope.gates_armed` now treats `$TMPDIR`, `$TEMP` and `$TMP` as scratch like `is_scratch_path` does, so the full suite passes with HOME and TMPDIR relocated outside `/tmp` (two failures before: `test_tmp_false_even_with_marker`, `test_scratch_root_project_without_docs_stays_unarmed`).
- Tests: `hooks/test_hook_perf.py` pins the allow, context, ask and deny verdicts, the fallow prefilter cases, no eager module-level regex in the hook modules, and the in-process channel open.
- Agents: 14 became 11. BREAKING: `atlas:schema-inventory`, `atlas:rls-privilege-audit` and `atlas:naming-glossary-audit` are removed; use `atlas:db-prober` with `MODE: inventory`, `MODE: privileges` or `MODE: naming` (plus the existing `probe`). `db-prober` is now sonnet/medium (`tier_allow` haiku, sonnet, opus; `effort_allow` low, medium, high), so every `db` and `db-audit` matrix seat is `db-prober` at medium effort with `count` per mode (the inventory-only `db-audit/low` seat stays haiku; the other inventory seats now run on sonnet). `atlas-db-audit` dispatches `db-prober` for steps 1, 3 and 4 (naming no longer goes to `explorer`).
- Agent prompts: shared boilerplate (siblings and board notes, the report template, tool routing, claude-mem notes, grounding) moved to `references/agent-common.md`, read on demand; each agent keeps the up-front `ToolSearch` select, the lean-ctx fallback, the no-dispatch rule and the report field names inline. The `docs/lessons` contract moved from `docs-curator` to `references/docs-lessons-contract.md`. All descriptions rewritten (what, when, distinct from siblings). Measured with the bench agents section: total prompt tokens 21,337 to 13,226, lines repeated in 5 or more agents 7,440 to 3,260 tokens, median prompt 1,311 to 1,023, descriptions 1,015 to 596.
- Hook reason classes: `git_guard` and `edit_read_nudge` now record `hook.<hook>.<decision>.<reason>` (reason from the closed schema enum: `protected`, `force`, `pr`, `branch`, `worktree`, `unread`, `other`). `atlas_git.check_action` returns a `reason_class` on every ask or deny; the hook records it once per verdict through `atlas_analytics_hot`, as the decision actually emitted (a Codex ask is counted as `deny`). No free text, no new latency on the allow path. The pattern is removed from `KNOWN_UNWIRED` in the contract test.
- Analytics is described as on by default everywhere (README, root README outbound-traffic note, `atlas-setup` step 10, and the remaining "opt-in" code comments).
- Skills: the TOOLS and NON-INTERACTIVE blocks now live once, in the dispatch spec template of `atlas-orchestrate/references/subagent-kit.md` (see its "Shared TOOLS and NON-INTERACTIVE blocks" section). The three `atlas-refactor` reviewer personas, `atlas-explain/references/trace-dispatch.md`, `atlas-plan/references/handoff.md` (TOOLS only), `atlas-sweep/references/personas/feedback-analyst.md` and `atlas-compound/SKILL.md` (NON-INTERACTIVE only) carry `{{TOOLS_BLOCK}}` / `{{NON_INTERACTIVE}}` placeholder lines, and each dispatcher step inlines the blocks into the prompt, so the dispatched agent still gets every rule before its first tool call. Persona files shrank from 4,022 to 3,295 tokens in total; duplicated-line tokens across skill files fell from 3,302 to 2,777.
- Tests: `scripts/test_skill_agent_conformance.py` `TestSharedDispatchBlocks` fails if any skill file outside the kit contains the TOOLS/NON-INTERACTIVE block text, if the kit stops holding each block once, or if a placeholder has no dispatcher step naming the kit section.
- Skills: `atlas-ux-test`, `atlas-doctor` and `atlas-setup` bodies split, with each moved procedure loaded at its own step (body tokens 3,281 to 2,593, 3,498 to 2,234, 3,500 to 2,909). `atlas-ux-test`: phase 0 steps 0a and 0b moved into `references/discovery.md`. `atlas-doctor`: miner details and the reply-quality loop moved to `references/mine-details.md`, the lesson refresh procedure to `references/refresh-lessons.md`, the display-check table reduced to ids (the full table was already in `references/display-checks.md`). `atlas-setup`: onboarding steps 7 and 10 moved to `references/onboard-steps.md`, the duplicate "First move" section removed.
- Skills: `atlas-db-audit` `when_to_use` now says read-only, report only, never implementation, and no longer lists the bare words "database audit"; routing on the untouched held-out set is unchanged (top-1 0.95, false triggers 0.0).

### Codex tool mapping, SessionEnd budget and agents

- Codex hook payloads use Codex tool names (codex-rs rust-v0.166.0 `core/src/tools`): the shell tool is already `Bash` with `{"command"}` and MCP tools keep `mcp__<server>__<tool>`, but edits arrive as `apply_patch` (`{"command": <patch text>}`), sub-agents as `spawn_agent` (`{"message", "agent_type"}`) and the plan tool as `update_plan`. Codex matches `Write` and `Edit` against `apply_patch` and `Agent` against `spawn_agent` as matcher aliases, but never changes `tool_name` in the payload. `scripts/atlas_harness.py` (`expand_tool_payloads`, `normalize_tool_payload`) is now the one place that rewrites them to the Claude shape (Write or Edit with `file_path` per patched file, Agent with `subagent_type` and `prompt`, TodoWrite with `todos`), so every hook keeps its Claude logic. `event_dispatch.py` expands before selecting hooks (a multi-file patch runs the hooks once per file and drops a hook's `updatedInput`), and `atlas_hook_guard.load_payload` does the same for hooks that run directly (`format_after_edit.py` formats every patched file). Codex has no Read, Grep or Glob tool, so the read-side nudges and tripwire legs only see MCP reads such as `ctx_read`.
- `scripts/gen_codex_hooks.py` (new, repo root) generates `hooks/hooks.codex.json` from `hooks.json`: drops `modules`, rewrites tool matchers to Codex names (`Edit|apply_patch|Write`, `Agent|spawn_agent`, `update_plan`, `mcp__.*`; anchors regex matchers because Codex uses an unanchored `is_match`), drops tools Codex lacks, and writes the SessionEnd timeout as 3 s. `--check` exits 1 when the committed file is stale; a contract test runs it.
- `ingest_session.py`: a SessionEnd hook hands the whole job to a detached copy of itself and returns at once (Codex kills SessionEnd hooks at 3 s and warned about the 60 s timeout; Claude Code simply stops waiting for the ingest). `ATLAS_INGEST_SYNC=1` keeps it inline. Other events are unchanged.
- `scripts/atlas_codex_agents.py` (new): converts `agents/*.md` into Codex custom agent files `atlas-<name>.toml` (`name`, `description`, `developer_instructions`, `model_reasoning_effort`; the shape `parse_agent_role_file_contents` accepts) in a target directory, default `./.codex/agents`, never inside the plugin. `--plugin-root` fills in `${CLAUDE_PLUGIN_ROOT}`. The dispatch hooks map `agent_type: atlas-<name>` back to `atlas:<name>`. Loaded by the real Codex CLI 0.166.0: all 14 roles appear in the rendered prompt input (counted before the agent merge; 11 roles now).
- `programmer` gets a Codex manifest (`skills` only) and a place in `.agents/plugins/marketplace.json`; `codex plugin add programmer@tech-tools` installs it and `skills/list` shows `programmer:principles` and `programmer:review`. `armada` stays Claude-only (see `docs/architecture/atlas-harness-parity.md`).
- Tests: `hooks/test_codex_parity.py` grew to 40 tests (normalization, matchers, generator equality, verdict parity of Codex and Claude payloads, SessionEnd detach, agent files, other plugins).

### Known Codex gaps

- Codex has no Read, Grep or Glob tool; reads go through the shell, so the read-before-edit nudge only counts MCP reads. A live hook run inside a Codex model turn was not exercised (no login).
- Hooks must be trusted in Codex (`/hooks`); agents are installed per project or user with `atlas_codex_agents.py` (a plugin cannot ship them).
- The `programmer` scan-on-edit hook reads `tool_input.file_path`, which `apply_patch` does not carry, so it is a no-op under Codex.

### Fixed

- Every test suite now loads from every documented command. `plugins/atlas/bunfig.toml` preloads `omp/test-omp-stubs.ts` (the oh-my-pi host module stand-ins) and the new `mod/test-shim.ts`, so `cd plugins/atlas && bun test` goes from 499 pass / 52 fail to 1125 pass / 13 skip / 0 fail, and the 458 Claude Code mod tests run under bun for the first time. `claude-code/testing` and `claude-code` are host-provided modules with no npm package; `mod/test-shim.ts` is a shim for the surface the tests use (describe/expect/test, atom/read/update), and the 9 engine-driven tests in `mod/register-sidebar.test.ts` stay host-only (`claude plugin test plugins/atlas`, which also passes all 458 mod tests). The old root command `bun test plugins/atlas/omp` cannot load the preloads (bun reads `bunfig.toml` from the current directory only); omp/README.md and the root README now give `cd plugins/atlas/omp && bun test` and `cd plugins/atlas && bun test omp mod`.
- CI: new `atlas-bun` job in `tests.yml` runs `bun test omp mod` on pull requests and pushes; the `full` job runs `bun test` from `plugins/atlas` (omp, mod and colony) instead of omp only.
- Hook start-up cost (`bench.py` from the feature measurement, same machine, median of runs; baseline noise was 2.8 ms median, 37.5 ms worst cell): `todo_capture` no longer imports `atlas_todo` until a TodoWrite/Task event or an atlas dispatch needs it, `atlas_rig` imports `urllib.request` only inside its health probe, and `prompt_decision`/`prompt_optimizer_core` import urllib on first use. PostToolUse:Bash p50 51 -> 39-42 ms, SessionStart p50 155 -> 129-139 ms (intermediate; the final value is 57 ms, see Changed), UserPromptSubmit p50 60 -> 38 ms. Hook output is unchanged. Tests: `hooks/test_hook_lazy_imports.py` (fresh interpreters, assert on `sys.modules`).
- SessionStart in a repo with no `docs/` tree prints one scaffold notice instead of two (the 23-path gap list plus the "docs SSOT absent" line): `docs SSOT absent: project not scaffolded (missing 23: 10 docs/, 9 .atlas/, 4 root files) - run the atlas-setup skill ...`. additionalContext 1657 -> 1200 chars. A repo that has `docs/` keeps the full gap list. The telemetry first-run notice is untouched.
- `atlas_doctor.py --update-check` (run detached from session_boot) no longer records a `FileNotFoundError` hook fault when `installed_plugins.json` or `known_marketplaces.json` is missing or malformed; a missing registry means nothing to compare. Scorecard `hook_faults_on_valid_payloads` 1 -> 0.
- `--help` works on every CLI script (48 of 48 exit 0 with a usage screen, was 47 and 42): `atlas_seats.py` exited 2, and `asset_audit.py`, `atlas_codex_contract.py`, `discover_capabilities.py`, `tool_routing.py` ran their default action with `--help` as an argument (`session_ingest.py` printed its docstring without a usage line). Argument handling is otherwise unchanged. `scripts/test_cli_help.py` now sweeps every script with a `__main__` guard.
- Scorecard probes now score what the hooks decide (`scripts/scorecard/probe_gates.py`, `probe_mesh.py`): the dispatch-spec probe uses one session per case with the one-shot first-offense advisory spent (a shared session read the first spec offense as an allow), builds truly empty blocks (the old replace was a no-op), and the recall probe expects a deny for a foreign `evil_mcp-search` server (the hook anchors the server name). The IRC probe's fake panes recorded only `- from` lines, but drained notes are `<board-message>` blocks: human loss 30 -> 0 of 30, agent loss 40 -> 0 of 40, delivery p50 271 ms, checked on real tmux 3.4. Gate probes 103 -> 104 of 104, decoys 4 -> 5 of 5, empty blocks 5 -> 6 of 6. Tests: `GateProbeAgreementTests`, `IrcProbeReceiptTests`, `HookPathMatchesSpecCheckTest`.
- Bun tests no longer depend on file or test order (found by the `full` CI job and `bun test --randomize`): the terminal page builds no live cards after `destroy()` (its xterm load could outlive it and leave a 5 s no-frame timer that fired in a later test file), `registerNotify` keeps its last-snapshot baseline per registration instead of per module, `omp/plugin-path.test.ts` uses a fresh cache dir per test, and `bunfig.toml` preloads `scripts/dashboard_ui/js/test-dom-baseline.js` so dashboard modules that touch `window`/`document` on import load in any file order.

### Skills

- **Breaking: `atlas-simplify` is removed; use `atlas-refactor`.** Run `atlas-refactor` with no target (or `base:<ref>`) for the same three-reviewer, behavior-preserving pass over a fresh diff. The diff procedure, the three personas and the apply-and-verify rules moved intact to `skills/atlas-refactor/references/diff-pass.md`, `references/personas/` and `references/diff-pass-apply-and-verify.md`; `atlas-autopilot`, `atlas-worktree`, the skill finder, the manual-vs-auto map, the README and the reference doc now name `atlas-refactor`. Skill count 41 -> 40 (4 manual, 36 auto); `telemetry/allowed-keys.json` regenerated (`skill.atlas-simplify` gone).
- Frontmatter rewritten for 39 skills (all except `atlas-db-audit`, which another change owns): third-person `description` with a literal `Use when`, sibling hand-offs named (alerts to `atlas-security`, one job or PR to `atlas-run-watch`, whole-app personas to `atlas-ux-test`, reversible picks to `atlas-plan`), and `when_to_use` cut to distinct trigger phrases. Always-loaded description tokens 2,214 -> 1,996 (chars/4); with `when_to_use` and name 3,608 -> 2,983 after the later trims in this release (2,957 in the first measurement; the 4 manual skills are not model-listed).
- Duplicate reference files removed: `atlas-loop/references/docs-ssot.md` (a drifted copy of the `atlas-orchestrate` one; callers now point at the orchestrate copy), `atlas-setup/references/self-telemetry.md` (copy of `atlas-audit/references/self-telemetry.md`) and the `atlas-setup/references/graphify-wiring.md` pointer stub. Duplicated-line tokens across skills 13,331 -> 3,302; what remains is the injected Operating Contract preamble and subagent persona blocks that must be inline.
- `## Contents` lists added to the six SKILL.md files over 150 lines (`atlas-doctor`, `atlas-setup`, `atlas-ux-test`, `atlas-wiki`, `atlas-prompt`, `atlas-worktree`); `atlas-setup` body trimmed under its 14,000 B budget.
- Kept separate after a content check (no shared instructions): `atlas-crew` (pre-executed shell entry that is manual-only, 0 listing cost) vs `atlas-orchestrate`; `atlas-audit` SELF mode vs `atlas-doctor`; `atlas-status` vs `atlas-pulse`; `atlas-resolve-pr-feedback` vs `atlas-run-watch`; `atlas-dogfood` vs `atlas-ux-test`; `atlas-brainstorm` vs `atlas-plan`.

## 16.12.0 - 2026-11-03

### Added

- `scripts/atlas_git.py`, the git policy behind the new hygiene rules. `protected` lists protected branches (the repo default branch, a production branch, `main`/`master`/`production`/`release/*`, and branches GitHub reports as protected; `protected --refresh` re-reads the GitHub protected-branch cache). The policy caps local branches at 8 and linked worktrees at 4 (`max_branches`, `max_worktrees` in `.atlas/git-policy.json`). `clean` removes merged or idle worktrees and merged branches; remote branches are only deleted with `--remote`, and only agent-made merged ones. `branch <slug>` creates a feature branch, `check` returns allow/ask/deny for an action, and `allow` records a grant that needs the user's own words.
- `hooks/git_guard.py`, a PreToolUse guard. Commit, merge and push on a protected branch are denied when other branches are active and asked otherwise; PR creation asks by default (`prs` policy: `ask`, `off`, `allow`); the branch and worktree caps are enforced; MCP GitHub writes and Agent worktree isolation are checked too. `ATLAS_GIT_GUARD=off` disables it. Wired in `hooks.json`, `contracts/hook-bridge.json` and the omp bridge list.
- `references/git-policy.md`, the policy reference the skills and agents now point to.
- `scripts/atlas_security.py` and the `atlas-security` skill: triage of Dependabot, code scanning and secret scanning alerts. The leaked value of a secret-scanning alert is never stored.
- `scripts/atlas_analytics.py` with `contracts/analytics-schema.json`: opt-in anonymous usage counters. Subcommands `status`, `explain`, `enable`, `disable`, `preview`, `prove`, `export`, `delete`, `send`. No endpoint ships by default and `send` refuses until one is configured, so nothing leaves the machine without opt-in. The completion gate records its counters through it when enabled.
- Session boot starts a detached local `atlas_git.py clean` in the background when the last clean is older than `auto_clean_hours` (never with `--remote`; `ATLAS_GIT_AUTOCLEAN=off` skips it) and prints one boot line when a branch or worktree cap is hit.
- `scripts/atlas_skillgraph.py` compiles each skill's `SKILL.md` (plus linked references) into a step graph: Skill, Step and Reference nodes joined by HAS_STEP, THEN and USES edges. Each step carries its file, line and exact quote, validated against the source. `check` fails on any push, PR, release, issue or API-write step with no consent step of the same action class earlier on the path. `contracts/skillgraph-allow.json` (empty) holds reasoned exceptions. `scripts/test_atlas_skillgraph.py` includes a conformance test over the shipped skills. Before and after: 21 remote steps in the shipped skills, 0 ungated, on both 77e9c403 and this tree. Limit: it proves a consent step exists earlier on the path, not that the agent obeys it; a step planted at the end of a skill that already states push/PR consent counts as gated (30 of 41 end plants caught, 41 of 41 plants before the first step). Inspired by the graph engineering approach (skills compiled into graphs so governance becomes a query).
- Tests: 134 test functions in the four new test files (`test_atlas_git.py`, `test_atlas_security.py`, `test_atlas_analytics.py`, `test_git_guard.py`) and 65 added to existing test files.
- Doctor check `clone-fresh` (after `version-sync`, WARN severity): compares the marketplace clone HEAD with `git ls-remote <origin> HEAD` (5 s timeout) and, when they differ, reads the published `plugin.json` from raw.githubusercontent.com (no fetch into the clone). A stale clone previously read as healthy because `version-sync` only compares against that same clone, so `claude plugin update atlas@tech-tools` answered "already at the latest version" after a release. The warning names the installed and published versions, the commands (`claude plugin marketplace update tech-tools`, `claude plugin update atlas@tech-tools`, restart) and, when auto-update is off (known_marketplaces.json or user settings `extraKnownMarketplaces`), the `/plugin` > Marketplaces > Enable auto-update toggle. Offline passes as `skipped: offline`; directory marketplaces, non-git clones and `--hook` runs are skipped. The check writes no settings.
- SessionStart shows `atlas X is published (installed Y): claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools` when a background probe found a newer version. The boot path adds no network call and no synchronous subprocess: it reads `$ATLAS_HOME/update-check.json` and, at most once per 24 h (`update-check-state.json`), starts `atlas_doctor.py --update-check` detached. `ATLAS_UPDATE_CHECK=off` disables both.
- The auto-update report in `clone-fresh` reads `extraKnownMarketplaces` autoUpdate from user, project and local settings (local wins) and says `auto-update disabled by environment` when `DISABLE_UPDATES`, `DISABLE_AUTOUPDATER` or `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` is set without `FORCE_AUTOUPDATE_PLUGINS`. The boot notice accepts only ASCII digits (at most 6 per part) and a marketplace name of at most 32 characters `[A-Za-z0-9._-]`, else it falls back to `tech-tools`.

### Changed

- `atlas_mux` team worktrees use branch `worker/<team>-<member>` in `.atlas/wt/`, matching `atlas_wt`. `reap` removes clean worktrees with no unique commits and leaves ones holding work for the lead to merge.
- `atlas_wt add` takes its base from the repo default branch when `--base` is not given and honors the worktree cap. `prune` also runs the policy clean.
- `atlas-ship` reuses an existing feature branch, creates one with `atlas_git.py branch` from any protected branch, and asks for push consent and PR consent separately. A yes to the push does not authorize a PR.
- Skill and agent text (orchestrate, worktree, review, setup, prototype, loop and the implementer/runner agents, including the omp copies) follow `references/git-policy.md`.
- `connector_credential_watch` now covers every `mcp__` tool (matcher `mcp__.*`) behind a cheap prefilter instead of a fixed server list.
- `format_after_edit` runs ruff or black on Python files only when the repo configures them, and passes `--no-cache` to ruff when the repo has no `.ruff_cache`.
- Session boot no longer scaffolds `docs/` in projects that `atlas-setup` has not onboarded.
- `bash_advisor` regexes run only when their required literals are present. On a 100k-character command, scorecard `bash_advisor_100k_ms` is 69.9/78.4 ms on 16.11.4 and 44.6/36.1 ms now (two runs each).
- The analytics opt-in boot notice is shorter (first-boot `additionalContext` 2183 -> 1996 bytes) and is still shown once per version.
- The PreToolUse dispatcher budget goes from 30 to 40 s and the `hooks.json` timeout from 35 to 45 s. These are worst-case caps only.
- README: the omp update steps now run `omp plugin marketplace update tech-tools` before `omp plugin upgrade atlas`. Verified on omp 18.16.0: `plugin upgrade` reads the cached catalog and stayed at 16.11.3 until the marketplace was refreshed.
- The branch/worktree cap message named a non-existent `max_branchs` key; it now names `max_branches` or `max_worktrees`.
- `bash_advisor` catches `rm -Rf`, `-fR` and `--` variants against root and home paths, and commands that print secrets (`cat .env`, bare `env`/`printenv`, `gh auth token`, `az` and `gcloud` token commands).
- The read-only SQL guard closes gaps: `UPDATE ... AS`, bare `DELETE`, `DROP TYPE` and `DROP OWNED`, `CALL`, `VACUUM FULL`, `REINDEX` and `EXEC sp_`.
- Completion gate (h) parses the Status column of a ROADMAP table by its header, and (f) is cleared only by `docs/CHANGELOG.md`, matching `docs_drift`.
- `docs_drift_watch` ignores cache timestamps in the future (clock reset).
- `nudge` ignores `.atlas/` paths.
- The prompt optimizer no longer treats a prompt that starts with a JSX or HTML tag as a harness event; only the harness tags are matched.
- The worker report gate no longer flags "0 remaining", "no failures" or "errors-free" as failures.
- The tripwire default `REPORT:` line now puts `STATUS:` first.

## 16.11.4 - 2026-11-03

### Changed

- The seat daemon (OpenRig) now starts on first use, not on every SessionStart. `session_boot` no longer runs seat backend detection (`node --version`) or spawns `atlas_seats.py ensure`; its herdr colony path runs behind `_boot_herdr_wanted`, which reproduces the old `backend()` decision through the shared `atlas_seats.decide_backend` with cached, subprocess-free probes (Node major cached in `node-major-cache.json`). `atlas_mux` spawn, spawn-team and `atlas_launch` go through `spawn_transport()`: when the seat transport is forced and the daemon is down it calls `atlas_seats.ensure_background()` (detached, never waited on) and that spawn runs on tmux; the next spawn uses seats once it is up. Measured boot (median of 10, fresh HOME, fake failing npm): 270-285 ms -> 241-245 ms, two interleaved runs against 16.11.3, warm node cache.
- A failed first-use ensure is remembered in `$ATLAS_HOME/seat-ensure-state.json` for 30 minutes, so a missing npm or network no longer re-runs `npm install @openrig/cli` (180 s timeout) on every start, and the `seat-status-cache.json.tmp` leftover is removed. A start in flight blocks a second launch for 240 s. `ATLAS_COLONY=off` and `ATLAS_HERDR_AUTOSTART=off` suppress the first-use start. The dashboard's explicit `herd/ensure` is unchanged.
- A single spawn that fell back to tmux records its transport in `.atlas/.run/runs/<run>.transport`; `status --run` and `kill --run` read it before the env-derived transport, so a forced-seats env still finds the tmux window.
- `_node_ok_cached` treats a node-major cache of the wrong JSON shape (`[]`, `null`, a number, a string) as a miss and rewrites it, instead of returning False forever.

## 16.11.3 - 2026-11-03

### Fixed

- `test_atlas_hook_guard` concurrency tests pin the `spawn` multiprocessing start method, so they no longer depend on the version-specific default (forkserver on Python 3.14 broke the full-suite CI job with `BrokenPipeError`).

## 16.11.2 - 2026-11-03

### Fixed

- `atlas_irc` history reads only the log tail, so polling no longer re-reads the whole log.
- `atlas_irc` cursor writes use a unique temp file per writer, fixing a crash with concurrent writers.
- Dashboard self-heal no longer loops with exec between two broken installs.
- The `atlas_selffix` column allowlist survives `python -O`.
- `format_after_edit` does nothing when the cwd is the filesystem root.
- Omp: the lean-ctx bin path is quoted in the wrapped shell command.
- Omp: `matchGitCommit` matches the Python `bash_advisor` (newline, `--no-pager`, `--git-dir`, `env`, `sh -c`).
- Omp: edits from a subdirectory cwd are counted.
- Omp: the ingest dir is removed when the detached spawn fails.
- Omp: one bad hook matcher no longer drops all bridged hooks.
- Omp: `sed` in-place and `w` file forms are no longer denied as read-only.
- Omp: roman numerals past 39 render correctly.

### Changed

- Removed 6 unused functions.
- CI: a full test suite job runs on push to main, weekly and on manual dispatch.

## 16.11.1 - 2026-11-02

### Fixed

- Inline-edit deny (`dispatch_tripwire`) scopes the project to the payload `cwd`, not the hook process cwd; the footprint count uses the same scope.
- Omp `CLAUDE_MEM_SERVER` is anchored like the Python `recall_gate`, so a foreign server such as `mcp__evil__claude_mem_dump` no longer counts as a claude-mem call; the shared recall gate cases cover it.
- `recall_gate` anchors the claude-mem tool name.
- Hooks: fallow probe has a timeout and a negative cache; `eval` is seen as a shell wrapper; `rm` root variants are denied; a null prompt is normalised; a non-dict `tool_input` is normalised; `crew_worker` denies only a real `sleep` command word; `nudge` is silent when the DB has no tables yet.
- `atlas_irc` terminates torn log lines, reports body truncation and resolves the pytest runner.
- `atlas_irc` gateway writes its port file atomically (temp file, then `os.replace`) and `read_port` retries an empty or partial file until its deadline.
- `atlas_mux` / `atlas_resolve`: spawn-team exit code, wait on unlaunched members, run-aware status/kill, path scope validation, exit-line match, transport note.
- `atlas_crew`: usage errors for `plan`, unknown-run errors for `status`/`wait`/`kill`.
- `atlas_doctor`: an unreadable `settings.json` is FAIL; `--fix` backs up `settings.json` and reports overridden values.
- Scripts: `--help` prints usage and exits 0 (`release_notes`, `lint_docs_names`, `control`, `herdr`, `rig`, `atlas_context_optimizer optimize`, `atlas_todo add`); an unknown `atlas_todo add` flag is a usage error; `record-recall`, `memory add` and `omp_transcript` return failure exit codes.

### Tests

- Tripwire tests are location-independent; `ATLAS_SCRATCH_ROOTS` test override; sha256 statusline key.
- New test modules import `_test_isolation`.
- New tests for the payload-cwd edit deny, the anchored omp claude-mem match, `crew_worker` sleep, CLI `--help`, `atlas_crew`, `atlas_mux`, `atlas_irc` and `atlas_doctor`.
- Root `conftest.py`, strict semver check in `scripts/check_versions.py` and a skill-count test.

### CI

- New `.github/workflows/tests.yml` runs the hermetic Python checks.

## 16.11.0 - 2026-10-31

### Changed

- Claude Code now draws the TODO tree and Subagents widgets above the prompt the way omp does, in both renderers; the status line agents row from 16.10.0 is removed (agents-running.json is no longer written).
- The HUD (TODO tree, Subagents, Waiting line) gets the rows first; the mission control band gives up rows before the HUD does, down to zero.
- Inline (default) renderer: the HUD budget is the visible screen minus the prompt, status line and Claude Code's own agent list, so the TODO tree and Subagents stay on screen at 24 and 30 rows instead of scrolling off the top.
- The Waiting-for-background-jobs line is kept ahead of any band row.
- The mod publishes .atlas/.run/hud-state.json; when the HUD is short of rows the Atlas status line drops to one compact row (with hysteresis judged at the full-line size so it does not flip back and forth).
- Claude Code mod and status line bind to the project's git root (the same rule the hooks use, atlas_paths.project_root), so a project whose .atlas/ appears after the session starts shows its own TODO tree instead of an ancestor folder's empty board.
- Inline renderer budget counts the blank row Claude Code draws above the prompt, so the TODO header no longer scrolls off at 30 rows.

### Added

- atlas-doctor: new display-renderer check warns when "tui": "fullscreen" is set (Claude Code caps the bottom area at half the screen) and --fix sets "tui": "default"; --fix also sets statusLine refreshInterval 5, keeping user keys.

## 16.10.0 - 2026-10-30

### Fixed

- Claude Code status line keeps running subagents visible when the area above the prompt gives Atlas no rows (maxRows 0). The mod writes `.atlas/.run/agents-running.json` (running names, roles, `hudRowsShown`) when the running set changes; `atlas_statusline.py` adds an `agents N running: a, b` row when the file is under 15 s old and the HUD shows fewer agent rows than are running.
- Claude Code HUD keeps Subagents visible under a tight prompt slot. Root cause, seen in real Claude Code 2.1.314 sessions: the row ladder dropped Subagents before it shrank the TODO tree, a no-more rung hid agents silently, and the HUD could be given fewer than 2 rows. Now the TODO tree shrinks to a one-row summary first, agents that do not fit show a `... N more` row, the HUD budget floor is 2 rows while an agent runs (the band yields, and draws nothing at 0 rows), and `Research:` style phase prefixes (`Word: `) group into phases like `[label]` ones.
- omp TODO tree. Root cause: omp draws its tree only from its own `todo` tool, and the omp prompt also told the lead to write the plan with `atlas_todo.py set`, so a board-only lead showed Subagents but no tree. The prompt now names `todo` as the plan record, and a fallback tree is drawn from the board when the lead never calls `todo` (removed on the first native todo result).

- atlas-doctor `--fix` no longer crashes on memory migration (`migrate_global_to_projects() missing 2 required positional arguments: 'home' and 'db_path'`). `fix_project_memory` in `doctor_layout.py` now passes both; covered by `DoctorTest.test_fix_passes_home_and_db_path_to_real_migration`.
- The status line `agents N running: ...` row was checked live in Claude Code 2.1.314 at 200x24: it appeared in every explorer, implementer and verifier wave while the HUD had no rows above the prompt. At that height the row takes the place of Claude Code's own agent list rows (the list is drawn by Claude Code, a mod cannot place a row after it). Evidence: `.atlas/evidence/2026-10-30_display-parity-16.10.0/`.

### Added

- atlas-doctor `display-omp-todo` (omp `todo.enabled` is not false) and `display-hud` (`ATLAS_HUD` is not exactly `off`, the only value `mod/register.ts` honours), both repaired by `--fix`. `display-todo-tools` now says why it matters.

## 16.9.0 - 2026-10-30

### Fixed

- Claude Code display now matches omp on a fresh install. Audited by installing main from the marketplace into a clean config and running a real lead session in tmux beside the omp reference screenshot. Closed: the TODO tree put `[docs]` (and any non-contract `[label]`) under "Other" instead of its own phase, and counted subagent dispatch rows; the board row read 3/13 and the tasks row 2/10 for an 11-item plan (both now 2/11); the board row kept the `[phase]` prefix; subagent models show `provider/model` (`anthropic/sonnet`, or the parent's full id when it is the same family; no version is invented); the tool preview shows the lowercase tool and the call's description, fitted to the width; omp's blank rows between TODO, Subagents, the waiting line and the band, and inside the band, are drawn when rows allow and dropped first under pressure; the rail shows the phase spinner while running; the title no longer carries `ctx` or a route label omp does not show; the running band drops the key hints and the mod-only `header` chip; the channel chip and ticker name the lead `lead-<sid6>` like omp.
- Claude Code's own task checklist no longer squeezes Atlas. With the Task tools (`TaskCreate`/`TaskUpdate`) Claude Code redraws its checklist above the prompt on every update, cutting Atlas to about 6 rows. `display-todo-tools` in atlas-doctor now requires `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` and `CLAUDE_CODE_ENABLE_TASKS=0` (TodoWrite, which draws no checklist) and `--fix` writes both. The orchestrator output style names both variables.

Evidence: `.atlas/evidence/2026-10-30_display-parity-16.9.0/`.

## 16.8.0 - 2026-10-29

### Added

- Claude Code display parity with omp. The Claude Code mod now draws omp's TODO tree (phases in plan order with Roman numerals and `done/total`, the active phase expanded, completed items struck through, a progress spine) and the `Subagents · N running` block (model, name, `[role]`, task, last tool) with a waiting line, above the Mission Control band (`mod/hud.ts`, one pure renderer with a golden test of the omp layout). The subagent model is captured at `agent.spawn` (explicit model, else the role's pinned model, else the parent's). The HUD keeps its compact form when Claude Code shrinks the area above the prompt (measured `maxRows` 18 idle, 14-15 with agents, 10 while the lead works, 6 while Claude Code draws its own task list); the band gives up rows first. `ATLAS_HUD=off` hides it.
- atlas-doctor display checks: `display-todo-tools` (`CLAUDE_CODE_ENABLE_TODO_TOOLS=1`, without which Claude Code gives non-listed models no task tools and the TODO tree stays empty; `--fix` writes it into settings `env`), `display-mod` (mod module wired, `ATLAS_MOD`/`ATLAS_HUD` not off), `display-todo-mirror` (PostToolUse wiring covers every todo tool), `display-statusline` (`--fix` sets `statusLine` to `atlas_statusline.py` when unset or stale, never overwrites another tool's), `display-harness`. Settings path honors `CLAUDE_CONFIG_DIR`; an invalid settings file is never written.
- Board mirror follows Claude Code's default task tools: `todo_capture.py` handles `TaskCreate` (adds the item, `[phase]` prefix kept) and `TaskUpdate` (status, subject, `deleted` removes); TodoWrite behaviour unchanged.

### Fixed

- Mission Control band width beside the docked Atlas pane: the band uses `bodyColumns` (the transcript width less five), so it stays in its full tier and no row runs under the pane.
- Evidence: `.atlas/evidence/2026-10-29_display-parity-16.8.0/` (before/after tmux captures of both harnesses on the same scenario).

## 16.7.0 - 2026-10-29

### Added

- Warm lead: `scripts/atlas_warm_lead.py start|send|status|stop` keeps a Claude Code lead already started and idle, so a crew task meets a lead that has finished its startup. `start` runs a host in a detached tmux session `atlas-warm-<name>` (a detached subprocess when tmux is missing) and waits until the lead prints `autocompact_state`; `send [--wait] TASK|-` writes one stream-json user line, so the turn starts at hand-off. Recycle is on by default: after each task the host closes the lead and starts a fresh one, so the next task gets a clean context (`--recycle off` keeps one conversation). No permission flags are added; the lead args after `--` decide what the lead may do.
- `send --wait` waits for background agents. A lead that starts background agents emits an early `result` line, then a `task_notification` line per finished agent and one more turn. The host treats the task as finished only at a `result` when every `task_started` id has its `task_notification` and the turns those notifications trigger have answered. Until then state stays `busy`. The JSON reports `results` (result lines in the task) and the last result's text and `is_error`; `handoff_s` runs from send to that last result. Recycle happens after the task is finished.
- Benchmark rule: team timing runs from hand-off to an already-running lead (`handoff_s`), not from process start, because the warm lead has already paid its startup.
- Benchmark: see docs/audits/2026-10-29_atlas-16.7.0-warm-lead.md

## 16.6.0 - 2026-10-29

### Changed

- Crew: workers are told to omit docstrings on the stub functions they fill in, and `irc check` restores them. Fewer output tokens on the critical file: `ranges.py` went from about 4,041 to about 3,600 output tokens and its API call from about 22.7 s to about 20.0 s. `ATLAS_CREW_SKIP_DOCSTRINGS=off` makes workers keep the docstrings.
- Crew: `ATLAS_CREW_WORKER_EFFORT` and `ATLAS_CREW_WORKER_MODEL` override the effort and model the workers run with. Defaults are unchanged (the lead's `--effort` and `--model`).
- Crew: early own-code check. A worker runs a check of its own code while its needs are still pending. `ATLAS_CREW_EARLY_CHECK=off` disables it.
- Measured against one Claude prompt (claude-sonnet-5-5, effort medium, medians of 3, every run passed every test): 8 modules 40.0 s (27.8% of 144.1 s), 18 modules 47.5 s (26.2% of 181.2 s), 30 modules 52.3 s (23.0% of 227.8 s); tokens 16.8%, 11.8% and 12.7%. The 25% target is met at 30 modules and missed at 8 and 18. Evidence: `docs/audits/2026-10-29_atlas-16.6.0-crew-benchmark.md`, `.atlas/evidence/2026-10-29_crew-16.6.0/`.

## 16.5.0 - 2026-10-29

### Changed

- Crew: critical workers launch first. `atlas_crew.launch_order` ranks workers by slack over the `needs` graph (generation time = owned-file and context-section chars / 250 per s, 1.5 s per hop) and gives rank `r` the nice value `min(19, 4 * (r // ncpu))`; `cmd_run` launches in that order, stores it as `launch` in `run.json`, and `worker --nice N` calls `os.nice` before `claude` starts. 30 workers started at once on 4 CPUs: median init 10.6 s, first result 19.4 s (alone: 0.7 s, 4.1 s); with 8 of the 30 at nice 0 and 22 at nice 15, those 8 got init 2.1 s and result 6.6 s. `ATLAS_CREW_PRIORITY=off` restores plan order at nice 0; fix rounds always run at nice 0.
- Crew: workers write files with the Write tool into a stage dir (`.atlas/tmp/<run>/<nick>/`, `ATLAS_CREW_STAGE`) instead of shell heredocs, and `WORKER_TOOLS` is `Bash,Edit,Write`. Claude Code's Bash safety check refuses some heredoc writes ("Contains brace with quote character (expansion obfuscation)"): 4 workers per 30-module run lost a whole file generation (10-25 s), then failed Edit with "File has not been read yet". `irc check` / `irc done` install a staged file over the real one when it is newer and differs (`atlas_irc.install_staged`); the PreToolUse hook allows Edit/Write in the worker's own stage dir only; the supervisor removes `.atlas/tmp/<run>` after `summary.json`. No permission handling is changed.
- Crew: the global check no longer waits for worker processes to exit (tails run 1-8 s under load). Round 0 starts it once every worker has exited or holds a current verified DONE, snapshots the sha256 of every owned file, waits for the exits (cap `RESULT_GRACE_S` + 10 s) and re-runs the check if an owned file changed. The round records `check_started_before_exit` next to `all_exited`.
- Crew: one unit-check run per verified DONE. `irc check` / `irc done` restore the stub docstrings before the unit check and run it once (pass keeps them, failure puts back the exact pre-restore bytes; only a result that parses is written); the second run after the restore cost the store worker's DONE hop 8.9-9.6 s against a 3.3-4.8 s check. The old re-run path is gone.
- Crew: the supervisor's global check runs as parallel pytest shards when it is a plain pytest command and the workers' `tests` name 2 or more files (`atlas_crew.sharded_check`): `min(ncpu, files)` size-balanced shards plus a rest shard with `--ignore` for every known file (rest exit 5 counts as a pass); failing shards' output first; rounds record `check_shards`. The 784-test `python3 -m pytest -q` took 3.95 s in one benchmark run and 8.5-8.9 s in two others (one test file had a 5.1 s test). `ATLAS_CREW_SHARD=off` runs it once.
- Crew: a worker exits right after its verified DONE. The DONE record carries `digest` (sha256 over the sorted owned paths and bytes, `atlas_irc._owned_digest`); `atlas_irc.done_current` is true while it matches the files now, and the PostToolUse early exit and the Stop gate then skip re-running the check (workers exited 4.6-7.6 s after DONE, summary.json 7.9-9.3 s after the last DONE, 30-module benchmark). A DONE without a digest, or after an owned file changed, takes the old re-run path. `sharded_check` now prints failing shards last so the summary's 800-char `check_tail` shows the failure.
- Crew: generation weight is the spec section chars only, at 400 chars/s (162 worker runs: API time correlates 0.78-0.84 with spec chars, -0.18 to -0.28 with owned stub chars; residual sd 3.75 s). A worker that would only wait on peers starts later: `worker --delay min(8, wait - 7.5)` s in round 0, where `wait` is the latest finish of its needs. `ATLAS_CREW_STAGGER=off` disables it.
- Crew: speculative `irc check`. It runs the unit check as soon as every peer file is installed, without waiting for the peers' DONE, and posts DONE without a re-run when the peers' DONE digests then match the bytes it tested against (8 modules: all DONEs within 0.6 s of the critical file's DONE, was 2.5 s). `ATLAS_CREW_SPECULATE=off` disables it (`scripts/test_atlas_irc_speculate.py`).
- Crew: the DONE record also carries `peer_digests` (the digests of its needs closure) and `test_digest` (its test files plus `conftest.py`, `pytest.ini`, `pyproject.toml`, `setup.cfg`, `tox.ini`). The supervisor's final check skips a test file whose worker holds a current DONE with all three equal to the bytes on disk and whose `unit_check` is plain pytest (`-q`, `-qq`, `-x`, `-p no:cacheprovider` and literal test files only; any other flag means not verified); unowned tests still run, and the round records `check_cached` (the full re-run cost 1.7-4.4 s after the last DONE at 30 modules). `ATLAS_CREW_CHECK_CACHE=off` disables it.
- Crew: the final check is sharded across CPUs and each `irc check` restores docstrings in one pass (see the entries above); with v11-v15 together, crew vs one Claude prompt on the same task: 8 modules 40.6 s (28.2% of 144.1 s), 18 modules 47.8 s (26.4% of 181.2 s), 30 modules 56.5 s (24.8% of 227.8 s); tokens 16.9%, 11.9% and 13.0%. Evidence: `docs/audits/2026-10-29_atlas-16.5.0-crew-benchmark.md`, `.atlas/evidence/2026-10-29_crew-16.5.0/`.

## 16.4.2 - 2026-11-03

### Added

- Codex compatibility manifest (`.codex-plugin/plugin.json`) exposes Atlas skills and lifecycle hooks from the same source tree; Atlas Doctor now reports `codex-wiring` and verifies the Codex and Claude manifest versions agree.

### Changed

- The generated Codex operating-contract block now describes plugin-enforced skills and hooks while retaining `AGENTS.md` as the visible fallback until hook trust is granted.

## 16.4.1 - 2026-10-28

### Fixed

- Crew: workers that rewrote their whole module dropped the stub's docstrings (ranges.py, blocks.py: 0 docstring chars). The run now keeps a pristine copy of each owned stub (`<rundir>/stubs/<rel>`, `ATLAS_CREW_STUBS`), and `irc check`, after the unit check passes and before DONE, inserts the stub's docstring into every module, class, function or method present in both files where the worker wrote none (ast, qualified names; worker-written docstrings and worker-only defs untouched; an unparseable result keeps the worker's file; the unit check is re-run once and the insertion reverted if it fails). Prints `restored N docstrings in <file>`; no model cost (`scripts/test_atlas_crew.py::DocstringRestoreTests`, red before, green now).
- Crew: `auto_plan` missed a dependency that only the worker's test file imports (`toc` and `text` ran before `blocks` was DONE and hit its `NotImplementedError`). Needs and peer interfaces now include the peers the worker's own tests import, cycles still broken by `_break_cycles`; absolute `pkg.x` imports also resolve under a source dir (`src/pkg/x.py`) (`scripts/test_atlas_crew.py::PlanTests`, red before, green now).

## 16.4.0 - 2026-10-28

### Added

- `/atlas:atlas-crew` skill (`skills/atlas-crew/SKILL.md`): its body runs `atlas_crew.py run $ARGUMENTS --wait 100` as pre-executed shell before the lead's first model call, so the crew is already running (or finished) when the lead reads the page. The lead is one turn (about 57k tokens) instead of two (about 119k). Arguments are the `atlas_crew.py run` flags.
- Peer interfaces in each worker's context: the public skeleton (classes, signatures, constants, bodies elided) of every planned file the worker imports, from the import graph of the stubs (`scripts/atlas_crew.py` `_interface`, `_local_deps`; import cycles are broken the same way on every run).
- `irc check` waits for the peers a worker imports (`ATLAS_CREW_NEEDS`), runs its unit check and posts DONE itself; `irc need --done` waits for DONE only and exits 4 when a peer gave up.
- PostToolUse early exit (`hooks/crew_worker.py` `_early_exit`): right after a Bash call whose check posted DONE, the hook re-runs the check and, if it passes and no direct message is waiting, ends the session with `continue: false`, so the worker spends no final model turn.
- Workers run with `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` (no telemetry, flag fetch or summary round trip): `claude -p` exits about 3 s sooner after its result.

### Changed

- Workers no longer announce READY; peers already hold each other's interfaces. Every planned worker's check is `irc check`.
- The worker protocol says to write the file and run `irc check` unpiped in the same Bash call, and never to sleep.

### Fixed

- Crew: `atlas-crew` is now a manual-only skill (`disable-model-invocation: true`; the manual-skill counts in atlas-setup, its references, README and the reference doc say four), and `auto_plan` no longer makes a worker of a matched file that is another matched file's test or is named `test_*`/`*_test.py` (`scripts/test_atlas_crew.py::PlanTests::test_auto_plan_never_makes_a_worker_of_a_matched_test_file`, red before, green now).
- Crew: a DONE is never taken from the worker's word. New `irc check` waits for `ATLAS_CREW_NEEDS` (as `need --done`), runs `ATLAS_CREW_UNIT_CHECK` and posts DONE only when it exits 0, so `pytest | tail && irc done` can no longer announce a failing module; every planned worker's check is now `irc check`, and a manual `irc done` re-runs the unit check and refuses on failure. A failing check or refused `irc done` records an `unverified` note that voids the worker's earlier DONE (`has_done` and `need` honour it), so a later pass posts a fresh DONE (`scripts/test_atlas_crew.py::VerifiedDoneTests`, red before, green now).
- Crew: `irc wait` matched a stale message already on the log (a false DONE) and returned at once. It now scans only new messages by default; `--all` scans history and `--new-only` stays accepted as a no-op (`BusTests::test_wait_ignores_history_by_default_and_finds_it_with_all`).
- Crew: a worker slept 45 s while four dependents blocked on it. The PreToolUse hook now denies a Bash command containing `sleep N` with N >= 3 s and points to `irc wait` / `irc check`; the worker protocol says never to sleep and to run `irc check` unpiped in the same Bash call as the file write (`SleepDenyTests`).

### Benchmark

Same method as 16.3.0. Crew 16.4.0, 3 runs per task, against the same single-prompt runs. Every run passed every test and left the tests untouched. Full table and method: `docs/audits/2026-10-28_atlas-16.4.0-crew-benchmark.md` at the repository root.

| Task | Single prompt (median) | Crew 16.4.0, 3 runs | Crew vs single (medians) |
| --- | --- | --- | --- |
| 8 modules, 213 tests | 853k / 144 s | 137k / 41 s, 137k / 40 s, 137k / 44 s | 16% tokens, 28% wall time |
| 18 modules, 469 tests | 2.29M / 181 s | 307k / 55 s, 323k / 70 s, 281k / 55 s | 13% tokens, 30% wall time |

The 25% wall-time target is still missed: 40.9 s against 36.0 s on 8 modules (4.9 s over) and 54.9 s against 45.3 s on 18 modules (9.6 s over).

## 16.3.0 - 2026-10-28

### Added

- Crew: a parallel build team on tmux and IRC (`scripts/atlas_crew.py`, `scripts/atlas_irc.py`, `hooks/crew_worker.py`). One call (`atlas_crew.py run --spec SPEC.md --files 'pkg/*.py' --tests 'tests/test_{stem}.py' --check '...' --wait 580`) plans one worker per file, starts them in tmux session `atlas-<run>`, and returns one JSON summary to the lead.
  - Channel: an append-only log with a real IRC gateway on 127.0.0.1 (`irc/port`); any IRC client can join `#<run>`. A PostToolUse hook pushes new lines into each worker's context. Workers use `irc say [--to <nick>]`, `irc need <peer>...` and `irc wait --from <nick> --match <re>`.
  - File leases: Edit/Write outside the worker's `owns` is denied, and so is a Bash command that plainly writes a peer's file; the denial names the owner to ask. Workers share one tree, so there is no merge step.
  - Check gate: a worker cannot stop while its own check fails (the Stop hook re-runs it; 3 refusals, then GAVE UP is posted). After the round, the global check runs and only the owners of failing tests are resumed (`--fix-rounds`).
  - Lean workers: own session id, `--strict-mcp-config`, project settings only, tools `Bash,Edit`, a short replacement system prompt, no background shells. Measured per-call floor: 3.8k tokens against 55.8k for a default `claude -p` in this environment.
  - Automatic plan (`--spec/--files/--tests`): each worker gets only its own spec section and stub; in a multi-package tree, package overview sections go only to that package's workers and a stem used twice gets its directory as a prefix.
- `skills/atlas-orchestrate/references/crew.md`; the orchestrate skill and output style route multi-file builds to the crew and keep `atlas_mux.py spawn-team` for read-only teams.

### Fixed

- `atlas_mux.clean_env` passed the lead's `CLAUDE_CODE_SESSION_ID` and `CLAUDE_CODE_REMOTE_SESSION_ID` to every tmux worker, so each spawn-team worker ran under the lead's session id. Both are now dropped (`scripts/test_atlas_mux_env.py`).
- The Stop gate's git fallback (`hooks/docs_drift.py` `git_changed_paths`) counted Atlas's own untracked `.atlas/` files, such as the SessionStart dirty snapshot, as shipped code, so a docs-only run in a repo that does not ignore `.atlas/` was asked for evidence, findings and CHANGELOG/ROADMAP/README. `.atlas/` paths are now skipped (`hooks/test_completion_gate.py::StopGateArmingTest::test_shell_docs_edit_does_not_demand_cde`, red on 16.2.0, green now).

### Benchmark

Same task text, same model (claude-sonnet-5-5, effort medium), fresh copy of the fixture per run, tokens = input + cache writes + cache reads + output summed over every process (`modelUsage` of each process's final result). Every run below passed every test and left the tests untouched. Full table and transcripts: `docs/audits/2026-10-28_atlas-16.3.0-crew-benchmark.md` at the repository root.

| Task | Single prompt, 3 runs | Crew 16.3.0, 3 runs | Crew vs single (medians) |
| --- | --- | --- | --- |
| 8 modules, 213 tests | 849k / 131 s, 962k / 157 s, 853k / 144 s | 402k / 54 s, 399k / 48 s, 401k / 61 s | 47% tokens, 37% wall time |
| 18 modules, 469 tests | 2.29M / 181 s, 2.75M / 354 s, 1.67M / 175 s | 881k / 60 s, 823k / 66 s, 810k / 65 s | 36% tokens, 36% wall time |

The 50% token target is met on both tasks. The 25% wall-time target is not: the crew finishes in 36-37% of the single prompt's median time (18% of the one single run that did not delegate to a subagent). What remains is the lead's fixed cost (about 15 s: process start, two model calls, exit) and the critical path of the largest module plus the CLI module that imports every other one.

## 16.2.0 - 2026-10-27

### Added

- Atlas core view in both harnesses, built from the run scratch both already write (`plugins/atlas/mod/data/core.ts`, pure, shared): operating contract (reply headers, done items with evidence, open gates), verifier verdicts against worker DONE claims (verified, REFUTED, needs evidence, unchecked), tmux context offload per worker (context kept past the brief vs report returned), and the decision-model route (class/effort -> scope-matrix seats -> the model each seat ran, with drift).
- Claude Code mod: one core row under the band's phase rail (`mod/core-row.ts`), pane tab `g` now "core" with the four sections plus the gate groups, toasts for each new verdict and each finished worker's offload, and `/atlas-core` (works headless).
- omp: the same core row in the mission panel (`omp/core-source.ts`, parity with `contracts/core-golden.ts`) and `/atlas-core` (`omp/core-command.ts`).
- Real-run fixture `contracts/core-fixture.ts`; evidence in `docs/audits/2026-10-27_atlas-core-mods-evidence.md`.

### Fixed

- The band never drew in a live Claude Code session: the AbovePrompt render wrote `$.state` to open the docked pane, the engine denied it and skipped the hook. The open now runs in `dockTick` on the rebuild clock.
- A verdict is matched to the DONE claim whose report names its finding id before falling back to time order, so a verdict on one finding no longer marks an unrelated claim as checked.
- Core reads are cached by size and mtime and evicted when the file goes away; a missing `findings.json` for one tick no longer re-toasts every verdict.

### Removed

- Claude Code mod: the status-line entry `atlas ✔N ✖N ⚠N ⇆Nx` (`coreStatus`); the core row, pane tab, toasts and `/atlas-core` stay.
- Claude Code Python statusline (`scripts/atlas_statusline.py`): the `atlas  idle · N live · gates · verified · scoring` run-state row. `scripts/atlas_status_segment.py` stays because the omp statusline still renders it.

## 16.1.0 - 2026-10-27

Port of the remaining hardening from the parallel audit line (PR #48) onto 16.0.1. Where 16.0.1 already shipped an equivalent (the one-process-per-event dispatcher, the shlex git gate, untrusted board-note framing, hermetic tests, project-local memory), 16.0.1 behavior is kept.

### BREAKING

- The dashboard no longer accepts the long-lived token in a URL. `GET /api/v2/stream?token=...` and `/api/v2/term/ws?token=...` are refused (`bad_token`). Clients mint a single-use ticket with `POST /api/v2/stream/ticket` (header `X-Atlas-Token`, 30 s lifetime) and open `/api/v2/stream?ticket=...`; terminals use the existing `POST /api/v2/term/ticket`. The bundled dashboard UI and the herdr web gateway do this already. Any external script that opened the stream with `?token=` must switch to tickets.

### Security

- Dashboard access log redacts `token=` and `ticket=` query values. The herdr web gateway strips both from browser requests before proxying.
- Self-heal only execs a sibling install whose `plugin.json` names atlas, whose version equals its directory name and whose realpath stays inside the install parent.
- Self-fix verify runs the allowlisted command in a scrubbed environment from a temporary checkout, and without network where `unshare -n` is available.
- `atlas_doctor.py --redact-history [--apply]` runs the shared redactor over text already stored in atlas.db and the memory files (dry run unless `--apply`).
- ConnectWise connector: a TLS-relaxed setting applies to one request only, bounded redirects (never https to http), redacted token-exchange errors.
- `ATLAS_DECISION_URL` must be a loopback address unless `ATLAS_DECISION_ALLOW_REMOTE=1`.

### Added

- `ATLAS_MAX_TEAM` (default 6) caps a spawn-team; larger teams are refused with a JSON error. `atlas_mux.py wait --kill-on-timeout` (or `ATLAS_WAIT_KILL=1`) kills the team's panes when the timeout expires. Claude pane workers run with `--disallowedTools Agent,Task`. Team tmux sessions get a 5000-line scrollback limit. `spawn-team` reaps an orphaned all-dead `atlas-<team>` session and refuses when it still has live panes.
- Board notes: `ATLAS_NOTE_MAX_BYTES` (default 8192) refuses oversized notes with `body_too_large`; `ATLAS_NOTE_ARCHIVE_BYTES` (default 2 MiB) moves notes older than 14 days to `board/archive`; torn lines are repaired; a corrupt `channels.json` is quarantined, not overwritten; the lead lock is bounded.
- Rig spec writes are locked, live panes are never reaped, and `pane.read` capture works for herdr seats. Seat status reports a missing tmux for the rig backend. Colony code survives hosts without `ps`.
- `atlas_doctor` gate-block spike alert (`mine_gate_block_spike`).
- Hook time budgets, safer edit/read nudges, and no guessed serena language.
- Docs: public-surface and license cleanup (Apache-2.0 files for atlas and armada), concise plugin manifests, `docs/archive/` for pre-12.5.10 changelog history and observed connector configs, connector audits moved to `docs/audits/`, self-sufficient `atlas-ux-test` with a headless-only browser rule.

### Fixed

- PAN-OS `commit` sends `action=` for partial and commit-all (armada 2.2.0).
- `herdr install_check` requires `rsync` only when the web UI needs a rebuild.
- Test hermeticity: root-safe, opt-in install parity, FakeHerdr listener join, seat backend pinned in launch tests.

### Not ported

- Friction metadata side table (`friction_meta`), kept 16.0.1 `role`/`gate_letter`/`tool_name` columns instead.
- Multi-window team tmux layout, kept the single tiled window.
- Coalesced pane-feed repaint, kept 16.0.1's event-paint throttle.
- Bounded, symlink-safe `.atlas/evidence` walk in the completion gate, kept the recursive scan.
- `ATLAS_PINNED_PROJECTS` selector pin, kept the marker-based selector.

## 16.0.1 - 2026-10-27

### Fixed

- Six tests that build a project fixture under `$HOME` (`StopGateArmingTest` x3, `TodosTest.test_junk_root_covers_temp_worktrees_and_plugin_cache`, `GatesArmedTest` x2) failed whenever `HOME` sat under `/tmp` or `/var/folders`, for example `HOME=$(mktemp -d)`. atlas treats every path there as scratch by design, so those fixtures could never arm. `_test_isolation` now exposes `HOME_UNDER_SCRATCH` and the six tests skip with that reason. With `HOME` outside the scratch roots they run and pass as before. This was the source of the 28 and 36 failure counts in the 2026-10-27 marketplace health check, which ran with `HOME` under `/tmp`.

## 16.0.0 - 2026-10-27

### BREAKING

- The 13 vendor MCP connectors (auvik, blumira, cipp, connectwise, falcon, knowbe4, ninjaone, panos, paylocity, sonicwall, spanning, threatlocker, vanta) moved from atlas to armada 2.0.0. atlas declares no connector MCP servers; a plain atlas install starts no connector processes.
- Tool names change from `mcp__plugin_atlas_<svc>__*` to `mcp__plugin_armada_<svc>__*`. Update permission allow and deny rules.
- Install `armada@tech-tools` to keep the connectors, then restart. Credentials saved under `atlas@tech-tools` are still read as a fallback, new saves go under armada, and `~/.config/atlas/atlas.env` still works.
- `connector_credential_watch` stays an atlas hook, matches the armada prefix (atlas prefix kept as a fallback) and fires only when both plugins are installed.
- Migration steps: [plugins/armada/README.md](plugins/armada/README.md#upgrading-connectors-moved-from-atlas-to-armada).

### Added

- Worker teams: claude workers get `--allowedTools` scoped by the member's `tools_profile` (read, edit, exec; `Bash(cmd *)` rules for test runners and read-only git). New `--tools-profile` flag on `atlas_mux` spawn and run-worker.
  - `claude-bg` workers (`_spawn_claude_bg`) now get the same scoped rules: `worker_allow(tools_profile)` is merged into the `--settings` `permissions.allow` list, so a `dontAsk` worker can run its verification commands.
- Shared gate rules in `atlas_scope.py` (`is_target_code`, `is_scratch_path`, `is_verification_command` and related predicates), used by the tripwire, the Stop gate and the delegation prewarn.
- `hooks/event_dispatch.py` runs the PreToolUse and PostToolUse Python hooks in one process per event. Measured Pre+Post blocking time per call: Bash 303 ms -> 167 ms, Edit 261 -> 105, Read 182 -> 107.
- `atlas_doctor` recognizes `synced` (claude.ai) and `--plugin-dir` loads and tolerates a missing `installed_plugins.json`.
- `atlas_doctor` `orchestration-wiring` understands the `event_dispatch.py` layout: it accepts either a direct `dispatch_tripwire.py` entry or an `event_dispatch.py` entry whose outer matcher and `BINDINGS` tripwire matcher both cover Agent, Task and Skill. Fixes the false "atlas plugin is unhealthy" warning on the 16.0.0 tree.
- Hermetic test suites: `ATLAS_*` and `CLAUDE_*` scrubbed in `_test_isolation`, root-safe chmod test, fake plugin registry, path-independent fixtures, omp stubs for oh-my-pi modules, deterministic hook-bridge clock, hardcoded tsconfig paths removed. `InstalledParityContract` is opt-in via `ATLAS_CHECK_INSTALL_PARITY=1`.

### Changed

- Stop completion gate arms when `docs/` exists or `atlas_scope.gates_armed`, and sees files changed by shell commands through the run-start dirty snapshot. The CHANGELOG, ROADMAP, README and docs-update checks (c, d, e, h, f) apply only when the run shipped code and `docs/` exists.
- Test, lint and typecheck commands no longer count as inline work.
- Stop advisories go out as `systemMessage`, so they no longer force an extra turn.
- Session-start injection names only installed tools (2425 -> 1991 bytes).
- Board messages and recalled memory reach agents framed as untrusted data; NPI and SSN patterns are redacted at ingest.
- selffix treats finding text as untrusted, holds test-infrastructure edits for review, runs an allowlisted verify command with a scrubbed environment, and writes the findings ledger under a lock with quarantine.
- ConnectWise connector: per-request TLS dispatcher and redacted token-exchange errors (ported from the 16.0.0 audit branch).

### Fixed

- `atlas_panefeed` no longer crashes on non-dict stream events such as `permission_denied`.
- `types/index.d.ts` declares `atlas.todoExpanded`, so `claude plugin validate plugins/atlas` passes.
- CLAUDE.md effort-alias claim corrected; connector counts fixed in manifests and docs.

- Detail: `docs/CHANGELOG.md`.

## 15.2.1 - 2026-10-26

- Project memories land in `<project>/.atlas/memory/MEMORY.md`; subagent and worktree sessions attribute to their main project.
- Verified or rejected findings write one record per id to `.atlas/findings/` and rebuild `INDEX.md`; `atlas_finding.py recent` lists them.
- `atlas_doctor` `project-memory` check; `--fix` migrates tagged global memory entries and backfills finding records for the current project.
- Detail: `docs/CHANGELOG.md`.

## 15.2.0 - 2026-10-26

- Project root resolver: `atlas_paths.project_root()` is git-first, cuts at the first `.atlas` component and never treats `$HOME`'s `.atlas` as a root.
- Layout doctor: `doctor_layout.py` and `atlas_doctor` checks `atlas-layout`, `docs-naming` and `project-identity`, with `--fix`.
- Docs naming: dated records are `YYYY-MM-DD_slug`; `--fix` migrates hyphen-dated names and rewrites references.
- Local TypeSafe scoring fix: base or full `/v1/systemone` URL both work, and a local Ollama tag against a hosted URL is refused before any request.
- Claude Code and omp parity: phased todo tree, `ATLAS_QUIET` quiet mode, statusline segment, golden-tested mission band, tmux team worktrees per edit role.
- Mux on by default with tmux when installed (`ATLAS_MUX=off` disables).
- atlas-audit and atlas-testing fixes: unittest fallback in testscope, conditional graphify, skill reference check.
- Detail: `docs/CHANGELOG.md`.

## 15.1.0 - 2026-10-22

The Settings page is rebuilt as five tabs and every knob applies on the next hook run. Design and measurements: `docs/plans/2026-10-22_settings-tabs-plan.md`.

### Added

- Settings tabs: Dashboard, Behavior, Models, Integrations, Agents (WAI-ARIA tabs, arrow keys, `#/settings?tab=<slug>`; a legacy `?cat=` link maps to the nearest tab). Dashboard holds 6 preferences; Behavior holds the Session automation, Guardrails, Colony and omp extension groups (50 rows) plus a read-only footer naming `ATLAS_HOME`, `ATLAS_DB` and `ATLAS_DASHBOARD_PORT`, which are set in the shell; Models holds Prompt optimizer, Decision model and Turn scoring (16 rows); Integrations holds the plugin and MCP switches, then connector credentials; Agents holds project overrides. The filter searches across tabs.
- `plugins/atlas/scripts/atlas_env.py` with `apply_store_env()`, called at the top of all 17 hook entry points in `hooks/hooks.json`. It overlays `<ATLAS_HOME or ~/.atlas>/settings.json` `env` onto the process environment, so the saved value wins over the stale value exported at session start. Contract test `test_every_hook_entry_applies_store_knobs_before_local_imports` pins the wiring; `test_atlas_env.py` covers the module.
- Typed catalog in `plugins/atlas/scripts/atlas_control.py`: 66 knobs in seven groups, kinds toggle, select, number, model, url, command and text. 26 formerly "advanced" documented keys got real controls (`ATLAS_COLONY_TRANSPORT` is a select of herdr, tmux and claude-bg; `ATLAS_DOCS_REPAIR` is a toggle). 15 formerly undocumented keys got a description written from the code that reads them (for example `ATLAS_AUTONAME`, `ATLAS_SCOPE_GATE`, `ATLAS_WT_GATE`, `ATLAS_GATE_BLOCK_LOOP`, `ATLAS_MODE`, `ATLAS_BURST_SECS`, `ATLAS_BUILTIN_AGENT_NUDGE`, `ATLAS_HERDR_AUTOSTART`, `ATLAS_DOCTOR_HOOK_TTL_MIN`, `ATLAS_SEAT_BACKEND`, `ATLAS_TASKS_MIRROR`, `ATLAS_LEAD_IDLE_TTL`, `ATLAS_TERM_IDLE_S`).

### Changed

- Every knob reports applies `now`; the applies badge is no longer rendered for it. A save from the Settings page reaches running Claude Code sessions on their next hook run.
- `GET /api/behavior` returns `groups`, `advanced` (always `[]`), `paths`, `hidden` and `note`. `POST /api/behavior` for `ATLAS_HOME`, `ATLAS_DB` or `ATLAS_DASHBOARD_PORT` returns 400 `read_only`.
- omp bridge (`plugins/atlas/omp/hook-bridge.ts`) prefers the store over the exported variable; `ATLAS_HOOK_BRIDGE`, `ATLAS_BRIDGE_HOOK_TIMEOUT_S`, `ATLAS_WORKER_MAX_TOKENS` and `ATLAS_ADVISOR_GATE` are read per call through `atlasKnob()`.
- omp extension knobs `ATLAS_STOP_BRIDGE`, `ATLAS_INGEST`, `ATLAS_STYLE`, `ATLAS_LEAN_SHELL`, `ATLAS_MANDATES`, `ATLAS_GATES`, `ATLAS_CHANNELS`, `ATLAS_TRIPWIRE_HARD` and `ATLAS_GATE` were filled once from the process environment at load. They now go through `atlasKnob()` (`plugins/atlas/omp/knobs.ts`, re-exported by `hook-bridge.ts`), which re-reads the Atlas store on every call, so a dashboard save applies to a running omp on its next use. Store path: injected env `ATLAS_HOME`, then `process.env`, then `~/.atlas`. Tests: `style.test.ts`, `shell-route.test.ts`, `stop-bridge.test.ts`. Not routed: `ATLAS_STATUSLINE` (registered once at load), `ATLAS_WORKER_SCHEMA`, `ATLAS_TODO_EXPANDED` (no catalog entry). The rendered output style block stays frozen per session, so an `ATLAS_STYLE` change shows at the next session start or switch.
- Plugin and MCP switches still edit Claude Code's `settings.json`, which Claude Code reads when it starts; the hint on those rows says so.
- 7 per-process plumbing keys are hidden: `ATLAS_SESSION_ID`, `ATLAS_SOURCE`, `ATLAS_LEAD_AGENT`, `ATLAS_RIG_PORT`, `ATLAS_STATUSLINE_CONFIG`, `ATLAS_TERM_TUI_CMD`, `ATLAS_TUI_BRIDGE`.

### Fixed

- Three toggles were dead on the Settings page: `ATLAS_GATE` (Guardrails), `ATLAS_HOOK_BRIDGE` and `ATLAS_ADVISOR_GATE` (omp extension). The catalog declared their on value as the empty string (unset means on), the page painted an empty value as Off, and a click sent the empty string, which equalled the stored value, so no request went out. The catalog now gives them on="on", off="off", default="on" (their readers only check for the literal "off"), and `isOn()` treats an unset value as on when the knob default equals its on value. Tests: `test_no_toggle_has_an_empty_or_ambiguous_on_value` (`test_atlas_control.py`) and two toggle tests in `settings.test.js`. Verified on the live dashboard: flip off and back on, confirmed across Claude `settings.json`, the Atlas store, omp config and `~/.atlas/env.sh`.
- A number row saved with Enter no longer flips to "unchanged" on blur: Enter blurs, one save path runs through the change event, one POST.
- Text rows save on blur. A no-op commit never overwrites a verified status, and restoring the old value clears an error.

### Removed

- The 13-category second sidebar, the read-only Integrations inventory panel and the Advanced category.

### Verified

- `bun test` (dashboard_ui) 149 pass; `test_atlas_control` 51 OK; `test_atlas_dash*` 362 OK; hooks `test_*.py` 1583 OK; `test_atlas_contract` 70 OK; `test_atlas_env` 8 OK; omp `bun test` adds 1 test, no new failures.
- Browser pass on a sandboxed instance at 1024 and 1440: five tabs, no "next session", "Undocumented" or "unchanged" text on any tab, no horizontal overflow, one POST per save.

## 15.0.1 - 2026-10-22

Command Center v15 (15.0.0) and the same-day v14 rework (14.0.0) are withdrawn. The dashboard is the 13.0.0 dashboard again: the same pages, routes and settings that shipped in 13.0.0.

### Changed

- `plugins/atlas/scripts/dashboard_ui/`, the dashboard server modules (`atlas_dashboard.py`, `atlas_dash_*.py`, `atlas_control.py`), `hooks/test_atlas_contract.py`, `agents/ui-runtime-tester.md`, `.fallowrc.json` and `fallow-baselines/` are restored from 13.0.0 (commit 5aa2c48f). `GET /api/v2/gates`, the band, the seats rail and the six-route shell are gone with them.
- The 15.0.0 and 14.0.0 entries below describe code that no longer ships. The design notes stay under `docs/plans/` marked withdrawn.

## 15.0.0 - 2026-10-22

Command Center v15: the dashboard becomes a band, a seats rail and six routes. The nine v14 pages fold into Run, Agents, Board, Channels, Health and Settings.

### Breaking changes

- Routes are now Run, Agents, Board, Channels, Health and Settings. Old hashes redirect: Activity, Improve, Projects, Colony and Terminal land on the page that absorbed them.

### Added

- Band: title row, chevron phase rail and live counts. Seats rail and channel feed with steer (`POST /api/v2/channels`), a needs-you list, gates chips and a last-7-days table on Run.
- `GET /api/v2/gates` (token required, `?project=` or `?session=`) feeds the gates chips.
- Keys `1`, `2`, `3`, `f`, `i`, `m`, `h`, `Escape` and the `/` palette, wired into run and shell.
- `BRAND` tokens from `mod/contract.ts`, gated by `design/contrast.py`. Glyphs are pinned to `mod/theme.ts` by a contract test.

### Changed

- Settings keeps every control from v14 on the band shell.

### Removed

- The separate Activity, Improve, Projects, Colony and Terminal pages.

### Known

- Band phase n/m is not wired (the header value is null).
- The terminal-focus key guard is untested.

## 14.0.0 - 2026-10-22

Command Center v14: the dashboard UI is rebuilt from scratch as a sidebar shell with nine flat pages, and every `ATLAS_*` key is editable in Settings with its current value. Contract: `docs/architecture/command-center-redesign.md` (sections 1-11). Breaking changes are listed first.

### Breaking changes

- The Colony and Terminal pages are removed, and the Agents lenses (Roster, Supervise, Board) are gone. `#/colony`, `#/terminal`, `#/herd`, `#/work` and `#/irc` redirect to the page that now owns them (Agents, Board or Channels). Bookmarks of `?lens=` URLs land on the owning page.
- `plugins/atlas/scripts/dashboard_ui/` is deleted and rebuilt: the v13 pages, CSS, design notes, `contrast.py` and their tests are removed. Pretendard and JetBrains Mono are replaced by vendored Geist fonts (OFL).
- Settings rows now show the current value, its source and when it applies. `behavior_state()` entries gained `current {value, source, applies}`, `live {value, differs}`, `editable` and `read_only_reason`.

### Added

- Shell and pages: sidebar plus nine flat pages (Overview, Agents, Board, Channels, Activity, Health, Improve, Projects, Settings); component kit `js/ui.js`, plus `api.js`, `state.js`, `router.js`, `pages/*.js` with `*-model.js` and `node:test` files, and a `drawer/` (terminal, messages, tasks).
- Terminal inside the Agents drawer: `POST /api/v2/term/ticket` then `ws?ticket=`.
- Settings backend (`scripts/atlas_control.py`): 20 new `_AD` rows so every documented `ATLAS_*` key has a row, 16 keys became toggles, 3 selects (`ATLAS_GATES`, `ATLAS_MODE`, `ATLAS_SEAT_BACKEND`), 7 bounded numbers, and `ATLAS_TYPESAFE_URL` has kind `url`. Tests: `scripts/test_atlas_control.py`.

### Changed

- 5 internal keys moved from the settings catalog to `_INTERNAL` (not shown in the UI).
- Docs: `README.md`, `plugins/atlas/README.md`, `docs/architecture/atlas-workboard.md` and `docs/ROADMAP.md` use the new page list.

### Known

- herdr pane ids are not streamable through `term/ws`; only tmux targets stream in the drawer.
- The Needs-you wait time is blank when the API row has no `state_changed_at`.

## 13.0.0 - 2026-10-22

Command Center overhaul: the Terminal becomes a grid of real terminals, Settings becomes a categorized page with verified saves, and the operate pages collapse into one Agents surface. Plan: `docs/plans/2026-10-22_command-center-overhaul.md`. Breaking changes are listed first.

### Breaking changes

- Terminal page semantics. `#/terminal` is now a seat grid (one card per colony seat plus shell and TUI seats). `atlas_tui`, which the page used to stream as the whole page, is demoted to one TUI seat (`tui@host`). Anything that assumed a single full-page `atlas_tui` stream no longer holds.
- `#/colony`, `#/board` and `#/supervise` are aliases of `#/agents` (to the `roster`, `board` and `supervise` lenses). Colony is no longer a separate page.
- Shell-scope settings (the six rows the server used to refuse) are now writable. A save writes `~/.claude/settings.json` `env`, `~/.omp/agent/config.yml` `env`, and `~/.atlas/env.sh` (a block between `# >>> atlas managed >>>` and `# <<< atlas managed <<<`), plus one guarded `[ -f ~/.atlas/env.sh ] && . ~/.atlas/env.sh` line in `~/.zshenv` inside the same markers. Nothing outside the markers is touched.
- Terminal websocket auth is by single-use ticket: `POST /api/v2/term/ticket` returns `{ticket, expires_in: 30}`, then `ws?ticket=`. The old `token=` query form still works for one release and logs a deprecation line.
- The colony worker transport defaults to tmux whenever it is installed; `claude-bg` is only the fallback (or forced).

### Added

- Terminal (W1-U1, W1-U2): `GET /api/v2/term/seats?project=<root>|all` lists spaces and seats (`address, name, role, runtime, state, pane, target, kind, project, cwd, started_at, last_activity`); every colony space ends with a `shell@<space>` seat and the host space carries `shell@host` and `tui@host`. `kind=shell` on `term/ws` forks `$SHELL -l`. A PTY with no client frames for `ATLAS_TERM_IDLE_S` (default 900) closes with code 1000 reason `idle`. The page is an openrig-style grid of xterm cards, connects a card when it scrolls into view (at most 6 live sockets), enlarges on click, Enter or `?seat=` deep link, and shows an error line with Retry after 5 s without a frame. The lead seat attaches through `TMUX_PANE` (W3-U7, `7ab8f588`, `28824b4c`).
- Settings (W2-U3, W2-U4): every behavior knob carries `kind`, `options`, `range`, `effect`, `applies`, `scope` and `layers`; ranges are enforced on write. A write returns `{ok, key, wanted, layers[], applies}` and the UI shows `✓ verified` with the layers that read back, or `✗ not saved`. `ATLAS_OPTIMIZE_CMD` needs `confirm:true` (409 `needs_confirm`). The page is a sticky category nav with one category visible at a time and a filter across all of them. The model picker has Local, Cloud and All chips, sort by Latest, Size, Name or Popular, search, current/reset/capabilities, and a `Pull another...` job.
- Ollama API (`atlas_ollama.py`): `GET /api/v2/ollama/models|status`, `POST /api/v2/ollama/pull`, `GET /api/v2/ollama/jobs/<id>`, `DELETE /api/v2/ollama/models/<name>` (with `confirm:true`). Model-kind knobs are validated against the local list (400 `unknown_model`).
- Agents (W3-U5, W3-U6): one roster with `Roster`, `Supervise` and `Board` lenses and a single send path with the wave gate; Stop/Kill asks for confirmation and goes through the identity-checked colony kill (409 `member_dead`); Pause, Resume and Cancel are wired to the colony routes. The Board lens has loading, empty and error states with a stale banner. Channels refresh on the SSE `irc` event instead of a 5 s timer. The all-projects roster (Agents without `&project=`) exposes the same Stop, Pause, Resume and Cancel controls per worker seat, posting with that seat's own project root (finding W3-runtime-c, test `colony-embed.test.js`).
- Releases: `.github/workflows/release.yml` publishes a GitHub release `atlas <version>` (tag `atlas-v<version>`) when `plugin.json` changes on main, with the CHANGELOG section as notes (`scripts/release_notes.py`, exit 2 when missing or unreleased). docs-curator owns keeping the CHANGELOG release-ready. Contract tests tie `plugin.json`, `marketplace.json` and the CHANGELOG top version together (`34d6d99b`).

### Changed

- Docs and knob metadata match the code: `ATLAS_COLONY_TRANSPORT` knob default is `tmux`; contract test in `test_atlas_mux.py` (`77c7e803`).
- W2 contract fixes (`47158f65`): `modified_at`, `percent` and the status URL.
- Settings polish (`e14abd5e`): one-category view, range errors shown instead of silent clamping, inferred kinds, model picker current/reset/capabilities.
- Channels tests inject the send path instead of a global module mock (`b1fe6a9c`, finding W3-mockleak).
- Root and plugin READMEs: install versus update commands, current counts and pages (`a9d69f92`).
- Fallow baselines (`fallow-baselines/dead-code.json`, `health.json`, `dupes.json`) re-saved with fallow 3.26.0 so the plugin commit gate (`fallow audit`, gate new-only) passes again; the Oct 13-16 baselines matched 224 of 2064 health entries and blocked every commit from this checkout.
- Dead code (finding W3-deadcode): every fallow unused-export finding in sonicwall-mcp, panos-mcp and the dashboard JS is cleared (module-private where the only caller is in-file, deleted where nothing calls it, including the dead fleet overflow menu and the herdr tab/pane rename and close actions); `.fallowrc.json` exempts the dynamically imported `*Handler` exports and registers `theme-boot.js` as an entry; `usage-statusline.ts` render, computeTallies and scopedWindows are split into helpers under cyclomatic 20 with byte-identical output.
- Dead code, whole repo (finding W3-deadcode-2): every remaining fallow finding outside the vendored tree is cleared. `.fallowrc.json` ignores the vendored herdr-web-ui under `plugins/atlas/colony/`, skill templates and assets; registers the `_shared` templates, per-server dev scripts, the omp test preload and the ninjaone Cloudflare worker as entries; exempts the dynamically imported `*Handler` exports of all nine domain-based servers; and turns `unused-class-member` off under `mcp_node/*/src/` because the node SDKs mirror vendor endpoints the servers only partly consume. In code: `effectClassFor` and `annotationsFor` are module-private in the annotate-tool template and every copy; unused `_helpers` re-exports, list-tool helpers, `resetClient`, `errorResult`, knowbe4 `elicitText`/`elicitConfirmation`, cipp's unused type barrel and `ToolHandler.setServer`, and 20 omp/mod constants are removed or de-exported; `ToolResult` is declared once in `_shared/error-envelope.ts`; the omp `channels` <-> `hook-bridge` cycle is broken by `omp/fault-log.ts` and the dashboard `app.js` <-> `pages/agents.js` cycle by a direct `work.js` import.
- Live-UI checks are headless only: ui-runtime-tester and tool-routing forbid headed browser windows; Playwright MCP is driven with PLAYWRIGHT_MCP_HEADLESS=1. Root .prettierignore keeps the format_after_edit hook off markdown so agent frontmatter stays single-line.

### Removed

- The Terminal page's full-page `atlas_tui` stream and the old render path that polled captures for every card at once.
- Three of the four client send paths and the separate Colony page; the colony 8 s and channels 5 s refresh timers (replaced by SSE events); the unreachable `agents.js` channel-lens branch.

### Fixed

- Deterministic terminal JS tests (finding W1-U2-flake, `37d8a75a`).
- Cold load of `#/terminal` no longer lands on another page (deep-link race, W1-U2).
- W2 runtime failures fixed by the polish branch: Settings main height 25799 px at 1280 wide is now 1090 px with one visible category, and `99999999` for `ATLAS_TRIPWIRE_THRESHOLD` shows `not saved: 99999999 is outside 1..50` instead of being clamped to 50 and saved.
- Boot probes (finding W3-probe-home): the panos and sonicwall probes spawn the server with a throwaway `HOME`, because the shared env loader reads `~/.config/atlas/atlas.env` and `~/.claude/settings.json` through homedir() before the probe's missing `ATLAS_ENV_FILE`; a developer's real credentials made the panos probe fail ten cases on a machine with PANOS_ entries.

### Verified

Findings `W1-U1`, `W1-U2`, `W1-U2-flake`, `W1-runtime`, `W2-U3`, `W2-U4`, `W2-fix`, `W2-polish`, `W3-U5`, `W3-U6`, `W3-U7` (re-verified at `28824b4c` after a first rejection), `W3-mockleak`, `transport-default` and `releases` are `verified` in `.atlas/.run/findings.json`. Runtime verdicts, quoted:

- W1 (`.atlas/.run/cc-w1-runtime.md`): "The Terminal page renders an openrig-style grid of cards: real xterm terminals for shell and TUI seats (echo round trip proven in the shell, atlas_tui screen live in tui@host), placeholders for Claude seats without an attached terminal, working enlarge, Escape, Enter and deep link, and styling matching the plan tokens. Unverified: websocket 101 count, scroll restoration, and the 700 px mobile width (resize did not apply). No app console errors."
- W2 (`.atlas/.run/cc-w2-runtime.md`): "Settings saves are solid: stepper, model picker, shell-scope and theme writes all returned "✓ verified" with the written layers, API read-back matched, the managed env.sh/.zshenv block appeared in the temp HOME only, and the console and network were clean." It also failed two plan criteria (25799 px height, silent clamp); both are fixed in `e14abd5e` and the 1090 px height and the range error were re-observed in the W3 run.
- W3 (`.atlas/.run/cc-w3-runtime.md`): "W3 operate pages work headless: aliases redirect to the right lenses, Board shows counts and a clear offline card with Retry and clean recovery, Channels gets a posted note via SSE in about 1 s, Open terminal routes to the seat, and Settings is 1090 px tall with two columns and one category."
- Real home untouched in the W2 and W3 runs: `~/.atlas/env.sh` absent, `grep -c atlas ~/.zshenv` 0; port 7421 untouched.

### Known

A polish branch (`worker/w3-polish`) is in flight for these open items from `cc-w3-runtime.md`:

- `channel-sync.js:16` throws `TypeError: Illegal invocation` when the SSE connection is not live (`timers.set(tick, fallbackMs)` calls `setInterval` with `this = timers`), so the 30 s fallback poll never starts.
- The roster has no Stop, Kill, Pause, Resume or Cancel buttons (only "Open terminal" per row), and the Cards and List views show the runtime-not-running card; the kill confirm dialog could not be exercised.
- The Agents header says "No agents running" while the roster lists working members (it counts the runtime fleet only).
- The Settings status line keeps a stale `not saved` message after the value is restored.
- Not verified in W1: the websocket 101 count, scroll restoration after leaving an enlarged seat, and the 700 px width. In W3, "Enlarged seat" after Open terminal was not confirmed from text.

## 12.8.0 - 2026-10-22

Atlas statusline: the omp usage widget ships with atlas, and Claude Code gets the closest equivalent from the `statusLine` stdin JSON. Design: `docs/plans/2026-10-22_atlas-statusline.md`.

### Added

- omp: `omp/usage-statusline.ts` exports `registerUsageStatusline(pi)` and `USAGE_STATUSLINE_WIDGET_KEY`; `atlasOmpExtension` registers it unless `ATLAS_STATUSLINE=off` or a personal copy exists at `~/.omp/agent/extensions/usage-statusline.ts` or `<cwd>/.omp/extensions/usage-statusline.ts` (two copies would race on one widget key). `fallow` is found with `Bun.which("fallow")` only; the fallow column is skipped when it does not resolve.
- Claude Code: `scripts/atlas_statusline.py` (stdlib Python) renders rows from the `statusLine` stdin JSON. `install` writes `statusLine` into `~/.claude/settings.json` and saves the previous value once to `~/.atlas/statusline.previous.json`; `uninstall` restores it (or deletes the key); `--settings <path>` and `--width N` exist for tests.
- Both harnesses read the shared config file `~/.omp/agent/usage-statusline.json`, so one edit restyles both.
- Field mapping (Claude Code source for each omp element):

| omp element | Claude Code source |
|---|---|
| project | `workspace.current_dir` basename, else `cwd` |
| model and effort | `model.display_name`, `effort.level` (effort omitted when absent) |
| activity lane | `cost.total_duration_ms`, `cost.total_lines_added/removed`, rendered `2m14s · +12/-3 lines` |
| ctx | `context_window.current_usage` (input + cache_creation + cache_read) over `context_window_size`; `used_percentage` when `current_usage` is null; `--%` before the first call |
| 5h and 7d | `rate_limits.five_hour` / `seven_day` `used_percentage`, `resets_at`; empty track when `rate_limits` is absent |
| session | `cost.total_cost_usd`, `total_input_tokens + total_output_tokens`, cache % from `current_usage`; cost shows `plan` when `rate_limits` is present |
| provider row | one `anthropic` row, `model.id` shortened |
| fallow row | `fallow --root <cwd> impact statusline`, first line only when it starts with `fallow impact`; cached 60 s in `~/.atlas/statusline-fallow.cache` keyed by cwd |

### Excluded on Claude Code

- Critter lane, tok/s, tools N, N runs, multi-provider rows and `+N more`, and the pi-lens/ponytail row merge: no run span events exist there.

### Changed

- `omp/tsconfig.json` gains `paths` for pi-catalog and pi-tui so bun and tsc resolve the runtime imports of `usage-statusline.ts`.

### Verified

- `python3 -m unittest plugins/atlas/scripts/test_atlas_statusline.py`: Ran 7 tests, OK.
- `cd plugins/atlas/omp && bun test`: 476 pass, 0 fail.
- tsc: the two errors in `omp/index.ts:760` and `omp/mission-panel.ts:11` are unchanged from the committed baseline; no new errors.
- Smoke render of a subscriber fixture at width 120 (ANSI stripped, `ATLAS_FALLOW=off`):

```
📁  tech-tools   ⏱ 2m14s · +12/-3 lines     👾  Claude Opus 5.5  ·  high

📚  ctx  51% ▅▅▅▅▅▁▁▁▁  513.0k / 1M         │  💰  session         plan   391.7k tok  cache 99%
⏳  5h   62% ▅▅▅▅▅▅▁▁▁  4h39m anthropic     │  🔌  anthropic       plan   391.7k tok  claude-opus-5-5
📅  7d   18% ▅▅▁▁▁▁▁▁▁  6d15h anthropic     │
```

## 12.7.0 - 2026-10-21

New vendor `sonicwall`: SonicWall firewalls over the SonicOS 7.x REST API. `mcp_node/node-sonicwall` holds the client, `mcp_servers/sonicwall-mcp` the server; the bundle lands at `plugins/atlas/mcp/sonicwall/server.mjs` (1,019,315 bytes) and is registered in `.mcp.json` with six `CFG_SONICWALL_*` values (`SONICWALL_HOST`, `USERNAME`, `PASSWORD`, `PORT`, `VERIFY_TLS`, `SESSION_OVERRIDE`). Design contract: `docs/architecture/sonicwall-connector-design.md`.

### Added

- 41 tools: 29 read, 11 mutating (`DESTRUCTIVE:` prefixed) and 1 unprefixed mutating, the generic `sonicwall_request`. The inventory `mcp_servers/sonicwall-mcp/sonicos-endpoints.json` holds 2877 rows from the vendor swagger (SonicOS 7.3.2-7010).
- Auth: Basic auth over HTTPS; the session is held in process memory and the client re-logs in once on a 401. A 401 after login surfaces as error class `auth-session`. TFA, CHAP and Digest session security are out of scope for v1.
- Writes are staged only; `sonicwall_config_commit` is a separate call. Session override is off by default (`SONICWALL_SESSION_OVERRIDE`).
- `sonicwall_request` is allowlisted against the swagger inventory and carries a hard-deny list: restart, import, factory-default, delete-all (`/all-` and `DELETE .../all`), current-config export and auth endpoints.
- Wiring: `plugin.json` userConfig (six keys), `.env.template`, `atlas-setup` `vendors.md` and `connectors.md`, `references/connector-tool-disclosure.md` row, `test-mcp-tools.mjs` registration (floor 41), `test_connectors_wiring.py` (13 harness connectors).

### Changed

- The design tool table summed to 41 while the prose and harness said 48; corrected to 41 before merge (S2-U4 commit 7fc22c3e).
- The S2-U2 commit ran with `ATLAS_FALLOW=off`: the fallow findings are the shared connector pattern (dynamic-import domain exports, panos-pattern duplication), not new defects.

### Verified

Merged tree main at e8204552, evidence `.atlas/evidence/2026-10-21-S3-sonicwall-merged-verify.md`:

- `cd mcp_node/node-sonicwall && npm test`: vitest 1 file, 19 passed.
- `cd mcp_servers/sonicwall-mcp && npm run test:boot`: PROBE PASS; no-creds 2 tools; full 41 (read=29, mutating=11, unprefixed-mutating=1); CFG_-only through `_env/load.mjs` 41; six guard cases rejected locally.
- `node test-mcp-tools.mjs sonicwall`: PASS (placeholders) floor 41, 0 mismatches; PASS (no-creds) 2 meta tools.
- `test_connectors_wiring.py`: Ran 10 tests, OK. `test_atlas_contract.py`: Ran 108 tests, OK (skipped=3).

### Not shipped

- Live validation against an appliance. Next step: `sonicwall_status` under real `SONICWALL_*` credentials, expected to report `GET /version` output and `session.loggedIn: true`.
- TFA/CHAP/Digest login, VPN writes.

## 12.6.0 - 2026-10-20

The 2026-10-20 audit (`docs/plans/2026-10-20_atlas-feature-audit.md`) found every agent pinned to sonnet/low, docs contradicting code, 0 of 7 TUI defects fixed and silent web UI failures.
This release ships cost tiering, the Atlas Colony workspace TUI, a single-sourced status header, context cuts and the codex contract block.
Known: the installed-parity test stays red until the plugin is reinstalled; herdr-web-ui has 9 codex-binding tests that need a live herdr.

### Added

- Atlas Colony TUI workspace: `atlas_tui.py` gains the `colony` section, now the landing view of `--once` and the live loop, branded "ATLAS COLONY". SESSIONS lists every colony (transport, seat count, state, age) with its seats (lead first) and orphan `atlas-*` terminals; PEEK shows the seat pane tail. Two-pane at 100+ columns, stacked with a zoomed focused region below that. `W` returns to it, `1`/`2`/`3` focus a region, Tab cycles regions here (right-pane tabs elsewhere). Every SESSIONS row and region title has a click rect; `render()`/`hitmap()` normalize an unmarked snapshot.
- Colony TUI CHANNEL region: `chat_lines()` in `atlas_tui.py` renders the selected colony's channel as `HH:MM from > to  text [kind]`, newest last, lead rows tagged `(lead)`, TUI-sent rows `(you)`, a NEEDS strip first, `f` seat filter, PgUp/PgDn/Home/End scrolling with an "N new" title badge while scrolled up.
- Colony TUI STEER region: `i` (selected seat or lead), `b` (@all), `l` (@lead) and `m` open an input mode; `@name`/`@all`/`@lead` retarget; Enter writes a `steer` note on the colony channel (the lead gets "lead reads the board at its next turn" instead of a refusal); `h` holds/releases the selected seat (SESSIONS shows `held`, STEER title shows `(held)`); held seats refuse steering; `x` keeps the y/n stop gate. `SteerRegion` tests.
- Colony TUI keymap and mouse: `KEYMAP` table in `atlas_tui.py` drives colony/steer key dispatch and the help text (generated, with a no-duplicate-key contract test); `[ hold ]`/`[ release ]`/`[ @all ]`/`[ @lead ]` are clickable; the mouse wheel scrolls CHANNEL and moves the SESSIONS selection; stacked layouts keep CHANNEL at 4+ rows (PEEK degrades first).
- Colony TUI snapshot data: `atlas_colony_model.snapshot()` gains `chat` (per-channel last 100 notes with `seq/ts/from/to/kind/text/lead`, built from the already-tailed board files), `colony.seat_count` and `colony.age_s`, and `seat.held` (the `paused` flag in `colony_wave.json`, mtime-cached). `atlas_dash_colony` gains `hold_member` / `release_member` beside `kill_member`; the `/pause` and `/resume` routes now share the same `_hold` / `_release` helpers.
- Colony TUI golden harness: `scripts/fixtures/colony_snap.json` (tmux, herdr and claude-bg colonies, orphan terminal, chat, held seat, needs) and `scripts/test_colony_golden.py` pin `atlas_tui --once` frames at 100x30, 60x18 and 160x48 in `fixtures/golden/`. Regenerate deliberately with `ATLAS_GOLDEN_UPDATE=1`.
- Codex contract block: `scripts/atlas_codex_contract.py` renders the header rule, phases, evidence rule, dispatch spec blocks and tier table from `contracts/operating-contract.json`, `agents/*.md` and `REQUIRED_SPEC_BLOCKS` into a fenced `atlas:contract` block in the repo `AGENTS.md` (`--write` / `--check`; text outside the fence is untouched). Codex reads it but nothing enforces it.
- `plugins/atlas/omp/package.json` gains a `test` script (`bun test`), so the omp suite runs via `bun run test`. Baseline: 471 pass, 1 fail across 28 files. Known red: `channels.test.ts` "openLeadChannel: SessionStart opens the lead's channel with zero members, reusing the dispatch lead name" (fixed below).

### Changed

- Cost tiering: agent frontmatter now carries `model`, `effort`, `tier_allow`, `effort_allow` per `docs/plans/2026-10-20_atlas-tiering-design.md` (haiku: runner, schema-inventory, naming-glossary-audit, docs-auditor, explorer; medium effort: implementer, test-engineer, verifier, completeness-critic, rls-privilege-audit; planner high). `scope-matrix.json` seats gain `model`; new `db-audit` class takes `rls-privilege-audit` out of plain `audit/high`. `atlas_resolve.py` and `omp/resolve.ts` emit `model` per seat. `omp/gen-agents.ts` derives `thinkingLevel` from effort and passes through the allow lists. `squad-and-tiers.md` tier table updated; `TierTableContract` pins all four.
- Tripwire tier accept: a dispatch `model` (or `effort`) now passes when it is in the role's `tier_allow` (`effort_allow`) AND equals what `atlas_resolve` emits for the prompt's `SCOPE:` line, besides the three legacy accepts (pin, alias, parent model). No SCOPE line or an unloadable resolver accepts nothing new. The `model_override` deny names the role's `tier_allow` and the resolver's model; a new `effort_override` deny covers an `effort` arg outside the definition and the resolver.
- Status header template is single-sourced in `contracts/operating-contract.json` (`headerTemplate`, with `phases` and `headerFirstLinePattern`); session boot, gate (n) and omp `style.ts` read it and keep a literal only as the unreadable-contract fallback. Contract test guards against stray copies.
- Context cuts: the output style drops from 9,151 to 6,977 chars (header glyph/template text lives only in session_boot, the unenforced 12-line prose cap is gone, prose tightened with every rule kept once); `atlas-orchestrate/SKILL.md` loads `laws-and-gates.md`, `the-loop.md` and `squad-and-tiers.md` only on named triggers (unconditional load about 46.5 KB to 13.1 KB); the style, `omp/lead-addendum.md` (898 to 894 chars) and `subagent-kit.md` now share one TOOLS rule; new `ContextBudget` contract tests pin all three.

### Fixed

- Colony TUI lists registry-only colonies: a lead channel with no `lead_pid` and `last_activity` inside `ATLAS_COLONY_LIVE_WINDOW` (default 1800s) shows in SESSIONS (`in-proc`) and CHANNEL, its in-process subagents as pane-less seats (state from the latest board note). Merges with a team colony on the same channel; SESSIONS caps at 30 seats per colony with a `+N more` row; PEEK says `no pane (in-process subagent)`.
- Dashboard: fetch failures are no longer silent. `dashboard_ui/js/fetch-fail.js` adds one shared dismissable "Stale data" banner (page, endpoint, error, time, count; clears on the next success), reported from agents (channels), supervision lens (board), terminal (capture, snapshot), colony, overview (`/api/v2/health`) and the xterm preload in `app.js`.
- Dashboard reaper failures are visible: `/api/v2/health` has a `reaper` subsystem (`warn`, last 20 failures with path, exception class, message and time in `evidence[]`) instead of a log-only `reap_tick ... PermissionError` line.
- TUI degraded-data hardening: `atlas_tui.normalize_snapshot` fills seat/spec/project/terminal defaults once at load (no KeyError on a seat without `name`, no None format TypeError); `body_height()` is shared by `render` and `hitmap` (hit rows were off by one); an unknown `ui.tab` falls back to the table view; `attach_target` returns `attach failed (rc N)` and the `term` effect is wrapped like `attach`; `bridge_seq` strips BEL, ESC and `;` from cid/seat; the `capture()` call in the loop is documented as non-raising. `test_atlas_tui` gains `DegradedSnapshot` and the launch test no longer prints to stdout.
- TUI: STEER buttons no longer land on the wrong row when STEER is focused in the stacked layout.
- `atlas_mux.py` `cmd_spawn`: any exception raised after the member registers and before the pane exists (`_open_window`, `atlas_seats`) now leaves the member again before re-raising, so a failed spawn no longer strands a pane-less ghost on the colony board.
- `atlas_doctor` orchestration-wiring messages name the file actually scanned (`dispatch_tripwire_core.py` when the shim delegates to it) instead of always blaming `dispatch_tripwire.py`; a shim-plus-core pair with the markers in the core stays PASS.
- Tests: `test_atlas_team` follows the retiered matrix: team size and `max_parallel` are read from `atlas_resolve` instead of a hardcoded 5, and the omp team-level test expects the Claude-tier effort per role (completeness-critic medium); `_team_thinking` was already correct, the test premise was stale.
- Tests: omp `channels.test.ts` openLeadChannel test: fixture now creates `.atlas/.run` (the board marker `lead_channel_allowed` requires since 12.5.12); product code unchanged.
- Tests: `test_atlas_codex_contract.py` imports `_test_isolation`; `test_paired_verifier_no_block_condition_g` seeds a phased plan and channel report notes so gates (o) and (p) do not fire in a test aimed at (g). Product code unchanged.
- Tests: hooks suite baseline: `test_completion_gate.FailOpenUnreadablePayloadTest` now seeds a worker report note for the (p) colony-channel gate (the gate was right; the test dispatched 2 workers with no channel traffic), and `scripts/test_sweep_state.py` is plain `unittest` so it imports without pytest.
- Tests: `scripts/test_atlas_tui.py` order pollution: `curses` is imported once at module top (`mock.patch.dict(sys.modules)` evicted a lazy import and Python 3.15 refuses to reload `_curses`), and the lead-seat snapshot helpers deepcopy `SNAP` so they no longer mutate the shared colony pods that `test_topology_tree` reads.

### Docs

- In-process colonies in the colony workspace: documented in the atlas-tui skill and `docs/architecture/atlas-colony.md` (registry-backed, `ATLAS_COLONY_LIVE_WINDOW`, 30-seat cap, PEEK/`t`/steer/hold behavior).
- Colony workspace docs: atlas-tui skill rewritten for the colony workspace (full key table, mouse, hold, steer); "Colony workspace (TUI)" in `docs/architecture/atlas-colony.md`; "Reading and steering from the TUI" in `docs/architecture/atlas-channels.md`.
- Reconciled docs with code (`docs/plans/2026-10-20_atlas-feature-audit.md`): colony is tmux-default with herdr forceable (`references/dashboard-api.md:144`, `references/subagent-kit.md` mux section); bracketed correction to the 12.5.12 session-start wording; `docs/architecture/atlas-harness-parity.md` header states its reconcile version and rows (n)/(o) added; repo `CLAUDE.md` and `references/subagent-kit.md` carry the full dispatch contract with tripwire deny strings; `docs/architecture/atlas-colony.md` documents `ATLAS_COLONY=off` next to `ATLAS_CHANNELS=off`.

## 12.5.13 (2026-10-19)

### Fixed

- Session start opens the lead channel only where an atlas board already exists (`lead_channel_allowed`, shared by omp `channel-open --only-project` and Claude `session_boot`); a plain git repo no longer gets `.atlas/.run` just because a session started there.
- Scripts and hooks suites are green again (3643 passed; only the install-parity contract differs until this release is installed): `_lead_pid` binds the real `subprocess.run` so tests that patch it for other commands are unaffected; `spawn-team` tolerates a namespace without `--name`; `test_atlas_launch` follows the 12.5.0 transport contract (tmux by default, herdr only when forced); the isolation contract allows the deliberately short `TMUX_TMPDIR`; the `atlas-tui` skill uses `${CLAUDE_PLUGIN_ROOT}` (omp rewrites it to the live install) and passes skill conformance.

## 12.5.12 (2026-10-19)

### Fixed

- The session-start lead channel (12.5.11) created `.atlas/.run` in whatever directory a session started in. `channel-open --only-project` now opens it only in a real project (existing atlas board or a git repo [correction, 12.5.13: a git repo alone is not enough; `scripts/atlas_todo.py:1142-1149` requires `not_a_project_root(base) and is_project(base)`, i.e. an existing atlas board], never `$HOME`, `~/Downloads` or a bare temp root) and otherwise answers `{"skipped": "not_a_project"}` without writing; omp's `session_start` passes it. Dispatch-time opens are unchanged.

## 12.5.11 (2026-10-19)

### Fixed

- omp sessions started before `omp plugin upgrade atlas` silently ran no Python hooks afterwards: `omp/hook-bridge.ts` read `hooks.json` and set `CLAUDE_PLUGIN_ROOT` from the deleted install dir, so SessionStart never ran `session_boot.py` and a stale dashboard was never replaced. Every runtime read of scripts, hooks and contracts in `plugins/atlas/omp` (hook-bridge, agent-guard, channel-view, style, atlas-agents, contracts, mandates, resolve, run-state, worker-report, index) now resolves at call time via `pluginRoot()`/`pluginScript()` and falls back to the newest installed version. An unreadable `hooks.json` records a `StaleInstall` fault instead of failing silently; a missing `atlas_dashboard.py` in `session_boot` records a fault too.
- The lead's channel opens at session start (omp `session_start`, Claude `session_boot`), so your live session shows in the TUI as a colony with its lead seat before any dispatch.
- Stop marks the killed member finished (exit 137) so the seat shows dead at once; `kill_member` and the colony routes normalise the project path (`/var/folders` vs `/private/var`); TUI stop/msg/broadcast act on the seat's own project in all-projects mode; a failed snapshot shows a full-pane error with the diagnose command.

## 12.5.10 (2026-10-19)

### Fixed

- Dashboard heals itself after a plugin upgrade. A daemon whose install dir was deleted served `ui_missing` on every page until something ran `ensure`. A watchdog thread (`HEAL_CHECK_S`, 20 s) now re-execs into the newest sibling install (omp `tech-tools___atlas___<ver>`, Claude `<marketplace>/atlas/<ver>`) on the same port; the `ui_missing` reply names the exact `ensure` command.
- `atlas_tui.py --launch` no longer reuses a stale `atlas-tui` tmux session: it respawns its window with the current script and project (an old session from a deleted install rendered an empty TUI with no specs), and turns tmux `mouse on` for that session.
- Stop works for plain tmux colony panes: the kill ladder falls back to `tmux kill-pane` for panes in `atlas-*` sessions, then to the recorded pid.

### Changed

- Command Center TUI modelled on the OpenRig team workspace: the explorer tree lists each pod's seats; a WALL tab shows every seat's live output side by side (pane capture or transcript); the seat page is an agent detail (context, current activity, current work, queue, needs you, seat, communication, output); TERMINALS rows attach (Enter/click) or kill (`x`, y/n; never `atlas-tui` or non-`atlas-` sessions) atlas-mux sessions.
- Live leads (channel `lead_pid` alive) appear as seats with their own transcript and keep their colony listed. Empty TOPOLOGY explains what fills it; `a` toggles all projects; PROJECTS rows switch the watched project. Hints and HEALTH only offer `t term`/`x stop` and `tmux ok` when the seat or colony has panes.

## 12.5.9 (2026-10-19)

### Changed

- Command Center TUI is actionable. One click opens rows (no select-then-click). Visible buttons, all clickable: per seat `[ msg ]`, `[ view ]`, plus `[ term ]` and `[ stop ]` when the seat has a pane; per colony `[ msg all ]` and `[ refresh ]`; footer `[ ? help ]` and `[ q quit ]`. Keys: `m` msg, `v`/Enter view, `t` term, `x` stop (asks y/n), Esc back. `msg` posts a board note that the subagent reads on its next tool call. `stop` uses the dashboard's kill contract (`atlas_dash_colony.kill_member`); the lead and in-process subagents are never stoppable.
- Seat view always has content: the live pane, else the subagent's own transcript (omp `~/.omp/agent/sessions/*/*_<sid6>*/<name>.jsonl`, Claude `~/.claude/projects/*/*/subagents/agent-<id>.jsonl`, via `atlas_colony_model.transcript_tail`), else the worker log, else the seat's board notes.
- An omp subagent whose transcript ends with `session_exit` is shown `finished` at that time; the seat `now` column falls back to the transcript's latest line.
- `channel-open` runs its `ps` walk before taking the channel registry lock.

## 12.5.8 (2026-10-19)

### Fixed

- Command Center TUI works from any harness, not just Claude Code. omp gets a `/atlas-tui` extension command (`omp/tui-command.ts`) that pauses omp's renderer, runs `atlas_tui.py` in the same terminal and restores omp on `q`. The `atlas-tui` skill resolves the script relative to its own directory instead of `${CLAUDE_PLUGIN_ROOT}` (unset under Codex, stale in long-lived omp sessions). Outside tmux, `--launch` reuses the `atlas-tui` session and opens a visible iTerm / Terminal / Ghostty window attached to it, then falls back to the attach hint.
- Colony model: in-process subagent colonies (omp `task`, Claude Agent) report transport `subagent` instead of `claude-bg`, take `source.harness` and seat runtime from the channel's recorded `harness`, and are listed live while the lead process (`lead_pid`, recorded by `channel-open`) is alive. Previously a running pane-less colony was hidden.
- Colony seat addresses: seats whose role is the generic `subagent` are addressed by member name (`explorer-a@<colony>`) instead of `subagent-1@<colony>`, so the address no longer hides who the member is; all other roles unchanged.
- `channel-open` and the other plugin script invocations survive a stale install: script paths resolve lazily at call time and, when the live cache dir was deleted by `omp plugin upgrade atlas`, fall back to the newest sibling install that still ships the script - an omp session started before the upgrade keeps working instead of silently never opening channels.
- `channel-open`'s lead-pid detection makes one `ps -A` call (2 s timeout) instead of up to eight per-pid `ps` calls (5 s timeout each), so a dispatch hook can no longer stall ~40 s on a busy process table.

## 12.5.7 (2026-10-19)

### Fixed

- completion gate no longer prints a false "FAIL-OPEN ... unreadable" for Stop payloads with raw control characters (its readability probe now parses non-strictly like `load_payload`); `test_payload_guards` runs every registered hook against such a payload.
- `/api/v2/term/snapshot` is served from a process-wide single-flight cache with a 2 s TTL (keyed by project/all), so the rail and the Terminal page share one build and SPACES no longer sits on "Loading colonies..."; pi-lens error findings cleared in `atlas_dash_term.py`, `atlas_colony_model.py` and `test_atlas_dash_term.py` (tolerant `_i`/`_f` number coercion in the colony model).
- dashboard reads its plugin version once at import, so `/api/health`, the UI version meta and the update banner keep the running version after an upgrade deletes the old cache dir; the colony model gives finished colonies the 300 s grace without `ended_at` (latest of pane dead time, worker log mtime, team record mtime) and treats a pane-less seat whose recorded pid is gone as dead (`kill --run`, crashes).

## 12.5.6 (2026-10-19)

### Fixed

- `spawn-team` raises a `ValueError` naming the field for a non-integer team `count` / `max_parallel` instead of defaulting to 0/1.
- TUI: RECENT header shows the colony name; a second click within 400 ms (or on the selection) opens a colony or seat row; finished colonies are marked `✓ finished` and dimmed in the explorer and TABLE.
- Dashboard: the Command Center terminal persists across space switches and keeps its TUI selection; the TABLE renders full width at 1440 px.

### Added

- Snapshot: colonies carry `finished` (listed for 300 s after their last seat exits, then hidden; reaped colonies hide at once), `source.lead` falls back to the channel lead, and `source.label` is a ready-made display string.
- Dashboard: an "updated" banner when the dashboard version changes under an open page; the SPACES list updates live as colonies appear and finish.

## 12.5.5 (2026-10-19)

### Changed

- TUI TABLE sizes POD and SEAT to the colony's longest labels (caps 22/26, NOW gives up the space), so `completeness-critic` and `explorer-1` no longer truncate at ~150 columns.
- Colonies and agents have human names with their source session: the Terminal page, Colony page and the rail "This machine" rows show the colony `name` and `title`, a `from <harness> session <session> · lead <lead> · <project>` line, and seat addresses like `explorer-1@tui-review` with a role subtitle; ids stay in URLs.
- Terminal workspace labels follow the OpenRig team workspace: SPACES with a muted title line, `Agents · N` with role subtitles, `<name> / All agents`, `<name> / <address>` when enlarged, and `<N> agents in <name> · live tmux panes`.

### Added

- Clickable Command Center TUI in the web page: clicking the terminal focuses it, and opening a colony or seat in the TUI (private OSC 7717 `open;<colony>[;<seat>]`) switches the web workspace to that space or agent.

### Fixed

- The seat NOW column no longer shows a literal `$1: $2` placeholder.

## 12.5.4 (2026-10-19)

### Changed

- The terminal workspace page (`#/terminal`) is now named **Terminal** in the nav, mobile tabs, settings, page header (`<host> · Terminal`) and document title, with its own `terminal` icon, so it is distinct from the **Colony** roster page; its space list heading reads `SPACES`. No page is called "Atlas Colony" any more.
- Dashboard rail section "This machine" lists the live Atlas colonies from `term/snapshot` (id, project, state dot, seat count, link to `#/terminal?space=<id>`; `No colonies running` when none) instead of herdr workspaces, which stay on the herdr/integrations page only.
- `atlas_colony_model.snapshot` lists only colonies with work in progress: a seat that is working, idle or blocked on a live pane, or a team record under 3 minutes old whose panes are not up yet (`TEAM_GRACE_S`). Colonies whose seats are all finished or dead, or that have no live pane, are hidden; the 24h `TEAM_FRESH_S` path is gone.
- Atlas Command Center TUI opens on the first live colony with its `[ TABLE ]` selected, laid out like the OpenRig native TUI (CONFIG/HEALTH/filter lines, `POD SEAT RT MODEL CTX STATE Q WORK NOW ACTIONS` grouped by pod with `┈` rules, summary line, `── RECENT ──` board-note block with `#seq`); GRAPH draws `──▸` edges between pods; explorer tree arrow takes column 0 like the capture; the seat NOW column shows the latest tool row from the live pane (`ctx_read file:range`) before the board note. With no live colony it keeps the topology overview.

### Fixed

- `snapshot(all_projects=True)` never hides a live pane: a pane in a project subdirectory lists under that project root (not its cwd), and a non-team `atlas_mux.py spawn` pane is tagged `@atlas_worker` so it is listed whatever its cwd or registry (covered by `test_all_projects_skip_rule_keeps_live_panes`).
- `atlas_mux.py`: numeric record fields parse through a guarded `_num`, and `_release_team_channel` returns early without a channel or lead, so a malformed record no longer raises and pyright is clean.

## 12.5.3 (2026-10-19)

### Fixed

- Dashboard assets are never stale after an upgrade: `index.html`, `/ui/*` JS/CSS and vendor files are all served `Cache-Control: no-store` (covered by `test_static_assets_never_cached`), so a browser can't keep an old `app.js`/`terminal.js`.
- Command Center draws on small windows. The TUI no longer refuses below 80x24: it renders a compact layout (24-col explorer, narrower table columns, footer kept) down to 60x18 and only shows the one-line hint below that. The browser terminal steps the xterm font 13 -> 10 until the grid reaches 100x30 before the TUI falls back to compact.
- Command Center paints immediately (browser, 1440x900, All projects, 3 runs: first TUI frame 4.3-6.1 s -> 0.25 s, live colony data 4.3-6.1 s -> 1.0 s). The TUI draws its frame at once with `loading colonies…` and loads the snapshot in a background thread; the terminal page shows `starting Atlas Command Center…` until the first PTY byte; xterm css/js/fit load in parallel and start first thing in `boot()` so they no longer queue behind the API burst on the browser's 6-connection pool; the slow `/api/v2/projects` no longer gates the first route. `atlas_colony_model.snapshot(all_projects=True)` cold 1.0 s -> 0.6 s (warm 0.3 s): projects with no `.atlas/.run/teams` and no live pane are skipped, board files are read tail-only (newest files first) and cached by mtime, and specs/harness/herdr/rig availability is cached for 60 s. Snapshot output shape is unchanged.

## 12.5.2 (2026-10-19)

### Fixed

- Atlas Colony terminal works under "All projects": the ws `kind=tui` treats a missing, empty or `all` project as every project (`atlas_tui.py --all`) instead of 400 `bad_project`, `term/snapshot` accepts `project=all`, and `atlas_colony_model.snapshot(all_projects=True)` now reads teams, channels, todos and notes from every known project (colonies and seats carry `project`). The page asks with `all=1` and never sends `project=all`, shows the server's reason on a 4xx behind a failed ws, and the Command Center xterm fills its pane (CSS height chain plus a ResizeObserver refit). The Colony page lists every live colony grouped by project under All projects. Root cause of the clipped xterm: xterm gives its root the class `terminal`, which the generic log-view rule (`max-height: 340px; min-height: 120px`) also matched; that rule is now `.terminal:not(.xterm)`, so the Command Center and enlarged pane fill their surface (98% of `.tw-term` measured at 1600x1000 and 1200x800). Lint: `_test_isolation.py` uses `contextlib.suppress`; `_omp_error_lines` no longer calls `.get` on a possibly-None value.
- Command Center TUI fills the whole terminal and lists only real colonies. The PTY child now gets its winsize before exec and no `LINES`/`COLUMNS` env (ncurses let them override the tty size, so the TUI never followed the xterm or a browser resize), and the TUI repaints on `KEY_RESIZE` and uses the terminal's default colours. The TUI runs under `TERM=screen-256color`: ncurses' `xterm-256color` `rep` emitted a stray `\x01` for each `━` rule run, dropping the header/footer rules. `atlas_colony_model.snapshot` lists a colony only with a live pane or an un-reaped team record under 24h old, so old lead channels and aged teams no longer clutter the explorer, cards or Colony page.

## 12.5.1 (2026-10-16)

### Fixed

- tests and reaps never touch the user's default tmux server: `_test_isolation.py` and `omp/test-isolation.ts` point `TMUX_TMPDIR` at a private dir (killed at exit), `atlas_mux` kill/reap use exact `=session` targets (a bare `-t` prefix-matches, so run `w` could kill `atlas-work`), and a leaked per-test server in `RealTmuxViewTest` is gone; guard `scripts/test_tmux_isolation.py`.
- `bun test` from `plugins/atlas` no longer runs `colony/herdr-web-ui` tests (`pathIgnorePatterns` in `bunfig.toml`) and `omp/test-isolation.ts` points `HERDR_SOCKET` at a dead socket: run from there they used the live herdr and leaked blocked `herdr-web-ui-test-prompt-*` workspaces. Run them from `colony/herdr-web-ui`, whose bunfig gives them a private herdr session.

## 12.5.0 (2026-10-16)

### Added

- Atlas Colony terminal workspace (Command Center `#/terminal`): a live tmux card grid of every colony worker; Enlarge opens an interactive attach over a websocket PTY (`scripts/atlas_dash_term.py`, `js/pages/terminal.js`, vendored xterm.js + fit addon under `dashboard_ui/vendor/xterm/`).
- Atlas Command Center TUI, `/atlas-tui` (`scripts/atlas_tui.py`, `skills/atlas-tui/`), on a shared colony model (`scripts/atlas_colony_model.py`) that the dashboard also reads.
- Codex worker harness in `atlas_mux.py` / `atlas_panefeed.py` (stream fixture `scripts/fixtures/codex_stream.jsonl`).

### Changed

- tmux is the default colony transport whenever it is installed (session `atlas-<run>`, one window per worker); `claude-bg` is only the fallback and `ATLAS_COLONY_TRANSPORT=herdr|tmux|claude-bg` still forces one.
- Removed the herdr Terminal iframe page (`js/pages/herdr.js`); the Terminal page is the native tmux workspace.

### Fixed

- Agents tab: `joinAgents` joins on the store's real shape: the store reads `/api/v2/projects`, whose rows carry `root`. `root_path` (the `/api/projects` shape) is now also accepted defensively. The live join gives lead panes their project's open items.
- herdr-web-ui tests can no longer reach the user's default herdr socket (`scripts/test-herdr.ts`): without the isolated test session, `HERDR_SOCKET` is pointed at a dead socket unless explicitly set to a non-default one, so `prompt.contract.test.ts` stops leaking blocked `herdr-web-ui-test-prompt-*` workspaces into the live herdr.
- Completion gate (m): shell dirt that another session's `tool_calls` (any `is_sidechain`) wrote after this run's start is no longer blamed on this session, so a second session sharing the worktree no longer trips the "zero dispatches" block (`_other_session_writes`, `plugins/atlas/hooks/completion_gate_core.py`). Fails open on errors.
- Tripwire tests no longer depend on an inherited `CLAUDE_PLUGIN_ROOT`.
- The dispatch tripwire reads `effort_aliases`/`class_aliases` from `contracts/scope-matrix.json` (one alias table shared with the resolver).
- Conformance: `test-engineer` classed writable, description gains a `Use when` clause, `atlas-testing` references the testscope test and long references carry `## Contents`.
- Improve fix: the memory_capture miner regex is now lazy, so it no longer re-flags handled drops.
- Improve fix: `gate_block_loop` writes its friction row once per loop instead of once per block.
- Improve fix: formatter parse skips are no longer recorded as friction.
- Improve fix: the dispatch gate gives one combined deny, accepts effort/class aliases (`med`/`hi`/`lo`, `explore`/`research`/`feature`), scans every SCOPE line, and prints an omp paste block.
- Improve fix: native Grep/Glob is allowed outside the project root, and `model_misuse` is excluded from the mcp error rate.
- Improve fix: `session_ingest` backfills session facets.
- Improve fix: `colony_adherence` ignores worker sessions with 0 prompts.
- Improve fix: the scope resolver (`atlas_resolve.py`, `omp/resolve.ts`) accepts the same effort/class aliases as the dispatch gate, read from `contracts/scope-matrix.json`.
- CodeQL hardening in herdr-web-ui: markdown URL regexes use explicit character classes, ws submit/secret settlers are type-checked before call, `errorResponse` no longer returns raw exception text on 500 (logged server-side), Copilot token host match is exact, and site FAQ text strips stray `<`/`>`.
- CodeQL hardening in atlas Python scripts: dashboard agent-override and static-file paths and connector directories are realpath-contained before use, and the env-import and memory-capture-miner regexes no longer backtrack polynomially/exponentially.
- Completion gate (m) delegation mandate no longer false-blocks later turns of a session that already dispatched: code written through the shell (diffed against the SessionStart snapshot, so session-scoped) is now checked against session-wide dispatch evidence (`dispatches`/`events` on any run of the session, `tool_calls` and transcript without the run-start cutoff), while Write/Edit records stay run-scoped. It also recognises omp dispatches: `events`/`tool_calls` names match `Task`/`Agent` case-insensitively (omp's tool is lowercase `task`) and the transcript scan accepts omp's `toolCall` block alongside Claude's `tool_use`. Finding GATE-M-OMP-TASK.
- Atlas no longer scaffolds junk into `$HOME` or a non-project root. `scaffold_docs.py` refuses to run when the root is `$HOME` or lacks both a `.git` entry and a `docs/` dir (`plugins/atlas/skills/atlas-setup/scripts/scaffold_docs.py:480`). The unused `.atlas/nudge/` directory is removed from the scaffold, `session_boot` structure paths, and the gitignore seed; nudge hook state lives in `~/.atlas/hookstate` instead.
- `worker_inbox.drain` no longer creates a `<worker>.json.lock` file for an idle worker with no cursor (`plugins/atlas/hooks/worker_inbox.py`). Session boot prunes `.atlas/.run/inbox` and `.atlas/.run/autonames` files untouched for 7 days (`prune_run_state`, `plugins/atlas/hooks/session_boot_core.py:891-895`).
- `atlas_todo.sweep` archives manual board items past their TTL when their owner was set and is no longer live (`plugins/atlas/scripts/atlas_todo.py:699`); the sweep now runs on both Stop and SessionEnd (`ingest_session._sweep_todos`, `plugins/atlas/hooks/ingest_session.py:107`), not only when the dashboard Work tab opens. A finished worker's dispatch item is closed even without a report: `worker_report_gate_core.close_board_item` sets it to `blocked`, with evidence `worker finished without a valid report: <reason>` (`plugins/atlas/hooks/worker_report_gate_core.py:197-216`), not archived as `worker_finished`.
- Terminal panel no longer shows empty when herdr is up: `atlas_seats.agents()` returns the union of rig and herdr rows, deduped by `pane_id` (`plugins/atlas/scripts/atlas_seats.py:106-107`); `backend()` picks herdr when rig holds no rigs (`ATLAS_SEAT_BACKEND` still restricts). `atlas_seats.close_run` closes runs in every live source so mux reap tears down rigs too (`plugins/atlas/scripts/atlas_seats.py:128`); `atlas_rig.close_run` retries `rig down` with a throwaway tmux keepalive session when no tmux server exists, because `rig` read "no tmux server" as "seat not confirmed gone" and refused with `deleteBlocked` (`plugins/atlas/scripts/atlas_rig.py:415-428`).
- Empty colony view fixed: dashboard colony handlers normalize the picked project to its repo root (`_repo_root`, `plugins/atlas/scripts/atlas_dash_colony.py:724`); the dashboard project list and `reap_tick` drop junk rows ($HOME, subdirs of other repos, `.claude/worktrees`, `~/.omp/wt`, the omp plugin cache, `~/.atlas/worktrees`) via `_junk_root` (`plugins/atlas/scripts/atlas_dashboard.py:715-718,2986-2993`).
- Mux reap now marks team members finished and leaves the lead channel; `atlas_mux status` usage names `--run|--team` (`plugins/atlas/scripts/atlas_mux.py`).
- `atlas_faults.record` no longer writes the real `~/.atlas/hook-faults.jsonl` when `PYTEST_CURRENT_TEST` is set and `ATLAS_HOME` is unset, so tests cannot pollute it again (116 rows on 2026-10-06 came from tests) (`plugins/atlas/scripts/atlas_faults.py:65-72`).
- `atlas_mux._log_tmux_failure` writes its failure log to the nearest ancestor directory that has a real `.atlas/.run`, not the cwd, and never creates `.atlas` itself (`plugins/atlas/scripts/atlas_mux.py:187-205`).
- An omp worker's final yield report came through as "Result submitted.", so `check_report` did not read it as STATUS/STEPS text and the board item stayed open; 58 more items ended with empty final text. `renderReport` turns the yield's `details.data` report into the STATUS text protocol `check_report` reads, and `finalReportOf` uses it for the newest `toolResult` message (`plugins/atlas/omp/stop-bridge.ts:360-389`). When the final text is still empty, `finalReportOf` now falls back to the newest non-empty assistant text or yield report instead of leaving the item open (`plugins/atlas/omp/stop-bridge.ts:385-391`).
- omp dispatch board items had `origin: manual` and no board-item marker, so they were indistinguishable from a human's own notes. They now get `origin: dispatch` and a `BOARD ITEM: <id>` line in the worker prompt (`plugins/atlas/omp/channels.ts:126-146`). `atlas_todo add --origin` was silently dropped before; the flag is now read and passed through (`plugins/atlas/scripts/atlas_todo.py:1816,1853`). The Agents Tasks tab still joins an omp worker to its board item by owner name.
- The Agents Tasks tab joined only on `owner == pane title`, so a lead pane (titled with its own prompt text, not a worker name) showed no tasks for its in-process subagents, which have no pane of their own. It now falls back to the lead's project's open and in-progress board items when no owner matches (`plugins/atlas/scripts/dashboard_ui/js/agents-store.js:94-99`); `projectFor` now matches a project root that ends in a trailing slash (`plugins/atlas/scripts/dashboard_ui/js/agents-store.js:68-75`).
- `worker_report_gate_core.check_report` runs the FAILING_RE check on the last numbered EVIDENCE row only, not on every row. A TDD report with an early red row and a later green row now passes (`plugins/atlas/hooks/worker_report_gate_core.py`).
- `atlas_todo.sweep` no longer age-archives a board item whose status is `blocked`.
- Dashboard: `_todo_view` now maps status `blocked` to the UI `blocked` state (before, only the `blocked` flag set it, so a blocked item showed as open) and exposes `session_id` and `channel`. `build_agents` copies each pane's `session_id`. `agents-store` matches a lead pane's tasks by `session_id` or its `lead-<sid6>` channel, and falls back to the project's open items when neither matches.
- `atlas_herdr._agent_row` exposes `session_id` (the file stem only, never the full path). New `plugins/atlas/conftest.py` pins `HERDR_SOCKET_PATH`, so tests can no longer reach the live herdr server.
- `atlas_doctor.self_manifest` falls back to its own manifest when `CLAUDE_PLUGIN_ROOT` points at a removed install. This was the cause of the `miner:recurring_friction` ENOENT faults reported against 12.4.4.
- `atlas_db.reap_stale_worker_runs`: the dashboard `reap_tick` now closes worker runs idle for over 1 hour; before, only the lead Stop hook closed them, so runs of dead workers stayed open (`plugins/atlas/scripts/atlas_db.py:669`).
- New `plugins/atlas/bunfig.toml`: `bun test` run from `plugins/atlas` preloads test isolation so `ATLAS_HOME` is a temp dir; 4 `convert exploded` rows in the real `~/.atlas` came from such a run. `stop-bridge.test.ts` anchors its python spawn to `import.meta.dir`, so it passes from either cwd.
- Dashboard `status: blocked` now writes board status `blocked` through `atlas_todo.set_status` (the board is the single source) instead of setting the legacy `blocked` flag; `_todo_view` still honors a legacy flag.

## 12.4.6 (2026-10-14)

### Added

- `atlas-testing` skill (`plugins/atlas/skills/atlas-testing/`): plans, generates, and runs tests in any language - detects the stack and existing tests, maps gaps across every testing type (unit through mutation, fuzz, load, security, accessibility), recommends the highest-value next test, writes it, runs it, and reports evidence. Ships a canonical testing-type taxonomy, per-language reference files, and the read-only `testscope.py` detector (detect/gaps/commands). Use to add tests, choose a test strategy, or find what testing is missing.
- `atlas:test-engineer` agent (`plugins/atlas/agents/test-engineer.md`, sonnet/low): authors and runs tests for ONE bounded slice per the atlas-testing skill; proves each new test fails against a seeded fault (or mutation) and passes on real code; reports exact commands, outputs, pass/fail counts, and mutation killed/survived. Never weakens assertions or deletes failing tests to go green; never edits production code unless the brief says so. Registered in the omp colony map (`omp/atlas-agents.ts`) and regenerated into `omp/agents/test-engineer.md`.
- Scope matrix `test` task class (`contracts/scope-matrix.json`): (low/medium/high) team shapes dispatching `test-engineer` (worktree isolation from medium), with a `test/high` parity row in `omp/resolve.test.ts`.

## 12.4.5 (2026-10-14)

### Fixed

- `atlas_herdr ensure` now starts the headless herdr server itself (`ensure_server`, up to 5 s) before reporting unavailable; when it still cannot start, the message points at `$ATLAS_HOME/herdr-ensure.log` instead of telling the user to run `herdr` in a terminal.

## 12.4.4 (2026-10-14)

### Fixed

- omp `agent-guard.ts` now denies misused `write`/`edit` calls for every role including the lead: a bare tool name or `mcp__*` device name as path, a prose/JSON/multi-line path, swapped args (`content` = `agent://...` with a non-scheme path), and `full` / `100-150` content over an existing file larger than 200 bytes. The deny names the right forms (`agent://<id>`, `xd://<tool>`, `read`).
- atlas no longer writes `.atlas/.run` into non-project dirs such as `~` and `~/Downloads`: `reap_channels` and `sweep` return early unless `<root>/.atlas/.run` already exists, the dashboard reaper skips such rows (and `_junk_root` rows), `_reg_update` rewrites `channels.json` only when it changed, session boot skips todo carry-over and channel reaping for a dir with neither `.atlas/.run` nor `.git` (and never for `$HOME`/`~/Downloads`), and `register_project` refuses only exactly `$HOME`, exactly `~/Downloads` and the bare temp roots (children such as `~/Downloads/clippy` register normally).
- dashboard data (2026-10-14 runtime audit, `docs/audits/2026-10-14_atlas-runtime-audit.md`): Projects counts live agents by project root, matching the Agents page; Overview labels silent failures as occurrences and Health shows "N distinct, M occurrences"; Channels hides fixture, scratch, home dot-dir and missing roots plus idle leads replaced by a newer lead (no data deleted); Activity and Improve fold empty, scratch, worktree and e2e roots into "Unattributed"; project lists require a real project root (own `.git`, or `docs/`, `pyproject.toml`, `package.json` outside another repo); `/api/projects?editable=1` no longer hides projects idle over 14 days; the HTTP `Server` header carries the plugin.json version instead of `AtlasDashboard/1.2`; remeasure of a finding the miner no longer reports returns 200 `not_reproduced` instead of 422.
- dashboard frontend: workspace groups with no label fall back to the folder name or "Unassigned"; Terminal is in the nav and mobile tabs and saved aliases to it survive; `agents?lens=colony` opens the Colony page; Settings shows an error with Retry when the project list fails to load; the mobile idle strip shows its "N idle" text.
- `atlas_rig.py`: the `rig ps` probe is cached for 3 s under a lock with a 3 s timeout, and timed-out probes kill their process group. `/api/v2/channels` had spawned one uncached `rig ps` per project root and could hang for minutes; it now answers in under 3 s.

## 12.4.3 (2026-10-14)

### Fixed

- dashboard: fallow new-only findings cleared, no behavior change. Branching in `layersFrom`, `captureDisplay`, the capture poll tick, `failureAction`, `fixCommands`, `failureTone` and the dismiss handler moved into small helpers; shell.css duplicate blocks and complex selectors simplified (the attention pill wrapper now reuses `.pg-inline`).

## 12.4.2 (2026-10-14)

### Added

OpenRig seat backend. The colony's worker panes now run on [OpenRig](https://openrig.dev) (`@openrig/cli` 0.6.10, Apache-2.0) instead of herdr, hidden behind one facade. Nothing is launched by hand: the session boot installs, starts and checks the runtime silently. Evidence: `.atlas/evidence/openrig-spike.md`, `.atlas/evidence/openrig-adapter-live.md`.

- `scripts/atlas_rig.py`: OpenRig adapter with the same public surface as `atlas_herdr.py` (`status`, `ensure`, `ensure_server`, `list_panes`, `create_pane`, `close_pane`, `close_run`, `pane_live`, `send_prompt`, `agents`, plus `capture` and `install`). Every call goes through the `rig` CLI with `--json`; health is `GET /healthz`. Workers are `terminal` seats (one rig per run or team id, pod `w`, one member per worker; `rig add` grows a live rig), so the worker command and its `ATLAS_*` env pins are unchanged. `rig send` uses `--raw`.
- Private install and isolation: `install()` runs `npm install --prefix $ATLAS_HOME/openrig/npm @openrig/cli@<RIG_VERSION>` (Node 22 or 24 required; log in `$ATLAS_HOME/openrig/install.log`); the daemon runs with `OPENRIG_HOME=$ATLAS_HOME/openrig/home`, `--no-kernel`, `--host 127.0.0.1 --port 7437` (`ATLAS_RIG_PORT`), `CODEX_HOME` inside that home. The daemon vendors three skills into `~/.claude/skills` and `~/.agents/skills` on every boot and has no switch for it; `ensure_server()` removes marker-bearing copies and leaves empty marker-less directories, which the daemon then skips.
- `scripts/atlas_seats.py`: seat-backend facade. `backend()` returns `rig` when the binary exists or Node 22/24 and npm are present, else `herdr` when herdr is installed, else `none`; `ATLAS_SEAT_BACKEND=rig|herdr|off` overrides. `status()` adds `backend` and `web_ui`. CLI: `backend | status | ensure | list-panes | agents`.
- Silent autostart: SessionStart `ensure_colony` routes through `atlas_seats`. On the rig backend it refreshes `$ATLAS_HOME/seat-status-cache.json` (600s TTL) and spawns `atlas_seats.py ensure` detached when the daemon is down; it prints nothing on success or failure (failures go to `colony-boot.log` and `seat-ensure.log`). `ATLAS_HERDR_AUTOSTART=off` and `ATLAS_COLONY=off` keep their meaning. The dashboard autostart (`ensure_dashboard`) was already in place.
- `atlas_mux.py` spawns, lists and closes pane workers through `atlas_seats`; `_seats_up()` is the one liveness check. With a seat backend up, every worker (not only omp) runs as a managed seat unless `ATLAS_COLONY_TRANSPORT` forces `claude-bg` or `tmux`; with seats down the old defaults hold. `spawn-team` uses one rig per team id (tmux layout stays the fallback), `reap` calls `close_run(team_id)`, `wait` skips tmux pane probing for seat teams.
- Dashboard, `atlas_launch` and `atlas_remote` call `atlas_seats`; herdr-only helpers (`rpc`, `web_url`, tabs, sessions, `pane.read`) stay behind `backend() == "herdr"`. New `GET /api/v2/herd/capture?pane=ID&lines=N` (token-gated, ANSI stripped, secrets redacted; 400 no pane, 501 on herdr, 502 capture failure); peek on the rig backend reads through it.
- Dashboard UI is backend-neutral: user-visible "herdr" wording is now "agent runtime" (degraded state, "Start runtime" button, Terminal page). The agents store reads `herd/status`; when `web_ui` is false the inspector Terminal tab renders a read-only text view polled from `herd/capture` every 2s (`js/capture-view.js`) instead of the herdr iframe. The herdr-projects and file-viewer plugin headings keep their product names.

### Fixed

- omp advisor gate: captures nit and unrated notes too, caps stop refusals per user turn instead of per session, and reminds the model of open advisor items at each prompt so `done` is not reached with them open. Contract text (orchestrator output style, operating-contract) lists open advisor items as a not-done condition.

- Colony boot no longer swallows failures silently: `ensure_colony()` appends `<ts> ensure_colony: <stage> <reason>` to `$ATLAS_HOME/colony-boot.log` when `ensure_server()` fails, when no backend is available, or when boot raises (terminal output unchanged).
- `atlas_herdr ensure` no longer claims Atlas cannot start herdr; the message says autostart failed or is disabled and points at `colony-boot.log`.
- Dashboard reaper (`reap_tick`) logs swallowed errors at WARNING via the `atlas.dashboard` logger, once per distinct message per process.
- Hook-fault accounting: the doctor and the dashboard share `atlas_faults.live_faults` (drops quiet formatter skips and other-install rows), so both report the same count. `format_after_edit` already recorded a missing formatter as friction, never a fault; the 366 legacy rows came from older installs.
- Dispatch tripwire PostToolUse no longer logs a subagent's Bash/Edit calls as the lead's inline ops (subagents share the lead's session_id; `agent_id` marks them), so an explorer's work can no longer trip the lead's deny tier. Dispatch markers are unchanged.
- Test pollution: `test_atlas_doctor.AtlasDoctorTest.setUp` set `CLAUDE_PLUGIN_ROOT` before its `mock.patch.dict` snapshot, so the temp path leaked into later modules and made two `test_dispatch_tripwire` absolute-path tests fail only in full-suite runs. Herdr route tests pin `ATLAS_SEAT_BACKEND=herdr`.
- `atlas_doctor` orchestration-wiring check scans `dispatch_tripwire_core.py` as well as the `dispatch_tripwire.py` shim, so healthy 12.4.1+ installs no longer report a missing ORCH_SKILLS / mark_orchestrating.
- omp Mission Control widget: age and title clock roll over to hours/days, saturated lane bars draw an empty track, plain-named workers show role `task`, and omp todo phase names (Setup, Audit, Deliver) map to rail phases.
- A valid STATUS: DONE worker report now reaps its member and completes its board item on every path: the item is joined by the dispatch prompt's `BOARD ITEM:` id recorded on the member (lead-written CHANNEL: prompts have no owned item), omp's `member-finish --message` settles item and channel like Claude's SubagentStop, and the routing gate ignores native Bash in omp sessions.
- herdr auto-start: `atlas_herdr.ensure_server()` runs `herdr server` detached at session boot (`ATLAS_HERDR_AUTOSTART=off` disables). Dashboard `POST /api/v2/herd/server/start` and a "Start herdr" button replace the Copy "herdr" block on Agents and the sidebar.
- Board and colony hygiene: `carry_over` no longer refreshes `updated_at`; carried items get `carries`/`carried_at` and are archived (`carry_expired`) after 24h or 2 carries. `reap_channels` treats a dead recorded pid as stale and uses a 2h lead idle TTL (`ATLAS_LEAD_IDLE_TTL`); it runs at session boot and every 5 min from the dashboard (`reap_tick`).
- tmux teams (`atlas_mux.py`): `remain-on-exit` is set in the same tmux call as `new-session`, so a fast-exiting first worker no longer kills the session; dead-at-spawn panes error; worker briefs pass explicit `--root`/`--channel`/`--owner` and an unresolved `$CLAUDE_PLUGIN_ROOT` script path; wait detects dead panes; tmux failures are logged to `.atlas/.run/logs/atlas_mux.log`.
- SubagentStop falls back to a member match by `<role>-` name when no agentId mapping exists (exactly one candidate; an ambiguous match logs a fault).
- Self-fix: a launch must be confirmed live within 5s or it counts as a failed attempt; finished workers (commits ahead, clean tree, idle 5 min) are detected and verified; `recurring_friction` findings with no events in 24h are skipped ("waiting for window to age out"); Improve text is transport-neutral.
- Dashboard noise: legacy "formatter skipped: missing|parse" fault rows no longer count as hook crashes; regressions are deduped to the newest row per finding with `finding_id`; the Stop-breaker is warn (not fail) with `session_id`; KPI hints name their window.
- `classify_error`: EPERM/operation not permitted and context-gateway withheld map to environment; `ctx_execute` selector misuse maps to model_misuse; a missing atlas script path maps to environment (stale install), not tool_fault.
- Health and Overview actions: Dismiss (`POST /api/v2/dismiss`, stored in `~/.atlas/dashboard-dismissed.json`, reopens on recurrence, excluded from attention and the badge), a Restore list, info tone for not-atlas-fault kinds, Open in Improve, Copy session id, a "Copy diagnostic command" label, and no more disabled "No fix command". Stale omp install fix: `omp plugin upgrade atlas`, then restart omp sessions.
- omp worker-report no longer faults on a non-object dispatch `outputSchema`; Settings shows Firstmate as "not installed (optional)".


## 12.4.1 (2026-10-14)

### Changed
- Performance: completion_gate, dispatch_tripwire, prompt_optimizer, session_boot and worker_report_gate are thin shims over `*_core.py` modules, so Python caches their bytecode instead of recompiling the script on every call. worker_inbox skips the atlas_todo import when no board notes dir exists. The 12.4.0 prompt optimizer and worker_report_gate changes are carried into the core files.

## 12.4.0 (2026-10-14)

### Added
- Band footer is a row of clickable Buttons `r: route  t: team  c: channel  g: gates  o: board`; `o` toggles the todo board panel. Hotkeys are unique per site and checked against Claude Code default keybindings. Verified live in tmux (keys and an SGR mouse click); mod tests pass on main.
- Role characters: a 3-cell face per role (role eyes, state mouth); running cycles 5 frames, thinking 3, done/failed/blocked one. Drawn in Claude band lanes, omp lanes and the tmux pane header (4 Hz); a Python mirror test guards drift.
- Shared todo board panel: collapsed animated progress bar, expanded one row per item. Each atlas dispatch creates a board item (owner, role, BOARD ITEM id in the prompt); a valid `STATUS: DONE` report completes it with evidence; BLOCKED or FAILED marks it blocked (new `blocked` status). Unit-tested. `ATLAS_TODO_EXPANDED=1` in omp.
- `atlas_mux.py status --team T` lists every team pane (member, role, pane id, alive/dead, command, exit status, last note); pane titles are "name [role]". Live private-tmux e2e test.
- Colony IRC: lead kickoff note at spawn-team and wrap-up note at reap; the run-worker wrapper posts each worker's start note; the brief asks for a progress note, peer sync and one reply per peer note. Worker brief 1147 -> 635 bytes. Claude team workers get `--allowedTools` for lean-ctx, context-mode and serena navigation (fixes ctx_shell permission denials). Projected 20-23 channel messages per 3-worker team vs 12 (projection, not measured live).
- omp worker panes run `omp --mode json` and `atlas_panefeed` renders their tool rows; Claude team workers record per-call timestamps so omp lanes draw sparklines.
- `scripts/validate_skills.py` checks every skill (37/37 pass) and runs in the scripts suite.
- Matt Pocock loops: atlas-debug red feedback loop first, atlas-plan tracer-bullet slices, atlas-refactor deep modules and glossary, atlas-orchestrate red-green per step, atlas-optimize names bench_hooks and scorecard.
- Telemetry: atlas.db schema version gate (`PRAGMA user_version`), Agent-tool dispatches get a wave id, model ids normalized (`anthropic/claude-sonnet-5-5:medium` -> `sonnet`), `wave_id` is TEXT with rows kept. `bench_hooks.py` gains a `wall` column.

### Changed
- Prompt optimizer runs only on a trigger prefix (`opt:`, `optimize:`, `++`, or ATLAS_OPTIMIZE_TRIGGER) or the /atlas-prompt slash command; ATLAS_OPTIMIZE=always no longer auto-runs; atlas-prompt is no longer model-invoked. The optimized spec now carries an `## Output style` directive telling the executing agent to write in ASDSTE-100 Simplified Technical English at about 80%; the optimizer keeps the user's own wording.
- Skills 50 -> 37 by merging into modes of existing skills: atlas + atlas-tour -> atlas-setup tour; atlas-test-browser -> atlas-dogfood smoke; atlas-polish + atlas-component -> atlas-frontend; atlas-babysit-pr -> atlas-run-watch `pr:<N>`; atlas-pov -> atlas-bakeoff verdict; atlas-strategy -> atlas-brainstorm strategy; atlas-feature -> atlas-orchestrate feature flow; atlas-commit -> atlas-ship commit-only; atlas-promote -> atlas-status announce; atlas-launch -> atlas-audit act; atlas-feedback-analysis -> atlas-sweep analyze.
- Every worker role runs on sonnet at low effort; scope matrix efforts are all low; omp thinking is off or low. Lead contract adds a step loop (one worker = one task + one test; read STATUS, end it, spawn fresh for the next step). It is a contract line only; nothing automates it.
- Performance: Stop hooks 5 processes -> 2 (`stop_tail.py`), Stop sum 194 -> 90 ms; import deferral in fallow_gate, bash_advisor, recall_gate, docs_drift_watch, format_after_edit, memory_capture.
- Context: skill descriptions 14016 -> 7744 bytes, output style 10328 -> about 9100 bytes, agent definitions 107457 -> 86754 bytes, boot memory deduped.
- Operating contract: the inline-op counter resets at each user prompt; `lean-ctx -c '<cmd>'` read-only commands classify as read-only (mutations still deny); deny text names the unresolved CLAUDE_PLUGIN_ROOT path.

### Fixed
- Mod controls did nothing (user report): the old hint advertised keys the band did not have and said "ctrl+x" where the engine needs ctrl+x then Tab. Also fixed open-first "unasked below 144 columns" and the narrow-pane strip fit.
- Misleading pricing removed: no dollar cost in the band title, idle summary, turn receipt or omp panel. The engine exposes no per-turn token count, so none is shown.
- Gate correctness: scorecard gate probes 11/99 wrong -> 0/100; fallow gate audits `sh -c 'git commit'` and `bash -c "git push"`; the worker report gate no longer shares one marker for reports without agent_id and blocks DONE reports whose evidence shows failures; spawn probe 0/8 -> 8/8; colony accuracy null -> 3/3.

### Audit
- Utilization: 412/418 non-test plugin files are referenced; none dead.

## 12.3.1

### Fixed
- mod band: a calm idle band with an amber gate chip, last-wave counts per wave, team lanes in the lead band, the phase kept when blocked with a BLOCKED chip, and honest denied cards.
- `spawn-team`, `resolve`, `wait` and `reap` are never denied by the dispatch gates, and `spawn-team` resets the inline-op count.
- SessionStart guidance and the SCOPE deny text use absolute plugin paths.
- Stop gate (p) counts the notes of reaped team members.
- Wave logging is idempotent and records each member's model.
- omp: the idle panel returns after reap, the phase rail follows the live phase, tool chips are coherent, team thinking levels come from role effort, and the team channel is reaped.
- omp lanes unwrap lean-ctx and env-prefixed commands the same way pane feeds do.
- Team pane feed counts new tokens with cached tokens shown separately, shows real tool counts, draws full-width bars, balances layouts and colors headers by role.

## 12.3.0

Folds in the unreleased 12.2.1 fixes.

### Added
- Bold truecolor Mission Control band (`mod/band.tsx`): gradient title bar, phase pills, state and tool chips, eighth-block elapsed bars, per-worker sparklines, IRC ticker and gate chips.
- Filled worker cards and notification rows in the transcript, plus a pill reply header (`mod/`).
- tmux team in one tiled, styled window; the truecolor pane feed (`scripts/atlas_panefeed.py`) shows tool chips, unwrapped commands and a sticky status line.
- omp bold Mission Control widget with team lanes, live tool and target, and sparklines.

### Changed
- The SCOPE gate in `dispatch_tripwire` fires on every turn and runs before the first-offense spec advisory.
- Team waves are logged with a `wave_id`, panes are sized, and each lead gets its own team channel.
- mod lanes keep the last tool, the phase rail follows the live phase, cards show result lines, and team lanes are read from pane logs.

### Fixed
- omp team workers run with `--no-session` and exit when done.
- `atlas_mux.py reap` is idempotent and removes worker briefs.
- `atlas_doctor.py` resolves its own plugin and marketplace and ignores formatter skips and other installs.
- omp `atlas_team` passes the lead session to `spawn-team`.

## 12.2.0

### Added
- Mission Control band (`mod/band.tsx`): the band is a framed multi-row panel with a header phase rail, one lane per live worker (spinner, name, role, tool, target, elapsed bar that fills over two minutes), a 2-row channel ticker and a gates/todos footer. Width tiers: >= 120 full, 80-119 no role/target, < 80 header only; a short row budget drops lanes, then the ticker, then the footer. An unasked pane is placed only from 144 columns (`DOCK_MIN_COLUMNS`).
- Transcript worker cards, wave strips and channel bubbles (`mod/transcript/cards.tsx`): atlas dispatches render as cards with role, GOAL line and result; a parallel group of 2+ atlas dispatches renders as a wave strip; agent messages render as `#atlas <from> > lead` bubbles.
- `atlas_mux.py spawn-team --class C --effort E [--paths] --task|--task-file`: a team sized by the scope resolver, spawned as tmux panes (session `atlas-<team_id>`, `max_parallel` semaphore), with `wait --team T` (exit, duration, last STATUS per member) and `reap --team T` (kill session, exit notes, channel reap, archive record). Falls back to `claude-bg` when tmux is missing.
- Branded live pane feed (`scripts/atlas_panefeed.py`): tmux workers run `claude -p --output-format stream-json --verbose`, and the pane shows an ATLAS header plus one line per tool call and the result.
- omp `atlas_team` tool (`omp/team-tool.ts`): `spawn | wait | reap` for an omp lead; not registered in worker sessions.
- omp Mission Control widget (`omp/mission-panel.ts`): framed panel, phase rail, worker lanes, channel ticker, and real gate status from `atlas_gates.py` (async, 10 s cache).
- `scripts/bench_hooks.py`: per-event and per-hook median/p90 latency harness (`--root` for A/B against another tree).

### Changed
- Resolver plus tmux team is the default orchestration flow (output style, `atlas-orchestrate` skill references, omp lead addendum).
- `dispatch_tripwire` denies an `atlas:*` dispatch without a resolvable `SCOPE: <class>/<effort>` line, or whose role is in the matrix but not on the resolved team. `ATLAS_SCOPE_GATE=off` downgrades the deny to an advisory. A 2nd atlas dispatch within `ATLAS_BURST_SECS` (default 10, 0 disables) gets an advisory to use spawn-team.
- Lanes show short MCP tool names (`mcp__lean-ctx__ctx_shell` reads `ctx_shell`) and targets from `file_path`, `path`, `command`, `pattern` or `query`.
- Hook speed: hooks.json runs every hook with `python3 -S`; hot hooks and `atlas_hook_guard` import lazily and exit early; `atlas_doctor.py --hook` reuses a healthy verdict for 30 min (`ATLAS_DOCTOR_HOOK_TTL_MIN`, 0 disables) and checks the stamp before heavy imports. Measured against 12.1.3 with `bench_hooks.py`: SessionStart about -60%, Edit call -26%, Bash call -27% (`.atlas/evidence/optimize-2026-10-13/baseline-r2.md`).

### Fixed
- A missing formatter in `format_after_edit` is no longer recorded as a hook fault.
- `scripts/test_atlas_panefeed.py` imports `_test_isolation`, so the test-isolation contract passes.

## 12.1.3

### Fixed
- omp: a task-item worker's colony member is finished when the worker ends (agent_end in the sub, plus the omp `<Name>-<n>` id shape), so the widget live count drops to 0 without waiting for the lead to exit.
- omp widget header counts only the current session's todos (no more whole-board totals) and drops the open-todo gate proxy, matching the Claude band's scoping.

## 12.1.2

### Fixed
- Band worker spinner now visibly animates: phase frame tables have 6 frames so 1/2/4 s samples no longer alias (mod/theme.ts).
- Claude subagent members are finished on SubagentStop: the member is joined to agent_id via tool_use_id (PostToolUse tool_input carries no name), and stops without last_assistant_message still finish the member.
- Claude lead member is finished and its channel reaped on SessionEnd (ingest_session.py).
- omp channel widget reads the main repo registry from linked worktrees, mounts whenever channel-open succeeds, stays within omp's 10-line widget cap, and uses the same 6-frame table.
- omp lead member is finished before the shutdown channel-reap.
- Claude subagent and lead channel members now finish. Real hook payloads showed (1) PostToolUse:Agent carries the original `tool_input` (no autonamed `name`), so the member is joined to `agentId` via `tool_use_id` recorded at PreToolUse; (2) a background atlas agent's SubagentStop has no `last_assistant_message`, which made `worker_report_gate` exit before `finish_member`; (3) SessionEnd now marks the lead finished and runs `reap_channels`.

### Fixed (live capture 553a9bce, round 2)

- Channel tab: `readRoster` (`mod/data/channels.ts`) falls back to the project's main channel (`<folder>` or `<folder>@<ref>`, the key `atlas_todo.py _main_parts` writes, bare when the branch cannot be read) when neither `lead-<session6>` nor `<folder>@<branch>` is a registry key, so the tab shows the repo-folder name and its members instead of `#channel` and `0 people`. Tests: `omp/live-channel-roster.test.ts` (registry written by the real `atlas_todo.py` in a temp dir, read through `SnapshotBuilder`) and the kit test `mod/live-channel.test.ts`.
- Board key `o` in the side panel: a second pane opens as a tab behind the shown Atlas pane (`focus` is a request the host refuses while a pane holds the keys), so the live pane kept showing the gates tab under a `Board` label. With the Atlas pane shown, `openBoard` (`mod/register.ts`) now switches it to a `board` view (`mod/pane/sidebar.tsx` draws `boardTree` under the tab strip, `▸ BOARD` ribbon) and `o` again returns to the route; the separate `atlas-board` pane opens only when the Atlas pane is not the shown one. `atlasView` in `types/index.d.ts` gains `core` and `board`. Test: `mod/board-key.test.ts` (host `$.ui.panes()` reports the Atlas pane shown).
- Route tab names the running agents: agents that hold no plan row (host-spawned agents leave the plan rows ownerless) are listed under the plan, `name  state word  detail`, in the HUD Subagents words (`mod/panel-layout.ts`; five rows, then `+N more on the team tab`). Tests: `mod/panel-layout.test.ts`; `mod/pane/sidebar.golden-fixture.ts` regenerated (route cases only).

## [12.1.1] - 2026-10-13 -- hook counts and README list include edit_read_nudge

### Fixed
- Hook counts (19 hook programs / 25 bindings) in plugin.json and README, and `edit_read_nudge.py` in the README hook list, so DocsMatchCodeContract passes. Detail in README hook list.

## [12.1.0] - 2026-10-13 -- colony reaper, scope resolver, branded band, omp parity

### Added
- `scripts/atlas_todo.py` `reap_channels()` and the `channel-reap [--max-idle S] [--keep LEAD] [--dry-run]` CLI (default idle 86400 s): a lead channel is dead when every member has an `exit_code` or the channel has been idle past `--max-idle`, and no member holds a live pid. Dead channels are appended to `.atlas/.run/archive/channels-YYYYMM.jsonl` and then deleted; stale members of the main channel are pruned. `channel_open` runs it once with `keep=<opening lead>` (59eebe95).
- `contracts/scope-matrix.json` (task class x effort -> team shape), `scripts/atlas_resolve.py <class> <effort> [--paths]`, `omp/resolve.ts`; `dispatch_tripwire` reads a line-anchored `SCOPE: <class>/<effort>` in a dispatch prompt and emits an ADVISORY naming the expected roles when the dispatched agent is outside them. Advisory only, never a deny. Tests: `hooks/test_atlas_resolve.py`, `omp/resolve.test.ts` (53329d86).
- `hooks/edit_read_nudge.py` (PreToolUse `Edit|edit|MultiEdit` + PostToolUse `Read|read|ctx_read`): advisory-only nudge when an edit targets a file read only via ctx_read; pi-lens read-guard does not credit ctx_read, so it says to read with the builtin `read path="<file>:N-M"` first. Per-session reads live in hookstate (`reads.ctx` / `reads.builtin`) (e9a12494).
- Band (`mod/band.tsx`, `mod/theme.ts`): inverse ` ATLAS ` brand pill at >= 60 columns, per-phase activity frames via `spin(frame, phase)` (research, theory, test, implement, verify; other phases use the default spinner), tool target (file basename or first 40 chars of the command) on workers at >= 100 columns, meter colored by `meterColor(pct)` with `barParts` (e56294e3).
- `omp/channel-view.ts`: ATLAS header row in the `atlas-channel` widget (phase, progress bar, live count, gates) and a live-worker roster with `+N more` (0f738da0).
- `omp/stop-bridge.ts`: detached, fail-open `channel-reap` at lead shutdown (skipped when `ATLAS_WORKER_NAME` is set) (e56294e3).

### Changed
- `agents/implementer.md` effort is `medium`; `references/squad-and-tiers.md` lists the resolver (53329d86).
- Mod: Route is the default pane tab and reopening the pane resets to it (`register.ts` `viewState`) (d59094ad).
- `contracts/hook-bridge.json` bridges `delegation_prewarn.py` and `edit_read_nudge.py` to omp (e56294e3).
- omp `omp/style.ts`: when `ATLAS_STYLE=off` or the full style fails to render, a minimal `ATLAS | <glyph> <phase> | <state>` header rule built from `contracts/operating-contract.json` is injected, since `session_boot.py` skips its own rule under `ATLAS_HARNESS=omp` (e56294e3).

### Fixed
- `dispatch_tripwire` records the Claude subagent `agent_id` to colony member mapping; `worker_report_gate.finish_member` tries `agent_name`, then `agent_id`, marks the member finished and leaves its channels on `SubagentStop`. Fail-open (2e5a04d4, 59eebe95).
- Mod: worker age is `startedAt` (first sight), not the per-tool `since`; a `parked` state is excluded from live work in the band; idle band shows `blocked` when gates are open and hides a lingering `done` phase; the receipt duration is `min(host, now - turnStart)` from a mod-owned timer (`restyle.tsx`) (d59094ad).
- omp `channels.ts`: a missing `scripts/atlas_todo.py` (stale omp install) records one `atlas omp install is stale ... reinstall atlas in omp` fault per cwd; other channel faults are deduped per cwd and text (e56294e3).

## [12.0.0] - 2026-10-13 -- Command Center redesign: one header, one band row, tabbed pane

- Header: `AssistantMessage` draws the contract header as `ATLAS | <phase>[ n/m] | <sentence>` on one styled row, pipes kept (`mod/restyle.tsx:153-182` `assistantTree`); a non-matching first line stays engine-drawn (no "inferred" pill).
- Band: `AbovePrompt` is one borderless row in three width tiers - idle (`⚑ idle · <phase> n/m · N open`), narrow (`<phase> n/m · N working[ · ✗N]`), full (phase + 5-cell bar + up to 3 named live workers + `+N` + gate count + `▸ /atlas-cc`) - built from the same `liveWorkers()` list the Team tab reads (`mod/band.tsx`, `mod/data/live.ts`).
- Pane: the sidebar is one hotkey tab strip - `r: ◎ route │ t: ● team │ c: ✉ channel │ g: ✗ N`/`✓ gates` - over exactly one view at a time (`mod/pane/sidebar.tsx` `tabStrip`/`VIEWS`); Route is a waypoint rail plus the current phase's tasks (`sidebar-route.tsx`), Team an aligned worker table with lead summary and message field (`sidebar-team.tsx`), Channel an IRC-style note log (`sidebar-channel.tsx`), Gates one summary row per group (`sidebar-gates.tsx`). Placement: docks unasked only when the terminal is fullscreen and 110+ columns (`register.ts:34,37` `DOCK_MIN_COLUMNS`/`shouldDock`); otherwise `/atlas-cc` opens a focused 12-row inline pane (`register.ts:32` `PANE_ON_DEMAND`).
- `mod/data/live.ts` `liveWorkers()`/`activeCount()` is the one worker list (squad minus lead, per-agent activity, urgent-first) read by both the band and the Team/Route views; no surface keeps its own copy.
- Boot: `session.start` resolves the kill switch, builds the first snapshot, and (interactive sessions only) starts every mod clock - rebuild, herdr, gates, and the spinner tick - and registers `/atlas-cc`, `/atlas-say`, `/atlas-todo` (`register.ts:495-543`).
- Sprite review: the per-persona pixel-sprite modules and `svg.ts`'s SVG path are gone; `scripts/sprite_review.ts` renders every persona x mood sprite through the live `mod/sprites/api.ts` `spriteRows()` fold via `mod/sprites/review.ts` `runsToSvg()` (real glyphs/colours, terminal cell aspect) to `/tmp/atlas-sprites.svg` (+ `.png` via `rsvg-convert` when present).
- Mod: removed dead weight with no reader. Files: `svg.ts`, `band.tsx-E`, `data/sessions.ts`, `data/collab.ts`, `pane/sidebar-portrait.tsx`, `restyle.tsx`'s `HINT_TAIL`, the 16 `sprites/<persona>.ts` modules plus `sprites/index.ts` and `sprites/grid.ts`, with their tests. Snapshot fields `lifecycle`, `savings`, `sessions`, `unread`, `contractProgress`, `backlog`, `headerMisses`, `tokens`, `costUsd` (and the `heavyCalls`/`delegatedCalls`/`keptBytes` counters, `unreadCount`, the header-miss counter and the transcript-tail feed) are gone. `registerHeaderDrift` is now `registerCompletion` (it only feeds turn completions to the orchestration state).
- Tests: `claude plugin test plugins/atlas` is 249 pass / 0 mod fail (169 `colony/**`/`omp/**` `bun:test` load failures are the expected non-mod residual); `bunx tsc --noEmit -p plugins/atlas/mod/tsconfig.json` is 0 errors.

## [11.1.7] - 2026-10-13 -- quiet hooks, honest boot, repaired installs

- `format_after_edit`: an edited file outside the hook payload's cwd (another repo, OneDrive) returns before any formatter lookup and writes no fault, no friction row and no output; the selffix 7314 change (no friction row when no formatter applies) is on main. New tests in `hooks/test_format_after_edit.py`. Background: 468 of 478 hook faults in 24h were "formatter skipped: missing" rows written by a pre-11.1.0 install.
- `atlas_doctor.py --fix`: repairs a drifted omp install the same way as the Claude install (stages the marketplace-clone plugin into the omp cache and re-registers version and installPath), and quarantines every cached plugin version dir that is not the registered one, so a stale copy can no longer run the doctor or the hooks. Tests in `scripts/test_atlas_doctor.py`.
- Dashboard ensure: the per-port singleton lock is taken non-blocking; when another session holds it, `ensure` prints "dashboard: another session is starting it" to stderr and returns `{"ok": true, "starting": true}` instead of waiting behind the holder past session_boot's 15-second guard. `session_boot` now records a `session_boot` hook fault on that timeout instead of swallowing it. Tests in `scripts/test_atlas_dashboard_singleton.py` and `hooks/test_session_boot.py`. The other half of todo teca63cae (control-character tolerance in hook payload parsing) is split into its own item.
- Tests: new `hooks/testenv.py` scrubs the seven `ATLAS_*` knobs a user's settings.json injects into every child process (`ATLAS_MEMORY_CAPTURE`, `ATLAS_DOCS_REPAIR` and five more); `test_memory_capture.py` and `test_session_boot.py` call it, so the suite passes with those knobs set to off (was 11 failures and 1 error).

## [11.1.6] - 2026-10-12 -- hook guard hardening

- Hook guard: hookstate session files are swept after 7 days (was 1 day) without touching fresher ones; new `hooks/test_hookstate_sweep.py`. Audit confirmed strict=False on every stdin JSON parse, the 1 MiB hook-faults cap, and the Bash exploration deny rewrite hint already present.
- Dashboard: repeated 401/403 responses to a stale-token tab are logged once per route per 60 s with a suppressed count (dashboard.log had 17k identical 401 lines); tests in `scripts/test_atlas_dashboard_singleton.py`. Reuse of a healthy daemon, 5 MiB launch-time log rotation to dashboard.log.1, and silent 200 health probes were already in source.
- omp workers: audit found the dispatch strip already in source (generated agents carry `spawns: "none"`, which omp parses as an empty spawn allowlist, and every brief has a "You do not dispatch" section); `omp/gen-agents.test.ts` now asserts the brief section for every agent alongside the existing `spawns` assertion. The generic omp `task` agent (no atlas agent named) keeps `spawns: "*"` and is not covered.
- Band: AbovePrompt band is now a round-bordered section (promptBorder) like the sidebar; one line under 40 columns or maxRows < 3.
- Dashboard: colony poll backs off on errors (cap 60s), stops on 401/403 with "Session expired, reload the page.", resumes on tab visibility (poll-backoff.js).

## [11.1.5] - 2026-10-12 -- atlas 11.1.5: Health page tells the truth

- Health payload: top-level `data_warnings` ([{source, message}]) lists every swallowed data-source failure (DB open/query/columns, connector provider, hookstate, ledger, nudge); the affected subsystem becomes `warn` instead of `ok` or a silent zero. New `scripts/atlas_health_collect.py`.
- Hooks: faults group by (hook, plugin_version, project) with "last seen N min ago" and active (within 30 min) or historic. Historic-only streams are `info`; a stale plugin install adds the `atlas_doctor.py --fix` instruction.
- Health page: data-warnings banner, "Copy fix command" on silent-failure cards (disabled with reason when none), history_reason shown instead of "None recorded", active/historic badge on hook evidence.
- Tool-error label "Unclassified" renamed "Tool-use mistake (not an atlas fault)".
- Advisor notes list newest first by created_at (the fold holds the older ones); scope stays all open notes from any session.
- Sidebar polish: route labels align to their waypoint marks (rail stretches to the pane width, names cut to fit, never wrapped); gate count includes an unreadable source and the band and sidebar share one count function; a stale squad member is no longer re-added from the roster as an idle teammate; the band's lead dot follows the same lead mood as the Team row (blocked shows); the portrait now needs 40 rows and Team caps at 6/4/2 members for 36/28/less rows so Gates and the message field are not pushed off a 32-row pane.

## [11.1.4] - 2026-10-12 -- atlas 11.1.4: rich sidebar restored

- Sidebar returns to the richer 11.1.0 design: round-bordered sections (plain below 40 columns), member chips with readable names, a portrait with a speech bubble for the selected or active member, per-phase mini bars, and gates grouped into collapsed Buttons that expand into line Buttons.
- Hotkeys wired: `m` focuses the message field, `g` opens the first gate group with open items.
- Team: roster entries with role `lead` (for example `selffix`) and members idle or finished for over 2 hours no longer stay listed.
- Gate titles: `Completion gate`, `Dispatch tripwire` (was `Inline-op tripwire`), `Tool routing`, `Header contract`.

## [11.1.3] - 2026-10-12 -- atlas 11.1.3: real glyph on every task row

- Every task row shows its own status glyph (done, in progress, pending, blocked); follow-on tasks in a phase no longer show a dot. The phase name still appears on the first task only.

## [11.1.2] - 2026-10-12 -- atlas 11.1.2: sidebar matches the plan mockup

- Sidebar matches the plan mockup: frameless sections, compact route line, task rows only, plain team rows, single gates list.
- Route: `Atlas  <phase>, D of T done`, then `◆━━━━◆━━━━◉────○` with fixed 4-column segments and one plain label row. Tasks: one row each (status glyph, phase on first task, title, owner); `nothing planned` when empty. Team: right-aligned `lead is conducting N` / `lead is idle`, `▸` selection rows with tool and elapsed, no badge chips, portrait or bubble. Gates: right-aligned `N open` / `all clear` and one row per item, no duplicate summary. Advisor notes are frameless. Theme-key colors, Buttons, handlers and hotkeys unchanged.
- Known gap: member rows show the tool name only; the activity data carries no target (file or command).

## [11.1.1] - 2026-10-12 -- atlas 11.1.1: accurate cost reporting

### Cost accuracy

- Turn receipt (`mod/restyle.tsx`): the dollar figure is now this turn's cost, `turn $X`, the engine's session cost (`$.session.usage().cost.usd`) at turn end minus its value at `turn.start`; it was the session's running total drawn on every turn. No dollar figure is drawn when the host keeps no cost ledger. Tokens are the turn's own `input / output (+cached)` from `turn.complete` usage; the old `48k tok` was context-window fill and is now labelled `ctx N%`.
- Savings: the `estTokensKept` figure (bytes / 4, an unmeasured counterfactual) is replaced by the measured `keptBytes`.
- `skills/atlas-doctor/SKILL.md` and `docs/architecture/atlas-turn-scoring.md` no longer pin a third-party price; atlas does not compute that cost.
- Known gap: `snapshot.costUsd` still coerces an unknown cost to 0 because `mod/contract.ts` is locked read-only (`uchg`); nothing renders it any more.

## [11.1.0] - 2026-10-12 -- atlas 11.1.0: native interactive sidebar, theme-aware colors, subagent gate fix

### Mod: native sidebar

- The Command Center and the band are drawn with native elements (`$.ui.resolve`), not `Client` surface modules. A Client only gets keys after a mouse click, so in a live 2.1.296 session ctrl+x tab could not focus the old pane and tab hotkeys typed into the prompt. Now ctrl+x tab focuses the sidebar, Tab and arrows walk its rows, Enter acts (live check: `.atlas/evidence/mod-native-sidebar-2026-10-12/`).
- `mod/pane/sidebar.tsx`: one docked sidebar (opened at session start, `/atlas-cc` focuses it) in the "chart room" theme (`chartRoom` in `mod/theme.ts`): the operating-contract route with every phase and its tasks, the team (lead plus this session's members) with a message field that posts a note to the selected member or the lead, gates (completion conditions, tripwire, tool routing, last-reply header) collapsed per group with fix commands that copy on press, and advisor notes.
- Theme and visuals: colors are Claude Code theme keys (`chartRoom` in `mod/theme.ts`), so the sidebar and band read on light and dark themes; the first pass hard-coded dark-background hex that washed out on light terminals. Sections have rounded frames, phases use the contract glyphs with `▰▱` bars, team rows carry persona badge chips (animated by the spinner tick), and a busy or selected member shows a portrait with a 36-column speech bubble of its own latest line (`mod/runs.ts` adapts sprite runs). Live captures under both themes: `.atlas/evidence/mod-native-sidebar-2026-10-12/`.
- Complexity: every function introduced since `origin/main` is at cyclomatic 4 or below (fallow audit passes with no coverage data, where CRAP = CC^2 + CC). `sprites/api.ts` paint and `data/orchestration.ts` deriveOrchestration are data tables plus small helpers; the sidebar is split into `pane/sidebar-{route,team,gates,types}`. Golden tests (`*.golden.test.ts`, fixtures generated from the pre-refactor code) prove sprite, orchestration and sidebar output unchanged. Two width tables remain on purpose (`theme.ts` text width vs speech-bubble width disagree on a few symbol ranges; merging them would change bubble output).
- `mod/band.tsx`: one native line, `Atlas  <phase> n of m   N working   N gates open`, counting the same tasks the route shows.
- Removed: the Client panes (colony, squad, board, channel, collab, orchestra, sprites), `/atlas-sprites`, the Client props budget (`props.ts`).
- `scripts/atlas_gates.py --session --root --json`: live gate readings for the sidebar. `hooks/completion_gate.py` evaluation moved into `evaluate()`, shared by the Stop hook and the script; the hook's behavior is unchanged.

### Hooks

- `hooks/dispatch_tripwire.py` `_in_subagent`, `hooks/delegation_prewarn.py` `should_warn`, `hooks/worker_inbox.py` lead detection: a hook payload carrying `agent_id` is a subagent call. Claude Code 2.1.296 fires subagent hooks with the parent's `transcript_path`, so the `/subagents/` path check alone classed `atlas:implementer` and `atlas:runner` as the lead and denied every Write ("orchestrators never edit target code inline"). The path check stays as the fallback. Test: `SubagentDenyTierSkipTest.test_edit_from_subagent_carrying_agent_id_and_parent_transcript_is_not_denied`.
- `hooks/format_after_edit.py`: prettier is resolved by walking up from the edited file, then from cwd (`:69`), so worktrees and subagents with no `node_modules` in cwd find it. A `missing` formatter is recorded as a `formatter_skipped:missing` friction row once per session and extension and writes no hook fault; a `parse` error (file broken mid-edit) is friction-only (`QUIET_REASONS`, `:136`); real crashes and timeouts still fault. Root cause of 434 of 476 hook faults (doctor finding #7314).
- `hooks/dispatch_tripwire.py:1772` and `scripts/atlas_hook_guard.py:205,277`: hook payload JSON is parsed with `strict=False`, so raw control characters no longer make the hook fail open. The exploration-Bash deny now shows the concrete `ctx_read`/`ctx_search`/`ctx_tree`/`ctx_glob` rewrite.
- New PostToolUse hook `hooks/delegation_prewarn.py` (registered in `hooks/hooks.json:97`): warns once per session at the lead's first inline code edit that will trip completion-gate condition (m); silent for workers, docs paths, solo mode, `ATLAS_GATE=off`, and on any error. `completion_gate.py` gained `_is_delegation_code` (`:342`), the shared predicate; (m) blocking is unchanged. Program count is now 18 hooks / 23 bindings.
- The same `strict=False` parse now covers `connector_credential_watch.py:205`, `docs_drift_watch.py:121`, `recall_gate.py:283`, `session_boot.py:778`, `worker_report_gate.py:196` and `delegation_prewarn.py:49` (test: `test_payload_guards.py` `test_raw_control_char_payload_is_parsed`). `session_boot.py:67` gives `atlas_dashboard.py ensure` 15s instead of 8s so the new singleton lock and health retries fit.

### Dashboard

- `scripts/atlas_dashboard.py`: one shared dashboard per port. `ensure` takes a `flock` (`:1542`), probes health patiently, reuses a healthy daemon at the same or newer version, and replaces one only when it is unhealthy or older. `dashboard.log` rotates to `dashboard.log.1` past 5 MB at spawn (`LOG_ROTATE_BYTES`, `:1515`); health 200s are not access-logged; log lines are timestamped; `BrokenPipeError`/`ConnectionResetError` are swallowed in `_json` (`:2262`); an `/api/status` 500 logs its traceback.
- `scripts/dashboard_ui/js/api.js`: the browser client re-scrapes the per-start `DASH_TOKEN` on a `bad_token` 401 and backs off up to 60 s (`:118`, `:222`). Cause of 17,145 logged 401s after daemon restarts.

### Selffix, omp, orchestration

- `scripts/atlas_selffix.py`: `sweep_stale(conn, days=7, dry_run=False)` (`:313`) removes selffix worktrees whose finding is terminal or missing, via `_cleanup`; it runs from `tick()` (`:529`); CLI `--sweep [--dry-run]` (`:766`).
- `omp/channels.ts:33-49`: a failed channel open records the exit code or timeout and the first 300 characters of stderr. The cause of the failures is not reproduced; this adds diagnostics only.
- `skills/atlas-orchestrate/references/subagent-kit.md:60`: the worker brief says "You do not dispatch subagents; if the work needs splitting, report it in NEXT." (108 nested-dispatch denials came from generic omp task workers.) The contract test asserts omp agents keep `spawns: "none"`.
- atlas-doctor run: enriched 161 facets; remeasure verdicts improved / no_change / regressed for improvements #48, #49, #2740.

## [11.0.4] - 2026-10-12 -- atlas 11.0.4: Board/Colony data plane, readable sprites, band host-gutter fix

### Dispatch gate (`hooks/dispatch_tripwire.py`)

- A built-in agent (`Explore`, `general-purpose`, `Plan`, or an empty `subagent_type`) dispatched from an armed orchestrator session is now denied EVERY time with a role mapping (`atlas:explorer` / `atlas:planner` / `atlas:implementer`, plus verifier/runner pointers) and a ready-to-paste `Agent(...)` block; `ATLAS_BUILTIN_AGENT_NUDGE=off` disables it. The missing-`name`, TOOLS/toolkit, steps denies now carry the same paste-ready block for the role, and the name deny says to set the Agent tool's `name` argument (no restart advice). Evidence: in Claude Code 2.1.296 the Agent tool accepted `name` (`/tmp/w4.log` re-dispatch with `name` passed); the lead had merely omitted it, so `name` stays required (still lifted under `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`, where a named call would launch a teammate).
- An otherwise-valid unnamed `atlas:*` dispatch is no longer denied for a missing `name`: after every other check passes, `_inject_name` sets `name` to `<role>-<description slug>` (<=24 chars, `[a-z0-9-]`, `-2`/`-3` suffix for repeats, tracked per session in `.atlas/.run/autonames/`) via PreToolUse `updatedInput` + `permissionDecision: allow`, so the worker is on the roster and SendMessage works. `ATLAS_AUTONAME=off` restores the paste-ready deny; the agent-teams / tmux-no-pane carve-out is unchanged (no name injected); any injection error fails open.
- Live-run fixes: the injected name is `<role>-<up to 3 description words>` with a leading role echo/`label:` dropped and the whole name fitted to 24 chars at word boundaries (`explorer-board-todo`); a dispatch whose only gap is `REPORT:` gets `REPORT: file:line findings first, then one line per file touched; end with STATUS: DONE` appended via the same `updatedInput` (`ATLAS_AUTONAME=off` keeps the advisory/deny), so a parallel batch is no longer split; band chips (`chipLabels`) drop the shared prefix and show the distinguishing tail; `answerLine` skips every ALL-CAPS `LABEL: ` bookkeeping line (`FILES_CHANGED: none`).
- Auto-name reservation moved to spawn time: `_autoname` only computes the next free slug against reserved names plus a 10 s in-flight hold (`.atlas/.run/autonames/<sha>` JSON, flock-serialised); `SubagentStart` (new hooks.json entry, promotes the oldest in-flight slug of that `agent_type`) and `PostToolUse:Agent|Task` (by executed `name`) reserve it. `answerLine` treats a header-only line (`EVIDENCE:`) as a marker and strips the bullet from the content line.

### mod (Command Center)

- Board tab (`mod/pane/board.tsx` `boardLines`) is now a grouped scroll list over `snapshot.todoGroups`, not the old kanban-column model: one header line per contract-phase group (`glyph PHASE DEPT done/total`), live todos under it (`mark content [owner]`, an evidence line when present), and an item with no resolvable phase lands in a `phase: 'unsorted', dept: 'UNSORTED', glyph: '·'` group instead of a default phase (`mod/data/todos.ts` `groupTodos`, `mod/orchestra-types.ts:35-42` `TodoGroup`). Non-live (archived/carried) items are never rendered per-row; they are folded into one `N earlier items collapsed … backlog D/T done` line (`board.tsx:49-52`) from `snapshot.backlog`.
- Colony tab (`mod/pane/colony.tsx` + `mod/pane/orchestra.tsx` `layout`/`panel`) is a multiplexer view: one bordered panel per `snapshot.sessions` entry (header is a `Button` - `badge()` mark, name, transport tag, state dot, elapsed - then up to `k` tail rows), flowing in columns sized to the pane width (`orchestra.tsx:201-218` `panel`, `:223-249` `layout`). Sessions come from `mod/data/sessions.ts`: a dedup merge (first source wins) of in-session subagent transcript tails (`parseTranscript`, last 4 lines, each clipped to 120 chars, ANSI stripped, `register.ts` `gatherSessions` reads up to `TAIL_BYTES=131072` bytes with `tail -c`) and `atlas_mux.py status` worker rows (`parseMuxStatus`), each carrying a `transport: 'subagent'|'claude-bg'|'tmux'|'herdr'` tag. Selecting a panel (Enter or click) opens a steer `Input` (posts `{t:'steer'}`) and a `Stop run` button (posts `{t:'stop'}`) under the grid; the lead block, merge-queue row and kept-tokens meter from the prior Colony layout are unchanged (`orchestra.tsx` `leadBlock`, `queueRow`, `savingsRow`).
- Channel tab (`mod/pane/channel.tsx`) traffic now covers lead→worker, worker→lead, and worker→worker exchanges, not just lead-directed notes: `dirMark` picks the chat marker by direction, and `canonNick`/`isLead` fold `lead`/`lead-<id>` to one `lead` nick everywhere so the orchestrator always reads as one human-labelled participant rather than a raw session id (`channel.tsx:28,34,175-180`).
- Band pill (`mod/band.tsx` `pill`) is **session** contract progress, not board-wide: it sums `snapshot.contractProgress` (current-session todos only, by phase) for `done/total`, never `snapshot.backlog` (`band.tsx:132-136`, `mod/orchestra-types.ts:45` `ContractProgress`, `:55` `backlog` comment "never drives the phase pill").
- Band clipping: `buildBand` now subtracts a `HOST_GUTTER = 4`-column reserve from the available width before laying out every row (`band.tsx:216,220`), so the band's own text never draws into the columns a host terminal may spend on its own pane-toggle control beside the band. The comment on `HOST_GUTTER` marks the exact gutter width itself as **unverified** in a real tmux session - it has not been measured against a live host toggle, only reasoned about; `clipLine` (`band.tsx:67-82`) still trims to codepoint boundaries as the last-resort guard.
- Sprite API (`mod/sprites/api.ts`) swaps the earlier 6/10/14-px `s`/`m`/`l` procedural creatures for hand-drawn pixel art: `PX = { s: 3, m: 12, l: 16 }` (`api.ts:16`), persona art for `m` (12x12 px folded to 12x6 half-block cells) and `l` (16x16 px folded to 16x8 cells) lives in `mod/sprites/art.ts` `ART` (seven personas: lead, explorer, implementer, verifier, runner, planner, completeness-critic), drawn through `paintArt`/`fold` instead of the procedural `paint` path when a persona has hand-drawn art. New `badge(persona, mood, frame)` (`api.ts:239-250`) returns a one-row, 3-cell nick-list chip: a 2-letter persona mark on the persona colour plus a mood dot; `spriteRows(persona, mood, frame, size)` for `size: 's'` now returns `[badge(...)]` as its one row instead of a tiny procedural sprite (`api.ts:253-260`).
- `mod/live_fixture.ts` `busySnap`/`idleSnap` populate `sessions`, `todoGroups` (including an `unsorted` group), `contractProgress` and `backlog` so the Board/Colony/Channel/band view-layer tests exercise the new data plane without a live session.
- Sprite badges wired: `badge(persona, mood, frame)` is called directly from the Colony panel header (`pane/orchestra.tsx:214`) and the Channel nick list (`pane/channel.tsx:317`), replacing the old `chrome.tsx` `chip()` placeholder at both call sites.
- Agent identity (`register.ts` `syncAgentsFromList`): a squad row's label now skips the persona fallback when the persona is `unknown` or the generic `general-purpose` host type, falling through instead to the spawn name, teammate id, a task-description slug, the agent type, or a 6-char id - a dispatched worker no longer shows the bare `general-purpose` label. Precedence: `agent.spawn`'s `e.name` (threaded via `routing.ts:85` into `Orch.meta[id].name`) > teammate id local part > persona (unless generic) > task slug > persona > agent type > id6.
- Worker report line (`mod/data/orchestration.ts` `firstLine`): a worker's displayed report line is the first informative line of its final answer, skipping a bare `STATUS: DONE`-style marker, so the Channel/Colony report text is never just the report container's status word.
- Lifecycle `verified` stage (`mod/data/orchestration.ts:285-291`): promotes only when a `findings.json` entry whose title or evidence names that exact worker (its label, raw agent id, or an id prefix) has `status: 'verified'`; a generically worded finding never promotes any worker's stage.
- Pane focus hint and tab argument: `/atlas-cc` now takes a tab argument (`argumentHint: '[colony|channel|board|squad|collab]'`, `register.ts:442`) to open straight to that tab, and the pane chrome draws a `ctrl+x tab focus · click a tab` hint (`FOCUS_HINT`, `pane/chrome.tsx:24`) so a keyboard-only user can find the tab bar.
- Client props budget (`mod/props.ts`, new `mod/props-budget.test.ts`): the engine refuses to render any `Client` whose props serialize past 100,000 characters, which a real board (roughly 1400 todos, 200 comms entries, a dozen live sessions) blows past on the whole snapshot. `bandProps`/`paneProps`/`completeProps`/`withinBudget` now slice every Client - the band and each of the five pane tabs - to only what it draws, pinned under a 40,000-character budget per slice (`LIMIT`, `props-budget.test.ts:13`).
- Cleanup: dropped unused exports (RAW_ID, fmtBytes, SPIN, sprites/api.ts cellWidth, STAGE_GLYPH/stageColor), the duplicate Mood definition (sprites/api.ts imports it from orchestra-types.ts) and the duplicate width table (theme.ts cpWidth, now exported and also zero-widths controls/ZWJ, backs pane/channel.tsx cpWidth/cellWidth).

### Honesty notes (Wave 3)

- **Observed live, in the user's Ghostty terminal, tab 2:** the Colony tab with `EX`-style persona badges on named workers; the Board tab grouped by contract phase/department; the IRC-style Channel tab with `dispatch`/`report`/`join`/`quit` markers; and the band above the prompt.
- **Not observed live this wave:** worker-to-worker Channel traffic; the `merged` lifecycle stage and the worktree merge flow end to end; the context-discipline delegation-suggestion toast; the big hand-drawn sprite at pane rows `>= 24`. The fixes carried from the prior round (todo session/origin scoping, worker liveness while the lead is idle, the second parallel-dispatch band row, the report-line fix above) are covered by the fixture/unit suites and by scripts run against real `.atlas/.run/` data, not a fresh live capture this pass.
- **Blank rows below the prompt, investigated.** Toggling `/atlas-cc` open and closed returns to the same baseline prompt-area row count in every check run this wave - the mod itself adds no persistent padding. The most likely cause of any residual blank space some users report is Claude Code's classic (non-fullscreen) renderer shrinking its own agent panel, compounded by a custom statusline that is 5-7 rows tall; see `docs/architecture/atlas-mod.md` Known issues for the recommendation (fullscreen renderer, a constant-height statusline).
- **tmux unverified.** tmux probes could not log in to re-run the live checks there this wave or last, so nothing band- or pane-related has a tmux-specific live observation; the band's `HOST_GUTTER = 4` reserve is a reasoned, not measured, guard for the same reason.

## [11.0.3] - 2026-10-12 -- atlas 11.0.3: adaptive band budget, docked Colony/Channel panes, worktree-isolated workers

### mod (Command Center)

- The band (`mod/band.tsx`) drops the fixed three-gutter-row layout for an adaptive budget: 1 row idle (phase pill, lead sentence, kept-tokens figure, context %, mail - `row1`), 2 rows while any worker is live (worker chips `glyph name tool elapsed` plus the latest comms line - `row2`), a 3rd row only for a blocked or failed worker (`row3`, dropped from view 120s after a failure, `FAILED_SHOW_MS`), and never more than `maxRows` or the hard ceiling `BAND_MAX_ROWS = 3` (`band.tsx:1-4,46,228-241`, `buildBand`). `liveWorkers` selects workers that are working/thinking/blocked or recently failed (`band.tsx:94-105`); `leadSentence` reports a blocked/failed worker first, else the lead's own tool, else `conducting N workers`, else idle/thinking/done (`band.tsx:108-116`).
- The Command Center pane (`register.ts:28` `PANE_OPEN`) opens narrow and right-docked: `columns: 44, rows: 12`. This is a size **request** to `$.ui.open`, not a grant - the host decides the actual pane geometry, and every pane module (`Colony`, `Channel`, `Squad`, `Board`) reads back whatever `columns`/`rows` it is actually given and lays out to that, never assuming 44x12 held (`register.ts:25-28`, comment "Space budget: docked beside a fullscreen transcript the pane is a narrow column").
- New `mod/data/orchestration.ts`: an `Orch` reducer (`EMPTY_ORCH`, `onSpawn`, `onToolStart`, `onToolEnd`, `onStep`, `onComplete`) folds live host events - `agent.spawn`, `tool.call` start/end, `turn.step`, `turn.complete` - into per-agent `ActivityEntry` (tool, since, toolCount, tokens, mood, lastLine) and a synthesized `CommsEntry` log (dispatch/report/join/leave). `deriveOrchestration` (`orchestration.ts:195-283`) folds that `Orch` state together with `channels.json` members/notes, `.atlas/.run/findings.json` (`parseFindings`) and `atlas_wt.py status` JSON rows (`parseWt`, `WtRow`) into the final `activity`, `comms`, `lifecycle` and `savings` (`estTokensKept = keptBytes/4`) fields the Colony and Channel panes render (`LiveSnapshot` = `AtlasSnapshot & OrchestraSnapshot`).
- New Colony tab layout (`mod/pane/orchestra.tsx`): a lead block (sprite + status + phase pill, a speech bubble when big) followed by one card per live worker - name/persona, a live activity line (tool, elapsed, tool-call count, token estimate), a lifecycle track, and a quoted last line. The lifecycle track (`track()`, `STAGES = ['spawned','working','reported','verifying','verified','merged']` plus a `rejected` branch) draws `●─●─◉─○─○─○ <stage>` with exactly the stage's rank filled. A `queueRow` lists workers whose stage is `reported`/`verifying`/`verified` as the merge queue (`v.a.name stage › v.a.name stage …`). A `savingsRow` renders the kept-tokens meter: `kept <k> tok` plus a `▰▱` bar of delegated-vs-inline-heavy calls when width allows (`orchestra.tsx:65-71,257-280,282-294`). Big sprites (`spriteRows(…, 's'|'m')`) and the lead's speech bubble (`speechBubble`) only draw when the pane has `rows >= BIG_ROWS` (24) and is at least 40 columns wide (`orchestra.tsx:27,305`).
- New IRC-style Channel tab (`mod/pane/channel.tsx`): header/topic (`topic()`: phase, done/total, open count, live-worker count), a nick list with per-nick sprites when `columns >= 64` (20-24 cols wide, `channelGeometry`), an `HH:MM`-stamped scrolling log (`hhmm`, `commRows`, `renderLog`) with glyph markers per comm kind - `say`/`dispatch »`/`report ✓`/`merge ⊕`/`join +`/`leave -` (`MARK`) - `@mention` highlighting (`mentionSegs`), reply indentation for directed back-and-forth, a typing indicator (`typingRow`) while a worker's `turn.step` is in flight, and a composer with `@target` addressing (`parseMessage`) and Tab nick completion (`completeNick`). The composer's submit goes through the same `intentToArgv`/`{t:'note', …}` path the `/atlas-say` command and the Board evidence Input use, so Channel messages post via `atlas_todo.py note` like every other note path (`mod/intents.ts:98-114`).
- Sprite API additions in `mod/sprites/api.ts`: `personaStyle(persona)` resolves a persona/alias to `{color, accent, species, catchphrase}`; `spriteRows(persona, mood, frame, size)` returns folded half-block `Run[][]` (space/▀/▄/█ only, one cell wide per glyph); `speechBubble` (used by `orchestra.tsx`'s lead block) wraps a line of text into a bordered bubble sized to the available width. `spriteWidth('s'|'m'|'l')` returns 6/10/14 px-equivalent cells.
- New `mod/pane/validity.test.ts`: a tree-validity suite that draws every pane module (Colony, Squad, Board, Channel, Collab, Sprites, the band) against a recording surface with a live fixture at 80/120/200 columns and checks the resulting element tree against the documented Claude Code mods element table - known element types only, only each element's own documented props, and the rule that **a `Button` (and `Text`) may only hold plain strings and `Text` children**, never a `Box` or other element (`validity.test.ts:1-9,63-75`, `violations()`). A deliberately broken fixture (`Box` inside a `Button`, a keyed `Text`, an unknown prop, an unknown element type) is asserted to trip exactly 4 violations, proving the checker itself is live rather than vacuously passing.

### isolated-worker workflow

- `scripts/atlas_wt.py` (new): `add <agent> [--base main]` creates/reuses a git worktree at `.atlas/wt/<agent>` on branch `worker/<agent>` (idempotent - reusing an existing matching worktree is not an error); `status` prints a JSON array of every `worker/*` branch (`{agent, branch, worktree, head, ahead, behind, dirty, verified_finding, merged}`); `merge <agent>` refuses (exit 1, reason on stderr) unless `.atlas/.run/findings.json` holds a `verified` entry naming the branch or agent in its title or evidence, then does a `--no-ff` merge, removes the worktree and deletes the branch, restoring the tree and aborting cleanly on conflict; `prune` runs `git worktree prune` and deletes branches that are merged with no worktree left. The script never pushes, never force-deletes, never resets, and never edits the main tree outside the merge itself (`scripts/atlas_wt.py:1-20`).
- `agents/implementer.md` (Worktree dispatch, Boundaries section): when a dispatch names a worktree path, that worktree is the ONLY place the implementer edits, tests and commits - it `cd`s there, confirms `git rev-parse --abbrev-ref HEAD` is the named branch, commits only unit-scoped files on that branch, and never touches the main tree, merges or pushes; it reports the branch and short HEAD sha for the lead to verify and merge.
- `skills/atlas-orchestrate/references/implementation-units.md` (`Worktree protocol` section): the lead runs `atlas_wt.py add <name>` per parallel implementer before dispatch, dispatches one `atlas:verifier` per branch against that worktree, and only after a `verified` finding runs `atlas_wt.py merge <name>` one branch at a time, then reruns tests once on the merged tree.
- `hooks/completion_gate.py` gate condition (q) (`_unmerged_worker_branches`, `:777-831`): blocks "done" while `atlas_wt.py status` reports a `worker/*` branch with unmerged commits or a dirty worktree, naming "unmerged worker branches; verify each, then atlas_wt.py merge <agent>". `ATLAS_WT_GATE=off` disables it; fail-open on any internal error.

### Honesty notes

- Everything above is Claude-Code-only: it is drawn by the `ui.render` mod dispatch on `AbovePrompt`/`Pane` component names. omp has no `ui.render`/`AbovePrompt`/`Pane` dispatch vocabulary, so none of this band/pane redesign has an omp counterpart; omp keeps its own `atlas-channel` widget.
- Turn-level behavior (adaptive band rows, worker chips, the Colony lead card and lifecycle tracks, the Channel log/nick list/composer) was observed live in one Ghostty terminal session with two `general-purpose` Claude Code workers dispatched - not yet observed with named `atlas:*` personas, at pane sizes other than that session's, or across a full merge cycle.
- Sprites at `rows >= BIG_ROWS` (24) and the context-discipline delegation toast are covered only by unit tests (`orchestra.tsx` big-mode branch, `discipline.test.ts`); neither has been captured in a live session.
- Known defects observed in the live session: the Channel nick list shows the lead nick twice; dispatched workers display as the generic `general-purpose` label rather than their assigned persona/agent name.

## [11.0.2] - 2026-10-12 -- atlas 11.0.2: band redesign, tabbed Command Center, context discipline, agent identity

### mod (Command Center)

- The band (`mod/band.tsx`) is now three rows with ` ATLAS `/` USAGE `/` SQUAD ` gutter chips (row 1 phase track, row 2 context/token/cost meters, row 3 squad conveyor + todo/mail), collapsing to one `buildCompact` row when `maxRows < 3` or the surface is under 80 columns (`band.tsx:298`, `WIDE_COLS`). Every glyph is drawn from a width-safe single-cell allowlist owned by `theme.ts` (ASCII, box drawing, geometric shapes, braille; no wide hex/triangle/emoji/CJK code points - enforced by `theme.test.ts`).
- `/atlas-cc` now renders five tabs - Colony, Squad, Board, Channel, Collab (`mod/pane/chrome.tsx` `TABS`) - switched by digits 1-5 or the left/right arrows, Enter or a click inspects the focused row, and the pane closes on Esc (`$.ui.open({ closeOnEscape: true })`, `register.ts:429-451`). The Board tab's open todo shows an evidence `Input` that posts `{t:'todo.complete'}` once evidence is non-empty (`mod/pane/board.tsx:3-5`). The Channel composer's `{t:'note'}` intent is resolved by the same `intentToArgv` call as the `/atlas-say` command, so both paths post through `atlas_todo.py note` (`mod/intents.ts:98-114`, `mod/register.ts:456-469`).
- Restyled sites (`mod/restyle.tsx`): the `Spinner` draws an 8-frame braille globe (`⠋⠙⠹⠸⠼⠴⠦⠧`, 120ms/frame) plus a live agent count when any persona is `running`/`spawning`; `ToolUse` on an `atlas:*` `Agent`/`Task` call renders a deployment card (`▸ <name> <persona> <model>·<effort> · <status>`); a finished `Bash`/`Read`/`Grep` call whose output is at least 8000 bytes collapses to a one-line `<tool> <target> ▸ <size>` summary instead of the raw output (`NOISY`, `NOISY_BYTES`); `TurnDuration` becomes a receipt line (duration, phase move, completions, agent count, tokens, cost).
- New context discipline (`mod/discipline.ts`, wired by `registerDiscipline` in `register.ts:275`): 4 or more inline `Read`/`Grep`/`Glob`/`Bash` calls in one turn whose tool output is at least 4000 chars, with no `Task`/`Agent` dispatch in between, raise one `$.ui.toast` naming the matching subagent (`atlas:explorer` for Read/Grep/Glob, `atlas:runner` for Bash) and a `$.prompt.suggest` to dispatch it; a reply missing the contract's header pattern raises a separate drift toast. Toasts are rate-limited to one per 30s (`TOAST_GAP_MS`) regardless of which rule fired. A short prompt (<=60 chars, <=8 words, no path/digit/quote/acceptance word) gets an `atlas facts:` line (repo root, branch, phase, open todo titles) appended to the model's context only - the user's typed text is never rewritten. The delegation-suggestion toast is covered by `discipline.test.ts` only; it has not yet been captured in a live session.
- Agent identity labels (`syncAgentsFromList`, `register.ts:114-145`): a squad row's name is the teammate id's local part before `@`, else the recorded/inferred persona, else the lowercased agent type, else the agent id's first 6 characters - with a 4-char id suffix appended when two rows would otherwise share a label.
- The 1.5s rebuild tick's change-fingerprint (`dataFingerprint`, `register.ts:172-195`) now includes the host agent list (`id:status` pairs from `$.agent.list()`), live usage, the header-derived phase and header-miss counters, alongside the existing `todos.json`/`channels.json`/board-note `stat` signatures - so a subagent finishing (which writes no file) still triggers a redraw.
- Claude-Code-only: the band, Command Center and restyles are Claude Code mod surfaces (`ui.render` dispatched on `AbovePrompt`/`Pane` component names, `register.ts:359-370`); omp has no `ui.render`/`AbovePrompt`/`Pane`/`PromptHint`/`TurnDuration` dispatch vocabulary, so none of this redesign has an omp counterpart - omp keeps its own `atlas-channel` widget (`omp/channel-view.ts`).

## Native adoption (2026-10-10, unreleased) - atlas Claude Code mod implemented in source (gated 11.0.0)

The mod's Command Center slash command is registered as `/atlas-cc` (previously `/atlas`), so it no longer collides with the plugin skill `atlas:atlas` (the setup wizard), which keeps its name.

Adoption detail for the new mod (`plugins/atlas/mod/`): claude workers dispatch on the native `claude --bg` transport by default (`--name/--agent/--model/--effort/--permission-mode` all live-accepted; status parses `claude agents --json`; kill `claude stop` - works on busy and done rows); herdr/tmux panes stay opt-in through `ATLAS_COLONY_TRANSPORT` and omp workers keep pane transports. Optional native wake: `ATLAS_LEAD_AGENT` passthrough plus a brief paragraph instructing a follow-up `SendMessage` beside the mandated board note (byte-identical brief when unset; `contracts/worker-protocol.json` records the step). The completion-gate block loop is env-tunable (`ATLAS_GATE_BLOCK_LOOP`, default 3, clamped 1-7, fail-open, documented against Claude Code's native Stop-hook block cap 8). Mod routing no longer rewrites models on `agent.spawn` - persona model/effort pins come from agent-definition frontmatter; `turn.step` keeps the per-phase effort pin. Verified (2026-10-10 gates, superseding the earlier 206-pass/0-fail claim): on the plugin test host (`claude plugin test plugins/atlas`) all 17 mod test files load and pass - 215 pass / 0 fail; the full plugin walk reports 384 tests / 186 files, 215 pass / 169 fail, and every failure is a `plugins/atlas/colony/**` or `plugins/atlas/omp/**` file importing `bun:test`, which the mod test host forbids (documented expected residual; those suites stay on `bun test`); `claude plugin validate --json plugins/atlas` returns success with 0 errors and 0 warnings; the tsconfig include widened to `[hooks, types, tests, mod]` and `bunx tsc --noEmit -p tsconfig.json` exits 0 over 60 mod files. Two implementation fixes shipped with this: `mod/sprites/sprites.test.ts` now injects the host-compliant `memFs` instead of importing `node:fs`, and the dead `$.atlasMod` contract was removed (`plugins/atlas/types/index.d.ts` deleted, the `types` key dropped from `plugin.json`); R1 (animated band in iTerm2/herdr) remains the single user-run check and the 11.0.0 gate. Live render verified 2026-10-10: a tmux capture of a fresh `claude --plugin-dir plugins/atlas` session (Claude Code 2.1.296) shows the three-row AbovePrompt band with zero `ui.render … refused` lines - the render half of R1 is confirmed, the gate itself stays. The earlier refusals came from `undefined` values reaching the Client props through `channels.ts` `parseNote` and `herdr.ts` `mergeSquad`; fixed by a `completeProps` deep undefined-strip sanitizer in `plugins/atlas/mod/props.ts` (`contract.ts` is chmod-locked read-only and so cannot host the helper), routed through every Client mount and every `ui.message` answer in `register.ts`. `mod/props.test.ts` regression-guards the completeProps live-failure class (undefined/array-hole props) - the engine's `ui.render refused` failure. Follow-up ledger (2026-10-10): every claude-bg spawn in `atlas_mux.py` `_spawn_claude_bg` now passes `--settings '{"crossSessionInbound":"accept"}'` (claude-bg path only; omp pane spawns unchanged; `FORWARDED_ENV`/`ATLAS_WORKER_NAME` forwarding already present and set-only; live probe accepted), and `atlas_control.py` received a 23-item pi-lens blocker cleanup (imports sort, guards/narrowing, logging in two excepts, two `lens_diagnostic_mark` suppressions on false positives) with zero behavior change - verified by mux 77 passed / 30 subtests, launch 19 passed, gate+control 362 passed / 13 subtests. S5 shipped 2026-10-10: an opt-in `ATLAS_TASKS_MIRROR` paragraph in the bg brief mirrors a worker's board claim to the native teams task list (`TaskCreate` subject "[<phase>] <content>", one completion) while the atlas board stays the source of truth (unset = byte-identical brief; mux 77+2 new tests → 79 passed / 30 subtests with launch 19 passed).

## [10.5.1] - 2026-10-11

Patch release: mod band honesty, completion_gate fail-open visibility, omp style/bridge test fixes, live-test evidence.

### mod (Command Center)

- The contract-track band shows `--` for unmeasured ctx/tok/$ instead of `0`, so unmeasured values are no longer indistinguishable from measured zeros; the Squad pane gets the same honesty fix (done in this follow-up).
- The squad syncs from the host agent list (`$.agent.list`) and records generic task spawns.

### completion_gate

- An unreadable Stop payload prints a model-visible FAIL-OPEN line instead of failing silently; regression tests cover the path.

### omp

- `omp/style.ts` regex fixed so omp no longer leaks `CLAUDE_CODE_ENABLE_TODO_TOOLS`.
- The omp bridge test is updated to the advisory-then-deny sequence.

### Tests

- `hooks/test_atlas_status.py` gains the isolation import.

### Live-test evidence

- `claude -p --plugin-dir` source load: 50 skills, 13 agents, `Atlas ready`.
- Hooks black-box suite: 15 cases.
- Colony HTTP verbs exercised.

## [10.5.0] - 2026-10-10

Atlas 10.5.0 iteration wave: gate fixes, 3 new skills, solo mode, colony verbs. Skill fleet 47 -> 50 (`atlas-status`, `atlas-run-watch`, `atlas-tour`; `atlas-review` queue mode is a doc-mode, not a new skill directory).

### completion_gate

- Delta-only re-blocks for all gate letters: a Stop re-evaluation re-renders still-open letters as one-line deltas (guidance footer dropped on repeat), instead of re-listing every still-open letter.
- Phantom target drop at block time: a block item whose named file target no longer exists on disk is dropped instead of re-blocked (unreadable filesystem fails open and never drops a real target).
- Blocks name the triggering files and give a `(<letter>) try:` next-action hint; fail-open paths are now model-visible instead of silent; a final-block notice precedes an eventual allow.
- `ATLAS_MODE=solo`: acknowledged exemption for direct non-docs changes (<=5) without dispatches; one real test run pairs one unpaired implementer.

### Independent-verification hardening

- Contract test `PinTierDefaultsTwinTest` guards the dispatch tripwire's pin-tier twin against drift from `omp/atlas-agents.ts` (twin is the only fallback; a mismatch now fails the suite loudly).
- `atlas_status.py` anchors Recent work on version-shaped tags only (falls back to the last 20 commits instead of claiming internal worktree tags like `ref-orca`).
- `atlas-tour` cites hook surfaces by symbol and section anchor instead of line numbers, so tour steps survive hook edits.

### dispatch_tripwire

- A harness-autofilled pinned model is no longer denied: the pin check matches the pin selector, and the deny carries a `DOCSCUR` diagnostic class.
- The `TOOLS` block is parsed line-anchored, so ALL-CAPS text inside the block is safe.
- Navigation tokens accept any `ctx_*` or `xd://` mention.
- The first spec-shape deny per session is advisory; a second one denies.
- An inline-op DB failure retries once, then records a transient-marked deny.
- Verifier watch is keyed on session + slot, so parallel verifiers stay independent.

### Hooks and gates

- `fallow_gate.py`: audit timeout 240s -> 60s; an unparseable verdict JSON emits an explicit notice instead of a silent allow.
- `format_after_edit.py`: every terminal skip (parse/timeout/missing formatter) writes a fault row.
- `bash_advisor.py`: new secrets-in-command-output advisory class (AWS keys, GitHub tokens, bearer tokens, env dumps), framed for FTC Safeguards / GLBA / SEC Reg S-P environments.
- `hooks/validate-readonly-query.sh` is kept and documented as manual-only (`skills/atlas-db-audit/SKILL.md`); `skills/atlas/SKILL.md` gains its `allowed-tools` frontmatter (D1).

### New skills

- `atlas-status` (+ `scripts/atlas_status.py`): stakeholder rollup from plan/findings/todos/git, with claims labeled verified vs assumed.
- `atlas-run-watch`: provider-agnostic long-run watcher reusing the babysit-pr machinery, ledgered under `.atlas/.run/runs/<id>/`.
- `atlas-tour`: manual, guided first-session walkthrough; plus `references/skill-finder.md` (51 rows) and `references/findings-schema.md` (13 fields, derived 1:1 from `scripts/atlas_finding.py`).

### Skills

- `atlas-review` queue mode: batch PR review with one batch confirmation, a cross-PR triage table, and a `.atlas/.run/review/<run-id>/index.md` ledger.
- `atlas-audit`: optional elicited framework mapping (FTC Safeguards, GLBA, SOC 2 CC, OWASP ASVS) tags verified findings; links the findings schema.

### Colony

- `scripts/atlas_dash_colony.py` gains `pause`/`resume`/`cancel` verbs (graceful default: stop dispatch, running work finishes, pending requeues; resume state in `.atlas/.run/colony_wave.json`; hard delegates to kill) and surfaces queued/refused send receipts on the roster and board.

## [10.4.3] - 2026-10-08

Colony identity fixes from a live Claude Code lead plus two mux workers run. Sessions on an older installed plugin cache keep the old behavior until the plugin is updated or reinstalled from the marketplace.

Planned, not shipped: the atlas Claude Code mod is now implemented in this source tree (`plugins/atlas/mod/`, wired at `plugins/atlas/hooks/hooks.json:192`, documented in `docs/architecture/atlas-mod.md`). It remains unreleased and is gated on the stage 0 live checks; it ships as atlas 11.0.0 only after they pass.

### Harness parity and live channel view (2026-10-09)

Source-tree changes that make configuration apply on omp as well as Claude Code. Neither harness runs them until they are committed, pushed, and the plugin is updated in both Claude Code and omp and the sessions restarted. For a local omp run from source: `omp --extension <repo>/plugins/atlas/omp`.

- **Command Center settings apply on omp** (`omp/index.ts` `applyAtlasStoreEnv`). `~/.atlas/settings.json` `env` (`ATLAS_*` keys) is exported into `process.env` at extension load, before style, mandates, shell-route, agent-guard and stop-bridge register, so `ATLAS_STYLE`, `ATLAS_MANDATES`, `ATLAS_GATE`, `ATLAS_TRIPWIRE_HARD`, `ATLAS_LEAN_SHELL` and `ATLAS_CHANNELS` take effect. A non-empty exported variable wins; an empty export is replaced by the settings value.
- **Doctor SessionStart hook bridged on omp** (`contracts/hook-bridge.json`). `atlas_doctor.py --hook` moved from notBridged to bridged and runs on the first main `before_agent_start`. The PostToolUse `Skill` matcher stays Claude Code only: omp has no skill-invoking tool (only `manage_skill`, which authors skills).
- **MCP vendor credentials resolve on omp** (`mcp/_env/load.mjs`, `mcp/_env/load.py`). omp does not expand `${user_config.*}`; an unexpanded placeholder whose target is still unset is now resolved from the Claude Code `pluginConfigs["atlas@…"].options`, in memory only. Precedence: shell env > `atlas.env` file > pluginConfigs. Values are never written or logged; a missing or invalid settings file is ignored. Compliance note (GLBA / FTC Safeguards): these are regulated vendor credentials; the recommended single source for both harnesses is `~/.config/atlas/atlas.env` (chmod 600).
- **omp agent tiers apply on a marketplace install** (`omp/atlas-agents.ts` `ATLAS_TIER_DEFAULTS`, regenerated `omp/agents/*.md`). omp has no plugin API to register `modelRoles`, so each role alias now carries a concrete fallback: worker `[@atlas-worker, sonnet, @smol]`, verifier `[@atlas-verifier, @default, sonnet, @smol]`, mechanic `[@atlas-mechanic, haiku, @smol]`. A user-set `modelRoles.atlas-*` in `~/.omp/agent/config.yml` still wins. Claude Code `agents/*.md` are unchanged.
- **Doctor detects install content drift** (`scripts/atlas_doctor.py` `check_content_drift`, checks `install-content` and `omp-content`, warn, read-only). SHA-256 of `omp/*.ts`, `hooks/*.py`, `contracts/*.json`, `agents/*.md`, `omp/agents/*.md` in the installed copy against the source checkout (from the doctor's own location or `ATLAS_SOURCE`, never `CLAUDE_PLUGIN_ROOT`), else the marketplace clone. Smoke on this machine: both 10.4.2 installs report drift (31 files at the time of writing). Known item: `apply_fixes` still copies into the Claude plugin cache on a version mismatch; unchanged.
- **Live channel widget in the omp terminal** (`omp/channel-view.ts`, wired through `channels.ts` `reviseForChannel` `onOpen` and `worker-report.ts`). While `task` subagents run, an `atlas-channel` widget above the editor shows the channel name, the last 8 notes as `from -> to: text`, and `members: N working, M finished`. It polls every 1.5 s while any member is unfinished (background `task` calls return immediately, so tool end does not stop it), finishes after 3 quiet polls with every member finished or after 30 minutes, then clears after 15 s. `ATLAS_CHANNELS=off` disables it. omp IRC is not observable by extensions; `write agent://` traffic appears through the existing board mirror.
- **omp subagents get `ended_at`** (`omp/stop-bridge.ts`). A sub-session's terminal `yield` now runs `atlas_todo.py member-finish`; before, `session_stop` never fired for in-process subagents, so no omp member was ever marked finished. Only a TERMINAL yield counts (incremental `type` section yields do not, matching omp's `#isTerminalYieldToolResult`). The yield path is confirmed in omp source (agent-loop `emitToolResult` -> lifecycle-mirror `tool_execution_end`); a sub that ends without a successful terminal `yield` stays `working` until the 30-minute cap.
- **Channel posting is required** (`scripts/atlas_todo.py` `channel_brief`, both harnesses): post intent at start, notify the affected sibling on any cross-file or shared-contract change, and post a one-line result to the lead before the final report.
- **Loaders read only the exact pluginConfigs key** (`mcp/_env/load.mjs`, `mcp/_env/load.py`). Only `pluginConfigs["atlas@<marketplace>"]` is read, with no prefix match; each `${user_config.*}` variable still unresolved gets one stderr warning that names the variable only, never a value.
- **Doctor reference tree also resolves from a source checkout in cwd or `CLAUDE_PROJECT_DIR`** (`scripts/atlas_doctor.py` `_source_checkout`, used by `check_content_drift`). Order: `ATLAS_SOURCE` > own-file checkout > cwd > `CLAUDE_PROJECT_DIR` > marketplace clone, so a doctor run from the installed cache sees uncommitted source.

### Fixed

- **Release cleanup** (no behaviour change). Dashboard functions over the fallow complexity limit were split into helpers: settings `knobDetail`/`swapEl`, overview `glance`/`render`, activity `openDetail`, health `failureCard`/`body`, improve `findingsCard`, channel-lens `paintHead`, dom `syncNode`, keep-view `readableTranscript`, and omp `hook-bridge.ts` `atlasStoreEnv`. The duplicated aria-label focus loop moved to `dashboard_ui/js/focus.js`. The ruff findings in `session_boot.py`, `completion_gate.py` and `atlas_hook_guard.py` are fixed, and the hooks stay fail-open. `omp/bunfig.toml` preloads `test-env-preload.ts`, which clears leaked `ATLAS_*` env before omp tests. Two test assertions were corrected. CRAP-only fallow findings (cyclomatic < 12, cognitive <= 15, failing only for lack of coverage data) were accepted into `fallow-baselines/health.json`.
- **A worker's session no longer steals the lead's todos** (`hooks/session_boot.py` `main`, `hooks/worker_inbox.py` `is_worker_env`). `atlas_todo.carry_over` ran on every SessionStart, so a mux worker's own `claude -p` re-tagged the lead's live pending items as `origin=carried` under the worker's session id, and the lead's next TodoWrite then re-created them as orphan duplicates. Carry-over and its boot line are skipped when `ATLAS_WORKER_NAME` is non-blank.
- **A Claude Code lead's mux workers join the lead's own subchannel** (`hooks/session_boot.py` `main`, `scripts/atlas_todo.py` `lead_name`). A lead's Bash tool had no `ATLAS_LEAD_NAME`, so `atlas_mux spawn` registered workers in `<main>/lead` while its Task dispatches used `<main>/lead-<sid6>`: worker reports to `lead` never reached the lead's inbox and completion gate (p) never saw mux activity. SessionStart now appends `export ATLAS_LEAD_NAME=lead-<sid6>` to `$CLAUDE_ENV_FILE` (once, only for a non-worker session with a session id and no `ATLAS_LEAD_NAME` already set; fail-open). Claude Code sources that file before every Bash command. Known limit: the omp lead's bash has no equivalent, so omp mux workers still land in `<main>/lead`.
- **`atlas_mux status` no longer lists herdr's `Sidebar` panes as workers** (`scripts/atlas_mux.py` `cmd_status`). Panes labelled `Sidebar` are excluded beside `lead`.
- **Worker docs match the one-report behavior** (`skills/atlas-orchestrate/references/subagent-kit.md`). `run-worker` posts one `kind=report` note (the `STATUS`..end block, else the last 20 non-noise lines, then `exit N`) and writes full output to `.atlas/.run/logs/<worker>.log`; the lead reads it with `atlas_todo.py notes --channel <its lead subchannel>`.

### Operational health (Command Center, settings, transcripts, hooks, gates, mux, context, metrics)

- **Command Center daemon isolation.** Before: a temp-HOME caller (a test, or `session_boot` under a temp HOME) could kill the live :7421 daemon and replace it with one serving a temp DB, so the Settings/Behavior/Integrations pages showed only defaults and temp paths. Now `ensure`/`serve` refuse a temp env on the shared port 7421 (error `temp_env_on_shared_port`); a healthy daemon on a different DB is never replaced (`port_held_by_other_db`); `stop_daemon` kills only its own pidfile pid or a same-DB listener; `session_boot` skips under a temp HOME.
- **Durable settings.** New atlas-owned store `<ATLAS_HOME or ~/.atlas>/settings.json` (`{env, changed}`, atomic, 0600). `POST /api/behavior` writes it plus Claude `settings.json` `env`, and the omp hook bridge exports the store into hook env, so knobs now reach omp sessions. Each knob and `ATLAS_*` var shows value, source (process > store > claude settings > default), reached harnesses, default, ref and last-changed. Advanced vars are editable. Settings survive a daemon restart (tested).
- **Integrations and Agents pages.** Integrations lists atlas MCP connectors with health, configured state and missing env vars (no secret values). `/api/agents` without `project_id` returns the plugin roster, and the UI shows it when no projects are registered.
- **Durable transcripts.** omp ingested recorded temp conversion copies (492 rows under `/var/folders/atlas-ingest-*`) that were then deleted. Now the original `~/.omp/agent/sessions` file is recorded (`ATLAS_SOURCE_TRANSCRIPT`). New endpoints `/api/sessions/<id>/transcript` and `/api/v2/<id>/transcript`. New repair CLI `session_ingest.py --repair-tmp-paths [--apply]` (481 of 492 re-pointable).
- **Hooks.** A `format_after_edit` formatter failure is a quiet skip, not a hook crash (5 -> 0 crash rows). A circuit-breaker bypass is no longer recorded as a hook crash (2 -> 0); the trip stays in hookstate. `recall_gate` normalizes ToolSearch name variants.
- **completion_gate.** The colony-channel check (p) now sees `agent://` traffic logged under sibling run ids of the same session (2 of 8 blocks were false positives), and the block message names the one fix command. New `BLOCK_LOOP_LIMIT=3`: after 3 identical consecutive blocks the 4th Stop is allowed and `gate_block_loop` friction is recorded, which stops Stop-burst loops that tripped the circuit breaker.
- **dispatch_tripwire.** Spec denies name exactly the missing labels and give a paste-ready skeleton (REPORT fields STATUS, STEPS, FILES_CHANGED, EVIDENCE, DELIVERABLE, NEXT). The exploration deny is 343 -> 126 bytes (fired 960x/14d). The name requirement is lifted when `TMUX` is set but `TMUX_PANE` is empty (the cause of the "Could not determine current tmux pane/window" Agent errors). `verifier.md` records verdicts only via `atlas_finding.py` (35 Write denies). The omp model-override gate accepts omp's expansion of an agent's frontmatter alias (e.g. sonnet -> anthropic/claude-sonnet-5), which had falsely denied docs-curator.
- **Multiplexer.** `atlas_mux` strips `TMUX`/`TMUX_PANE` from spawned env, tmux calls have a 10s timeout, and a missing or wedged tmux returns `ok:false` instead of crashing or hanging. Doctor cmux checks are info-only when cmux isn't the active terminal.
- **Context budget.** SessionStart `additionalContext` 2987 -> 1094 B (claude-code) and 2864 -> 1094 B (omp), -63%, with no repeated static style rules. Deny and mandate strings are shorter (`recallGate` 279 -> 197 B) and keep their classifier markers.
- **Metrics truthfulness.** New `classify_error` class `user_code` (user tracebacks in eval/Bash are not atlas silent failures; unknown with text 26 -> 12). "Service mode does not accept" is `model_misuse`. Chroma/fallback errors are `environment`. Zero-predictive-validity `turn_quality` judgments emit no findings or regressions (findings 22 -> 16). Temp-path sessions are excluded from facet and friction metrics (sessions missing facets 489 -> 50 real). `recurring_friction` is per 100 real sessions (gate_block 100 raw -> 56.8/100). `colony_adherence` classifies UUIDv7 ids as omp (533 of 580 "claude-code" sessions were omp). `typesafe_client` uses the certifi bundle when importable. Scorecard `completion_gate_breaker_faults` reads hookstate `breaker_tripped`.
- **Improvement baselines carry their unit** (`scripts/atlas_doctor.py` `METRIC_UNITS`/`_supersede_stale_units`, `scripts/atlas_selffix.py` `rebaseline_units`, dashboard Remeasure). A baseline recorded in another unit (legacy raw `recurring_friction` counts) is never compared against the per-100-sessions value. A pending row is marked `superseded`, and a fresh unit-tagged baseline is recorded (improvements 49, 50, 85, 86 re-baselined; no false verdict written). Selffix baselines are stored as `{v, unit}`.
- **Measurable skips, quieter small samples.** `format_after_edit` records one `formatter_skipped:<parse|timeout|missing>` friction row (file extension in the snippet) per skip, never a hook fault, and still exits 0 with the DB down. `tool_error_rate_high` now needs at least 20 executed calls and errors from at least 2 sessions (`TOOL_ERROR_MIN_CALLS`, `TOOL_ERROR_MIN_ERROR_SESSIONS`), so 3/7 calls from one session no longer fires.

### Command Center UX and accuracy

- **Settings.** Every knob has a plain-language description plus a Details panel (effect, default, harnesses reached, when it takes effect, where it is read via accurate env-reader refs that also scan `omp/*.ts`). Group intros, a jump bar to sections and a filter box. Advanced is collapsed to 25 documented user-facing vars (Python constants and internal wiring vars removed). Shell-scope knobs (`ATLAS_HOOK_BRIDGE`, `ATLAS_BRIDGE_HOOK_TIMEOUT_S`, `ATLAS_WORKER_MAX_TOKENS`, `ATLAS_ADVISOR_GATE`, `ATLAS_HOME`, `ATLAS_DB`) are read-only with export instructions, because the store cannot reach them. "Now" shows `hook_value`/`hook_source` instead of the dashboard process env. The `ATLAS_TRIPWIRE_HARD` description is corrected. Saving updates only the changed row in place with inline Saved/error; scroll, open sections and focus are kept.
- **Shell.** `dom.js` `patchInto` does an in-place keyed reconcile on refresh (preserves scroll, focus, open `<details>`, typed input). The topbar rebuilds only on change. A chip shows `Atlas <version> · <db> · as of HH:MM:SS` (orange "test data" when the daemon serves a temp DB). Nav groups Monitor/Operate/Improve/Configure with descriptions. Overview answers "Is Atlas healthy?" (same `/api/v2/health` 7d window and counts as the Health page), "What is running now?" and "What needs me?" (same set as the top-bar "N items need you"). KPI % deltas show only when the prior value is >=10, otherwise "prior 7 days: N". The fleet hexagon strip is labelled.
- **Health, Improve, Activity.** Each subsystem has what / warn means / next action; active vs historic states with ages-out dates; the Chronicle card detects transcripts never ingested (Claude vs omp) with backfill commands; dispatch/hook cards warn only on recent events; the colony card is info when there are no runs; nudge wording fixed; doctor warns on active regressions; BrokenPipe/ConnectionReset are ignored as dashboard errors; silent failures split "Happening now" vs "Historic, aging out"; Activity rows link to transcripts; refresh keeps scroll and open sections; Improve controls verified working.
- **Colony and Channels.** The header shows the current channel, lead, worker count and project. Channels defaults to the working lead channel and labels it (current). The Channels POST carries `project` (fixes `no_such_channel`). The pane-prompt shortcut that bypassed the board is removed; "Everyone" posts to the current channel, not main. Per-message delivery status (queued / delivered to X at time) comes from `worker_inbox` receipts written on drain (a skipped note is no longer shown as read). Finished/dead/parked members cannot be sent to (409 `member_finished`) and show the reason. The lead's always-refused Kill is removed. Mirrored completed todos no longer flood the lead row. Drafts survive the 8 s poll. Parked rule: a non-lead member with no pane/pid, silent 10 min (`PARKED_S`), cannot receive. The omp stop-bridge calls the new `atlas_todo.py member-finish --agent <id> --exit 0` when a subagent session ends.
- **Dashboard daemon.** Stop waits for an lsof-killed listener to release the port (`port_still_held` otherwise); an exiting daemon only clears a pidfile naming its own pid.
- **Lead delivery and liveness.** Notes to the lead (`to=lead-<id>`, alias `lead`, or `to=all` on the lead channel) are injected into the lead session by the PostToolUse hook (`dispatch_tripwire` -> `worker_inbox`; in omp the same path through the hook-bridge `tool_result`). A bare `to=lead` now resolves to the channel's lead so its delivery receipt is tracked (it was always shown as read before). Lead liveness comes from real signals (tool_calls, hook events, session file mtime, inbox cursor mtime) and reads "active, last ... Ns ago" or "idle N min"; "headless" now reads "no terminal pane".
- **Parked members.** A non-lead member with no pane or pid, silent 10 min (`PARKED_S`), cannot receive: it is excluded from "can receive" and Send is disabled. The omp stop-bridge runs `atlas_todo.py member-finish --agent <id> --exit 0` when a subagent session ends.
- **Project list hides fixtures.** The project list and Colony picker hide repo fixture roots (`/atlas-e2e`, `atlas-demo`), `.scratch` dirs, temp-dir roots and nonexistent roots; nothing is deleted from the registry.
- **Chronicle card truth.** Transcripts are matched by filename id or omp header id; empty, subagent/fork and scratch sessions are ignored. The card says "Live ingest runs on session stop; N ended sessions were missed (a Claude, b omp)" and shows backfill commands only for genuine misses. Root cause of the live omp misses: the temp-dir leak guard in `hooks/ingest_session.py` refused every omp conversion (`atlas-ingest-*` in the OS temp dir); it now honours `ATLAS_SOURCE_TRANSCRIPT` when the source is a real non-temp file. Installed 10.4.2 keeps missing them until 10.4.3 ships; 41 omp + 2 Claude sessions need `session_ingest.py --backfill-agent omp` / `--backfill` once.
- **Per-port daemon pidfiles.** Dashboard daemon pidfiles are per port (`dashboard-<port>.pid`), `stop --port` targets one, and an exiting daemon clears only its own record.
- **Write guard.** `dispatch_tripwire` denies a write whose content is only small device-argument JSON (`pattern`/`path`/`queries`/...) over an existing repo file, `.json` files included ("looks like device arguments written over <file>"); new files and real JSON edits pass. Added after three such accidental overwrites in one session.

## [10.4.2] - 2026-10-08

### Fixed

- **Colony Kill never signals a recycled pid** (`scripts/atlas_todo.py` `pid_start`/`pid_matches`/`set_member_handles`, `scripts/atlas_dash_colony.py` `_pid_alive`). `set_member_handles` records `pid_start` (`ps -o lstart=`, `LC_ALL=C`, run outside the registry lock) beside `pid`. Colony liveness and Kill treat a pid as the member's only when it is alive and its start time matches; a start-less or mismatched pid is `dead`, Kill answers 409 `member_dead` and signals nothing. `register_member` revive clears `pid_start` with `pid`. Known limit: `lstart` has 1 s resolution, so a pid reused within the same second would match.
- **`atlas_doctor` records the hook verdict even when `run_checks` raises** (`scripts/atlas_doctor.py` `main`). The failure path now writes a `run_checks` verdict before returning, so a crashing check run no longer leaves a stale `plugin_health` verdict behind. Merged from self-fix branch `atlas/selffix-1`.

## [10.4.1] - 2026-10-08

A headless atlas worker is no longer treated as an orchestrator. Sessions on an older installed plugin cache keep the old behavior until the plugin is updated or reinstalled from the marketplace.

### Fixed
- **Workers are never armed and never denied by the dispatch tripwire** (`hooks/dispatch_tripwire.py` `_is_worker`, `_arm_orchestrating`, `_pre_tool_use`; `hooks/prompt_optimizer.py` `arm_orchestration`; `scripts/omp_runstate.py` `cmd_arm`; `hooks/worker_inbox.py` `is_worker_env`). A session with a non-blank `ATLAS_WORKER_NAME` (pinned by `atlas_mux` and `atlas_launch`) is not armed by the orchestrate skill, an atlas dispatch or the 3-file footprint, gets no tripwire deny tier and no STOP advisories. Root cause: `ATLAS_ENGINE_ARM=off` covered prompt arming only, so a worker that edited 3 files was armed and then denied. Leads are unchanged. Trust model: same as the omp leaf marker; a session that sets `ATLAS_WORKER_NAME` itself escapes the gate.

## [10.4.0] - 2026-10-08

Repairs the colony channel (IRC), mux workers, Colony and Channels pages, health and improve, and the completion gate. Sessions on an older installed plugin cache keep the old behavior until the plugin is updated or reinstalled from the marketplace.

### Fixed
- **Colony Send/Kill work, retries go live, Kill only reaches the member's own process** (`js/pages/colony.js`, `scripts/atlas_todo.py`, `atlas_mux.py`, `atlas_launch.py`, `atlas_dash_colony.py`). The page now posts `project` in the Send and Kill bodies (it was a 400 before). `register_member` revives a finished member of the same name (clears `exit_code`, `ended_at`, `pid`, `pane_id`). `atlas_todo.set_member_handles` records the member's own `pane_id` (`atlas_mux spawn`, `atlas_launch` herdr pane) and harness `pid` (`atlas_mux run-worker`) on its registry entry; the roster resolves a pane only from that recorded id (never by bare label across projects) and Kill closes that pane or SIGTERMs that pid, else 409 `member_dead`. A failed `atlas_mux spawn` unregisters the member; `leave` and `mark_finished` bound the registry lock wait.
- **Inbox delivers each note once and only to its channel** (`hooks/worker_inbox.py` `drain`/`wanted`, `scripts/atlas_todo.py`). A note in a channel is dropped for every reader unless its owner may post there (a member or departed member, a lead, `human` or `board`; `atlas_todo.may_post`). A note addressed to the alias `lead` is delivered only when it has a channel the reader belongs to, so channel-less and foreign notes to `lead` are dropped. A note addressed to a lead by its own name that is channel-less or on the main channel is delivered only from its peers (members or departed members of its channels, `human`, `board`). The cursor over the board-wide `seq` is monotonic (a no-`seq` line after a `seq` line cannot move it back), and a lead with no cursor starts at its channel's creation (or the board's newest note) instead of replaying the whole board. Workers keep their backlog so a brief sent before their first tool call still arrives.
- **Channel membership is granted lead-side only; a non-member never reaches a lead** (`atlas_todo.may_post`, `is_lead_name`, `register_member`). `default_channel` honours `ATLAS_CHANNEL` only when the poster may post there; `note()` drops the channel of a launched worker (env `ATLAS_WORKER_NAME` equals the owner) that is not a member, so the note lands on the main channel. `atlas_launch.launch` and `atlas_mux spawn` register the worker; `_register_worker` (a worker registering itself on its first note) is removed.
- **Mux workers post one report, not every stdout line** (`scripts/atlas_mux.py`). A worker run posts exactly one `kind=report` board note: the `STATUS`..end block of its report, else its last 20 non-noise lines, then `exit N` (`[failed: <reason>]` on failure). Full stdout and stderr go to `.atlas/.run/logs/<worker>.log` and the pane. The worker is then marked finished in the registry (`atlas_todo.mark_finished`, with its exit code) and leaves the channel; `leave` and `mark_finished` are order independent. Failure classification scans only the output before the `STATUS` line, so a report quoting `foo.py:402` is not a failure. `atlas_mux kill` waits up to 2 s for the worker's own exit note, else posts the fallback report itself (`exit 137`, finished).
- **Selffix workers use their own channel** (`scripts/atlas_selffix.py`): `fix-N` runs on `<main>/selffix` with `ATLAS_CHANNEL` and `ATLAS_LEAD_NAME` set explicitly, so they never post into the lead's channel.
- **Selffix `ready` rows with a merged or deleted branch reconcile**: on the next tick a `ready` row whose branch is gone or already an ancestor becomes `merged`, a dead `running`/`verifying` row whose branch is gone becomes `merged`, the diffstat shows "branch gone", and `merge()` reports `branch_gone`.
- **Health error counter is windowed** (`scripts/atlas_dash_insights.py`): the dashboard log fold starts at the daemon's boot offset and ignores only 404s on `/static/`, `.js`, `.css` and `.map`; real errors that mention 404 still count.
- **`atlas_doctor` finds AGENTS.md from the git root** (`check_context_tooling`), so the `context-tooling` check no longer fails from a subdirectory.
- **Copy-command TypeError** in the dashboard CommandBlock (`js/ui-core.js`): the Copy button no longer throws; the label updates.
- **Completion gate (p) counts only registered members' notes on the run's lead channel** (`hooks/completion_gate.py` `_colony_channel_used`). A board note clears (p) only when it is on a lead channel of this session's lead (`lead-<first 6 of the session id>`), at or after the run start, and its owner is a registered or departed member that is not a lead. A lead's own note, another lead's channel and a stranger's report no longer count; IRC/`SendMessage` traffic recorded for the run still counts. Supersedes the 10.3.1 behavior (any note by an owner other than `lead`).
- **Tests can no longer replace the live dashboard or write `~/.claude/settings.json`.** `/api/behavior` honours `ATLAS_CLAUDE_SETTINGS` and the dashboard tests point it at a sandbox; payload-guard subprocesses and the colony, doctor and channel tests run isolated from the real daemon, `ATLAS_HOME` and leaked `ATLAS_CHANNEL`/`ATLAS_LEAD_NAME`/`ATLAS_WORKER_NAME`.

### Added
- **Atlas-scoped Colony roster page** (`#/colony`, `js/pages/colony.js`, `scripts/atlas_dash_colony.py`): the lead and the workers registered in this project's channel registry, each with its todos, last note, state and Send/Kill. `GET /api/v2/colony?project=<abs root>[&all=1]`, `POST /api/v2/colony/<name>/send {text, project}` and `POST /api/v2/colony/<name>/kill {project}` (routes mounted through `atlas_dash_herd.ROUTES`). States: `finished` (exit 0 recorded), `dead` (nonzero exit recorded, or a worker with no live pane or pid whose recorded pid is gone or whose log has not changed for 15 min), `stuck` (live, or with no liveness signal, silent 15 min with an open todo), `idle` (live pane idle; a lead that is not live and quiet) and `running`. Send and kill need `project` (400 `project_required`); send to a `finished`/`dead` member is 409 `member_finished`/`member_dead`; kill of a lead is 409 `lead_not_killable`; an unknown name is 404 `no_such_member`. A send to a steerable idle pane is typed into it, otherwise it is queued as a board note.
- **Top-level Channels page** (`#/channels`, `js/pages/channels.js`; Operate rail, chord `g n`); `#/irc`, `#/channel` and `#/agents?lens=channel` open it. The herdr iframe moved from `#/colony` to `#/terminal` (aliases `#/herd`, `#/herdr`, `#/console`, `lens=console`/`lens=colony`).
- **Dispatch creates member-owned todos** (`hooks/dispatch_tripwire.py` for `atlas:*` dispatches, `omp/channels.ts` `reviseForChannel` for any named agent except the generic `task`): each dispatched member gets one todo it owns on the lead channel; the generic `task` agent gets none.
- Fleet rows with no atlas task read "Not attached to an atlas task".

### Known limitations
- The note `owner` is self-asserted: a process can post as a registered member's name and its note is delivered to the lead. The guard blocks unregistered names, not impersonation of a registered member.
- Workers started outside `atlas_launch`, `atlas_mux spawn` or a dispatch are not registered; their notes land on the main channel and never reach a lead or clear gate (p).
- `hooks/test_atlas_contract.py::InstalledParityContract` skips ("atlas not installed at the manifest version") until atlas 10.4.0 is installed from the marketplace; once installed it compares the repo hooks with the installed copy.

## [10.3.1] - 2026-10-07

### Added
- **Supervision: a lead sees its subagents and their todo boards in the dashboard.** New Agents lens `#/agents?lens=supervision[&channel=<lead channel>]` (chord `g u`, palette "Go to Supervision", `js/pages/supervision-lens.js`): one tree per lead subchannel `<folder>@<branch>/<lead>`, the lead row then its subagents nested, each row with role chip, live pane presence (agents store, matched by name or pane id), todo counts (active, open, blocked, done), the in-progress item, every todo item, the last note with its age, **Message** (sets the Channel composer's To) and **Open** (inspector). The Channel lens gains a **Messages | Board** switch rendering the same per-member rows for the selected channel from `GET /api/v2/channels/<name>` `board.owners[]`; a lead subchannel's header and a lead's Fleet card carry **Supervise**. Pure grouping (`memberBoard`, `leadChannels`, `memberState`) lives in `js/chan-names.js` with tests in `js/chan-names.test.js`; the previously unused `todoCounts`/`todoSummary`/`noteText` helpers are now used. No backend change.

### Changed
- **Sweep harness matches the committed app** (`.atlas/.run/evidence/sweep/run.mjs`): Colony and its aliases pass on the herdr frame DOM instead of shell text (the old rule scored 44/64 on a correct tree), the route list is overview, activity, health, agents fleet/board/channel/supervision, colony, herd, console, herdr, work, irc, improve, projects, settings, and deep checks cover the rail against `GROUPS`, the `<folder>@<branch>` and `<main>/<lead>` fixture, the per-member board, the supervision tree and the lead card's Supervise action.

### Fixed
- **`session_boot` never spawns a second herdr-web-ui stack** (`hooks/session_boot.py` `_colony_stack_url`). Before starting anything it looks for an existing stack: `GET /api/health` (300 ms) on the status URL and ports 7317, 17317, 27317, 37317 and 47317, then the cached `upstream_plugin_on_port`, then one `ps` snapshot matched against `server/(managed|supervisor).ts` and `bun [<path>/]server/index.ts`. A stack found prints `colony: <url> (ready)` (or `colony: herdr web UI running (port unknown)`) and starts nothing; no stack with herdr running starts one flock-guarded detached `atlas_herdr.py ensure`; herdr down starts nothing; a cold cache starts a detached refresh and prints `colony: checking`; an unhealthy status is cached for 60 s. Known limit: the `ps` match is on the command line only. Tests: `hooks/test_session_boot_colony.py`.
- **`open-file` / `open-editor` reject broad and system roots** (`scripts/atlas_integrations.py` `_known_root`, `_valid_root`, `_bad_root`). `/`, the home directory and every ancestor of it, `/tmp`, `/var`, `/private`, `gettempdir()`, anything equal to or inside `/etc /usr /bin /sbin /System /Library /Applications`, non-directories, dot directories under home, `~/Library` and the bare `~/Downloads|Desktop|Documents|Library|Public`, and roots without `.git`, `.atlas` or `.claude-plugin` are 403 `unknown_root`, whatever the `projects` table or an agent cwd says (the real table held `/` and `/Users/jerry`). Containment is a `realpath` plus trailing-separator prefix check. New 403 `forbidden_path` for dot components outside a small allowlist and secret-looking names below a valid root. Known limit: a non-dot directory under home that carries a project marker is accepted. See `docs/architecture/atlas-integrations.md` "Root validation".
- **Settings page no longer sits on a skeleton.** `js/pages/settings.js` `load()` returns at once; the six sections load independently, each with its own Loading/error card and a **Retry** button, and a section that has not answered in 15 s becomes an honest `timed_out` error. Retry re-fetches all sections.
- **No test uses the OS temp root as cwd.** `omp/worker-report.test.ts` passed the bare temp dir to the channel code, which wrote `.atlas/.run/channels.json` (channel `T`) into `$TMPDIR` and made every temp-dir fixture resolve it as the project root. It now uses `mkdtemp`; `scripts/test_no_tmp_marker.py` fails on a `.atlas` marker in `$TMPDIR` or `/tmp` and on a bare temp-root `cwd` in omp, hooks and scripts tests.
- **Completion gate (p) has pinned behavior for subchannels.** The gate passes when any board note by an owner other than `lead` is at or after the run start (channel is not read, so a post in `<main>/<lead>` counts like one on the main channel) or IRC/`SendMessage` traffic was recorded; two or more atlas workers with neither still block once per session. `scripts/test_omp_transcript.py` now covers both the silent and the subchannel-post case on omp-derived state.

### Changed (verification)
- **Sweep harness theme deep check asserts a real change** (`.atlas/.run/evidence/sweep/run.mjs`): `data-theme`, the computed body background and the saved pref must all change after `#toggle-theme`; it previously passed on the stored pref alone (`dark->dark`).
- **Verification record.** `command-center-integrations-10.2.0-verified` (`partial`) and `command-center-integrations-10.2.0-reverified` (`verified`) in `.atlas/.run/findings.json`; evidence under `.atlas/.run/evidence/`. Open item: as last observed the listener on 7317 was the vendored copy under `~/.atlas/colony/herdr-web-ui` started via `atlas_herdr.py`, not the upstream plugin directory, while the user chose upstream only; exactly one stack ran and the fallback ports were free. Owner of `atlas_herdr.py` to decide (`docs/architecture/atlas-colony.md`).

### Removed
- Mobbin reference screenshots (`dashboard_ui/design/refs/`, 38 JPEGs) and the raw ui-ux-pro-max dump (`design/skill-output/`) removed for licensing; `design/REFERENCES.md` keeps the source links and attributions only.
- Dead dashboard code: `folderOf` and `stateFor` (fleet.js) and the unreferenced CSS classes `.irc-log`, `.agent-list`, `.agent-meta`, `.agent-counts`, `.pg-btn*`, `.pg-input`, `.pg-select`, `.field-error`, `.follow-chip`, `.faint`. `iconNames` and `fmtNumber` (dom.js) stay because `skills/atlas-orchestrate/references/dashboard-api.md` documents them.

## [10.3.0] - 2026-10-07

### Changed
- **Channel lens is one simple column.** `#/agents?lens=channel` now fills the canvas with a header (channel name, a select only when there is more than one channel, one dim `main · lead X · branch` line, one row of member chips: click = set `To`, the small icon opens the agent), the message log (last 100; the only scrolling region) and a composer that is always in view at 1440x900 and 390x844 (`To`, one textarea, Send). `To = Everyone` posts to the channel, `To = <member>` prompts that agent when its pane is idle and otherwise posts addressed to it, the same two backend calls as before. Removed: the channel tree column, the Members side column and its duplicate `<details>`, the Messages | Board tab pair and the channel Board panel, the `Prompt agent | Post to channel` toggle, the `Load earlier messages` button, per-message linkified file paths (plain monospace; only pane ids link), the per-message tick (a delivery glyph shows only for `refused`/`undeliverable`, with a tooltip) and the main/subchannel/lead/branch/full-name tags. Under 600px the author and recipient sit above the body, so it keeps the full width (it was a 1-character column). The rail's Fleet, Board and Channel items collapse into one **Agents** item; the Fleet | Board | Channel lens bar on the Agents page is the only navigation between them (`g a`, `g w`, `g n` and the `#/work`, `#/irc` aliases are unchanged). `ChannelMessage`, `ChannelList` and `Composer` (`js/ui-data.js`) gain opt-in `plain` / `simple` options; the Fleet inspector keeps its linkified paths and two-mode composer. New `js/channel-lens.test.js` (bun test).
- **Colony shows one chrome layer, on an agent.** Inside the Atlas frame (`?chrome=full`) herdr-web-ui no longer opens its own `Sidebar` (file explorer/git) panes: the first paint is the working agent's chat or terminal instead of the file tree of `~/.config/herdr`, or "No agents running. Start one from Agents." when there is none. The leaked `Sidebar` title, the second tab row and the toolbar duplicates are gone: one slim strip carries the workspace tabs (or the pane title), the connection dot and the Chat/Terminal switch. On a phone the terminal key bar shows only while the soft keyboard is up, so it no longer stacks on the Atlas bottom tab bar. Patches: `colony/herdr-web-ui` `src/lib/dagPane.ts`, `src/App.tsx`, `src/styles.css`, the three `i18n.*.ts` dictionaries.
- **"Tool error unclassified" no longer dominates Needs attention and Health.** `classify_error` (`scripts/atlas_db.py`) now maps the recurring causes that fell through to `unknown` onto the existing classes: OMP edit/tool rejections (`PUT N.=M rejected`, `EISDIR`, `No such tool: xd://`, `Unknown agent|skill|daemon`, bad JSON-query/SQLite/selector arguments, cmux-unsupported calls, consent/elicitation refusals) are `model_misuse`; an exited OMP process, cancelled prompts, closed/detached browser sessions, missing modules and failed auth checks are `environment`; a shell result that fills the 500-char snippet cap with no failure marker is a non-zero exit whose marker was cut, so `environment`. Over 14 days the unknown-with-snippet events drop 272 to 26 and the Overview Silent failures KPI 231 to 63 (7d). User-script tracebacks and short unmarked output stay `unknown`. The Overview KPI "Open findings" is now "Doctor findings" (open doctor-ledger rows) and the top-bar pill reads "attention items", the same list as Needs attention, so the three counts name their scope.
- **The dashboard is now the Atlas Command Center** (it was the Atlas Workboard). One shell: a collapsible rail with Observe, Operate, Improve and Configure groups and a live tree of herdr workspaces, tabs and agents under Operate; a top bar; a canvas; one inspector (docked, overlay or bottom sheet by width). Operate holds one **Agents** page with three lenses (Fleet, Board, Channel, `#/agents?lens=`) and the **Colony** page (`#/colony[?pane=<id>]`, chord `g c`, also `g x`). `#/herd`, `#/herdr`, `#/console` and `#/agents?lens=colony` redirect to `#/colony`; `#/work` and `#/irc` redirect to the Board and Channel lenses. Chords: `g a` Agents, `g l` Activity, `g i` Improve (was IRC), `g w` Board, `g c` Colony, `g n` Channel.
- **Fleet** shows every agent with a state (`working`, `input`, `idle`, `done`, `unknown`, derived `fail`), age in state, tab label, parent pane and subagents, and a "New workspace" button. Workspace, tab and pane create, rename, close and send-keys are native through the host's same-origin `/api/workspace|tab|pane/*` routes (only when served under `/atlas/`; standalone they explain why they cannot run). The inspector's Terminal tab frames `/?pane=<id>&machine=local&chrome=pane&theme=<t>`.
- **Colony** is a single page that is only the herdr-web-ui app framed edge to edge (see Added). The old Colony page iframe (`js/pages/herd.js`, which framed `/?embed=1`), the IRC page (`js/pages/irc.js`), the Herdr console page and rail entry, the Colony lens (`js/pages/colony-lens.js`) with its Console | Map control, the `view` URL parameter and the `atlas.colony.view` sessionStorage key are deleted; there are no herd or irc page files (`#/herd`, `#/herdr`, `#/console` redirect to `#/colony`, `#/work` and `#/irc` to lenses, via `ALIASES` in `js/app.js`).
- **Colony page** (`pages/herdr.js`) hosts the herdr UI as `?chrome=full&theme=<t>` (the patched host drops its header and sidebar when framed) edge to edge, with no header, lens bar or toggle of its own, iframe sandbox `allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox allow-downloads` and `allow="clipboard-read; clipboard-write; microphone; fullscreen"`. Under `/atlas/` both frames use `location.origin`.
- **Colony iframe stays put.** `pages/herdr.js` exports `noteFramePane(pane)`; the `herdr:selected-pane` handler in `js/app.js` calls it, so the frame node and `src` are not rebuilt (no reload) when the frame reports its own pane, nor on store or SSE ticks. A pane that arrives from outside (deep link, Fleet "Open in Colony", route change) still navigates it.
- **"Herdr console" labels and the `g x` chord are gone.** `g c` opens Colony; the settings navigation editor lists `Colony` (`js/pages/settings.js`, `js/nav-order.js`). Superseded design: `dashboard_ui/design/DECISIONS.md` entry 21.
- **Health is measured or says why not.** Each subsystem has `measured`, `reason`, a real `last_ok` and `last_fail` (never invented), `evidence[]` and a 10-bucket `history[]` (or `history_reason`); the UI shows `Not measured: <reason>` and a sparkline.
- **Framed mode** (`data-shell="framed"`): the dashboard inside a frame has no rail, posts `atlas:attention` and `atlas:title` to the parent and accepts `atlas:theme` only from `window.parent`.

### Added
- **Colony page embeds the herdr UI.** `js/pages/herdr.js` renders one `div.page.colony-page` holding only the iframe (`consoleUrl` in `js/fleet.js`: `<origin>/?chrome=full&theme=<t>`, plus `pane=<id>&machine=local` for `#/colony?pane=<id>`). `css/fleet.css` lets the frame fill the canvas. The Fleet inspector button is "Open in Colony".
- **Console frame states.** `pages/herdr.js` exports `mountConsoleFrame(ctx, body)`: loading, "herdr isn't running" (**Recheck**), "The terminal service isn't running. The agent list is live; terminals need it." with **Start terminal service** (`POST herd/ensure`) and **Recheck**, and a "Colony is slow to load" card after 12 s; the frame is never built when the dashboard is itself framed ("Colony cannot open inside itself"). The Fleet inspector Terminal tab still frames one pane as `?chrome=pane`.
- **Mobile entry.** `MOBILE_TABS` moved from `js/app.js` to `js/nav-order.js`; the mobile bar and More popover carry one `Colony` entry (`#/colony`) in the saved nav order; saved nav orders containing `herd`, `herdr` or `console` map to `colony` (`NAV_ALIASES`). `js/colony-embed.test.js` and `js/nav-order.test.js` (bun test) cover the console frame (URL, sandbox, pane deep link, no recreation on redraw), the web-UI-down recovery card, the recursion guard and the mobile nav model.
- **Channel registration is automatic.** An omp `task` dispatch (`omp/channels.ts`), a Claude Code `Task`/`Agent` dispatch (`hooks/dispatch_tripwire.py` `_channel_dispatch`) and a mux/launch worker (`atlas_todo._register_worker`, on its first channel-less board note; it joins the newest lead subchannel or opens `<main>/lead`) register the worker under `<folder>@<branch>/<lead>` (`@<short-sha>` on a detached HEAD, the folder name outside git). `channel-open --root` canonicalizes a subdirectory to the project root, `default_channel` routes notes from owner `lead` to the newest lead subchannel, and `channel_board` groups the lead's own plan items under the lead. A `channel-open` or dispatch-hook failure is recorded in `hook-faults.jsonl` instead of printing to stderr. `ATLAS_CHANNELS=off` disables the wiring. Tests: `scripts/test_atlas_channels.py`, `omp/channels.test.ts`, `hooks/test_channel_dispatch.py`.
- **Channels.** Notes carry a `channel`: the main channel `<folder>@<branch>` (`@<short-sha>` on a detached HEAD, the basename outside git) and a subchannel `<main>/<lead>` per lead, registered in `.atlas/.run/channels.json`. `atlas_todo.py` gains `channels`, `channel-open`, `channel-board`, `inbox` and `--channel` on `note` and `notes`. Delivery is scoped: a worker gets notes addressed to it (or `to=all`) only in channels it belongs to; another lead's subchannel and another branch's main channel never reach it. A lead's first dispatch opens its subchannel and appends a `CHANNEL:` block to each subagent's brief: Claude Code in `hooks/dispatch_tripwire.py` (`_channel_dispatch`), omp in `omp/channels.ts` (called from `omp/worker-report.ts`; the hook bridge now sends the omp agent id as `agent_name`). `ATLAS_CHANNELS=off` disables it. Contract text in `contracts/worker-protocol.json` and `references/operating-contract.md`. Model and limits: `docs/architecture/atlas-channels.md`.
- **Dashboard routes.** `GET /api/v2/channels`, `GET /api/v2/channels/<name>?since=&limit=` (channel, messages, board in one response), token-guarded `POST /api/v2/channels`; `GET /api/v2/agents` (unified `AgentRecord` list with `layers`, `state_changed_at`, `tab_label`, `children`, `parent_pane`; SSE topic `agents`), `GET /api/v2/agents/<id>/peek` (bounded, redacted, token-guarded), token-guarded `POST /api/v2/agents/<id>/prompt`, `GET /api/v2/herd/console`. Every route the UI calls is documented with real responses in `scripts/dashboard_ui/design/API.md`.
- **herdr host (`colony/herdr-web-ui`).** The vendored app is patched, not unmodified: besides `server/atlas-gateway.ts`, `server/atlas-landing.ts` and `server/index.ts`, the app sources `src/App.tsx`, `src/lib/atlasBridge.ts` (new), `src/lib/settings.ts`, `src/components/DevicesPanel.tsx`, `src/styles.css` and `public/sw.js` carry atlas changes, all listed under `ATLAS-PATCHES` in `UPSTREAM.md`. `?chrome=pane` (title strip plus terminal/chat, honours `?theme=`) is what the Fleet inspector frames; `?chrome=full` counts only when framed and then drops the header, sidebar toggle and workspace drawer (a top-level visit keeps the normal UI); legacy `?embed=1` is retired and rewritten in place (`chrome=pane` with `pane=`, else `chrome=full`); the root landing redirect is bypassed by `?chrome`. In a framed non-pane host the header and palette Sign out and the current device's Revoke are hidden (the cookie is shared with the Atlas shell). A same-origin `postMessage` bridge posts `herdr:selected-pane` and `herdr:attention` and accepts `atlas:theme` and `atlas:select-pane` from the parent window only. The gateway answers a navigation to an unreachable dashboard with an HTML page (502) instead of JSON.
- **Integrations** (`scripts/atlas_integrations.py`, routes in `scripts/atlas_dash_integrations.py`): `GET /api/v2/integrations`, `GET /api/v2/projects/hp`, `GET /api/v2/deck`, and token-guarded `POST /api/v2/projects/hp/threads`, `/open-file`, `/open-editor` for herdr-projects (`thread start ... --task-file -`), herdr-file-viewer (`herdr plugin pane open --plugin herdr-file-viewer --entrypoint file-viewer` with `HERDR_FILE_VIEWER_ROOT` / `HERDR_FILE_VIEWER_OPEN`), tode (`--goto <path>:<line>:1`, detached; its `--auth none` code-server is never embedded) and Captain's Deck (needs Firstmate). Errors: 403 `unknown_root` / `path_outside_root`, 424 `plugin_not_installed` / `tool_not_installed` with `install_cmd`, 429 `duplicate_viewer`. Atlas never installs or configures any of them. UI: `js/integrations.js` (Settings Integrations panel, path:line links, Files panel), `js/hp.js` (Projects "Herdr projects" section, New thread dialog), palette actions "Open in editor" and "New herdr project thread".
- **cmux browser contract.** `contracts/mcp-servers.json` `browserServers["cmux-browser"]` classifies all 45 `browser_*` tools (11 read-only, 23 state-changing, 11 sensitive; 24 allowed to subagents); `ui-runtime-tester` drives it (screenshots under `/tmp/atlas-shots/`); `atlas_doctor.py` gains WARN-severity checks `cmux-socket` and `cmux-browser` (n/a without cmux, WARN when the MCP server is not registered).
- **`atlas_scorecard.py run|diff`** measures every Atlas surface hermetically and diffs two runs (exit 1 on regression); durable evidence of the last wave is under `.atlas/.run/evidence/scorecard/`.

### Fixed
- `atlas_herdr.py ensure` no longer reuses a running vendored server on a stale mirror: the `.atlas-build` stamp hashes the whole vendored tree, and a stale stamp now builds first, then stops and restarts only the vendored instance (`action: restarted`, `reason: stale_mirror`); a failed build leaves the running server untouched and returns `ok: false`.
- The herdr-web-ui service worker no longer caches the Atlas shell as `/` (the poisoned `herdr-web-ui-v4-ram` cache is deleted; the cache is keyed by path and never handles `/atlas` navigations). A notification click prefers a top-level herdr page and otherwise opens `/atlas/#/colony?pane=<id>` (the router redirects the older `#/herdr?pane=<id>` there).
- `public/sw.js` bumped to `v6`: top-level navigations to `/` are not handled by the service worker, so the landing redirect to `/atlas/#/herd` keeps working after the first visit; every older cache is deleted on activation.
- `?chrome=full` hides the herdr rail and header when framed by the dashboard (Colony page). Upstream takeover order: stop -> disable -> `rm` colony/port -> ensure.
- **omp workers no longer fail with `--thinking="medium"`.** `scripts/atlas_mux.py` `_frontmatter` strips one matched pair of surrounding quotes from agent frontmatter scalars; `omp/gen-agents.ts` quotes them (`thinkingLevel: "medium"` in all 13 `omp/agents/*.md`) and omp rejected the quoted value (exit 2). The generator is unchanged; `scripts/test_atlas_mux.py` runs every shipped agent file through the argv builder and the pane command.
- The delegation gate expands a leading `~` and `$HOME` / `${HOME}` in edit targets (`omp/contracts.ts` `resolveTarget`, `hooks/dispatch_tripwire.py` `_is_orchestration_path`); before, `~/x` was treated as cwd-relative. Out-of-repo user config still counts as a non-docs edit.
- `hooks/session_boot.py`: with a cold colony status cache the probe now runs detached and boot prints `colony: checking` instead of waiting; an unhealthy status is cached for 60 s.
- Colony docs now match the code: the install flow (`atlas_herdr.py ensure` mirrors to `$ATLAS_HOME/colony`, builds, binds 7317 when free, otherwise a fallback port with the `takeover` hint), the env vars (`ATLAS_COLONY`, `ATLAS_COLONY_TRANSPORT`, `ATLAS_LANDING`, `ATLAS_DASHBOARD_URL`, `ATLAS_REMOTE_PORT`, `HERDR_WEB_TOKEN`, `HERDR_WEB_URL`) and the takeover order. To take 7317 from an upstream herdr-web-ui, stop it first (`herdr plugin action invoke stop --plugin devswha.herdr-web-ui`), then `herdr plugin disable devswha.herdr-web-ui`, `rm -f $ATLAS_HOME/colony/port`, `atlas_herdr.py ensure`; disabling first makes `stop` fail (`plugin_disabled`). Verified 2026-10-07 after that sequence: the vendored build was the sole 7317 listener, `/atlas/api/health` returned the dashboard JSON locally and over the tailnet `:8443` URL, `/` redirected to `/atlas/#/herd` and a forwarded unauthenticated request got `pairing_required`.

- **Health hooks row no longer reads `fail` forever after one breaker trip.** `atlas_dash_insights.py` (hooks subsystem) is `fail` only while the newest `hook_burst_tripped` is newer than or equal to the newest successful hook run; an older trip with a later hook run is `warn` and the detail names it (`last trip <ISO timestamp> (session <12-char id>)`); no trip is `ok`; swallowed hook crashes still `warn`, and hook fault entries keep their severity. The dashboard daemon imports its Python at start, so the live row changes only after that daemon restarts.
- **Channel registration cannot hang a note or a dispatch.** `atlas_memory._file_lock(path, timeout=None)` gained an optional bounded wait (`LockTimeout`; default still blocks). `atlas_todo.CHANNEL_LOCK_TIMEOUT_S = 2.0` bounds `_register_worker` and `open_lead_channel`, and `hooks/dispatch_tripwire.py` `_channel_dispatch` passes it too. A timeout is recorded in `hook-faults.jsonl` as `atlas_todo.register_worker.lock_timeout` or `dispatch_tripwire.channel_lock_timeout` (never stderr) and the note or dispatch proceeds.
- **Deny detection parses the hook JSON.** `dispatch_tripwire._is_deny(out)` reads `hookSpecificOutput.permissionDecision` from the emitted JSON instead of matching literal text, so spacing or key order cannot hide a denial; a denied dispatch never opens a channel.
- **omp `--thinking` regression:** the generator (`omp/gen-agents.ts`) quotes scalars (`thinkingLevel: "medium"`) while the reader (`atlas_mux._frontmatter`) did not unquote, so omp got `--thinking="medium"` and exited 2. The reader now strips one quote pair; `scripts/test_atlas_mux.py` `ShippedOmpAgentsThinkingTests` checks every shipped `omp/agents/*.md` through the argv builder, the pane command and the `spawn` CLI.
- **Hook-fault fixtures are isolated.** `omp/hook-bridge.test.ts`, `omp/stop-bridge.test.ts` and `omp/index.test.ts` point `ATLAS_HOME` (and `ATLAS_DB` in the last) at a temp directory, so the bridge tests no longer write the real `~/.atlas/hook-faults.jsonl`.

**Updating the plugin.** The running omp and Claude Code runtimes load the **installed plugin cache**, so the dispatch fix, the channel registration and the Colony page reach a live session only after this tree is committed, released and the plugin is reinstalled or updated from this marketplace repo. The dashboard daemon on `127.0.0.1:7421` serves `dashboard_ui/` from the repo directly, so only the UI part is live without an update. This is plugin version 10.3.0.

Docs: `docs/architecture/atlas-workboard.md` (product overview), `docs/architecture/atlas-colony.md`, new `docs/architecture/atlas-channels.md`, new `docs/architecture/atlas-integrations.md`, `docs/architecture/atlas-harness-parity.md`.

### Breaking
- The colony runs on **herdr**, not tmux. `atlas_mux.transport()` returns
  `herdr` by default; `tmux` only when `ATLAS_COLONY_TRANSPORT=tmux` is set or
  the herdr socket does not answer. `atlas_launch.launch()` keeps its
  signature. Workers still need `ATLAS_MUX=tmux` to unlock `atlas_mux.py spawn`
  (the name is historical and unchanged).
- `scripts/atlas_dash_colony.py` and the tmux **Colony** dashboard page
  (`dashboard_ui/js/pages/colony.js`) are deleted. Removed routes:
  `GET /api/v2/colony`, `/colony/agent`, `/colony/capture` and
  `POST /api/v2/colony/send`, `/colony/kill`, `/colony/spawn-help`,
  `/colony/attach-command`. `/api/v2/stream` no longer emits a `colony` event
  (the topics are `herd`, `agents`, `todos`, `irc`, `health`, `improve`), and
  `_SENSITIVE_GET` no longer lists the colony capture/agent routes. The
  dashboard has no `herd`, `colony` or `irc` page files: Operate holds the
  Fleet, Board and Channel lenses of `pages/agents.js` plus the
  Colony page `pages/herdr.js` (aliases `#/herd`, `#/herdr`, `#/console`,
  `#/work`, `#/irc` in `js/app.js`).

### Added
- **The Atlas dashboard is the shell; herdr-web-ui is framed by the Herdr
  console and the Fleet inspector.** herdr-web-ui is vendored at
  `colony/herdr-web-ui` (MIT; every atlas patch, server and app source, is
  listed under `ATLAS-PATCHES` in its `UPSTREAM.md`) and runs as the one colony
  web UI: `atlas_herdr.py ensure` mirrors it to `$ATLAS_HOME/colony`, builds it
  and binds `127.0.0.1:7317` when that port is free, otherwise a fallback port
  (a user-run upstream instance on 7317 is never touched; `status` prints the
  `takeover` hint). The dashboard's own nav (Observe, Operate, Improve,
  Configure) is the only Atlas navigation; framed inside it the herdr-web-ui app
  shows no Atlas navigation, header chip or nested dashboard. The herdr core
  stays an installed binary checked against `colony/herdr/PIN.json`.
- Front door: the Bun root `/` redirects browsers to `/atlas/#/herd` (the
  Command Center router redirects `#/herd` to `#/colony`). Flow: browser ->
  `tailscale serve :8443` -> herdr-web-ui Bun server; after its own auth a
  plain browser navigation of `/` gets `302 /atlas/#/herd`
  (`server/atlas-landing.ts`; any `embed`, `pane`, `machine` or `chrome` query
  serves the SPA) and `/atlas/**` is proxied to the loopback dashboard
  (`server/atlas-gateway.ts`). The Colony page frames `/?chrome=full`, the
  Fleet inspector frames `/?pane=<id>&machine=local&chrome=pane&theme=<t>`; the
  legacy `?embed=1` is rewritten by the host. `ATLAS_LANDING=off` disables the
  redirect; `ATLAS_DASHBOARD_URL` (loopback only, default
  `http://127.0.0.1:7421`) points the gateway at the dashboard.
- `atlas_dash_colony.py` is split into `atlas_dash_work.py` (`/api/v2/todos`)
  and `atlas_dash_irc.py` (`GET/POST /api/v2/irc`). IRC delivery to a named
  agent goes through `atlas_herdr.send_prompt` (idle interactive `claude`/`omp`
  panes only) and stamps `delivery=delivered|refused` on the board note so the
  worker's hook never injects it twice; otherwise the note stays `queued`.
- `atlas_dash_herd.py` routes: `GET /api/v2/herd`, `/herd/status`,
  `/herd/agents`, `/herd/colony` (pinned-binary check, web UI state, live
  colony panes) and `POST /api/v2/herd/agents/<pane>/prompt`, `/herd/ensure`,
  `/herd/panes` (opens a worker through `atlas_launch.launch`),
  `/herd/panes/<pane>/kill` (colony panes only).
- `atlas_herdr.py` manages the one **vendored** colony web UI (healthy ->
  reused; a `managed.ts` process -> wait; else mirror to
  `$ATLAS_HOME/colony/herdr-web-ui`, `bun install --frozen-lockfile` +
  `bun run build`, then `bun scripts/plugin.ts start` under the flock; herdr
  itself is never started). `status` reports `duplicates` for extra
  `managed.ts` processes and `upstream_plugin_on_port` + `takeover` commands
  when a user-run upstream herdr-web-ui holds the port. New verbs
  `install-check` and
  `create-pane --name N [--cwd D] [--run R] [--env K=V ...] -- <command...>`.
- Worker panes carry `ATLAS_PROJECT_ROOT`, `ATLAS_WORKER_NAME` and the
  `FORWARDED_ENV` lead env as pins in the pane command itself, whatever the
  transport (`atlas_mux.pane_env`).
- `hooks/session_boot.py` `ensure_colony()`: reads a cached `atlas_herdr.py status`
  (`$ATLAS_HOME/herdr-status-cache.json`), reports a healthy web UI, or starts
  `atlas_herdr.py ensure` detached (log `$ATLAS_HOME/herdr-ensure.log`) when
  herdr runs but the web UI does not; the ensure takes the shared flock, so a
  second instance is never started. Fail-open; `ATLAS_COLONY=off` disables it.
- `scripts/atlas_remote.py status|plan|apply --yes [--replace]|disable --yes|url`:
  tailnet-only access to the colony through `tailscale serve`
  (`ATLAS_REMOTE_PORT`, default 8443, clamped 1024-65535, never 443; funnel is
  never enabled and `status` warns on any funnel entry). `apply` refuses when an
  anonymous tailnet request would be let in (no `HERDR_WEB_TOKEN`, owner
  login or paired device). See
  `skills/atlas-orchestrate/references/remote-access.md`.
- Tests: `test_atlas_remote.py`, `test_atlas_dash_work.py`,
  `test_atlas_dash_irc.py`, `test_atlas_herdr.py` (extended);
  `test_atlas_mux.py` and `test_atlas_launch.py` cover the transport choice and
  env pins.

### Changed
- The plugin version is 10.2.0 in `plugin.json` and `marketplace.json`, so
  `ensure_daemon` replaces a running 10.1.x dashboard daemon at the next
  SessionStart.
- The `Colony / mux` health card (id `mux`) still reports worker runs that never
  closed; it no longer reads tmux rigs.

The entries below were written before the colony rebuild and ship in 10.2.0
too. Where one mentions the Herd iframe, the tmux Colony page or
`atlas_dash_colony`, the sections above supersede it.

### Added (pre-rebuild)
- Dashboard **Herd** page (Operate group, chord `g c`): embeds herdr-web-ui
  (`http://127.0.0.1:7317`) in an iframe to watch agent terminals side by
  side. Routes: `GET /api/v2/herd` (state) and `POST /api/v2/herd/ensure`
  (start if absent).
- Single-instance herdr guard (`scripts/atlas_herdr.py`): herdr-web-ui is
  launched only when no instance answers `/api/health` and no `managed.ts`
  process exists. A `flock` serialises the check-and-spawn, so concurrent
  sessions never start duplicates. CLI:
  `python3 plugins/atlas/scripts/atlas_herdr.py status|ensure|reap`.
- Herd is a native agent table, not only an iframe. `atlas_herdr.py` talks to
  the herdr unix socket (one request per connection) and normalises agents
  (pane, workspace, kind, status, cwd, title, deep link
  `/?pane=<id>&machine=local`; session paths are never exposed). New dashboard
  routes: `GET /api/v2/herd/status`, `GET /api/v2/herd/agents` (always HTTP
  200), `POST /api/v2/herd/agents/<pane>/prompt` (idle panes only, 8000 chars,
  token-guarded; 404/409/400/503/502 mapped) and `POST /api/v2/herd/ensure`.
  `status` reports `ok | server_down | web_ui_down`: with the herdr server
  down `ensure` refuses ("Atlas cannot start herdr itself") and the page shows
  no Start button. `herd.js` adds status dots, an Open pane link, a prompt
  composer and `#/herd?pane=` deep links; Colony shows a herdr chip when one
  pane matches the rig's project and harness.
- `atlas_doctor.py --purge-tmp-sessions [--apply]`: removes sessions whose
  transcript sits under the OS temp dir, with their child rows. Dry run unless
  `--apply`. `ingest_session` now skips temp-dir transcripts unless
  `ATLAS_DB`/`ATLAS_HOME` isolates them or `ATLAS_ALLOW_TMP_INGEST=1`.
- Doctor behavioural checks beside the install checks: `hook-faults` (24 h;
  5+ FAIL, 1-4 WARN), `gates-armed`, `omp-bridge` (registry, files, version
  match), `db-writable`, `db-recent-writes` and `enforcement-rates` (7 d;
  20+ native grep/glob executed with none denied = FAIL "gates are INERT").
  The verdict counts FAILs only, so inert enforcement is never HEALTHY.
  `atlas_db.atlas_home()` is the single `ATLAS_HOME` resolver for the doctor.
- `python3 plugins/atlas/scripts/atlas_scorecard.py run|diff`: deterministic
  measurement of every atlas surface. `run --root <plugins/atlas dir> --out
  file.json` measures a tree in a hermetic sandbox; `diff a.json b.json` prints
  per-metric verdicts and exits 1 on a regression (see `--help`).
- `omp/package.json` `typecheck` script (`bun run typecheck`) with a strict
  `tsconfig.json`.
- `node test-mcp-tools.mjs` runs both a `--placeholders` and a `--no-creds`
  mode (the default runs both) under an empty `HOME`, so a configured
  `~/.config/atlas/atlas.env` cannot leak into probes.
- Dashboard `improve` and `todos` are paged by default; `?full=1`,
  `?limit=N|all&offset=N` and `?done=N|all` return the rest and a `page` field
  says what was cut.
- `skills/atlas-orchestrate/references/tool-routing.md` documents ponytail's
  injected rule block and the Azure best-practices `intent` requirement.

### Changed
- omp bridge: `tool_call`/`tool_result` share one 20 s budget
  (`TOOL_CALL_BUDGET_MS`, under omp's 30 s block) across the transcript lookup,
  all hooks and every `task` batch item. Hooks of one call run concurrently
  (results folded in `hooks.json` order, first deny wins); a hung hook is
  abandoned and recorded in `hook-faults.jsonl` (`recordFault`). Bash
  PreToolUse p50 188 -> 57 ms. Stop hooks also run concurrently inside the
  remaining budget (conversion capped at 8 s).
- omp bridge device classification: every `xd://mcp__` write is an MCP name
  (fail closed, never Write); `atlas_connectwise` and `mcp_search` are split
  correctly (33/33 devices in the table test); `matcherNames()` adds the
  `mcp__plugin_atlas_<srv>__` alias so `connector_credential_watch` fires for
  atlas connectors. `ctx_batch_execute`, `ctx_execute_file` and
  `ctx_fetch_and_index` map to `xd://` devices.
- omp bridge: non-blocking Stop `additionalContext` is delivered once per
  distinct text (never with a block, never while `stop_hook_active`);
  `permissionDecision: ask` fails closed as a deny; `edit`/`ast_edit` with
  `paths` yield one hook payload per path.
- Hooks share payload normalisation and fail-open-with-trace
  (`atlas_hook_guard.load_payload` / `run_hook`): empty stdin is a quiet no-op;
  malformed or wrong-typed payloads and hook crashes leave one
  `hook-faults.jsonl` row and exit 0. All 19 hooks.json entries without a
  timeout now have one (10-60 s); `fallow_gate` budgets 275 s.
- `bash_advisor` parses git commands once with bounded work
  (`_git_subcommands`: first 2048 chars, at most 4096 segments); `fallow_gate`
  imports that parser instead of its own regex. `rm -rf` on `~/`, `$HOME`,
  `find / -delete` and `mkfs` as a command word are flagged; `echo mkfs` is not.
- omp worker agents list `xd://` devices (`SendMessage` becomes `write
  agent://`), the ten read-only agents lose the serena/lean-ctx edit tools
  (`disallowedTools`; `omp/agent-guard.ts` blocks the matching `write`), every
  haiku-pinned agent maps to `@atlas-mechanic`, and there is one
  `references/operating-contract.md` (the skill copy was deleted). `atlas-audit`
  and `atlas-review` no longer fork `general-purpose`.
- Stricter dispatch and report gates: dispatch spec blocks must be
  clause-anchored with a non-empty body and tool names inside a `TOOLS:` block;
  every deny logs a `dispatch_denied:<code>` friction row and `dispatches.model`
  is filled. `worker_report_gate` also checks `STEPS` (`N/M`, N<=M), that a
  DONE report has a numbered `command -> output` EVIDENCE item, and that
  DONE `FILES_CHANGED` paths exist or are in git status.
- Mailbox: board notes carry a board-wide monotonic `seq` (stamped under the
  notes lock); the hook cursor is `{ts, seq}`. A note already delivered or
  refused is not injected again. Any message to a named agent is tracked
  (`queued`, `read`, `delivered`, `refused`, `undeliverable` after 900 s);
  `POST /api/v2/irc` returns the guard status (409) instead of 200 `ok:false`.
  `GET /api/v2/irc` pages with `more` and a `since` cursor.
- Pane delivery takes a per-pane flock and refuses typed text left of the
  cursor with `409 input_pending` (`force:true` overrides); text and Enter go
  in one tmux call. Prompt detection reads only the live pane tail.
- Killing a worker (dashboard, `atlas_mux kill`, SIGTERM/SIGHUP/SIGINT) writes
  an `exit 137` note; the colony snapshot reconciles a window that vanished
  without an exit note. `atlas_mux` session create, name check and new-window
  run under one per-session flock.
- Dashboard: single-flight 2 s cache on the hot v2 GETs, one shared SSE sampler
  per project filter, `Last-Event-ID` resume, route failures sent as
  `route_error`, compact JSON, listen backlog 128, `preview`/`last_ts` out of
  the change hash (colony refreshes every 30 s).
- Connectors: `CONNECTOR_AUTH` lists per-connector credential alternatives so
  "configured" means required secrets are present (9 of 12 read unconfigured
  with only sensitive fields set); `atlas_control.test_connector` launches the
  real `.mcp.json` command and calls `<vendor>_status`. Settings, the plugin
  `.env` and JSON writes are atomic at 0600 (`write_private`), and an
  unparseable `settings.json` is no longer overwritten. Credential precedence:
  shell export, `ATLAS_ENV_FILE`, `~/.config/atlas/atlas.env`, `CFG_*`.
- Herd: the herdr web UI port is pinned with `PORT=7317` in the herdr plugin's
  config `.env` (`~/.config/herdr/plugins/config/devswha.herdr-web-ui/.env`).
  herdr's own `[[startup]]` hook is vendor code and is guarded only by its
  `supervisor.lock` and that pinned port; the atlas guard
  (`atlas_herdr.py status|ensure|reap`) covers atlas-initiated starts.
- Self-fix `remeasure` verdicts are `improved | no_change | regressed |
  not_reproduced | no_baseline` (noise band max(0.01, 2% of baseline)) instead
  of reporting 0.0 for a miner that stopped firing. Unvalidated judgments
  (`done_claim_unverified`, `verbosity`) are scored but never mined into
  findings.


### Fixed
- The recall gate denies every call until a claude-mem recall happens (the
  contract in `mandates.json` wins; the old deny-once-per-session path is
  gone). `TodoWrite`/`todo` and `ToolSearch` are exempt, subagents are never
  gated, a recall call counts at PreToolUse time, and an unwritable marker
  dir or an enabled-but-unmounted claude-mem fails open with an
  `atlas_faults` row.
- Circuit-breaker bypasses are visible: `completion_gate` bypassed by the Stop
  breaker writes a `hook-faults` row and a stderr line `completion_gate
  BYPASSED` on every bypassed Stop; other hooks write one fault row on the trip.
- `completion_gate` no longer swallows an unusable atlas DB (fault row plus
  stderr "orchestration gates inert"); `format_after_edit` and
  `prompt_optimizer` record failures.
- `connector_credential_watch` requires an error signal (`isError`, a
  401/403/400 status key, an `error` field or an opening error banner) before
  matching, so benign data containing "401" or "Forbidden" no longer fires.
- `memory_capture` redacts secrets (PEM keys, JWTs, Bearer/Basic, URL
  userinfo, common API key shapes, `key=value`) before clipping and on load,
  so stored secrets are also scrubbed from the SessionStart injection.
- omp advisor: a note is marked `seen` only after a successful board write
  (a failed note is retried); `seen` and the stop-block counter reset on
  `session_start`/`session_switch`. Run state begins on `session_switch`; a
  failed git probe in the shell-edit tracker is cached 60 s; `ast_edit` counts
  toward the delegation gate; the `CLAUDE_PLUGIN_ROOT` rewrite and lean-ctx
  wrap run in one handler so a rewritten command is also wrapped.
- `atlas_doctor.py --hook` returns 0 on any internal error and leaves a fault
  line; corrupt state no longer crashes it. The tool-error miner uses a
  14-day window and excludes temp-dir sessions. `ingest_session` refreshes
  chronicle facets after every ingest and tops up omp dispatches from `task`
  calls.
- Herd status no longer reports "herdr is not running" with a Start button
  when only the herdr server is down (`server_down` vs `web_ui_down`).
- Dashboard "silent failures" (~1000/week) were mostly not atlas faults:
  enforcement denies and external tool errors were counted as failures; 4925
  old error rows lacked `error_snippet`; gates were armed in `/tmp`, mux bench
  and markerless directories; hooks failed open with no record; dispatches
  were logged with an empty `agent_type`.
- `atlas_db.classify_error` classes errors as `deny`, `model_misuse`,
  `environment`, `tool_fault` or `unknown`. The KPI counts only
  atlas-attributable classes; a new "Tool errors by cause" card shows the rest.
  Pre-capture rows fold into `tool_error_legacy` (uncounted).
- `session_ingest.py --backfill-errors` fills missing error data from surviving
  claude/omp transcripts (idempotent).
- `scripts/atlas_scope.py` and `omp/scope.ts` `gates_armed` share the same
  marker lists (contract-tested). `ATLAS_GATES=always|off` overrides.
  Unarmed directories still log dispatches and keep the nested-dispatch deny;
  only soft policy denies are skipped there.
- The claude-mem recall gate fails open when claude-mem is enabled in plugin
  settings but no claude-mem MCP server is configured for the cwd (project
  `.mcp.json`, `~/.claude.json`, plugin `.mcp.json`, settings). (The
  "fails open after the first deny" half was removed: the gate now denies on
  every attempt until a recall; see above.)
- `atlas_db.error_snippet_of` keeps a long Python traceback's head plus its
  tail (last frame and exception line) within the same 500-char cap.
- The completion gate's phased-todo hint names `atlas_todo.py` by absolute
  path instead of `${CLAUDE_PLUGIN_ROOT}`, which omp does not set.
- `scripts/atlas_faults.py` records hook crashes to
  `~/.atlas/hook-faults.jsonl`; the dashboard shows them as kind `hook_crash`.
- `log_dispatch` and `dispatch_tripwire` resolve the real agent type.
- All test modules import `scripts/_test_isolation.py`, so tests never write
  the real `~/.atlas`.

## [10.1.2] - 2026-10-06

### Fixed
- Updating atlas left users on the old dashboard. `ensure_daemon` reused any
  daemon already bound to the port when its database matched, so a daemon
  started from an older plugin version (for example `.../atlas/9.7.0/scripts/`)
  kept serving its own UI after the update. `/api/health` now reports the
  plugin `version`, and `ensure_daemon` compares it with its own: a daemon that
  reports no version or an older one is stopped and replaced, while a daemon at
  the same or a newer version is kept. The comparison is by version, not by
  script path, because Claude Code, omp and dev checkouts install the plugin at
  different paths and a path check would have each SessionStart kill the other
  harness's healthy daemon; keeping a newer daemon stops harnesses on different
  versions from fighting over the port.
  To pick this up, update the plugin and restart the session: SessionStart
  already runs `atlas_dashboard.py ensure` (`ensure_dashboard` in
  `hooks/session_boot.py`), which replaces the old daemon. Only with
  `ATLAS_DASHBOARD=off`, where that hook step is skipped, run
  `python3 <plugin>/scripts/atlas_dashboard.py stop` yourself.
- `marketplace.json` listed atlas at 10.0.1 while `plugin.json` was 10.1.1;
  both now say 10.1.2. 10.1.1 has no changelog entry of its own.
- `stop_daemon` now stops only the listening process and waits for the old
  daemon to exit; it no longer signals browser or other client processes.
- Workboard: fixed a phantom page-level scrollbar and large empty space below
  content on every page; visually-hidden (.sr-only) labels escaped the scroll
  container and stretched the document height.

## [10.0.1] - 2026-10-06

### Breaking
- Dashboard request guard on every route and method (`Handler._guard` in
  `atlas_dashboard.py`, evaluated in this order). `Host` must be exactly
  `127.0.0.1:<port>` or `localhost:<port>` (else 403 `bad_host`, including
  `/api/health` and static files). Every POST/PUT must send `Content-Type:
  application/json` (else 415 `unsupported_media_type`). A present `Origin` must
  be that same loopback origin (else 403 `bad_origin`; `null` and foreign origins
  are rejected). Every mutation, `GET /api/v2/stream` and the sensitive GETs
  (`/api/v2/irc`, `/api/v2/colony/capture`, `/api/v2/colony/agent`,
  `.../transcript`) must send the per-daemon `X-Atlas-Token` (else 401
  `bad_token`). The token is `secrets.token_urlsafe(32)`, regenerated on every
  daemon start, and is delivered only inside `GET /` as
  `<meta name="atlas-token">`. `?token=` is accepted on `/api/v2/stream` only
  (`EventSource` cannot set headers) and ignored everywhere else. `/api/health`
  and `/health` stay token-exempt (still Host-checked) so hooks and `ensure`
  probes keep working. **Action for external callers** (scripts, curl, other
  tools that POSTed to the dashboard): fetch `GET /` first, read the token from
  the meta tag, then send `X-Atlas-Token` plus JSON `Content-Type` on every
  mutation; a POST without them now fails. Bodies are capped at 4 MiB (413) and
  must be a JSON object (400 `invalid_json`).
- `Access-Control-Allow-Origin` is no longer sent on any response and `OPTIONS`
  answers 204 with `Allow` only, so cross-origin pages can no longer call the
  dashboard. The UI is same-origin.

### Added
- Atlas Workboard v2. The inline `UI_HTML` page is replaced by static assets
  served from `scripts/dashboard_ui/` at `/` and `/ui/*` (traversal-safe, MIME
  allowlist, `Cache-Control: no-store`): nine pages (Overview, Activity, Health,
  Colony, Work, IRC, Self-improvement, Projects, Settings) on one design system
  (`tokens.css`, dark-first with light theme and compact/comfortable density,
  keyboard chords, command palette, status never by colour alone). No build step,
  no npm, no CDN; stdlib-only server.
- `GET /api/v2/stream` (SSE): every 5 s the server re-reads `colony`, `todos`,
  `irc`, `health` and emits a topic only when its content hash changed, plus a
  `tick`, a 15 s comment heartbeat and `retry: 3000`. The client falls back to
  polling `/api/v2/*` every 8 s when the stream drops and says so in the topbar.
- 21 `/api/v2` routes in two new modules mounted before the legacy routes:
  `atlas_dash_colony.py` (colony and rig/agent snapshots, pane capture, send,
  kill, attach/spawn-help, IRC read and post, todo list and mutations through
  `atlas_todo.py` under its lock) and `atlas_dash_insights.py` (projects,
  overview, health, activity, improve, finding status and remeasure, prefs in
  `~/.atlas/dashboard-prefs.json`). The legacy `/api/*` routes are unchanged.
- Send semantics for `POST /api/v2/colony/send`. The pane's foreground process
  is probed first: an interactive `claude`/`omp` pane is typed into (`send-keys -l`
  then Enter, with a From/To envelope) and refuses with 409 `typing_guard` while a
  prompt is on screen unless `force:true`; a shell, python, node or any other
  non-harness pane is refused with 409 `pane_not_steerable` (typed text would run
  as a command) and `force:true` does not override it; a headless `-p` mux worker
  never reads its terminal, so the message is queued as a board note
  (`delivered:"queued"`). A probe failure refuses rather than types. Every send
  is also recorded as an IRC message.
- Health keeps real failures and policy enforcement apart. `gate_deny` and
  `gate_block` events are returned in a separate enforcement stream (counts, top
  rules, per-project totals, noted as "working as designed; not a failure") and
  no longer count towards silent failures or turn the gate subsystem to
  warn/fail.
- Worker inbox delivery. A headless mux worker (`ATLAS_WORKER_NAME` and
  `ATLAS_PROJECT_ROOT` exported by `atlas_mux.py run-worker`) drains unread board
  notes addressed to it in the PostToolUse branch of `dispatch_tripwire.py`
  (`hooks/worker_inbox.py`, fail-open) using a per-worker cursor file under
  `.atlas/.run/`, and receives them as `additionalContext`. omp gets the same
  delivery through the hook bridge (`dispatch_tripwire.py` is bridged; PostToolUse
  maps to omp `tool_result`); there is no worker-inbox code in `omp/`. Colony and
  IRC messages carry
  `status: queued|read|delivered|refused`: `queued`/`read` derive from that
  cursor (`-p` workers); `delivered` is a message typed into an interactive
  `claude`/`omp` pane (`delivered:true`; nobody drains a cursor for it, so it
  used to read `queued` forever) and `refused` is a shell/non-steerable pane
  (`pane_not_steerable`; used to read `queued`). Both are recorded on the note
  (optional `delivery` field of `atlas_todo.note`) and surface in `/api/v2/irc`,
  the agent drawer notes and the IRC and Colony pages. A refusal is HTTP 409 on
  `POST /api/v2/colony/send` but HTTP 200 with `ok:false, error:"pane_not_steerable"`
  on `POST /api/v2/irc`.
- Settings page connector credential form and Agents editor. Per-connector
  password inputs save through `POST /api/connectors/env` with the token carried
  by `api.post`; saved values are never echoed (the form shows set/missing
  only), an unsaved-draft guard protects edits, and the connector test button
  stays. The Agents editor picks a registered project and an agent and saves or
  resets the per-project override through `POST /api/agents`.
- Settings page shows the data the backend already had. Ecosystem is a tabbed,
  searchable inventory (plugins, MCP servers, Atlas skills/agents/output styles,
  hook wirings with a missing-script flag, user skills/agents/hook events, active
  output style; 100 rows then "Show more"). Connectors carry per-server usage from
  `tool_calls` (calls and errors in 30 days, error rate, last used; calls a hook
  denied are excluded when `denied` exists) and one health word (`ok`, `idle`,
  `degraded` at >=10 calls and >=25% errors, `unconfigured`, `disabled`) computed by
  `atlas_control.connector_usage`/`connector_health`. The Health page's connectors
  row now uses the same rows instead of the stale `connector_auth_warned.json`.
  The Agents roster adds frontmatter model/effort, the omp model chain and tier from
  `omp/agents/*.md`, and 7-day/total dispatches and last use from `dispatches`
  (`dispatches.model` is NULL in every row, so the model shown is the definition's).
  Behavior gains the omp extension's real env flags (`ATLAS_HOOK_BRIDGE`,
  `ATLAS_BRIDGE_HOOK_TIMEOUT_S`, `ATLAS_WORKER_MAX_TOKENS`, `ATLAS_ADVISOR_GATE`) and
  a read-only table of `~/.omp/agent/config.yml` `modelRoles` for atlas-worker,
  atlas-verifier, atlas-mechanic, default and smol with whether each resolves.
- Work status chips (open, in progress, blocked, done) with done hidden by default;
  Colony header shows an `Unknown / stale` count so the badges add up to the agents
  listed (`counts.unknown` is new in `GET /api/v2/colony`).

### Changed
- The omp model-override guard (`before_subagent_spawn`) now restores the pinned
  tier instead of letting an atlas agent run on the parent's model. An omitted
  `model`, or a model list that is only the inherited parent model (what omp
  hands over when the pinned generated agents are not discovered, e.g. a
  marketplace install), is rewritten by returning
  `{ model: modelPatternsFor(agent), note }` (`@atlas-worker`, `@smol` for the
  worker tiers; `@atlas-verifier`, `@default`, `@smol` for verifier-tier agents;
  `@atlas-mechanic`, `@smol` for `runner`). omp applies the return value
  (`BeforeSubagentSpawnEventResult.model`, last defined value wins) and expands the
  aliases itself; when none resolves the spawn is left unchanged, so the
  inherited model remains the fallback instead of "No model selected". A list
  that already carries the tier (pinned alias, Claude-format pin, or a selector
  explained by a pinned `modelRole`) is left untouched, and a genuine override is
  still denied, never rewritten. `ATLAS_TRIPWIRE_HARD=off` disables both.
- Docs match Atlas Workboard v2. `skills/atlas-orchestrate/references/dashboard-api.md`
  is rewritten from the code: the request guard, the static `/ui/*` routes, every
  legacy v1 route, all 21 v2 routes (11 colony/IRC/todos, 9 insights/prefs,
  `/api/v2/stream`), the SSE events with the 8 s polling fallback, the nine pages,
  the `~/.atlas/dashboard-prefs.json` schema, keyboard shortcuts, design tokens
  and the component list. `README.md` dashboard sections and
  `references/connector-config-flow.md` no longer describe the inline page or
  fixed-interval polling as current and state that credential POSTs need the
  token and JSON `Content-Type`. New `docs/architecture/atlas-workboard.md` covers the
  information architecture, the OpenRig-derived concepts (colony, rigs, agent
  states, attention feed, typing guard, stuck diagnosis, onboarding) and an
  OpenRig-to-atlas mapping table.
- Prompt arming stays on the regex for stack traces, strong engineering verbs,
  and a common verb plus a file, path, or declaration. The remaining band can
  call a local System One model (`hooks/prompt_decision.py`, default
  `http://127.0.0.1:11434`, model `nimble`, 4s timeout). A confident
  conversation label vetoes a generic-noun arm such as "add a bow to the
  table". A code_change or investigation label arms a regex miss only at
  confidence >= 0.9 and only when the prompt names an engineering object.
  A bare question is not promoted.
  Timeout, low confidence, a bare defect label, and `ATLAS_DECISION=off` keep
  the regex answer. Completion-gate predicates, the tripwire, recall, bash
  advice, and fallow stay code.
- `typesafe_client.available()` is true without `TYPESAFE_API_KEY` when
  `ATLAS_TYPESAFE_URL` is an explicit loopback URL. Those requests omit
  `Authorization`. The hosted default still requires the key. Set
  `ATLAS_TYPESAFE_MODEL` to the local tag (for example `nimble`).
- Turn-scoring questions are one observable each. `literal_ask_delivered`,
  `done_claim_unverified`, and `buried_decision` are folded in code back to
  the same stored ids the doctor mines. A repeated state glossary is no
  longer pasted onto every question.
- Self-improvement page (`GET /api/v2/improve`, `improve.js`). Propose counts
  doctor findings awaiting a fix (open plus accepted-but-unapplied); Apply counts
  landed fixes. `wontfix` persists as its own finding status (no longer folded
  into dismissed) and the doctor's re-mine never overwrites it. `improve` joins
  `SSE_TOPICS` and the client stream event list, so the page refreshes on change.
  Per-rule rows show baseline to now with a direction-aware trend, and a
  Remeasured-improvements card shows improved / no change / regressed / pending.
  Score trends are one chart per judgment on its own scale (no shared axis across
  rates and `reply_chars`). Severities `critical`, `major`, `blocker`, `high` map to
  `fail`. The last nudge is read from `hookstate` (`last_run.nudge`). Lessons
  follow the project filter.
- `POST /api/v2/improve/remeasure` persists an `improvements` row when the finding
  had none (baseline from the miner's `metric_value`), so a first remeasure gets a
  verdict instead of only returning a number.

### Fixed
- Dashboard Projects card and Overview "blocked todos" now count todos the way the
  Work board does. `_todo_counts()` in `atlas_dash_insights.py` re-parsed
  `todos.json` and counted archived items, so a project could show "todos done 206"
  while its board showed 123; it now reuses `todos_state()` from
  `atlas_dash_colony.py` (archived skipped, in-progress counted as open, the
  `blocked` flag honoured). Regression tests in `test_atlas_dash_insights.py`.
- Dashboard Work page on "All projects" no longer silently narrows to one project.
  It shows the merged board from `GET /api/v2/todos?project=all`, grouped by status
  (the status chips still filter), each task labelled with its project. Status,
  claim, edit, assign and remove write to the task's own project; add, reorder and
  phase moves need one concrete project, so the merged view does not offer them
  (`dashboard_ui/js/pages/work.js`).
- Dashboard Self-improvement "Verification ledger (N)" rendered only the latest 40
  of N verdicts with no way to see the rest. It now has a "Show all N" / "Latest
  40 only" toggle, like the by-rule card (`dashboard_ui/js/pages/improve.js`).
- `GET /api/health` (and `/health`) reported `url` with the default port 7421
  whatever `--port` the daemon was started with; it now reports the port the
  server is actually bound to (`Handler._served_port()`). Regression test in
  `test_atlas_dashboard.py`.
- The read-only Bash classifier now fails closed, so a mutation hidden inside an
  exploration command is counted toward the inline-op threshold instead of passing
  as a free read (`_is_read_only_bash` / `_exploration_segments` in
  `hooks/dispatch_tripwire.py`, twinned in `omp/contracts.ts`
  `explorationSegments`). Newly not read-only: git `--output`, `-O`/
  `--open-files-in-pager`, `--ext-diff`, `--textconv`; command and process
  substitution (`$(..)`, backticks, `<(..)`, `>(..)`) anywhere in the command; the
  background `&` separator (now splits like `;`, so `git status & rm z` counts);
  `find -fprint/-fprint0/-fprintf/-fls/-ok/-okdir`; `rg --pre`; `tree -o`; `awk`
  programs that call `system()`, `getline`, `close()`, pipe, redirect or load a
  `-f` file; and `sed` with `-i` or a `w`/`W`/`e` command. Plain output redirects,
  `| tee`, and `>`/`>>` to anything but `/dev/null` were already counted and now have
  regression coverage. Tool-scoped, so `grep -o`, `ls -o`, `find -O3`,
  `sed -n '1,5p'`, and inert `awk '{print $1}'` stay read-only and keep the native-tool
  nudge contract in `contracts/native-tools.json` unchanged.
- Improve verification-ledger rows rendered as `ledger:None` duplicates with no
  title, no time and an implicit `open` status, and offered finding actions that
  cannot apply to append-only verdicts. Rows now get a unique stable id (entry id,
  else a hash of file and position), a title that falls back to the claim, a time
  from `verifiedAt`/`verified_at` (undated rows are labelled, never shown with the
  file mtime), an explicit status, and no action buttons. Doctor findings carry
  the real project (resolved from the evidence's project name) instead of `''`.
- `GET /api/v2/todos` without a project or with `all` returned 400
  `unknown_project`; it now returns every known board merged (`project:"all"`,
  `projects`, items tagged with `project`). An explicit unknown project is still 400.
- The Agents editor defaulted to a fixture project (`/tmp/atlas-demo/repo`) and the
  Projects page listed fixtures. `GET /api/projects?editable=1` and
  `route_projects` now hide `/`, home, atlas demo/probe and tmp dirs, worktrees and
  agent-mode output folders (shared `atlas_control.is_fixture_project`); the editor
  also hides directories that no longer exist and opens on the most recently active
  real project.
- atlas-doctor `tool_error_rate_high` no longer counts atlas's own gate denials as
  tool errors (127/128 Grep and 52/54 Glob "errors" were the lean-ctx redirect).
  `denied=1` rows leave both the error numerator and the call population, so a
  gate cannot inflate a healthy tool or dilute a failing one; a tool that was only
  ever blocked is skipped. `atlas_db.tool_usage` gains additive `denied` and
  `real_errors` columns (`errors` is unchanged for other readers).
- `tool_calls.error_snippet` (new TEXT column, added to existing DBs by the
  idempotent `ALTER TABLE` in `atlas_db.init`; old rows stay NULL). Ingest keeps
  the whitespace-collapsed first 500 chars of a failed (or gate-denied) result,
  and the error-rate finding surfaces the top snippets in its detail and
  `evidence.top_errors`, so triage starts from the actual failure. The omp adapter
  now forwards 500 chars of result text (was 400).
- A Task dispatch denied by the omp extension (`DENY - ...`, surfaced as
  `Task execution failed: DENY - ...`) is classified `denied=1` at ingest instead
  of an error. `DENY_MARKERS` gained both prefixes; they must lead the text, so a
  real failure that merely mentions DENY is still an error.
- Gate-block friction snippets were unreadable bare letters (`conditions: m`,
  `conditions: c,d,e`). They were not truncated; the writer only ever stored the
  condition codes. `completion_gate._record_gate_block` now writes
  `conditions: c,d,e (CHANGELOG missing, ROADMAP missing, README missing)`; the
  `conditions: <letters>` lead is unchanged. The one test that pinned the old exact
  text (`test_n_blocks_without_header_and_quotes_required_form`) was updated for
  the new format. `dispatch_tripwire.py` was not touched.
- `atlas_doctor.py --enrich-facet` now stamps `enriched_at` when the JSON omits it
  (a caller-supplied value still wins). Before, enriched rows stayed in
  `--pending-facets` forever. The CLI help and `skills/atlas-doctor/SKILL.md` no
  longer claim there is no CLI for this step or tell the caller to pass
  `enriched_at` by hand.
- **atlas agents were not dispatchable from omp: two model-pin gates disagreed.**
  `agents/implementer.md` pins `model: sonnet` (read by `dispatch_tripwire.py`) while
  the omp-generated `omp/agents/implementer.md` pins `["@atlas-worker","@smol"]`
  (read by the `before_subagent_spawn` gate in `omp/index.ts`), so every value was
  denied by one of them: omitted (omp injects the parent model), `@atlas-worker`
  (tripwire), `sonnet` (omp gate). Both gates now accept the pin in either
  representation: `_model_override` also accepts the omp-generated `model:` list
  (`_omp_pinned_models`), and the omp gate also accepts the Claude-format pin
  (`frontmatterModelFor`). A selector equal to the parent's live model, with or
  without ONE `:<level>` suffix on either side, is inherited rather than an override
  (`isInheritedSelector` / `_inherited_selector`, twins; no provider or model is
  hardcoded). `omp/hook-bridge.ts` now forwards the parent model as `session_model`
  on the PreToolUse payload, only when the context has one, so the Python gate can
  tell injection from a real override. Genuine overrides (`opus`, another provider's
  model, another tier's role such as `@atlas-verifier` for a worker agent) are still
  denied. Tests: `ModelPinRepresentationTest` and the new `index.test.ts` /
  `hook-bridge.test.ts` cases.
- **Read-only investigation no longer counts toward, or gets blocked by, the
  inline-op threshold.** A plain `read` was denied with "6 inline ops since your last
  dispatch" after six greps. `Read`/`Grep`/`Glob`, exploration-only Bash (the existing
  `_is_exploration_shell` classifier: `ls`, `rg`, `cat`, `find`, ...), and chains of
  read-only git (`status`, `log`, `diff`, `show`, `blame`, `rev-parse`, `ls-files`,
  `ls-remote`, `describe`, `shortlog`, `grep`, `cat-file`) are now never logged by the
  PostToolUse tier and never denied by the PreToolUse tier. They are not logged with
  `is_inline_op=0` because that value is the dispatch marker and would reset the
  count. Edit, Write and mutating Bash (any other binary, any redirect to a file,
  `tee`, `git commit`, `git branch -D`) still count and are still denied; a
  dispatch still resets the count. The tests that seeded the threshold with `Read`
  or `Grep` (`test_trips_at_threshold`, `test_pre_deny_at_ninth_inline_op`,
  `test_ip_pre_deny_at_threshold`, both DB-error tests, the native-policy tests,
  and the real-tripwire-through-the-bridge scenario) now seed it with a mutating
  `touch`; `test_nudged_grep_is_allowed_but_not_counted` inverts the old
  "a nudged Grep counts" assertion. New: `ReadOnlyInvestigationTest`.

### Docs
- Corrected the colony-agent model-fallback prose (`omp/atlas-agents.ts`,
  `omp/index.ts` spawn-pin comment, `omp/README.md`). In omp 18.6.1 an unresolved
  custom role alias stays a literal token, `@smol` still expands, and if nothing
  resolves `createAgentSession` falls back to the parent's active model; the old
  claim that the subagent fails with "No model selected" with no parent fallback
  was wrong for the spawn path. The fallback aliases stay so the cheap tier is
  chosen rather than the parent. The index.ts comment also now notes that a later
  extension's `before_subagent_spawn` `model` can override the pin (omp: last
  defined model wins). The 9.x entry that recorded the earlier claim is history
  and is unchanged.

## [9.6.0] - 2026-10-06

### Added
- `atlas:runner` (13th agent): mechanical tier for ONE task given as at most 7
  exact STEPS on at most 5 files. Claude `haiku`/`low`; omp roles
  `[@atlas-mechanic, @smol]`, thinking off. Contract in
  `contracts/worker-protocol.json`.
- `atlas_doctor.py` check `omp-model-roles` (warn): flags a missing
  `modelRoles.atlas-mechanic` / `atlas-worker` in `~/.omp/agent/config.yml`;
  without them `atlas:runner` and colony workers fall back to the configured
  `@smol` model (named in the warning), which may not be cheap.
- Deterministic worker report: every atlas dispatch must carry `REPORT:`
  (STATUS, STEPS, FILES_CHANGED, EVIDENCE, DELIVERABLE, NEXT). Enforced by
  `dispatch_tripwire.py` (dispatch side), `hooks/worker_report_gate.py`
  (SubagentStop, blocks once per agent) and `omp/worker-report.ts` (injects a
  strict outputSchema). Every agent body carries the report container.
- `completion_gate` conditions (n) status header, (o) phased todo coverage
  (implement + verify) when code shipped, (p) colony channel when >=2 workers;
  switches `ATLAS_GATE_HEADER`, `ATLAS_GATE_PHASES`, `ATLAS_GATE_COLONY`,
  `ATLAS_GATE_REPORT`. `atlas_todo.py` gains a `phase` field and `scaffold`.
- Footprint arming: 3 distinct code files (`ATLAS_FOOTPRINT_FILES`) arm the
  dispatch tripwire without a keyword.
- `omp/agent-guard.ts` enforces each agent's `disallowedTools` on omp (bash
  writes are NOT covered).
- Doctor scores `header_present`/`banned_punct` for omp sessions
  (`ATLAS_HARNESS=omp`).

### Changed
- `cipp_status` and `ninjaone_status` report without credentials (cipp 0.2.4,
  ninjaone 1.8.2); blumira tool-count floor 31.
- Docs corrected against source: hook counts 17 programs / 21 bindings, 13
  agents, parity matrix, connector and gateway pages.

### Fixed
- Advisor notes no longer re-import onto the board after an omp restart or
  resume. `atlas_todo.py add --unique` is idempotent per (session, exact
  content) across all statuses, so a closed advisor item stays closed; the
  advisor gate's default `addBoardItem` passes `--unique`.
- The omp recall gate (`omp/mandates.ts`) no longer re-arms when a session is
  resumed under the same session id. The recall writes the same per-session
  marker as `hooks/recall_gate.py` (`atlas-recall-gate/recall-<sanitized id>`,
  `O_CREAT|O_EXCL`), and a later `session_start`/`session_switch` with that id
  reads it before denying. A different id still has to recall; with no session
  id, or on any filesystem error, the gate behaves as before.
- The omp model-override guard (`before_subagent_spawn`) no longer denies every
  atlas agent dispatch on a marketplace install. There the pinned generated
  agents are not discovered, so omp resolves the child to the parent's live
  model and the handler saw that inherited selector as an override. A selector
  equal to `ctx.model` (`provider/id`, optionally one `:<thinking-level>`
  suffix, case-insensitive) is now treated as no override; any other concrete
  selector still denies, and a missing `ctx.model` behaves as before.
- The omp extension now re-runs `scripts/omp_runstate.py begin` on every
  main-session turn (`onTurnStart` in `omp/run-state.ts`, wired through
  `before_agent_start` in `omp/index.ts`; subagents are skipped, no
  `snapshot`). A Stop finalizes the run and omp does not fire `session_start`
  again for a continued or resumed session, so that session had no open run
  and the DB gates keyed on `current_run_id` (`dispatch_tripwire`) stopped
  firing. `begin` is create-if-absent, so it only opens a run when none is
  open. Run-state calls share one promise tail, so they run in call order.

## [9.5.1] - 2026-10-05

### Added
- omp extension: every delivered IRC message (`write agent://<name>`, from the
  lead or any subagent; failed sends are not logged) is now also appended to
  the project board as a note (`<root>/.atlas/.run/board/<sender>.jsonl`,
  sender `lead` for the main thread or the item name for a subagent,
  addressed to the target with `Main`/`parent` recorded as `lead`, text cut
  to 500 chars plus ` [+N chars]`), so colony conversation is stored in the
  project's `.atlas` and readable with `atlas_todo.py notes --to <name>`,
  not only in the omp session transcript. Mirrored on `tool_result`. Fails open.

### Fixed
- URI-scheme writes are no longer treated as target-code edits. The harness
  exposes IRC messages (`agent://<Name>`) and `xd://` device calls as a
  `Write` whose path is a URI, so an orchestrating session had every IRC
  message denied (`never edit target code inline. Route this Write of
  agent://ParityHarness to atlas:implementer`). One shared
  `atlas_db.is_uri_path` (`^[A-Za-z][A-Za-z0-9+.-]*://`; Windows `C:\` paths
  never match) now feeds three places: the tripwire's `_is_orchestration_path`
  (no inline-edit deny or post-edit nag), the unsanctioned inline-op counter
  (URI writes no longer climb toward `DENY_THRESHOLD`), and
  `run_changed_paths` / `_nondocs_changed` (a URI is never shipped code, so it
  cannot force evidence, verifier, or docs requirements at Stop). Real source
  writes are still denied.
  The PostToolUse hooks share the guard: `docs_drift_watch.py` returns before
  touching git or its state file (an IRC message no longer advances the drift
  streak), and `format_after_edit.py` ignores URI paths so no formatter is run
  on them. Both stay fail-open if `atlas_db` cannot be imported (the watcher
  no-ops, the formatter treats the path as a file).
- omp extension: `ensureClaudePluginRoot` no longer trusts a non-empty
  `CLAUDE_PLUGIN_ROOT` blindly. A long-lived omp process that predates a plugin
  upgrade keeps the old versioned cache path, which left every worker's
  `atlas_todo.py` board CLI unresolved (observed: 8.6.0 path after the 9.0.0
  upgrade). The value is now kept only while `<root>/scripts/atlas_todo.py`
  exists; otherwise it is replaced with the extension's own plugin root.

## [9.0.0] - 2026-10-05

### Changed
- **All 47 SKILL.md descriptions rewritten for Anthropic's agent-skills best
  practices** (third person, a "Use when ..." clause, <=400 chars each). Before:
  29 skills were over 400 chars (2 over the 1024 hard limit: atlas-autopilot
  1038, atlas-pov 1518); 21 had no when-to-use clause; 3 were first/second
  person (atlas-debug, atlas-pulse, atlas-refactor). Port history and
  mechanism lists were removed from the descriptions; nothing was moved into
  the bodies. For the two oversized skills (atlas-pov, atlas-autopilot) the
  key terms were checked and already exist in the skill files, and an
  independent verifier compared 12 old descriptions with the new files and
  found no safety rule or constraint lost. Total preloaded
  description+when_to_use chars across all 47 skills, measured with a YAML
  parser against HEAD: 29074 -> 17454 (about -40%), saved on every session
  start.
- 46 reference files over 100 lines gained a `## Contents` table of contents;
  42 reference files that existed in skill directories but were never named in
  their SKILL.md are now linked with a read-when cue (atlas-audit,
  atlas-babysit-pr, atlas-loop [12 loop files], atlas-orchestrate,
  atlas-setup). No reference file requires another reference file through a
  markdown link (Anthropic: keep references one level from SKILL.md; the
  conformance test checks `](x.md)` links). The pass first replaced some
  `${CLAUDE_PLUGIN_ROOT}` paths with "linked from SKILL.md" prose; all of
  them were put back. Measured across the 251 markdown files under
  `skills/`: 141 `${CLAUDE_PLUGIN_ROOT}`/`${CLAUDE_SKILL_DIR}` directives in
  8.7.1 and 141 now, none differing per file. Every directive keeps a
  literal, directly readable path: a subagent reading a dispatch template has
  no SKILL.md to look a path up in
  (`atlas-optimize/references/verifier-brief.md`,
  `atlas-plan/references/handoff.md`), and prose for the orchestrator only
  cost it an extra lookup. The independent verifier had shown SKILL.md never
  told a dispatcher to paste a path.
- All 12 agent descriptions (`agents/*.md`) reworded third person with a
  "Use when ..." clause (9 previously lacked one; docs-curator shrank 579 ->
  408 chars). `model`/`effort`/`color`/`disallowedTools` untouched.
  `omp/agents/*` regenerated by `omp/gen-agents.ts`; the diff is description
  lines only.
- `scripts/atlas_mux.py` `FORWARDED_ENV` grew from 2 vars (`ATLAS_DB`,
  `ATLAS_GATE`) to 18, adding `ATLAS_MANDATES`, `ATLAS_HOOK_BRIDGE`,
  `ATLAS_STOP_BRIDGE`, `ATLAS_INGEST`, `ATLAS_LEAN_SHELL`,
  `ATLAS_ADVISOR_GATE`, `ATLAS_STYLE`, `ATLAS_TRIPWIRE`,
  `ATLAS_TRIPWIRE_HARD`, `ATLAS_WORKER_MAX_TOKENS`, `ATLAS_CONNECTOR_WATCH`,
  `ATLAS_CHRONICLE`, `ATLAS_MEMORY_CAPTURE`, `PI_CODING_AGENT_DIR`,
  `PI_PROFILE`, `OMP_PROFILE`. Root cause (probed on a private tmux socket): a
  tmux pane inherits the tmux SERVER environment, not the spawning client's,
  so a lead's `ATLAS_MANDATES=off` was lost and re-armed the recall gate in
  every worker. The only semantic change in `atlas_mux.py` and
  `tool_routing.py` is `FORWARDED_ENV` and `plugin_enabled` /
  `_omp_plugin_state` (an AST comparison against HEAD confirms it); the rest
  of those diffs is `ruff format` reflow from the format-after-edit hook,
  which has no repo config and defaults to 88 columns.
- **fallow gate: omp entry points and a whole-repo baseline.** The
  fallow commit/push gate (`hooks/fallow_gate.py`) audits against the merge-base
  with `origin/main`, and it returned `fail` for this release. Two causes:
  (1) `.fallowrc.json` now declares `plugins/atlas/omp/index.ts` and
  `omp/*.test.ts` as entry points, because omp loads the extension from
  `package.json`'s `omp.extensions` key, which fallow does not read, so it
  reported the whole `omp/` tree as unused (dead-code findings 103 -> 14);
  (2) the 14 unpushed 8.7.x commits carry real findings (8 unused exports,
  30 complexity findings led by `hook-bridge.ts` `loadBridgedHooksFor` at
  cyclomatic 32 and `stop-bridge.ts` `discard` at 17, 3 duplicate groups).
  To get the gate to pass, `fallow-baselines/{dead-code,health,dupes}.json`
  were saved over the WHOLE repo and wired through the `audit` key, so the
  gate now fails only on findings newer than the baseline. The baseline is
  not limited to the 8.7.x omp code. Measured from the saved files: the
  dead-code baseline has 165 entries (141 in `mcp_servers/*`, 21 in
  `plugins/atlas`, 2 in `mcp_node/*`, 1 in `skills/webapp-testing`) and the
  health baseline covers 145 files (113 in `mcp_servers/*`, 21 in
  `plugins/atlas`, 10 in `mcp_node/*`, plus `test-mcp-tools.mjs`). Everything
  in them is exempt from the gate until it is paid down. That is debt
  recorded, not fixed: it is tracked in `docs/ROADMAP.md`. Measured: 9.0.0
  alone against `HEAD` is `pass` with 0 introduced; the gate's default audit
  is `warn` (exit 0), and the one remaining duplicate group is in
  `hook-bridge.ts`, which this release does not touch. `.gitignore`
  allowlists `fallow-baselines/`.

### Fixed
- **omp plugin-enablement detection.** `scripts/tool_routing.py`
  (`plugin_enabled`, `_omp_plugin_state`): under `ATLAS_HARNESS=omp`,
  `~/.omp/plugins/omp-plugins.lock.json` now decides whether a plugin is
  enabled, so boot no longer prints a false "Setup gap: ... absent" for a
  plugin installed only in omp. Claude Code never reads that file.
- **omp `outputStyle` override noise.** `hooks/session_boot.py`: under
  `ATLAS_HARNESS=omp` the "STYLE OVERRIDE: settings.json outputStyle" line is
  no longer injected from `~/.claude/settings.json` (omp renders its own style
  via `omp/style.ts`).
- **omp `TodoWrite` gating text was broken.** `omp/style.ts`'s new
  `adaptTodoGatingForOmp` rewrites the Claude-only TodoWrite-gating paragraph
  for omp; it previously rendered as the nonsense instruction
  `xd:// device catalog("select:todo")`. The Claude source style file and its
  pinned contract test are unchanged.

### Fixed (continued)
- `skills/atlas-orchestrate/references/hooks-automation.md` told readers to
  run `${CLAUDE_SKILL_DIR}/scripts/install_hooks.py`, a path that does not
  exist (the script is `scripts/install_hooks.py` at the plugin root). It was
  already broken in 8.7.1; the commands now use `${CLAUDE_PLUGIN_ROOT}`.
- `atlas-dogfood`'s `description` was invalid YAML in 8.7.1 (an unquoted `: `
  inside the value made a strict parser reject the frontmatter). The rewrite
  quotes it.

### Added
- `scripts/test_skill_agent_conformance.py` gained `TestAnthropicSkillChecklist`,
  `TestAnthropicAgentChecklist`, `TestChecklistDetectors` (name validity,
  description limits/concision/when-clause/third-person/no-XML, 1536-char
  listing cap, body under 500 lines, no backslash paths, TOC on >100-line
  references, no orphan resources, references one level deep, agent
  descriptions). 35 tests pass in that module (36 with
  `test_lint_skill_names`). The orphan-resource test first exempted every file
  under a directory that SKILL.md merely mentioned (`references/`), so it
  passed with an orphan; an independent verifier caught that, and it now
  requires each file to be named. Checked by removing one reference name from a
  copy of `atlas-audit/SKILL.md`: the test fails and names the file.

### Verified
- `bun test` (from `plugins/atlas/omp`): 245 pass, 0 fail.
- `python3 -m pytest hooks scripts` (from `plugins/atlas`), run after the
  verifier-driven fixes above: 1887 passed, 3 skipped.
- `scripts/lint_skill_names.py` and `scripts/lint_docs_names.py` clean; both
  manifests parse as JSON.
- Independent `atlas:verifier` pass (findings id `atlas-9.0.0-verify`): ten
  claims checked; it confirmed the description rules, the AST-level scope of
  the script changes, the agent regeneration, and that `hooks.json`,
  `contracts/`, `output-styles/`, `.mcp.json` and `mcp/` are unchanged from
  8.7.1. Its `needs-evidence` verdict named the four problems fixed above
  (toothless orphan test, flattened dispatch templates, dangling
  `install_hooks.py` path, imprecise counts).

### Breaking / Migration
- No skill was renamed (the `atlas-` prefix is unchanged) and no frontmatter
  key was removed; only `description` text and reference-file internal
  structure changed. Anything that parsed skill descriptions for port
  history or mechanism detail must read the SKILL.md body instead.
- Four duplicate reference-file pairs were found but deliberately not merged
  this release (`workflow-template.md` x2 identical; `graphify-wiring.md` x2
  identical; `self-telemetry.md` x2 differ by 3 lines; `docs-ssot.md` x2
  differ by 61 lines); tracked as a follow-up in `docs/ROADMAP.md`.
- **omp install note:** the omp-side fixes above (`FORWARDED_ENV` widening,
  plugin-enabled detection, `outputStyle`/`TodoWrite` fixes) were verified by
  `bun test` (245 pass, 0 fail) and pytest, NOT in a live omp session. The
  user's omp still has atlas 8.6.0 installed from cache; 9.0.0 reaches omp
  only after `omp plugin upgrade` / reinstall from the marketplace after this
  release is pushed.
- **Known limitation, omp agent model tiers (not fixed here):** on a marketplace
  install, omp loads `agents/*.md` as Claude-dialect agents, so the `model:`
  tier in each file is dropped and the atlas agents run on the session's
  default model. The tuned copies under `omp/agents/` (generated from
  `agents/*.md`) are only scanned when the `omp/` directory itself is loaded
  as an extension, e.g. `omp --extension <abs>/plugins/atlas/omp`. Cause, from
  omp 18.6.1's `discoverAgents` (`src/task/discovery.ts`): it reads only
  `<plugin root>/agents`, and a root with `.claude-plugin/plugin.json` and no
  `.omp-plugin/plugin.json` counts as Claude-dialect. Fixing it on the atlas
  side would mean moving files Claude Code also reads, so it is left alone and
  tracked in `docs/architecture/atlas-harness-parity.md`.
- The new conformance tests parse frontmatter with the standard library only
  (hooks and scripts are stdlib-only, so PyYAML is not a dependency). The
  parser accepts the shapes atlas ships and raises on anything else (block
  scalars, folded continuation lines), so a new shape fails the suite instead
  of passing a rule by accident.

## [8.7.1] - 2026-10-03

### Fixed
- **The model-override deny blocked every colony dispatch in omp.** omp hands
  `before_subagent_spawn` the EXPANDED model patterns, and the hook compared them with
  the unexpanded pinned list. It now allows a spawn when each pattern is a pinned alias
  or a selector explained by a pinned `modelRole`. Measured on a fixed three-module
  task: 3-4 false denies per run, 0 after; without the fix the lead dropped `agent` and
  the work ran on the generic agent instead of the atlas role.
- **A `write` to an `xd://` tool device was counted as an inline edit of target code**
  (including the claude-mem recall atlas's own gate requires): 1-5 false denies per run,
  0 after. The hook bridge and `run-state.ts` now classify the call by destination, so an
  `xd://mcp__<server>_<tool>` write is that MCP tool, never a `Write`.
- **The code-nav TOOLS deny asked omp for a `ToolSearch` it does not have** (2-3 denied
  dispatches per run, 0 after). With `ATLAS_TOOLKIT_LOAD=omp`, set only by the omp bridge,
  the deny gives a paste-ready one-line `TOOLS:` block instead. Unset, the Claude text is
  byte-identical to 8.7.0.
- **The dispatch tripwire discarded the batch `context` omp gives each child**, so a spec
  whose goal lived in the shared context was denied. The bridge now folds it into the
  checked prompt (2-3 denied dispatches per run, 0 after).
- **Tool state files counted as lead-written code in the delegation gate (condition m).**
  `.serena/`, `.lean-ctx/`, `.context-mode/`, `.fallow/`, `.supermemory/`,
  `.taskmaster/`, `.scratch/` and `.agents/` are listed under `ompToolStateDirs` in
  `contracts/native-tools.json` (omp only; Claude's list is unchanged). A new
  `omp_runstate.py rebaseline` absorbs them into the dirty snapshot, and `stop-bridge.ts`
  awaits it (3 s budget) before the gate runs. No condition (m) fired in any later run.
- **The system prompt was re-rendered mid-session, rewriting the provider cache.** One
  turn re-wrote 54,956 cached tokens (about $0.46). The output style, the new lead
  addendum and the recall line are now rendered once per session and frozen until
  `session_start` or a session switch; a failed render is not frozen.
- `test_atlas_mux.py` cleanup raced a detached fake-tmux worker (2 of 12 failures alone,
  1 of 3 under load; 0 of 30 and 0 of 4 after retrying `rmtree`).
- **A tmux colony worker was told to delegate.** `atlas_mux` workers are standalone
  `omp -p` processes, which omp reports as main sessions, so the in-extension delegation
  check told a leaf implementer that had made 10 edits to dispatch a subagent (an extra
  stop-continuation turn per worker, seen in all three workers of a live run). The check
  now skips a session whose env carries `ATLAS_WORKER_NAME`, which `atlas_mux` already
  pinned and nothing read. A lead (no marker) still blocks; both cases are tested.
- **A tmux colony worker could not edit the code it was spawned to write.**
  `prompt_optimizer.py` arms a session as an orchestrator from its first prompt alone, and
  a worker's task prompt ("implement `money.py`, add tests") reads as engineering work, so
  `dispatch_tripwire.py` then denied every edit with "atlas orchestrators never edit target
  code inline". In the baseline tree a worker gave up with `money.py` still a stub, and the
  run scored 10 of 26 on the hidden grader. The omp hook bridge now hands every bridged hook
  the existing `ATLAS_ENGINE_ARM=off` kill switch when `ATLAS_WORKER_NAME` is set
  (`hookEnv` in `omp/hook-bridge.ts`); a lead is armed exactly as before. No Python hook
  changed. Checked with the real `prompt_optimizer.py` on the benchmark worker prompt: lead
  armed (`orchestrating=1`, nudge emitted), worker not armed (no run row, no nudge).
- **A tmux colony worker lost the lead's `ATLAS_DB` and `ATLAS_GATE`.** A tmux pane
  inherits the tmux server's environment, not the spawning client's, so a lead that pointed
  `ATLAS_DB` at a project database had its workers write to the default one, and a gate the
  lead switched off came back on. `atlas_mux spawn` now forwards exactly those two variables
  by name (`FORWARDED_ENV`; an allowlist, never a copy of the environment). A value with
  spaces, quotes, `$` and `;` round-trips byte for byte through a real tmux pane.

### Added
- **`omp/lead-addendum.md`**, a short omp-only block after the output style naming the
  five dispatch-spec labels (`GOAL:`, `OWNS:`, `READS:`, `DONE:`, `AVOID:`) the tripwire
  checks, so the lead writes a conforming spec first time. Claude's output style is not
  touched.
- `contracts/mcp-servers.json` (connector watch and underscored-server lists) and
  `omp_transcript.TOOL_MAP` derived from `contracts/tool-names.json`, each with parity
  tests against the TypeScript side.
- **`atlas_mux` can pin omp workers to one atlas tree** (`--omp-extension`, or
  `ATLAS_MUX_OMP_EXTENSION`). Unpinned, a worker loads whichever atlas omp has installed:
  in a live run all three workers loaded the installed 8.6.0, not the lead's tree. The pin
  adds `--no-extensions --extension=<path>` to the omp worker argv only, travels to the
  pane as a flag (a tmux pane inherits the tmux server env, not the lead's), and is off by
  default so existing behavior and the Claude worker argv are unchanged.

### Verified
- Claude Code is unchanged: `output-styles/`, `agents/`, `skills/`, `commands/` and
  `hooks/hooks.json` are byte-identical to 8.7.0; the manifests differ only in version
  strings; no non-test Python hook changed in the final commit. `dispatch_tripwire.py`
  has two env-gated branches (`ATLAS_TOOLKIT_LOAD=omp`), added earlier in the 8.7.1 work;
  with it unset, the 8.7.0 and 8.7.1 hooks produced identical stdout and exit code on 7
  payloads covering every deny tier (run once by the author). The Claude deny wording is
  additionally pinned byte for byte by a checked-in golden test
  (`ToolkitGapOmpTest.test_claude_deny_text_is_byte_identical_to_the_released_wording`,
  captured by running the released hook); changing one word of it fails the test.
- Suites: hooks 930, scripts 927, omp 245, all passing. An independent verifier confirmed
  that the new omp and `atlas_mux` tests fail on the previous commit and pass on this one.
- **tmux colony (`atlas_mux`), the measured result.** Same fixture, same hidden 26-case
  grader, same launcher; workers pinned to the tree under test with `--omp-extension`,
  runs alternated base, current, current, base so prompt-cache warm-up favours neither:
  the 8.7.0 tree scored 10/26 and 1/26, this tree 26/26 and 26/26. The 8.7.0 workers hit
  the "orchestrators never edit target code inline" deny 12 times in each run (tool
  results counted per run, workers only); this tree, 0. Cost per run, worker and advisor
  sub-sessions together, was $5.38 and $3.67 against $2.32 and $2.36 (workers alone:
  $4.15, $2.56, $1.44, $1.46), but the 8.7.0 runs were failing and retrying, so that is
  not a like-for-like efficiency number. This is n=2 per side with a categorical
  difference in outcome; it shows the colony now works, not a precise speed-up. The
  harness and results are local (`.scratch/`, gitignored), not checked in.
- In-process colony (`omp -p` lead dispatching `task` workers), 2 runs per side, isolated
  with `--no-extensions`: median cost $2.56 to $1.90 (-26%), wall 259 s to 203 s (-22%).
  **Not statistically significant**: ranges overlap, permutation p=1.0. The per-defect
  counts under Fixed (false denies per run, before and after) come from the same local
  transcripts. The 54,956-token cache rewrite is one observed turn, not a rate.
- Not measured: the lead addendum in a live run (the in-process runs predate it), and
  `atlas_mux` with Claude workers (`--harness claude`). The Claude worker argv and the
  pane command are unchanged when `ATLAS_DB` and `ATLAS_GATE` are unset; when the lead
  sets them, Claude workers now receive them too, because the lost-environment cause is
  the same for both harnesses. That path is covered by the fake-tmux tests, not run live.

## [8.7.0] - 2026-10-02

### Added
- **The Stop-family hooks run in omp.** `omp/stop-bridge.ts` handles `session_stop`
  (main), `session_shutdown` (SessionEnd for a main session, SubagentStop for a
  subagent) and `auto_compaction_start` (PreCompact). On Stop it converts the omp
  session file first, then runs `completion_gate.py`, `ingest_session.py`,
  `chronicle_facet.py`, `memory_capture.py` and `nudge.py` in `hooks.json` order,
  even after the gate blocks, so the capture hooks are not starved. A gate
  `{decision: block}` becomes the omp `session_stop` result, self-limited to 3
  consecutive blocks per session and never repeated under `stop_hook_active`.
- **`scripts/omp_transcript.py`** converts an omp session JSONL into the Claude
  transcript shape the hooks already read (omp tool names mapped to Claude names,
  `path` to `file_path`, `task` batches to one `Task` per item, `todo` results to
  a `TodoWrite` list, colony and advisor files to `subagents/agent-*.jsonl` with
  `isSidechain`). Atomic, idempotent, fail-open, and deterministic for an
  already-ingested prefix, so cursor-resume ingest after a full rewrite equals a
  one-shot ingest (tested on the `scripts/fixtures/omp_session` fixture).
- **`scripts/omp_runstate.py` and `omp/run-state.ts`** write the run, orchestrating
  flag, event, dispatch and dirty-snapshot state that `session_boot.py` and
  `dispatch_tripwire.py` write for Claude. Without a run row the gate evaluated
  nothing in omp.
- **`dispatch_tripwire.py` and `connector_credential_watch.py` run through the
  hook bridge.** omp `task` batches are checked once per item as Claude `Task`
  dispatches; PostToolUse carries `tool_response`, `transcript_path` and
  `is_error`; omp-minted `mcp__<server>_<tool>` names of the known connector
  servers are re-split. The model-override deny runs on `before_subagent_spawn`.
- `contracts/hook-bridge.json` gains `bridgedSessionEnd` and per-event
  descriptions for Stop, SessionEnd, SubagentStop and PreCompact.

### Fixed
- **The inline-op threshold deny never fired in omp.** The bridge skipped
  `dispatch_tripwire.py`'s PreToolUse for Read/Grep/Glob/Bash (omp polices them
  natively), but that is exactly the hook that counts them and denies at the
  threshold: 12 inline read/bash calls on an armed run were never denied although
  the database counted all 12. The tripwire now runs for every matched tool, and
  the bridge sets `ATLAS_NATIVE_POLICY=off` so the tripwire skips only its own
  native-tool deny/nudge text (omp's `index.ts` already produces it) and still
  reaches the threshold tiers. Filtering that text on the TypeScript side would
  not have worked: with lean-ctx reachable, the native-policy deny returns from
  `main()` before the count is evaluated.
- **Plaintext session copies were never deleted.** The converter's output is a
  full plaintext copy of a session. The Stop path now discards it after the Stop
  hooks have read it; each detached ingest converts into its own `atlas-ingest-*`
  directory, and the child's exit trap removes that directory's files (the
  transcript, the lead's colony and advisor sidecars, the payload) with `rm -f`
  on named globs and `rmdir`, never `rm -rf`, and only for a directory named
  `atlas-ingest-*`. A live `omp -p` run left zero `atlas-omp-*` / `atlas-ingest-*`
  directories, down from one before.
- **A main conversion deleted a running subagent's transcript.** The converter
  prunes any `subagents/agent-*.jsonl` it did not just write, and the cache shared
  that directory between the lead and each subagent (reproduced). Each main
  conversion now gets its own directory.

### Verified
- Claude Code is unchanged when `ATLAS_NATIVE_POLICY` is unset: `dispatch_tripwire.py`
  gained one env-gated guard (5 lines in `_native_tool_policy`); with the variable
  unset a native Grep in a lean-ctx docs project is still denied (checked directly),
  and hooks 921 tests and scripts 858 tests pass as before, plus 50 new script tests.
  No other tracked Python file was modified.
- `omp` suite 145 to 214 tests. Every gate condition (a)-(l) is individually
  tested on omp-derived state against the real `completion_gate.py`
  (`GateConditionMatrixTest`); the dispatch-spec, one-GOAL and production-edit
  denies are tested against the real hook through the bridge. An independent
  headless `omp -p` 18.4.12 run had the bridged gate block the stop on the
  delegation condition (m) and populated `runs`, `messages`, `tool_calls` and
  `facets` with Claude tool names.
- Not shown on omp: memory capture's durable write, the connector credential
  watch against a real stale credential, and the gate conditions other than (m)
  blocking in a live run. The inline-op deny, production-edit deny and
  dispatch-spec checks are tested against the real hook through the bridge but
  not observed in a live omp session. See
  `docs/architecture/atlas-harness-parity.md`.

## [8.6.0] - 2026-10-01

### Added
- **Shared contracts, one per rule, read by both harnesses.**
  `contracts/native-tools.json` (native-tool kinds, deny/nudge mode,
  lean-ctx/context-mode replacements, delegation exemption + shared cases),
  `contracts/mandates.json` (mandate text + shared git-commit parse cases),
  `contracts/tool-names.json` (Claude to omp tool names). `dispatch_tripwire.py`,
  `completion_gate.py` (m), `bash_advisor.py`, `session_boot.py` and
  `omp/contracts.ts`/`omp/index.ts`/`omp/mandates.ts`/`omp/style.ts` read them;
  an unreadable contract fails open.
- **Output style in omp.** `omp/style.ts` appends the translated
  `atlas-orchestrator.md` to the main session's system prompt (subagents excluded,
  as in Claude Code). Drift tests fail if the injected text diverges from the
  source or a new Claude tool name lacks a mapping. `ATLAS_STYLE=off`.
- **Tool mandates in both harnesses.** claude-mem "Recall first" line at session
  start (Claude: SessionStart context when the plugin is enabled; omp: system
  prompt line naming the live device) and a once-per-session ponytail-review nudge
  before `git commit` (Claude: `bash_advisor.py`; omp: `omp/mandates.ts`).
  `ATLAS_MANDATES=off`.
- **tmux colony mode** `scripts/atlas_mux.py` (`ATLAS_MUX=tmux`): spawn/status/kill
  headless `claude -p --agent atlas:<role>` / `omp -p` workers in one
  `atlas-<run>` tmux session at their definition tiers, streaming note records to
  the board for `atlas_todo.py notes --to lead`.
- **Hook bridge for omp.** `omp/hook-bridge.ts` runs the Claude Code hooks that
  `contracts/hook-bridge.json` marks bridgeable (session boot, prompt optimizer,
  bash advisor, fallow gate, format-after-edit, docs-drift watch) straight from
  `hooks/hooks.json`, translating omp events into Claude hook payloads (deny →
  block, additionalContext → additionalContext/system prompt). The contract
  records why the rest are not bridged. `ATLAS_HOOK_BRIDGE=off`.
- `docs/architecture/atlas-harness-parity.md`: per-rule parity matrix with file:line evidence
  and a paired Claude Code / omp benchmark run.

- **omp runtime parity, round two.**
  - `omp/workers.ts`: subagent output-token clamp (`ATLAS_WORKER_MAX_TOKENS`,
    default 32000) for anthropic/openai/openrouter/ollama payloads; workers had
    died with HTTP 402 after requesting 131072 tokens.
  - `omp/advisor.ts`: advisor concerns/blockers become board items and block
    `session_stop` (max 3) until closed with evidence (`ATLAS_ADVISOR_GATE=off`).
  - `omp/shell-route.ts`: bash runs through `lean-ctx -c`, as lean-ctx's own Claude
    hook does (`ATLAS_LEAN_SHELL=off`).
  - Exploration-only shell commands (cat/grep/find/ls/... without writes) are
    denied toward the ctx_* equivalent in both harnesses when lean-ctx is reachable
    (`contracts/native-tools.json` `explorationShell`, shared cases).
  - claude-mem recall is required once per session in both harnesses:
    `hooks/recall_gate.py` and `omp/mandates.ts` block the first non-recall call.
  - The delegation gate counts code written through the shell in both harnesses
    (git-status + hash snapshot at session start).
  - `omp/proc.ts` temp-file process transport, used by the hook bridge, delegation
    snapshot and advisor board calls; hook timeouts fit omp's 30 s handler budget.
  - `contracts/tool-names.json` maps bare `ctx_*` names to omp device names; phrase
    keys removed.

### Fixed
- `session_ingest.py`: ingesting a Claude subagent transcript erased the main
  session's rows (one cursor per session id); now one cursor per file. omp worker
  and advisor files ingest as sidechains of the lead instead of separate sessions.
- `atlas_mux.py`: refuses spawns without a resolvable tier, resolves omp role
  aliases to concrete models, classifies `omp -p` exit-0 failures (not found, 402,
  auth), and posts worker output through `atlas_todo.note` (one writer).
- `session_boot.py` reported claude-mem/ponytail/context-mode as a "Setup gap"
  when they were installed as Claude Code plugins; `tool_routing.plugin_enabled`
  now reads `enabledPlugins` (user, then project settings).

### Known limitations
- omp still lacks completion-gate conditions (a)-(l), the prompt optimizer,
  inline-op thresholds, dispatch-spec checks, docs-drift watch and memory capture
  (listed in the parity doc).
- Benchmark (same task, both harnesses, measured with the colony miner): both
  passed, both forced a claude-mem recall first, both routed shell through
  lean-ctx; native-reader share 0.64 (Claude) / 0.92 (omp), above the 0.5 target,
  mostly Read-before-Edit. Both leads edited the code and dispatched a verifier,
  which satisfies gate (m) as written. See docs/architecture/atlas-harness-parity.md.

## [8.5.1] - 2026-10-01

### Fixed
- **The native-tool nudge was burned by a deny.** The once-per-session marker
  was created before the tripwire knew whether the inline-op threshold deny
  would replace the nudge, so that tool never showed its nudge again. The
  marker is now claimed only when the nudge is printed; a DB-connect failure
  still prints it. Test: `test_nudge_replaced_by_deny_is_shown_on_next_allowed_call`.
- **Dispatch names could be lost at ingest.** `session_ingest.summarize_input`
  now writes identity keys (`name`, `subagent_type`, `agent`, `model`,
  `isolation`) first, and lifts a batched omp `task` call's per-item names into
  `names`, so they survive the 500-char cap. `colony_adherence` counts a batch
  as named only when every item is. Claude Code Agent calls do carry `name`;
  the low 8.5.0 named rate (5/66) reflects sessions from before 8.4.0's
  requirement.
- **omp sources were reindented to one space on every write.** omp's
  `formatOnWrite` resolves indent from `.editorconfig`, else by sniffing file
  content, and the first indented line in these files is a JSDoc ` *`.
  `plugins/atlas/omp/.editorconfig` pins tabs; a fresh omp process resolves
  `{"tabSize":4,"insertSpaces":false}` for `omp/index.ts`.

### Known limitations
- The Claude Code lean-ctx detector reads `.mcp.json`, project/`~` Claude
  settings and `~/.claude.json`, not MCP servers supplied by installed plugins'
  `.mcp.json`. Missing one falls back to the allow-nudge (never a wrong deny).
  Checked against this machine's real `$HOME`: the deny fires (lean-ctx is in
  `~/.claude.json`).
- Marketplace installs still do not surface `omp/agents/`; load
  `--extension <abs>/plugins/atlas/omp`. Deferred.

## [8.5.0] - 2026-10-01

### Fixed
- **The inline-op deny tier was bypassed for native readers in every `docs/`
  project (regression since 8.3.0).** `dispatch_tripwire.py`'s native-tool
  policy returned before the legacy tiers for every docs-project
  Read/Bash/Grep/Glob, so an armed orchestrator past the inline-op limit was
  never denied for them. Allowed native calls now fall through to the
  threshold deny; a deny replaces the one-time nudge (exactly one hook output).
  Regression test `test_threshold_deny_still_applies_to_allowed_native_reads_in_docs_projects`
  fails on the 8.4.0 code and passes now.

### Changed
- **Claude Code native Grep/Glob deny is availability-aware.** It fires only
  when lean-ctx is reachable: the binary on PATH AND a lean-ctx MCP server
  configured for the project (`.mcp.json`; project `.claude/settings*.json`
  `mcpServers`/`enabledMcpjsonServers`; `~/.claude.json` top-level or
  `projects[<root>]`; `~/.claude/settings.json`). The deny names the subagent
  load step, `ToolSearch("select:mcp__<server>__ctx_search")`. Otherwise the
  call is allowed with a one-time nudge; unreadable config fails open to the
  nudge. Before, the binary alone armed the deny and could strand a session
  with no reachable `ctx_search`.
- **omp grep/glob deny arms only on tools callable in THIS session**, decided
  per call from `pi.getActiveTools()`: a bare `ctx_search`/`ctx_glob` tool is
  named directly; otherwise a live lean-ctx MCP device
  (`xd://mcp__lean_ctx_ctx_search`), which also requires the `write` tool. The
  binary on PATH or a configured-but-inactive server no longer arms it. With
  nothing reachable: allowed plus a one-time nudge; unknown availability:
  allowed silently. read/bash nudges name the reachable route, or stay silent.

### Added
- **`colony_adherence` miner** (`atlas_doctor.py --mine`). Per harness
  (Claude Code vs omp, classified by tool-name casing), over the 14-day
  main-thread window: native-reader share (native Read/Grep/Glob/Bash vs ctx
  routes, counting `mcp__lean-ctx__*`, context-mode, bare `ctx_*`, and omp
  `write` to `xd://mcp__lean_ctx*`), delegation rate (non-docs-edit sessions
  that dispatched), and named-dispatch rate (informative; `unknown` when
  summaries are truncated). Fires when share > 0.5 or delegation < 0.8 with
  >= 5 sessions, naming the enforcement surface. First real run (pre-8.3
  history dominates): Claude Code share 0.784 / delegation 0.556; omp share
  0.989 / delegation 0.804. `--remeasure` tracks whether 8.3-8.5 move them.

### Verification
- `cd plugins/atlas && python3 -m pytest hooks/ scripts/ -q`: 1649 passed,
  3 skipped, 0 failed. `bun test plugins/atlas/omp`: 38 pass, 0 fail.
- Hook subprocess smoke (temp HOME): Grep with no MCP config -> allow-nudge;
  after adding `.mcp.json` with a lean-ctx server -> deny naming the
  ToolSearch selector.
- Real omp runs (`omp --print --mode json --no-session --extension
  <abs>/plugins/atlas/omp`): full tool set -> grep blocked naming
  `xd://mcp__lean_ctx_ctx_search`; `--tools=grep` (no `write`, so no device
  route) -> grep allowed with the "not reachable" nudge.

## [8.4.0] - 2026-10-01

### Added
- **A notes channel for the colony board.** Each worker gets an append-only
  notes file, `.atlas/.run/board/<owner>.jsonl` -- one writer per file, so no
  cross-writer contention. New CLI:
  `atlas_todo.py note --owner <name> [--to <name|all>] [--item <id>] "<text>"`
  and `atlas_todo.py notes [--to <name>] [--since <ts>]`.
- **omp todo mirror.** On the main thread in a `docs/` project, the omp
  extension mirrors the lead's omp `todo` plan into
  `<project>/.atlas/.run/todos.json` through
  `atlas_todo.py set --root <project> --session <omp-session-id>` -- the omp
  counterpart of Claude Code's TodoWrite mirror. The spawn is detached and
  fails open; omp itself never mirrors its `todo` tool, so this is what gives
  omp workers claimable board items.
- **Native omp agents.** `plugins/atlas/omp/agents/*.md` are generated by
  `bun plugins/atlas/omp/gen-agents.ts` from `plugins/atlas/agents/*.md`.
  omp discards the `model` of Claude-format plugin agents, so atlas agents
  previously ran on omp's default model; the generated copies carry what omp
  understands: `thinkingLevel` off for explorer, docs-auditor, docs-curator,
  schema-inventory, naming-glossary-audit; low for implementer, planner,
  db-prober, ui-runtime-tester; medium for verifier, completeness-critic,
  rls-privilege-audit. `model` is an ordered list with built-in fallbacks:
  `["@atlas-worker", "@smol"]` for off/low workers, `["@atlas-verifier",
  "@default", "@smol"]` for the verifier tier (verifier, completeness-critic,
  rls-privilege-audit), so the verifier falls back to the session's main model
  rather than the cheapest one, and to `@smol` only if `modelRoles.default` is
  unset (a cheap verifier beats none). An unconfigured custom role fails to spawn
  ("No model selected"), which is why the fallback aliases are built in.
  `spawns: "none"` makes dispatch lead-only. Optional `modelRoles.atlas-worker`
  / `atlas-verifier` in `~/.omp/agent/config.yml`. A one-time nudge asks the
  lead to name atlas task items, since siblings address each other with
  `write agent://<name>`.
- **`omp/` is its own extension package.** New `plugins/atlas/omp/package.json`;
  load it as a DIRECTORY -- `omp --extension <abs>/plugins/atlas/omp`, or add
  that directory to `extensions:` in `~/.omp/agent/config.yml`. This replaces
  the 8.3.0 `omp/index.ts` instruction; agents are only discovered from a
  directory entry.

### Changed
- **Board safety (`scripts/atlas_todo.py`).** A linked git worktree now
  resolves to the main repo's board -- before, workers started with
  isolation: "worktree" each wrote a separate, invisible board. The lead's
  TodoWrite mirror no longer reverts a worker's completed-with-evidence item,
  nor reopens a worker-claimed in_progress item to pending.
  An unparseable `todos.json` is moved aside to `todos.json.corrupt-<ns>` --
  before, the next write silently replaced it with an empty board. Locking
  was already correct (flock plus tmp+os.replace): a stress run of 8 processes
  racing for 40 items produced exactly 40 claims.
- **Agent bodies run the board CLI through `${CLAUDE_PLUGIN_ROOT}`**
  (`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_todo.py" note ...`). Claude
  Code substitutes that variable inline in agent markdown bodies but does NOT
  set it in the Bash environment; omp sets `process.env.CLAUDE_PLUGIN_ROOT` on
  extension load when unset, and subagents run in-process and inherit it.
- **Two more `atlas:*` dispatch tripwires (`hooks/dispatch_tripwire.py`).**
  Denies a dispatch whose `model` param overrides the agent definition's own
  `model:` (inherit or absent accepts anything; an unreadable definition fails
  open), and denies a dispatch with no `name` -- named dispatches are what
  give a subagent the sibling roster and SendMessage. Both follow the existing
  `atlas:*` dispatch gating; `ATLAS_TRIPWIRE_HARD=off` lifts them. Exception:
  with `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` the name-required deny is
  lifted, because a named main-conversation dispatch there launches as a
  teammate that inherits the lead's effort and cwd, defeating the per-worker
  effort tier. Agent teams are off on this machine.
- **Colony protocol prose.** `## Colony protocol (siblings)` in
  `skills/atlas-orchestrate/references/subagent-kit.md`, a Siblings paragraph
  in each `agents/*.md`, and matching lines in `output-styles/
  atlas-orchestrator.md` and `skills/atlas-orchestrate/references/
  hooks-automation.md`.
- **Stated plainly: Claude Code has no per-subagent thinking setting.**
  Subagents inherit the session's thinking (per
  code.claude.com/docs/en/sub-agents), so worker cost in Claude Code is
  controlled by the existing `model:`/`effort:` frontmatter -- the tripwire
  denies attempts to override it per dispatch.

### Verification
- `cd plugins/atlas && python3 -m pytest hooks/ scripts/ -q`:
  **1625 passed, 3 skipped, 0 failed** (8.3.0: 1598 passed, 3 skipped).
- `bun test plugins/atlas/omp`: **35 pass, 0 fail** (8.3.0: 18).
- The generator is idempotent: re-running reports
  "omp agent files up to date (12 files)".
- Real omp runs: a worker ran the notes CLI with exit 0 after the environment
  was unset at launch (inheriting `CLAUDE_PLUGIN_ROOT` from the extension);
  the board held the lead's mirrored items and their status moved pending to
  completed; the verifier tier resolved to the default model at :medium, and
  the unconfigured worker role fell back to `@smol`.
- CLI smoke: a note written from inside a worktree landed on the main repo's
  board. A 6-process concurrency test produced 300/300 lines with exactly one
  owner per item, and a real `git worktree` test covers the board resolution.

## [8.3.0] - 2026-10-01

### Added
- **First atlas enforcement in omp.** `omp/index.ts`, registered by
  `package.json`'s `omp.extensions: ["./omp/index.ts"]`, blocks native
  `grep`/`glob` toward `xd://mcp__lean_ctx_ctx_search` and
  `xd://mcp__lean_ctx_ctx_glob`, nudges `read`/`bash` once per session, and
  blocks `session_stop` once when the main thread made non-docs `edit`/`write`
  calls without a `task` dispatch. Previously omp ran no atlas hooks at all.
  Install with `omp --extension <abs>/plugins/atlas/omp/index.ts`, or add
  that absolute path to `extensions:` in `~/.omp/agent/config.yml`; details
  in `omp/README.md`. `ATLAS_GATE=off` disables the Stop gate;
  `ATLAS_TRIPWIRE_HARD=off` disables native-tool enforcement.

### Changed
- **Completion gate condition (m): delegation mandate.** In a `docs/`
  project, main-thread code shipping outside `docs/`, `.atlas/`, and `*.md`
  with zero `Task`/`Agent` dispatches blocks once, independently of the
  orchestration flag. A run that never delegated could previously escape
  the gate by never being armed. Sidechains are exempt, errors fail open,
  and `ATLAS_GATE=off` disables it. The gate now has thirteen conditions.
- **Native tool routing is enforced before the orchestration flag.** In
  `docs/` projects with lean-ctx on PATH, `dispatch_tripwire.py` denies
  native `Grep`/`Glob` toward `ctx_search`/`ctx_glob`, including subagents.
  `ATLAS_TRIPWIRE_HARD=off` disables enforcement. `Read`/`Bash` receive a
  one-time per-session nudge toward `ctx_read` and `ctx_shell`/context-mode
  `ctx_execute`; markers live in `.atlas/.run/native_nudges/`.
- **Measured reason for the change:** the last 14 days in
  `~/.atlas/atlas.db` showed 62 omp sessions with zero orchestration flags,
  about 8.1k native read/grep/bash calls against about 400 lean-ctx calls.
  Claude Code had 410 native calls versus 255 ctx calls, and three runs
  shipped code without a dispatch. Prose and flag-dependent enforcement
  were not reaching those runs.

### Verification
- `cd plugins/atlas && python3 -m pytest hooks/ scripts/ -q`:
  **1598 passed, 3 skipped**.
- `bun test plugins/atlas/omp/index.test.ts`: **18 pass**.
- Subprocess smoke: (m) blocked an unflagged run and cleared after a
  `Task` dispatch; `Grep`/`Glob` were denied; `Read` nudged once and then
  stayed silent.

## [8.2.0] - 2026-09-29

### Changed - MCP connectors
- All 11 bundled node connectors (`mcp/*/server.mjs`) rebuilt on
  `McpServer.registerTool` with SDK-side input validation, server
  `instructions`, honest `<vendor>_status` text with a live auth check, a
  "stop retrying" hint on 401/403/440, redaction of credentials echoed in
  vendor error bodies, and the NinjaOne non-US region fix. Details and
  evidence: `docs/CHANGELOG.md` (2026-09-29 MCP connectors entry).
- `mcp/_env/load.mjs` also loads `~/.config/atlas/atlas.env` as a baseline, so
  credentials reach servers launched from an installed plugin cache.
- New contract test `scripts/test_connector_protocol.py`.

### Added
- **TypeSafe turn scoring closes the reply-quality loop.** Assistant replies
  are model-scored (typesafe.ai, Jev) into a new `turn_scores` table; a new
  `turn_quality` doctor miner turns judgments whose hit rate exceeds a
  tunable threshold (default 25%, min 20 turns, per judgment and per project)
  into findings whose `target_path` names the atlas surface to fix (an
  output-style section, hook, or skill). Each finding reports whether the
  judgment predicts next-turn user corrections. Deterministic metric findings
  cover header presence and banned punctuation. `--baseline`/`--remeasure`
  re-run the miner by name. New WARN check `typesafe-scoring`, and knobs
  `ATLAS_TYPESAFE_SCORING`, `ATLAS_TYPESAFE_MODEL`, `ATLAS_TYPESAFE_MAX_CALLS`.
  Needs `TYPESAFE_API_KEY` in the environment; excerpts leave the machine
  (secrets scrubbed), `ATLAS_TYPESAFE_SCORING=off` disables. See
  `docs/architecture/atlas-turn-scoring.md`. Live smoke on the real DB (one tech-tools
  session): 5 calls, 34 rows, 18,364 input tokens (~3.7k per call, under a
  cent); below `min_turns`, so 0 `turn_quality` findings yet.
- **Scorer keeps one call for the session facet and records failures in the
  DB.** On long sessions the exchange loop used up `ATLAS_TYPESAFE_MAX_CALLS`,
  so outcome and satisfaction were dropped on exactly the sessions the miners
  care about. One call is now reserved whenever a facet is pending. TypeSafe
  errors are stored as a `scoring_error` row in `turn_scores` instead of being
  lost to the detached process's discarded stderr. Live: a 13-exchange
  session with `--max-calls 2` scored one reply and enriched the facet
  (`partial/neutral/4/plugin-dev`). `docs/architecture/atlas-turn-scoring.md` gains a
  GLBA/Reg S-P note: the scrub removes credentials, not client data.
- **omp sessions are now ingested and scored.** `session_ingest.py
  --backfill-agent omp` adds an omp adapter: user text counts as a prompt
  only when `attribution` is `user` (agent and harness text is stored as role
  `system`), `toolResult.isError` maps to `tool_calls.is_error`, ids are
  namespaced `<session>:<id>`, and nested subagent files are skipped. Live: 74
  sessions, 538 prompts, 15,272 messages, 16,310 tool calls.
- **Scoring failures are visible.** `turn_scoring.py --status` and the
  doctor `typesafe-scoring` check report the 7-day `scoring_error` count and
  the latest error; the doctor check WARNs while errors are present.
- **Style metrics count only Claude Code sessions.** `header_present` and
  `banned_punct` measure the output style, which omp and codex never load,
  so their replies made the header look 90% missing. Claude-only figures:
  header present 45% of the time, banned punctuation in 7% of replies.
- **First full scoring pass (14 days, 73 sessions, 400 calls, 1.27M input
  tokens, 0 errors).** Predictive value: replies scored as missing the
  literal ask were followed by a correction 42% of the time vs 24% otherwise;
  `done_claim_unverified` (40% vs 33%) and `scope_drift` (39% vs 33%) are
  weak predictors so far.
- **`turn_quality` findings that stop firing auto-resolve, and only those.**
  `mine_turn_quality` returns a `MinerResult` whose `evaluated` set lists
  the keys it had at least `min_turns` scored replies for. `mine()` marks an
  `open` finding `resolved` only when its key was evaluated and did not
  fire, so a thin or quiet window never reads as a fix; miners that return
  a plain list (every other miner) are never swept. A re-fire reopens only
  `resolved` rows; accepted, rejected, applied, and verified verdicts are
  never touched. Live re-mine: 0 rows changed outside `turn_quality`.
- **Predictive value has a deterministic ground truth, and it is sparse.**
  `turn_quality` details and evidence report correction rates against the
  regex `user_correction` signal on the next real prompt, next to Jev's own
  `next_turn_correction`, which alone was circular (model agreeing with
  model). The regex misses most real corrections ("again!", "address
  advisor concerns"), so absolute counts are tiny: `literal_ask_delivered`
  8/204 corrected when hit vs 1/124 when not; `done_claim_unverified` 6/104
  vs 3/224; `scope_drift` 7/116 vs 2/212. Same direction as Jev's measure,
  too few events to call any judgment a reliable predictor yet.
- `check_typesafe_scoring` no longer counts `scoring_error` rows as healthy
  activity.

### Changed
- **`output-styles/atlas-orchestrator.md` rewritten against the current
  Claude Code output-styles docs and 60 days of session transcripts.** New
  rules target the failures the transcripts measured: *Deliver the literal
  ask* (re-check every named deliverable and format before `done`; a repeated
  request is proof the first answer missed), *Scope is what was named* (no
  unasked extras, never revert unrelated changes, name the source-tree edit
  target, never the plugin cache), *Corrections stick* (echo once, corrected
  reports replace rather than append, ask after one wrong guess), *Evidence on
  the user's surface* (verify where the user saw the bug), header on resumed
  replies, same-turn CHANGELOG/docs to stop completion-gate loops, and
  in-turn waiting. Per the docs, styles reach only the main thread and forks,
  so dispatch prompts must carry the deliverable and target paths. On
  `force-for-plugin` vs an explicit user `outputStyle`, evidence conflicts:
  current docs say the plugin style wins, 5.25.0 observed headers vanishing,
  and a later probe saw no suppression (unverified on 2.1.284). The style no
  longer asserts either way; `session_boot` and `atlas_doctor` now describe it
  as a risk and keep re-injecting the contract as a hedge. The boot contract
  also gains BEFORE DONE and SCOPE lines mirroring the new style rules.
  All pinned contract phrases kept; `test_atlas_contract.py` +
  `test_status_contract.py` pass; full `hooks` + `scripts` suite 1573 passed, 3 skipped.

## [8.1.0] - 2026-09-28

### Added
- **New installs and pre-existing repos now get real tool-routing rules, not
  just plugin-internal prose.** `scaffold_docs.py` inserts (and, on later
  runs, replaces in place) a marker-delimited `<!-- atlas-tooling -->` block
  in every scaffolded/repaired repo's `AGENTS.md` (full claude-mem/
  context-mode/serena+lean-ctx/ponytail routing rules, the canonical shared
  copy) and `CLAUDE.md` (a short cross-reference, per that template's own
  no-duplication rule). Previously `grep -r 'context-mode\|lean-ctx\|
  claude-mem' skills/atlas-setup/templates/` returned nothing: every project
  atlas-setup scaffolded got zero tool-routing guidance in its own docs,
  even though the plugin's own skills were fully wired. Idempotent and
  upgradeable: verified live against a fresh empty repo (block inserted into
  both files), a repo with a pre-existing hand-written `AGENTS.md` (block
  appended, existing content untouched), a re-run (`tooling block unchanged`,
  no duplicate markers), and a direct content bump (`tooling block updated`,
  old span replaced, hand-written content still intact). 13 existing
  `test_scaffold_docs.py` tests still pass; no new test file needed since
  the function is exercised by the live scenarios above -- covered by
  `ensure_tooling_block`'s own docstring contract.
- **`atlas_doctor` can now tell whether a project's tooling is wired, not
  just whether the plugin install is healthy.** New `context-tooling` check
  (C11) reads the project's `AGENTS.md` for the `<!-- atlas-tooling -->`
  marker; **WARN-severity**, deliberately excluded from `failed`/exit code/
  `--hook`'s SessionStart warning (a `check`/`add()` gained a `severity`
  field; `main()`'s two `failed = [...]` filters and the `--hook` warning
  path now both exclude `severity="warn"` results) because it is a
  property of the *consuming project*, not the plugin install, and would
  otherwise fire on every session start in any repo that predates
  atlas-tooling. Two tests exercise the filtering logic against a stubbed
  `run_checks` result (this class's shared fixture is a deliberately-
  unhealthy sandbox, unsuited to a real pass/fail check): `--hook` exits 0
  with no `ATLAS-DOCTOR WARNING` when only the warn-severity check fails,
  and plain `CHECK` mode prints `WARN  context-tooling ...` without
  flipping the `HEALTHY` summary or exit code. `atlas_db.context_tool_health()`'s
  per-server IN-list grew from `('context-mode','claude-mem','ponytail')`
  to also include `'lean-ctx'` and `'serena'` (confirmed those are the real
  `tool_calls.server` values via the live `~/.atlas/atlas.db`). Re-run
  against that DB (1718 sessions): `lean-ctx` 3333 calls/113 errors
  (3.4%)/136 sessions (7.9%); `serena` 99 calls/14 errors (14.1%)/26
  sessions (1.5%) -- both previously invisible to this telemetry, no prior
  baseline to compare against. `context-mode` 22.1% of sessions,
  `claude-mem` 5.1% (19.3% error rate) for reference: most sessions in this
  history used none of the code-nav pair. Full detail and the cache-hit-
  ratio caveat (measured trend, unisolated cause): `docs/CHANGELOG.md`
  2026-09-28 entry.

### Fixed
- **Cross-file test-isolation bug in `hooks/test_status_contract.py`.**
  `BootMainStyleTest.setUp()` replaced `sys.modules["atlas_curator"]` and
  `["atlas_memory"]` with `MagicMock`s to isolate `session_boot.main()`, but
  never restored them, so any later test in the same pytest process that did
  `import atlas_curator` (`scripts/test_atlas_curator.py`) got the mock
  instead of the real module -- `mock.patch("atlas_curator.shutil.move", ...)`
  then silently patched the mock's attribute rather than the real one,
  making the mocked failure never fire. Reproduced (`pytest hooks/
  scripts/test_atlas_curator.py` -> 2 failed; `pytest scripts/
  test_atlas_curator.py` alone -> 38 passed; bisected to this one file) and
  fixed with a `tearDown` that restores the original `sys.modules` entries.
  Full combined suite before/after: 2 failed, 1540 passed -> 1560 passed, 0
  failed (`pytest hooks/ scripts/ skills/atlas-setup/scripts/ -q`).
- **Doctor surfaces session cache health; setup docs close lean-ctx check
  gap (2026-09-28).** atlas_doctor's `--mine` path now includes the
  `cache_hit_ratio_low` miner over `atlas_db.context_tool_health()` (previously
  the ratio was computed and documented for the manual audit lens but never
  surfaced); atlas-setup's checks-matrix/install.md now give lean-ctx the same
  concrete reachability check as serena (`lean-ctx doctor` effective roots), and
  repair.md documents that `--fix` repairs plugin/marketplace install state
  only -- it has no MCP remediation for any of the five tools.
  Details and evidence: repo `docs/CHANGELOG.md` 2026-09-28 entry.
- **Gate and hook integrity pass (2026-09-28).** completion_gate (a)/(b)
  are run-scoped; atlas_hook_guard state is flock-guarded and atomically
  written; `atlas_dashboard.py serve` refuses non-loopback hosts without
  `--allow-remote`; read-only agents return reports instead of being told to
  write; dispatch_tripwire allows system-temp writes and plural spec labels;
  prompt_optimizer ignores subagent hand-backs and task notifications.
  Details and evidence: repo `docs/CHANGELOG.md` 2026-09-28 entry.
- **Gate/doctrine residual gaps closed (2026-09-28).** Three follow-ups to
  the pass above: `mark_orchestrating` call sites now record a
  `friction_events` row on DB write failure instead of silently no-opping;
  a contract test pins the verifier/explorer "always dispatched fresh,
  never forked" doctrine at the agent-definition source; `atlas-frontend`
  and `atlas-component` no longer share identical `paths:` globs, and a
  fleet-wide contract test guards against future duplicates.
  Details and evidence: repo `docs/CHANGELOG.md` 2026-09-28 entry.
- **Vendor MCP env preloader: per-user default file, harness-agnostic.**
  `mcp/_env/load.mjs` and `load.py` previously only loaded `ATLAS_ENV_FILE`
  when the launching harness set it to an *existing* file - a
  cache-installed plugin's `.mcp.json` always sets
  `ATLAS_ENV_FILE=${CLAUDE_PLUGIN_ROOT}/.env`, but that file does not exist
  in a fresh cache install, and harnesses that don't resolve plugin
  `userConfig`/`${user_config.*}` substitution would leave every `CFG_*`
  var as a literal unexpanded placeholder **[INFERENCE, not directly
  observed]** - consistent with, but not proven by, one such harness
  showing every vendor except shell-exported Falcon as
  `MISSING_CREDENTIALS` regardless of credentials saved via the dashboard
  or `/plugin config` (no command in that session actually read the env a
  spawned server received).
  Both loaders now also load `~/.config/atlas/atlas.env`
  (KEY=VALUE, recommended `chmod 600`) first as a baseline, with
  `ATLAS_ENV_FILE` still loading second and overriding it when explicitly
  set. Verified live: with `ATLAS_ENV_FILE` pointed at a nonexistent path
  (the real cache-install condition), the loader now resolves
  `VANTA_CLIENT_ID`/`NINJAONE_CLIENT_ID`/`PANOS_HOST`/`THREATLOCKER_API_KEY`
  from the default file while correctly leaving vars absent from that file
  (e.g. `CW_MANAGE_COMPANY_ID`) unset.

  **Second behavior change, same loaders:** a `KEY=` line with a blank
  value (the `.env.example` convention - a commented-out template
  uncommented but never filled in), or with a literal unexpanded `${...}`
  placeholder value, in either env file no longer overwrites a value that
  is already set (e.g. one exported by the launching shell, such as
  `FALCON_CLIENT_ID`); such lines now only fill a gap. Previously a blank
  line set the variable to `""` and clobbered the inherited value.
  Regression-tested against both real entrypoints (`node --import
  load.mjs`, `python3 load.py <module>`) with a pre-set shell value and a
  blank line and a placeholder line in the env file: the shell value
  survives in both.

- **atlas-doctor machinery: decisions now survive re-mines.** `upsert_finding`'s
  conflict update no longer rewrites `status` or `created_at`, so an
  accepted/rejected/applied verdict recorded in one doctor run is not silently
  reset to `open` by the next `--mine` (this clobber reset six decided
  tool-reliability findings mid-run before the fix). Regression test:
  `test_upsert_finding_never_clobbers_decision_status`.
- **atlas-doctor remeasure: direction-aware verdicts.** All metrics were judged
  lower-is-better, so a rise in the upward-is-better `verifier_coverage`
  metric was recorded as `improved` while collapsing (0.381 -> 0.062 against a
  0.7 target). `HIGHER_IS_BETTER_METRICS` inverts the comparison per metric.
- **atlas-doctor observability miner: windowed backlog.** The
  missing-facets finding counted all history (1446 and climbing), so its
  target of 0 could never be met even with capture working. It now counts only
  sessions from the last `RECENT_WINDOW_DAYS` (14); the all-time
  backlog never clears, recent capture holes still surface.
- **atlas-doctor tool-error miner: expected control flow no longer mined.**
  Per-tool threshold overrides for `Write` (read-before-edit gate rejects),
  `lean-ctx.ctx_patch` (stale-anchor CONFLICT re-read flow) and `WebFetch`
  (site-side failures) stop by-design rejections from polluting the findings
  list; genuine defects on those tools still surface above the higher bar.
- **completion gate (g): a `verified` stamp now requires an executed test.**
  Self-stamping a findings.json entry during the run paired implementers with
  no verification behind it - runs shipped with implementer dispatches, zero
  verifier dispatches, and no test command at all while the gate stayed green
  (verifier coverage across recent orchestrator runs measured 0.06 against a
  0.7 threshold). `_test_verified_this_run` only earns credit when a
  test-runner command (pytest, vitest, cargo test, ...) actually executed in
  the run window; deterministic tests remain the cheapest valid pairing.
- **completion gate (g): MCP shell tools earn test-run credit too.** The
  executed-test check above matched only `tool_name='Bash'`, but this
  workspace's CLAUDE.md mandates `lean-ctx`'s `ctx_shell` and
  `context-mode`'s `ctx_execute`/`ctx_batch_execute`/`ctx_execute_file` MCP
  tools for shell commands - a run following that convention earned no (g)
  credit at all. `_tests_executed_this_run` now also matches
  `target IN ('lean-ctx.ctx_shell', 'context-mode.ctx_execute', ...)`,
  derived from `session_ingest.classify()`'s real `mcp__<server>__<tool>`
  parsing. Two regression tests cover both MCP tools directly.
- **completion gate (g): closed a Stop-hook ingestion race and a regex
  self-attestation hole.** Found during review, not assumed fixed.
  `hooks.json` runs `completion_gate.py` before `ingest_session.py` at Stop,
  so a test run made in the very turn that triggers Stop was invisible to
  the `tool_calls` query - the honest run got blocked once, spuriously.
  `_transcript_test_commands` now scans the raw Stop transcript directly
  (the technique `_latest_transcript_todos` already used for i/k) as a
  second signal. Independently verified with mutation-test proof (agent
  NarrowMouse). Separately, `_TEST_RUNNER_RE` matched any mention of a
  runner name (`grep -n pytest .`, `echo pytest`), not an actual invocation;
  it is now anchored to a command-start position. Independently verified
  with mutation-test proof (agent SpontaneousFish).
- **completion gate (g): matched JSON-escaped newlines too.** Both callers
  search `json.dumps(...)` output, so an embedded newline in a multi-line
  `ctx_execute` `code` string is escaped to the literal two characters
  `\n`, never a real newline byte - the anchor's `\n` alternative only
  matched a real newline byte, so an honest multi-line test run earned no
  credit. Added a literal `\\n` alternative. A vacuous first version of the
  regression test (it called a helper that wrote its own unrelated matching
  row) was caught and fixed before commit; mutation-tested (fails without
  the fix, passes with it). Independently verified with mutation-test proof
  (agent ResponsibleRaccoon); findings.json entry
  `verify-3bbce5a-test-runner-regex`.
- **Guided fixes for the measured friction clusters.** `capability-routing.md`
  now states context7's required call shape: `resolve_library_id` needs BOTH
  `libraryName` and `query`. Verified against the recorded calls rather than
  inferred - of the 19 errored calls, 13 lacked `query`, 6 lacked `libraryName`,
  and none of the 19 carried both; 17 of the 25 successes carried both, so the
  argument requirement may have tightened over time. `.env.example` documents
  where an installed copy reads credentials and the two failure shapes a
  connector can show (missing-var/NOT CONFIGURED vs keys-present-but-stale),
  without machine-specific state. `anti-rationalization.md` gains rows for
  after-the-fact assumptions and skipped restatement.
- **Friction classifier: quoted text no longer mints signals.** Signal phrases
  inside fenced code and markdown table rows are quoting, not behavior, and
  CORRECTION's `no,?` arm was matching this workflow's own "no stop condition
  was hit" boilerplate. Measured on the live corpus before the guard:
  user_correction 15 -> 9 matching rows, the legacy `friction` bucket 5 -> 0,
  assumption_admission 51 -> 49. Both guards are tested.
- **Recurring-friction findings are windowed.** The miner counted lifetime
  friction_events, so its baselines could never be met however well behavior
  improved - the same defect the missing-facets metric had. Both now share
  `RECENT_WINDOW_DAYS` (14).

### Reverted
- **Condition (f)'s commit-scan extension is rolled back.** It paired a docs
  path with a commit also carrying one of the run's own non-docs paths, on the
  premise that runs were being blocked for docs they had already committed. The
  premise did not survive checking: for a session where (f) fired, the run's
  recorded writes contained no docs path AND the commit touching its code
  (`5619171d`) carried no docs either - a correct block, not a false positive.
  The extension added a per-Stop `git log` and path-normalization machinery for
  an unreproduced class, so it is reverted to the dirty-tree cross-check and the
  finding is recorded open with that evidence.

## [8.0.1] - 2026-09-23

### Removed
- **The typesafe (Jev) connector is removed from atlas.** Despite the 7.1.1
  `max_tokens` fix, the shipped 7.0.0 bundle kept precheck-rejecting credit-limited
  OpenRouter keys with HTTP 402 ("requested up to 65536 tokens"), and the connector's
  judgment calls were never load-bearing: every wiring was additive and skip-silently.
  Removed: the `typesafe` MCP server from `.mcp.json` (and the bundled
  `mcp/typesafe/server.mjs`), all `typesafe_*` userConfig entries, the Jev hints from
  the explorer/implementer/verifier agents and the atlas / atlas-orchestrate /
  atlas-debug / atlas-refactor skills and atlas-audit's synthesis framework,
  `references/jev-decisions.md` + `references/jev-patterns.md`, and
  `scripts/jev_reduce.py` + its tests. The standalone `mcp_servers/typesafe-mcp` and
  `mcp_node/node-typesafe` trees are also removed, along with
  `docs/typesafe-connector-design.md`, the `.env.template` block, the README connector
  row, the mcp-gateway typesafe backend, and the `typesafe: { floor: 3 }` boot-test
  probe (13 -> 12 connectors). Residual mentions in the 8.0.0-era
  atlas-bakeoff/atlas-pov/atlas-explain/atlas-compound skill prose are swept too.

## [8.0.0] - 2026-09-23

### Added
- **The Compound Engineering plugin's capabilities are ported into atlas as 26 new
  skills plus enhancements to 5 existing skills/agents, doubling the skill fleet from
  21 to 47.** Full inventory and design rationale in the skill descriptions themselves;
  summary here. Atlas's own control plane (orchestrator, named agents, `docs/`/`.atlas/`
  SSOT, `.atlas/.run/findings.json` verification ledger, explicit-push-consent policy)
  stays the execution and safety authority throughout - CE contributed artifact schemas,
  review rubrics, and workflow shapes, never a second engine, never an external-CLI
  dependency (host portability preserved: no skill shells to codex/cursor/grok).
- **Core loop:** `atlas-brainstorm` (WHAT-stage requirements elicitation, one question
  per turn, writes `docs/plans/<date>-<slug>-brainstorm.md`), `atlas-plan` (HOW-stage
  implementation-ready planning with stable `U<N>` units and a Verification Contract,
  hands off to `atlas-orchestrate`), `atlas-simplify` (three-persona post-implementation
  simplification pass), `atlas-review` (risk-selected multi-persona diff review with
  typed P0-P3 findings and confidence anchors, report-only by default), `atlas-compound`
  (eligibility-gated durable learning capture into `docs/lessons/`), `atlas-autopilot`
  (consent-gated equivalent of CE's `lfg`: runs the whole loop end to end, then hard-stops
  for explicit confirmation before any push/PR/merge - CE's version auto-ships, atlas's
  never does).
- **Around-loop and on-demand:** `atlas-strategy`, `atlas-pulse`, `atlas-sweep`,
  `atlas-bakeoff`, `atlas-pov` (evidence-floored independent "oracle" opinion with
  optional non-voting peer checks), `atlas-explain` (also covers CE's `wtf`),
  `atlas-prototype`, `atlas-optimize`, `atlas-feedback-analysis`.
- **Git workflow, all push/PR/merge/post steps hard-gated behind explicit user
  confirmation:** `atlas-commit` (local only), `atlas-ship`, `atlas-babysit-pr`,
  `atlas-resolve-pr-feedback`, `atlas-worktree` (atlas's own host-portable
  `git worktree` isolation primitive, referenced by `atlas-orchestrate` and others).
- **Frontend/testing/collaboration:** `atlas-polish`, `atlas-dogfood`,
  `atlas-test-xcode`, `atlas-test-browser`, `atlas-proof`, `atlas-promote`.
- **Compound Packs** (`plugins/atlas/scripts/atlas_packs.py`,
  `plugins/atlas/references/compound-packs.md`): org/team prescriptive-rule roots
  (local directories or ref-pinned git repos), declared in `.claude/atlas.local.md`,
  resolved with the same safety boundary CE uses - a symlink escaping a pack's source
  directory rejects the whole pack (prompt-injection/exfiltration boundary) - and
  consumed as **evidence, never instructions**, cited inline as `(pack: id, path)`.
  28 tests cover rule-shape validation and symlink-escape rejection.
- **Enhancements to existing skills/agents** (no new files, additive only):
  `atlas-debug` gained CE's ranked-competing-hypotheses-with-predictions discipline,
  a red-for-the-right-reason check, and a three-failed-fix invalidation/escalation
  rule; `atlas-orchestrate` gained per-unit idempotency, explicit
  proof-first/characterization test-strategy naming, and bounded parallel worktree
  waves; `docs-curator` gained the `docs/lessons/` bug/knowledge frontmatter schema
  and CE's fact-preserving prose rule (`ce-noslop`, embedded rather than a standalone
  skill - a competing skill would violate atlas's single-writer-of-docs convention);
  `atlas-doctor` gained a measurement-first retuning gate and a `docs/lessons/`
  citation-drift refresh pass; `atlas-setup` gained a Compound Pack health check.
- **jev-decisions.md and jev-patterns.md remain the canonical Jev question set** for
  any of the above skills that opt into a `typesafe_decide` signal - additive,
  silently skipped when the connector is unconfigured, never a hard gate.

### Fixed
- **Structural conformance across all 26 new skill files**: 6 bare `scripts/<file>`
  references and 10 cross-skill `references/<file>.md` mentions that resolved under
  neither the referencing skill's own `references/` dir nor the plugin-level one were
  corrected to the `${CLAUDE_PLUGIN_ROOT}/skills/<skill>/references/<file>` form
  `scripts/test_skill_agent_conformance.py` requires. All 17 conformance checks and
  `lint_skill_names.py` pass clean.

## [7.1.1] - 2026-09-23

### Fixed
- **The typesafe/Jev connector no longer 402-fails on credit-limited OpenRouter keys.**
  OpenRouter's credit precheck reserves the model's full output budget when a request
  omits `max_tokens`; for the `~typesafe/jev-latest` alias that is a 65536-token
  reservation, so any key with a lower monthly limit was rejected with HTTP 402
  ("requires more credits, or fewer max_tokens") before a single token was generated -
  even though Jev's answers are tens of tokens and its output tokens are billed at $0.
  The connector now always sends an explicit `max_tokens` on the OpenRouter Decisions
  path (default 4096, clamped to Jev's documented `max_completion_tokens` of 28800,
  overridable per call via the new `max_tokens` tool argument or per deployment via
  `OPENROUTER_MAX_TOKENS` / `typesafe_openrouter_max_tokens`), grounded in the model's
  live endpoint metadata (32k context, no sampling parameters, $0 completion price).
  HTTP 402 now maps to a dedicated `INSUFFICIENT_CREDITS` error code with a hint that
  explains the precheck, `usage.cost` from OpenRouter responses is passed through, and
  the flat Decisions response envelope is verified against OpenRouter's published
  OpenAPI schema. `references/jev-decisions.md` documents the model's capabilities and
  what a 402 does and does not mean. Direct typesafe calls are unchanged (that API has
  no `max_tokens` parameter). `mcp_node/node-typesafe` 31->39 tests;
  `plugins/atlas/mcp/typesafe/server.mjs` rebundled.

### Added
- **The Jev connector has a pattern library, not just one question set.** 7.0.0
  shipped `typesafe` plus exactly one way to use it: four hardcoded code-quality
  questions on a diff. TypeSafe's published patterns and cookbooks describe a much
  larger vocabulary, and several of those patterns map onto problems atlas was
  already solving by hand. `references/jev-patterns.md` ports nine of them, each with
  when it applies, the question shape, what code does with the answers, and the atlas
  surface it belongs to: speculative fan-out, confidence-gated routing, composite
  scoring, intent routing, rank-then-verify shortlisting, hierarchical/beam search
  over Choice probabilities, self-consistency, structured criteria, and the
  autoresearch loop (framed as project-level tuning, explicitly not something an
  agent runs mid-task). `references/jev-decisions.md` is rewritten as the contract
  the patterns obey rather than as one recipe.
- **`scripts/jev_reduce.py`** (+ 27 tests), the deterministic half of every pattern:
  reads a `typesafe_decide` result on stdin and emits normalized scores, confidence
  bands, tripped thresholds, and an optional weighted composite. TypeSafe's design
  premise is that the model judges and code does the arithmetic; an agent doing that
  arithmetic in prose is where it goes wrong. `--standard` applies the four
  code-quality thresholds, `--weights` composes dimensions with weights that live in
  atlas rather than in the question. It exits non-zero only on malformed input - a
  terrible score still exits 0, because Jev never blocks anything in atlas.
- **Batching is now a house rule, not an aside.** TypeSafe's own measurement of 13
  questions over one document found one batched call 12.2x cheaper and 10.0x faster
  than one call per question, with no change in the answers, because questions are
  evaluated independently and in parallel. The contract now says: one call, every
  question you might need, up to the 20-question cap, including speculative ones you
  will filter out in code. Chaining two calls to refine an answer is called out as
  the anti-pattern it is.
- **Jev patterns wired into the surfaces that have the matching problem**, each
  naming its pattern rather than pointing vaguely at the reference: `explorer` (rank
  candidate files before reading, with an abstain gate), `implementer` and `verifier`
  (standard set reduced through `jev_reduce.py`), `atlas-orchestrate` (typed intent
  routing onto the squad, acted on only at confidence >= 0.7), `atlas-debug` (fan out
  over competing root-cause hypotheses in one call before chasing any),
  `atlas-refactor` and `atlas-audit` (composite scoring), and `/atlas menu <need>`
  (rank-then-verify over the skill roster, where recommending nothing is a valid
  outcome). All remain additive and optional: with no provider configured every one
  of them is skipped silently.
- **`test-mcp-tools.mjs` exists.** `AGENTS.md:95` has made
  `node test-mcp-tools.mjs <svc>` a mandatory propagation check ("Boot test passes
  without tool-count regression") and `AGENTS.md:77` lists the harness as part of
  the product surface; `.gitignore:154` carried a `!test-mcp-tools.mjs` negation to
  keep it tracked. The file itself had never been written, so every connector change
  to date satisfied that gate by being unable to run it. It is now 416 lines of
  stdlib-only Node that boots each shipped bundle at
  `plugins/atlas/mcp/<name>/server.mjs` over MCP stdio with placeholder credentials
  in a from-scratch child env (`PATH`/`HOME` only, `ATLAS_ENV_FILE` pointed at a
  nonexistent path), so no vendor secret in the parent environment can reach a server
  and no probe can touch a live appliance. Four checks per connector: **BOOT**
  (`initialize` + `tools/list` answered), **FLOOR** (tool count has not regressed
  below the observed baseline recorded in the file), **AGREEMENT** (a description
  starting `DESTRUCTIVE:` or `VISIBLE-TO-OTHERS:` must carry `readOnlyHint: false`,
  and no tool may omit `readOnlyHint`), **SHAPE** (non-empty description, object
  `inputSchema`). `node test-mcp-tools.mjs` probes all, `<svc>` probes one, `--list`
  prints known names, an unknown name exits 2. Current run: exit 0, PASS, 348 tools
  across 11 probed connectors, 0 safety-signal mismatches. `falcon` reports SKIP (it
  is the Python connector and ships no `server.mjs`); `blumira` reports
  `GATED (2 tools)` because its remaining tools register only behind a
  `blumira_navigate` domain step, recorded as gated rather than as a clean pass on 2
  tools.
- **A fourth annotation class for a tool that issues credentials.**
  `CREDENTIAL_ISSUING_ANNOTATIONS` / `credentialIssuingTool()`
  (`mcp_servers/panos-mcp/src/annotate-tool.ts:62-67`,
  `src/domains/_helpers.ts:105`) exists because neither existing class was honest
  about `panos_keygen`: read-only would advertise a call that hands back credential
  material as safe to run unattended, and destructive would overstate a call that
  destroys nothing. Flags: `readOnlyHint: false` (issuance is a real side effect),
  `destructiveHint: false` (nothing on the appliance is destroyed),
  `idempotentHint: true` (PAN-OS returns the same key for the same credentials),
  `openWorldHint: true`. No `DESTRUCTIVE:` prefix - it is not destructive, and its
  description already warns that the key lands in the transcript. panos now reports
  `read=26, mutating=32, unprefixed-mutating=2` (`panos_op`, `panos_keygen`) = 60,
  and the boot probe's former one-name allowlist is now a name -> exact-four-flags
  pin for both, so a pinned name cannot drift on its other flags.
- **The connector safety-signal contract is written down** at
  `docs/standards/connector-safety-signals.md`: the description marker is
  authoritative, prose and annotations come from one decision per tool, an
  unclassified tool fails closed to mutating, the four annotation classes with their
  flag values and reasoning, and the known limitation that AGREEMENT only catches
  disagreement.
- **The PAN-OS connector is live-validated.** `panos` shipped in 6.x without ever
  having reached hardware. It has now been driven against a real PA-460 on PAN-OS
  11.1.13-h6 - a standalone firewall, `multi-vsys: off`, serving its self-signed
  factory certificate - through the shipped bundle exactly as
  `plugins/atlas/.mcp.json` launches it (`node --import mcp/_env/load.mjs
  mcp/panos/server.mjs`), not through `dist/` and not by calling the client library
  directly. `tools/list` returned 60 tools and 14 of 14 read-only steps passed,
  including `panos_config_complete`, which is the grounding tool every write-tool
  description depends on. The HTTP-200-with-`status="error"` path the whole design
  is built around is now confirmed on real firmware rather than on captured
  fixtures. Redacted evidence:
  `.atlas/evidence/2026-09-17-panos-live-validation.md`.
- **A single PAN-OS error surface**, `mcp_servers/panos-mcp/src/utils/panos-error.ts`:
  vendor code -> vendor meaning -> failure class -> canonical error code -> hint,
  carrying the appliance's own `<msg>` (or the REST half's JSON `message`) through to
  the caller. 30 call sites across the ten domain modules, plus one in
  `src/server.ts`, report through it, and `src/domains/_helpers.ts` deliberately
  does not re-export the generic `toolErrorFromCatch`, so no domain can fall back
  to a classifier that cannot read a `PanosApiError`.
- Vendor error codes 6, 7, 16, 17, 18 and 22 are now written down with the failure
  class each maps to, from Palo Alto's published XML API error-code table, in
  `docs/architecture/panos-connector-design.md`.

### Fixed
- **A Jev threshold that could never fire.** `references/jev-decisions.md` gated every
  answer in the standard set on `confidence < 0.5`, including `duplication`, which is
  a Noul. A `NoulAnswer` is `{type, noul}` and carries no `confidence` and no
  `probabilities` (`mcp_node/node-typesafe/src/types.ts:58-61`; TypeSafe's confidence
  doc says so outright). The rule was unsatisfiable for a quarter of the set, so in
  practice it was either skipped or the number was invented. A Noul is now
  thresholded on distance from 0.5, which is the only uncertainty signal it has, and
  `jev_reduce.py` refuses to emit a confidence band for one so the mistake cannot be
  made again in prose.
- **Thresholds compared raw Score values to constants.** `type_safety.score < 1.0`
  reads as "weakly typed" against the shipped 3-level rubric and as "barely off the
  floor" against a 10-level one, so editing a rubric silently changed what every
  threshold meant. All thresholds are now expressed against the normalized value
  (`score / (levels - 1)`), per TypeSafe's own convention, and normalization is
  stated as a house rule rather than left to each caller.
- **The connector's types forbade structured criteria that the API accepts.**
  `docs.typesafe.ai/primitives/advanced.md` documents that Choice option
  descriptions, Score level descriptions, and Noul `true`/`false` all accept a
  string, object, array, or null - Jev is trained to read structure, and flattening a
  schema or taxonomy into a prose template loses the labels that disambiguate the
  question. `node-typesafe` allowed structured `instructions` but pinned criteria to
  strings (`Record<string, string | null>`, `string[]`, `{true?: string}`). The
  runtime validator never enforced that, so structured criteria already worked on the
  wire; the types and the tool description - the only schema an agent actually reads
  - were what said otherwise. Widened to a shared `CriteriaEntry`, with
  `typesafe_decide`'s description and validator messages updated to match, and
  `plugins/atlas/mcp/typesafe/server.mjs` rebundled.
- **A destructive NinjaOne tool advertised itself as safe to run unattended.**
  `ninjaone_devices_service_control` - "DESTRUCTIVE: Start, stop, pause, or restart
  a Windows service on a device (POST
  /v2/device/{id}/windows-service/{serviceId}/control). Stopping a service can take
  a production application offline" - shipped `readOnlyHint: true`.
  `readOnlyHint` is the flag a client reads to decide it may run a tool without
  asking the operator, so the prose warned a human while the machine-readable half
  invited exactly the unattended execution the prose warns about. Found by the first
  run of `test-mcp-tools.mjs`, which is the check whose absence let it ship.
- **Nine connectors inferred annotations from the tool's name, defaulting to "read".**
  auvik, blumira, cipp, kaseya-spanning-backup, knowbe4, ninjaone, paylocity,
  threatlocker and vanta each ran a regex classifier over the tool *name* and
  returned `"read"` for any name no table matched. `service_control` matched nothing
  (`DESTRUCTIVE_PATTERNS` carries `restart`, `reboot`, `reset`, `delete`, but no
  `control`), so a tool that can take production offline was classified as a read;
  the other eight connectors' mutating tools passed only because their names happened
  to match a pattern. A default of "read" fails toward unattended execution. Fixed in
  all nine plus the `mcp_servers/_shared/annotate-tool.ts` master they were copied
  from: the `DESTRUCTIVE:` / `VISIBLE-TO-OTHERS:` description marker is authoritative,
  `classifyTool()` now returns `ToolClass | undefined` with no default, an unmatched
  name fails closed to mutating and is named on stderr (stdout is the JSON-RPC
  channel), and 25 names that name-matching got wrong or never matched are declared
  explicitly in per-connector `CLASS_OVERRIDES` tables (auvik 6, blumira 2, knowbe4 7,
  ninjaone 9, threatlocker 1). Fleet safety-signal mismatches 1 -> 0.
- **`panos_keygen` was annotated read-only while minting an API key into the
  transcript.** Found by asking what AGREEMENT *cannot* catch: it compares prose
  against annotations, so it only ever catches disagreement, and a connector that
  marks nothing mutating passes vacuously. `.atlas/.run/vacuous-check.mjs` probes the
  blind spot from the other side - tools that look like writes while carrying
  `readOnlyHint: true` and no effect marker - and is a heuristic that produces
  candidates, not verdicts. Three of its four candidates were false positives
  (`ninjaone_queries_run` is a GET, `ninjaone_devices_os_patch_installs` is GET patch
  history, `threatlocker_organizations_for_move_computers` lists organizations);
  `panos_keygen` was real and now carries the credential-issuing class above. The
  harness names that blind spot in its own output rather than hiding it: a connector
  with no prose effect markers reads
  `ok (no prose effect markers - agreement check vacuous here)`, never a bare `ok`
  (`test-mcp-tools.mjs:302`).
- **XML numeric coercion destroyed identifiers. This is the load-bearing find.**
  `fast-xml-parser` ran with its default value parsing, so
  `<serial>023009014025</serial>` parsed as the *number* `23009014025` - leading
  zero gone. Every Panorama-routed call addresses a firewall by `target=<serial>`,
  so a serial read from the appliance and handed straight back as `target` would
  have addressed nothing; `av-version` and `family` were coerced the same way.
  Fixed with `parseTagValue: false` and `parseAttributeValue: false` in
  `mcp_node/node-panos/src/xml.ts`, plus three failing-first regression guards
  (`mcp_node/node-panos` goes from 6 to 9 tests). Live proof: `panos_version` now
  returns the serial as a string with its leading zero intact. A mock-only suite
  could not have caught this, because a fixture author writes the serial they
  already expect to read back.
- **Errors blamed credentials for failures that were not credential failures.**
  `panos_devices_list` returned PAN-OS code 17 with the hint "Check PANOS_HOST and
  PANOS_API_KEY are set correctly" - in a session where thirteen other calls
  succeeded on those same credentials. `show devices` is Panorama-only, so on a
  standalone firewall code 17 is a topology fact. It now answers
  `UNSUPPORTED_COMMAND` and explains that. The general rule is now contract in the
  design doc: only the credential failure class may name `PANOS_API_KEY` or
  `panos_keygen`, and every other class states that the request authenticated
  successfully.
- **The appliance's own explanation was being discarded.** A bad xpath produced a
  bare "PAN-OS API error". Root cause: `PanosApiError` carries `httpStatus`, not
  `.status`, so the shared classifier fell through to its plain-`Error` branch and
  dropped `responseText` - which is exactly where PAN-OS puts `<msg>`. The same
  failure now reads `PAN-OS returned status="error" with no error code - No such
  node`.
- **Log-query and report job ids are a separate namespace from the job table.**
  `panos_logs_query` and `panos_report_*` return ids that are not in
  `<show><jobs>`: `panos_job_status` on one answers code 7, and so does a
  hand-built `<show><jobs><id>NNN</id></jobs></show>`, which is what proves the
  behavior is PAN-OS's and not bad command construction. `panos_job_status` on a
  commit job is unaffected and returned `FIN`/100/`OK` live. Tool descriptions now
  route a log id to `panos_logs_retrieve` and a report id to `panos_report_get`,
  and both job tools state that they only see job-table jobs.
- **`panos_status` echoed a prefix of the API key** into the transcript. It now
  reports the key as `configured (<n> chars)`, and the boot probe fails if any
  6-or-more-character prefix of the configured key appears anywhere in that output.
- **Mutating PAN-OS tools advertised themselves as safe to auto-run.** Tool
  annotations were inferred from the tool's *name* by a regex classifier that
  defaulted to "read" for anything it failed to match, so mutating tools -
  `panos_commit` and `panos_software_install` among those the deleted code's own
  comment names - shipped `readOnlyHint: true`, the flag a client uses to decide
  it may run something without asking, while their own descriptions said
  `DESTRUCTIVE`. The prose and the machine-readable flags disagreed, and the
  flags are the half a client acts on. Name-pattern classification
  (`classifyTool` and its regex tables) is deleted. A tool now declares its
  effect class once, at its declaration site, through `readOnlyTool()` /
  `destructiveTool()` / `unknownEffectTool()` in `src/domains/_helpers.ts`, and
  that one decision sets both the `DESTRUCTIVE: ` prefix and the annotations, so
  the two cannot drift again. An unclassified tool fails closed - annotated
  mutating, never read-only - and `annotate()` names it on stderr
  (`src/annotate-tool.ts:51-65`; stdout is the JSON-RPC channel). The split is 27
  read / 32 mutating / 1 passthrough = 60, `panos_op` being the passthrough:
  arbitrary `<cmd>` XML, so it takes the mutating annotations but keeps its own
  unprefixed description, which already spells out the hazard in full. Tool
  counts are unchanged (60 with a key, 32 `DESTRUCTIVE:`-prefixed, 2 with no
  credentials, 3 in the bootstrap state). Mutating tools also drop
  `idempotentHint` from true to false: a second commit pushes whatever landed in
  the candidate config meanwhile, and a second install or reboot takes the box
  down again, so a retry is not free.

### Notes
- `mcp_servers/panos-mcp` is `0.2.0`: the error text, several tool descriptions,
  and `panos_status` output are all user-visible and all changed, with no tool
  removed or renamed.
- **Mutating tools remain UNVERIFIED against hardware.** Config
  set/edit/delete/rename/clone/move/override, every REST create/update/delete,
  commit, commit_all, content/software download and install, system reboot,
  certificate generate/renew/revoke/import, and GlobalProtect disconnect were
  deliberately never called: the appliance is the user's live production firewall,
  the user was away from keyboard, and the safety contract requires approval at the
  point of risk for each of those. Their request shapes are grounded in the vendor
  collection and docs, which is not the same as proven.

## [7.0.0] - 2026-09-22

### Added
- **TypeSafe (Jev) connector (`typesafe`), the thirteenth bundled connector.**
  `mcp_node/node-typesafe` (typed client) + `mcp_servers/typesafe-mcp` (three
  flat tools: `typesafe_status`, `typesafe_decide`, `typesafe_list_models`) +
  `plugins/atlas/mcp/typesafe/server.mjs` (atlas bundle). Wraps TypeSafe AI's
  Jev System One model - a judgment primitive, not a chat/coding-agent LLM -
  which answers typed noul/choice/score questions against a caller-supplied
  state and returns typed answers with probabilities, never free text.
- **Dual-provider design: direct (`console.typesafe.ai`, `TYPESAFE_API_KEY`)
  and OpenRouter (`openrouter.ai`, `OPENROUTER_API_KEY`), auto-resolved from
  whichever credential is configured.** This is deliberate, not incidental:
  the motivating case is `console.typesafe.ai` being temporarily
  inaccessible while only an OpenRouter key is available, and OpenRouter had
  to work as a fully supported standalone path rather than a degraded
  fallback. `TypeSafeClient.resolveProvider()` (`mcp_node/node-typesafe/src/client.ts`)
  prefers an explicit `TYPESAFE_PROVIDER` setting, then `TYPESAFE_API_KEY`,
  then `OPENROUTER_API_KEY`, and fails with `MISSING_CREDENTIALS` naming
  both env vars by name when neither is set - never a generic "not
  configured" that leaves the OpenRouter path undiscoverable.
- **No navigate/domain-gating step.** Every other multi-tool connector here
  groups tools behind a `*_navigate` discovery tool because it exposes
  dozens of tools across several resource domains; typesafe has exactly
  three tools and one resource concept, so all three are listed up front in
  every credential state (see `docs/typesafe-connector-design.md`).
- **OpenRouter response normalization is documented as best-effort, not
  verified.** OpenRouter's own SDK wraps the Decisions call and exposes a
  parsed `decision.answers`, but the raw HTTP JSON envelope - flat
  `{model,answers,usage}` or nested under `decision` - is not spelled out
  verbatim in the fetched docs. `systemOneOpenRouter` accepts either shape
  defensively, flagged at the call site and in
  `docs/typesafe-connector-design.md` for re-verification once
  `console.typesafe.ai` access is restored or a real OpenRouter Jev call is
  made. No `TYPESAFE_API_KEY` or `OPENROUTER_API_KEY` was available while
  building this connector, so this and every live-vendor-response claim is
  UNVERIFIED - needs live-credential retest.
- **Jev wired into atlas's own decision-making**, not left as an idle
  connector. `plugins/atlas/references/jev-decisions.md` is the single
  canonical question set (type-safety, duplication, simplicity, frailty -
  Score/Noul questions with thresholds, centralized per TypeSafe's own
  guidance to keep constants in one reviewable place) that five consumers
  now point at instead of duplicating: `implementer` (self-checks the
  finished diff before the gate run), `verifier` (corroborates code-quality
  claims alongside its own reproduction, never overriding it),
  `explorer` (Choice-ranks duplicate candidate files before reading them),
  `atlas-refactor` (before/after dedup/simplicity/frailty signal alongside
  the behavior-preservation test), and `atlas-audit`'s SOLID/DRY/KISS
  dimension (folds Jev scores into findings, still gated by the mandatory
  adversarial verifier pass). Every use is additive and silently skipped
  when the typesafe MCP tools are unconfigured - never a hard gate, never a
  substitute for the agent's own verification.
- Major version bump (6.5.0 -> 7.0.0): this release changes how every core
  atlas agent makes decisions, not just the connector surface, hence a major
  rather than minor bump.

## [6.4.0] - 2026-09-17

### Removed
- **The ATLAS statusline segment is gone, not relocated.** It existed to put the
  durable todo board at the prompt input. Claude Code renders `statusLine`
  *below* the prompt input, and what was asked for was the list *above* it, so
  the segment could never satisfy its own requirement. That fact was never
  checked, and three releases went into its plumbing instead: `5.27.2` rebuilt
  it as a real list after the one-line counter was rejected, `6.0.1` promoted it
  to "the plan surface" and took a major bump for it, `6.0.2` found the
  documented wiring drained its own stdin. Deleted:
  `scripts/atlas_statusline.py`, `scripts/test_atlas_statusline.py`, the
  `~/.atlas/atlas_statusline.py` shim sync in `hooks/session_boot.py`, the
  `StatuslineContract` cases and
  `DocsMatchCodeContract.test_readme_statusline_snippet_captures_stdin` in
  `hooks/test_atlas_contract.py`, the README section with its `statusLine` JSON
  snippet, and the output-style paragraph claiming the segment was what the user
  reads. The `ATLAS_STATUSLINE` switch is gone with it - there is nothing left to
  switch off.

### Notes
- The durable board is untouched and remains the plan record:
  `<project>/.atlas/.run/todos.json`, `scripts/atlas_todo.py`,
  `hooks/todo_capture.py`, and the dashboard Work tab all behave exactly as in
  6.3.0. The surface the orchestrator owes the user is the one-line `LEDGER`
  under the status header, as the output style already required.
- **No replacement above-the-input surface ships in this release.** Claude Code
  documents no way to pin content above the prompt input, so atlas claims none
  rather than shipping another segment that renders in the wrong place.
- The user's own `statusLine` config block and their
  `~/.atlas/atlas_statusline.py` shim were removed from their machine at their
  explicit request. That is outside plugin source and is recorded here only so
  both ends match.

## [6.3.0] - 2026-09-15

### Added
- **`lint_docs_names.py` became a fixer, not just a linter.** Three modes, no
  per-project configuration, so it applies to any repo atlas is used in:
  changed-files (gate condition (l)), `--all --structure` (whole tree plus
  missing durable `docs/` subfolders), and `--all --fix` (rename, then rewrite
  every reference). `--fix` never invents a date: it takes the one already
  embedded in the name -- the author's own claim about what the artifact is
  *about*, which beats whenever the file happened to be committed -- else the
  first-commit date, else the mtime. Renames go through `git mv` so history
  follows the file, and references are then rewritten tree-wide: the full path,
  the bare filename, and the bare stem, longest pattern first so a path is never
  corrupted by a name substitution. Markdown, code, and comments alike, because
  a rename that leaves dangling references has traded one defect for a worse
  one.
- **Automatic docs-structure repair at SessionStart.** `session_boot.py` creates
  any missing durable `docs/` subfolder so the curator always has somewhere to
  write. Deliberately auto-fix rather than gate-block: an empty
  scaffolder-owned directory is mechanical and safe, so spending a block (and a
  model turn) on it is pure friction. The opposite call still holds for anything
  needing judgement -- a file's name, a CHANGELOG entry -- which the completion
  gate blocks on. Gated on `docs/` already existing: onboarding a project that
  never asked for one belongs to atlas-setup, and boot emits a one-line notice
  instead of scaffolding behind the user's back. Idempotent, fail-open,
  `ATLAS_DOCS_REPAIR=off`. The required set is imported from the scaffolder's
  own `DURABLE_ENTRIES`, so checker and creator cannot diverge; a contract test
  pins that. 4 permanent tests.

### Fixed
- **The fixer rewrote its own fixtures and inverted its own tests.** First real
  run of `--fix` edited `lint_docs_names.py` and `test_lint_docs_names.py`,
  which cite example artifact names as documentation and as fixtures: one
  assertion became `is_dated_name("<compliant name>") is False` and three of the
  tool's own tests failed. The rewriter now excludes its own source and tests by
  name. A fixer must never rewrite its own definition of the thing it fixes.
  1 permanent regression test.
- **Boot's new notice no longer collides with the dependency-gap contract.** The
  first draft prefixed it `Setup gap:`, which is reserved for a missing
  dependency and is asserted absent by an existing test when all deps are
  present. Renamed to `docs SSOT absent:`.

### Changed
- **Gate condition (m) was written, measured, and removed.** A hard block on
  missing `docs/` subfolders failed 67 existing gate tests: every fixture builds
  a bare `docs/` dir, and any project with a minimal tree would have been wedged
  on its first Stop. Blocking is the wrong lever for a defect whose fix is
  `mkdir`. Replaced with the SessionStart auto-repair above; the gate stays at
  twelve conditions.

### Notes
- Repo migration completed: the three frozen audit hubs are now date-first
  (`docs/audits/2026-06-29_atlas-cohesion`, `2026-07-07_atlas-harden`,
  `2026-07-17_atlas-audit`), migrated with `--all --fix`. 3 renames, references
  rewritten in 12 files, and **0** occurrences of any old name remain outside
  the tool's own fixtures. A whole-tree recheck reports `docs structure OK` and
  `docs naming OK (47 path(s) checked, whole tree)`.
- Reference rewriting deliberately includes the CHANGELOGs. Keeping a link
  resolvable was judged more valuable than preserving the exact historical
  spelling of a path, and every rewritten file is listed in the command's
  output so the change is auditable.

## [6.2.0] - 2026-09-15

### Added
- **`scripts/lint_docs_names.py`: dated records must be date-first (gate
  condition (l)).** Nothing enforced the naming convention, and the convention
  itself had drifted in three directions at once: `docs-ssot.md` specified bare
  `<task-slug>.md` for plans while the scaffolded `templates/plans/README.md`
  specified `<YYYY-MM-DD>-<slug>.md`; audits were specified date-LAST
  (`atlas-<scope>-<YYYY-MM-DD>/`); and `templates/decisions/README.md` and
  `templates/specs/README.md` specified undated `<slug>.md` /
  `<feature>-spec.md`. The result was a tree where leading sequence numbers
  (`00-MASTER-...`) and trailing dates sorted by subject instead of by time, so
  the order of a plan set was unreadable. The linter splits the tree in two on
  purpose: **dated** directories (plans, specs, lessons, decisions, audits, plus
  `.atlas/` findings/decisions/audits/evidence) hold one artifact per event and
  must be `<YYYY-MM-DD>-<slug>`; **living** directories (architecture, features,
  wiki) are bare slugs because they are revised in place, so a date would lie. A
  sequence number is still allowed *after* the date, which is how a same-day
  ordered set keeps its order. Only the immediate child of a dated directory is
  judged, so an audit hub's own subtree is its own business. Condition (l) is
  run-scoped via git and fail-open: historical names nobody is touching never
  wedge a run. 19 permanent tests.
- **Automatic inventory-count verification.** `DocsMatchCodeContract` verified
  that the README lists every wired hook but never that any *count* was true, so
  a skill or agent added without touching the manifests left atlas advertising a
  wrong number. Three tests now derive skills/agents/hook-programs/bindings from
  disk and `hooks.json` and assert `plugin.json`, the plugin `README.md`, and
  `marketplace.json` all match. Current values 21/12/15/19 are correct today;
  from now on drift fails instead of rotting. 3 permanent tests.

### Changed
- **Condition (f) requires `docs/CHANGELOG.md`, not merely "some doc".**
  `docs_drift()` returned "no drift" the moment ANY `docs/` path appeared in the
  diff, so a one-line edit to a `docs/architecture/` scratch file satisfied the
  docs-current gate permanently while the CHANGELOG, the ROADMAP and the README
  all rotted. The check needs to know whether the *record of this change* was
  written, and `docs-ssot.md` already names the CHANGELOG for exactly that
  ("Before any change is called done: CHANGELOG updated"). A docs-only run is
  still never drift. Verified both directions live: a run shipping `src/app.py`
  plus `docs/architecture/notes.md` now blocks on (f) where it previously
  passed, and passes once the CHANGELOG is in the diff. 3 permanent tests; all
  5 pre-existing `docs_drift` tests still pass unchanged.
- **Naming convention corrected at the source.** `docs-ssot.md` now states the
  dated/living split explicitly and specifies date-first for plans, specs,
  lessons, decisions and audits (audits moved from
  `atlas-<scope>-<YYYY-MM-DD>/` to `<YYYY-MM-DD>-atlas-<scope>/`).
  `templates/decisions/README.md` and `templates/specs/README.md` were corrected
  to match, so newly scaffolded projects no longer inherit the contradiction.

### Notes
- Repo migration: `docs/plans/*` and `docs/decisions/*` were renamed date-first
  with `git mv`, dates taken from each file's first commit rather than invented
  (`2026-06-23_00-master-consolidation.md`, etc. -- the `00`-`05` series keeps
  its order after the date). The three frozen `docs/audits/<scope>-<date>/` hubs
  were deliberately left alone: they carry many internal cross-references and
  renaming an archived audit record rewrites history for no gain. Condition (l)
  is run-scoped precisely so they never block.
- **Not fixed, because a hook cannot do it.** Hooks are shell programs: they can
  advise or block, but they cannot dispatch a subagent or author prose.
  `atlas:docs-curator` appears in `completion_gate.py`, `docs_drift_watch.py`
  and `session_boot.py` only as a *string in a message* -- there is no code path
  that invokes it. "Automatic docs maintenance" has always meant "the gate
  blocks and the model is told to dispatch". What is now genuinely automatic is
  the *verification*: (f) catches an unwritten record, (l) catches a misnamed
  one, and the contract tests catch a false count.

## [6.1.0] - 2026-09-15

### Added
- **The todo list is mandatory, not advisory: completion gate condition (k).**
  Condition (i) only ever enforced *draining* a list, and said so in its own
  docstring ("enforces DRAINING a list, not creating one"). An absent list has
  zero open items, so a run that never planned anything satisfied (i)
  trivially - which is exactly how orchestration ran with no todo state at all
  while every surface (widget, statusline, board, dashboard) was wired
  correctly and simply had nothing to show. (k) blocks a code-shipping run when
  NO plan surface ever carried a single item: no transcript `TodoWrite` call, no
  non-manual board item for this session, no `LEDGER` line. Manual board items
  are a human's notes and never satisfy it, the same rule (i) already used.
  Scoped to code-shipping runs and fail-open on every surface, so a read-only
  answer still needs no plan and an unreadable transcript never manufactures a
  block. `_open_todos` was refactored onto a new `_latest_transcript_todos`
  helper so "drained a list" and "never made one" are finally distinguishable,
  and `_has_ledger_line` reads the ledger's *presence* rather than its
  arithmetic (a drained `3/3` still proves a plan existed). 6 permanent tests.
- **Unbounded and multi-task dispatches are denied (dispatch tripwire).**
  `subagent-kit.md` has defined the dispatch spec for versions - GOAL,
  DELIVERABLE, SUCCESS CRITERIA, OUT OF SCOPE, STOP CONDITIONS - and nothing
  checked it, so a dispatch could carry no finish line at all. That is the
  shape that produced 30-60 minute subagent sessions: an agent with no
  DELIVERABLE or SUCCESS CRITERIA has nothing to stop at, no OUT OF SCOPE so it
  wanders into neighbouring code, and no STOP CONDITIONS so it pushes through a
  blocker instead of reporting back. `_unbounded_dispatch` now denies an
  `atlas:*` dispatch missing any of the five blocks, naming exactly which are
  absent, and separately denies one carrying more than a single line-anchored
  `GOAL:` - a whole wave compressed into one context is the orchestrator's own
  sprawl moved a level down, not delegation. Both ride the existing
  `ATLAS_TRIPWIRE_HARD=off` kill switch and skip forks and non-`atlas:*` agents,
  which carry their own contracts. 2 permanent tests.

### Fixed
- **`atlas_todo.mirror` wiped other sessions' items.** It rebuilt the board as
  `manual + fresh`, dropping every non-manual item belonging to a different
  `session_id`. Concurrent terminals share one project board (the dashboard
  says so explicitly), so one session's `TodoWrite` mirror silently destroyed a
  parallel run's plan and any work carried in from a previous session. Now
  `manual + others + fresh`. Caught by the new (k) fixtures, which seeded a
  plan and then watched an unrelated `sess-other` mirror delete it.
  1 permanent test.

### Notes
- Fixture-level, not assertion-level: every pre-existing gate test that
  asserted "no block" while isolating another condition now seeds a plan via a
  shared `_seed_plan` helper. A test that would have been re-pinned to the new
  text instead keeps testing the condition it names.
- `hooks/test_atlas_contract.py::InstalledParityContract` fails until the
  plugin is reinstalled from the marketplace: it compares this tree's hook
  files against the installed copy, and hook source moved. Reinstall clears it;
  hot-copying into the install cache is a process defect, not a fix.

## [6.0.2] - 2026-09-15

### Fixed
- **The documented statusline wiring drained its own payload.** 6.0.1 told users
  to add `printf '%s' "$input" | python3 "$HOME/.atlas/atlas_statusline.py"` to
  `statusLine` without saying where `$input` comes from. Claude Code pipes the
  status JSON to the command once, and a first segment that reads stdin (the
  usual `input=$(cat)` at the top of a statusline script) drains it, so the
  renderer received an empty payload, exited 0 by design, and printed nothing.
  Confirmed on a live board: wired per the old text, `statusLine` rendered no
  ATLAS block with four items on the board; capturing the payload once in the
  `statusLine` command and piping a copy to each segment rendered
  `✓ ATLAS Todos 4/4` with all four items. The README now gives the complete
  `statusLine` snippet, names the single-use-stdin trap, and shows how to test
  the renderer directly. A new contract test
  (`DocsMatchCodeContract.test_readme_statusline_snippet_captures_stdin`) fails
  if the README's wiring loses `input=$(cat)`.

### Notes
- Documentation and test only. `atlas_statusline.py`, `todo_capture.py`, and
  `atlas_todo.py` are unchanged: the board mirror and the renderer were both
  correct, only the instructions for connecting them were not.

## [6.0.1] - 2026-09-15

### Changed
- **The statusline is now the plan surface, not a convenience.** 5.27.2 blamed
  the invisible todo list on gated model families and pointed at
  `CLAUDE_CODE_ENABLE_TODO_TOOLS=1`. That is true and insufficient: with both
  `CLAUDE_CODE_ENABLE_TODO_TOOLS=true` and `ENABLE_TOOL_SEARCH=true` set, this
  session observed `TodoWrite` present but *deferred* behind `ToolSearch` (the
  model has to fetch its schema before it can call it), and the user confirmed
  that a `TodoWrite` call which did run drew nothing, because the widget renders
  inline with the tool call and focus mode hides tool calls. Three independent
  conditions, only one of which an env var clears. The docstring, the README
  section, and the output style now say so, and the output style additionally
  tells the orchestrator to open with `ToolSearch("select:TodoWrite")` rather
  than concluding the tool is absent, and never to treat a `TodoWrite` call as
  having communicated anything to the user.

### Notes
- Major bump because the statusline block in `statusLine` moves from optional
  garnish to the documented way the plan reaches the user. Behavior of
  `atlas_statusline.py` itself is unchanged from 5.27.2: same list format, same
  8-item cap, same fail-open, same `ATLAS_STATUSLINE=off`.

## [5.27.2] - 2026-09-09

### Changed
- **The statusline segment is a todo list, not a counter:** the user rejected
  the 5.27.0 one-line counter on two grounds - it is not a todo list, and it
  looked bad. `atlas_statusline.py` now renders the board as a compact list: a
  `⎇ ATLAS Todos n/m done` header (green `✓` variant when everything is
  complete), then one line per item (`✓` completed in green, `❯` in progress in
  cyan, `○` pending dim), capped at 8 items with a `+ N more` line. Session
  items first, whole-board fallback, fail-open, `ATLAS_STATUSLINE=off`, all
  unchanged. 9 renderer tests; the shim and README describe the list format.
- **Corrects the 5.27.0 root cause:** the docs verdict
  (`S-todowrite-auto-mode-verdict`) proves `auto` permission mode does not drop
  `TodoWrite`; gated model families (Opus 4.8+/Sonnet 5/Fable 5+) do, unless
  `CLAUDE_CODE_ENABLE_TODO_TOOLS=1`. Docs, output style, and docstrings now
  attribute the tool's absence to the model gate and name the env var.

## [5.27.1] - 2026-09-09

### Fixed
- **Orchestration sentinel stays at the project root:** the advisory
  `atlas-orchestrate.active` sentinel was written at the hook payload's raw cwd,
  so a session opened inside a subdirectory of product source grew its own
  `.atlas/.run/` tree there (the exact contamination the 5.26.0 release purged),
  and that stray `.atlas` marker then made `find_root()` stop short, sending
  `atlas_todo.py set` boards into the wrong tree. The sentinel writer now walks
  up to the nearest project marker (.git, .atlas, docs) first, same markers the
  rest of the system uses. Caught by the 5.27.0 live-install test pass;
  2 permanent tests in `test_atlas_db.py`.

## [5.27.0] - 2026-09-09

### Added
- **ATLAS statusline segment:** `scripts/atlas_statusline.py` renders the durable
  todo board as a static ATLAS-branded line at the prompt input (counts, current
  item, remaining), where output scrolls past it. The native todo widget only
  renders when `TodoWrite` runs, and the `auto` permission mode drops `TodoWrite`
  entirely, so the board - not the widget - is the plan surface. The current
  session's items render first with a whole-board fallback (carried-over work
  still shows); missing or unreadable boards print nothing (fail-open);
  `ATLAS_STATUSLINE=off` disables. `session_boot.py` copies the self-contained
  script to `~/.atlas/atlas_statusline.py` so the statusline command can call a
  stable path that survives plugin reinstalls. 7 renderer tests plus 3
  `StatuslineContract` cases in the atlas contract suite.
- **Tripwire deny tier is subagent-safe:** the PreToolUse deny tier in
  `dispatch_tripwire.py` now skips dispatched subagents (`_in_subagent` via
  transcript_path). The tier polices the orchestrator's own inline drift; a
  subagent's Read/Edit/Write is the delegated work, and its payload can carry the
  parent's flagged session_id. `SubagentDenyTierSkipTest` covers it.

## [5.26.0] - 2026-09-09

### Added
- **Durable todo board** (`<project>/.atlas/.run/todos.json`): every `TodoWrite`
  call is mirrored by the new `hooks/todo_capture.py` (`ATLAS_TODO=off` disables),
  so the session plan survives the transcript and is visible to the dashboard Work
  tab, claimable by parallel subagents via `scripts/atlas_todo.py`
  (`list/set/add/claim/complete/counts`), and carried into the next session by
  `session_boot.py`.
- **Drain fallback in the completion gate:** when the transcript's `TodoWrite`
  count is unavailable or drained, `completion_gate.py` consults the durable board
  (same session, non-manual items) and then the `LEDGER | n/m` line the
  orchestrator emits in auto mode, so a run cannot claim done with open todos under
  any permission mode.
- **Dashboard Work and Agents tabs:** `/api/todo` (add/claim/complete/reopen/
  remove), `/api/agents` (same-name overrides under `<project>/.claude/agents/`,
  frontmatter required, safe names only), and `/api/memory` (shared memory
  snapshot). Save writes the override; Reset restores plugin source.
- **Todo board contracts:** 6 permanent `TodoBoardContract` tests in
  `hooks/test_atlas_contract.py` guard the capture wiring, gate fallback, session
  carry-over, subagent claim protocol, and dashboard endpoints; 9 `WorkBoardApiTest`
  cases cover the live HTTP surface.

## [5.25.0] - 2026-09-04

### Fixed
- **ATLAS | status headers vanishing:** Claude Code lets an explicit user
  `settings.json` `outputStyle` (e.g. `concise`) beat plugin `force-for-plugin`.
  SessionStart now always injects the status-header + loop + DISPATCH color contract,
  warns in `systemMessage` when the style is overridden, and `atlas_doctor` adds
  check `output-style`. atlas-setup install offers setting `outputStyle` to
  `Atlas Orchestrator`.
- **Docs noise hygiene:** docs-curator findings/archive naming is
  `<YYYY-MM-DD>-<slug>-<status>.md`; fixed one-off notes move to `.atlas/archive/`.

## [5.24.0] - 2026-09-04

### Added
- **Tool routing (serena / lean-ctx / claude-mem / context-mode / ponytail / fallow)** so
  atlas actually uses MCP symbol and context tools instead of Bash grep bloat:
  - `scripts/tool_routing.py` + `skills/atlas-orchestrate/references/tool-routing.md`
    (decision matrix, `TOOLSEARCH_BATCH`, compact `boot_lines()`).
  - SessionStart injects 3-6 routing lines (activate_project, lean-ctx, no Bash-first).
  - `discover_capabilities` recommends serena + lean-ctx on any code tree; catalog + install
    minimum bar include them; Orient/the-loop/operating-contract/output-style enforce order.
  - All 12 `agents/*.md` ToolSearch batches include `activate_project`, surgical edits,
    diagnostics, claude-mem search/timeline/get_observations.
  - Tripwire toolkit gap now requires ToolSearch **and** a named serena/lean-ctx token
    (not a decoy ToolSearch alone).

## [5.23.0] - 2026-09-04

### Added
- **Fallow tools integration** for JS/TS users of the atlas plugin (not a host-project install):
  - `hooks/fallow_gate.py` PreToolUse Bash gate: on agent `git commit`/`git push`, runs
    `fallow audit --format json --quiet --explain --gate-marker agent` and denies on
    `verdict: fail`. Fail-open when the fallow CLI is absent. `ATLAS_FALLOW=off` disables;
    `FALLOW_GATE_MIN_VERSION` (default `2.85.0`) matches upstream fallow semantics.
  - Wired in `hooks/hooks.json` alongside `bash_advisor` (14 programs / 18 bindings).
  - `discover_capabilities.py` detects `js_ts` and recommends fallow CLI, `fallow-mcp`,
    and `fallow-skills`.
  - Orchestrator docs: `skills/atlas-orchestrate/references/fallow-tools.md`, plus catalog,
    routing, hooks-automation, and atlas-setup install stages.
  - Dashboard behavior knob `ATLAS_FALLOW`; session boot reports fallow presence on JS/TS trees.

## 17.35.0 - 2026-11-21

## [5.22.0] - 2026-09-02

### Fixed
- Node MCP atlas bundles now inject `createRequire` so ESM self-contained builds no longer crash on dynamic `require` (auvik/cipp init failures).
- Progressive credential-gated tool disclosure verified unconfigured for all 11 connectors (status/navigate shell only).
- CIPP HTTP ListTools uses per-request gateway credentials when present; stdio remains env-gated to `cipp_status`.
- Rebuilt knowbe4/connectwise/auvik/cipp and remaining node connector bundles into `plugins/atlas/mcp/*/server.mjs`.
- **Falcon connector inert-by-default + `falcon_status`.** Missing or invalid
  CrowdStrike credentials no longer crash the MCP process. The server boots a
  4-tool diagnostic surface (`falcon_status`, connectivity, list modules/tools)
  and expands to the full catalog only after authentication succeeds. Setup
  docs and the connector E2E matrix now match the flat `mcp/<name>/` layout and
  all eleven connectors.


## 5.21.0
### Changed
- **ThreatLocker tools now work by name, not GUID** (threatlocker-mcp 1.4.0,
  node-threatlocker 1.1.0). Devices are addressed by hostname, approval
  requests by hostname plus a fragment of the file path, audit events by
  hostname, user, action (Permit/Deny), actionType, or path. Default output
  carries names only (hostname, user, OS, group, organization, mode, policy,
  application, file); GUIDs and hashes sit behind `full:true`. Every list
  starts with a one-line summary (`totalDevices`, `pendingApprovals`, time
  window) so "how many" is answered at the top. Enums are translated
  (approval status names, OS names). Ambiguous or unknown names fail closed
  with the candidate names instead of guessing.
- Every request body now matches the PortalAPI swagger DTOs. The old shared
  `buildSearchBody` sent only pagination fields, so approvals never sent
  `statusId` (500), audit never sent its dates (417) or the required
  `usenewsearch` header (500), and check-ins never sent `computerId`. Groups
  and organizations read the `{label, value}` dropdown shape the API returns.
- New: `threatlocker_computers_maintenance_modes`. Removed the elicitation
  prompts on list tools; lists default to page one with sensible filters
  (approvals: Pending; audit: last 24 hours).
- Tool names are unchanged; argument names changed (`search`, `group`, `mode`,
  `hostname`, `pathContains`, `status`, `hours`, `includeChildOrganizations`).

## 5.20.2
### Fixed
- ThreatLocker tokens are per instance (the letter in the portal URL), and every
  other instance answers the same 440 `TOKEN_REVOKED`. The connector's default
  base URL assumes instance `g`. `threatlocker_status` now probes instances
  `b` through `h` on a 440 and names the one that accepts the key with the exact
  `threatlocker_base_url` to set; the option description and `.env.example` say
  the `g` default is not universal. (threatlocker-mcp 1.3.2)
- Every ThreatLocker list tool returned `[]` once auth worked: the vendored
  `node-threatlocker` (now 1.0.4) expected an `items`/`data` envelope, but the
  PortalAPI `*GetByParameters` endpoints return a bare array with `totalRows` on
  each row. Arrays are unwrapped now; `approvals_pending_count` reads the bare
  number the API returns; `computers_list` summaries use the real field names
  (`computerId`, `hostname`, `group`, `action`, `totalRows`).

## 5.20.1
### Fixed
- **ThreatLocker connector** (`mcp/threatlocker/server.mjs`, rebuilt from
  `mcp_servers/threatlocker-mcp` 1.3.1): HTTP 440 `TOKEN_REVOKED` now maps to
  `FORBIDDEN` instead of `INVALID_ARGS`, and the hint explains that ThreatLocker
  returns 440 for any token it does not recognize (expired after the inactivity
  window, deleted, mistyped, or the organization Auth Key pasted in place of an
  API User token), with the steps to mint a new API User token. The connector
  wiring itself was verified against the ThreatLocker PortalAPI docs and is
  unchanged.
- `threatlocker_status` makes one authenticated call and reports `Auth check:
  OK` or `Auth check: FAILED HTTP 440 TOKEN_REVOKED: ...` (`isError: true`), so
  "configured" can no longer be read as "working". It also prints the first four
  characters of the loaded key so a stale launch-time credential is visible in
  one call.
- `mcp_servers/threatlocker-mcp/tsup.bundle.config.ts` is the reproducible
  recipe for the vendored bundle.

### Known
- The dashboard credentials form saves to settings.json `pluginConfigs` and the
  repo `.env`; sensitive userConfig (`threatlocker_api_key` is `sensitive: true`)
  is read by Claude Code from secure storage (Keychain `Claude Code-credentials`,
  `pluginSecrets`), and the installed plugin ships no `.env`. Enter sensitive
  values through the plugin configure prompt until the dashboard writes there.

## 5.20.0
### Added
- **CrowdStrike Falcon connector** (`falcon`), the eleventh bundled connector and
  the first Python one: CrowdStrike's `falcon-mcp` 0.18.0 source vendored into
  `mcp/falcon/` with no git remote, submodule, or upstream fetch. Launched as
  `uv run --project mcp/falcon python mcp/_env/load.py falcon_mcp.server`, so uv
  resolves the vendored `uv.lock` and the new Python env preloader applies the
  same precedence as `load.mjs` (`.env` beats `CFG_*`, empty or unexpanded values
  never promote). Four userConfig keys: `falcon_client_id`,
  `falcon_client_secret`, `falcon_base_url`, `falcon_member_cid`.
- `mcp/_env/load.py`: the Python twin of `load.mjs`. Empty-value suppression
  matters more here, because a blank `FALCON_BASE_URL` would otherwise beat the
  vendored server's own default in `os.environ.get(key, default)`.

### Changed
- Connector discovery, the dashboard connector list, and the dashboard Test
  button now recognize a Python connector (`mcp/<name>/pyproject.toml`) alongside
  a Node bundle (`mcp/<name>/server.mjs`), via the new
  `atlas_control.connector_entry()`.
- Connector count is eleven across `vendors.md`, `connectors.md`,
  `connector-config-flow.md` and `dashboard-api.md`; the setup guide notes that
  falcon needs `uv` on PATH where the other ten need Node.


## 5.19.0
### Added
- **Behavior** page (`/#behavior`): the `ATLAS_*` variables the hooks read, grouped as Session automation, Guardrails, Prompt optimizer and Storage paths, plus an advanced table of every other `ATLAS_*` key discovered in `hooks/` and `scripts/`. Each knob prints the `file:line` that reads it and the hook's own default. Saves write `~/.claude/settings.json` → `"env"`, the block Claude Code exports into hook subprocesses.
- **Ecosystem** page (`/#ecosystem`): atlas hook wiring (every `hooks.json` binding, matcher, timeout, and whether the program exists on disk), installed plugins with a skills/agents/commands/MCP census and an enable toggle, MCP servers from both plugins and `~/.claude.json` with enable/add/remove, and the skills, agents and output styles this install can reach.
- Connectors: non-secret fields (base URL, region, tenant) now show their current value and are editable in place; a **Test** button starts the connector bundle and completes an MCP `initialize` + `tools/list`; a per-connector switch writes `disabledMcpServers` without touching credentials; bulk `.env` import and a redacted export.
- Tabs are deep-linkable via the URL hash.
- `scripts/atlas_control.py`, the control plane behind those routes, so `atlas_dashboard.py` stays the HTTP + UI layer.
- `scripts/test_atlas_control.py`: 21 tests covering the allowlists, the settings writers, the `.env` round trip, and a guard that fails if a curated knob is not read by any shipped file.

### Fixed
- Environment discovery now matches the `ATLAS_*` name rather than one call shape, so the five `prompt_optimizer.py` knobs read through its `_env()` wrapper (`ATLAS_OPTIMIZE`, `_TRIGGER`, `_MINLEN`, `_TIMEOUT`, `ATLAS_OPTIMIZER_MODEL`) are no longer rejected as unknown keys.
- Re-enabling the last disabled MCP server removes `disabledMcpServers` instead of leaving an empty array in settings.
- Third-party plugin manifest text is HTML-escaped before it reaches `innerHTML`.

### Security
- Every new write is allowlisted by key name and lands in exactly one of `settings.json`, `~/.claude.json`, or the plugin `.env`; one unknown key rejects the whole batch.
- Secrets are still never read back: `GET /api/connectors` returns an empty value for every field marked sensitive.
- The `.env` export marks an already-set secret on its own comment line, so a round trip cannot import the marker text as the secret.


## 5.18.0
### Changed
- Dashboard UI redesign: branded **Atlas Command Center** shell with sidebar nav, hero, KPI cards, SVG icon system, and marketplace hero art (`/assets/*` from repo `img/`).
- Connector credentials are compact **⅓-width cards** (`grid-template-columns: repeat(3, …)`), not full-bleed forms.
- Overview / Live / Connectors / Findings as first-class sections; toast on credential save.

### Fixed
- Credential drafts still survive auto-refresh; set detection remains pluginConfigs + plugin-root `.env` + markers (no install-cache paths).


## 5.17.1
### Fixed
- Local multi-session dashboard accuracy and credentials UX.
- Daemon pins `~/.atlas/atlas.db` and restarts when a stale process serves the wrong DB (e.g. pytest temp `ATLAS_DB`).
- LIVE means tool/event activity in the last 10 minutes only; ended historical sessions are never LIVE.
- Project/session dropdowns are recent-only (14d/7d, capped) with folder labels and relative age.
- Settings / Credentials tab: draft inputs survive auto-refresh; saves write `pluginConfigs["atlas@tech-tools"].options`, this plugin root `.env`, and set-markers under `~/.atlas/credential_marks.json` (no secret echo).
- Credential set-detection uses pluginConfigs, plugin-root `.env`, then markers - not hardcoded `~/.claude/plugins/cache` paths.
- Removed transcript re-ingest-on-poll that could lock `atlas.db` and starve hooks.
- `/api/status` sqlite parameter tuple bug fixed.

### Docs
- `references/connector-config-flow.md` - verified config layers, save contract, E2E status matrix.
- `skills/atlas-setup/references/connectors.md` and `skills/atlas-orchestrate/references/dashboard-api.md` updated for dashboard credentials path.
- Marketplace agent rules: never edit consumer install cache; this repo is source only (`AGENTS.md`, `docs/architecture/plugin-development-scope.md`).


## 5.17.0

### Multi-session dashboard UI

- `scripts/atlas_dashboard.py` is now a **shared worker UI** (claude-mem / Serena style): one loopback daemon for all concurrent coding-agent terminals.
- Browser SPA at `http://127.0.0.1:7421/` with **Project** and **Session** switchers, live metrics, savings proxies, connectors, findings, and per-session tool feeds.
- `session_boot.py` calls `atlas_dashboard.py ensure` and injects the URL into boot context. Does **not** open a browser tab per terminal.
- CLI: `ensure` / `serve` / `status` / `stop` / `url`. PID at `~/.atlas/dashboard.pid`.
- Disable with `ATLAS_DASHBOARD=off`.


## 2026-08-28 -- Remove Kimi Code CLI dual-manifest support

Removed all Kimi marketplace / dual-manifest packaging from this repo. The tech-tools marketplace is Claude Code only (atlas, armada, programmer via `.claude-plugin/marketplace.json`).

Deleted:
- root `.kimi-plugin/` (marketplace.json, import-plan.json, import-report.json)
- root `kimi.plugin.json`
- `plugins/atlas/.kimi-plugin/`, `plugins/armada/.kimi-plugin/`, `plugins/programmer/.kimi-plugin/`

Updated living docs (README, plugins/README, AGENTS.md, docs/AGENTS.md, .gitignore) and tests that required claude/kimi version parity.


## 5.16.0

### Orchestrate context cut + dashboard API foundation

- **`atlas-orchestrate` SKILL.md thinned** (~43KB → ~8KB) via progressive disclosure. Full laws, loop, anti-rationalization, and squad/tiers moved to new references (`laws-and-gates.md`, `the-loop.md`, `anti-rationalization.md`, `squad-and-tiers.md`). Invocation behavior and enforcement hooks unchanged; body is now a control surface that loads depth on trigger.
- **`scripts/atlas_dashboard.py`**: loopback JSON API for the upcoming browser dashboard. `status` / `serve` CLI. Endpoints for health, full snapshot, connectors (env key coverage without secret values), runs/metrics, and allowlisted `.env` writes. Stdlib-only; binds loopback only.
- Reference: `skills/atlas-orchestrate/references/dashboard-api.md`.
- Tests: `scripts/test_atlas_dashboard.py`.
- Docs: README dashboard section; hook-count prose consistency (13 programs / 17 bindings).

### Carry-forward from 5.15.1

- Anthropic tool-name hygiene (Task* family, no skill MultiEdit primary, NotebookEdit on write paths).
- Claude/Kimi manifest version parity.


## 5.15.1

### Reliability / Anthropic tool-name hygiene (no behavior change to orchestration laws)

- Agent `disallowedTools` now block nested dispatch with current Claude Code names (`Agent`, legacy `Task`, and `TaskCreate`/`TaskGet`/`TaskList`/`TaskUpdate`) while keeping mutation denies for read-only roles (`Write`/`Edit`/`NotebookEdit`, plus legacy `MultiEdit` for older runtimes).
- Writable roles (`implementer`, `docs-curator`) keep edit access; still cannot nest subagents.
- Skills that listed `MultiEdit` now allow `Edit` + `Write` (Anthropic tools-reference no longer treats MultiEdit as primary).
- Hook matchers and write-tool telemetry include `NotebookEdit` alongside Edit/Write/MultiEdit so notebook mutations still trip format/docs-drift/tripwire/observability paths.
- Agent tool-load preambles tightened (same ToolSearch select list, less duplicated prose) to cut repeated context cost across the 12 subagents.
- Manifests: claude + kimi versions synced to 5.15.1; hook count wording corrected to 13 programs / 17 bindings; README MCP credential-watch matcher documents plugin-scoped `mcp__plugin_atlas_*` names.
- Conformance tests: skill MultiEdit ban, known tool-name allowlist, RO Write/Edit denies, claude/kimi version parity.


## Unreleased (2026-08-20)

Auto mode strips `TodoWrite` from the toolset, so the todo contract in the
output style was unfollowable for every auto-mode run - the measured cause of
zero todo state across 14 consecutive sessions. Auto mode also injects a
bash-first steer that outranks the repo's MCP tooling rules; that one is a
Claude Code setting, not an atlas defect, and is documented rather than patched.

- `plugins/atlas/output-styles/atlas-orchestrator.md`: the todo section now
  names the absence and gives an executable fallback - a one-line `LEDGER |`
  under the status header - with the verified-only rule intact. It no longer
  assumes `TodoWrite` exists.
- `plugins/atlas/hooks/test_atlas_contract.py`:
  `OrchestrationContract.test_todo_contract_degrades_when_todowrite_is_absent`
  locks the fallback in. 77 tests pass.
- Operator note, no code change: set `CLAUDE_CODE_THRIFTY_SONIC=false` in
  `~/.claude/settings.json` env to drop auto mode's bash-first steer while
  keeping auto mode. Full evidence in `.atlas/.run/findings.json`
  (batch `2026-08-20-tooling`).

## 5.15.0 (2026-08-19)

The NinjaOne connector reported a permissions problem that did not exist.
Five endpoints were transcribed wrong, and the error envelope blamed
credentials for every failure including a 404. See the full write-up in
`docs/CHANGELOG.md` under the same date.

- `plugins/atlas/mcp/ninjaone/server.mjs` rebuilt: ninjaone-mcp 1.7.0 -> 1.8.0,
  39 tools -> 45. New: `ninjaone_devices_patch_run` (OS and third-party patch
  scan/apply), `ninjaone_devices_service_control`, `ninjaone_devices_search`,
  `ninjaone_activities_list`, `ninjaone_tasks_list`,
  `ninjaone_vulnerability_scan_groups`.
- Corrected: the script catalog path (`/v2/automation/scripts`, not
  `/v2/scripts`), the script-run body (`{type, id, uid}`, not `{scriptId}`),
  the reboot mode path segment, `scripting/options`, and the maintenance verb
  (PUT with a required `end`).
- `ninjaone_devices_inventory` covers 15 sub-resources (was 9);
  `ninjaone_queries_run` covers all 24 fleet queries (was 13), each described
  on the schema.
- `ninjaone_devices_list`: `device_class` and `online` were declared but never
  sent, so a filtered request returned the whole tenant. All filters now compile
  into a `df` expression, and pagination uses `after` (the param the endpoint
  actually takes) instead of an inert `cursor`.
- `mcp_servers/_shared/error-envelope.ts`: a NOT_FOUND now carries an explicit
  "this is not a credentials or permissions failure" hint. Applies to all ten
  connectors at source; only the ninjaone bundle was rebuilt here.

Evidence: node-ninjaone 111 tests passed; ninjaone-mcp 162 passed with the same
11 pre-existing failures as `6df018c`; _shared 66 passed; connector-wiring and
atlas-contract suites 82 passed, 3 skipped; the rebuilt bundle handshakes
standalone as ninjaone-mcp 1.8.0 with 45 tools.

## 5.14.0 (2026-08-19)

Atlas talked too much and tracked too little.

**The noise.** Every routine event had a voice. `format_after_edit.py`
announced "auto-formatted X with ruff" on every successful edit;
`prompt_optimizer.py` printed a two-line colored stderr banner on every
optimized prompt; `session_boot.py` opened each session with eight lines of
methodology recital plus a per-dependency status line for claude-mem,
context-mode, and ponytail *whether present or absent*, capped at 9000
characters. None of it was actionable. That volume is not neutral: a user who
learns atlas output is skimmable stops reading the one line that is a real
blocker.

The rule is now uniform - an advisory hook says nothing on the happy path:

- `format_after_edit.py` is silent on success. A formatter that ran is not news.
- `prompt_optimizer.py`'s banner is opt-in via `ATLAS_OPTIMIZE_VERBOSE` (was
  opt-out via `ATLAS_OPTIMIZE_QUIET`), and is one line when it does fire.
- `session_boot.py` emits one posture line plus a single `Setup gap:` line
  naming only what is actually missing. Nothing missing, nothing said. The boot
  block is capped at 3000 chars and the memory snapshot at 700.
- `dispatch_tripwire.py`'s advisories and `docs_drift_watch.py`'s drift warning
  keep their content and lose their padding.

`NoiseContract` in `hooks/test_atlas_contract.py` pins each of these, so the
next hook that decides to narrate itself fails the suite.

**The todo list.** The orchestrator had no user-visible progress surface and no
mechanical guard against dropping a stage. `TodoWrite` is now mandatory: the
stage map is mirrored into it at plan time (one todo per stage), an item flips
to `completed` only when its `findings.json` entry reads `verified`, and
re-reading the list is step 1 of the close-out. `TodoWrite` and
`AskUserQuestion` join the skill's `allowed-tools`, since mandating a forbidden
tool is a dead rule.

**Mid-run steering.** A user message arriving during a wave is classified before
it is acted on: a correction (stop the affected work now), new scope (insert
into the todo list at its dependency position), or a process change (apply from
the next wave on). Ambiguity between correction and new scope routes to
`AskUserQuestion`.

**Worktree close-out.** Waves with more than one writer get
`isolation: "worktree"`, and a worktree containing changes does not clean itself
up. The done gate now requires merging each one into the local branch, removing
it, then *offering* the push. Pushing on atlas's own initiative was never
allowed and is now stated where the gate can be read.

**Enforcement, not prose.** The todo, worktree, and docs-drift rules above
would otherwise have been markdown that only a compliant model obeys. Three
mechanisms now carry them, all fail-open like every sibling condition:

- **Condition (i), todo drain.** `completion_gate.py` reads `transcript_path`
  for the run's most recent `TodoWrite` tool_use. TodoWrite rewrites the whole
  list every call, so the last one is current state. A run that shipped code and
  still holds non-`completed` items is blocked. A run with no todo list at all
  passes: (i) enforces draining a list, not creating one, and demanding a todo
  list for a two-line change is the busywork this plugin exists to avoid.
- **Condition (j), worktree close-out.** `dispatch_tripwire.py` records
  `isolation: "worktree"` on any dispatch via the new `runs.used_worktrees`
  column, and the gate blocks when that flag is set *and* `git worktree list`
  still shows trees beyond the main one. Scoped to this run's own dispatches on
  purpose: a gate that fires on the user's long-lived worktrees is the false
  positive that teaches people to ignore gates.
- **Condition (f) cross-check.** (f)'s signal is `run_changed_paths`, fed by
  tool calls carrying a `file_path`. A docs file written by a Bash-invoked
  script produces none, so a run whose docs were genuinely current was blocked
  for drift twice while shipping this very release. The gate now cross-checks
  `git` before blocking. The suppression is one-directional (it can only prevent
  a false block); the cost is that stale docs edits from an earlier session can
  mask real drift, which is the cheaper failure.

The (f) fix carries a red->green capture on live session state
(`.atlas/evidence/2026-08-19-gate-f-cross-check.md`): the same payload, same
session, same docs state, blocked by installed 5.13.0 on `(f)` and passing
silently on the repo copy. Conditions (i) and (j) were inert during that capture
and stay fixture-verified only.

Mid-run steering classification stays instruction-layer: no hook can tell a
correction from new scope, because that is a judgment about intent.

Each mechanism is pinned by fixture-driven tests (`OpenTodosTest`,
`LeftoverWorktreeTest`, `GateConditionIJTest`, `DocsMovedInGitTest`,
`WorktreeFlagTest`) and each was mutation-checked: disabling the condition in
the hook makes its test fail.

**Subagent tiers and colors.** `docs-auditor` and `naming-glossary-audit`
dropped to haiku - both read and report, neither renders a judgment. `verifier`
and `completeness-critic` stay sonnet/medium on purpose: cheapening the
adversarial pass works against the reason the noise was cut. Colors are assigned
by role family (cyan discovery, blue planning, green code writes, purple docs
writes, pink runtime testing, yellow/orange probe and audit, red verdict) and
pinned to Claude Code's eight-color palette. That palette is a closed set, not a
style preference: the frontmatter value is a key into the CLI's own map
(`{red:"red",...,purple:"magenta",orange:"colour208",pink:"colour205",cyan:"cyan"}`),
so a value outside it misses the map and the dispatch renders uncolored.
`ui-runtime-tester` had been set to `magenta`, which appears in that map only as
a value (what `purple` resolves to), never as a key - so it was rendering
uncolored. Moved to `pink`.

## 5.13.0 (2026-08-18)

The NinjaOne connector could list tools it could not call, and covered a
fifth of the API.

**The routing defect.** `mcp_servers/ninjaone-mcp/src/index.ts` dispatched
`tools/call` through a hand-written prefix chain: four `if
(name.startsWith("ninjaone_<domain>_"))` branches, anything else answered
`Unknown tool`. Two consequences. A tool whose name does not encode its
domain (`ninjaone_scripts_list` lives in `automation`) is listed and
uncallable. A tool whose name encodes the *wrong* domain
(`ninjaone_devices_os_patch_installs` lives in `queries`) routes to a handler
that has never heard of it. Replaced with `getDomainForTool()`, a name ->
domain index built once from the handlers' own `getTools()`, so a listed
tool cannot be unroutable. `flattened-navigation.test.ts` now pins that
invariant (every listed tool resolves to exactly one declaring domain)
instead of the old naming pin, which is what forced the prefix router in the
first place.

**The coverage gap.** `node-ninjaone` had resources for alerts, devices,
organizations, tickets, and webhooks. Everything in
`docs/vendors/ninjaone/api-reference.md:81-158` had no client code at all.
Three new resources (`queries`, `automation`, `directory`) plus per-device
inventory and write methods on `devices`, wired onto `NinjaOneClient`.

13 new tools, 26 -> 39 (5.12.0 shipped one of them; this supersedes it). Near-identical endpoints collapse behind an enum
rather than getting one tool each, because every tool is permanent context
cost in every session that loads the server:

- `ninjaone_queries_run` - all 13 `/v2/queries/*` endpoints
- `ninjaone_devices_os_patch_installs` - ergonomic wrapper; with `device_id`
  it hits `/v2/device/{id}/os-patch-installs`, without one it delegates to
  the same handler as `queries_run`, so the routing exists once
- `ninjaone_devices_inventory` - 9 per-device inventory paths
- `ninjaone_devices_custom_fields_update`, `_script_run`, `_maintenance`
- `ninjaone_scripts_list`, `ninjaone_jobs_list`
- `ninjaone_policies_list`, `_get`, `ninjaone_groups_list`, `_device_ids`
- `ninjaone_directory_list` - users, locations, roles, node-classes

**Tenant scoping goes through `df`, not `organizationId`.** The query and
job endpoints have no `organizationId` parameter, so passing one filters
nothing and returns a whole-tenant result that reads like a scoped one.
Every filtering tool builds `df: "org = <id>"`; an explicit `device_filter`
overrides it. Pinned by test in `queries.test.ts` and `automation.test.ts`.

**Dates drop rather than corrupt.** `installed_after` / `installed_before`
take ISO 8601 or epoch seconds. An unparseable value drops the filter
instead of sending `NaN`, so a typo cannot return an empty set that looks
like a real answer.

**Records pass through unshaped.** NinjaOne's apidocs pages are JS-rendered
and return no content, so the response field names for every new endpoint
are unverifiable. Rather than write summary functions against guessed names
and silently drop fields, nothing narrows these records.

**Fixed: `ninjaone_devices_activities` declared an `activity_type` property
its handler never read**, so the filter was inert and silently returned
unfiltered results. Now sent as `type` per `api-reference.md:79`, with a
regression test.

**Fixed: two annotation mislabels, one of them dangerous.** `annotate-tool.ts`
classifies tools by name pattern, which lies in both directions.
`ninjaone_devices_maintenance` matched nothing and fell through to the
read-only default despite mutating state, so clients would group a write
under "Read-only tools". `ninjaone_queries_run` matched `run` and was marked
a write despite being a pure read. Both now carry explicit classifications,
with a test that fails if any future tool whose name implies mutation lands
in the read class.

**Fixed: node-ninjaone's test suite could not run.** The package shipped nine
test files, a `vitest.config.ts`, and an empty `scripts` block, with `msw` and
`vitest` absent from devDependencies. Added both (plus
`@vitest/coverage-v8`, which the config's coverage provider needs) and a
`scripts` block with `build`, `typecheck`, `test`, `test:watch`. The existing
82 tests pass unchanged; they were never broken, just unreachable. A tenth file,
`tests/integration/resources.test.ts`, covers what the MCP-layer tests
structurally cannot: that `queries`, `automation`, and `directory` are actually
reachable on `NinjaOneClient` and that each method hits its documented path.
That is the exact failure mode this release hit, where a resource compiled and
tested green while being absent from the client at runtime. Suite: 94 passed.

Gate: `tsc --noEmit` clean. Suite 142 passed / 11 failed, against a
pre-change baseline of 94 passed / 11 failed -- 48 tests added, zero new
failures. The 11 are pre-existing mock-shape mismatches in `client.test.ts`
and the four `*_list` default-parameter cases. Isolated bundle handshake:
`initialize` -> ninjaone-mcp 1.7.0, `tools/list` -> 39 tools, and every one
of the 35 domain tools called and reached a handler (zero `Unknown tool`).

Ships as ninjaone-mcp 1.7.0 and node-ninjaone 1.4.0. The minor bump on the
client library is a removal: `devices.getOsPatchInstalls` and
`devices.listOsPatchInstalls` (added in 5.12.0) are gone, along with the
`unwrapQueryResults` helper they orphaned. `QueriesResource` owns that
endpoint now, so the device-vs-tenant branch exists in one place.

**Worth knowing:** every green check above is against mocks and a handshake.
The `df` grammar, the `status` enum values, and the epoch-seconds parameter
names have never touched the real API.


## 5.12.0 (2026-08-18)

NinjaOne can answer patch questions now.

A BitLocker boot-failure investigation needed the OS patch history for five
laptops, to tell "an update that got installed" apart from "an update that did
not." The connector could not answer: its four domains (devices, organizations,
alerts, tickets) wrap no part of the `/v2/queries/*` API, and the fallback,
reading `ninjaone_devices_activities`, truncates at the 40,000-char cap while
saturated with remote-session records, so it never reaches back a week.

- **New tool `ninjaone_devices_os_patch_installs`** (`mcp_servers/ninjaone-mcp/src/domains/devices.ts`).
  Pass `device_id` for one machine (`/v2/device/{id}/os-patch-installs`), or omit
  it to query the tenant (`/v2/queries/os-patch-installs`). Filters:
  `status` (INSTALLED/FAILED), `installed_after`, `installed_before`,
  `organization_id` or `device_filter`, `limit`, `cursor`.
- **Tenant scoping goes through `df`, not `organizationId`.** The `/v2/queries/*`
  endpoints have no organizationId parameter, so passing one filters nothing and
  returns a whole-tenant result that reads like a scoped one. The tool builds
  `df: "org = <id>"` from `organization_id`, and an explicit `device_filter`
  wins over it. A test pins this.
- **Dates accept ISO 8601 or epoch seconds.** `installed_after: "2026-08-08"`
  and `installed_after: 1786000000` both work. An unparseable date resolves to
  `undefined` (filter dropped) rather than NaN, so a typo cannot silently return
  an empty set that looks like a real answer.
- **Patch records pass through unshaped.** NinjaOne's apidocs pages are
  JS-rendered and the response schema could not be read from them, so no summary
  function narrows the record to guessed field names. Callers use `fields`.
- SDK `node-ninjaone` 1.3.0: `devices.getOsPatchInstalls()` and
  `devices.listOsPatchInstalls()`. Both normalize the API's two response shapes,
  a bare array and a `{ cursor, results }` envelope, to an array.
- ninjaone-mcp 1.6.2 -> 1.6.3. Bundle rebuilt: 26 tools -> 27.

Evidence: `npm run typecheck` clean; `vitest src/__tests__/domains/devices.test.ts`
18 passed, 2 failed, both failures pre-existing on `81af28f` and unrelated
(`ninjaone_devices_list` and `ninjaone_devices_activities` assert on a response
shape the shared response-shaper no longer returns). The rebuilt `server.mjs`,
copied alone into an empty directory with no `node_modules`, completes an MCP
initialize handshake and returns 27 tools including
`ninjaone_devices_os_patch_installs` with all ten schema properties.

Known and not fixed here: `ninjaone_devices_activities` declares an
`activity_type` property its handler never reads, so that filter is silently
inert.

## 5.11.0 (2026-08-18)

Terminal noise, measured and cut; and decisions that no longer scroll past.

**The boot banner was the noise.** `session_boot.py` emitted 9,820 bytes on every
SessionStart, 10,874 chars of it the memory block, because `load_snapshot()`
injected the whole of MEMORY.md (cap: 20,000 chars). Reading it back:
roughly 40 lines of `Tool 'Write' errored 2x in agent-a870d7a4169e4bb8b`, six
near-identical copies of one user correction filed once per subagent scope, and
fragments cut mid-word ("It just never ran, because the"). Nothing readable at
the speed it scrolls.

- `atlas_memory.filter_for_recall()` filters INJECTION only, never the file:
  drops tool-error telemetry, drops junk scopes (`agent-<hex>`, `.run`,
  `.atlas`), collapses near-duplicates by normalizing away the `(project)`
  qualifier (which is the only thing that differed across those six copies), and
  hard-caps at 8 entries / 1,200 chars, newest first.
- Measured after: SessionStart 9,820 -> 3,649 bytes; the memory block
  10,874 -> 1,068 chars.

**The junk was still being written.** `memory_capture.py` now refuses to file a
lesson under a subagent scope, never captures tool-error tallies at all (the
counts stay in atlas_db where atlas-audit can query them; recall was their only
consumer), and truncates on a word boundary. It is also unbound from
`SubagentStop` -- per-dispatch capture is what produced one copy of each lesson
per agent, and the parent `Stop` already resolves subagent sessions.

**Two Stop hooks were narrating their own bookkeeping.** `memory_capture` emitted
"captured N memory fact(s)" on every Stop and SubagentStop. additionalContext on
Stop costs a whole model turn to say nothing -- the same defect nudge.py carried
until 5.9.0. Silent on success now.

**Decisions stop the line.** The output style asked for a `DECISION NEEDED:`
label and merely "preferred" AskUserQuestion. A label scrolls. Now: a decision
that gates the next step MUST go through AskUserQuestion and wait -- blocking, up
to three batched into one call. Prose is left for exactly one case, an FYI
decision that does not gate the work and names the default already taken. The
orchestrate skill routes the other lost path too: a subagent returning
`DECISION NEEDED:` makes AskUserQuestion the orchestrator's very next action,
before further dispatch or synthesis.

**Verification.** `python3 -m pytest plugins/atlas/hooks plugins/atlas/scripts -q`
-> 1136 passed. New: `RecallFilterTest` (8), `QuietTerminalContract` (5, including
a hard byte ceiling on SessionStart), `DecisionsAreBlockingContract` (2).

## 5.10.0 (2026-08-18)

Two structural rules that atlas asserted in prose but never enforced.

**1. Subagents launched subagents.** Nothing stopped them. No agent definition
listed `Agent` or `Task` in `disallowedTools`, and no hook denied a nested
dispatch. A nested agent is invisible to the orchestrator that owns the task: its
dispatch is never counted toward verifier coverage, its verdict never reaches
findings.json, and its context cannot be reached. Two independent layers now:

- All 12 agent specs carry `Agent, Task` in `disallowedTools`, plus a "You do not
  dispatch" section telling the agent to name the role it needs in its final
  report instead of burning turns against a deny it did not expect.
- `dispatch_tripwire.py` denies any `Agent`/`Task` whose `transcript_path` is a
  `subagents/` transcript. Placement is the trick: it runs BEFORE the
  `ATLAS_TRIPWIRE` kill switch (nesting is a structural invariant, not a taste
  setting) and BEFORE any DB call, because a subagent's session_id has no run row
  and everything downstream of `current_run_id()` would return early.

**2. Every task cost two subagents.** Law 5 required an `atlas:verifier`
*dispatch* to pair each implementer -- "no exceptions, no 'it's trivial'" -- and
completion-gate condition (g) enforced exactly that. So a one-file change with a
passing test still needed a second agent. That contradicts atlas's own doctrine
that verification is a test run, not a subagent.

- Condition (g) is now
  `max(0, unpaired_implementer_dispatches - verified_findings_stamped_this_run)`.
  A `verified` entry written into findings.json during the run pairs an
  implementer exactly like a verifier dispatch. Scoped to the run window: entries
  inherited from an earlier run, and undated entries, earn no credit.
- `SKILL.md` law 5 gains a wave-sizing ladder: one bounded change with a provable
  gate is ONE implementer and a recorded test result; a check no test can express
  adds a verifier; multi-surface work gets waves.

**What did not change: the orchestrator still never does the work.** Right-sizing
is about how many subagents, never about doing it inline. The deny tier got
*tighter*, from 8 inline ops to 6, and the block text says so. It is safe to
tighten because the count now excludes the orchestrator's own `docs/` and
`.atlas/` writes -- the ones the completion gate itself orders at closeout.
Counting those was a latent deadlock: the gate demanded a write the tripwire
would have denied.

**Verification.** `python3 -m pytest plugins/atlas/hooks plugins/atlas/scripts -q`
-> 1129 passed. New: `NestedSubagentDenyTest` (7), `TestRunPairsAnImplementerTest`
(5), `UnsanctionedInlineOpsTest` (5), and permanent invariants in
`NoNestedSubagentsContract` (4) + `RightSizedDelegationContract` (4).

## 5.9.0 (2026-08-18)

Four defects the usage-insight report for 2026-07-02..2026-08-17 measured across
369 sessions, each traced to a specific line of atlas rather than to model
behavior.

**1. The verifier had no way to write its verdict.** `agents/verifier.md` ships
`disallowedTools: [Write, Edit, MultiEdit, NotebookEdit]` and never mentioned
`findings.json`. The completion gate's condition (b) reads
`.atlas/.run/findings.json` for `status: "verified"`. So the contract demanded a
file the agent was structurally prevented from writing and never told about:
verdicts came back as prose, the gate tripped, and the orchestrator re-dispatched
the same verifier. The report logged this as "sub-agent verifiers repeatedly
omitted their verdicts from findings.json, tripping the definition-of-done gate
multiple times in a single session."

- New `scripts/atlas_finding.py`: append one schema-valid entry to
  `.atlas/.run/findings.json` with an atomic write. Bash is allowed to the
  verifier, so this is a write path it can actually use.
- `agents/verifier.md` now ends with a MANDATORY step invoking it, including the
  `needs-evidence` case - a missing row is indistinguishable from work never done.
- `dispatch_tripwire.py` brackets every `*verifier*` dispatch: it snapshots the
  entry count on `PreToolUse` and, if the verifier returns without adding a row,
  names the one-command fix immediately. The gap surfaces mid-session, not at Stop.

**2. Closeout gates converted a handoff request into a fresh dispatch wave.**
"Claude spent nine consecutive sessions trying to write a handoff summary and got
blocked by its own docs-drift Stop hook every single time." Two causes: the gate's
block text led with "dispatch atlas:completeness-critic", and `atlas-handoff` had
no preflight.

- `completion_gate.py`'s remediation is now ordered smallest-first: write the
  unwritten record inline (docs/ and .atlas/ are the two trees an orchestrator may
  edit directly), dispatch only when the evidence genuinely does not exist yet, and
  do not start a dispatch that cannot finish this session.
- `skills/atlas-handoff/SKILL.md` gains Step 0, a gate preflight that runs before
  a word of the summary: reconcile findings.json, reconcile docs drift, name what
  cannot be closed. The gate is deterministic and its firing was predictable.

**3. Stale MCP credentials ate whole sessions.** The ConnectWise connector
returned HTTP 400 "Invalid Token" on every endpoint and the session kept sweeping
endpoints; Ramp and CIPP failed the same way. A running MCP server caches its
credentials at startup, so a rotated secret never reaches it.

- New `hooks/connector_credential_watch.py`, `PostToolUse` on `mcp__.*`: on the
  first 401/403 (or a 400 whose body names the token) from any MCP tool, inject one
  instruction - restart the server, do not retry other endpoints. Once per server
  per session, advisory only, `ATLAS_CONNECTOR_WATCH=off`.

**4. nudge.py announced its own success on Stop.** additionalContext on Stop
prompts another model turn. A turn spent saying "memory facts captured" is a turn.
It is now silent on the success path and speaks only when it needs something done.

**Verification.** 1082 tests pass, including 9 new in
`scripts/test_atlas_finding.py`, 11 in `hooks/test_connector_credential_watch.py`,
6 verifier-bracket cases in `hooks/test_dispatch_tripwire.py`, and 7 permanent
invariants in `hooks/test_atlas_contract.py::InsightRemediationContract` that
pin each of the four fixes so they cannot silently regress.

## 5.8.0 (2026-08-11)

Subagents were not ignoring their MCP tools. They were obeying a fallback that
fired on every dispatch, because serena died first and nothing else was loaded.

**The measurement.** Across the 12 most recent recorded subagent runs: 378 Bash
calls (190 `cd`, 61 `grep`, 25 `cat`, 15 `sed`) against 8 successful MCP calls.
Every one of the 9 serena calls failed - `No active project ... known projects:
[]`, `KeyError: 'languages'` from `activate_project`, `No such tool available`
for `search_for_pattern`. Zero lean-ctx calls in any run. Three of the twelve
never called `ToolSearch` at all.

**Three defects in series.**

1. The batched `ToolSearch("select:...")` every agent spec mandates named only
   serena. When serena failed - which was always, on a repo whose
   `.serena/project.yml` predates serena 1.6 - the agent had loaded nothing else,
   so `Bash grep` was the only reader left in reach. lean-ctx appeared in the
   agents' tool *tables* but never in the line that actually loads a schema.
2. Nothing repaired the broken serena config. 5.7.1 taught agents to *recognize*
   `KeyError: 'languages'` and fall back; it never fixed the file, so the
   fallback fired forever.
3. A dispatch could omit the TOOLS block entirely and nothing objected.

**The fixes.**

- All 12 agent specs load one batched `ToolSearch` covering lean-ctx, serena, and
  context-mode before the first `Read`/`Grep`/`Bash`. The serena-down path now
  routes to `ctx_search`/`ctx_read`/`ctx_compose` explicitly, and names
  `Bash grep`/`cat`/`sed` as the defect rather than the fallback.
- `session_boot.py` gains `heal_serena_project()`: on SessionStart it appends the
  `languages:` key serena >= 1.6 requires to a `.serena/project.yml` that lacks
  it, inferring languages from the tree. Idempotent, never creates a config that
  is not there, fails open. Symbol tools come up for the session and every
  subagent under it.
- `dispatch_tripwire.py` denies an `atlas:*` dispatch whose prompt never orders
  the batched `ToolSearch`, and `hooks.json` binds it to `Agent|Task` on
  PreToolUse. Forks and non-atlas agents are exempt.
- `subagent-kit.md`'s TOOLS block carries the verbatim batched call and the
  serena-down ladder.
- 10 contract tests added across `test_atlas_contract.py` (toolset-load shape,
  lean-ctx fallback clause, dispatch template, six `heal_serena_project` cases)
  and `test_dispatch_tripwire.py` (deny/allow/exempt for the dispatch guard).

## 5.7.1 (2026-08-11)

Serena was wired, named, and had never activated a project. Two config defects
sat in series underneath 5.7.0's fix.

**The defect.** serena 1.6 made `languages:` a `ProjectConfig` field with no
default (`FIELDS_WITHOUT_DEFAULTS`). Every `.serena/project.yml` on the machine
predates that rename and carries only `language_servers:`, so
`serena_config.py:569` raises `KeyError: 'languages'`, the project is skipped at
load, and every symbol tool answers `No active project`. Separately, the MCP
entry the session actually reads (`~/.mcp.json:57`) launched the server with
`--context claude-code` and no `--project`, so nothing activated even where the
yml was valid. Net effect: an always-empty status bar, a `tools/list` handshake
followed by silence, and a 29% tool error rate that read as a bad tool rather
than a bad config.

**The correction.** The first determination was to remove serena as redundant
with the native `LSP` tool. That was wrong. `LSP` requires
`(filePath, line, character)` and returns *locations*; `find_symbol` takes a
*name* and returns the *body*. Reaching a position for `LSP` means Read or Grep
first, which is the context cost serena exists to remove. Serena's symbol-edit
tools - `replace_symbol_body`, `insert_before/after_symbol`, `rename_symbol`,
`safe_delete_symbol`, `replace_content`, `replace_in_files` - have no native
equivalent. And serena never competed with lean-ctx or context-mode: the
`claude-code` context excludes `read_file`, `create_text_file`,
`execute_shell_command`, `find_file`, `list_dir` and `search_for_pattern` by
construction, so it only ever offered what the harness lacks.

**Changed**

- All 12 agent bodies load the symbol toolset in **one** up-front `ToolSearch`
  before the first `Read`/`Grep`/`Bash`, per serena's own claude-code context
  instruction. Per-tool schema fetching mid-task is how an agent still ends up
  on `Grep`.
- Every agent now recognizes `No active project` / `KeyError: 'languages'` as a
  one-line config report instead of retrying every tool.
- `subagent-kit.md` dispatch brief carries a required `NON-INTERACTIVE` clause.
  serena's global `default_modes` include `interactive`, whose prompt tells the
  model to stop and ask the user for clarification - which a subagent cannot do.
  serena 1.6.1's claude-code context exposes no `switch_modes` tool, so the
  brief invokes serena's own documented escape hatch instead.
- `lsp-and-symbols.md` gains the serena-vs-native-`LSP` split (name->body vs
  position->locations) and serena's active-project preconditions.
- `capability-routing.md` Step 2b specifies the batched `ToolSearch` form and
  names the six context-excluded tools that must never appear in a spec.
- `atlas-handoff` stopped routing to `prepare_for_new_conversation`, a tool
  serena 1.6 does not have. It had been instructing agents to make a call that
  always fails; the handoff record is now composed from the field schema and
  stored with `write_memory`.
- Four contract tests added: `test_agents_load_symbol_toolset_up_front`,
  `test_agents_do_not_name_context_excluded_serena_tools`,
  `test_dispatch_brief_overrides_serena_interactive_mode`, and
  `test_no_atlas_file_routes_to_a_nonexistent_serena_tool` (scans every plugin
  markdown file, not just the agents).

**Known gap.** Roughly 40 other `.serena/project.yml` files on the machine still
lack `languages:` and will keep failing until each is fixed; the sweep was
declined. A repo with *no* project.yml is unaffected - `--project-from-cwd`
autogenerates a current one.

## 5.7.0 (2026-08-06)

Subagents now name the tools they are supposed to use, and cost what a
spec-executing agent should cost.

**The defect.** Every agent body said "use `serena`" or "route noisy output
through `context-mode`" as prose. Those are deferred MCP tools: their schemas are
not in a subagent's tool list until it calls `ToolSearch`. An agent told to "use
serena" finds no such tool, falls back to `Grep` + `Read`, and reports success.
Three agents were worse off: `schema-inventory`, `rls-privilege-audit` and
`naming-glossary-audit` carried a `tools:` frontmatter allowlist (`Bash, Write`),
which excludes every `mcp__*` tool outright. No agent mentioned `lean-ctx` or
`claude-mem` at all.

**Agents (all 12).** Each now carries a concrete tool-routing table ahead of its
Method section: the need, the exact tool name (`ctx_compose`,
`get_symbols_overview`, `find_symbol`, `find_referencing_symbols`,
`replace_symbol_body`, `get_diagnostics_for_file`, `ctx_callgraph`, `ctx_search`,
`ctx_batch_execute`, `ctx_execute_file`, `ctx_fetch_and_index`, `query-docs`,
claude-mem `search`/`timeline`/`get_observations`), and what it replaces. Each is
told to `ToolSearch` for schemas first and to search by keyword rather than
hardcode a server prefix, since prefixes differ per install. The three `tools:`
allowlists are removed; `disallowedTools` already carried the read-only
guarantee.

**Model and effort.** `effort` is agent frontmatter (`low`/`medium`/`high`/
`xhigh`, or an integer) and is the only reasoning-depth lever for a subagent -
there is no `thinking` key. Every agent now declares one. Sonnet is the ceiling:
`rls-privilege-audit` drops from opus, and `SKILL.md` no longer routes `planner`,
`completeness-critic` or critical `verifier` work to opus. Effort is `low` for the
nine roles that execute a spec the orchestrator already wrote, `medium` for the
three that render an independent verdict against evidence they were not handed
(`verifier`, `completeness-critic`, `rls-privilege-audit`). A subagent that seems
to need a bigger model is an underspecified prompt.

**Orchestrator side.** `subagent-kit.md`'s dispatch spec gains a required `TOOLS`
block naming real tools, replacing the old "use serena/LSP over grep+read" aside,
plus a cost caution that a fork inherits the parent's model and effort so the
agent file's tiers do not apply. `capability-routing.md` gains a Step 2b table of
the exact names to put in a prompt, with the claude-mem worker-runtime arg shapes
that caused its historical error rate. `prompt-optimization.md` makes naming exact
tools a per-dispatch requirement.

**Contract test.** `hooks/test_atlas_contract.py` gains `AgentTierContract`
(7 tests): every agent declares a valid `effort`, no agent exceeds sonnet, only
the three verdict roles get `medium`, no agent carries a `tools:` allowlist, every
agent names a `ToolSearch` instruction and a context-mode/lean-ctx tool, and the
five code-facing agents name a serena symbol tool.

Evidence: `python3 -m pytest plugins/atlas/hooks/test_atlas_contract.py -q` ->
**31 passed, 48 subtests passed**. Negative control: setting `planner` to
`model: opus` and stripping its `effort` fails 3 of the 7 new tests.

## 5.6.0 (2026-08-06)

Gap closure. Everything here was already known and written down somewhere as
open, which is exactly why it needed shipping rather than re-recording.

**Hooks**

- `completion_gate.py` records every block as a `friction_events` row
  (category `gate_block`, snippet naming the failed conditions), so
  `facets.gate_block_count` is a real measurement instead of a permanent NULL.
- `completion_gate.py` falls back to the git working tree when a run logged no
  telemetry at all (zero events, zero tool_calls). A run that logged activity
  and reports no writes is still trusted, so a dirty tree from an earlier
  session still cannot block it. Closes the KNOWN GAP the contract suite had
  been asserting: a session whose telemetry never landed used to get a gate
  that enforced only "the docs files exist".
- `chronicle_facet.py` no longer wipes friction rows it does not own. Its
  `signals` re-mirror deleted every row for the session, silently erasing the
  new `gate_block` rows and `memory_capture`'s `memory_drop` rows.

**Scripts**

- `scripts/skill_factory.py` and its test deleted. 5.5.0 unwired the hook but
  left the code that wrote the SKILL.md files in place; `atlas-setup` was still
  verifying its presence as a deployment step.
- `atlas_doctor.py --enrich-facet <session_id> '<json>'`: writes the LLM-judged
  facet columns through a validated command. Unknown columns and bad JSON exit 2.
- `test_connectors_wiring.py` rewritten for the vendored ESM bundle layout it
  should have moved to on 2026-07-31. It was globbing `*.mcpb`, so three tests
  were vacuous and one failed: the repo's one standing test failure.

**Security**

- Ten more secret shapes (`*.pgdump`, `*.dmp`, `*.rdb`, `*.bacpac`, `*.sqlite`,
  `*.sqlite3`, `*.db`, `*.jceks`, `*.keytab`, `*.p7b`) were trackable inside
  allowlisted folders. Added to `.gitignore`'s terminal block, with a
  `GitignoreSecretContract` probing 24 paths on every test run.

**Contract tests**

- No script may write a SKILL.md (the hook-only rule missed the factory).
- Gate blocks are persisted; the git fallback fires only without telemetry.
- Secret shapes stay ignored, real docs stay trackable.

Evidence: `python3 -m pytest hooks scripts -q` -> 1028 passed, 3 skipped
(installed-parity, un-skips after reinstall), 56 subtests passed.

## 5.5.0 (2026-08-06)

Reporting discipline and deterministic verification. Atlas was producing
unusable output: `done` was emitted repeatedly inside one exchange, each time
followed by more work, and the user's decision points were buried under
restated state. Separately, verification leaned on dispatched subagents that
ran longer than the changes they checked and returned prose instead of
verdicts.

**Output style (`output-styles/atlas-orchestrator.md`)**

- `done` is now terminal and conditional: forbidden while any subagent or
  background task is pending, while any question to the user is unanswered,
  or while anything remains to do. Emitting it otherwise is a defect.
- Length budget: 12 lines of prose for any non-report reply. Evidence blocks
  are exempt; the budget never excuses skipping evidence.
- New information only: a re-invocation with nothing new gets one line, not a
  restatement of outstanding state.
- Decisions go first: any question sits at the top under `DECISION NEEDED:`
  and repeats until resolved.
- Verification doctrine replaced: verify with a deterministic test, dispatch a
  verifier subagent only when no test can express the check, and say why.

**Hooks**

- Removed `auto_skill.py` and its tests. It wrote `SKILL.md` files into
  `~/.claude/skills/` unprompted, producing 19 `learned-*` slash commands the
  user never asked for. The hook, its binding, and the generated skills are
  gone; `nudge.py` lost its dead skill-probe with them.
- `completion_gate.py` no longer narrates on a pass. Silence is the contract:
  it speaks only when it blocks. Conditions (a) and (b) apply only once a run
  has shipped non-docs code, so research-only runs stop being gated.
- `nudge.py` unbound from `SubagentStop`. Landing there injected its prompt
  into a dispatched agent's context immediately before its final response, and
  agents answered the nudge instead of returning their deliverable.
- New `docs_drift_watch.py` (PostToolUse): warns inline the moment a non-docs
  edit drifts from `docs/`, instead of waiting for the Stop gate. Debounced per
  `session_id`, backing `git diff` cached 2s, atomic state writes.
- Extracted `docs_drift.py` (`find_root`, `docs_drift`, `git_changed_paths`),
  shared by the gate and the watcher.
- `bash_advisor.py`, `format_after_edit.py` and `prompt_optimizer.py` now
  coerce non-dict JSON payloads to `{}`. All three crashed with
  `AttributeError` on `null` or a list, which fail-open was assumed to cover
  and never tested.

**Verification**

- New `hooks/test_atlas_contract.py`: the deterministic replacement for a
  verifier subagent. Asserts wiring integrity, that no hook can write a
  `SKILL.md`, that nothing instruction-injecting binds to `SubagentStop`, gate
  silence on pass, drift-warning behavior, session-scoped debounce, fail-open
  under garbage stdin for every hook, the output-style rules, and
  docs-match-code. Runs in under two seconds and found four real defects on
  its first run.
- Documented a known gap as a passing test: the gate's conditions (a), (b),
  (f) and (g) all key off `atlas_db` run rows, so a session with no run row
  gets a gate that enforces only "the docs files exist".

## 5.4.0 (2026-08-05)

Self-improvement was not missing, it was stalled. Atlas had been recording
telemetry faithfully for a month and consuming none of it: `improvements` had
not been written in 24 days, `asset_verdicts` in 27, and `~/.atlas/memory/`
had not changed since 2026-07-16. Three compounding causes, each proven before
anything was changed.

**Root causes fixed**

- **A 4,000-byte cap on accumulated memory, failing silently.** `MEMORY.md`
  sat at 4,058 bytes, so `atlas_memory.add()` returned `success=False` and
  `memory_capture.py` skipped the lesson with no error anywhere. Every lesson
  since 2026-07-16 was discarded. `WORKING_CAP_CHARS` raised to 20,000 with
  rotation to a dated archive instead of rejection (`atlas_memory.py:53`,
  `:156-194`). Verified: forced rotation of 50 over-cap entries preserved all
  50 across live plus archive, and the real 4,058-byte file gained an entry
  with the original unchanged.
- **`atlas_doctor --hook` never persisted its verdict.** The SessionStart path
  returned before writing, so 27 days of health checks recorded nothing.
  `record_hook_verdict()` is now wired into that branch.
- **A blocked Stop silenced every learning hook.** When `completion_gate`
  blocks, Claude Code re-fires Stop with `stop_hook_active=true`, and
  `atlas_hook_guard.should_run()` returned False for all hooks
  (`atlas_hook_guard.py:146`). The gate's false positives were switching off
  atlas's own learning. `should_run()` gained a `kind` parameter: capture
  hooks (`ingest_session`, `memory_capture`, `chronicle_facet`) survive a
  blocked Stop; emit hooks (`nudge`, `auto_skill`) stay suppressed, which is
  what the flag exists for. Default stays `"emit"` for back-compat.

**New**

- **`facets`, `friction_events`, `findings` tables**, plus `improvements`
  extended additively with `finding_id`, `metric`, `baseline_value`,
  `target_value`, `measure_after_runs`, `remeasured_at`, `remeasured_value`,
  `verdict` (`atlas_db.py:43-67`, `:165-172`). Migration verified
  non-destructive against a copy of a live 119 MB database: all 12
  pre-existing tables unchanged, `improvements` kept its 38 rows.
- **`hooks/chronicle_facet.py`**, a Stop hook writing one deterministic facet
  row per session from data `ingest_session` already stored. No LLM call, no
  network. Runs after `ingest_session`, before `memory_capture`. Writes NULL,
  not a fabricated 0, for counts on sessions that were never ingested.
- **`skills/atlas-doctor/`**, promoted out of `atlas-setup` into its own
  skill. Five phases: enrich pending facets, mine findings, ask the user per
  finding (apply / skip / modify) via `AskUserQuestion`, apply what is
  accepted as real edits, then record a baseline and re-measure later into
  `improved` / `no_change` / `regressed`. Not a report generator and not a
  prompt vending machine.
- **`MINERS` registry in `atlas_doctor.py`** with 8 miners and a CLI
  (`--mine`, `--list-findings`, `--set-status`, `--baseline`, `--remeasure`,
  `--pending-facets`, `--json`). Findings dedupe on a UNIQUE fingerprint, so
  re-running updates rather than duplicating.
- **`memory_capture` now records refusals.** Both `atlas_memory.add()` call
  sites gained an `else` branch writing a `memory_drop` row to
  `friction_events` and surfacing it on stderr. Atlas's own
  `mine_memory_capture_silent_drop` miner reported this defect before the fix
  and reports nothing after.

**Fixed**

- **`completion_gate` conditions (f) and (g) rescoped.** Both now consider
  only files the current run wrote, via the atlas_db run signal, instead of
  the whole git working tree. A dirty tree inherited from an earlier session
  no longer blocks a run that touched nothing, and (f) warns rather than
  blocks when a run wrote no non-docs files.
- **SECURITY: secrets were trackable inside every allowlisted folder.**
  `.gitignore` declares its secret patterns above the allowlist, and last rule
  wins, so every `!docs/<subdir>/**` and `!.atlas/<subdir>/**` entry re-admitted
  them. Before the fix `git check-ignore` proved `docs/decisions/id_rsa`,
  `docs/audits/secret.key`, `docs/specs/id_rsa` and `customers_dump.sql` were
  all committable. Only `.env` was safe, via its own post-allowlist rule. A
  terminal re-exclusion block now mirrors the full secret vocabulary and must
  remain the last rules in the file. Pre-existing defect, not introduced by
  this release.

**Not shipped**

- The anonymized feedback exporter was built and then removed. An adversarial
  verifier proved it leaked MCP connector UUIDs, vendor tool names and
  internal skill codenames into a payload intended to be shared publicly. See
  `docs/decisions/no-anonymized-feedback-exporter-without-designed-in-redaction.md`.
  The underlying facet and finding data still accumulates, so it can be rebuilt
  with redaction designed in rather than retrofitted.
- Gate-block persistence is not implemented, so `facets.gate_block_count`
  stays NULL.

Evidence: `python3 -m pytest scripts hooks -q` from `plugins/atlas` gives
1045 passed with one pre-existing failure (`test_connectors_wiring`, confirmed
unrelated by reproducing it on a clean stashed tree).

## 5.3.0 (2026-07-31)

All 10 vendored MCP connectors fixed: `.gitignore` had `*.mcpb`, so the 10
bundles were never committed, and an installed plugin's `mcp/<name>/` folder
held only `extract.sh` + `launch.sh` with nothing for `launch.sh` to launch.
Zero `mcp__plugin_atlas_*` tools existed in any session. `.mcpb` is also a
Claude Desktop installation format Claude Code plugins cannot execute
natively (`code.claude.com/docs/en/plugins-reference.md`), so the
extract-and-exec wrapper was never a viable plugin mechanism.

- **Replaced `.mcpb` + `launch.sh` + `extract.sh` with one self-contained
  ESM bundle per server**: `mcp/<key>/server.mjs`, tsup `noExternal:[/.*/]`,
  no `dist/`, no `node_modules/`. Removed the 4 domain subfolders (`hr`,
  `it-operations`, `microsoft-365`, `security`), the 8 shell scripts, and
  the 10 `.mcpb` bundles. One folder per connector key: auvik, blumira,
  cipp, connectwise, knowbe4, ninjaone, paylocity, spanning, threatlocker,
  vanta. `mcp/` went from 31 MB to 4.3 MB.
- `.mcp.json`: all 10 entries rewired to `command: "node"`, `args:
  ["--import", "${CLAUDE_PLUGIN_ROOT}/mcp/_env/load.mjs",
  "${CLAUDE_PLUGIN_ROOT}/mcp/<key>/server.mjs"]` (`.mcp.json:99-105` for
  ninjaone).
- **New preloader `mcp/_env/load.mjs`**, dependency-free ESM: loads
  `ATLAS_ENV_FILE` (default `${CLAUDE_PLUGIN_ROOT}/.env`) with override
  semantics, then promotes `CFG_<NAME>` to `<NAME>` only when `<NAME>` is
  unset, non-empty, and not an unexpanded `${...}` literal (`load.mjs:5-34`).
  Never writes to stdout, since stdout is reserved for JSON-RPC.
- **Credential precedence changed**: `.env` now beats the plugin's
  `userConfig` Keychain values (which remain as fallback). Node's
  `--env-file` does not override variables already in the environment, so
  `userConfig` would otherwise always win. Added `.env.example` covering
  all 40 credential variables, commented, no values.
- `.gitignore:307-314` allowlists `plugins/atlas/mcp/` (re-included after
  the generic `dist/`/`node_modules/` excludes) so the bundles actually
  ship; `plugins/atlas/.env` stays re-excluded (`.gitignore:339-340`).
  `*.mcpb` rule retained.
- Marketplace cleanup: removed the stray root `marketplace.json` (duplicated
  all 3 plugins, produced 6 cards for 3 plugins in the plugin browser);
  `plugins/programmer/.claude-plugin/plugin.json:5` author corrected
  `"Jerry"` -> `"w159"`; corrected stale skill counts in
  `.claude-plugin/marketplace.json:4,13` ("22 plainly named skills" -> 20,
  "16 task skills" -> 14).
- Version 5.2.0 -> 5.3.0. Minor bump: new capability (bundled ESM connector
  mechanism, `.env` credential precedence) plus a bug fix (all 10
  connectors restored from completely dead to working), no breaking change
  to the plugin's own interface.

Known limitation, recorded honestly: Claude Code has no per-MCP-server
enable/disable, only plugin-level `defaultEnabled`
(`plugins-reference.md:509-518`). All 10 servers load together; those
without credentials sit in a reduced diagnostic mode.

Evidence (independently verified by a fresh-context verifier): all 10
servers complete an MCP initialize handshake and return `tools/list`
(auvik-mcp 0.4.2 39 tools, blumira-mcp 1.1.5 2 credential-gated, cipp-mcp
0.2.2 43, connectwise-manage-mcp 1.5.2 2 without credentials/52 with,
kaseya-spanning-backup-mcp 1.1.3 14, mcp-server-knowbe4 1.1.2 30,
ninjaone-mcp 1.6.2 26, paylocity-mcp 0.1.4 16, threatlocker-mcp 1.3.0 18,
vanta-mcp 0.2.3 28), all exit cleanly. `ninjaone/server.mjs` copied alone
into an empty temp dir ran and returned its full 26-tool list with no
`node_modules` present. All 10 bundles confirmed git-addable; `.env`
confirmed ignored. 40 `userConfig` keys reconcile exactly across
`plugin.json`, `.mcp.json`, and `.env.example` with none renamed, dropped,
or orphaned. Credential precedence verified in all four cases. Preloader
stdout-safety verified against malformed input, a missing file, and a
directory passed instead of a file: zero stdout bytes, never throws.

Not yet verified: working from an installed plugin cache, since that
requires this commit to be pushed first.

## 5.2.0 (2026-07-28)

Stop-hook loop guard, generalized. An earlier point fix patched
`memory_capture.py` directly for a Stop-hook loop that burned a usage
limit; the invariant it enforced (a Stop hook must not re-emit identical
feedback forever) was still hand-implemented per hook, so a new hook would
inherit nothing. This release centralizes it.

- **New shared module `scripts/atlas_hook_guard.py`** (about 218 lines):
  `read_payload()`, `should_run(payload, hook_name, window_seconds=None)`,
  `emit(payload, hook_name, message)`. Per-session JSON state at
  `~/.atlas/hookstate/<session_id>.json` (override: `ATLAS_HOOKSTATE_DIR`).
  Tracks `last_run` per hook, `stop_events` for the circuit breaker, and
  emitted message hashes (sha256, first 16 hex chars).
- **Session circuit breaker.** `STOP_BURST_LIMIT = 5` Stop events within
  `STOP_BURST_WINDOW = 120` seconds trips it for the rest of the session,
  silencing every atlas Stop hook. A per-hook throttle can only ask "have I
  spoken recently"; only the breaker sees the whole Stop chain thrashing.
  Notice goes to stderr only, never stdout.
- **All five Stop hooks rewired to the guard**, each keeping its previous
  throttle window: `nudge.py` 900s, `auto_skill.py` 600s,
  `memory_capture.py` 900s; `ingest_session.py` and `completion_gate.py`
  carry no throttle of their own (breaker only).
- **`completion_gate.py` uses `should_run()` only, not `emit()`.** Its
  definition-of-done block message must repeat identically every Stop
  until the conditions are actually met; content-hash dedupe would
  silently defeat the gate. Only the breaker can silence it.
- `memory_capture.py` keeps its own fact-level seen-marker
  (`~/.atlas/.memory_capture_seen`) separately from the guard's
  message-level dedupe; the two track different things and both stay.
- Version 5.1.1 -> 5.2.0. Minor bump: new capability (the guard module and
  breaker) plus a bug fix, no breaking change.

Evidence: 23 passed in `test_atlas_hook_guard.py`; 129 passed across the
five wired hook suites; 562 passed in `scripts`; 427 passed in `hooks`;
ruff clean. Incident replay against the real `memory_capture.py` hook (4
calls about 1s apart): call 1 emitted `additionalContext`, calls 2-4 emitted
nothing, exit 0 throughout. Breaker probe at a 13s cadence blocked at Stop 6
(t=65s); a legitimate 5-Stops-over-10-minutes cadence never trips; the
breaker is per-session (tripping session A does not silence session B).
Fail-open held under ten adversarial probes (corrupt JSON state, state path
as a directory, chmod 000 state dir, malformed stdin, missing `session_id`,
poisoned schema).

## 5.1.1 (2026-07-17)

Audit remediation: every reproduced defect from 2026-07-17_atlas-audit.md
fixed and verified (972+ tests, 0 failures).

- **SessionStart context restored.** `hooks/session_boot.py` emitted
  `additionalContext` at the top level of its JSON output, which Claude
  Code silently ignores; it is now nested under
  `hookSpecificOutput.hookEventName: "SessionStart"`. Same fix applied in
  `memory_capture.py`, `nudge.py`, and `auto_skill.py`. The boot, memory,
  and resume context now actually reaches the model.
- **`/atlas` skill loads.** The plugin-root `SKILL.md` was inert (a
  root SKILL.md only loads when the plugin has no `skills/` directory);
  moved to `skills/atlas/SKILL.md`. The plugin now ships 22 skills. The
  phantom `atlas-grafana` menu entry was removed.
- **Self-improvement loop closed.** `scripts/skill_factory.py` wrote
  generated skills to `~/.atlas/skills/`, which Claude Code never loads;
  it now writes to `~/.claude/skills/` (override: `ATLAS_SKILLS_DIR`,
  honors `CLAUDE_CONFIG_DIR`). `atlas_curator.py` follows the same
  resolution. The auto path no longer crashes on a schema-less DB
  (`no such table: runs` is now a soft no-op).
- **Trigger flags reconciled.** Ten task skills shipped with
  `disable-model-invocation: true` (unreconciled context-optimizer
  output); restored to auto. Manual skills are exactly `atlas` and
  `atlas-setup` (22 skills: 2 manual, 20 auto).
- **resume_block fixed.** `session_boot.resume_block()` returned None
  for atlas-ctx-only resumes because the DB was opened without `init()`;
  fixed, own test now passes.
- **CLI hardening.** `build_hub.py` gained argparse (previously
  `--help` created a literal `--help/hub/` directory); `atlas_memory`,
  `atlas_curator`, `atlas_context_optimizer`, `skill_factory`, and
  `atlas_db` now exit 2 with usage on unknown commands (previously
  exit 0).
- **Prompt-optimizer timeout.** `hooks.json` now sets `"timeout": 120`
  on the UserPromptSubmit entry (Claude Code's 30 s default killed the
  optimizer path).
- **Docs and manifests reconciled to reality.** Hook count corrected to
  11 (was variously 8 and 10), skills to 22, `27 skills + 23 agents`
  stale claim removed, versions unified on 5.1.1,
  `manual-vs-auto-map.md` rewritten, malformed
  `..`atlas-orchestrate`/...` reference paths repaired,
  `plugin-health.py` path citations corrected, doctor's documented
  checks matched to `atlas_doctor.py` reality. `plugins/README.md`
  rewritten (previously described 11 plugins that do not exist in this
  repo); stale Task Master `plugins/CLAUDE.md` removed;
  `.kimi-plugin/marketplace.json` now lists `atlas` and `armada`.
- **Hygiene.** Tracked `.coverage` artifacts untracked and removed;
  caches cleaned and gitignored; `lint_skill_names.py` wired into the
  test suite (was referenced by nothing); strict-YAML frontmatter fixed
  in three skills; `atlas-gitignore` argument-hint normalized.

## 5.1.0 (2026-07-16)

Wiring-repair patch: connector MCP registration fixed, evidence paths
unified on the 5.0.1 convention, and portability holdouts removed.

- **`.mcp.json` moved from `.claude-plugin/` to the plugin root.** The
  manifest's `mcpServers: "./.mcp.json"` resolves relative to the plugin
  root per the Claude Code plugin spec, so all 10 connector servers
  (auvik, blumira, cipp, connectwise, spanning, knowbe4, ninjaone,
  paylocity, threatlocker, vanta) were silently never registered.
  `scripts/test_connectors_wiring.py` and
  `skills/atlas-setup/references/connectors.md` updated to the new path.
- **Evidence path unified.** `agents/ui-runtime-tester.md` and
  `agents/db-prober.md` directed evidence writes to `docs/evidence/`,
  which `hooks/completion_gate.py` never reads; both now write to
  `.atlas/evidence/`.
- **Audits location unified on `docs/audits/`.** The atlas-setup scaffold
  tree showed `audits/` under `.atlas/`, contradicting
  `scaffold_docs.py` (creates `docs/audits/` and refuses to scaffold over
  `.atlas/audits/`), atlas-audit (writes), and atlas-launch (reads). The
  tree and the completion-gate docstring now match the code.
- **Operating-contract fallback anchored.** 14 task skills told the model
  to fall back to a skill-relative `references/operating-contract.md`
  that exists only at the plugin root; all now use
  `${CLAUDE_PLUGIN_ROOT}/references/operating-contract.md`.
- **Rename residue and portability fixes.** atlas-launch no longer says
  "use after atlas-audit or atlas-audit"; atlas-audit's boundary section
  no longer defers to itself (names CODE vs ARCHITECTURE mode);
  atlas-wiki drops a hardcoded `/Users/...` path; atlas-db-audit anchors
  the read-only SQL guard at
  `${CLAUDE_PLUGIN_ROOT}/hooks/validate-readonly-query.sh`.
- **ASCII sweep.** 18 lines of em dashes removed across
  `agents/docs-curator.md`, both `docs-ssot.md` references,
  `atlas-setup/SKILL.md`, and `atlas-setup/references/install.md`.

## 5.0.1 (2026-07-14)

Docs-consolidation patch: `.atlas/docs/` retired, `docs/` is now the sole
project-documentation single source of truth. `.atlas/` never contains a
`docs/` subdirectory; it holds only atlas's own internal state (evidence,
audits, ephemeral `.run/`).

- **`.atlas/docs/` deleted.** Project documentation (CHANGELOG.md,
  ROADMAP.md, AGENTS.md, architecture/, features/, specs/, plans/,
  reference_files/, wiki/, lessons/) lives only under `docs/`.
  Atlas-internal state moved directly under `.atlas/`: `.atlas/evidence/`,
  `.atlas/audits/`, `.atlas/.run/`.
- **`scripts/scaffold_docs.py` rewritten.** Now scaffolds `docs/` and
  `.atlas/` (evidence/, audits/) from a single `<repo-root>` argument
  (previously took a `.atlas/docs` path directly). Refuses (exit 1) to
  scaffold over a non-empty legacy `.atlas/docs/` rather than silently
  warning and proceeding. `test_scaffold_docs.py` rewritten to match
  (idempotent no-op, never-creates-legacy-dir, and legacy-guard tests).
- **`hooks/completion_gate.py` rewritten.** `_find_ssot` (returned the
  `.atlas/docs/` dir) replaced by `_find_root` (returns the project root
  holding `docs/`); evidence/findings checks now read `.atlas/evidence/`
  and `.atlas/.run/findings.json` directly, CHANGELOG/ROADMAP checks read
  `docs/`. `test_completion_gate.py` rewritten to match (53 tests, all
  passing).
- **`hooks/dispatch_tripwire.py` fixed.** `_is_orchestration_path` now
  recognizes both `docs/` and `.atlas/` as orchestration-owned (previously
  only `.atlas/docs/`), so inline edits to either tree are correctly
  exempted from the inline-edit deny tier. `test_dispatch_tripwire.py`
  updated.
- **`hooks/session_boot.py`** advisory message updated to say `docs/ SSOT`.
- **`skills/atlas-wiki/scripts/check_wiki_freshness.sh`** now compares
  `docs/architecture/` against `docs/wiki/diagrams/`.
- Every `.atlas/docs/*` path reference across `plugins/atlas/skills/**`
  (SKILL.md files, `references/*.md`, `templates/*`) and
  `plugins/armada/skills/armada/references/org-config-schema.md`
  rewritten: durable/project paths now read `docs/*`; atlas-internal paths
  now read `.atlas/evidence/`, `.atlas/audits/`, `.atlas/.run/`. The two
  `docs-ssot.md` copies (atlas-orchestrate, atlas-loop) rewritten in full
  to document both trees, their ownership, and the legacy-guard behavior.
- Root `README.md` and `.gitignore` updated: `docs/` is stated as the sole
  SSOT (the prior "dual source of truth" clarification is retracted), and
  `.atlas/evidence/`, `.atlas/audits/` are allowlisted for tracking while
  `.atlas/.run/` stays gitignored.

## 5.0.0 (2026-07-12)

Skill consolidation driven by session forensics: a mined 4.7-hour production
session (38 dispatches, 1 skill auto-invocation) showed the mythological names
never routed, the fleet was 3x its working set, and verifiers confirmed changes
the running app contradicted. Breaking release.

- **Mythological names retired; fleet collapsed 27 -> 21 skills.**
  atlas-metis -> atlas-orchestrate; atlas-chronos -> atlas-loop;
  atlas-odysseus -> atlas-ux-test. atlas-athena, atlas-ariadne, and
  atlas-argus merged into atlas-audit (code / architecture / self modes,
  the demoted bodies live on as references/architecture-map.md and
  references/self-telemetry.md). atlas-olympus, atlas-hephaestus,
  atlas-hermes, and atlas-doctor merged into atlas-setup (onboard /
  install / connectors / repair modes; scripts/atlas_doctor.py is
  unchanged and still wired at SessionStart). atlas-nestor (skill-stacking
  concierge) deleted: a concierge over a smaller fleet is routing overhead.
- **armada split into its own plugin** (`plugins/armada`): the 3.0 MB
  org-deployment tree and the 11 armada-* department agents moved out of
  atlas; atlas alone now carries 12 core agents. New marketplace entry.
- **Runtime-evidence gate.** agents/verifier.md and the atlas-orchestrate
  definition-of-done now require runtime parity for a `verified` verdict:
  user-facing changes need an atlas:ui-runtime-tester pass or observed
  live behavior in the same wave; schema-touching backend changes need
  migration parity with the environment the user runs (suites that
  `create_all` their own schema do not count). Motivated by the mined
  session where every backend gate ran against in-memory SQLite while dev
  sat at migration rev 129.
- **Writers never share a tree.** Law 2 hardened: any wave with more than
  one writing agent uses `isolation: "worktree"` per writer or serializes;
  "they touch different files" is explicitly not an exemption.
- **Manifests made honest.** plugin.json, .kimi-plugin/plugin.json,
  marketplace.json, README.md, and the setup references
  (skill-routing.md, manual-vs-auto-map.md, recommendation-engine.md)
  rewritten for the 21-skill fleet; the stale 18-file commands/ tree
  claim removed from README (the directory does not exist).
- dispatch_tripwire.py ORCH_SKILLS and atlas_context_optimizer.py
  CORE/NICHE lists deduplicated for the merged names; optimizer tests
  updated (atlas-wiki replaces atlas-nestor as the niche fixture).
- README.md follow-up: 2 high-severity defects caught by atlas:completeness-critic
  (Kimi manifest armada false-positive, mcp_servers _shared omission) corrected;
  new README 343 lines, US-ASCII, 0 banned chars. See docs/CHANGELOG.md 2026-07-12
  follow-up entry.

## 4.0.0 (2026-07-11)

Skills mastery rebuild: rebuild the full 184-skill fleet (28 top-level
plus 156 armada across 11 departments) to the Claude Code Skills Mastery
Framework standard. The run is complete and verified: S1 through S8 are
green (S7 armada all 11 departments verified, S8 scaffold verified), and
S10 content fixes are verified. The only remaining items are advisory:
9 reserved placeholder directories with no SKILL.md yet (listed below).

- **Mastery framework standard applied.** Every skill now follows the
  three-layer progressive disclosure standard (L1 metadata, L2 SKILL.md
  body under 500 lines, L3 references/scripts/templates loaded on
  demand). The authoritative spec lives at
  plugins/atlas/skills/atlas-olympus/references/mastery-framework.md
  (frontmatter fields, the L1/L2/L3 budget rules, and the explicit note
  that `triggers:` is NOT a real Claude Code field and auto-trigger comes
  only from `description` plus `when_to_use`).
- **Olympus rebuilt as the manual onboarding layer.** atlas-olympus is
  one of only two manual skills in the fleet. Its frontmatter carries
  `disable-model-invocation: true`
  (plugins/atlas/skills/atlas-olympus/SKILL.md:5). It gained
  references/mastery-framework.md, references/manual-vs-auto-map.md,
  references/graphify-wiring.md, references/skill-routing.md, and
  references/recommendation-engine.md. The
  scripts/scaffold_docs.py deterministic scaffolder builds the 12-folder
  .atlas/docs/ tree from templates/ (verified idempotent, exit 0).
- **Gate flips: 2 manual, 26 auto.** Only atlas-olympus and atlas-doctor
  keep `disable-model-invocation: true`; the other 26 top-level skills
  are auto-trigger. Verified by grep for `disable-model-invocation`
  across plugins/atlas/skills/*/SKILL.md, which returns exactly
  atlas-doctor/SKILL.md and atlas-olympus/SKILL.md.
- **Inert `triggers:` field removed.** The atlas-invented `triggers:`
  frontmatter field is not a real Claude Code field and was removed from
  the armada skills; its keywords were folded into `description` and
  `when_to_use`.
- **allowed-tools pre-approval.** Skills gained `allowed-tools`
  frontmatter pre-approving safe read-only tools, and the armada
  department skills gained per-department MCP allowed-tools scoping
  (for example, it-ops gets auvik, ninjaone, connectwise, spanning
  wildcards that match the real .mcp.json server names; m365 gets cipp,
  microsoft-graph, microsoft-docs).
- **context:fork on isolation skills.** The research and isolation
  skills (ariadne, athena, argus, nestor) gained `context:fork` so their
  tool output does not pollute the parent context. Syntax confirmed
  against the Anthropic claude-code-setup skills reference.
- **Data interactive-dashboard-builder split.** The 786-line
  data/interactive-dashboard-builder SKILL.md was split into a 235-line
  SKILL.md plus references/interactive-dashboard-reference.md, keeping
  the SKILL.md under the 500-line L2 budget
  (plugins/atlas/skills/atlas-armada/departments/data/skills/interactive-dashboard-builder/SKILL.md).
- **Finance audit-support 5-way split.** The finance audit-support skill
  was split into an 80-line SKILL.md plus five references, all under 400
  lines: control-types.md, deficiency-classification.md,
  sample-selection.md, sox-testing-methodology.md, workpaper-standards.md
  (plugins/atlas/skills/atlas-armada/departments/finance/skills/audit-support/references/).
- **atlas-wiki producer skill added.** A new auto-trigger top-level
  skill atlas-wiki (198-line SKILL.md) invokes the repo-root graphify
  skill to render .atlas/docs/wiki/ diagrams from .atlas/docs/architecture/.
  It ships scripts/check_wiki_freshness.sh, which compares the newest
  mtime under .atlas/docs/wiki/diagrams/ against .atlas/docs/architecture/
  and emits FRESH, MISSING, or STALE (exits 0, 0, 1). This brings the
  top-level skill count to 28 (was 27).
- **m365 Microsoft Learn citations.** The m365 department skills gained
  references/microsoft-graph-api.md across 19 skills with 53-plus
  learn.microsoft.com citations.
- **.atlas/docs/ SSOT scaffolded.** The 12-folder durable docs tree
  (AGENTS.md, architecture/, audits/, CHANGELOG.md, evidence/, features/,
  lessons/, plans/, reference_files/, ROADMAP.md, specs/, wiki/) is
  scaffolded and non-empty. This tree is gitignored so it produces no
  git-diff entry; the tracked docs that move with the code are this
  CHANGELOG and plugins/atlas/README.md.
- **Subagent squad count corrected.** The README "Subagent squad" count
  was stale (said 18 and 12). Verified count is 23
  (plugins/atlas/agents/ holds 23 agent files; confirmed by
  plugin-health.py reporting 23 agents).

Additional verified fixes (S10 content pass):
- **Security audit-rubric directive.** Three security SKILL.md files
  (audit-forensics, evidence-gap-hunter, framework-audit-readiness)
  gained a one-line L2 read-directive to references/audit-rubric.md,
  fixing an orphaned reference (orphaned-ref fix).
- **Engineering Sentry allowed-tools corrected.** Five engineering
  Sentry skills (sentry-api-patterns, sentry-issue-triage,
  sentry-error-investigation, sentry-release-health,
  sentry-seer-root-cause) had allowed-tools corrected to
  mcp__io_github_getsentry_sentry-mcp__* (the real server key
  io.github.getsentry/sentry-mcp).
- **Olympus cleanup.** atlas-olympus had `import os` removed and
  allowed-tools corrected to Bash(python3:*); the scaffold runs 12/12
  idempotent.
- **manual-vs-auto-map.md updated.** atlas-wiki added; the map now
  lists all 28 top-level skills (2 manual, 26 auto). Resolved.
- **metis em-dash fixed.** The pre-existing em-dash at
  metis/references/multi-stage-planning.md:79 was replaced with plain
  ASCII. Resolved.

Reserved placeholder directories (advisory, not blocking):
Nine empty placeholder directories have 0-line SKILL.md files, are
reserved/planned, and will not auto-trigger. They are not deleted (Law 6
gate-write not authorized):
- hr: new-hire-flow, pay-rate-audit, roster-snapshot (3).
- finance: ramp-api-patterns, ramp-bill-vendor-reconciliation,
  ramp-card-controls, ramp-reimbursement-review, ramp-spend-triage (5).
- engineering: sonarqube-quality-gate (1).

## 3.2.0 (2026-07-11)

Close the two stalled self-improvement items from run 215 and fix the
marketplace-source doctor check that was failing on the real
known_marketplaces.json format.

- **Marketplace-source doctor fix.** `atlas_doctor.py` read
  `mkt["source"]["url"]` but Claude Code's `known_marketplaces.json`
  stores the repo as `{"source": "github", "repo": "owner/name"}`,
  with no `"url"` key. The check now reads `src.get("url") or src.get("repo")`
  so both formats pass. The fix function was updated to handle both
  formats too. Doctor now reports HEALTHY on the real install.
- **Verifier coverage made concrete.** The engine SKILL.md step 3 now
  requires a `docs/.run/findings.json` entry for every
  implementer→verifier pair, with a concrete JSON schema. The
  mechanical rule is stated explicitly: every implementer dispatch
  MUST be followed by a verifier dispatch; pending stages block
  dependents. This closes the stalled improvement where
  `verifier_coverage` was NULL on every recent run because the prompt
  described verification but never gave a writable artifact to track
  it. `multi-stage-planning.md` gains the matching `findings.json`
  format section with rules.
- **Parallel dispatch made mechanical.** Engine SKILL.md step 2 now
  has an explicit batch-dispatch paragraph: independent stages MUST
  go in a single assistant message with multiple Agent tool calls.
  The `parallel_waves` metric is named directly so the orchestrator
  knows it is being measured. This closes the stalled improvement
  where `parallel_waves` stayed at 0-1 despite 16-34 dispatches per
  run because the prompt said "must" but never made batching
  mechanical.
- **Stale agent reference fixed.** `capability-routing.md:41`
  referenced `orc-audit` (a pre-atlas agent name removed in the
  v2.0.0 rename). Now correctly routes to `atlas:explorer`.
- **DB audit agent Write permission constrained.** Three read-only
  DB audit agents (`schema-inventory`, `naming-glossary-audit`,
  `rls-privilege-audit`) had `Write` in their `tools:` frontmatter
  without `disallowedTools` for Edit/MultiEdit. Added
  `disallowedTools: [Edit, MultiEdit, NotebookEdit]` and an
  explicit constraint: "Write is permitted ONLY for the `.audit/`
  output file. Never write to source code, config, schema, or any
  path outside `.audit/`."
- **Observability DB VACUUM.** Reclaimed 755MB of space from the
  July 9 observer purge that removed rows but never compacted the
  file. DB went from 803MB to 48MB.

## 3.1.3 (2026-07-10)

Close the rest of the Windows-invalid-path class. An independent atlas:verifier
confirmed the 3.1.2 fix but flagged that the same defect was still live in three
untouched writers: atlas-chronos's `loops/<id>.md`, and the atlas-metis naming
conventions (`docs/plans/<slug>.md`, `docs/features/<feature-slug>.md`,
`docs/runs/<id>/`, etc.) that every atlas-metis task composes. 3.1.2 fixed only
the two audit skills; 3.1.3 closes the general case.

- **Canonical slug rule.** `atlas-metis/references/docs-ssot.md` "Naming
  conventions" now defines one filesystem-safe slug algorithm for every `<slug>`,
  `<id>`, `<scope>` it lists, with the Windows-reserved set and reserved device
  names spelled out. This is the single source the other skills point to.
- **atlas-chronos.** `SKILL.md` loop-creation step now requires `<id>` to be a
  filesystem-safe slug and references the canonical rule.
- **session-lifecycle.** The `docs/runs/<id>/` archive note now requires a
  filesystem-safe id, referencing the canonical rule.
- **Why it matters.** docs-ssot naming is load-bearing for all atlas-metis
  output, not just audits; a raw `frontend:auth` task name flowing into
  `docs/plans/` would have reproduced the exact same checkout failure.

## 3.1.2 (2026-07-10)

Filesystem-safe audit filenames. atlas-ariadne and atlas-athena wrote
per-feature and per-finding files from raw, model-chosen names. When a name
carried a colon (e.g. `charts/frontend:public-site-and-auth.md`), Git on Windows
rejected the whole checkout with `error: invalid path`, blocking everyone from
syncing the repo. The generators now slug every filename before writing.

- **Slug rule.** `atlas-ariadne/SKILL.md` gains a "Filename safety" section:
  lowercase, replace any character outside `a-z 0-9 . _ -` (the Windows-reserved
  set `< > : " / \ | ? *` plus spaces) with `-`, collapse and trim, guard against
  reserved device names and slug collisions. The human-readable name still heads
  the file, so nothing is lost.
- **Both write points constrained.** Inline reminders at the `charts/<feature>.md`
  and `handoffs/<system>.md` writes, plus slugged placeholders in the output tree.
- **Sibling skill covered.** `atlas-athena/SKILL.md` shared the same latent
  exposure via `handoffs/<finding-id>.md`; it now carries the matching constraint.
- **Scope note.** `build_hub.py` only reads existing handoff files and writes
  fixed names, so it was never a source; the fix is in the orchestrator prompts.

## 3.1.1 (2026-07-10)

Phase glyphs in the status header. The `ATLAS | <phase> | <state>` line now
carries a per-phase emoji so the current stage reads at a glance in the
terminal, where markdown offers no color and ANSI escapes do not pass through.

- **Glyph vocabulary.** `atlas-orchestrator.md` maps each engine phase to one
  glyph: research 🔍, theory 💡, test 🧪, validate 📋, implement 🔧, verify ✅,
  done 🏁, blocked ⛔. Header format becomes `ATLAS | <glyph> <phase> | <state>`.
- **Scoped ASCII exception.** The plain-ASCII rule now permits exactly the eight
  header glyphs and nothing else; prose stays emoji-free.

## 3.1.0 (2026-07-09)

Enforcement teeth, fork doctrine, multi-agent chronicle, de-overlap. Every change
independently verified (`docs/.run/findings.json` at repo root); 115/115 tests.

- **Arm-early classifier.** `prompt_optimizer.py` arms the orchestration flag on
  substantive engineering prompts (two-tier verb design; `ATLAS_ENGINE_ARM=off`)
  and nudges engine invocation, ending the flag's dependence on a first dispatch.
- **Tripwire deny tier.** `dispatch_tripwire.py` now also runs on PreToolUse:
  denies the 9th undelegated inline op and inline edits to production paths,
  orchestration sessions only; `ATLAS_TRIPWIRE_HARD=off` escape; the PostToolUse
  advisory at 4 is unchanged.
- **Gate condition (g).** `completion_gate.py` blocks Stop when implementer
  dispatches lack paired verifier dispatches (Law 5, machine-enforced), via the
  new `atlas_db.unpaired_implementer_dispatches`.
- **Coverage re-sourced.** `verifier_coverage` derives from the `dispatches`
  table (NULL when no implementer dispatches), replacing the mismatch-prone
  `tool_calls` computation.
- **Fork doctrine.** `subagent-kit.md` routes planner/critic/curator/synthesis
  dispatches to `subagent_type: "fork"` (full-history inheritance,
  `CLAUDE_CODE_FORK_SUBAGENT=1`); verifier/explorer stay fresh-context.
- **Output style auto-applies.** `atlas-orchestrator.md` gains
  `force-for-plugin: true`, trimmed 66 -> 49 lines.
- **Observer pollution fixed + purged.** Ingest excludes
  `.claude-mem/observer-sessions`; `purge_observer_sessions` removed 14,078
  polluted session rows from the live DB (evidence at repo
  `docs/evidence/2026-07-09-observer-purge.md`).
- **Codex chronicle.** `session_logs.agent` column + adapter registry with a
  codex JSONL adapter; `session_ingest.py --backfill-agent codex` ingested 170
  real sessions (idempotent, observer-excluded, secret-scrubbed). Known
  limitation: codex token deltas partially persisted (undercount) - see the
  sextant skill's caveat.
- **De-overlap.** 33/40 frontmatter descriptions rewritten to tight unique
  triggers (plugin description 1548 -> 281 chars); atlas-nestor command is
  routes-only; docs-auditor solely owns docs-drift; no functionality changed.
- **Docs synced.** Engine SKILL.md, hooks-automation.md (seven conditions),
  README hook table, and sextant public-API docs reconciled against the shipped
  code and re-verified claim-by-claim.

## 17.35.0 - 2026-11-21

Agent-roster and spec-conformance hardening pass (audit:
`docs/audits/2026-07-07_atlas-harden/`). No version bump in this pass - release
timing left to Jerry.

- **Removed.** The five `ux-*` agent specs (`ux-cartographer`, `ux-persona`,
  `ux-fuzzer`, `ux-accuracy-oracle`, `ux-reporter`) and `api-usage-map`, each
  checked for live skill/command dispatches before deletion. `atlas-odysseus` is
  now the sole canonical owner of UX testing; `ux-test-swarm.md` collapsed to a
  short pointer at that skill.
- **Routing gained three rows.** `skills/atlas-metis/references/capability-routing.md`
  now routes to atlas-hephaestus (project boot/onboarding), atlas-metis's own
  self-entry (orchestration), and atlas-nestor (skill selection), and annotates the
  built-in/global agent-type mentions it references (`codebase-explorer`, `Explore`,
  `Plan`, `debugger`, etc.) as external to `plugins/atlas/agents/`.
- **Spec conformance.** All 12 remaining agent specs gained a structured
  Report-back section and explicit grounding rules: "I don't know" is a valid
  result, every claim must cite what was actually read, and unproven gaps stay
  marked `[unverified]`.
- **Marketplace repointed** from the stale fork to canonical `w159/tech-tools`;
  `atlas_doctor` now reports healthy with 0 problems.
- **Dev caches gitignored** so pytest/ruff cache debris and similar runtime
  artifacts stop showing up as untracked noise.

## 2.6.0

Single-sourcing release: atlas no longer carries its own copy of the ten vendor MCP
connectors. All ten `.mcpb` bundles (plus `mcp/launch.sh` and `mcp/extract.sh`, ~27 MB
total) were byte-identical duplicates of the copies already shipped by the domain
plugins (verified by SHA-256) - the domain plugins are now the single source.

- **Removed.** `plugins/atlas/mcp/` (10 `.mcpb` bundles + `extract.sh` + `launch.sh`)
  and `plugins/atlas/.claude-plugin`'s `mcpServers` key and its `.mcp.json`. The
  `userConfig` block (all vendor credential keys) was removed from
  `.claude-plugin/plugin.json` - those keys belong to the domain plugin that owns
  each vendor: it-operations (auvik, connectwise-manage, ninjaone, spanning),
  security-compliance (blumira, knowbe4, threatlocker, vanta), microsoft-365 (cipp),
  hr-payroll (paylocity).
- **atlas-hermes rewritten** as the cross-plugin connector setup guide: detects which
  domain plugins are installed (`~/.claude/plugins/installed_plugins.json`, or advises
  `/plugin`), shows enabled/disabled state per vendor by reading the *owning* plugin's
  config, and directs credential entry to that plugin's `/plugin config` - never to
  atlas. `vendors.md` updated to the same model, plus a migration note.
- **Stale references swept**: `skills/atlas-metis/references/capability-catalog.md`,
  `skills/atlas-metis/SKILL.md`, `scripts/discover_capabilities.py`,
  `commands/atlas.md`, and `README.md` no longer claim atlas ships or bundles vendor
  connectors.
- **MIGRATION.** Credentials previously configured on atlas's own plugin config (e.g.
  `paylocity_client_id`) must be re-entered on the owning domain plugin via `/plugin`
  config - atlas's copies of those `userConfig` keys are gone. Run atlas-hermes's
  no-args status scan to see current enabled/disabled state per connector.

## 2.5.0

Connective-tissue release: the orchestration machinery now engages deterministically
instead of depending on the model remembering prose, and the definition-of-done gate
covers the full docs contract (audit findings 2026-07-03).

- **Auto-set orchestration marker.** `hooks/dispatch_tripwire.py` now flags the session
  orchestrating when an orchestration skill (atlas-metis, atlas-athena,
  atlas-ariadne, atlas-odysseus, atlas-chronos) is invoked via the Skill tool or when
  an `atlas:*` subagent is dispatched. The manual `mark-orchestrating` CLI remains as a
  fallback. hooks.json PostToolUse matcher extended with `Skill`. 4 new tests.
- **Completion gate widened 3 -> 6 conditions.** `hooks/completion_gate.py` now also
  requires `docs/ROADMAP.md` non-empty (d), root `README.md` non-empty (e), and no docs
  drift (f): if non-docs files changed this run but no `docs/` file did, the Stop blocks
  once and directs an `atlas:docs-curator` dispatch - drift was previously advisory-only.
  4 new tests incl. an end-to-end git-drift case.
- **Elicitation posture reversed.** atlas-metis SKILL.md and `/atlas-prompt` previously
  forbade asking the user anything; both now run one AskUserQuestion round (max 3
  questions, options + recommendation) when goal/scope/acceptance stay ambiguous after
  discovery. Discovery still answers "where/what is broken"; the user answers "what
  outcome do you want."
- **Living knowledge graph hook-in.** `agents/docs-curator.md` step 5: regenerate
  `graphify-out/graph.json` via the graphify skill whenever shipped changes touched source
  and a graph exists - the gate's drift condition makes this deterministic instead of
  optional.
- **Leftovers removed.** Deleted 5 orphan pre-rename skill dirs (atlas-connectors,
  atlas-loop, atlas-operating-contract, atlas-self-improving, atlas-uxt-swarm),
  `__pycache__`/`.ruff_cache` debris, and stale installed caches (1.0.1, 1.2.0) plus the
  obsolete w159-tech-tools marketplace clones. Verified dispatch logging live
  (90 rows in `~/.atlas/atlas.db` dispatches, incl. same-session Agent dispatches).
- **New skill + command: atlas-nestor.** AskUserQuestion-driven skill stacking: elicits
  the goal (one round), inventories the skills actually installed this session, composes
  an ordered Skill-invocation chain (atlas-metis rides along for anything substantive),
  confirms the stack with the user, then executes stage by stage. Counts: 9 skills,
  18 launchers.
- **Elicitation across every skill.** All nine skills now state when to use
  AskUserQuestion dynamically - architect (install/seed consent as multiSelect),
  cartographer (multi-root pick), survey (audit depth), expedition (target/tier),
  orbit (loop candidates + cadence), sextant (lens pick, asset-audit verdicts),
  harbor (connector multiSelect), engine + stacks (goal/scope/acceptance) - always
  "ask what only the user owns, discover everything else, one round max."
  `references/subagent-kit.md`: subagents never AskUserQuestion; they return
  `DECISION NEEDED:` lines the orchestrator batches into one question round.
- **atlas-doctor: two new checks + counting fix.** `stale-assets` scans the installed
  copy, marketplace clone, and user-level skills/agents dirs for renamed/deprecated
  ghosts (atlas-connectors/loop/operating-contract/self-improving/uxt-swarm, pre-plugin
  orchestrate/uxt-swarm/self-improving/connector-ops, and the orc-* agent squad);
  `--fix` quarantines them into a timestamped trash dir (reversible move, never rm).
  `orchestration-wiring` verifies the tripwire sees Skill/Agent/Task and auto-marks -
  the exact wiring whose absence made subagent discipline silently never engage.
  `count_assets` now counts only real assets (dirs with SKILL.md, .md files), fixing
  the phantom "skills": 9 caused by .DS_Store. 5 new tests.
- **Ghost cleanup executed.** Quarantined from the live user dirs: skills
  orchestrate.backup-*, uxt-swarm, self-improving, connector-ops (SKILL.md-less
  skeletons) and 36 orc-* agent files (the deprecated pre-atlas squad) - these were the
  "old variants" polluting the slash/agent pickers.
- Docs reconciled: `references/hooks-automation.md` (6-condition gate, auto-marker incl.
  atlas-nestor), SKILL.md definition-of-done and first-action sections, plugin.json and
  marketplace.json descriptions (nine skills, 18 launchers, elicitation posture).

## 2.4.0

atlas-doctor: detect and repair the plugin-rollback failure mode found 2026-07-01, where
the tech-tools marketplace entry tracked a stale fork (henssler-financial) with autoUpdate
on, so every marketplace update silently rolled atlas back to 1.0.1 and the subagent
engine, hooks, and skills disappeared with no error.

- **`scripts/atlas_doctor.py`.** Eight checks (CHECK), auto-repair with `--fix` (SET),
  re-check after fixing (VERIFY): marketplace source vs the canonical repo named in the
  plugin's own manifest, clone remote, installed-vs-marketplace version sync, rollback
  tripwire against a high-water mark in `~/.atlas/doctor-state.json`, install-path
  integrity incl. `.orphaned_at` GC markers, hooks wiring, and asset inventory.
  Exit 0 healthy/remediated, 1 problems remain, 2 internal error. 7 unit tests
  (`scripts/test_atlas_doctor.py`) recreate the incident in a sandbox.
- **`/atlas-doctor` command.** Runs the script, explains each PASS/FAIL, offers `--fix`,
  and reminds that `/reload-plugins` is needed after repair.
- **SessionStart rollback guard.** `atlas_doctor.py --hook` wired as a second SessionStart
  hook: warn-only, always exits 0, so a future downgrade announces itself at the top of
  the session instead of silently degrading atlas.

## 2.3.0

Atlas cohesion program (WS1-WS5) plus adoption follow-ups; each workstream independently
reviewed before merge. Plans/evidence under `docs/audits/2026-06-29_atlas-cohesion/`.

- **Orchestration marker (WS1).** Per-session `runs.orchestrating` flag set via the
  `mark-orchestrating` CLI; dispatch tripwire, completion gate, and nudge gate on it so
  non-orchestration sessions are never nagged or blocked. Hook inventory reconciled to 8.
- **Recall signal (WS2).** `record_recall` + `record-recall <session> hit|miss` CLI; the
  engine Orient step records recall hit/miss. Survives `derive_run_metrics`.
- **graphify scoping (WS3).** Per-root scoping + non-interactive size gate
  (`GRAPHIFY_NONINTERACTIVE`); repo `.graphifyignore`. Audits no longer stall on monorepo scope.
- **Knowledge-graph hub + launcher (WS4).** `scripts/build_hub.py` (file-granular
  node<->finding manifest + branded hub HTML) and the new `/atlas-launch` command closing the
  audit->remediation loop. 16 launchers.
- **Adoption (WS5).** `/atlas menu` discoverability mode; `references/memory-access.md` codifying
  claude-mem worker-runtime call conventions.

### Sextant self-improvement follow-up (post-WS5)

- **Fixed: `dispatches` metric was a stale snapshot.** `derive_run_metrics` now recomputes
  `dispatches = COUNT(*) FROM dispatches WHERE run_id=?` instead of trusting the one-shot snapshot
  `finalize_run` takes at the first Stop, which missed dispatches landing in later turns of the
  same session. Across the DB, 46 dispatch rows existed across 10 runs but only 3 metrics rows
  showed `dispatches>0`; this was a reporting bug, not a delegation gap.
  (`scripts/atlas_db.py:380-397`)
- **Added: auto-derived session resume on SessionStart.** `session_boot.py` gained
  `resume_block(root)` and three helpers (198 lines) that derive a "Resuming &lt;project&gt;" block
  from claude-mem and the atlas mirror, with zero user input required. Fail-silent. The Stop-time
  `next_step` signal needed to close the remaining gap is intentionally deferred, not shipped.
  (`hooks/session_boot.py:31-216`)
- The WS5 `memory-access.md` calling convention was promoted to the user's global
  `~/.claude/CLAUDE.md` after two further sessions still mis-called `observation_search` in worker
  runtime; the skill-scoped reference alone did not reliably load. See
  `skills/atlas-metis/references/memory-access.md:36`.

## 2.2.3

Extends the observability layer with run-kind tagging, a docs-freshness advisory
gate, and late-dispatch hardening.

- **Run-kind tagging.** Background and subagent worker sessions are now classified
  at ingest time and excluded from run-health aggregates in `atlas_db.py`. This
  fixes false "zero delegation" readings that appeared when a background worker
  had no dispatch events of its own.
- **Docs-freshness advisory gate.** `hooks/completion_gate.py` now warns to
  dispatch `atlas:docs-curator` when code files changed in a session but the
  `docs/` tree did not. The advisory is emitted before the existing completion
  check so it surfaces even when the gate is in advisory-only mode.
- **Late-dispatch hardening.** `hooks/dispatch_tripwire.py` and `scripts/atlas_db.py`
  now handle dispatches that arrive after a run is finalized: they resolve the
  target run via `current_or_last_run_id` so the late event is still logged
  rather than silently dropped.

## 2.2.2

Makes the run-health metrics from 2.2.1 actually populate operationally, and
corrects three defects found by end-to-end testing against the live hooks.

- **`derive_run_metrics` is now wired into ingest.** 2.2.1 added the function but
  nothing called it outside tests, so `est_context_tokens`, `verifier_coverage`,
  `parallel_waves`, and `in_flight_peak` stayed NULL on every real run.
  `session_ingest.ingest_transcript` now calls it after each mirror refresh, so
  live runs populate on their own (Stop / SubagentStop / SessionEnd / PreCompact).
- **`finalize_run` defaults `wall_clock_s`.** The Stop hook calls
  `finalize_run(run_id)` with no duration, so `wall_clock_s` was NULL on every
  historical run. It now defaults to the run's elapsed time (`now - started_at`).
- **`derive_run_metrics` no longer clobbers a finalized wall clock.** Its upsert
  used `COALESCE(excluded.wall_clock_s, wall_clock_s)`, overwriting finalize's
  authoritative value with the (often zero) transcript span. Flipped to
  `COALESCE(wall_clock_s, excluded.wall_clock_s)` so derive only fills a
  wall-clock that finalize never set (backfill-only sessions).
- **`trends()` returns the full metric set.** It selected three metric columns
  while the `atlas-argus` Trends table compares dimensions like
  `verifier_coverage` and `parallel_waves`; it now returns all of them.
- **`latest_run_id(conn, session_id)`** added: resolves the most recent run open
  OR closed, so post-Stop metric derivation attaches regardless of hook ordering.
- `atlas-argus` SKILL.md corrected: `derive_run_metrics` marked auto-wired,
  `latest_run_id` documented, the Trends column list and the example (which used
  `current_run_id`, NULL after Stop) fixed.

## 2.2.1

Fixes a hook-spam bug and fills run-health metrics that were never populated.

- **Hook permission fix.** `hooks.json` invoked every Python hook by bare path
  (`${CLAUDE_PLUGIN_ROOT}/hooks/X.py`), which requires the file's execute bit.
  `dispatch_tripwire.py` shipped at mode 0644, so `/bin/sh` could not exec it and
  every PostToolUse logged `Permission denied`. All hook commands now run through
  `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/X.py"`, so the execute bit is no longer
  required and re-packaging can never reintroduce the failure. Tracked file modes
  corrected to 0755 as well.
- **`atlas_db.derive_run_metrics(conn, run_id, session_id)`.** The `metrics`
  columns `est_context_tokens`, `verifier_coverage`, `parallel_waves`,
  `in_flight_peak`, and `wall_clock_s` had no writer and were always NULL, while
  `atlas-argus` documented them as live signals. They are now computed from the
  transcript mirror (peak main-thread context, verifier-vs-implementer dispatch
  ratio, timestamp-clustered dispatch waves, session span). `recall_hits` /
  `recall_misses` remain intentionally un-derived - judging whether a memory
  result was usable is semantic, not a count - and the skill now marks a NULL
  there as "not yet assessed".
- `atlas-argus` SKILL.md documents how each metric is populated and adds
  `derive_run_metrics` to the public API.

## 2.2.0

Added the session-forensics lens to `atlas-argus`. atlas now indexes the
jsonl/json session transcripts Claude Code writes - the lossless record of every
message, tool call, tool result, and token-usage number - into the observability
DB, so sextant can see what actually happened across every session instead of
only the sparse live-event counters. This is what lets it surface, on its own,
the class of issue where the agent claimed an endpoint failed without ever
trying it.

- New `scripts/session_ingest.py`: parses transcripts incrementally by byte
  cursor (each call reads only new lines), classifies every tool call into
  builtin/skill/mcp/agent + target/server, scrubs secrets from input summaries,
  records per-message token/cache usage, and tags behavioral signals
  (assumption_admission, unverified_claim, user_correction). `--backfill` walks
  `~/.claude/projects` idempotently; one-session mode for the hook.
- New `hooks/ingest_session.py`, wired in `hooks.json` on `Stop`,
  `SubagentStop`, `SessionEnd`, and `PreCompact`. Fail-open and fast; only reads
  new bytes. Disable with `ATLAS_INGEST=off`.
- `atlas_db.py`: new `session_logs`, `messages`, `tool_calls`, `user_prompts`,
  and `signals` tables (joinable to `projects`/`runs` by `session_id`), plus the
  read helpers `tool_usage`, `idle_assets`, `context_tool_health`,
  `signal_counts`, `signal_rollup`, and `repeated_prompts`. Token totals are
  recomputed from child rows, so re-ingest never double-counts.
- `atlas-argus` SKILL.md documents the third lens and the four questions it
  answers: used-vs-idle tools/skills/MCP/agents, context-tool (context-mode /
  claude-mem / ponytail) health, repeated user requests, and behavioral issues
  that become CLAUDE.md / rule proposals.
- Machine-generated openings (claude-mem observer instructions, continuation
  nudges, slash-command wrappers, IDE markers) are excluded from `user_prompts`
  so the repeated-request signal reflects real human asks.
- Tests: `scripts/test_session_ingest.py` (classification, secret redaction,
  result join, signal detection, token aggregates, idempotency/incremental,
  truncation reset, machine-prompt filtering).

## 2.1.0

Added the asset/context-cost lens to `atlas-argus`. Previously the skill only
read run telemetry from `~/.atlas/atlas.db`; it had no awareness of the context
weight a session carries. It now also audits installed assets.

- New `scripts/asset_audit.py`: inventories context-loaded skills/agents
  (following the `~/.claude/{skills,agents}` symlinks), estimates each one's
  token cost, detects the project stack, scores relevance, and chooses the
  effective level per asset - `disable-here` (project `settings.local.json`)
  vs `relocate-global` - so off-stack assets that serve another project are
  never cut globally.
- Risk tiers: `AUTO` (novelty/off-stack-everywhere) auto-applies under
  `--apply` by moving (never deleting) into `~/.claude/{skills,agents}-disabled`
  with a restore manifest; `CONFIRM` is presented to the user first.
- `atlas_db.py`: new `asset_verdicts` table + `record_asset_verdicts`,
  `mark_asset_applied`, `note_asset_restore`, `suppressed_assets`,
  `asset_audit_summary`. Learning loop: a restored asset is suppressed and
  never re-flagged; `false_positive_rate` tracks taxonomy quality.
- `scripts/test_asset_audit.py`: covers the learning loop, leveling, and
  tagging. Existing `atlas_db` tests unchanged and still green.

## 2.0.0

Breaking skill renames/removal; hook count + DB path reconciliation.
