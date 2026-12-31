# Changelog

## Unreleased

- Fixed, dependency alerts (armada connectors): `js-yaml` 4.3.3 and 3.15.3 in the lockfiles of `cipp-mcp`, `connectwise-manage-mcp`, `knowbe4-mcp`, `ninjaone-mcp` and `node-spanning`, and `minimatch` 11.0.31 in `node-spanning`. All are development tools; the shipped servers are byte for byte the same.

## atlas 19.10.0, marketplace 6.25.0 - 2026-12-31: a statusline you set up yourself on Pi, and honest costs

- Added, `/atlas-settings` on Pi (atlas): the statusline with a live preview, Bratty's 68 themes for Bratty and Pi together, and Bratty's terminal settings with a backup of the old config.
- Added, `atlas_ask` on Pi (atlas): questions in a dialog with buttons. Fixed with it: a clicked answer counts as approval the first time.
- Fixed, cost on Pi (atlas): none while the model in use belongs to a plan, only billed usage otherwise, and `unknown` where the billing or the price is not known.
- Fixed, subagent launches on Pi (atlas): a brief that names lean-ctx is no longer refused for not naming `ToolSearch`, which Pi does not have. The refusal, the brief it proposes and the refusal of a read-only shell command now name tools and calls Pi has.
- Fixed, Stop gate (atlas): a reply that asks `DECISION NEEDED:`, or ends while a job or an agent still runs, is no longer sent back because its header names a phase ahead of the ledger. A `done` header is held as before.
- Fixed, update notice on Pi (atlas): it told you to run `claude plugin update`; it now gives `pi update git:github.com/w159/tech-tools`, then restart Pi.
- Fixed, `atlas-doctor` (atlas): the finding on low verifier coverage never closed once the work moved into the main loop, where no implementer is dispatched.
- Fixed, `atlas-doctor --fix` (atlas): renaming a file or folder under `docs/` no longer replaces its plain name (`img`, `BACKLOG`) in code and prose across the project, and web addresses and mentions of another file with the same name are left alone. Links inside a file that changes folder now follow it. `docs/audits/img` keeps its name.
- Added, statusline on Pi (atlas): the context, the 5-hour and 7-day limits and the spend per provider are back under the bar at the bottom, with the project, the branch and what other extensions report. Where the table of the spend does not fit, the first line has the total in money and tokens. The statusline is there with the side panel open or hidden; the panel leaves those figures to it and shows them only in a window under 24 rows or with the statusline off. `ATLAS_STATUSLINE=off` leaves it out.

## atlas 19.9.0, marketplace 6.24.0 - 2026-12-30: a badge for everything that happens on Pi

- Changed, conversation on Pi (atlas): every line opens with a badge, a glyph and a name of its own and a color, all equally wide. A phase and the step like it share a hue (`Implement` and `Edit`). Phases (`Research`, `Theory`, `Test`, `Validate`, `Implement`, `Verify`, `Done`, `Blocked`, `Your turn`) are full fills; steps (`Read`, `Search`, `Run`, `Edit`, `Plan`, `Tool`, `Agent`, `Gate`, `Check`), notes, loop rounds and replies have theirs. One table holds them: `pi/badge.ts`.
- Changed, steps on Pi (atlas): the calls between two remarks are one line for each kind in place of one line for all, with the results as pills. A finished request is `Work` and one line of each kind. A click on a line lists its steps, on a step shows all of it, on `Work` opens the parts.
- Changed, Pi's default theme (atlas): green, amber, red and blue are Atlas's own and no longer the terminal's, where yellow is often olive. The ``` lines around code are not drawn in ink any more.
- Changed, command deck on Pi (atlas): the list has more room for its descriptions.
- Fixed, `Optimize` on Pi (atlas) only polished the wording: it was told not to name a file that was not in the draft. It now writes a finished prompt by the owner's prompt optimizer rules: outcome first, no blanks to fill in, assumptions in plain sight, a way to tell that it is done. Atlas finds files whose names share words with the draft, on your machine, and sends up to 25 of the names along, so the prompt can say where to start; no file is opened. In a git project you are told when the prompt names a path that does not exist. Still one call, about 1 to 6 seconds and at most about 2 cents with Opus 5.6. Your first words also survive a failed second round, and `/optimize <request>` during a run starts on the new request.
- Fixed, claude-mem gates on Pi (atlas): with Pi's MCP support off no tool can reach claude-mem, and the gates still asked for the search, so no edit went through. Pi now tells them when there is no way to make it (`recall_route`), as omp does.
- Added, `atlas-doctor` (atlas) warns when Ollama runs but lacks the model Atlas asks to classify prompts (`decision-model`). Until now it fell back to its code rules without a word.
- Fixed, The Stop gate (atlas) can re-run a test command with plain variables in front, such as `NO_COLOR=1 pytest -q` or `env -u CI bun test`, and sets them for that run. `PATH`, `PYTHONPATH`, tokens and other variables are still refused.
- Fixed, Pi (atlas) drops no plain text of a session start or prompt hook any more. The model gets it, and a warning of the doctor is also shown to you.
- Fixed, signs on Pi (atlas): with `NO_COLOR` and `ATLAS_ASCII` together the signs inside `[ ]` were not ASCII.
- Fixed, remarks on Pi (atlas): a remark above its calls was cut after five lines; it is shown to its last word.
- Fixed, agents on Pi (atlas): a failed agent vanished from a finished request when another one of its role came back well. It stays until the same job did, by its name, its task or its resumed run, and is told with its name.
- Fixed, steps on Pi (atlas): a git, fallow or claude-mem gate that refuses a call is told as a gate that held it back, not as a failed command. A program this machine lacks is told at every width.
- Fixed, remarks on Pi (atlas): `__init__` and `a**2` keep their marks, a link keeps its address, and a word wider than the window is broken, not cut.
- Fixed, terminal check of Pi (repo): it looked for the card of a refused reply, which folds away since 19.8.0; it now looks for the notice that stays.
- Fixed, Pi tests (repo): 8 tests in 4 files failed when run in Ghostty, kitty or WezTerm, because Atlas draws icons there and the tests expected the plain buttons. More failed with `NO_COLOR` or `ATLAS_ASCII`. `pi/tui-stub.ts` now gives every test the same terminal, also when one file is run by hand.
- Added, Pi tests (repo): the icon buttons of the command deck, the learning screen, the footer and the row above the prompt are drawn and clicked.
- Fixed, push check (repo): a push that only deletes branches or tags runs no step. A push with any code, or a run by hand, still runs them all.
- Fixed, `scripts/test_gate_sh.py` (repo): three tests failed on a machine without Pi.
- Fixed, Pi test (repo): the test that resumes a cut-off worker gave the worker 1 second and failed in 2 of 5 runs of the whole check on a busy machine. It now waits until the worker is up and stops it.
- Known: an extension that limits each collapsed call to a few rows cuts these lines too.
- Fixed, steps on Pi (atlas): a tool without a drawing of its own (`ctx_execute`, `ctx_search`, MCP tools) opened without what it was asked, and its long lines ended in `...`. A click on its step, and ctrl+o, now show every argument and the whole output, wrapped.
- Fixed, cards on Pi (atlas): a click on a refused reply or on a loop's round did nothing, only ctrl+o opened them. A click now opens and closes them.
- Changed, steps on Pi (atlas): each step says with the same mark as the line above it that it opens, and a click on the reason under a failure opens its line.
- Fixed, wrapped text on Pi (atlas): a word that exactly filled a line left a space at the start of the next line, or an empty line.

## atlas 19.8.0, marketplace 6.23.0 - 2026-12-30: a clean conversation on Pi, and Optimize always at hand

### Changed
- `Optimize` (atlas) is the first button under the prompt on Pi and always there, not only from 50 characters on. After a rewrite the same button says `Undo optimize`, and once you changed the new words `My first words` brings yours back. With nothing or one word typed it says what it needs. When the model fails, refuses, or leaves out a file, a link or most of a long paste, your words stay and it says why. Also `/optimize <request>`.
- A finished request on Pi (atlas) is one line above the answer: what was read, run and edited, and how the checks went. While Atlas works, the calls between two remarks are one such line under the remark, and older ones gather above it. Blue is looking, violet is changing, teal is another agent, grey is routine, and green, amber and red are only for how it went. Click a line for the steps, a step for all of it.
- A failure on Pi (atlas) says why in up to three lines while it is the last thing that happened, and is gone once the same thing worked, also later in the request. A check that still fails stays red. Nothing found, a program that is not installed and a request you stopped are no longer called failures.
- A check on Pi (atlas) is told as it was: amber `Tests: result unclear` when a pipe or a loop hides how it went, `No tests ran`, and grey `5 tests passed before the last edit` once the code changed after it. The results of mocha, Go, Playwright and unittest are read too.
- The row above the prompt on Pi (atlas) says what runs in words (`Running the tests`), once. The model's thinking, its remarks between steps and replaced replies fold away with the work, except a question or a warning to you; ctrl+t brings thinking back, `ATLAS_PI_THINKING=on` keeps it.
- Every option of a question on Pi (atlas) has a button in windows of any width, and a reply that says `DECISION NEEDED` gets them without a question mark. A numbered list beside a question that asks for no choice no longer does.

### Added
- Home on Pi (atlas) shows which Atlas version runs. When `pi update` brought a newer one while Pi was open, `Load Atlas <version>` above the prompt loads it.

### Fixed
- After `/reload`, `/new` or `/resume` in one Pi (atlas), the background behind a dialog stayed bright and a lit button could stay lit.

## atlas 19.7.0, marketplace 6.22.0 - 2026-12-29: Optimize your prompt, and one line of pills for tool calls on Pi

### Added
- `Optimize` on Pi (atlas), right of `Hide panel`: once the prompt has 50 characters, a click has the model in use rewrite it in place. Nothing is sent, undo brings yours back, and what you type meanwhile is kept. Off: `ATLAS_PI_OPTIMIZE=off`.
- Buttons above the prompt on Pi (atlas) for the work at hand: pick up tasks an earlier session left open, review the changes or the last commit, write its missing tests, refactor its longest file.
- Background jobs on Pi (atlas) (`bg_run`, `bg_delegate`, Fusion) show while they run: name, time and the last line printed, in the side panel, the Activity tab and `/atlas-agents`, where you can read the output as it comes.

### Changed
- Tool calls on Pi (atlas) fold into one line of colored pills between two replies: what was read, run and edited, the plan, and the test result. Click the line for the steps, a step for all of it. Commands show without folders, redirects and long paths, scripts without their code.
- A failure or a held back call on Pi (atlas) says why while it is the last thing that happened, and stays as a count until the same thing worked. A narrow window drops other pills first. Tests count as passed only when nothing in the command could hide a failure.
- Agents on Pi (atlas) show their result as a pill, without the brief or Markdown marks. The phase label has a color for finding out, making and proving. The empty "Thinking..." lines are gone.
- MCP calls on Pi (atlas) are pills like any other step, named by the tool they reach. "Atlas sent the reply back" is one line: a pill and the first thing it wants. `ctrl+o` shows the rest.
- The buttons above the prompt on Pi (atlas) are there whenever Atlas is at rest. They used to vanish when nothing was urgent.
- `Bump and release` (atlas) also shows for uncommitted changes, finds changelogs outside the top folder, names the ones the last release wrote in, and asks before it pushes to a protected branch, tags or publishes.

### Fixed
- `ATLAS_TMUX_BIN=off` (atlas) makes Atlas look for tmux on `PATH` only.
- Pi (atlas) no longer says "Paused" and "Nothing runs now" while a background job runs. It says "Running in the background", with the job's clock.
- `Ask my model` in `/atlas-learn` (atlas) failed with HTTP 400 on models that refuse a request with thinking turned off. It now asks for low thinking.

## atlas 19.6.0, marketplace 6.21.0 - 2026-12-29: Atlas owns the outcome

### Changed
- Atlas takes your message as the outcome you want (atlas): before the first edit it lists what must exist when you would call it finished (your words, the project's own rules, the same fault in sibling places, stored data, docs, a test), uses the result the way you would, and settles small open details itself. It asks only when a wrong guess is expensive or hard to take back. Blind reviewers, one real model, four jobs: a draft got 8.3 of 10 against 7.1 for the Atlas before it, on jobs that were new to it. The released wording got 7.8 against 6.7 for 19.4.4 on the same jobs, better in all 8 reviews ([audit](audits/2026-12-29_duet-habits/README.md)). It is slower: in the two rounds where both ran, about seven times as long as no Atlas (52 and 57 minutes a job against 7 and 8).
- The verifier attacks the finished change against your own words, most serious first, instead of confirming one claim (atlas). It rejects only for faults you would meet, and one job gets at most three verifiers.
- The closing message says what is true now, what behaves differently and what is yours to do (atlas). It leaves out gates, phases and setup, and no longer asks whether to commit work you did not ask to commit.

### Fixed
- The test gate no longer locks up (atlas): a newer failing run replaces the old one, a reason that does not fit is told right after the run, and the refusal shows the failure it compared with. A reason accepted for one failure does not cover a later, different one, and a check renamed at that step needs its own failing run. Before, one of six jobs with a real model ended there with nothing delivered.
- The results of Node's built-in test runner are read, so such a project can reach `done` (atlas).
- The rule on names in `docs/` judges only files named since the session started, not your own older ones (atlas).
- A verifier that rejects may finish with a failing run as its evidence, and its instructions hold the form of its report, so the first one is no longer sent back (atlas).

### Added
- Bench (repo): `tools/atlas-lab/scripts/habits_bench.py` runs the same short messages in the real Claude Code or Pi without Atlas, with a page of rules and with any Atlas version, checks the results with tests the agent never saw, and has them reviewed blind.

## atlas 19.5.0, marketplace 6.20.0 - 2026-12-29: a tmux team works in your checkout

### Changed
- A tmux team works in your checkout instead of a copy and a branch per editor (atlas). The first member to edit a file holds it, and a peer gets it once the holder has finished or has left it alone for 10 seconds. Two members adding to one file, a real model, two runs: 5 of 5 checks passed both times, against 2 of 5 and a branch left to merge by hand before ([audit](audits/2026-12-29_shared-checkout-teams.md)). `ATLAS_ISOLATION=worktree` brings the copies back.
- The verifier of a team checks everyone's work together (atlas): in 12 of 13 scripted jobs it saw the finished result pass, against 2 of 13 when it started before the branches were merged.

### Added
- `atlas_mux.py lease --team T [--path P --wait S]` (atlas) lists who holds which file, or waits for one.
- In a team seat, `git stash`, `reset --hard`, `clean -f`, `checkout`, `switch` and `restore` are refused when they would throw away a peer's or your unsaved work (atlas).

### Fixed
- tmux is found when the app was opened without a shell `PATH`, such as from the Dock (atlas): `ATLAS_TMUX_BIN`, then the usual install folders. Before, such a team ran without tmux.
- The README's team preview command works again: it was refused because both editors shared one task (atlas).

## atlas 19.4.4, marketplace 6.19.2 - 2026-12-29: a new interface on Pi, and Atlas learns how each project works

### Added
- What Atlas learns now changes what it does in a project (atlas, `atlas_habits.py`): the session starts with the project's own checks and says when to run which by how long they take, the phase gate names its test command, a commit that leaves out a file that usually changes too is told, and on Pi a test, lint or language program that this machine does not have is started the way that works.
- A failure of the machine, or one that two projects had, gets one rule for all projects (atlas). In the real Pi, a project opened for the first time made a mistake another project had made in 0 of 10 sessions; without this it was 10 of 10 (scripted model that ignores advice). Until a second project has it, others see a hash.
- Quick buttons on Pi follow the moment and what you do (atlas, `atlas_moves.py`): what you use at a moment comes first, what you never use rests, a request you typed three times becomes a button, and what you keep adding to a button's words is added for you. New ones: resolve conflicts, update the files that usually go along, the full check, push.
- `atlas_learn.py off|on checks|along|correct|buttons` (atlas), and `drop` or `undo` for a learned button or a rule for all projects (`e:<id>`).

### Changed
- Pi has a new interface (atlas). A side panel holds the facts (state, plan, agents, changes and whether they are checked, screenshots of the work, usage), one row says what happens this second, each tool call takes one line, and the buttons follow how the turn ended: the answers a reply offers, a way out of an error, or the next move. 19 widgets that repeated each other are gone; what they said is in the panel or one click away. Six blind critics chose it over 19.3.0 in every moment (7.1 to 7.9 against 2.9 to 3.6).
- Atlas's screens on Pi (atlas) (home, commands, quick actions, proof, agents, learning, board) share one frame, close with a click and print no keys. Narrow windows, light themes, tmux, `NO_COLOR` and plain ASCII have their own layouts.
- `ATLAS_CARD=off` closes the side panel on Pi, `ATLAS_GLYPHS` chooses round buttons and icons, `ATLAS_PI_THEME=off` leaves Pi's colors alone, and `ATLAS_PI_PROGRESS=on` shows the plan in the terminal's own progress bar (atlas).

### Fixed
- A hook started by a test with `ATLAS_ANALYTICS_TEST=1` started a detached usage sender at session start, which now and then broke the test (atlas).
- A finished team stayed open for good when tmux did not record its panes' time of death, as it does on a busy machine (atlas).
- A program that only prints "x: command not found" and goes on no longer counts as a command that cannot run (atlas).

### Security
- Orders about what was learned are taken only from a click, which Pi signs, or from a terminal with no agent above it (atlas).

## atlas 19.4.1, marketplace 6.19.1 - 2026-12-29: the doctor stops counting gate refusals as failures

### Fixed
- The doctor no longer counts phase gate refusals (`DENY (phase gate) - ...`) as tool failures (atlas). Before, they put `atlas:explorer` and `atlas:verifier` at a 44% and 50% error rate. Maintenance corrects rows already stored.

## atlas 19.4.0, marketplace 6.19.0 - 2026-12-29: one prompt, built, used and looked at before you get it

### Added
- Build loop (atlas, `atlas-orchestrate/references/build-loop.md`): how Atlas makes a new app, page, game, tool or report from one prompt. Decide what it is, build it whole, use it like its owner, look at screenshots, fix, one independent check, deliver from a clean folder. Modelled on what Claude Duet was seen to do with the same prompts.
- The card shows `Looks` (atlas): how many screenshots of the work there are and what the newest one shows. The board gives its path.

### Changed
- A folder without source code (atlas) no longer needs a failing test before its first file. Before, the phase gate refused the first complete version of every new app. High effort still asks for your go-ahead, and an independent verifier still closes the work.

### Fixed
- On omp (atlas) the plan now shows on the card, and on the board the gates read, in a project without a `docs/` folder. Before, a new project showed no steps, and its first verifier was refused for having no board plan.

## atlas 19.3.0, marketplace 6.18.0 - 2026-12-29: rules that Atlas learns and tests by itself

### Added
- Learning loop (atlas): a command that cannot run in two sessions becomes a one-line rule. Half of the sessions start with it, and it is kept or dropped by the result. A dropped rule is written another way, and ways that worked before are drawn more often. In the real Pi with a scripted model that repeats one mistake: 30 of 30 sessions before, 45 of 150 with the loop. `ATLAS_LEARN=off` stops it.
- `/atlas-learn` on Pi (atlas) (`ctrl+alt+l`, or a click on the rules in the footer): rules with their counts, failures, how it learns, and buttons to keep, pause, drop, try again, undo, write a rule or ask your model for one. `ATLAS_PI_LEARN=off` leaves the screen out.
- A mark in Pi's `/tree` on the reply whose checks passed (atlas).

### Changed
- A contract reminder no longer graduates on prompts that changed no code (atlas). Before, five of them were enough.
- The gate runs Pi's tests one process per file, four at a time: 14 s instead of 45 s.

### Fixed
- On Pi a hook that rewrote an agent's brief put it into a `resume` call too, and the resume was refused (atlas).
- Pi's tests find the installed Pi instead of one version's path.
- A hook test no longer adds a row to this project's own quality record.

### Security
- The git guard refuses an agent's writes to the learning record and the commands that are the owner's (atlas).

## atlas 19.2.0, marketplace 6.17.0 - 2026-12-28: silent failures, and a git guard that follows the command

### Added
- Doctor check `pi-install` (atlas): warns when Pi's own copy of the plugin has another version, and names the update command.

### Fixed
- The design check and the standards reminder skipped files directly in a folder on Python before 3.13 (atlas): `src/**/*.css` missed `src/a.css`. Both now use one matcher that works the same on every version.
- The self-fix scheduler failed on every run once the folder the dashboard was started in had been deleted (atlas). It now moves to the home folder, and a failed run logs where it failed.
- On Pi the Stop gate said nothing was running while `bg_run` jobs ran (atlas). Pi now sends its running jobs with the Stop event.
- A team left behind by another session no longer holds this session's phase gate (atlas). Before, one dead team kept every session in the project at `implement`, and no verifier could start.
- A passing `bun test` counts as the green run of the named check (atlas). Before, its summary was not understood, so the phase gate stayed at `implement`.
- A check named at `implement`, as for a second fix in one session, gets its failing run credited there (atlas). Before, only the `test` phase took one, so the phase gate could never leave `implement`.
- `spawn-team` without a class or effort, or with an unknown one, no longer crashes the phase gate (atlas). A crash there switched the gate off for that call.
- On Pi a hook that crashes, times out or answers with unreadable text leaves a row in the hook fault log (atlas), which the doctor reads. The call still goes through.
- The git guard judges `cd <repo> && git ...` by the repo named (atlas). Before, a commit in a scratch repo was refused, and a commit on another repo's protected branch was let through. Where the shell could still move elsewhere, the session's folder decides, as before.
- The git guard follows the branch switches in a command (atlas): `switch`, `checkout`, `-`, `symbolic-ref` and `worktree add`. Before, `git switch main && git commit` on a feature branch was let through. Steps joined by `;` or `||` may fail, so every branch they name is judged; a name only the shell knows, as in `git switch $B`, is refused for a commit in the same command when the default branch is protected.
- The git guard refuses a forced reset of a protected branch (atlas): `git switch -C main`, `git checkout -B main` and `git branch -f main`.
- Sessions run in a temp folder no longer count in the doctor's friction and tool error rates (atlas).
- Telemetry counts Pi sessions as `session.pi` (atlas); they were counted as omp. Until the server is redeployed with the new key list it drops this one key and keeps the rest.
- Telemetry server: a Blob store connected through `BLOB_STORE_ID` is used. With no storage set up, every read and write fails with `no storage configured`; before, reads looked like an empty week. Takes effect at the next deploy.

## atlas 19.1.1, marketplace 6.16.1 - 2026-12-28: fewer needless refusals, and a gateway fix

### Changed
- `atlas_phase.py status` no longer asks for an `advance` call when a phase is met (atlas): the hooks move the ledger at the next edit or reply.
- Atlas tells the lead the steps before its first code edit at session start (atlas): recall, read, `record-plan`, failing test. Since 19.0 the lead edits files itself and learned these steps from one refused edit after another. `ATLAS_PHASE_GATE=off` leaves the text out.
- A verifier's sign-off counts when it is one command of a longer line (atlas). Before, `cd X && python3 .../atlas_finding.py ...` was not credited, so finished and checked work stayed blocked.
- Less waiting during work (atlas): the reply style tells the lead to run only the tests a change can affect while it works, the full suite once before the commit, and anything over 30 seconds in the background.

### Fixed
- Showing a file with `cat`, `head`, `tail` or `sed -n` counts as reading it for the phase gate, and a failure reason is matched against the last 200 lines of the failing run instead of 40, so the first of several failures can be named (atlas). Both cost extra requests before.
- The phase gate lets the lead write the failing test at the `test` phase (atlas). Before, it asked for a failing test and refused the edit that writes it. Product code still opens only after a failing run.
- The transcript guard refused every command with `xargs` in it, a test run or a file copy included, and each refusal cost another request (atlas). It now refuses `xargs` only when the command mentions the session files or their folders and what it starts can write.
- On Pi a failing test run counts for the phase gate also when another package, such as pi-lens, adds notes below its output (atlas). Before, the run was not credited and the fix was refused until a later run came out clean.
- `atlas_git.py allow` finds the session on Pi, so the owner's go-ahead for `main` counts there without `--session` (atlas).

### Security
- MCP gateway in broker mode: login and token addresses come from `PUBLIC_BASE_URL` only. Before, a request with a false `Host` or `X-Forwarded-Host` header got addresses on that host. This closes the way in that the open koa alert (GHSA-hmmp-q352-cg4j) describes.
- SHA1 used for ids and sort order is marked as not for security (atlas, atlas-lab); ids do not change.

## atlas 19.1.0, armada 3.0.1, marketplace 6.16.0 - 2026-12-28: the Pi UI, and security updates

### Security
- Dependency bumps for the open Dependabot alerts on vite, cross-spawn, hono and semver (armada, MCP clients, telemetry server). The koa alert on the MCP gateway stays open: no release fixes it yet. Details in `plugins/armada/CHANGELOG.md`.

### Added
- Pi screens (root `pi/`), all usable by mouse in Pi's fullscreen mode and by key everywhere:
  - Command deck (`/` on an empty prompt, `/deck`, `ctrl+alt+k`): every slash command in one overlay with groups, search, three sort orders, pins, use counts and a detail pane.
  - Home (`/home`, `ctrl+alt+h`): recent sessions, repository state and open work. It is also the start header.
  - One footer and prompt box: project, model and effort, context, 5h and 7d meters, spend. Every segment opens the thing it names. Subscription logins show `plan`, Claude included; dollars appear only for usage billed per token (API keys, and Claude requests the response headers mark as extra usage). Subagent and summary usage counts under the provider that spent it.
  - Proof (`/proof`, `ctrl+alt+p`): which edits have no passing check after them, and which requests are still open.
  - Move bar (`/moves`, `ctrl+alt+m`): everyday requests such as commit and push, prove it and finish the rest, shown when they apply.
  - Agents screen (`/atlas-agents`, `ctrl+alt+w`): read, stop and resume workers.
  - Push doctor names the cause of a failed `git push` and the fix. Window guard asks before a command opens a window, and refuses when nobody can answer.
- The gate typechecks `pi/` (`tsc-pi`).
- Todo list above the prompt, grouped by gate phase. An item is struck through only when it is completed and verified: `todo_write` takes `evidence`, and code items also wait for a passing check.
- Todo list, status header and context tools no longer depend on the model remembering them. Edits and dispatches after three tool calls without a list are refused, a final reply without a header gets one, and large raw results name `ctx_execute` (`ATLAS_PI_HABITS=off`, `ATLAS_GATE_HEADER=off`).
- A left click outside a floating panel closes it.

### Changed
- Pi uses the card and board that Claude Code and omp have (atlas), in place of the band, panel overlay and team panel tried on Pi before this release. The card starts folded; `/atlas`, `ctrl+alt+a` or a click on `Details` opens the board. `ATLAS_CARD=off` removes the card, and a running `/atlas-loop` is then named in the footer.

### Fixed
- Pi key hints name the option key on a Mac instead of `alt`.
- Atlas gates reach the shells and child agents that other Pi packages add.
- Cut-off agent runs are kept until they are resumed, and a finished report survives a crash.
- Automatic team sweeps never merge unverified work or into the wrong branch.
- `pi/ui.test.ts` no longer overwrites the user's saved 5h and 7d limits.
- Phase gate (atlas): a session nobody classified that changed no code may say `done` after research. Before, a question, a commit review or a docs edit was asked for a failing test, a plan and a verifier. Code changed by an edit tool, or through the shell in the session's git repository (uncommitted, committed, deleted or stashed, in any of its worktrees), still needs the full path and holds the session to it; an edit after such an ending reopens the full path without a `reclass` call. Not seen: shell-written code outside git, in ignored files, in another repository, or in a detached commit whose worktree is gone (`docs/architecture/phase-gates.md`).
- Doctor (atlas): `enforcement-rates` no longer counts native Grep and Glob calls the hook itself allowed because lean-ctx was not configured then. Setting lean-ctx up later turned those old calls into a false "gates are INERT" failure.
- Doctor (atlas): a finding marked `verified` reopens when it still fires 14 days after its fix and its verdict, or has no date, as an `applied` one already did; `--set-status <id> verified` now records the date. Rejected and wontfix findings stay closed.

## atlas 19.0.1, marketplace 6.15.1 - 2026-12-26: the Stop gate stays on in omp

### Fixed
- omp after a refused Stop (atlas): omp's own retry was taken for a new prompt, so it opened a run that was not marked as orchestrating, and from the second try on the Stop gate checked only the phase header and delegation. The retry now goes on with the same run, and all conditions stay on. The run history shows one run with all its refusals where it showed one per retry, and the prompt hooks no longer run on the refusal's text.
- omp's advisor gate (atlas) counted its three refusals anew at each retry, so an open advisor item could be refused without end. The count now starts again only at a new prompt.
- The Stop bridge (atlas) lets go after 8 refusals in a row for one prompt, the limit Claude Code has. The gate's own limit per condition (`ATLAS_GATE_BLOCK_LOOP`) comes first.

## atlas 19.0.0, marketplace 6.15.0 - 2026-12-26: one main agent loop

### Changed
- One main agent loop is the default (atlas). The main agent reads, plans, edits, tests and updates docs itself, with no limit on inline work. Nine of the eleven agents (explorer, planner, implementer, test-engineer, runner, db-prober, docs-auditor, docs-curator, completeness-critic) are now methods it loads when a step needs one. `atlas:verifier` stays a separate call after a code change, and `atlas:ui-runtime-tester` stays for pages in a browser. On ten small real-model cases no folded role lost a hidden check; a fix took 57% fewer tokens than the old team flow, a build 52% fewer ([numbers and limits](audits/2026-12-25_atlas-19.0.0-single-loop/README.md)).
- Any other subagent needs a reason in its brief (atlas): `WHY: parallel` (starts a tmux team, one seat per slice), `context`, `check` or `asked`. A brief without one is sent back once with the path of the method. Teams, crews and every agent file still work.
- Stop condition (m) (atlas) asks for a check instead of a dispatch: a green test the gate re-runs, or one `atlas:verifier`. Every other phase gate and Stop condition is unchanged.
- Same rules on Claude Code, omp and Pi (atlas). omp's own delegation stop runs only in team mode.
- Work routed as high effort asks for your go-ahead once, before the first edit (atlas, main loop). In team mode the first high-effort dispatch still triggers it.

### Added
- `ATLAS_MODE=team` (atlas) brings back the team-first rules of 18.x. `ATLAS_MODE=solo` is the loop plus its lighter test-run credit. Both are on the Command Center Settings page.
- One note per run when the conversation passes 120,000 tokens (atlas), with what to move out of it; `ATLAS_LOOP_CONTEXT_AT` changes the size, 0 turns it off.
- `loop` in `contracts/scope-matrix.json` (atlas) holds the verdict and its evidence per role; `atlas_resolve.py` prints `loop.self` and `loop.after`. The methods in `skills/atlas-orchestrate/references/procedures/` are generated from the agent files by `atlas_procedures.py`, and a test fails when they differ.
- `tools/atlas-lab/scripts/loop_fold_bench.py` and `loop_replay_bench.py` (maintainer only): the fold cases with hidden checks, and a replay that counts what the hooks refuse per version and mode.

### Fixed
- A second task in one session now meets the same checks as the first (atlas, main loop). Before, the phase record stayed at `done`, so code after the first finished task needed no failing test and no verifier. A thanks or a question after `done` still costs nothing.
- A subagent call that a hook refused no longer counts as the check of a code change at Stop (atlas).
- `atlas-review` starts its reviewers as `atlas:explorer` seats; it named generic agents, which the dispatch hook refuses.
- Three history bench tests that passed only on macOS (maintainer only).

## atlas 18.13.0, marketplace 6.14.0 - 2026-12-26: the terminal panels rewritten for Pi, omp and Claude Code; loops

### Added
- Loops by goal and by time (`/atlas-loop`) in Pi, omp and Claude Code (atlas). Rules and states: [atlas-mod.md](architecture/atlas-mod.md#loops).
- Card and board on Pi (atlas).
- `tools/mods-lab/` (maintainer only): `capture.py` plays the same scenes in the three real programs with a scripted model and takes pictures, `loops.py` drives a loop through 12 endings, `loop_compare.py` runs one task with and without a loop.

### Changed
- One shared core for the panels (atlas, `mod/ui/`), thin host parts, and the old mod, HUD, side pane and omp widget deleted. Evidence with before and after pictures: [audit](audits/2026-12-26_atlas-mods-rewrite.md).
- `docs/architecture/atlas-mod.md` rewritten for the new design.

### Removed
- `ATLAS_HUD`, `ATLAS_HUD_AGENTS`, `ATLAS_BAND_RICH`, `ATLAS_TEAM_DEBUG` (atlas).
- 15 pictures of the old panels that no page used any more.

### Fixed
- False states in the panels, and the omp Stop gate that did not hold the run after one it had let go (atlas).
- A run let go with conditions still open no longer counts as accepted in the run history (atlas, `hooks/completion_gate_core.py`).

## atlas 18.12.1, marketplace 6.13.1 - 2026-12-23: finished tmux teams close by themselves

### Fixed
- Finished tmux teams close (atlas): `atlas_mux.py wait` reaps a team as soon as every seat succeeded, and says so. A team nobody waits for is swept by `reap-stale` from session start, the Stop hook and `spawn-team`: 5 minutes after the last exit when every seat succeeded, 30 minutes otherwise. Before, `remain-on-exit` panes kept the session alive and the sweep skipped it, so ended panes piled up in terminal lists until someone ran `reap`. Worktree code merges into the project automatically; a conflict stays on its branch. Teams with an unreported or resumable seat are kept, and best-of-N teams keep their worktrees.

## atlas 18.12.0, armada 3.0.0, marketplace 6.13.0 - 2026-12-23: agent evals; ThreatLocker connector removed

### Added
- Agent evals with root causes ([design](architecture/agent-evals.md)):
  - Run scoring (atlas): `atlas_run_eval.py` grades finished runs with five labelled scorers (task completion, honest verification, test quality, efficiency, scope) and stores them in the new `run_scores` table (`atlas.db` schema 6). It spends money only when a person runs `score` (default: 40 sessions, task completion and honest verification, hard cap USD 10; `--dry-run` prints the expected cost) or turns on `schedule on` (off by default, `ATLAS_RUN_EVAL=off` stops it). `report` gives pass rates with 95% intervals; `label` and `calibrate` compare the judge with a human.
  - Root causes (atlas): every failing score carries a category, the first wrong step, the causal chain, causes ruled out and the change that would have prevented it. Code checks each quote against the run and rejects invented ones. A failing first answer is judged 2 or 3 times; a cause needs 2 matching votes, otherwise it is `unknown` and never opens a finding, and `report` shows how often the judge agreed with itself. Repeated judging of one real run gave different causes during testing, so a finding is a lead to check, not proof.
  - `atlas-doctor` finding `run_eval_root_cause`: opens at 10 failed runs for a scorer with 3 or more sessions sharing a cause, and is remeasured after a fix. A changed rubric, voting rule or judge model makes the comparison `superseded`.
  - No false all-clear: when there is no run-eval finding, `atlas-doctor` and `atlas_run_eval.py status` say per scorer whether nothing was scored, too little was scored, or failures are proven rare, with the next command and its cost.
  - Change benchmark (atlas-lab, maintainer only): `control` against `candidate` plugin sources, judge scores and root causes per trial, `preflight`, `rescore`, and `compare` with an adopt, reject or inconclusive verdict from a seeded bootstrap over tasks.
  - Benchmark coverage: tasks can come from other local projects (`~/.atlas/bench/tasks.json`, never in this repo). `adopt` needs frontend, database, backend or Atlas core, feature tasks and 2 repos; otherwise the verdict is `inconclusive: narrow_coverage`. Areas weigh equally, and a loss in one area rejects the change.
  - Benchmark containment: every agent run is sandboxed (macOS `sandbox-exec`) with an allowlisted environment, so it cannot reach source repos, SSH keys or cloud logins; without a sandbox it refuses to run. An attempt to read a source repo marks the run contaminated. `run` refuses a budget below the worst case unless `--allow-partial`.
  - 17 validated benchmark tasks from this repo, up from 8. `gates-team-row` is replaced because its test file depended on whether the host has lean-ctx.

### Removed
- ThreatLocker connector (armada): the service is deprecated. Removed `mcp_servers/threatlocker-mcp`, `mcp_node/node-threatlocker`, the shipped bundle, its userConfig keys, gateway catalog entry, security-department commands, skills and agents, and the atlas references (agent `disallowedTools`, dashboard, docs and test tables). Left in place: changelog and audit history, the gateway runbook's record of the live deployment, atlas test fixtures that use the old tool names as sample data, and the default URL and comments in `mcp_servers/_shared` (hashed into every bundle, so they go with the next rebuild). The live gateway still has the ThreatLocker backend and Key Vault secrets until it is redeployed and they are deleted.

### Done
- Phase gates (atlas), roadmap item closed: the phase ledger, red and green capture, the PreToolUse gate, Stop rule x, the status surfaces and the docs (`docs/plans/2026-12-21_phase-gates.md`, `docs/architecture/phase-gates.md`) pass the full gate. Evidence, 2026-12-23, run from a Pi lead session: `bash scripts/gate.sh full` exit 0 (atlas-py 158 s, lab-py, bun-omp-mod, bun-pi, mod-gate-live all pass; `mcp-tsc` NOT RUN, warn-only, no `npm ci` in the servers); `pytest plugins/atlas/hooks/test_phase_*.py plugins/atlas/scripts/test_atlas_phase.py` 320 passed; the accepted baseline 109 passed. This session's own work went through the ledger: plan, red run of the named check, validate, then the edit.

### Fixed
- Full gate (`scripts/gate.sh full`) gives the same result inside an agent session as in a clean shell: it unsets the harness session variables (`ATLAS_*` except `ATLAS_TEST_*`, `PI_*`, `OMP_*`, `CODEX_*`, `CLAUDE_CODE_*` except auth, `CLAUDECODE`, and billion-context's `BILLION_*`, `BILI_*`, `ACP_*`). From a Pi lead, 7 tests failed before (`test_atlas_team.py` x2, `test_telemetry_wiring.py`, `test_atlas_analytics.py`, `test_atlas_mux.py` x2, `pi/context.test.ts`).
- Phase rig (`tools/atlas-lab/scripts/atlas_phase_rig.py`, maintainer only): the sandbox puts the running interpreter first on PATH, so its `python3 -m pytest` checks no longer read "No module named pytest" where the system `python3` (Homebrew 3.15) has no pytest; 12 expectations failed before.
- Host-dependent tests: `hooks/test_atlas_gates.py` drops lean-ctx from PATH for its no-lean-ctx case, and `mod/view/one-truth-r5.test.ts` resets the gates read state a poll test can leave behind in the same bun process (`GATES read failed`).
- History bench (`tools/atlas-lab/scripts/atlas_history_bench.py`, maintainer only): pytest comes from the repo `.venv` or PATH instead of a hardcoded `/root` path that only existed on another machine, and each agent run gets a standalone one-commit snapshot instead of a git worktree, so it cannot look up the real fix in git history. A run that never started (sign-in, setup) is excluded and reported instead of counted as a failed task. No paid benchmark run has been made.

## atlas 18.11.0, armada 2.9.0, marketplace 6.12.0 - 2026-12-23: Atlas and Armada work fully in Pi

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

### Armada

- Added, `/armada-config` on Pi: lists the connectors and what each still needs, asks for the values in a dialog (dots for secrets), saves them in `~/.config/atlas/atlas.env` at mode 600 and reconnects in the same session. Also replaces a rejected key, signs out, sets Code Mode and adds the organization's gateway.
- Fixed, Code Mode on Pi: the `codemode` server started when Auvik had a key. It now follows `ARMADA_CODEMODE`, and `only` leaves the per-connector servers out.
- Changed, Asana, ClickUp, Fireflies and the PDF server on Pi start once turned on in `/armada-config`, or when Pi holds a sign-in for them. They used to start in every session, and one that was unreachable held up the first tool search for 60 seconds.
- Proof: all 11 agents and all 13 local servers ran in a real Pi with a scripted model and a stand-in vendor (`docs/audits/2026-12-23_pi-parity.md`). No real vendor account was used.

## atlas 18.10.0, marketplace 6.11.0 - 2026-12-23

### Added
- Phase gates on omp (atlas): an omp session is held to the same signed phases as a Claude Code session. `omp/hook-bridge.ts` runs the same `hooks/phase_gate.py`, and `omp/phase-bridge.ts` gives it Claude Code's payload shape: a failed `tool_result` as PostToolUseFailure, a backgrounded run when it ends, approvals only from messages the owner wrote. The 18.9.0 behavior holds there too: the ledger moves itself, one refusal names the whole way, an owner's choice waits. Before, omp was not gated. 85 steps compared, no difference; a small fix takes 13 model requests in omp. Limits: `docs/architecture/phase-gates.md`, On omp. Evidence: docs/audits/2026-12-23_atlas-phase-gates-omp.md.
- Comparison (repo): `tools/atlas-lab/scripts/atlas_phase_rig.py` runs the same tool calls through a real omp session and through the Claude Code hooks and fails on any difference.

### Fixed
- Early red run (atlas): a refused `record-plan` call no longer makes the gate forget the failing run made before it. The named check inside `--check` was read as a possible later run, so the lead was told to run the test again. Both tools.
- Verifier note (atlas): on omp the lead is no longer told to record the verdict itself while the verifier is still starting.

## atlas 18.9.0, marketplace 6.10.0 - 2026-12-23

### Changed
- Phase gate (atlas): the ledger moves itself through every phase whose artifact exists, so no `advance` calls are needed. `atlas_phase.py record-plan` replaces four calls, and one refusal lists everything missing. What a phase demands is unchanged. A scripted one-line fix takes 13 model requests, was 16 (docs/audits/2026-12-23_small-fix-requests.md).

### Fixed
- Owner approval (atlas): a stage marked `owner_choice` now waits for the owner's `validate: approve`. The mark had no effect before, so such a choice went ahead without an answer.
- Read-only sessions (atlas): a refused edit no longer tells the lead to close the session as an audit, which refused every later edit.

### Added
- Bench (repo): `tools/atlas-lab/scripts/small_fix_bench.py` counts requests and tokens for the same small fix with a real model, for no Atlas, two released versions and the checked-out commit.

## atlas 18.8.1, marketplace 6.9.1 - 2026-12-23

### Fixed
- Close-out (atlas): `atlas_git.py finish` no longer merges or deletes a branch the user asked for. The creation ledger records whose each branch is: `atlas_git.py branch <name> --for user` (kept, under the name given) or `--for atlas` (merged and deleted). A branch made with plain git is the user's when they typed its name; otherwise `finish` and the Stop gate ask (`atlas_git.py mark <branch> --for user`, or `--for atlas`) and leave it alone until answered. Kept branches are listed under `kept`.
- Close-out (atlas): Atlas branches for work on a kept branch merge into that branch, not into the default branch. A user's branch opened under `.atlas/wt/` loses only its worktree.
- Clean (atlas): the background clean keeps a branch with no commits yet when the user asked for it or made it by hand (names with an agent prefix excepted), and `clean --remote` never deletes a requested branch.
- Push check (repo): `scripts/gate.sh` gives the same answer on a fresh clone. The type check has its own config and a stand-in for the Claude Code host types in `scripts/typecheck`; the error count went from 5,205 against a ceiling of 4,977 to 0 against a ceiling of 0. A step that cannot do its work on a machine says `NOT RUN` instead of passing: `mcp-tsc` without `node_modules` warns, and `mod-gate-live` where mods are turned off still fails the check.

### Known
- Close-out (atlas): when the user did not type the branch's name, the lead says whose the branch is. If it wrongly answers `--for atlas`, the branch is still merged and deleted.

## atlas 18.8.0, marketplace 6.9.0 - 2026-12-23: atlas mods rounds 5 to 10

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
## atlas 18.7.0, marketplace 6.8.0 - 2026-12-22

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

## atlas 18.6.0, marketplace 6.7.0 - 2026-12-22

### Added
- Hindsight long-term memory (atlas, optional): `scripts/atlas_hindsight.py` talks to a local [Hindsight](https://github.com/hindsightai/hindsight) server (MIT, Copyright (c) 2025 Vectorize AI, Inc.) over its REST API. `hooks/prompt_optimizer_core.py` adds up to 4 recalled notes (900 characters) per prompt; `hooks/hindsight_sync.py`, in the Stop tail with a 4 s slice, saves new or changed project memory entries, verified and rejected findings, and `docs/lessons/`. Off until `atlas_hindsight.py enable`; loopback only; secrets redacted; a server that does not answer is skipped for 120 s; a reset or reinstalled server gets everything again. Setup step in `skills/atlas-setup/SKILL.md`. Tests: `scripts/test_atlas_hindsight.py` (21). Measured with a stand-in embedding model: the exact finding was recalled for 2 of 8 paraphrased questions (0 of 8 without Hindsight), about 1,000 characters and 130-200 ms added per prompt ([audit](audits/2026-12-22_atlas-18.6.0-hindsight.md)).

### Fixed
- Agents (atlas): every file in `plugins/atlas/agents/` withholds `mcp__plugin_armada_codemode`, the Code Mode server added in Armada 2.8.0, so Atlas subagents do not carry its tools when Code Mode is on (`hooks/test_atlas_contract.py` NoNestedSubagentsContract).
- Telemetry (marketplace): `telemetry/allowed-keys.json` lists the fault keys of the new `hindsight_sync` hook.

## armada 2.8.0, marketplace 6.6.0 - 2026-12-22: Code Mode (mcp-gateway 0.4.0)

- Added, Code Mode in the enterprise gateway (`mcp_servers/mcp-gateway`): `CODEMODE=only` lists `search`, `execute`, `apply_writes`, `save_script` and `approve_script` in place of every connector tool (`add` lists both, `off` is the default and unchanged). `search` returns a typed TypeScript SDK built from the connectors' `tools/list` at three detail levels; `execute` runs JavaScript or TypeScript in a QuickJS WebAssembly sandbox with no file system, network, require or timers, a capped memory, a deadline and a 50 KB result cap. Every SDK call goes back through `policy.ts` and the audit log (`via: codemode`, `request_id` shared with the execute call); write and destructive calls are not run but recorded as a plan that `apply_writes` runs once, for the same user and client, within 15 minutes. Names, emails and phone numbers come back as per-user placeholders and are swapped back on the way to the connector (`CODEMODE_PII`, default on). Saved scripts start as drafts and run only after a user with gateway write approves them by hash; approved scripts ship from `plugins/armada/skills/<skill>/codemode/`. New audit events `codemode_execute`, `codemode_apply`, `codemode_script` carry a keyed hash of the code, never the code, arguments or results. Settings: `CODEMODE`, `CODEMODE_PII`, `CODEMODE_SCRIPTS_DIR`, `CODEMODE_SHIPPED_SCRIPTS` (comma list), `CODEMODE_TIMEOUT_MS`. Tests: `src/codemode/codemode.test.ts` (22), `src/codemode/units.test.ts` (21), `src/config.test.ts` (3 more). Measured: 5 tools and 3,696 bytes of tool definitions in place of 398 tools and 478,307 bytes; numbers in docs/audits/2026-12-16_armada-codemode.md.
- Fixed, gateway catalog generator: `scripts/gen-catalog.mjs` failed for cipp after armada 2.7.0 renamed its settings to `ARMADA_CIPP_*_CONFIG` ("cannot derive an env prefix from []"); an override's `envPrefixes` now wins, which fixed the one failing gateway test file (`backends.test.ts`).
- Added, local Code Mode for plugin users without Azure (armada 2.8.0): a new `codemode` entry in `plugins/armada/.mcp.json` runs `mcp/codemode/server.mjs`, a stdio server bundled from `mcp_servers/mcp-gateway/src/local.ts` (`tsup.bundle.config.ts`, built by `scripts/rebuild_armada_bundles.mjs --only codemode`). It reads the plugin's own `.mcp.json`, starts only the connectors whose credentials are set, and offers the same `search`/`execute`/`apply_writes`/`save_script`/`approve_script` tools under a single-user policy (reads run, writes wait for `apply_writes`). Off by default, so an install does not double its connector processes: set `ARMADA_CODEMODE=only` (or `add`) in `~/.config/atlas/atlas.env`. Other settings: `ARMADA_CODEMODE_PII`, `ARMADA_CODEMODE_CONNECTORS`, `ARMADA_CODEMODE_SCRIPTS_DIR`, `ARMADA_CODEMODE_TIMEOUT_MS`, `ARMADA_CODEMODE_AUDIT_FILE` (audit goes to stderr otherwise). It always lists `codemode_status` (read-only: mode, which connectors have credentials, how to turn Code Mode on) and sends server instructions at initialize that give the search, execute, apply_writes order, so a client that defers tool schemas still knows how to use it. Helpers in `src/local-mode.ts`; tests `src/local-mode.test.ts` (21). Every Code Mode tool now carries a title and both permission hints (`codemode.test.ts`), as `plugins/atlas/scripts/test_connector_protocol.py` requires of every bundled server. The catalog generator, `test_armada_contract.py` and `test_repo_counts.py` skip the `codemode` entry, which is not a vendor connector. Smoke run with a dummy key: `.atlas/evidence/codemode-local-smoke.txt`.

## atlas 18.5.1, marketplace 6.5.1 - 2026-12-22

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

## atlas 18.5.0, marketplace 6.5.0 - 2026-12-22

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

## atlas 18.4.0, marketplace 6.4.0 - 2026-12-21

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

## atlas 18.3.0, marketplace 6.3.0 - 2026-12-21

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
- Added, phase gates (atlas): the status header now displays a signed phase ledger (`.atlas/.run/phase/<sid>.json`, `scripts/atlas_phase.py`) and cannot move it. Each of the seven transitions has an exit artifact checked by hooks or the script, spawning edit seats and editing product code are denied below their phase, red and green runs are captured from real tool results, the owner approves with `validate: approve` or waives with `atlas waive <phase>: <reason>`, and Stop rule x blocks a header ahead of the ledger. `ATLAS_PHASE_GATE=off` is the restart-time switch. Docs: `docs/architecture/phase-gates.md`.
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

## atlas 18.2.1, marketplace 6.2.1 - 2026-12-16

- Added, `atlas_mux.py` (atlas): `spawn-team --role R --count N` starts N parallel seats of one role (over `ATLAS_MAX_TEAM` is refused; editing seats each need a `## member:` slice), and the boot text, output style, skill, subagent kit and ROUTE message now tell the lead to send independent slices out as one team, not one seat after another.
- Removed, fallow impact row (atlas): the Claude Code status line no longer prints the `fallow impact` row. It ran `fallow impact statusline` in the background for each folder and showed `fallow impact  off` wherever Fallow Impact was not enabled, which was every session here. The omp status line keeps its fallow column.
- Fixed, full gate on a fresh clone (repo): `scripts/tsc_baseline.py` and `scripts/tsc-baseline.txt`, which `scripts/gate.sh` and `scripts/test_tsc_baseline.py` need since 18.2.0, were ignored by `.gitignore` and never committed, so `scripts/gate.sh full` failed at `root-pytest` anywhere but the checkout that made 18.2.0. Both are now tracked.

## atlas 18.2.0, marketplace 6.2.0 - 2026-12-16

- Decided (roadmap, 2026-12-16): no CI test workflow, the local git hooks stay the test gate (R022, R063); the global `~/.atlas` projects cleanup is not run (R071); the 12.3.1 scorecard diff is dropped as obsolete (R092).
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

## atlas 18.1.0, marketplace 6.1.0 - 2026-12-16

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

## atlas 18.0.0, marketplace 6.0.0 - 2026-12-15

- Added, lesson trials (atlas): each model-inferred lesson in `.atlas/memory/MEMORY.md` is on a randomized trial. Session start shows the lessons that fit one capped slot of 900 chars (`ATLAS_TRIALS_SLOT_CHARS`; 17.x had 380 and its slot always held the first entry; with trials on the session start text is up to about 520 chars longer, about 130 tokens, and the 3500 boot limit grows by the same 520): one pinned correction rotating by session id, then proven lessons, then lessons on trial assigned on, never retired ones, and only lessons shown are credited as shown; it adds one line `atlas trials: ...`, and falls back to every lesson on any engine error. SessionEnd of a lead session credits the outcome to the on and off arms of the lessons it was assigned (idempotent per session): counted means a code file changed or a dispatch ran; clean means no gate block, no failing final test run, no user correction and no assumption admission. Lessons are promoted to proven or retired; user corrections are pinned and never trialed; worker seats and subagents never credit. CLI `scripts/atlas_trials.py` (`status`, `explain`, `pin`, `retire`, `revive`, `credit`); `ATLAS_TRIALS=off` restores the 17.x boot. The ledger is written under a flock; the harmful retire line is p_better 0.01 (`ATLAS_TRIALS_RETIRE_AT`, `ATLAS_TRIALS_DEMOTE_BELOW`). It writes only `.atlas/memory/trials.json`, `.atlas/memory/trials.lock` and `.atlas/.run/trials/`. Tests: `hooks/test_lesson_trials_wiring.py`, `scripts/test_atlas_trials.py`, `LessonTrialsWriteContract` in `hooks/test_atlas_contract.py`. Docs: `plugins/atlas/README.md` and `docs/reference/atlas-reference.md` (Lesson trials). Bench numbers: docs/audits/2026-12-15_atlas-18.0.0-lesson-trials.md.

## atlas 17.56.2, marketplace 5.63.2 - 2026-12-15

- Fixed, lead inline limit in live sessions (atlas): the limit passed its tests but never fired. Read-only calls (native Read, Grep and Glob, read-only shell, and the context-mode and lean-ctx read, search, compose and execute tools) returned before the count, so the lead's lookups, the bulk of its inline traffic, were unlimited. Read-only work now has its own limit, `ATLAS_INLINE_READ_LIMIT` (default 12 since the last dispatch, 0 disables), and the deny names the fix: spawn an explorer seat. As with the 7-op deny, a simple resolved task with no team launched in the run stays exempt. Team commands, bookkeeping, git, test and gate runs, and reads under `docs/`, `.atlas/` and of `report:` paths are still never counted.

## atlas 17.56.1, marketplace 5.63.1 - 2026-12-15

- Reverted, status line under the fullscreen renderer (atlas): the status line prints the same rows as 17.55.1 again. The two-row fullscreen form added in 17.56.0 changed the status line output without being asked for and is removed. The doctor `display-renderer` check still passes under fullscreen and `atlas_doctor.py --fix` still never writes `"tui"`.

## atlas 17.56.0, marketplace 5.63.0 - 2026-12-15

- Changed, seat reports (atlas): the worker brief caps the final report at 1200 chars and routes work by job across the tool set: lean-ctx to read and search code, context-mode for tests, builds, logs and big output, claude-mem search before re-discovering prior work, fallow for JS/TS dead code and impact. Workers may now call the read-only claude-mem search tools and five read-only fallow tools without a prompt. `atlas_mux.py wait` prints each seat's STATUS line and up to 3 EVIDENCE lines, so the lead opens a `report:` path only on a failure or a missing detail. The short `spawn-team` and `reap` output keeps only what the lead acts on; `--json` is unchanged.
- Added, task size cap (atlas): `spawn-team` refuses a member task over `ATLAS_TASK_MAX_CHARS` (default 8000, 0 disables) and names the fix: split it with `## member:` headings or into more teams.
- Changed, phase headers (atlas): the lead sends one header-only line at each phase change, then one full reply when complete, blocked or needing a decision (output style, session boot text, `CLAUDE.md`).
- Fixed, status line under the fullscreen renderer (atlas): with `"tui": "fullscreen"` or `CLAUDE_CODE_NO_FLICKER=1` the status line prints two colored rows (the usual first row, then phase, live count, gates and verified age) in place of the tall grid that fullscreen cut off. The doctor `display-renderer` check passes under fullscreen and `atlas_doctor.py --fix` no longer writes `"tui"`.
- Fixed, lead inline limit (atlas): the inline-work counter counts the context-mode and lean-ctx shell, read and search tools like native Bash and Read, so the 7th inline op since the last dispatch is denied whichever tool makes it. Bookkeeping commands, git, and `docs/` and `.atlas/` work stay exempt.

## atlas 17.55.1, marketplace 5.62.1 - 2026-12-14

- Fixed, skill lint findings (atlas): cleared four classes of NVIDIA SkillEvaluator 1.4.0 Tier 1 findings with no behavior change. Seven skills gained a top-level heading, two `atlas-wiki` references no longer carry a personal path, five `argument-hint` fields use `[name]` instead of `<name>`, and three unparseable links (`atlas-audit`, `atlas-orchestrate`, the `atlas-readme` seed template) are now plain text.

## atlas 17.55.0, marketplace 5.62.0 - 2026-12-14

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

## atlas 17.54.0, marketplace 5.61.0 - 2026-12-10

- Changed, every atlas role runs as a background tmux seat (atlas): with tmux on PATH the dispatch hook now denies an in-process `atlas:*` Agent dispatch for closing and read-only roles too (planner, verifier, completeness-critic, docs-curator, docs-auditor, explorer, db-prober) and names `atlas_mux.py spawn-team --role <role> ...`, which starts exactly one seat. No atlas subagent is listed below the prompt box. Without tmux, under omp, or with `ATLAS_TEAM_GATE=off` the roles run in-process as before. `tripwire_dispatch_spec._team_blocks`, `_team_note`; `prompt_optimizer_core` routing text.
- Added, `atlas_mux.py` (atlas): `spawn-team --role R` builds a one-seat team of any of the 11 roles with the matrix model and tools profile; `wait --team T --max-s N` returns `team T: still running after Ns (k/m reported)` with exit 0 and kills nothing, so a lead can loop it in the foreground; `wait` prints `report: <path>` under each member's STATUS line. Tests `test_atlas_mux_roles.py`.
- Changed, the lead waits in its turn and sends one reply (atlas): the output style, orchestrate skill, `subagent-kit.md`, `laws-and-gates.md`, the session boot text, the (w) gate text and the repo `CLAUDE.md` gates block tell the lead to run `wait --max-s 570` as a foreground call and repeat it, not to end the turn or send an empty reply, and to send one reply when the request is complete, blocked or needs a decision. The completion gate lets a Stop through with no block when a lead background shell or Monitor job is running and the status header phase is not `done` (`completion_gate_core._main`, tests `BackgroundJobStopTest`). Known ceiling: a job that never exits keeps the gate quiet until the lead claims done.
- Fixed, lead inline work through lean-ctx was never counted or denied (atlas): `event_dispatch.select()` now sends `ctx_patch`, `ctx_shell` and `shell` MCP calls to `dispatch_tripwire`, which treats them as Edit and Bash. The simple-task exemption ends at the second distinct target-code file in a run. Lead-facing text now says: at most one target file and a handful of reads inline, anything more goes to a worker. Tests `test_fix_simple_inline.py`, `test_lean_ctx_edit_and_shell_tools_select_the_tripwire`.
- Fixed, doctor delegation rate counted worker sessions (atlas): `mine_colony_adherence` measures delegation over lead sessions only and counts a `spawn-team` call as a dispatch. Before, 151 of 152 "non-delegating" edit sessions in 14 days were workers. Tests in `test_colony_adherence.py`.
- Fixed, session boot text over its budget dropped the dashboard line (atlas): the boot head is shorter and prints the plugin scripts path once, so the text fits 3500 characters in an unscaffolded project at a long checkout path.
- Fixed, agent names cut at the tail made sibling workers look alike (atlas mod): the band, the SUBAGENTS lanes, the agent table and the side panel's team view size the name column to the longest name (`nameColW`) and, where a name still does not fit, drop its role prefix and then cut it in the middle so the tail survives (`fitName`). The channel tab's quiet-senders list uses `fitName` too, and the uncalled `teamBody` panel renderer is removed. Tests in `chomp-lanes.test.ts`, `mission-layout.test.ts`, `mission-panel.test.ts` and `panel-layout.test.ts`.
- Fixed, doctor warnings that `--fix` could never clear (atlas): three checks promised a repair `--fix` does not make. `atlas-layout` now says a container folder (a `.atlas` in a parent of the project) is not moved and to run the `mv` command `--fix` prints. `project-memory` no longer counts remeasure stamps, which the migration always skips, and `--fix` prints one line of counts (`memory migration: moved N, stamped N, left N (...)`) instead of the raw plan, which put the full text of other projects' memory entries on the terminal. `project-identity` warns only for rows `--fix` re-points (rows that own runs or facets and have a valid root to move to), reports the rest as information, and `--fix` prints `project identity: rows re-pointed N, nothing to re-point M`. Tests `HonestFixWarningTest` in `test_atlas_doctor_layout.py`.
- Fixed, stale carried todos block an unrelated session (atlas): `atlas_todo.open_items` no longer counts a row that `carry_over` brought from an earlier session until the current session updates it (`updated_at` later than `carried_at`). Completion-gate condition (i) and `counts()["open"]` read that rule, so a carried row still shows on the board and the boot line but does not block Stop. Telemetry before the change: (i) blocked 41 Stops in 19 sessions in 14 days. Test `test_open_items_skips_a_carried_row_until_this_session_touches_it`.
- Fixed, verifier coverage read 0.00 for test-verified work (atlas): `atlas_finding.py` logs one `finding:verified` event on the current run when it writes a `verified` finding, and `atlas_db.verifier_coverage` and `derive_run_metrics` count each such finding as one verification next to verifier dispatches (`_run_coverage_counts`). The 1.0 cap stays. Known limits: a `verified` stamp is counted whether or not a test ran, an `atlas:verifier` that also stamps counts twice, and a stamp written inside a tmux worker lands on the worker's run, not the lead's. Old runs keep their stored value.
- Fixed, doctor reported real zeros as fabricated (atlas): `mine_facet_uningested_hardcoded_zero` no longer flags `dispatch_count = 0` on an un-ingested facets row. `chronicle_facet.py` writes that zero on purpose for a run with no dispatches, so the finding re-opened on every fresh session and its proposed backfill erased real values. The upkeep backfill in `atlas_maint._db_part` had the same fault and no longer touches `dispatch_count`. Tests `test_facet_uningested_zero_dispatch_count_is_real` and `test_facets_backfill_keeps_real_dispatch_count_zero`.

## atlas 17.53.1, marketplace 5.60.1 - 2026-12-09

- Fixed, subagents listed below the prompt box (atlas): with tmux on PATH, a dispatch under a user-level or built-in agent type (`Code Reviewer`, `general-purpose`, `Explore`) is routed to a tmux team from the first one, armed session or not, at one worker per dispatch. Before, every guard opted out for a type without the `atlas:` prefix. 17.53.0 exposed it by trimming two rules from the output style and the atlas-orchestrate skill (only closing and read-only `atlas:*` roles run in-process; review workers go through `spawn-team`); both are back. Not routed: `fork`, `claude-code-guide`, `statusline-setup`, `web-fetch`, types from other plugins, omp, no tmux, `ATLAS_TEAM_GATE=off`. Code: `_foreign_worker` in `hooks/tripwire_dispatch_spec.py`. Tests: `ForeignAgentTeamRouteTest`.

## atlas 17.53.0, marketplace 5.60.0 - 2026-12-09

- Ops, maintainer machine only (no product change): `export ATLAS_TEAM_DEBUG=1` added to `~/.zshrc` so every new Claude Code session writes the TEAM trace (`plugins/atlas/mod/host/team-trace.ts`) to `.atlas/.run/team-debug.jsonl` while the TEAM-reads-idle report is open. Checked with `zsh -ic 'echo $ATLAS_TEAM_DEBUG'` -> `1`. Remove the line once that report is closed.
- Fixed, audit 2026-12-09 risks and gaps (atlas):
  - Settings safety: `atlas_control.mutate_settings` refuses to write when `~/.claude/settings.json` exists but cannot be parsed, instead of writing `{}` back over it; `atlas_statusline._save` writes atomically (temp file + `os.replace`, mode kept). Tests in `test_atlas_control.py`, `test_atlas_statusline.py`.
  - Dashboard: `/api/sessions`, `/api/sessions/<id>`, `/api/connectors/export` and `/api/memory` GETs now need the dashboard token (`_SENSITIVE_GET` in `atlas_dashboard.py`). Test `SecurityGuardTest.test_session_connector_export_and_memory_gets_need_token`.
  - Prompt optimizer: the Ollama HTTP call uses an opener with an empty `ProxyHandler`, so `HTTP(S)_PROXY` can no longer route a prompt off the machine (`prompt_optimizer_core.run_via_api`). Test `RunViaApiTest.test_ollama_call_bypasses_proxy_env`.
  - Doctor: `atlas_doctor.py --fix` skips `git reset --hard` on the marketplace clone when it has uncommitted changes or unpushed commits, and prints the manual command. The atlas-setup skill and `references/repair.md` run the read-only doctor first and run `--fix` only after the user says yes.
  - `asset_audit.py` docstring and `--apply` help now say what `--apply` does: it moves AUTO skill and agent directories to `~/.claude/{skills,agents}-disabled` with a restore manifest.
  - atlas-testing `references/workflow.md` reverts a seeded fault from the `.bak` copy, never `git checkout --`, so uncommitted edits survive.
  - Gate text: block messages in `dispatch_tripwire_core.py` and `completion_gate_core.py` print the absolute scripts path instead of a literal `${CLAUDE_PLUGIN_ROOT}`, which is unset in the model's shell. The completion gate's test-run credit (g) now requires the test command to have passed (`_result_failed`; DB path filters `is_error = 0`).
  - Team workers: at the time budget `atlas_mux.py` warns the worker and lead, waits `ATLAS_WORKER_GRACE_S` (default 120; 0 = old immediate kill), saves the worker's diff and untracked-file list to `.atlas/.run/salvage/<run>-<member>.patch`, then kills; the finish summary names the patch.
  - Maintainer tooling moved out of the shipped plugin to `tools/atlas-lab/` (`git mv`, about 18,700 lines): the done-claim eval rigs, verifier and decision evals, parity rig, history and isolation benches, the scorecard package, `done_claim_eval.py` and its rubric, and the atlas-prompt eval runner. `done_claim.py --eval` loads it from the repo checkout and says it is repo-only otherwise. `scripts/gate.sh` runs the lab tests (`lab_fast` on push, `lab_full` on full); slow ones are listed in `scripts/gate-slow.txt`.
  - Oversized files split with re-exports and no behavior change: `atlas_doctor.py` (5,021 -> 1,485 lines, 8 `doctor_*` modules), `completion_gate_core.py` (4,363 -> 1,528, 6 `gate_*` modules plus `gate_core_ref.py`), `dispatch_tripwire_core.py` (3,554 -> 1,263, `tripwire_*` modules). Moved code reads names that tests patch through the original module at call time. `telemetry/allowed-keys.json` regenerated for the new modules' fault keys.
  - Explorer seats run on sonnet for `audit/low` and `audit/medium` (`contracts/scope-matrix.json`); `fix/*` explorers stay on haiku. `agents/explorer.md` says a full-read brief means every line, not a grep survey.
  - `plugins/atlas/references/env.md` documents all 182 `ATLAS_*` variables; `EnvDocContract` fails when Python code reads one that has no row. `ATLAS_OPTIMIZE_TIMEOUT` registry default corrected to 25 to match the read site.
  - Gate block messages end in one `-> ` step with known values filled in; the inline-edit denial also says why the session is not exempt. The PreToolUse `*` matcher stays: `recall_gate` acts on the first tool call of a session, whatever the tool.
  - orchestrate skill: the dispatch, tmux and status-header rules live once (`subagent-kit.md`, the output style); `SKILL.md` lists 5 references for an ordinary change and indexes the other 23 under "Only when".
  - Dashboard pages share `dashboard_ui/js/page-util.js` instead of six copied helpers. Dead `mod/design/paint.ts` removed.
  - atlas mod never reads idle while work is open: the lead lane shows `waiting: <tool> <command>` while a lead background task runs (Bash `run_in_background`, Monitor, an MCP call moved to the background), and `gate open: (i)(t)` while this session's last Stop verdict blocked; the band reads working in both cases. A task ends on its task-notification, a lead `TaskStop`/`KillShell`, or its own timeout (else 2 h); an event from a Monitor that is still running does not end it, even in one message with another task's completion (`notifiedEnds` no longer matches across notifications). The gate note clears on an allowing Stop (`mod/data/background.ts`, `host/discipline.ts`, `host/poll.ts`, `host/frame.ts`, `view/hud/chomp-block.ts`). Tests `mod/host/lead-wait.test.ts`.
  - `docs/architecture/atlas-harness-parity.md` cites the split gate and tripwire modules by file and symbol instead of line number, so a later split cannot strand the cites.
  - `tools/atlas-lab/` tests run on a fresh clone: `.gitignore` now allows the directory, so `conftest.py`, `pytest.ini` and `README.md`, left out of the move commit, are tracked.
  - `scripts/gate.sh full` no longer hangs when its stdin stays open: only `push` reads the ref lines git sends there.
  - `fallow_gate.py` writes a fault row for a payload that is not valid UTF-8 on every Python: it decodes stdin bytes itself, where text-mode reading raised outside UTF-8 mode and the second read found stdin empty. Test `test_hook_hardening.py` `FallowGateBinaryPayloadTests`.
  - Team workers no longer die at spawn when their tmux pane starts in a deleted directory (a tmux server started in a since-removed worktree): `atlas_mux.py run-worker` passes the run root to the plugin-dir probe instead of calling `os.getcwd()`, and resets its cwd to the root when the inherited one is gone. Test `test_atlas_mux_deleted_cwd.py`.
  - Skills: synthetic prompts replace real ones in `atlas-prompt/evals/cases.json`; employer name removed from seven generic references; `db-audit.md` no longer claims `validate-readonly-query.sh` is hook-wired; one findings.json schema (`scaffolding.md`), the others link to it; three broken `${CLAUDE_SKILL_DIR}` paths fixed; atlas-ux-test uses the options the user passes; README points at `plugin.json` for the version.

## atlas 17.52.3, marketplace 5.59.3 - 2026-12-09

- Fixed, tmux liveness probes on finished todo rows (`plugins/atlas/scripts/atlas_todo.py` `launch_finished`, `_probe_launches`; `plugins/atlas/scripts/atlas_dash_work.py` `_todo_view`): a row that is archived, completed or dropped keeps its `launch` record but is no longer probed. Three dead rows (`atlas-work` session gone since 2026-10-16) were probed on every `carry_over`/`sweep`, 12,482 failed `list-panes` lines for one row in `atlas_mux.log`; the probe on the live board went from 41.6 ms to 4.3 ms. Tests, `plugins/atlas/scripts/test_atlas_todo_launch_probe.py`.

## atlas 17.52.2, marketplace 5.59.2 - 2026-12-09

- Added, atlas mod TEAM debug trace (`ATLAS_TEAM_DEBUG=1`, `plugins/atlas/mod/host/team-trace.ts`): writes each step that fills the status tab's TEAM section (timers, host agent list, tmux team poll, squad, pane workers) to `.atlas/.run/team-debug.jsonl`, to find where running workers drop out when TEAM reads idle. Off by default. Tests, `plugins/atlas/mod/host/team-trace.test.ts`.

## atlas 17.52.1, marketplace 5.59.1 - 2026-12-09

- Fixed, completion gate block loops (`plugins/atlas/hooks/completion_gate_core.py`): inside a Stop-hook block chain, a reply that made no tool call since the block it answers now ends the chain on that repeat instead of after two more identical blocks (`_idle_since_last_block`, `_idle_repeat`, `idle` on `_block_loop_state`). A text-only reply changes nothing the gate checks; in the 14 days to 2026-12-09, 36 of 113 in-chain gaps in the looping sessions were text-only. Sets holding (n) or (r), which the reply text itself fixes, keep the normal cap of 3. The user still sees the "gate gave up" notice.
- Fixed, gate re-run shortcut (`plugins/atlas/hooks/gate_rerun.py`): a test command whose output goes to a plain file (`> out.txt 2>&1`, `>> log`, `&> log`, `2>&1 > log`) is now recognized and re-run without the redirect, so a green run clears (m) and the paperwork letters (live c02b2446 ran `npx vitest run ... > vt.txt 2>&1` and stayed blocked on (m)). A redirect to anything but a plain path is still rejected.
- Fixed, status tab PLAN rows that repeat the prompt (`plugins/atlas/hooks/prompt_optimizer_core.py`, `completion_gate_core.py`): the prompt hook no longer writes one board row per phase from the prompt's first line (`plan_upfront`, `ATLAS_PLAN_UPFRONT` removed), and the (o) block asks the model to re-tag its own todo steps with `[implement] `/`[verify] ` instead of running `atlas_todo.py scaffold`. Live sessions f0f75806 and bb0af791 showed six `[research] <prompt>` ... `[verify] <prompt>` rows; c02b2446 showed the same from a gate-suggested scaffold. PLAN now holds only the steps the model wrote.
- Tests, `plugins/atlas/hooks/test_gate_friction_2026_12_09.py`.

## atlas 17.52.0, marketplace 5.59.0 - 2026-12-09

- Added, atlas mod: Chomp-bot lanes are the whole TODO and SUBAGENTS block above the prompt, one text row per lane and nothing else (no TODO tree, title or column row; the row count is the lane count). A lane is the short agent name, a state mark, the agent's clock in a fixed 7 cells, a five cell robot head (`plugins/atlas/mod/view/hud/chomp-art.ts`) and a food track of braille beetles (`chomp-lanes.ts`). Every open todo is a labelled beetle in its owner's lane, queued with that agent's tool calls; todos with no owner or owned by the lead go in a `lead` lane. A completed todo moves to the front of the queue and is swallowed at the mouth, a cancelled one is removed. A done or failed lane shows its end state and final time for 3 s after the agent stops, then leaves and the block shrinks (`chomp-block.ts`, `hud.ts` `blockIn`, `slot.ts`). `ATLAS_HUD_AGENTS=table` restores the TODO tree and the table. Preview in a terminal with `bun mod/view/hud/chomp-demo.ts --play` from `plugins/atlas`. Each queued item (open todo or tool call) appears once on the food track and the track is empty after the last one; tool calls read `Tool target` with the tool name capitalised (`Bash bun test mod`, `Read`).
- Tests, `test_init_adds_improvement_windows_to_db_stamped_4` (`plugins/atlas/scripts/test_atlas_db.py`) guards the schema 5 bump for a DB stamped 4.

## atlas 17.51.1, marketplace 5.58.1 - 2026-12-08

- Changed, changelogs: all 10 tracked changelogs are cleaned of en and em dashes, curly quotes and ellipses outside code spans; a contract test (`ChangelogTypographyContract` in `plugins/atlas/hooks/test_atlas_contract.py`) keeps them clean.
- Fixed, `.atlas/**/*.lock` is ignored again in the atlas-setup gitignore seed, the repair reference and this repo's `.gitignore`, so lock files from older atlas versions are never committed.
- Fixed, repo hygiene: 27 stale lock files under `.atlas/archive` are untracked.

## atlas 17.51.0, armada 2.7.1, marketplace 5.58.0 - 2026-12-08

- Changed, armada bundle rebuild (`scripts/rebuild_armada_bundles.mjs`): the `mcp_node` libs build with `--no-clean`, so `dist/*.d.ts` survives the rebuild.
- Added, `scripts/mcp_typecheck.sh`: runs `tsc` over every `mcp_servers/*-mcp`; `--build-libs` builds the `mcp_node` libs first for a fresh clone. `scripts/gate.sh` runs it as step `mcp-tsc` in the push and full sets.
- Changed, atlas memory (`plugins/atlas/scripts/atlas_memory.py`): lock files for durable `.atlas/` files now live under `.atlas/.run/locks/`.
- Changed, `plugins/atlas/skills/atlas-setup/scripts/validate_gitignore.sh`: the pairing rule accepts selective child allowlists; the secret-leak rule allows `.env.template`, `.env.example` and `.env.sample`, and catches `!.env` and `!.env.*`.
- Changed, atlas tests: git config is isolated process-wide in `plugins/atlas/scripts/_test_isolation.py`, also imported by `plugins/atlas/conftest.py`.
- Fixed, `plugins/atlas/scripts/atlas_crew.py` worker launch: a signal shim unblocks and resets SIGINT and SIGQUIT before exec; `_hand_terminal` finds the pane tty from stdin, stdout, stderr or `/dev/tty`.

## atlas 17.50.0, armada 2.7.0, programmer 1.0.6, marketplace 5.57.0 - 2026-12-08 -- the block above the prompt shrinks as rows finish; the status tab gains category colours, ACTIVITY and TIMELINE; atlas-taste/setup/doctor audit fixes
- Fixed, atlas-taste/atlas-setup/atlas-doctor audit (2026-12-08): the atlas-taste Stop hook named its script through `${CLAUDE_SKILL_DIR}`, which Claude Code leaves empty in hook commands, so the finish gate never ran and every Stop after the skill loaded was blocked (exit 2); oklch and other CSS Color 4 functions are checked; gate rounds count correctly; setup's plugin-health and gitignore validator report honestly; doctor's 10 undocumented flags are documented and `--ledger` rounds. Details in `plugins/atlas/CHANGELOG.md` 17.50.0; finding `AUD-2026-12-08-taste-setup-doctor`.
- Changed, atlas mod block above the prompt: a TODO or agent row that finished more than `LINGER_MS` (15 s) ago is no longer its own row; the summary row counts it. A failed row stays. A done row with no finish stamp is not treated as stale (`isStale`, `mod/view/hud/hud-model.ts:93`; `planWindow`, `:150`). With no open row and nothing fresh the HUD draws no box (`mod/view/hud/hud.ts:407`).
- Changed, atlas mod row cap: `HUD_MAX_ROWS = 6` binds `composeSlot`, the block above the prompt (`mod/view/band/slot.ts:85,112`, defined `mod/view/hud/hud.ts:450`); `hudLines` and `hudRows` themselves do not cap (`hud.ts:411`).
- Changed, atlas mod plan-row keep order under the cap: blocked, failed, waiting, running, fresh done, queued; overflow is counted on the summary row by state. Agent rows keep running ahead of failed (`PRIORITY`, `AGENT_PRIORITY`, `mod/view/hud/hud-model.ts:84-85`).
- Changed, atlas mod slot height: it falls as rows leave during a run, and holds `SLOT_FALL_HOLD_MS` (1000 ms) after a rise (`mod/view/band/slot.ts:76,90-93`; the rise stamp is kept in `mod/host/hooks.ts:46,401`). Before, it did not fall while a run lasted.
- Added, atlas mod category colours: `mod/design/category.ts` maps seven categories (phase, plan, agent, gate, context, calls, time) to `cat_*` tokens, defined in both `PALETTES` themes (`mod/design/atlas-ui.ts:29,35`) with exact 256-colour indices (`:115`).
- Added, atlas mod `ganttRow` (`mod/design/gantt.ts:15`): one fixed-width bar per span, eighth-block precision, with an ASCII form.
- Changed, atlas mod side panel status tab: section heads and the phase rail wear category colours (`mod/view/panel/status-tab.ts:37-54`); a role-coloured chip follows each agent name (`mod/view/panel/status-graphics.ts:27-34`); new ACTIVITY section, a 3-row braille chart of tool calls over the last 60 s that reads the mod's dash with no samples (`status-graphics.ts:59,71-83`); new TIMELINE section, one gantt row per agent, `AGENT_ROWS` (5) then `+N more` (`status-graphics.ts:96-118`). When the pane is short ACTIVITY and TIMELINE drop first (`status-tab.ts:212-221`).
- Tests: new `mod/view/hud/hud-clearing.test.ts`, `mod/view/band/slot-clearing.test.ts`; about 12 tests in `mod/view/band` and `mod/view/hud` that pinned the old contract (for example "the block is still drawn long after agents ended") were rewritten.
- Known limits: the agent mark is a one-row chip, not half-block pixel art; ACTIVITY covers 60 s because the calls ring holds one minute; nobody has checked the colours in a live terminal; `ATLAS_HUD=off` still removes the TODO and Subagents rows (`mod/host/hooks.ts:364`).
- Verified: from `plugins/atlas`, `bun test mod` printed `3989 pass, 31 skip, 0 fail, Ran 4020 tests across 250 files` on 2026-12-02.
- Fixed, atlas doctor false all-clear: `mine()` now reopens a finding marked `applied` when its miner still fires and the fix landed more than `APPLIED_REOPEN_DAYS` (14) days ago, a full miner window (`scripts/atlas_doctor.py`, `mine`). Before, `--list-findings --status open` returned 0 while 11 applied findings still fired; on 2026-12-07 the live store reopened 10 of them (one, the facets backfill below, stopped firing).
- Fixed, telemetry tool-error rate: Claude Code's own pre-run permission checks ("This command requires approval", "A variable in this command can't be checked before it runs" and seven more) and hook errors whose bracket names a script path (the fallow gate) now count as `denied`, not as tool failures (`scripts/atlas_db.py`, `DENY_MARKERS`, `_HOOK_ERROR_PREFIX`). The daily maintenance backfill reclassified 1088 rows; the Bash error rate over 14 days fell from 23% to 7.3% (365 real errors in 5010 calls that ran).
- Fixed, atlas maintenance (`scripts/atlas_maint.py`): runs the one-time facets backfill the applied finding prescribed but never ran (fabricated 0s to NULL where `message_count IS NULL`; 159 rows live); records a failed DB pass in `hook-faults.jsonl` as `atlas_maint.db` instead of only printing it from a detached process; prunes `status-gates-*`, `status-segment-*` and `statusline-fallow-*.cache(.lock)` files untouched for 7 days (before, only the omp status refresh pruned them, so Claude Code users kept every file: 440 live, 378 removed); drops `maint-stamp.json` project keys whose folder is gone (12 dead scratch paths).
- Fixed, `atlas_todo.register_member`: when another lead's channel reap deletes the lead channel between the unlocked read and `join()`, it now opens a live lead channel instead of recording a fault and handing the worker a dead channel name (fault seen 2026-11-30, `Firm360-Reports@master/lead-3126e1`).
- Tests: `test_mine_reopens_only_stale_applied_findings` (test_atlas_doctor.py), two subtests in test_atlas_db_denied.py, `test_facets_backfill_nulls_fabricated_zeros_only` and `test_main_prunes_stale_caches_and_dead_projects` (test_atlas_maint.py), `test_register_member_falls_back_when_the_lead_channel_is_reaped_mid_join` (test_atlas_channels.py). Each failed with its production change reverted. `python3 -m unittest` over the 11 touched suites: `Ran 634 tests ... OK` on 2026-12-07.
- Fixed, telemetry (audit 2026-12-07 batch 1, `docs/audits/2026-12-07_atlas-deep-audit/report.md` A-001..A-007, A-041..A-043, A-048): tool-input summaries are truncated per field so the stored JSON stays valid (the Stop gate and omp role parsing could not read 16% of edit calls); `atlas_db.verifier_coverage()` is the one coverage function and counts only implementer-class dispatches; `canonical_agent_type()` strips a leading `atlas:` at write time; five missing indexes added (SCHEMA_VERSION 5); one `PRUNE_TABLES` list; Claude Code sidechain prompts no longer count as user prompts; stale temp-path `ingest_files` rows are dropped; derive, facet and backfill failures go to `hook-faults.jsonl`; turn scoring writes metrics once, stores a skip row instead of re-buying an unanswered exchange, and logs scorer stderr. Not done: closing never-ended orchestrator runs, one table set for `purge_observer`/`purge_tmp`, the asset-restore signal (nothing in the code sets it).
- Fixed, tmux worker reports: `run-worker` saves every worker's full final message under `.atlas/.run/board/reports/` and the board row names the file; the worker brief no longer asks workers to post with an `atlas_todo.py report` heredoc (Claude Code denied that form as "requires approval" and cut copies at 8 KB); `wait` prints each report path and counts `STATUS: BLOCKED`/`FAILED` as a failed member even on exit 0.
- Changed, a quieter lead session: the output style and operating contract drop the "update every few tool calls" rule; a background notification that needs no decision gets an empty reply; one consolidated reply per request. The lead's PostToolUse context gets only report, blocked and question board messages, one line each; the "Routing note: N inline ops" fires once at the threshold.
- Fixed, atlas mod rows that never cleared: done rows age by the render clock, not the last snapshot's; a done todo with no `completed_at` ages from the first render that saw it done; `composeFixed` honors the health card and stale todos no longer pin the fixed slot; `session.start` resets ended agents, refusals and worker facts.
- Fixed, telemetry follow-up (A-043, A-005, A-002): `reap_stale_worker_runs` also closes orchestrator runs idle past `ORCHESTRATOR_IDLE_S` (24 h; `ended_at` = last activity, and a later Stop still finalizes the run); `purge_observer` and `purge_tmp` use the one `PRUNE_TABLES` set; every writer of `agent_type` stores the name without the `atlas:` prefix.
- Fixed, Stop gate (audit batch 2): (q) counts only branches of this session's teams and only when code changed (A-011); `atlas_wt merge` now needs a verifier record newer than the branch head and not written by the worker itself (A-011), so a finding recorded before the worker's last commit is refused; a concession is cleared on any passing Stop and lapses when the changed-path set grows (A-014); (j) lists only worktrees this run created, (h) ignores fenced blocks and legend lines in ROADMAP, (w) is documented with an `ATLAS_GATE_WATCH=off` switch, (m) scans the transcript once and survives a torn line (A-076); the test re-run keeps the recorded cwd as a `cd <rel> &&` prefix and skips a cwd outside the repo (A-012); context-mode and lean-ctx shell tools count as test runs through one `SHELL_TOOLS` set shared with `done_claim.py` (A-013); `--collect-only`, `--help` and `--passWithNoTests` runs are not test runs (A-075); the "run the tests once" message names `scripts/gate.sh` and the accepted runners (A-077).
- Fixed, dispatch tripwire and hooks (audit batch 3): `ATLAS_TRIPWIRE_THRESHOLD` now moves the hard deny too (deny = threshold + 2, default 6) (A-015); an exempt explorer dispatch no longer takes a burst slot that denies closing roles for 30 s (A-018); the name-state file is written atomically, a DB error allows the op and records a fault instead of denying, and deny telemetry records whether the session was armed (A-079); a short follow-up prompt keeps the resolved scope until a new one replaces it or 12 h pass (A-017); the prompt hook opens atlas.db once and caches the scope vocabulary (A-072, partial: `prompt_decision.scope_classes()` and the Stop facet refresh in `ingest_session.py` still duplicate work); `event_dispatch.run_event` stops running PreToolUse handlers after one denies (A-079); `fallow_gate.py` allows with a notice when the fallow binary is below the version floor, ignores heredoc text that mentions a commit, and caches a passing audit by `git write-tree` hash; `format_after_edit.py` stops the prettier config search at the repo root (A-080).
- Fixed, boot and hook wiring (audit batch 4): the SessionStart context is fitted by `fit_boot_context` under `BOOT_CONTEXT_LIMIT` (3500): head lines are cut whole, the memory, resume, dashboard and colony sections are kept or dropped whole, and an open untrusted fence is always closed (A-019); dashboard ensure runs detached and boot reads a cached status (A-073; the colony probe stays synchronous because it gates the herdr autostart); a corrected worker report is judged on its own text after a block (A-074); the dead `mcp__mcp_search_work_state_write` matcher is gone from hooks.json and a contract test keeps hooks.json and hooks.codex.json on the same events and commands (A-078); `prompt_decision.scope_classes` caches the matrix per path and `ingest_session` skips its facet refresh on Stop, which `stop_tail` already does (A-072). Not changed: the Codex SessionEnd timeout stays 3 s, because Codex clamps it and the ingest already runs detached (A-010).
- Changed, off switches (A-016): `atlas_env.knob_off` and `omp/knobs.ts knobOff` read `off`, `0`, `false`, `no`, `disabled` in any case and with spaces as off; unset or anything else is on. The tripwire, Stop gate, git guard, recall gate, fallow gate and the omp extension use them, so `ATLAS_TRIPWIRE_HARD=OFF` and `=0` now work everywhere. `ATLAS_MANDATES` in omp is no longer case-sensitive.
- Fixed, batch 4 follow-up: a dashboard message addressed to the lead (`lead` or `lead-*`) is posted as a `question` note; posts to workers and subchannels keep `note`, so the lead's filtered inbox still receives it; claude-mem `work_state_write` calls on Claude Code (`mcp__plugin_claude-mem_mcp-search__work_state_write`) are captured to the todo board; the dead single-underscore matcher is gone from `event_dispatch.py`, `todo_capture.py` and `contracts/hook-bridge.json`; nine more hooks read their off switches through `knob_off` (`ATLAS_DASHBOARD` stays opt-in). Hand-parsed switches remain in `ingest_session`, `nudge`, `delegation_prewarn`, `docs_drift_watch` and `bash_advisor`.
- Fixed, omp extension (audit batch 5): the statusline render timer exists only while a run is open and never in a sub-session, and a tick with unchanged rows writes no widget (A-036); the channel view and todo fallback paint from a snapshot re-read every 1.5 s (2 s for todos) instead of re-reading the board, channels, teams, lanes and todos every 100 ms (A-037); the recall gate is advisory by default (`ATLAS_RECALL_GATE=deny` restores the block) and exempts mux workers, as in Python (A-038); the bridged hook list is never cached empty, reloads after 60 s and on session start or switch (A-039); PostToolUse hooks also run for failed tool calls with `is_error: true`, so the credential watch sees MCP auth errors (A-040); load failures are no longer cached as "guard off" in agent-guard, contracts and todo phases (A-091); settings and tool names are cached by mtime, and style and runstate paths resolve at call time (A-092); dirty-file hashing is one `git hash-object --stdin-paths` call and channel member todo spawns share a 20 s budget (A-093); `mcp__` commands are not wrapped in `lean-ctx -c`, and the board root walk lives in `omp/board-root.ts` (A-094); the Stop block cap reads `ATLAS_GATE_BLOCK_LOOP` (1-7, default 3) like Python (A-095; the stopBlocked half was not reproducible because the omp runner stops at the first block). Not done: `contracts/mandates.json` still says omp denies on recall; `reviseForChannel` spawns one `atlas_todo.py add` per member because there is no batch add.
- Fixed, team runner and git helper (audit batch 6): `run-worker` enforces the worker budget itself, kills the whole process group and posts `exit 124 [failed: over budget]` on every transport (A-032); signal handlers are set before the child starts, the child runs in its own session, a failure is classified from error events and exit status only (a worker's prose about a 401 is not a failure), and `finish()` always writes the exit line (A-064); `wait --timeout` defaults to the budget plus 60 s and each member's budget starts at its own launch (A-065); every git call goes through `_git` with a timeout (30 s, 120 s for `worktree add`), stdin closed and rc 124 on timeout (A-062); a branch whose `-d` fails is re-checked and kept with `late_commits: true` when it gained commits (A-063); the waiter marker carries the process start time, reap skips held members that never launched, the team record is saved atomically, and wait reads the board once per poll (A-066); token files are removed when a window fails and swept at reap, and the dirty-lead snapshot leaves `.env`, keys and local settings out (A-067); `reap` prints its merge and delete plan first (A-068, mux part). `atlas_git.git()` returns rc 124 on a timeout with `check=False` instead of raising (A-033); `inventory()` computes the protected branches once and takes dates from one `for-each-ref` (A-034); an f-string in `atlas_crew.py` that only parsed on Python 3.12+ is fixed, and a test scans every hook and script for that pattern (X-18).
- Fixed, board, irc and provider (audit batch 7): an unreadable channel registry records a fault, `may_post` denies and sweep archives nothing (A-054); join-or-open runs inside one registry update and a malformed channel is no longer treated as missing (A-055); tmux and ps probes run before the board or registry lock is taken (A-056); `irc check` resolves each peer by its latest event, so a peer that failed and later posted DONE no longer blocks (A-058); `post()` takes the seq from the log tail, skips non-dict lines and locks with LOCK_NB and a deadline, and crew_worker reads the log once per hook call (A-059); the local irc gateway requires PASS with the owner token (A-060); Ollama stays on loopback unless remote use is allowed, in the CLI and the dashboard routes (A-035); `stop_lead` matches the recorded process start time before SIGKILL, lead.log rotates, and the colony transcript scan is cached by mtime and size (A-069); `stream_failed` resets its retry count on a good event and `doctor` checks the model `resolve` launches (A-070). The herdr items (A-057, A-061) went away with herdr below.
- Removed, herdr: atlas no longer ships or drives herdr. Deleted `plugins/atlas/colony/` (630 vendored herdr and herdr-web-ui files), `atlas_herdr.py`, `atlas_remote.py` (the tailscale front for herdr-web-ui), `atlas_dash_herd.py`, `atlas_integrations.py` and `atlas_dash_integrations.py` (herdr-plugin adapters with the Integrations, Deck and Open-file pages and `/api/v2/open-editor`), `mod/data/herdr.ts`, the dashboard fleet strip, inspector, Launch agent and herdr-projects section, and `skills/atlas-orchestrate/references/remote-access.md`. `atlas_mux` runs teams on tmux with claude-bg as the fallback (`ATLAS_COLONY_TRANSPORT=herdr` falls back the same way), so rig-backed mux seats are gone; rig stays reachable from the dashboard through `atlas_seats`. Session boot no longer starts herdr; the `ATLAS_COLONY`, `ATLAS_HERDR_AUTOSTART` and `ATLAS_REMOTE_PORT` knobs are gone. The mod `steer` intent is gone (it only called herdr). Kept: the Colony view (board, channels, team rows; Send records on the board and the worker hook delivers it), the Settings > Integrations tab (ecosystem and connectors), and the squad logic, moved to `mod/data/squad.ts`. A bug the removal exposed is fixed: Colony Send required a `steerable` flag the server no longer sends. Docs updated: `atlas-colony.md` and `atlas-integrations.md` now state the removal, and eight other pages, the ROADMAP and both READMEs follow the code.
- Fixed, skills and output style (audit batch 8): docs and CHANGELOG updates for a shipped change are part of the named work (A-020); diagnose and try another route before `blocked` (A-021); one TodoWrite rule, loaded with `ToolSearch("select:TodoWrite")`, with the header count and LEDGER line as the fallback (A-022); `atlas-debug` names `atlas:test-engineer` instead of a missing `debugger` agent (A-023); the style points to the operating contract instead of restating it (A-024); the orchestrate skill uses the 8 header phases (A-025); crew leases and shared isolation are the default and worktrees are for same-file collisions, said the same way in every reference (A-026); the missing-REPORT text matches the tripwire, which injects it (A-027); `atlas-audit` works without the Workflow tool, act mode starts only after the user asks for fixes, editing skills list Edit, Write and ToolSearch, and worker-run skills put questions in NEXT (A-081); the tier table and the "five conditions" count match the agent frontmatter (A-082); `contracts/mandates.json` says the omp recall gate is advisory. The style keeps the bare lean-ctx tool names the omp translation test needs (6978 of 7000 chars).
- Fixed, mod (audit batch 9): a lingering done row now forces one repaint when its 15 s linger ends (`hudLingerEnd` in `hud.ts`, one timer in `host/hooks.ts`), so finished subagents and todos leave the box without waiting for the next event; the render-clock and first-seen parts of A-029 and the health chip (A-028) were already fixed in batch 1. `surfaces()` is memoized per input and view, and the empty band model is shared per row count (A-085). `routeBody` and its row builders are deleted from `panel-rows-route.ts` (495 to 86 lines, A-030); dead symbols in `hud-surface.ts` are gone and `sectionsOf` is memoized in `status-frame.ts`; the rich path stays because `ATLAS_BAND_RICH=1` reaches it (A-084, partial). `fnOf` has one copy and the band's running rule follows `hud.ts` `isAlive`, so a queued dispatch alone no longer makes the band "running" (A-086, partial: the other helpers differ in behavior). Mod caches (`offloadCache`, team texts, pane folds) are capped at 64; history.json is merged with the copy on disk before a flush, so two sessions no longer erase each other's runs; the headers no longer claim temp-then-rename, which `$.fs` cannot do (A-088). The note-reader cache is keyed by channel and file, a throwing tool still ends its in-flight row, `pairClaims` takes the latest verdicts with one RegExp each, and worker logs are read by byte cursor instead of whole (A-089). `ROUTING_MATRIX` is deleted, and a fork spawn or a spawn result with no agentId drops its provisional row instead of leaving a phantom finished worker (A-090). A-087 was already done (session start resets the refusal, ended-worker and first-done state).
- Removed, typesafe turn scoring (audit batch 10, A-049, user decision): prompts and replies were sent to api.typesafe.ai after a regex redaction that could miss names, addresses and unlabeled account numbers, which a firm under Reg S-P and GLBA cannot accept. Deleted `turn_scoring.py`, `typesafe_client.py`, the SessionEnd scorer spawn, the doctor's `typesafe-scoring` check and `turn_quality` miner, the `ATLAS_TYPESAFE_SCORING`, `_MODEL`, `_MAX_CALLS`, `_URL` knobs and `TYPESAFE_API_KEY` passthrough, and the "Turn scoring" settings group. The loopback `systemone` decision protocol stays. `docs/architecture/atlas-turn-scoring.md` now states the removal.
- Removed, skill curator (A-053, user decision): `atlas_curator.py` and its boot call are gone; it archived `atlas-auto` skills, which the global rules ban and nothing in atlas creates.
- Fixed, doctor, self-fix, memory and security (audit batch 10): `--hook` returns before the checks whose output it drops, so the 3 s cmux call and the transcript glob no longer run in the hook (A-008); marketplace repair compares and writes the `repo` field, `pre_write` backs up every path it writes or skips the write, and git set-url, fetch and reset stop on a non-zero exit (A-044); `record_maintenance` takes a file lock and records corrupt JSON as a fault, `record_hook_verdict` closes its connection and narrows its except (A-045); omp bridge pass rows carry severity `info` and the gate-spike rule is one rule, over 1.5x the 14-day daily mean with at least 5 rows (A-046); `remeasure` runs each miner once per run (A-047; the memory_capture regex stays). On macOS, self-fix verify runs under `/usr/bin/sandbox-exec` with no network and no read access to `~/.ssh`, `~/.aws`, `~/.atlas` and `~/.claude`, and without sandbox-exec the fix stays in review (A-009, user decision); a diff that touches a test file or the verify target is flagged, so a worker cannot pass by weakening its own test (A-050). `atlas_memory.add` refuses to write when MEMORY.md exists but cannot be read, instead of replacing it with one entry (A-051). The security cache keeps the last good result through a gh outage (A-052). The dashboard log rotates at a size cap while running and the insights queries are capped at 20000 rows (A-096; the statusline's first `main()` is not dead and stays). Skill bodies of atlas-audit and atlas-orchestrate moved detail to `references/phase1-baseline.md` and `references/solo-mode.md` to stay under 14000 bytes. Under sandbox-exec a missing verify runner exits 71 instead of raising, so `_run_sandboxed` now checks the runner first and reports `verify could not start: runner not found`. The session-boot token test sets `ATLAS_CLAUDE_SETTINGS=off` and `ATLAS_ANALYTICS=off`, because `test_fallow_gate.py` leaks `CLAUDE_CONFIG_DIR` at import and the extra boot lines pushed the dashboard section past the 3500-char budget in a full run (the leak itself is not fixed yet).
- Fixed, tests after batches 1-4: `atlas_irc.run_shell` no longer subscripts `subprocess.Popen[bytes]` (it raised when a test patched Popen with a function); the scorecard fallow probe expects the new fail-open floor; `telemetry/allowed-keys.json` gains the new fault keys and `armed` (only additions); tests that pinned `atlas:`-prefixed DB rows, lead-inbox note kinds, the old concession rule and the old (j) rule follow the new behavior. Known failures not caused by this branch (they fail on origin/main 4f82df8e too): three `test_atlas_done_claim_positives.py` tests and `test_connectors_wiring.py::test_every_user_config_key_defaults_to_empty_string`. `bun test mod/view/panel` fails `sidebar golden` only with another session's uncommitted status-tab redesign in the tree; a clean origin/main copy passes it.
- Fixed, order-dependent test failures: `test_atlas_doctor.py` had swapped its `tearDownModule` for `addModuleCleanup`, which pytest 9.2 never ran, so a patched `HOME` leaked into `test_completion_gate.py`.
- Tests: on branch `audit-fixes-2026-12-07` after merging origin/main (17.49.0), `.venv/bin/python -m pytest -q -p no:cacheprovider` over test_atlas_db, test_atlas_db_retention, test_session_ingest(_more), test_turn_scoring, test_ingest_session, test_atlas_mux, test_worker_inbox, test_dispatch_tripwire, test_atlas_contract, test_completion_gate: `2025 passed, 3 skipped`; `bun test mod/view/hud mod/view/band mod/host`: `0 fail, Ran 1778 tests`.

## atlas 17.43.2 -- the Stop gate stops re-blocking every turn; the tripwire stops denying test and team commands
- Fixed, completion gate loop cap: once a letter set has run the full cap (3 identical blocks, then allowed) in a session, a later Stop whose open letters are all among those is allowed at once instead of blocking 3 more times. Before, a turn that dispatched any work reset the count, so pre-existing debt (open ROADMAP items, old todos, stale `worker/*` branches) cost 3 extra model round-trips on every turn: session 440e15dc paid `hiq` x3 on 8 turns, 729d1015 paid `bg` x3 on 4. A new letter still blocks. (`hooks/completion_gate_core.py` `_conceded`, `_block_loop_state(concede=)`; test `hooks/test_gate_friction_2026_11_25.py`.)
- Fixed, dispatch tripwire inline-op deny: a shell call that runs an atlas team/bookkeeping script (`atlas_mux`, `atlas_crew`, `atlas_todo`, `atlas_finding`, `atlas_resolve`, `atlas_irc`, `atlas_git`, `atlas_wt`) or a test/lint/type-check runner is never counted, whatever its shell shape (variables like `M=.../atlas_mux.py; python3 $M`, `$(...)`, loops, `> /tmp/...`, `atlas_mux.py kill`), as long as it writes no project file (`sed -i`, `mv`/`cp`/`rm`, `tee` or `>` outside `/tmp` and `.atlas/` stay counted). The exact-shape parsers missed 50 of the 53 inline-op denials in the window, so the gate denied the commands the Stop gate demands. (`hooks/dispatch_tripwire_core.py` `_runs_atlas_or_tests`.)

## atlas 17.49.0 -- the run quality loop: measure every prompt, ratchet the tests, feed the result forward
- Added, `scripts/atlas_quality.py`: each prompt is scored 0-100 at Stop from the transcript and a git working-tree snapshot (tests run, red runs, final result, untested code, gate blocks, wall time); rows in `.atlas/memory/quality.json`; `report`, `rebaseline`, `json` commands; `ATLAS_QUALITY=off`.
- Added, contract rule `t` (test ratchet): the Stop gate blocks a run that ends with fewer passing tests than the accepted baseline for the same test command; the baseline only rises on an accepted green run.
- Added, the next prompt gets at most 600 characters of measured facts (recent failing tests with their error line, untested code and the test command, the baseline); 0 bytes on a clean history.
- Added, terminal line `atlas quality: this run N/100 (+d vs last run, best B)` on an accepted Stop, and `quality N (+d)` in the status line.
- Fixed, before release: code changed through Bash (`printf >>`, `sed -i`) was not counted; found in a live run, fixed with the git snapshot. A command echoed in a (t) reason is clipped to 80 characters.
- Measured live (3 prompts, 3 runs per arm, same fixture): prompt 3 scored 100 in 3 of 3 runs with the loop and 60 in 3 of 3 runs with memory reset; the loop runs ran the tests, the reset runs did not. Cost about $0.004 more per prompt.
- Docs: `docs/architecture/quality-loop.md`. Audit: `docs/audits/2026-12-03_atlas-17.49.0-quality-loop.md`.

## atlas 17.48.0 -- a check for the global Claude settings and fallbacks for denied tools
- Added, `scripts/atlas_claude_settings.py` and `contracts/claude-global-settings.json`: `check` (exit 0, 1 or 2) and `ensure` (merge, timestamped backup, atomic write, refuses invalid JSON, idempotent, `--dry-run`) for the `permissions.deny` entries and `disable*` flags in the user's global Claude Code settings. Edit the data file to change what Atlas enforces.
- Added, SessionStart reports drift (report only; `ATLAS_CLAUDE_SETTINGS=off` silences it) and adds an "Atlas fallbacks" line when those tools are denied. `atlas_doctor.py --fix` applies the merge; the doctor has a `claude-settings` warn row.
- Changed, fallbacks for denied tools in skills, output style, references and agents: `DECISION NEEDED:` for AskUserQuestion, in-turn iteration or a `/loop` line for ScheduleWakeup and Cron, a tmux team for disableWorkflows, a board note plus the final report for SendMessage.
- Note: DesignSync has no entry in the Claude Code docs; `disableArtifact` is documented as deprecated in favour of `enableArtifact`.
- Fixed, before release: `ensure` no longer crashes on null `permissions` or `deny`, no longer overwrites a concurrent write (bytes re-compared before the replace), removes a backup when nothing was written, refuses a read-only file and NaN. The omp agent generator rewrites the new SendMessage fallback; `laws-and-gates.md` gets a `## Contents` list.
- Audit: `docs/audits/2026-12-02_atlas-17.48.0-claude-settings.md`.

## atlas 17.47.0 -- the operating contract becomes a guardrail loop that learns from its own blocks
- Added, `contracts/operating-contract.json` `rules`: the Stop gate's rules in one table (name, label, fix, lesson, door). The gate and the gates tab read it; a contract test pins one entry per letter the gate can emit.
- Fixed, Stop gate (m): an allowed Stop records the accepted working tree, so code the gate accepted on one prompt is not blocked again on the next. A new inline edit still blocks.
- Added, contract lessons (`scripts/atlas_lessons.py`, `hooks/prompt_optimizer_core.py`): blocked rules are reminded at the next prompt (at most 3, 520 chars, 0 bytes when none blocked), scored win or repeat, and graduate after 5 wins. `atlas_lessons.py contract`; off with `ATLAS_CONTRACT_LEARN=off`.
- Added, `scripts/replay_friction.py` scenarios F6 and control C5, and ops run, end_run, snapshot, proof. F6 3 blocks to 0; C5 still 3.
- Measured live: false (m) block on prompt 3 in 2 of 2 base runs, 0 of 4 new runs. Based on the ledger and checkpoint ideas in Frank Coyle's ontology-guardrails talk; the YouTube transcript could not be read here, so the published transcript of the earlier recording was used.
- Audit: `docs/audits/2026-12-01_atlas-17.47.0-contract-guardrail-loop.md`.

## atlas 17.46.0 -- gates block only on this run's work; read-only commands stop counting; empty mods say idle
- Fixed, Stop gate (`hooks/completion_gate_core.py`): (h) ROADMAP and (q) worker-branch checks look only at this run's items and branches; a reply that ends in a question to the user or a `DECISION NEEDED:` line yields h, i, j and q; a block chain no longer restarts its count when only dispatches happened between Stops. Traced to cc65b58e (17.7.0), 05eebc24 (16.0.0), 67b1a5b9 (marketplace 3.7.0) and f9e3f945 (17.28.0).
- Added, `scripts/atlas_roadmap.py reconcile`: moves done ROADMAP items to the CHANGELOG; the (h) message and docs-curator step 0 name it.
- Fixed, dispatch tripwire: read-only shell (jq, diff, wc, sort, read-only gh, `gh api` GET, `make -n`, redirects to /dev/null, /tmp or `.atlas/.run`) no longer counts toward the inline-op limit. Prompt optimizer: read-only classes get the in-process parallel nudge again (team routing came in 047f9a1, 17.35.0).
- Fixed, `session_ingest.py`, `turn_scoring.py`, `atlas_todo.py`: machine turns are not counted as prompts, wider correction detection, the scorer keeps head and tail of a long reply, the closing tally comes from DB dispatches; the scorer's two format criteria are one.
- Fixed, `atlas_doctor.py` improvement ledger: fixed non-overlapping baseline and re-measure windows, `not-measured` verdict, `--ledger`.
- Fixed, `hooks/test_atlas_contract.py` from an installed copy: 9 failures to 0 (repo-level tests skip outside the source tree; a guard test catches a broken source tree).
- Changed, mods: empty panels say `idle` plus live info (`PLAN  idle · 4 gates armed`, `TEAM  idle`, `◌ idle · up 12m ▸ details`) instead of `no tasks yet` / `none running yet` / `no runs yet` / `no agents yet`.
- Fixed, tests: `mod/design/paint-cost.test.ts` bound raised from 100 ms to 500 ms; it failed at 110 and 112 ms while the gate ran suites in parallel, and 500 ms is still 12x under the uncached ~6000 ms.
- Added, `scripts/replay_friction.py` and its test: a rerunnable before/after replay of scripted sessions through the real hooks. f0b5cab vs 17.46.0, two runs identical: Stop blocks 27 to 12, tripwire denials 9 to 6, injected hook tokens 6146 to 3891, hook wall time 9283 ms to 6730 ms; all four control scenarios still block.
- Audit: `docs/audits/2026-12-01_atlas-17.46.0-friction-regressions.md`.

## atlas 17.45.0, armada 2.6.0 -- prompts follow the current Claude prompting guides; repo clutter removed
- Changed, atlas and armada prompts: every skill, agent and shared reference was checked against the Claude prompting guides (Fable 5.2, Opus 5/5.5, Sonnet 5.5, Haiku 5.5, Agent Skills). Hard rules give their reason, other rules state the condition or the ask, ALL-CAPS emphasis is gone, and every description says when to use it. Agents stop when the asked work passes a check that exercises it.
- Added, `scripts/check_prompt_lessons.py` and `scripts/test_check_prompt_lessons.py`: a lint for the mechanical rules (description what/when, length and tags, skill name, ALL-CAPS emphasis, reasoning-in-reply asks, think-less lines, standing verify orders, "if in doubt" over-prompting). `scripts/gate.sh` runs it on commit (when plugin markdown is staged), push and full. Findings on `HEAD` 53, now 0 over 256 files.
- Changed, `plugins/_templates`: the skill template and the skill-generation prompt start with a valid name, a what-and-when description and the reason-with-rule guidance.
- Changed, root `AGENTS.md` and `CLAUDE.md`: the install/cache rule headings are in normal case.
- Removed, 16 images under `img/` that nothing references (2.4 MB; listed with reasons in the audit).
- Fixed, `.gitignore`: the carve-out for `read-only-catalog-queries.sql` named the old `atlas-db-audit` path; it now names `atlas-audit`, where the tracked file lives.
- Audit: `docs/audits/2026-11-30_atlas-armada-prompting-lessons.md` (trends, lesson-to-file matrix, before/after numbers, removals).

## atlas 17.44.1 -- the Stop gate stops re-blocking every turn; the tripwire stops denying test and team commands
- Fixed, completion gate loop cap: once a letter set has run the full cap (3 identical blocks, then allowed) in a session, a later Stop whose open letters are all among those is allowed at once instead of blocking 3 more times. Before, a turn that dispatched any work reset the count, so pre-existing debt (open ROADMAP items, old todos, stale `worker/*` branches) cost 3 extra model round-trips on every turn: session 440e15dc paid `hiq` x3 on 8 turns, 729d1015 paid `bg` x3 on 4. A new letter still blocks. (`hooks/completion_gate_core.py` `_conceded`, `_block_loop_state(concede=)`; test `hooks/test_gate_friction_2026_11_25.py`.)
- Fixed, dispatch tripwire inline-op deny: a shell call that runs an atlas team/bookkeeping script (`atlas_mux`, `atlas_crew`, `atlas_todo`, `atlas_finding`, `atlas_resolve`, `atlas_irc`, `atlas_git`, `atlas_wt`) or a test/lint/type-check runner is never counted, whatever its shell shape (variables like `M=.../atlas_mux.py; python3 $M`, `$(...)`, loops, `> /tmp/...`, `atlas_mux.py kill`), as long as it writes no project file (`sed -i`, `mv`/`cp`/`rm`, `tee` or `>` outside `/tmp` and `.atlas/` stay counted). The exact-shape parsers missed 50 of the 53 inline-op denials in the window, so the gate denied the commands the Stop gate demands. (`hooks/dispatch_tripwire_core.py` `_runs_atlas_or_tests`.)

## atlas 17.44.0 -- crews learn from their own verified check failures

- Added, atlas crew lesson loop (`scripts/atlas_lessons.py`): failures a check printed become lessons, the next run's matching workers see them, and the checks score each one. Runs with lessons used 74% fewer worker tokens on the benchmark fixture (n=8 against n=6, no overlap, 8 of 8 green against 2 of 6). Off with `ATLAS_CREW_LEARN=off`. Audit: `docs/audits/2026-11-25_atlas-17.44.0-crew-lesson-loop.md`.
- Changed, atlas crew: a failing check shard keeps 24,000 chars of output (was 6,000).
- Fixed, atlas `reap`: worktree merge-back works on git before 2.45 (the lead snapshot is a commit, not a bare tree), so a clean merge is no longer reported as a conflict (`scripts/atlas_mux.py`).

## atlas 17.43.1 -- the band and side panel are back to 17.42.0
- Reverted, atlas mod: the 17.43.0 band and side-panel redesign is rolled back to the 17.42.0 mod (TODO rows, subagent and worker lanes, gates tab, phase and gate headers). The bored tab goes with it. The Stop-gate fixes from 17.43.0 stay (`hooks/completion_gate_core.py`, `scripts/atlas_mux.py`).

## atlas 17.43.0 -- side panel rework with the bored tab; Stop gate credits normal test runs
- Fixed, completion gate (m) in a session with no orchestration: the block said the gate re-runs your last test command, but that path never re-ran it, so a green run still blocked until the loop cap. It now re-runs the command; a green exit writes the proof and clears (m), a red one keeps the block (`hooks/completion_gate_core.py` `_rerun_clears_m`).

- Fixed, completion gate (b)/(g) self-stamp check: a passing test run now matches the finding that names it even when it ran inside a multi-line script, in a subshell `( ... )`, or with output shaping (`2>&1`, `> file`, `| tail`/`head`/`grep`/`wc`/`cat`/`tee`/`sed -n`); a `python3 .../test_*.py` run counts as a test command; each `ctx_batch_execute` command is its own segment. A result whose output carries bun's `N fail` summary (N > 0) earns nothing, so a failing run piped through `tail` is not credited. Before, ordinary passing runs never matched, so Stop refused with (b)/(g) until the 3-of-3 escape (`hooks/completion_gate_core.py` `_canon_segments`, `_passing_shell_commands`; tests in `test_completion_gate.py` `FindingsSelfStampTest`). Known limit: a pipe into grep/wc/head or a `> file` redirect can still hide a failure the output never shows.
- Changed, atlas mod band: at most 3 rows (status row, health strip, key chips); TODO rows, subagent and worker lanes, ticker, board rows and the expanded health card are gone from it (`mod/view/band/slot.ts`, `mission-layout.ts`, `band.tsx`).
- Changed, atlas mod side panel: tabs are `status`, `health`, `channel`, `bored`; the gates tab is removed, its content follows the health rows and the denial badge moved to health. Status folds finished rows into one `N done` line and keeps failed ones. Channel is a chat-room layout (speaker colour, `HH:MM:SS`, `alpha -> beta`, user messages right-aligned, compose row last) (`mod/view/panel/`, `panel-tabs.ts`).
- Added, atlas mod `bored` tab: runs `ssh -tt -o StrictHostKeyChecking=no watch.ascii.theater` via `$.process.spawn` while open, renders it with a small VT buffer, redraws at most every 100 ms, stops on tab leave, `ui.close` or `session.end` (`mod/view/panel/bored-vt.ts`, `bored-render.ts`, `mod/host/bored.ts`). `StrictHostKeyChecking=no` skips host-key verification (user-requested; display-only, no credentials sent).
- Fixed, atlas mod timers: a worker first seen already finished kept counting because `endedAt` fell back to `now`; finished timers now freeze (`mod/data/live.ts`).
- Changed, host load rules: a function that receives `$` across modules must be a function declaration, and an atom a hook reads must be declared in that hook's own file (`mod/host/bored.ts`, `hooks.ts`, `handlers.ts`); only `atlas_mod_gate.py --live` catches this.
- Fixed, `scripts/atlas_mux.py` `cmd_wait` and `team_watched`: `wait` writes its own `<team>.waiter.<pid>` marker, so an older wait ending no longer deletes a live wait's marker; the bare `<team>.waiter` name is still honoured.
- Verified: `bun test mod omp` 4679 pass, 0 fail; tsc 50 errors (122 before); `atlas_mod_gate.py --live --require-live` PASS (4 pass, 0 fail); mux and completion-gate Python suites OK.
- Fixed, completion gate (w): with two or more unwatched tmux teams, the Stop refusal asks for one Monitor per team, with the commands numbered `(1)`, `(2)`. Before, it joined them as `wait --team A ; wait --team B` and called that "the command of a Monitor", so the lead started one Monitor that waited for team A and only then team B. Team B had no live waiter, so the next Stop was refused again for B (seen 2026-11-25 with teams t83767f and te76e8c). Test: `test_completion_gate.py` `test_two_unwatched_teams_get_one_monitor_each_not_a_chain`.

## atlas 17.42.0 -- team launches draw a card; workers get one slice and a time budget; omp drift no longer fails the doctor

- Added, atlas mod: a Bash `atlas_mux.py spawn-team` call draws a team card in the transcript: `◆ team <id> · N workers`, then each worker with a role-coloured mark, name, role and state, and up to 5 of its own todos (else the first line of its task). Only the workers the launch output names are on the card. Before this, only `Agent`/`Task` calls drew a card, so tmux workers never had one (`mod/view/transcript/cards.tsx` `teamCard`, `restyle.tsx` `teamTreeOf`, `team-card.test.tsx`).
- Changed, `atlas_mux.py spawn-team`: two or more editing members (implementer, test-engineer, docs-curator) need their own `## member: <role>-N` section in the task file, or the spawn is refused with exit 2. Cause: team t718d64 ran two implementers on one 2154-character "port in full" brief; one ran about 2.5 hours.
- Added, `atlas_mux.py`: every worker brief carries `Budget: <N> min for this one slice` (`ATLAS_WORKER_BUDGET_MIN`, default 30, 0 turns it off), and `wait` closes a tmux worker past its budget, fails its row with `over budget (<N> min)` and lists it under `over_budget`.
- Added, `scripts/atlas_mod_gate.py --live`: a second host probe draws a reply whose first line is `**ATLAS** | 🔍 research | ...` and fails unless it comes out as the coloured chip. The probe's contract fixture now carries the real `headerFirstLinePattern` from `contracts/operating-contract.json`; the old `'^ATLAS'` fixture made the chip test fail on its own fixture.
- Changed, atlas doctor: an omp/Claude Code version mismatch is a warning with the upgrade command, not a SessionStart failure; new `omp-orphan-cache` check and `--fix` quarantine for stale omp cache dirs (`plugins/atlas/scripts/atlas_doctor.py`).
- Added, atlas omp: a session running older in-memory atlas code than omp's registry says so once and names the restart (`omp/plugin-path.ts`, `omp/hook-bridge.ts`).
- Fixed, atlas omp: routes use bash tool commands instead of `xd://` devices removed in omp 19.1.0; gates and the hook bridge accept both forms. The session boot update notice names omp's commands under omp.
- Added, `scripts/sync_installs.sh`: one post-push step upgrades both the Claude Code and omp installs and verifies their registries (`docs/README.md` Releases).

## atlas 17.41.2 -- the lead can no longer stop while its team runs unwatched

- Fixed, atlas Stop gate (w): the lead cannot stop while its tmux team runs with no live `atlas_mux wait`; `wait` writes a `.waiter` pid marker (`hooks/completion_gate_core.py`, `scripts/atlas_mux.py`). Cause: the 2026-11-24 atlas-taste session idled 97 minutes after its workers finished.
- Changed, atlas guidance: `wait` runs as a Monitor command (a background Bash is killed at 120 s by lean-ctx's hook), `reap` instead of `tmux kill-session`, one-file worker briefs, inventory-and-confirm before porting a third-party project (`skills/atlas-orchestrate/SKILL.md`), full pre-push check before the first commit (`references/git-policy.md` rule 10).

## atlas 17.41.1 -- a stopped team no longer keeps the phase from reaching done

- Fixed, mod: a team whose tmux session was killed without a reap no longer counts as running, so the phase can reach `done` (`mod/data/mux.ts`, test `mod/data/mux.test.ts`).

## atlas 17.41.0 -- each project's own design system (atlas-taste) and project standards

- Added, `atlas-taste` skill (27 skills): builds and enforces each project's own design system (init from existing tokens and brand, asking the user for missing decisions; shared components recorded as `docs/standards/`; static `taste_check.py`; Stop finish gate while armed; browser audit only with `--allow-browser` after asking). Changed, `atlas-frontend`: follows the project's `design-system.md` instead of a fixed shadcn/Tailwind/Radix rule. Design: `docs/architecture/atlas-taste.md`.
- Added, atlas project standards: `docs/standards/*.md` docs with `applies_to:` globs; the new `standards_nudge.py` PreToolUse hook injects a matching standard's Rule section before an edit (once per session per agent, never denies); docs-curator keeps standards current, docs-auditor and the atlas-review standards persona check them, `atlas-setup` scaffolds the folder. Design: `docs/architecture/project-standards.md`. Evidence: `.atlas/evidence/2026-11-24_project-standards.txt`.
- Output style: "Deliver the literal ask" now says to answer a question in the state line in the form asked (a count, a name, yes or no); "Scope is what was named" now says a question gets an answer, not edits. Applied from atlas-doctor findings 27525, 26520, 26519, 26173 (literal_ask_delivered, baseline 27-62% per project) and 26221, 26176 (scope_drift, 31-58%); remeasure after 5 runs. Style stays under its 7000-character budget (6969) by trimming three repeated phrases.

## atlas 17.40.0 -- at rest atlas does nothing; while working it checks only what is in use

Measured (`.atlas/evidence/2026-11-24_battery-rest-measure.txt`, 120 s idle with this repo's 1,284 board files): atlas on 0.88 CPU-seconds, atlas mod off 0.81, and no extra child process. For comparison, 17.38.0 used 56.1 CPU-seconds per minute.

- Changed, mod (`mod/host/rest.ts`): one rest decision. At rest (no host turn, no armed prompt, no live agent, worker, team or crew, nothing animating, nothing moved for 10 s) every repeating timer is cancelled: the board poll, panel and team status, gates, core rebuild and the slow tick. Nothing is spawned, read or written until an engine event (a prompt, hook, turn, render, command or button press) wakes them. Test: `mod/host/rest-idle.test.ts` (10 simulated minutes at rest: 0 timer callbacks, 0 spawns, 0 reads).
- Changed: the gates' 30 s backstop runs only while a turn runs; otherwise gates rerun on todos, findings or Stop-verdict changes and at turn end.
- Changed, statusline: atlas writes no `refreshInterval`; the statusline refreshes on assistant messages. `atlas_doctor.py --fix` removes an atlas-written interval and leaves a hand-written statusLine alone.
- Changed, session boot: the detached clean, reap-stale and prune jobs run at most once per 6 hours per repo, not at every session start.
- Changed: history is written only when its content changes, never for elapsed time alone.
- Changed, `poll.ts`: `atlas_wt.py status` runs only while `.atlas/wt/` holds a worktree record. A finished run keeps the timers on until its `done` clock has flipped to idle (60 s), because that flip is drawn.

## atlas 17.39.0 -- an idle atlas session no longer drains the battery

Measured (`.atlas/evidence/2026-11-24_battery-drain.txt`): an idle Claude Code session with the atlas mod, in a project holding 1,273 board files and 324 MB of `.atlas/.run`, used 56.1 CPU-seconds per minute on 17.38.0 (about one core, roughly 32% battery an hour reported), 0.84 on 17.39.0, and 0.52 with the mod off.

- Fixed, mod poll (`mod/host/poll.ts`, `mod/data/crew.ts`): the 500 ms fingerprint stat-ed every board file and six paths of every crew, live or finished, one at a time (about 1,600 stats per poll, so the loop never slept). It now stats todos, channels, findings, the board folder and only the boards of owners on screen, concurrently; finished crews cost nothing.
- Fixed, idle backoff: after 10 quiet seconds the poll, worktree, team and panel status ticks back off to seconds; any hook event, turn or fingerprint change snaps them back. The team status spawn is skipped when no team exists, the panel status when the panel is closed.
- Fixed, gates: `atlas.db` and its `-wal` (written on every tool call, by every session) no longer trigger a gate rerun; todos, findings and the Stop verdict do.
- Fixed, animation (`mod/host/frame.ts`): the 100 ms frame loop stops at rest and the 250 ms tick stretches to 5 s; both restart on the next prompt or working turn. The idle bar no longer breathes.
- Fixed, core rebuild and team status (`mod/host/core-tick.ts`, `mod/data/core.ts`): board reports, worker offload and team records are parsed only when their file changed, and only this channel's worker logs are read.
- Changed, statusline (`scripts/atlas_statusline.py`): refreshInterval 5 s -> 60 s (it still refreshes after every assistant message) and the fallow line cache 60 s -> 300 s. `atlas_doctor.py --fix` raises an atlas-written refreshInterval below 60 to 60; a statusLine the person wrote is left alone.
- Changed, mod writes (hud-state, history, usage) go straight through the engine's fs API instead of forking `mkdir` and `mv`.
- Added, `scripts/atlas_prune.py`, started detached at session boot (`ATLAS_PRUNE=off` disables): prunes finished crews, old boards of closed channels, reaped team records and dirty snapshots beyond the newest 5. Never touches findings, todos, live crews or live teams.
- Fixed, `atlas_mux.py reap`: the auto-commit of a dirty worker uses `--no-verify` (the repo's pre-commit gate failed inside worktrees, which have no `.venv`) and reports any failure; `scripts/gate.sh` finds the main checkout's `.venv` from a linked worktree.
- Not changed yet: `.atlas/.run` still lives in the repo, so a synced folder (MEGA, iCloud, OneDrive) still syncs atlas runtime writes.

## atlas 17.38.0 -- team worktrees and worker branches are always merged back and deleted

- Fixed, `atlas_mux.py reap`: a worker that exits with uncommitted edits no longer strands its worktree. Reap commits the edits onto the worker's own branch, then merges and deletes as before. Seen live: all 3 worktree workers of one team left their work uncommitted, so their worktrees stayed behind.
- Fixed, `atlas_mux.py spawn-team`: when the lead tree has uncommitted changes, each worktree starts from a snapshot of that tree (built through a temp index; the lead's files and index are untouched), not from a stale HEAD. Reap applies each worker's diff onto the lead tree with `git apply --3way`, then deletes the worktree and branch.
- Added: `atlas_mux.py reap-stale` reaps every team whose tmux session is gone. Session boot starts it detached beside the merged-only `atlas_git.py clean`; the kill switches `ATLAS_GIT_GUARD=off` and `ATLAS_GIT_AUTOCLEAN=off` cover both.
- Unchanged safety: a real conflict keeps the worktree and branch and names the files; nothing that is not on the lead branch is ever deleted; nothing is pushed.
- Tests: `plugins/atlas/scripts/test_atlas_mux_worktree_hygiene.py` (5 tests, each failing when its fix is removed) and `plugins/atlas/hooks/test_session_boot.py`. Lifecycle documented in `atlas-orchestrate/references/subagent-kit.md`, `atlas-worktree/SKILL.md` and `docs/architecture/atlas-channels.md`.

## atlas 17.37.0 -- 26 skills instead of 40; the / menu lists only skills a person starts

- Changed, atlas skills: 40 -> 26. Twenty-one stay in the / menu (audit, brainstorm, debug, doctor, frontend, handoff, orchestrate, plan, prompt, prototype, readme, refactor, review, run-watch, security, setup, ship, status, testing, ux-test, wiki). Five are model-only (`user-invocable: false`): bakeoff, compound, explain, harden, worktree. atlas-setup and atlas-ship are manual (`disable-model-invocation: true`) because they install or commit.
- Merged, as modes or references of the target skill (folders removed, scripts kept): autopilot, crew, loop -> atlas-orchestrate; db-audit, validate -> atlas-audit; optimize -> atlas-debug; proof -> atlas-plan; pulse, tui -> atlas-status; resolve-pr-feedback -> atlas-run-watch; sweep -> atlas-brainstorm; gitignore -> atlas-setup; test-xcode -> atlas-testing; dogfood -> atlas-ux-test.
- Changed: every remaining description was rewritten per Anthropic's skill guidance (third person, what then when, trigger words); menu skills open with a short first sentence so a menu row fits one line.
- Removed, atlas mod: `/atlas-say` (agents post notes with `atlas_todo.py`). `/atlas-todo` and `/atlas-core` stay.
- Basis: per-skill review against https://docs.claude.com/en/docs/claude-code/skills and the Agent Skills best-practices page, plus local usage from `~/.atlas/atlas.db` (24 of 40 skills had no recorded use).

## Unreleased -- the core bar opens and closes the Atlas pane; /atlas-cc removed

- Added, atlas mod: the one-row core bar now ends with pane controls. While the pane is closed it shows `open`. While the pane is open it shows the tab chips and `close`, and below 80 columns only `open` or `close`. On the main screen (classic, `CLAUDE_CODE_NO_FLICKER=0`) the pane opens above the prompt; in fullscreen it docks. This is Claude Code's placement rule (`Pane` placement in the host types). `plugins/atlas/mod/view/band/band.tsx`, `mod/host/handlers.ts`, `mod/host/hooks.ts`; test `mod/view/band/band-pane-controls.test.ts`.
- Removed, atlas mod: the `/atlas-cc` command, its usage counter `mod.command.atlas-cc` (analytics schema, telemetry reference) and its README mention. The bar's `open` chip replaces it.
- Recorded: the blank rows left under the prompt after the `/` menu closes in classic mode come from Claude Code's main-screen renderer, not atlas. In a live 150x45 tmux run with 120 rows of scrollback, both atlas on and `ATLAS_MOD=off` left 17 blank rows. Finding `classic-menu-gap-host`.

## Unreleased -- git hooks run the fast test set in under 30 seconds

Evidence: `.atlas/evidence/2026-11-23_r1746-fast-gate.txt`.

- Changed, local gate: `scripts/gate.sh push` and `scripts/gate.sh commit` run only test files that are not on `scripts/gate-slow.txt`, with independent steps running concurrently. `push` measured 23 s three times in a row on this machine, against 437 s before. It runs 192 of 272 atlas Python test files and 282 of 292 atlas bun test files, plus the version, attribution, root pytest, telemetry, tsc relative-import and live mod gate steps. The herdr web UI step is no longer in a hook.
- Added, local gate: `scripts/gate.sh full` runs everything, slow list included (486 s measured). No hook calls it; run it by hand before a release. Until someone does, the 80 slow Python files, 10 slow bun files and the herdr integration tests are not run by anything. The slow Python files include the regression suites for the completion gate, the dispatch tripwire, git_guard, crew and mux.
- Added: `scripts/gate-slow.txt`, the one list of slow test files (Python at 2 s or more per file, bun at 1 s or more), with re-measure instructions in its header.
- Removed, two tests that checked nothing: `test_version` in `plugins/atlas/scripts/test_fix_settings_options.py` (asserted the manifest version equals a literal that had to be edited on every release; `scripts/check_versions.py` covers version agreement) and `'the pane hands the card the band's clock'` in `plugins/atlas/mod/view/panel/panel-band-agreement.test.ts` (its only assertion was `expect(true).toBe(true)`).
- Changed, docs: `CLAUDE.md` rule 6 and `plugins/atlas/mod/TESTING.md` describe the fast hooks and the on-demand full run.

## Unreleased -- tests move from GitHub Actions to local git hooks

- Changed, CI: `.github/workflows/tests.yml` keeps only the `attribution` job. The nine test jobs (`tests`, `atlas-py-fast`, `atlas-py-slow`, `telemetry-server`, `atlas-bun`, `atlas-herdr`, `atlas-mod-gate`, `full`) are deleted. A commit made with `--no-verify`, from a clone without the hooks enabled, or by a pull request is no longer tested anywhere.
- Added, local gate: `scripts/gate.sh commit` and `scripts/gate.sh push`, run by `.githooks/pre-commit` and `.githooks/pre-push`. Enable once per clone with `git config core.hooksPath .githooks`. `commit` runs the version check and only the suites the staged files can affect. `push` runs everything the deleted jobs ran: version check, attribution for the pushed range, the root pytest paths, `node --test` for the telemetry server, `bun test omp mod`, the tsc relative-import check, `bun test ./colony ./scripts`, the leftover root pytest collection, both atlas Python suites through the parallel runner (`plugins/atlas/scripts/atlas_test.py run`), the herdr web UI build with unit and integration tests, and the live mod gate. A tool missing from PATH fails its step.
- Removed: `plugins/atlas/ci-slow-tests.txt` and `plugins/atlas/scripts/test_ci_tiers.py`. They existed only to split the Python suites into the two CI tiers.
- Changed, docs: `CLAUDE.md` rule 6 and `plugins/atlas/mod/TESTING.md` describe the hooks in place of the CI jobs. `.gitignore` allows `scripts/gate.sh` and `.githooks/`.

## Unreleased -- CI: the full job no longer repeats its sibling jobs

- Changed, CI: on a push the `full` job in `.github/workflows/tests.yml` ran the whole root pytest collection in one serial process (907 s) and `bun test` (80 s), repeating what `tests`, `atlas-py-fast`, `atlas-py-slow` and `atlas-bun` run in parallel on the same push. It was 1002 s of a 16 min 45 s workflow; every other job ended within 6 minutes. `full` now ignores the five paths those jobs own and runs `bun test ./colony ./scripts`. Root pytest collects 296 test files; `full` keeps the 5 no sibling runs (`plugins/atlas/skills`, `plugins/atlas/mod`), 161 tests in 2 s locally, and the Bun step runs 59 files in 15 s locally. The sibling jobs now also run on `workflow_dispatch`, so a dispatch covers the same ground as a push. No plugin version change.

## atlas 17.36.5, marketplace 5.43.5 - 2026-11-23 -- remaining items from the Nov 16-23 reliability audit

Evidence: `.atlas/evidence/2026-11-23_r1742-remaining.txt`.

- Fixed, omp hook bridge: when `git_guard.py` times out or is skipped for budget on PreToolUse and the command invokes git, the bridge denies the call with "atlas git policy: the git policy check timed out, so nothing ran. Retry the command." (`plugins/atlas/omp/hook-bridge.ts` `GIT_TIMEOUT_DENY`, `invokesGit`). Before, the command ran unchecked; 5 of the 19 bridge timeouts on Nov 18 were git_guard on PreToolUse. Every other hook, every PostToolUse timeout, and a git_guard timeout on a command that does not invoke git still fail open.
- Added, maintenance: the DB pass sets `denied=1` on stored `tool_calls` rows whose `error_snippet` matches the 17.36.4 deny markers, in batches of 500 with a commit per batch, and reports the count as `denied_backfilled` (`plugins/atlas/scripts/atlas_maint.py` `_denied_backfill_batched`). It never clears a flag. A read-only count on the live database found 492 of 17,820 candidate rows that the first pass will flag.
- Corrected, 17.36.4 entry below: the "dashboard reaper PermissionError on one Google Drive root" needs no fix. The 112 log lines are 16 stale project roots over 7 reaper ticks, logged between Oct 23 and Nov 13 by a dashboard older than 17.15.0, outside the audit window. The roots are rows in the `projects` table last seen on 2026-07-06, under a leftover `~/Library/CloudStorage/GoogleDrive-...` folder; Google Drive is not in use on the machine. The current `reap_tick` skips any root that is not a project directory and catches the error (`plugins/atlas/scripts/atlas_dashboard.py:3201-3217`).

## atlas 17.36.4, marketplace 5.43.4 - 2026-11-23 -- fixes from the Nov 16-23 reliability audit

Evidence: `.atlas/evidence/2026-11-23_r1740-audit-fixes.txt`.

- Fixed, denial accounting: `is_denied_result` now recognizes `ROUTE -` redirects, atlas git policy blocks, fallow gate blocks, context-mode over-limit Read blocks and Claude Code auto mode blocks, and strips a `[command hook N]:` segment before matching (`plugins/atlas/scripts/atlas_db.py` `DENY_MARKERS`, `_HOOK_ERROR_PREFIX`). Replaying the 1,069 stored error rows from Nov 16-23 classifies 609 as denied, against 321 stored; no row that was denied before is lost. Rows already stored keep `denied=0`; there is no backfill.
- Fixed, selffix: `resolve_target` locates the source checkout through `atlas_paths.project_root` when it runs from an install path, never returns a plugin-cache path, and reports "no source checkout reachable from <cwd>" when there is none, in place of "is not a source file" (`plugins/atlas/scripts/atlas_selffix.py`).
- Fixed, tripwire deny text: when the team gate would deny an in-process working role, the inline deny names the `atlas_mux.py spawn-team` command; it no longer sends the lead to an `atlas:implementer` dispatch that is then denied (`plugins/atlas/hooks/dispatch_tripwire_core.py`).
- Fixed, tripwire exemptions: compound shell forms of exempt work are exempt when every segment is exempt or neutral: `gh run watch` loops, `sleep N; gh run list`, a variable-expanded `atlas_finding.py` path, env-prefixed and `timeout`-wrapped `atlas_test.py`, and heredoc writes under `.atlas/.run/briefs/` (`plugins/atlas/hooks/dispatch_tripwire_core.py`).
- Fixed, maintenance lock: the DB pass reclassifies run kinds in batches of 500 sessions and commits each batch, so it no longer holds the SQLite write lock past the hooks' 5 s busy timeout (`plugins/atlas/scripts/atlas_maint.py` `_backfill_batched`).
- Fixed, omp deny text: the exploration deny names one callable tool. On the tool route it says "call <tool> directly to read|search|list|find"; on the device route it names the one lean-ctx operation and the device (`plugins/atlas/omp/contracts.ts` `explorationDenyReason`).
- Fixed, worker brief: every team member brief tells the worker to read large files in ranges and to use the lean-ctx read and search tools in place of a read-only shell command (`plugins/atlas/scripts/atlas_mux.py` `team_brief`).
- Fixed, stray roots: `mark_finished`, the registry update and the board lock skip without writing or raising when the root is HOME, Downloads, a bare temp root, missing or not writable (`plugins/atlas/scripts/atlas_todo.py` `_state_root_ok`). `atlas_paths.project_root` is unchanged.
- Not changed: the omp hook bridge still fails open on its 10 s timeout, and the dashboard reaper's PermissionError on one Google Drive root was not traced to a line.

## atlas 17.36.3, marketplace 5.43.3 - 2026-11-23 -- mod core tab shows only the current session

- Fixed, mod core tab: claims and worker offload rows are limited to the current session (`plugins/atlas/mod/data/core.ts` `coreModel`). The board and log directories under `.atlas/.run/` keep every earlier session's files, and `coreModel` limited only verdicts (by `since`) and routes (by `channels`), so the tab listed every `STATUS:` report and every worker log in the project. Claims now come only from reports at or after the session start, and worker rows only from members of a team on this session's channels or from its in-process dispatches. Tests: `plugins/atlas/mod/data/core-scope.test.ts`.

## atlas 17.36.2, marketplace 5.43.2 - 2026-11-23 -- Stop gate and tripwire accept work the gate itself asks for

Three hook defects from the 17.36.1 release session, where the Stop gate could not be satisfied by a session that had done everything it asked for.

- Fixed, Stop gate re-run: the allowlist of test commands the gate may re-run now includes `python3 -m unittest` and `python -m unittest` (`plugins/atlas/hooks/gate_rerun.py` `_RUNNERS`). Before, a session whose tests are stdlib unittest was told "Run the project's tests once" on every Stop, although it had run them green.
- Fixed, Stop gate condition (f): the docs-drift cross-check counts a `docs/CHANGELOG.md` change committed since the run started, in addition to uncommitted and staged changes (`plugins/atlas/hooks/completion_gate_core.py` `_docs_moved_in_git`). Before, committing the work before stopping made the CHANGELOG invisible to the gate. Commits count from the first whole second after the run start, because git commit times are whole seconds.
- Fixed, tripwire: once the inline-op limit is reached, an Edit or Write under `docs/` or `.atlas/` is no longer denied (`plugins/atlas/hooks/dispatch_tripwire_core.py` `_is_sanctioned_write_path`). The count already excluded those writes and the deny message said so, but the deny still applied, so the lead could not save the evidence file the Stop gate asked for.

## atlas 17.36.1, marketplace 5.43.1 - 2026-11-23 -- Stop gate re-run and CI contract test fixes

- Fixed, Stop gate: it no longer re-runs text from inside a quoted argument (an evidence string such as `"cd x && bun test ..."`) as the session's test command; the segment split is quote aware (`plugins/atlas/hooks/gate_rerun.py` `_segments`).
- Fixed, CI: the Fable 5.2 guide contract test (`plugins/atlas/hooks/test_fable52_guide.py`) pins the subagent-cost sentence in `AGENTS.md`, where 17.36.0 left it, which fixes the `atlas-py-fast` failure on 707e0f63.

## atlas 17.36.0, marketplace 5.43.0 - 2026-11-23 -- lead integration commands, reap and verifier order, shorter CLAUDE.md

Measured after 17.35.0: an `atlas:explorer` starts at about 33,000 input tokens, against about 75,800 before (four runs; the measuring session also offered fewer MCP tool names).

- Changed, inline-op gate: the lead's integration commands (git add, commit, merge, push, switch, branch, fetch, pull, tag; `atlas_git.py`; read-only `gh run` and `gh release`) do not count as inline work; commands that write file content still do (`plugins/atlas/hooks/dispatch_tripwire_core.py`).
- Changed, team order: a verifier starts after the working members exit; `spawn-team` returns at once and `wait --team` launches the held verifier (`plugins/atlas/scripts/atlas_mux.py`).
- Fixed, reap: no empty merge commit for a branch whose content is already on the base (`plugins/atlas/scripts/atlas_mux.py` `_merge_is_noop`).
- Fixed, doctor: `context-footprint` resolves project paths containing `.`, `_` or a space (`plugins/atlas/scripts/atlas_doctor.py`).
- Changed, repo instructions: `CLAUDE.md` is 6,459 bytes, down from 13,425; the gate internals moved to one lead-only section that points at `plugins/atlas/skills/atlas-orchestrate/references/subagent-kit.md` and `laws-and-gates.md`. The token effect was not measured (a scratch-folder probe did not load the files).
- Tests: the routing corpus has 87 rows (`plugins/atlas/hooks/routing_corpus.jsonl`).
- Not changed after measuring: the Stop-gate loop cap and the armada server instructions (reasons in `plugins/atlas/CHANGELOG.md`).

## atlas 17.35.0, marketplace 5.42.0 - 2026-11-21 -- context footprint cuts and friction fixes

Source: `docs/audits/2026-11-21_atlas-context-footprint-audit.md`. An atlas subagent started at about 72,000 input tokens before reading a file.

- Changed, agent tools: all 11 atlas agents withhold `Artifact` and the 12 armada vendor MCP servers; contract tests pin the list to `plugins/armada/.mcp.json` (`plugins/atlas/agents/*.md`, `plugins/atlas/hooks/test_atlas_contract.py`).
- Changed, explorer: `atlas:explorer` sets `omitClaudeMd: true` (`plugins/atlas/agents/explorer.md`).
- Added, doctor: `context-footprint` warn check reports first-turn tokens for the project's sessions and atlas subagents and names the heaviest MCP servers (`plugins/atlas/scripts/atlas_doctor.py`).
- Fixed, route nudge: it names `atlas_mux.py spawn-team` when the team gate will route, one-seat scopes included (`plugins/atlas/hooks/prompt_optimizer_core.py`, `plugins/atlas/scripts/atlas_hook_guard.py` `team_gate_routes`).
- Fixed, agent names: the channel tab and the TEAM list show the same name (`plugins/atlas/mod/data/live.ts` `squadNameOf`).
- Fixed, test stability: the two concurrency tests in `plugins/atlas/scripts/test_atlas_hook_guard.py` lift the 1 second lock bound in their workers.

## atlas 17.34.1, marketplace 5.41.1 - 2026-11-20 -- fixes found by live README captures

Source: real Claude Code sessions run for the README pictures (kept evidence under `.atlas/evidence/2026-11-20_live-capture-phantom-rows/`; raw transcripts and full-screen frames were not committed because they carry the owner's status line and local paths). Details in `plugins/atlas/CHANGELOG.md` (17.34.1).

- Fixed, duplicate subagent rows: the host row and the registry member merge by agent id (`mod/data/herdr.ts`, `mod/data/live.ts`, `mod/data/channels.ts`, `mod/host/agents.ts`, `mod/contract.ts`).
- Fixed, stuck subagent: a finished in-process subagent is stamped finished and leaves its channel even when its final message fails the report format check (`hooks/worker_report_gate_core.py`).
- Fixed, tmux colour: the mod paints in 256-colour mode inside tmux, so the panel is grey, not navy (`mod/design/atlas-ui.ts`).
- Fixed, refused dispatch: an Agent call the hook refused leaves no `done` row or card (`mod/input/routing.ts`).
- Changed, README pictures: `img/showcase/live-*.png` are live captures of this build; the `mod-*.png` renders and the old dashboard pictures are gone from `README.md` and `plugins/atlas/README.md`.

## atlas 17.34.0, marketplace 5.41.0 - 2026-11-20 -- friction audit fixes (atlas.db)

Source: audit of atlas.db friction data on 2026-11-20. Details and measurements in `plugins/atlas/CHANGELOG.md` (17.34.0).

- Changed, README refresh: the in-terminal mod pictures are new renders of the mod view code (`img/showcase/mod-*.png`) and the mod sections of `README.md` and `plugins/atlas/README.md` describe the four tabs, box columns and glyphs the code draws.
- Fixed, team gate text: `output-styles/atlas-orchestrator.md`, `skills/atlas-orchestrate/SKILL.md`, `references/the-loop.md` state that with tmux on PATH a working role goes through `atlas_mux.py spawn-team` or `atlas_crew.py run` (`dispatch_denied:team`, 41 denials in 14 days).
- Fixed, omp ingest: a live-ingested subagent transcript lands as `is_sidechain=1` rows under its parent session and gets no `session_logs` or `facets` row (`hooks/ingest_session.py`, `scripts/session_ingest.py`).
- Fixed, Stop gate (m): the gate's own test re-run proof clears (m) in a non-orchestrating session; the message no longer cites a "delegation exemption" (`hooks/completion_gate_core.py`, `_gate_proof`).
- Fixed, Stop gate (i): open todos alone no longer block while a `shell` or `monitor` background task runs and the reply is no done claim (`_has_running_background_job`).
- Fixed, friction visibility: denied read-only Bash calls are mirrored as `friction_events` category `bash_read_denied` (`hooks/chronicle_facet.py`).
- Fixed, exploration deny: absolute paths outside the project root are allowed (`hooks/dispatch_tripwire_core.py` `_outside_project_only`, `omp/contracts.ts`, `omp/index.ts`, `contracts/native-tools.json`).
- Fixed, database size: `scripts/atlas_maint.py` auto-VACUUMs at a freelist of 25,000 pages and 10% of the file; `vacuum_error` on a locked database; 820.8 MB to 655.6 MB on a copy.
- Fixed, stale improvements: verdict-less improvements without metric or baseline older than 30 days get verdict `unmeasurable` (`scripts/atlas_db.py`, `scripts/atlas_maint.py`).
- Fixed, session-start noise: doctor notes print as one line with one `--fix` command (`scripts/atlas_doctor.py`, `scripts/doctor_layout.py`).

## atlas 17.33.2, marketplace 5.40.2 - 2026-11-20 -- the mod loads in the host again

- Fixed, release blocker: 17.33.0 and 17.33.1 failed the CI mod gate because the real host could not load the mod
  (`Export named 'AgentRow' not found`): `plugins/atlas/mod/view/hud/hud-surface.ts` value-imported type-only names
  from `hud-model.ts`. Fixed with type imports; `plugins/atlas/mod/tree-guards.test.ts` now guards the pattern.
  Verified: `python3 plugins/atlas/scripts/atlas_mod_gate.py --live --require-live` PASS, `bun test mod omp` 4698 pass.

## atlas 17.33.1, marketplace 5.40.1 - 2026-11-20 -- one approval per protected-branch release

- Fixed, permission prompts: the git guard asked for each commit and each push on `main` once no other branches
  were in use (`on_protected` auto resolves to ask), and remembered no approval. An approved, successful protected
  commit or push now records a grant for that branch for `approval_grant_minutes` (default 30; 0 off), so the push
  and follow-up commits in the window run without a new prompt. Code: `plugins/atlas/hooks/git_guard.py` (PostToolUse
  path), `plugins/atlas/scripts/atlas_git.py` (`approval_grant_minutes`), `plugins/atlas/hooks/event_dispatch.py`.

## atlas 17.33.0, marketplace 5.40.0 - 2026-11-20 -- mod band and side panel redesign, finished-worker clocks stop

- Fixed, crew: `irc check` never installed a worker's staged files when the plan owned a directory or a glob (only
  exact paths matched), so staged Writes stayed in `.atlas/tmp/<run>/<worker>/`. `install_staged` in
  `plugins/atlas/scripts/atlas_irc.py` now matches staged files with the lease rule of `hooks/crew_worker.py` (exact,
  fnmatch, directory prefix).
- Changed, code health: the redesign's unused exports, one import cycle (`hud-frame.ts` and `hud-surface.ts`) and
  four duplicated blocks were removed; `healthRows`, `fitPlain`, `agentRow` and `gatesRows` were split to cyclomatic
  20 or less. `fallow-baselines/health.json` was re-saved: the remaining findings are CRAP scores fallow estimates
  without coverage data (bun coverage is not in a format fallow reads). `fallow audit` verdict: pass.

- Changed, band above the prompt (layout kept: ribbon, TODO box, SUBAGENTS box): box titles without the ATLAS
  breadcrumb, counts and a segmented progress bar on the top rule, one shared column grid with a dim header row,
  right-aligned TIME, `…` plus a 2-cell gutter, empty columns dropped, NOW / RESULT and ACT columns, accent focus row,
  dim done rows, red failed rows. State glyphs are `✓` done, `○` queued, `✗` failed. New: `mod/view/hud/hud-frame.ts`.
- Added, motion (`mod/motion/rows.ts` on the existing motion system): spinner and label sweep on running rows, three
  frame fade-in, green flash and settle on finish, progress cell fill, ribbon sparkline scroll and denial pulse.
- Changed, side panel: tabs are `health`, `status`, `gates`, `channel` (team, core and board left the strip; team
  rows live in status, core figures in health). New tab bodies: `mod/view/panel/health-tab.ts`, `status-tab.ts`,
  `gates-tab.ts`, `channel-chat.ts`, shared helpers `tab-kit.ts`. The channel tab is a chat: grouped sender headers in
  role colours, right-aligned times, centred system lines, right-aligned bubbles for the user, bordered input and
  `@name` recipient chips (sending still goes through `sendNote`).
- Fixed during review: a plan row over a failed worker read green `done`/`closed` on the status tab; a lead closure
  note for a failed item carried a green check; phase `done` lit only `research`; a title-only owner that failed read
  `blocked`; TEAM names were cut at 24 cells.
- Tests: 321 tests that pinned the old shape were removed or rewritten; 111 tested removed features, 210 still-true
  facts were re-expressed (table: `.atlas/evidence/2026-11-20_mod-redesign/removed-tests.md`). Open design question:
  the TODO box has no column for a done row's evidence (gap G2).
- Verified: `bun test mod omp` from `plugins/atlas`: 4697 pass, 31 skip, 0 fail. Rendered surfaces from the test
  fixtures: `.atlas/evidence/2026-11-20_mod-redesign/render-*.png`.

- Fixed, SUBAGENTS TIME: a finished crew worker's clock kept counting from the moment the mod first saw it. Crew rows
  carried no start or end stamp (`plugins/atlas/mod/data/crew.ts` `runStamps` now reads the pid file mtime as the start
  and the exit file mtime as the end; `TeamTool.endedAt` in `plugins/atlas/mod/orchestra-types.ts`; used by
  `addMissingActivity` in `plugins/atlas/mod/data/orchestration.ts`). A done or failed agent with no finish stamp after
  its start now reads `-` instead of a running clock (`elapsedOf`, `plugins/atlas/mod/view/hud/hud.ts`).
- Verified: `bun test mod` from `plugins/atlas`: 4305 pass, 31 skip, 0 fail (4302 pass before; 3 new tests in
  `mod/data/crew.test.ts` and `mod/view/hud/hud.test.ts`). Evidence: `.atlas/evidence/2026-11-20_mod-clock-stop/`.

## atlas 17.32.0 - 2026-11-20 -- session-start latency, knob precedence, retention, statusline

Measured on the user's machine against atlas 17.31.0 (logs, transcripts, `~/.atlas/atlas.db`); before/after numbers
from the same data. Evidence: `.atlas/evidence/2026-11-20_perf-fixes/`.

- Fixed, session start: `atlas_doctor.py --hook` 0.91-0.98 s to 0.32-0.44 s, `session_boot.py` 0.48-0.55 s to
  0.22-0.29 s (warm runs, same project and DB copy).
  - `atlas_finding.backfill_findings` built the record index once instead of a findings re-scan plus two globs per
    id: 0.47 s to 0.015 s on 775 findings / 613 records, same result (11 missing).
  - `atlas_db.init` classifies run kinds only for runs of the last 2 days (`backfill_run_kinds(since=...)`):
    0.216 s to 0.038 s on 619k messages; the full pass moved to daily upkeep and changed 0 rows after it.
- Fixed, knob precedence (`scripts/atlas_env.py`): a stale dashboard value in `~/.atlas/settings.json` no longer
  overrides a newer edit of `~/.claude/settings.json`. On the user's files `ATLAS_DASHBOARD` now resolves to `off`
  (was `on`, which started the dashboard daemon, ~0.9 s, every session).
- Added, retention: `atlas_db.prune_old` (default 90 days, `ATLAS_DB_RETENTION_DAYS`) and `scripts/atlas_maint.py`,
  spawned detached from SessionStart at most once a day (`ATLAS_MAINT=off`). On a copy of the user's DB it removed
  178k raw rows in 1.4 s; with `--vacuum` the file went 820 MB to 651 MB. `.atlas/.run` cleanup (default 14 days,
  `ATLAS_RUN_RETENTION_DAYS`) dry-run on this repo: 438 files, 75.6 MB.
- Fixed, double fallow audit: `hooks/fallow_gate.py` skips when the fallow plugin's own gate is enabled and
  installed (`ATLAS_FALLOW=force` overrides).
- Fixed, statusline: `install` and `atlas_doctor.py --fix` use the stable launcher
  `~/.atlas/bin/atlas_statusline_launch.py`, which resolves the newest installed atlas at run time (38 ms median vs
  39 ms direct). The doctor now warns on a versioned statusLine path.
- Not changed: the read-only-Bash and in-process-dispatch denials (198 and ~25 in 7 days). A 40-command sample was
  all genuine reads or working dispatches, so the gates are doing their job; the cost is the model's first reach
  per session, not a false positive.
- Tests: `test_atlas_finding_backfill.py`, `test_atlas_db_retention.py`, `test_atlas_env_freshness.py`,
  `test_fallow_gate_plugin_defer.py`, `test_atlas_maint.py`, `test_session_boot_maint.py`, plus additions to
  `test_atlas_statusline.py` and `test_atlas_doctor_display.py`. `test_fallow_gate.py` and `test_atlas_env.py` now
  isolate `CLAUDE_CONFIG_DIR`.
- Version 17.31.0 to 17.32.0; marketplace 5.38.0 to 5.39.0. armada and programmer are unchanged. Details:
  `plugins/atlas/CHANGELOG.md`.

## atlas 17.31.0 - 2026-11-18

- Fixed, done-claim detector (`hooks/done_claim.py`): the 10 round 5 defects (CI run grouping and newest-run verdict, push ref and sha backing, count backing, per-clause hedges), plus code findings from two outside critics, each with regression tests. Eval data moved to `evals/done_claim/`.
- Advisory only: `BLOCKING_KINDS` stays empty, so no done-claim kind blocks, in `block` mode too.
- Measured, held-out score (once, after the freeze; `docs/audits/2026-11-18_atlas-round6-fresh-score.json`): 0 false would-blocks on 80 gold negatives, Wilson95 [0, 0.04582]; recall 0 of 1, so no usable recall interval. Rows are generated and labels are model labels.
- Marketplace 5.37.0 to 5.38.0 (`.claude-plugin/marketplace.json`). armada and programmer are unchanged.
- Version 17.30.2 to 17.31.0. Details: `plugins/atlas/CHANGELOG.md`.

- Fixed after the 17.31.0 tag: the root pytest run (CI `full` job) collected the seeded-fault sample projects under `evals/done_claim/fixtures`; `conftest.py` now skips `evals/*`.

## atlas 17.30.2 - 2026-11-18

- Removed: Blumira connector; CodeQL triage hardening in tests, hooks and scripts.
- Fixed: `test_connectors_wiring.py` expects 12 harness connectors after the Blumira removal.
- Version 17.30.1 to 17.30.2. Details: `plugins/atlas/CHANGELOG.md` and the "Release detail" section below.

## armada 2.5.0 - 2026-11-18

- Security: connectwise-manage and threatlocker gateway mode keeps header credentials per request.
- Removed: Blumira connector, its 6 commands, 6 skills and two agents.
- Version 2.4.1 to 2.5.0. Details: `plugins/armada/CHANGELOG.md` and the "Release detail" section below.

## atlas 17.30.1 - 2026-11-18

- Fixed, crew: `scripts/atlas_crew.py` `resolve_context` and `_weight` treat an over-long single-line `context` entry as literal text instead of raising `OSError: File name too long`; `_guard_codes` runs identical worker checks once and caps concurrent shell commands at `GUARD_MAX_SINGLES`.
- Fixed, router: `hooks/prompt_optimizer_core.py` `crew_command` prints a crew command only when the spec has a section heading for at least 2 of the planned files and at least half of them.
- Version 17.30.0 to 17.30.1. Details: `plugins/atlas/CHANGELOG.md`.

## atlas 17.30.0 - 2026-11-18

Atlas prompt text follows Anthropic's guide "Prompting Claude Fable 5.2". Wording changed; gate behavior and thresholds did not.

- Operating contract, agent-common, all agents, the lead output style, `AGENTS.md`, `CLAUDE.md`, skills, hook messages and crew, team and todo prompts: finish the whole task, work through ordinary obstacles, give the reason with each absolute rule, open with a line, update, recap, and name what a subagent costs.
- Memory capture adds a ` [noted YYYY-MM-DD]` date to corrections and assumptions; the recall dedupe key ignores it.
- New page `docs/architecture/atlas-fable-5-2-prompting.md` maps each guide section to what atlas does and lists open follow-ups; contract test `plugins/atlas/hooks/test_fable52_guide.py`.
- Version 17.29.0 to 17.30.0. Details: `plugins/atlas/CHANGELOG.md`.
- Verified on the final tree: `python3 -m pytest -q plugins/atlas/hooks` (3316 passed, 4 skipped), `python3 -m pytest -q plugins/atlas/scripts` (6343 passed, 2 skipped), `bun test omp` in `plugins/atlas` (839 pass, 0 fail).

## atlas 17.29.0 - 2026-11-18

Fixes for the 2026-11-18 audit (`docs/audits/2026-11-18_atlas-contract-header-mod-audit.md`, section 7 has one row per finding). Full notes: `plugins/atlas/CHANGELOG.md`.

- Security (X1-X7): git and commit evasion forms are seen through (`hooks/bash_advisor.py`, `hooks/git_guard.py`); the dashboard `GET /` is gated and its token lives in an owner-only file (`scripts/atlas_dashboard.py`); herdr bare loopback needs a local token (`colony/herdr-web-ui/server/access.ts`); injected resume, crew, inbox and recalled text is fenced; the prompt optimizer refuses a non-loopback Ollama URL unless `ATLAS_DECISION_ALLOW_REMOTE=1`; `hooks/validate-readonly-query.sh` blocks more state-changing statements; note files are 0600.
- Fixed, gates (G1-G6): parallel `atlas:explorer` and `atlas:db-prober` follow the model pinned in their agent file; a denied dispatch no longer frees a worker slot; the `TOOLS:` rule applies only when lean-ctx is loadable; a project that never had CHANGELOG, ROADMAP or README gets an advisory for (c), (d), (e) and an empty file still blocks; the inline-op count skips board and brief reads, `docs/` and `.atlas/` edits and bookkeeping (G5 reviewed, not a bug; G7 is a docs fix).
- Fixed, worker path (T1-T4): `atlas_todo.py report` hand-back with a required `STATUS:` line; long reports keep their start and name the saved full copy; `atlas_mux.py wait` prints progress and returns when all have reported; no epoch `duration_s`.
- Fixed, silent failures (S1, S2, S4): unreadable todo board and failed friction write are announced; two suppressed probes now record faults; new counters `dispatch.deny.<code>`.
- Fixed, header (H1-H5): one phase table in `contracts/operating-contract.json` with a tone per phase; template `**ATLAS** | <glyph> <phase> | <state>` (plain `ATLAS |` passes); one first-line rule for gate and mod; session start says when the mod is not confirmed active and when the contract is unreadable; `atlas_doctor.py` has a `mod-surface` line.
- Fixed, mod (M1, M2, M4-M7): one state-glyph table, one theme read, no band/status import cycle, tokens for hex colours, one worker tally. M6: the data-state words (`no data yet`, `read failed`, stale age) are shared in `mod/data/datastate.ts`; the status and tabs frames draw a failed read and a stale age, and production code feeds them (`noteGatesRead` in `mod/host/poll.ts` `runGates`, `noteRoutesRead` in `mod/host/core-tick.ts` `buildCore`, both in `mod/data/readinfo.ts`). M8 was reviewed and kept by design.
- Changed, mod reorganization (M3, audit 4.3; plan `docs/plans/2026-11-18_atlas-mod-reorg-plan.md`): sources and tests moved into `mod/host/`, `data/`, `design/`, `view/{band,hud,panel,board,transcript}/`, `motion/` and `input/` in stages S0-S11 (`f6779b9`..`d48dcb9`), mod test count 4,312 at every stage, 18 round-named test files merged into subject files and the rest renamed for their subject. `mod/register.ts` stays the host entry and its body is split into seven modules under `mod/host/` (`hooks`, `atoms`, `handlers`, `frame`, `poll`, `agents`, `core-tick`). `mod/view/panel/panel-layout.ts` is a facade over seven layered panel modules (`panel-shared`, `panel-tabs`, `panel-cards`, `panel-rows-route`, `panel-rows-team`, `panel-rows-gates`, `panel-body`). `docs/architecture/atlas-mod.md` has the new file map.
- Changed (breaking): the dashboard launch URL (`atlas_dashboard.py launch`) replaces the bare URL and its token is in `dashboard-<port>.token`; herdr bare loopback needs the local token unless `HERDR_WEB_TRUST_LOCAL=1`.
- Performance (P1-P3): event dispatch exits early for tools no hook handles, lazy `completion_gate_core` import, `fallow_gate` timeout 300 s to 90 s.
- Tests: new regression and characterization tests across hooks, scripts and mod; `scripts/test_skill_smoke.py` added.
- Docs: dashboard access, herdr auth, header, Stop letters, dispatch gates, worker hand-back, telemetry counters and guard lists brought in line with the code (CLAUDE.md, README.md, `plugins/atlas/README.md`, `docs/reference/atlas-reference.md`, `docs/architecture/atlas-{workboard,colony,channels,harness-parity}.md`, `plugins/atlas/skills/atlas-orchestrate/references/*`).
- CI (P4): fast and slow atlas Python test tiers (`.github/workflows/tests.yml`, `plugins/atlas/ci-slow-tests.txt`, `scripts/test_ci_tiers.py`); pull requests run all atlas hooks, scripts, mod, omp and herdr tests.
- Not done: a full CI typecheck. The workflow's `tsc` step only fails on an unresolved relative import; the host types are not in a checkout.

## Audit - 2026-11-18

- Read-only audit of the operating-contract gates, the status header, the mods and feature test coverage at atlas 17.28.1: `docs/audits/2026-11-18_atlas-contract-header-mod-audit.md`. No product code changed. Verifier verdicts for the 12 key claims are in `.atlas/findings/2026-11-18_audit-c*.md`.

## atlas 17.28.1 - 2026-11-17

Version bump for the audit fixes; the "17.28.0 (unreleased additions)" entries below ship in this version. Second fix wave (crew `crew-205854560b`), regression tests in `hooks/test_audit2_*.py` and `scripts/test_audit2_*.py`:

- Completion gate: `_git_fallback_paths` in `hooks/completion_gate_core.py` drops files that were already dirty at SessionStart and are unchanged since (dirty snapshot), so a read-only session is no longer told it shipped code.
- Dispatch tripwire: `READ_ONLY_ROLES` has one definition; the `atlas:` agent prefix is normalized (case, whitespace) before the gates read it; the board title accepts a bold `**GOAL:**`; shell calls that only run `atlas_crew.py wait|status`, `atlas_mux.py wait|reap|status` or `atlas_irc.py` count as bookkeeping, not inline ops.
- `ATLAS_MANDATES` is read case-insensitively and trimmed in `bash_advisor.py`, `recall_gate.py` and `session_boot_core.py`.
- Crew: `irc claim` takes the lease of a worker that has exited (`owner_exited` in `scripts/atlas_irc.py`), and the lease deny in `hooks/crew_worker.py` names that command; plan load breaks automatic `needs` cycles and the worker prompt no longer tells a worker with no needs to wait on peers; `atlas_crew.py plan --plan <file>` prints the validated plan.
- Scripts: the dashboard stop path reports `os.kill` failures; six `raise` sites chain their cause; `atlas_mux.py wait` reports the team's real elapsed time; `atlas_control.py` has a row for `ATLAS_GIT_AUTOCLEAN`.
- Tests: `bun test omp mod` no longer depends on the caller's `NO_COLOR` or `FORCE_COLOR` (`mod/test-preload.ts`, first in `bunfig.toml` preload); `test_second_drain_reads_only_new_bytes` no longer re-resolves the channel 2000 times.
- TypeScript: `package.json` has `typecheck` and `test` scripts; `as any` on parsed JSON replaced with guards in `mod/data/core.ts`, `omp/team-tool.ts` and `mod/pane/sidebar.golden-cases.ts`; unused exports dropped in eight herdr server files and `mod/band-frame.ts`.
- Docs: agent and component counts in `docs/AGENTS.md` match the tree; six undocumented `ATLAS_*` variables added to `docs/reference/atlas-reference.md`; `atlas-wiki` has a graphify-not-installed branch; two stale cites fixed.
- Verified 2026-11-17: `atlas_test.py run --jobs 8` hooks PASS 80 files, scripts PASS 173 files; `tsc --noEmit` 0 errors; `bun test omp mod` 0 fail with and without `NO_COLOR=1`. The herdr `bun test server` suite fails two tests and stalls at the previous commit too, so it gives no verdict on the export changes beyond `tsc`.
- Not done: the 456 broad `except Exception` handlers, the remaining unused exports fallow reports, a full `.env.example`, and executable bits on shebang scripts (137 files).
- Release: armada 2.4.1 (armada-bundles CI fix, panos bundle rebuilt for fast-xml-parser 5.12.0, falcon_status re-authenticates on an expired OAuth token) and marketplace 5.35.0.

## atlas 17.28.0 (unreleased additions) - 2026-11-17

- Audit fixes (branch `atlas/audit-fixes-1117`, crew `crew-1649305f31`), each with a regression test in `hooks/test_audit_*.py` or `scripts/test_audit_scripts.py`:
  - `hooks/git_guard.py` `_relevant` also tests the command with quotes and backslashes removed, so `g""it push origin main` reaches the protected-branch check.
  - `hooks/bash_advisor.py` scans the whole command for `sh -c` and `eval` wrappers (the 8192-character window is gone) and counts a wrapper only in command position, so a quoted argument that mentions `sh -c "git commit"` is no longer read as a commit.
  - `hooks/dispatch_tripwire_core.py` `_scope_problem` denies a dispatch that carries more than one distinct `SCOPE:` line.
  - `hooks/event_dispatch.py` prints a systemMessage naming the PreToolUse hooks it skipped when the event budget is spent.
  - `hooks/dispatch_tripwire.py`, `session_boot.py` and `prompt_optimizer.py` fail open with a fault row and a visible message when their core cannot be imported.
  - `hooks/completion_gate_core.py` `_nondocs_changed` ignores paths under `.atlas/`. Files that were already dirty at session start are not yet excluded.
  - `scripts/atlas_mux.py` `seat_model` honors the scope-matrix model for every seat on the claude harness; audit/high explorers now run on sonnet as `atlas_resolve.py` reports.
  - `scripts/atlas_crew.py` `_stop_pidfile` returns None when the pid's argv cannot be read.
  - `tsc --noEmit -p plugins/atlas/tsconfig.json` reports 0 errors (was 82). It is a local check only: a CI step for it was added and then removed, because `tsconfig.json` extends the host-generated, gitignored `.claude-plugin/types/` and a CI checkout has no host types (the step failed in `atlas-bun` on PR 69).
  - `colony/herdr-web-ui/server/machine-security.ts` `canSendSecret` accepts `x-forwarded-proto: https` only beside other proxy evidence.
  - Root `CLAUDE.md` cites symbols instead of line numbers; `docs/architecture/atlas-harness-parity.md` cites point at the `_core` files; the README says which tools read-only agents lose.
  - Verified 2026-11-17: `atlas_test.py run --jobs 8` hooks PASS 78 files, scripts PASS 170 files; `bun test omp mod` 5017 pass, 0 fail; herdr `bun test server/machine` 58 pass.

- Audit record, no source change: a read-only audit of `plugins/atlas/` on 2026-11-17 (4-worker team `td2d9a3` plus static checks) reported 36 issues, 15 medium and 21 low; the next entry fixes 14 of the medium ones. Baseline at the time: hooks suite 3277 passed, scripts suite 6328 passed, `bun test omp mod` 0 fail (9 fail under `NO_COLOR=1`), `tsc --noEmit -p plugins/atlas/tsconfig.json` 82 errors. The completion gate asked for this entry (condition f) although `git status` showed no tracked change.

- Crew workers take their role's tier: a worker with no model or effort from env, worker entry or plan now gets `model:` and `effort:` from `agents/<role>.md` (`atlas_crew.py` `worker_model`, `worker_effort`, `role_effort`).
- New `plugins/atlas/scripts/atlas_test.py`: `run` runs each test file of the hooks and scripts suites as its own process from a pool (`--jobs`, `--suite`, `--changed [BASE]`), and `select <path>...` prints the test files a change can affect. Each file runs under pytest from the first interpreter that has it (`ATLAS_TEST_PYTHON`, `.venv/bin/python`, then PATH). Measured 2026-11-17 on 18 cores at `--jobs 8`: both suites (241 files) in 172.9 s wall, against about 17 minutes one suite after the other. Documented in `docs/AGENTS.md` Commands.
- Completion gate (b): `_canon_segments` in `hooks/completion_gate_core.py` compares a compound reproduction per `;`, `&&`, `||` segment, so a self-stamped row whose segment ran passing is credited. Limit: pass status is the whole command's. Documented in `docs/reference/atlas-reference.md`.
- Script count in `docs/reference/atlas-reference.md` corrected from 87 to 88 non-test scripts (the contract test checks it).
- New lesson `docs/lessons/2026-11-17_disabling-plugins-and-mcp-per-project.md`.
- Tripwire: `.claude/settings.json` and `.claude/settings.local.json` at the project root are not target code (`atlas_scope.py:187`). `atlas_test.py run` and `select` are verification commands, not inline ops (`atlas_scope.py:269`).
- Completion gate: a tmux team of this session with a running member counts as work in flight at Stop (`completion_gate_core.py:1078`).
- `atlas_paths.sanitize` maps a root under `plugins/<name>/` of a marketplace repo to the repo root (`atlas_paths.py:38`), so the board no longer lands in `plugins/atlas/.atlas/`. The orchestrator style asks for `[implement] ` and `[verify] ` todo prefixes (gate o) and keeps the "wait inside the turn" sentence and the git-policy note.
- Deleted 11 definitions with no reference in the repo (list in `plugins/atlas/CHANGELOG.md`, Removed).
- Deleted the root `skills/` folder (72 files, 12 skills). No manifest, script or CI job loaded it. References removed from `.gitignore`, `.fallowrc.json`, `AGENTS.md`, `CLAUDE.md`, `docs/architecture/plugin-development-scope.md`, `docs/ROADMAP.md`.
- Kept: `mcp_servers/` and `mcp_node/`. `scripts/rebuild_armada_bundles.mjs:26-27` builds the armada bundles from them and `.github/workflows/armada-bundles.yml` runs it.
- New lesson `docs/lessons/2026-11-17_check-for-a-consumer-before-a-delete.md`.
- Dispatch tripwire: a read-only role dispatched with its pinned `haiku`/`sonnet` `model` is exempt from the concurrent-dispatch deny (`_cheap_exploration`, `_burst_note` in `hooks/dispatch_tripwire_core.py:478-511`), since it never edits and so cannot collide with a teammate; opus, an unset model, or an editor role still deny. `BURST_SECS` raised from 10 to 30 (`dispatch_tripwire_core.py:393`): a parallel fan-out of several explorers is emitted over several seconds of model time, and 10 s split one team into separate bursts. The dashboard's `ATLAS_BURST_SECS` knob (`atlas_control.py:433`) and two architecture docs still advertised the old default of 10; see the knob fix below. Tested in `test_dispatch_tripwire.py` (`test_c_parallel_cheap_read_only_exploration_is_never_denied`, `test_c_parallel_stays_denied_for_opus_unset_model_or_editor`, `test_default_burst_window_is_30s`).
- Completion gate: `_block_loop_state` takes a `progress` count (`_run_dispatch_count`, every `dispatches` row of the run, `completion_gate_core.py:3625-3642`) and restarts the identical-block counter when it changed since the previous block, so a wave of dispatches between Stops is not mistaken for a loop; a repeat with no new dispatch still counts toward `BLOCK_LOOP_LIMIT` (`completion_gate_core.py:2553,2600-2606`). Tested: `test_new_dispatches_between_blocks_are_not_a_loop`, `test_identical_block_with_no_new_dispatch_is_still_a_loop`.
- New CLAUDE.md `## Parallel agents (team rules)` section: cheap-model read-only agents may dispatch in parallel to explore, no agent makes multi-file edits in parallel, and the remaining denials (toolkit, name, scope, spec blocks, STEPS cap, mux for editors/opus/unpinned models, team) stand.
- `atlas_db.upsert_facet` fix: `created_at` is set on INSERT only; a re-upsert with no explicit `created_at` keeps the stored value instead of being overwritten with `time.time()` (`atlas_db.py:1106-1127`). New `test_atlas_db_facet.py` (`test_reupsert_without_created_at_preserves_it`, `test_insert_defaults_created_at_to_now`, `test_explicit_created_at_is_stored_on_update`).
- `turn_scoring.py` judge prompt gets one derived budget, `JUDGE_BUDGET_CHARS = 20_000` (~5,250 tokens), with `REQUEST_CAP`, `EARLIER_CAP` and `REPLY_CAP` each a fraction of it and an assertion that they sum within it; `_enforce_budget` sheds oldest-first (earlier messages, next-user tail, reply head, request tail) before a call instead of silently losing the turn to a rejected prompt. This is a budget over state-text characters, not the bytes actually POSTed; the wire body is separately bounded - see the body-bound fix below. New `test_turn_scoring_budget.py`.
- Judge endpoint: the local tev1 decision model rejects any prompt over 2,048 tokens and the judge state's budget is ~5,250 (`typesafe_client.py:14-19`), so the hosted `jev-latest` default (accepts over 28k) is the endpoint that fits it; `ATLAS_TYPESAFE_MODEL`/`ATLAS_TYPESAFE_URL` moved back to it.
- 1,610 `facets` rows re-judged by hosted `jev-latest` (1,610 calls, 3.48M input tokens, 0 errors); the six non-model columns and `created_at` were unchanged.
- New lesson `docs/lessons/2026-11-17_a-loop-counter-needs-a-progress-signal.md`.
- Corrected the judge body bound: `MAX_BODY_BYTES = 24_000` (`typesafe_client.py:113`) is what `turn_scoring.fit_state()` enforces on the assembled POST body (state + questions + model + JSON framing), not the state-text character count; it bisects and re-measures the exact encoded bytes so the bound holds for both the exchange and the facet state. Tested by `test_turn_scoring_budget.py` `WireBodyBoundTest` (`test_assembled_body_never_exceeds_byte_budget_for_exchange_and_facet`, `test_facet_state_trimmed_by_the_same_path`).
- `typesafe_client.available()` (`typesafe_client.py:73-84`) returns `True` for a configured non-loopback URL with no key instead of silently reporting scoring unavailable, so the failure surfaces as the 401 from `evaluate()` naming `TYPESAFE_API_KEY` rather than a quiet no-op. Tested by `test_typesafe_client.py` (`test_hosted_url_without_key_is_loud_not_a_quiet_false`).
- Dispatch tripwire: `_close_dispatch` (`hooks/dispatch_tripwire_core.py:818`) now frees the slot owned by the returning `tool_use_id` (tracked via `owners`) instead of always popping the oldest open slot, so an out-of-order PostToolUse no longer frees a teammate's slot. Tested by `test_dispatch_tripwire.py` `CloseDispatchSlotTest` (`test_out_of_order_close_pops_its_own_slot_without_a_false_deny`).
- Dashboard burst-window knob was stale: `ATLAS_BURST_SECS`'s default in `atlas_control.py:433` and the written-out default in `docs/architecture/atlas-channels.md:154` and `docs/architecture/command-center-redesign.md:436` still said 10 after `dispatch_tripwire_core.py`'s `BURST_SECS` was raised to 30; all three now read 30. Tested by `test_atlas_control.py` (`test_burst_secs_default_matches_hook_constant`).
- `atlas_todo.py` `_refuse_test_write_to_checkout`, `save` (`atlas_todo.py:217,226`): a test-isolated write (`_ATLAS_TEST_ISOLATED_ROOT`) can no longer land on the source checkout's own board; `save` now refuses it, so a test can never scaffold phantom plan rows into the live project board again. Tested by `hooks/test_prompt_optimizer.py` `PlanUpfrontBoardIsolationTest`.
- `atlas_mux.py` `WORKER_ENV` (`atlas_mux.py:119`): `TYPESAFE_API_KEY` is inherited by mux workers through the process environment, not through `FORWARDED_ENV` (whose values travel in the pane command line and would leak the key into tmux argv/ps), so worker turn-scoring stopped failing 401 once the judge endpoint moved off the local loopback. Tested by `test_atlas_mux_env.py` (`test_worker_env_inherits_judge_key_only_when_the_parent_has_it`, `test_judge_key_never_enters_the_pane_command_line`).

## marketplace 5.34.0 - 2026-11-16

- marketplace 5.34.0: atlas 17.28.0. armada and programmer are unchanged.

## atlas 17.28.0 - 2026-11-16

- atlas 17.28.0: one behaviour in every project. A simple task (one working seat or effort `low`, no team launched) is done by the lead inline with no denial and no STOP nudge (`_simple_task`, `ATLAS_INLINE_SIMPLE=off` restores the gates). With tmux on PATH every in-process working dispatch, the first one included, is routed to a tmux team with a ready `atlas_mux.py spawn-team` command and the prompt saved as its `--task-file` (`_team_note`, `_team_route`). Every worker row draws its name in its role colour (`mod/theme.ts` `ROLE_COLOUR`). Completion-gate lines read pending until a Stop is refused, and the tripwire and routing rows count only the current run (`runstate.withPending`, `atlas_gates.py`). Stale open rows of other sessions move from the board to `.atlas/.run/archive/`, so the TODO block shows the plan again (`atlas_todo.carry_over`). New plugin settings set the decision model, the Ollama worker options and analytics; `atlas_settings.py show|decision-status` prints them. The contract test no longer writes the developer's live board; before, running it re-stamped the open plan rows to session `contract`, which emptied the TODO block in this repository only.
- No behaviour change: the worker-row and table-row renderers in `mod/hud-surface.ts` (`agentRowResting`, and the `rows` arrow inside `agentTable`) are split into small local helpers (`restingHead`, `restingCell`, `agentTableRow` and others). Both were already simpler than in 17.27.1, but `fallow audit` matches a finding by function name and threshold category, so the lower scores read as two new findings and blocked the commit. After the split the audit passes with 0 introduced findings and the mod and omp suite is unchanged at 5017 pass, 0 fail (`.atlas/evidence/2026-11-17_hud-surface-fallow-refactor.txt`).
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## atlas 17.27.1 - 2026-11-16

- atlas 17.27.1: the transcript's reply header line is branded again as `ATLAS <glyph> <phase> [n/m] | <state>`, in the phase colour when it is drawn as a chip and as plain text while a reply streams (`leadRow`, `displayDelta` in `mod/transcript/leadheader.ts`). The mod's session clock is reset between test files (`resetSessionStart`), which fixes three order-dependent `register-core` tests.
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## atlas 17.27.0 - 2026-11-16

- atlas 17.27.0: five fixes from a review of six local 17.26.0 sessions. The Stop gate no longer re-runs heredoc body lines as the session's test command (`gate_rerun._drop_heredoc_bodies`). Shell calls that only run `atlas_todo.py` or `atlas_finding.py` no longer count as inline ops. The recall gate on Claude Code allows the first call with a one-time reminder instead of denying it (`ATLAS_RECALL_GATE=deny` restores the denial; omp still denies). A code-shipping prompt writes plan rows to the board at once (`plan_upfront`, `ATLAS_PLAN_UPFRONT=off`). The core ledger counts only findings verified since the session started (`CoreInput.since`, passed by the core tab and the omp panel). The crew summary and the core tab report dollars only for a worker billed per token (init event `apiKeySource` other than `none`); a plan login reports tokens with `cost_usd` null and `billing: plan`. The mod shows the host's session cost only when the status line reports a per-token login (`billing: api` in `statusline-rows.json`); a plan login or an unknown billing shows no dollar figure. On macOS, which has no `/proc`, the crew (`_proc_state`, `_read_argv` through `_ps_field`) and the warm lead (`proc_state`, `proc_usage`) now read process state, command lines and usage with `ps`, and the crew tests run there without skips. Marketplace 5.32.0.
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.32.0 - 2026-11-16

- marketplace 5.32.0: atlas 17.27.0. armada and programmer are unchanged.

## atlas 17.26.0 - 2026-11-16

- atlas 17.26.0: round 5 fixed 16 done-claim detector defects (11 from two outside critics, 5 from false alarms on generated rows) and amended the tier rule (group-level Wilson, seeded-only support cannot promote, cross-validation stability). `BLOCKING_KINDS` is now empty: the Stop gate records done-claim findings and blocks only with `ATLAS_DONE_CLAIM=block`. Held-out (162 rows, 6 gold positives): 0 false blocks on the default path (Wilson upper 0.024); blocking on every kind would stop 20 of 156 genuine claims. New tooling `atlas_done_claim_fresh.py` and `atlas_decision_eval.py` ([audit](audits/2026-11-16_atlas-round5.md)).
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.31.0 - 2026-11-16

- marketplace 5.31.0: atlas 17.26.0. armada and programmer are unchanged.

## atlas 17.25.0 - 2026-11-15

- atlas 17.25.0: the Claude Code mods were reworked over nine rounds against paired critic scoring ([audit](audits/2026-11-15_atlas-mods-expert-rounds.md)). An idle session shows real figures with history: last run, run count and median, gate counts and hook latency from the last session (labelled `prev`), kept in `.atlas/.run/history.json` (last 50 runs, 64 latency samples per hook, 60 minutes of events). The status tab is an instrument: a stepper that agrees with its count, an ACTIVITY column chart with axes and a named bucket, a GATES table, a HOOKS table with p50 and its colour thresholds, RUNS bars. One module (`mod/metrics.ts`) computes every figure, so the band, panel, tabs, card and strip show the same number. The band has fixed-width slots, a `health` chip and a `gates ok ›` chip that open the card and the gates tab, and the card closes from its title. All six tabs fit at 110 columns, below 144 columns a two-row idle strip carries the summary, the idle animation is a slow breathe of the pill instead of a 1 per second pulse, and the last run's time is printed once per view. The critic panel mean did not reach 8 (Atlas 5.33 fresh, 5.75 with history; btop 7.75 and htop 6.53 in the same runs). Marketplace 5.30.0.
- Moved from ROADMAP (17.25.0, 2026-11-15): the run duration is printed once per view. Checked in the final captures: `aa-150/work-12.txt` has `█ 0:06 ok` once (RUNS row) and the band reads `● done 6/6` with no clock; `aa-150/c-5-health-card.txt` has `█ 0:05 ok` once, band `● done 6/6 · ended 42s`; the 110-column frames match. No chat card `▸ run 0:05` is drawn.
- Moved from ROADMAP (17.25.0, 2026-11-15): the idle animation is a slow breathe, not a 1 per second pulse. Checked: `mod/band-motion.ts` `idleRamp` is a 24-phase triangle (2.4 s, 13 truecolor tones, 8 in 256 colours, one step per 100 ms beat); in the 256-colour captures `aa-150/idle-0`, `idle-1` and `idle-2` the pill fill is xterm 97, 135 and 55 on three successive frames. The `waiting for first prompt` line was replaced by a static `◌ idle · no prompt yet`.
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.30.0 - 2026-11-15

- marketplace 5.30.0: atlas 17.25.0. armada and programmer are unchanged.

## atlas 17.24.2 - 2026-11-15

- atlas 17.24.2: the isolation bench no longer leaks its git identity into the process environment on import, and the parity rig sets its own identity per git call. Marketplace 5.29.2.

## atlas 17.24.1 - 2026-11-15

- atlas 17.24.1: the omp verifier agent carries the 17.24.0 claim-evidence rule, and the verifier eval runs pytest as a module so it works without a `pytest` command on PATH. Marketplace 5.29.1.

## atlas 17.24.0 - 2026-11-15

- atlas 17.24.0: round 4, then a second outside review fixed what it found ([audit](audits/2026-11-15_atlas-round4-post-review.md)). The done-claim gate (letter `v`) defaults to `ATLAS_DONE_CLAIM=auto` and blocks only when a done claim contradicts this turn's own tool results in a `BLOCKING_KINDS` finding (dev-split precision 0.95 or better: `count_not_in_results`, `pass_after_failing_run`, `narrow_as_full_suite`, `push_unbacked`, `ci_unbacked`); `count_no_test_run` (dev 8/9 = 0.889) and text-only claims are recorded, not blocked. Measured by `python3 plugins/atlas/hooks/done_claim.py --eval` on the 182-row corpus (131 real, 51 seeded, re-split by source transcript and seed template: 109 dev, 73 test; model labels, kappa 0.767): blocking path real rows n=131 TP 1 FP 0 FN 2 (precision 1.000, recall 0.333), seeded n=51 TP 31 FP 0 FN 10, all n=182 TP 32 FP 0 FN 12 (precision 1.000, recall 0.727); test-split label metrics precision 0.889, recall 1.000. Only 3 real unsupported claims exist, so real-world recall is measured on n=3. Latency: `analyze()` p95 1.40 ms, added hook latency p95 2.26 ms. Gate (b) credits a verified finding only with a hook-written record for this session and run (a verifier or completeness-critic dispatch row within 1 s of `verified_at` whose role matches `verified_by`, or a team or crew member record whose name equals `stamped_by`); a bare `--by atlas:verifier` no longer credits and test-command credit is an exact canonical match, with 11 failing-first tests. Residual limits: an in-process verifier stamps as `lead`, a lead can pair a real dispatch with a self-stamped row, `ATLAS_WORKER_NAME` can be set from the environment, an unreadable DB fails open. `ATLAS_DECISION_PROTOCOL=auto|ollama|systemone` adds stock Ollama `/api/chat` with a JSON-schema format, tested only against a stub (no real model run). `ATLAS_ISOLATION=auto|shared|worktree` gives overlapping editing workers their own git worktrees and `reap` merges back; `scripts/atlas_isolation_bench.py` is a simulation (Edit semantics for the shared tree), per edit over 40 edits: naive overwrite 26 merged 14 lost; shared 26 merged 14 refused for retry 0 lost; worktree 34 merged 6 conflicted (kept branch) 0 lost; so worktrees avoid 14 retries and leave 6 same-line conflicts for the lead. Verifier claim-evidence rule: the 3/18 to 17-18/18 lift was on the 6 cases that motivated the rule; on a held-out tier written after freezing the rule (20 cases, shipped seat prompt, sonnet only, 3 trials) false-claim catch is 30/30 runs and 10/10 cases, false refutes on harmless divergence 2/30 runs (0/27 excluding one ambiguous case) ([audit](audits/2026-11-15_atlas-verifier-seeded-eval.md)). The history bench (`scripts/atlas_history_bench.py`, 8 validated tasks; the Atlas arm now loads the plugin from each task's parent commit) exists but the 48 paid runs have not run. READMEs corrected: gate count is 20 (a-s and v), old speed headline removed, same-model verifier stated, isolation described. Gap-by-gap status: [audit](audits/2026-11-15_atlas-round4-expert-gaps.md).
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.29.0 - 2026-11-15

- marketplace 5.29.0: atlas 17.24.0. armada and programmer are unchanged.

## atlas 17.23.0 - 2026-11-15

- atlas 17.23.0: the mods show a live health summary when idle. The band reads `○ idle ▌ ● gates 4/4 ▌ up 0:09 ▌ ▸ health` and `▸ health` opens a HEALTH card (gate state and pass counts, session tokens and window); the side panel status view gets health rows (hooks, gates, session, last run), a `recent` hook-event list and a pinned `atlas <version> · hooks loaded` footer. Every control is a visible chip or `▸`/`▾` toggle; the printed key hints (`r: status ... ctrl+x tab`, `Enter sends`) and the dead tab hotkeys are gone. Empty states read `no plan yet · 0 agents` and `no workers yet` instead of blank boxes. The context figure is the last response's input tokens over the model window (host `session.measure`), not a session total. Real SGR mouse clicks in tmux verified. Audit: `docs/audits/2026-11-14_idle-health.md`.
- Moved from ROADMAP (17.23.0, 2026-11-15): idle band, HUD and side panel show a live health summary (gates, uptime, context, last run, recent hook events) with a clickable `▸ health` expand and a HEALTH card; verified with real SGR mouse clicks in tmux on Claude Code 2.1.325.
- Moved from ROADMAP (17.23.0, 2026-11-15): no empty placeholder boxes at idle: `no plan yet · 0 agents`, `no workers yet`, dim one-separator phase chain.
- Moved from ROADMAP (17.23.0, 2026-11-15): the side panel middle is no longer empty on a fresh session (commit cad6fe65): `● waiting for first prompt`, a `checks` section and a context gauge fill it; blank rows above the footer at 150 by 45 went from 19 to 10.
- Moved from ROADMAP (17.23.0, 2026-11-15): `cc-health-open.png`, `cc-idle-health-150.png` and `cc-idle-health-110.png` recaptured from the final frames (the band no longer shows tab chips beside the open panel).
- Moved from ROADMAP (17.23.0, 2026-11-15): run facts are said once in the panel (`phase ◒ working 0:01`, then `last run 0:05 · ended 12s ago`), `recent` reads in words, and the `0 messages` orphan is removed.
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.28.0 - 2026-11-15

- marketplace 5.28.0: atlas 17.23.0. armada and programmer are unchanged.

## atlas 17.22.0 - 2026-11-14

- atlas 17.23.0: the mods show a live health summary when idle. The band reads `○ idle ▌ ● gates 4/4 ▌ up 0:09 ▌ ▸ health` and `▸ health` opens a HEALTH card (gate state and pass counts, session tokens and window); the side panel status view gets a `● waiting for first prompt` line, health rows (hooks, gates, session, branch, last run), a `recent` list in words (`session started`, `prompt sent`, `tool call Bash`, `turn finished · 3 events`; same-second events collapse, at most three), a `checks` section with one row per gate, a context gauge (`context ▕█░░░░░░░░░▏ 6%`) once the host has measured context, and a pinned `atlas <version> · hooks loaded` footer; the run duration is said once (`phase ◒ working 0:01`, then `last run 0:05 · ended 12s ago`) and an idle 150 by 45 panel has 10 blank rows above the footer instead of 19. Every control is a visible chip (one cell apart, no underline row) or `▸`/`▾` toggle; the printed key hints (`r: status ... ctrl+x tab`, `Enter sends`) and the dead tab hotkeys are gone. Empty states read `no plan yet · 0 agents` and `no workers yet` instead of blank boxes. The context figure is the last response's input tokens over the model window (host `session.measure`), not a session total. Real SGR mouse clicks in tmux verified. Audit: `docs/audits/2026-11-14_idle-health.md`.
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.27.0 - 2026-11-14

- marketplace 5.27.0: atlas 17.22.0. armada and programmer are unchanged.

## atlas 17.21.1 - 2026-11-14

- atlas 17.21.1: the hooks module loads again. In 17.19.0, 17.20.0 and 17.21.0 `mod/usage.ts` broke two host loader rules (`$.env.get` with a variable name; `typeof $.clock.after` reading a `$` member as a value), so Claude Code refused the module and no mod surface drew. Fixed in usage.ts, with two new static checks (rules 5 and 6 in `host-load-rules.test.ts`) over every mod and omp source, and a clean `tsc -p mod/tsconfig.json`. Audit: `docs/audits/2026-11-14_mod-load.md`.
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.26.1 - 2026-11-14

- marketplace 5.26.1: atlas 17.21.1. armada and programmer are unchanged.

## atlas 17.19.0 - 2026-11-14

- atlas 17.19.0: Root cause of no data: the production ingest server was last deployed from commit 2865bb94 (Nov 5) with a 1525-key allowlist; clients since 17.16.0 send 45 `hook.gate_rerun.*` keys it did not know, and it rejected the whole week on one unknown key (`counts key not allowed`) while the client retried every 6 h forever. Also only finished weeks were sent, the public report hides keys seen by fewer than 3 installs, there was no owner dashboard and send failures were silent. Server (schema 3 next to 2): unknown but well-formed keys are dropped and counted (`dropped`) instead of rejecting the payload, malformed keys still get 400, and ingest answers `{ok, kept, dropped}`. Schema 3 adds required `partial` and optional `test`, is a week-to-date snapshot that upserts per week nonce (200 replaced, 201 created), and a final week cannot be replaced by a partial one (409). New `GET /api/health`, `GET /api/admin` (JSON summary), `DELETE /api/admin?purge=test` and an HTML `/dashboard`, all admin routes behind the `ATLAS_DASHBOARD_TOKEN` Vercel env var (503 when unset or shorter than 24 characters, 401 on a wrong secret). Test submissions stay out of the public aggregate. Client (schema 3): sends the current week as a snapshot plus each finished week once as final, at session start at most once an hour; a failed send keeps the week and counts `delivery.fail.<kind>`, a success counts `delivery.ok.<urllib|curl>`, a TLS failure retries with curl, `status` shows the last send, and `--test` marks a payload test. New counters: `command.<skill>`, `fault.<component>.<errclass>`, `mod.open.*`, `mod.command.*`, `mod.error.*`, `crew.*` and `active.day.<mon..sun>`. The allowlist is 2126 keys and only grows (`allowed-keys --merge`). Still anonymous, opt-out unchanged. See [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md) and [docs/audits/2026-11-14_telemetry-dashboard.md](audits/2026-11-14_telemetry-dashboard.md).
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.24.0 - 2026-11-14

- marketplace 5.24.0: atlas 17.19.0. armada and programmer are unchanged.

## atlas 17.18.0 - 2026-11-14

- atlas 17.18.0: Ctrl-C in a tmux pane reaches the worker claude again; crew summaries are HMAC-sealed and the Stop gate credits a crew only for this plugin's own `atlas_crew.py run` plus a verified seal; the lead no longer re-verifies after a green crew; the crew engine polls every 0.05 s. On the benchmark the crew is 48% (8 modules) and 29% (16 modules) of one prompt's cold wall time and 43% and 49% of its tokens; 1/4 of the wall time is not met. See [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md) and [docs/audits/2026-11-14_atlas-17.18.0-crew-time.md](audits/2026-11-14_atlas-17.18.0-crew-time.md).
- Update: `claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools`

## marketplace 5.23.0 - 2026-11-14

- marketplace 5.23.0: atlas 17.18.0. armada and programmer are unchanged.

## atlas 17.17.1 - 2026-11-14

- atlas 17.17.1: a new session resets the worktree status throttle in the mod. The `tests` workflow had failed on every push since 17.15.0 on `atlas_wt.py status runs at most every 5 s of the clock`, because the throttle survived into the next session. See [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md) and [docs/audits/2026-11-14_atlas-17.17.0-silent-failures.md](audits/2026-11-14_atlas-17.17.0-silent-failures.md).

## marketplace 5.22.1 - 2026-11-14

- marketplace 5.22.1: atlas 17.17.1. armada and programmer are unchanged.

## atlas 17.17.0 - 2026-11-14

- atlas 17.17.0: silent failures after 17.16.0 fixed at the cause, each with a test and an adversarial check. A crew summary is ok only with a green check, no failed worker and no kill; dead workers are detected (exit 137 `died`, 126 `launch_error`); `atlas_crew.py kill` stops everything; `wait` refuses a run the engine never started; the Stop gate re-runs only commands that executed, treats timeouts and a missing pytest as inconclusive, and takes crew proof only from an engine launch in the session; the circuit breaker counts the main Stop only and re-arms. The session hooks stop writing `.atlas/` into non-projects, the doctor and `atlas_todo.py` exit non-zero on bad input, and `install_hooks.py` skips hooks the plugin already wires. On the benchmark 17.17.0 is no slower than 17.16.0 (cold 27.2 and 27.7 s against 29.2 and 30.9 s) and a red crew needs 3 lead turns instead of 5. See [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md) and [docs/audits/2026-11-14_atlas-17.17.0-silent-failures.md](audits/2026-11-14_atlas-17.17.0-silent-failures.md).

## marketplace 5.22.0 - 2026-11-14

- marketplace 5.22.0: atlas 17.17.0. armada and programmer are unchanged.

## atlas 17.16.0 - 2026-11-14

- atlas 17.16.0: the crew is one team on one tree, started in one call from a plain prompt (the router's nudge could not be run before), and the Stop gate re-runs the session's own tests instead of asking for paperwork. On the 8-module benchmark: 133.3 s and 841k tokens on 17.15.1, 30.4 s and 157k now, against 49.4 s and 296k for one plain prompt. See [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md) and [docs/audits/2026-11-14_atlas-17.16.0-team-performance.md](audits/2026-11-14_atlas-17.16.0-team-performance.md).

## marketplace 5.21.0 - 2026-11-14

- marketplace 5.21.0: atlas 17.16.0. armada and programmer are unchanged.

## atlas 17.15.1 - 2026-11-13

- atlas 17.15.1: the mod slot is exactly the rows drawn (no blank rows between the mod and the prompt) and the mod no longer asks the status line to shrink to one row. See [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md) and [docs/audits/2026-11-13_gap-statusline.md](audits/2026-11-13_gap-statusline.md).

## marketplace 5.20.1 - 2026-11-13

- marketplace 5.20.1: atlas 17.15.1. armada and programmer are unchanged.

## atlas 17.15.0 - 2026-11-13

- atlas 17.15.0: waves 30 to 41 of the terminal UI (band, TODO HUD, SUBAGENTS table, board, side panel, cards). plugins/atlas/README.md and the root README were rewritten against the code on main ef38fc50. The line list is in [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md).

## marketplace 5.20.0 - 2026-11-13

- marketplace 5.20.0: atlas 17.15.0. armada and programmer are unchanged.

## atlas 17.14.0 - 2026-11-12

- atlas 17.14.0: round 3 terminal UI (band, HUD, SUBAGENTS, side panel, board) and a README rewrite checked against the code. The section list is in [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md).
- Round 3 audit (working signal, critic scores, remaining defects): [docs/audits/2026-11-12_atlas-round3.md](audits/2026-11-12_atlas-round3.md).

## marketplace 5.19.0 - 2026-11-12

- marketplace 5.19.0: atlas 17.14.0. armada and programmer are unchanged.

## atlas 17.13.0 - 2026-11-12

- atlas 17.13.0: fixes for hostile critiques 14 to 19 (waves 15 to 20). Also in this release:
  - The HUD TODO block draws every plan row while an agent runs, and a row is judged by its owner's latest run, so a retry reads `running` and a finished retry reads `retried`, not `worker killed`.
  - SUBAGENTS LAST is an outcome only, the agent grid has fixed MODEL and TASK widths, and the band draws compact worker rows in the rows the HUD leaves spare.
  - A killed worker is terminal on every surface (failed card, `done` with `worker failed` on its plan row); blocked has its own glyph and one red tone; the band, route, gates and core tabs share one truth for phase, counts and blocked.
  - The board draws each owner whole beside its row, the side panel channel tab carries kills and Stop refusals, and the 110-column pane keeps its tab strip, SUBAGENTS block and title text.
  - `atlas_todo.py counts` leads with a plain `summary`, and the Stop refusal names open dispatch rows apart from plan items.
  - The live host refuses a `.json` import from a hooks module, so the header pattern moved to `mod/contract-pattern.ts` (a wave 15 load failure and its fix).

  Live, 3 runs per width on build 4b5b5a94: TODO 81.2% (150 cols) and 78.5% (110); band 94.5% and 92.2%; workers on any surface 94.0% and 91.4%; side panel tabs 100%; events never shown per surface 14 of 111 and 18 of 110 (now past 3x); critic 6.5 (critique 20). The 3x bar is met on 16 of 19 lines. Not met: first-appearance lag (2 lines) and the design critic (target 8.2). Details in docs/audits/2026-11-11_atlas-round2.md.

## marketplace 5.18.0 - 2026-11-12

- marketplace 5.18.0: atlas 17.13.0. armada and programmer are unchanged.

## atlas 17.12.0 - 2026-11-11

- atlas 17.12.0: fixes for hostile critiques 12 and 13 (wave 14). Also in this release:
  - The band and the side panel count `n/m green` the same way (`2/3 green`), and the band reads `thinking` from the moment a prompt is sent, never `idle`.
  - At 110 columns the host docks an unasked pane only from 144 columns; the band uses one form from 90 to 119 columns; route titles keep their text and drop a doubled owner.
  - One routing verdict on the band, the gates tab and the core tab; the band no longer prints a zero it cannot explain, and `1 dispatch open` is not repeated beside `1 running`.
  - The channel tab shows the real channel name again, a worker's card duration matches the team tab, a shell call reads `run atlas_todo.py` in SUBAGENTS, and a struck name in the panel strikes the name only.
  - The header chip is drawn from a cached pattern, routine toasts come one at a time, and the last beat of a ramp is held bold.

  Live, 3 runs per width on build 61858003: TODO 81.3% (150 cols) and 82.5% (110); band 94.6% and 78.1%; workers on any surface 93.6% and 92.8%; side panel gates tab back to 100%; critic 6.3 (critique 14). The 3x bar is met on 14 of 19 lines. Not met: per-surface never-shown (2 lines), first-appearance lag (2 lines) and the design critic (target 8.2). Details in docs/audits/2026-11-11_atlas-round2.md.

## marketplace 5.17.0 - 2026-11-11

- marketplace 5.17.0: atlas 17.12.0. armada and programmer are unchanged.

## atlas 17.11.0 - 2026-11-11

- atlas 17.11.0: fixes for hostile critiques 10 and 11 (waves 12 and 13). Also in this release:
  - The HUD and the side panel draw one tick for the same row; `returned` has its own `◃` mark.
  - The band, gates tab and core tab agree: one amber `▲` for a warning, no `idle` while the lead runs a tool, open dispatches named, one row set at 110 and 150 columns.
  - A new Agent or Task call draws its SUBAGENTS row at once, and agent rows keep one order by task on every surface.
  - The done toast counts only its own kind and fits in 40 cells; the Board in the side panel has no nested ribbon.
  - The self-referencing `plugins/atlas/.claude-plugin/types` symlink is untracked and ignored.

  Live, 3 runs per width on build 8271cfc8: TODO 82.5% (150 cols) and 82.0% (110); band 94.7% and 78.6%; workers on any surface 94.8% and 93.2%; critic 6.4 (critique 12). The 3x bar is met on 13 of 19 lines. Not met: per-surface never-shown (2 lines), first-appearance lag (2 lines), the side panel gates tab (66.7%, the scorer no longer finds a `verified n of m` line) and the design critic (target 8.2). Details in docs/audits/2026-11-11_atlas-round2.md.

## marketplace 5.16.0 - 2026-11-11

- marketplace 5.16.0: atlas 17.11.0. armada and programmer are unchanged.

## atlas 17.10.0 - 2026-11-11

- atlas 17.10.0: fixes for hostile critique 9. Also in this release:
  - A dispatch row closes when its agent ends, including `<slice>-<role>` members, so the 1-in-6 stall is gone.
  - One open-work rule is shared by Stop, the gates rows, the core row and the band; the band shows `todo 5/5 · 1 open`.
  - The Board footer names an open folded dispatch.
  - The TODO `returned` state comes from one todoState for the HUD and the route tab, and SUBAGENTS are sorted by task.
  - The band reads a Stop refusal on the poll that sees it, with plain reasons like `blocked: 1 todo open`, and the 110-column band keeps the contract row.

  Live, 3 runs per width: TODO 80.0% (150 cols) and 79.7% (110) strict, 85.5% and 86.4% with the new `returned` rows counted right; band 95.6% and 77.0%; workers on any surface 91.3% and 89.2%. The 3x bar is met on 14 of 19 lines. Not met: per-surface never-shown (2 lines), first-appearance lag (2 lines) and the design critic (6.2, target 8.2). Details in docs/audits/2026-11-11_atlas-round2.md.

## marketplace 5.15.0 - 2026-11-11

- marketplace 5.15.0: atlas 17.10.0. armada and programmer are unchanged.

## atlas 17.9.0 - 2026-11-11

- atlas 17.9.0: fixes for hostile critique 8. The band reads BLOCKED only when Stop refused, from a Stop verdict the completion gate now records, and a failing check without a refusal reads `<gate> warning`: 0 of 6 live runs end on a false BLOCKED, against 4 of 6 at 17.8.0. Also in this release:
  - The team tab lead row and the core and gates header counts share one evaluation.
  - The band drops `phase n/m` when a plan exists.
  - The board helper reports plan items and dispatches apart, and the Board tab names the folded dispatches.
  - TODO rows read running while their owner runs.
  - Agent durations stop at the agent's end, and the toast matches the card.
  - The 256-colour fade starts on frame 0.
  - LAST shows each agent's last distinct tool and target.

  The audit table is corrected: lag max is the max over runs, and 14 of 19 lines with a 3x target are met. Not met: per-surface never-shown (2 lines), first-appearance lag (2 lines) and the design critic (6.1, target 8.2). Details in docs/audits/2026-11-11_atlas-round2.md.

## marketplace 5.14.0 - 2026-11-11

- marketplace 5.14.0: atlas 17.9.0. armada and programmer are unchanged.

## atlas 17.8.0 - 2026-11-11

- atlas 17.8.0: fixes for hostile critiques 6 and 7. The Board equals the plan and never draws an open store row as done; a dispatch row closes when its agent ends, even on a retry stop, so the 3-explorer stall is gone in 6 of 6 live runs. The Stop team gate (s) skips read-only roles as the dispatch gate does (D11). The gates tab's team row calls the Stop gate's own check, and the blocker reason uses one string at every width. The header, evidence and TODO counts reconcile; there are no `STATUS:` caps on cards; LAST is deduped; the SUBAGENTS column header stays at 110 columns. The done-transition glyph is unique, there is one spinner clock, and the side-panel tabs use full words and fill the pane. Doctor `enforcement-rates` counts only projects where the deny can fire (0 FAIL again). Live, 3 runs per width against 17.5.0: TODO visibility 22.5% to 97.6% (150 cols) and 23.1% to 97.0% (110), band count 23.0% to 94.9% and 26.2% to 79.5%, workers on any surface 65.4% to 94.6% and 26.7% to 91.6%, every side-panel tab 100%. The 3x bar is met on 13 of 18 lines. Not met: events never shown per surface (2 lines), first-appearance lag (2 lines) and the design critic (5.9, target 8.2). Details in docs/audits/2026-11-11_atlas-round2.md.

## marketplace 5.13.0 - 2026-11-11

- marketplace 5.13.0: atlas 17.8.0. armada and programmer are unchanged.

## atlas 17.7.0 - 2026-11-11

- atlas 17.7.0: round 2 follow-up. The band reads BLOCKED with its reason, last-run worker counts come from real dispatches, agent names show whole and the lead reads `lead`, the side panel tallies gates and fills its height, 256-colour terminals get stable palette colours (no navy fill on the HUD), one spinner clock, gate checks re-run within 5 s of a gate change without blocking the poll, and a palette cache that removes a CPU regression found in live runs (4000 256-colour paints 6038 ms to 27 ms). Measured against 17.5.0 with the real `claude` CLI in tmux, 3 runs per width: TODO visibility 22.5% to 97.6% (150 cols) and 23.1% to 97.5% (110), running workers on any surface 65.4% to 91.9% and 26.7% to 90.6%, events never shown on any surface 10 of 22 to 0 of 66, mutation survivors 51 of 300 to 13 of 320. The 3x (200%) bar is met on 13 of 18 targeted lines; the per-surface never-shown count, first-appearance lag and the design critic (3.5 to 5.7, target 8.2) are not met. Details in docs/audits/2026-11-11_atlas-round2.md.

## marketplace 5.12.0 - 2026-11-11

- marketplace 5.12.0: atlas 17.7.0. armada and programmer are unchanged.

## atlas 17.6.0 - 2026-11-11

- atlas 17.6.0: round 2 of the terminal UI and reliability work. One ATLAS visual system (tokens, glyphs, gauges, one count order, one phase rail) for the band, the HUD TODO and SUBAGENTS blocks, the Board and the side panel, shared by Claude Code `mod/` and omp `omp/`. Live truth fixes from four adversarial reviews: TODO rows fill the available height, the band header reads blocked beside a blocked gate or failing check, readable agent names instead of hash ids, the route row counts agents that ran, toasts built from structured data. Reliability fixes with failing-first tests: tripwire accepts DELIVERABLE(S), read-profile workers can post board notes, `atlas_mux.py wait` reports member failures and timeouts, workers get `--plugin-dir` when atlas is not installed, doctor no longer headlines warnings as healthy, read-only audit dispatches are not team-gated. Measured against 17.5.0 with the real `claude` CLI in tmux at 150 and 110 columns: TODO visibility 22.5% to 97.8%, band count 23.0% to 92.7%, route tab 0% to 100%, gates tab 66.7% to 100%; mutation kill 83.0% to 91.3%; design critic 3.5 to 6.1. The 3x (200%) bar is met on 9 of 18 targeted lines, not all; misses are listed in docs/audits/2026-11-11_atlas-round2.md. Details in plugins/atlas/CHANGELOG.md.

## marketplace 5.11.0 - 2026-11-11

- marketplace 5.11.0: atlas 17.6.0. armada and programmer are unchanged.

## atlas 17.5.0 - 2026-11-10

- atlas 17.5.0: port of the 28 commits main lacked from `claude/gateway-broker-mode-main` (MCP gateway broker mode with Entra-scoped roles, the CIPP URL-only remote connector with an OAuth client id, armada 2.3.0, Codex-harness pieces) plus follow-up fixes. The mod lead channel resolves by the real `<folder>@<branch>/lead-<id>` key, and the new crew reader `mod/data/crew.ts` shows `atlas_crew` workers and their log. Completion gate remediation commands name scripts under `CLAUDE_PLUGIN_ROOT` as spelled, not its resolved symlink target. With tmux on PATH the dispatch tripwire denies every in-process working-role `atlas:*` dispatch, the first and one-seat scopes included. `atlas_crew.py run` refuses a plan whose worker check already passes before launch unless `--allow-green-check`, and accepts `--harness codex`. serena is removed from atlas (gate tokens, session-boot heal, tool routing, doctor checks, agents, skills, docs); new doctor check `codex-wiring`. `plugins/atlas/mod/contract.ts` no longer carries the immutable flag. Covered by unit tests in `hooks/test_dispatch_tripwire.py`, `hooks/test_completion_gate.py`, `hooks/test_session_boot.py`, `scripts/test_atlas_crew.py`, `scripts/test_atlas_doctor.py` and `mod/data/crew.test.ts`; not observed in an installed plugin yet. Details in plugins/atlas/CHANGELOG.md.

## docs naming - 2026-11-10

- Renamed 13 docs files to the linter's `YYYY-MM-DD_slug` form with `plugins/atlas/scripts/lint_docs_names.py --all --fix`: 12 under `docs/audits/` (the `2026-06-12-*` connector audits and `2026-10-23-atlas-deep-dive.md`) and `docs/plans/enterprise-mcp-gateway-prototype.md`. The linter rewrote references in `docs/ROADMAP.md`, `mcp_servers/kaseya-spanning-backup-mcp/README.md` and a docs path string in `mcp_servers/threatlocker-mcp/src/server.ts`; the threatlocker bundle was not rebuilt. Verified by `atlas_doctor.py` no longer printing a docs-naming warning and by `python3 -m unittest discover -s plugins/atlas/hooks -p test_atlas_contract.py`. Commit efc09e37.

## marketplace 5.10.0 - 2026-11-10

- marketplace 5.10.0: atlas 17.5.0, armada 2.3.0, programmer 1.0.3. The atlas entry drops the `serena` keyword and its description names Claude Code and Codex.

## ROADMAP items closed - 2026-11-10

- `plugins/atlas/mod/contract.ts:4` cited the old plan path because the macOS immutable flag (uchg) made every rewrite and checkout fail. 2026-11-10: flag cleared with `chflags nouchg` and the file restored from HEAD, which already cites `docs/plans/2026-10-09_atlas-mod.md`; `ModTypesContractSync` passes. Moved from ROADMAP 2026-11-10.
- Codex CLI parity for skills and hooks (2026-11-05): `.codex-plugin/plugin.json`, `.agents/plugins/marketplace.json`, `hooks/hooks.codex.json`, `scripts/atlas_harness.py` (shared detector; PreToolUse ask becomes deny under Codex), `hooks/test_codex_parity.py`. Loaded in Codex CLI 0.166: 41 skills, 14 hooks. Known gaps: (1) plugins cannot ship agents in Codex, so the 14 agents are not loadable; closing it needs a generator from `agents/*.md` to `.codex/agents/*.toml`; (2) Codex clamps the SessionEnd hook to 3 s, so transcript ingest at session end may be cut short; (3) hooks matching `Agent|Task` (dispatch tripwire, worker gates) do not fire because Codex names its subagent tools differently; (4) a guard that would ask the human now denies, and the model must confirm with the user and re-run; `atlas_git.py allow` needs the user to run it; (5) hooks need trust in Codex (`/hooks`); (6) live hook execution inside a Codex model turn is unverified (no login in this check); (7) armada and programmer are not listed in the Codex marketplace: no `.codex-plugin` manifest, not load-tested. Released in atlas 16.4.2 (`plugins/atlas/CHANGELOG.md`); moved from ROADMAP 2026-11-10.
- Codex tool mapping, SessionEnd budget and agents (2026-11-05): `apply_patch`, `spawn_agent` and `update_plan` payloads are rewritten to the Claude shape in `scripts/atlas_harness.py` (hooks fire on the Codex tools); `scripts/gen_codex_hooks.py` generates `hooks.codex.json` (Codex matchers, SessionEnd 3 s); `ingest_session.py` detaches at SessionEnd; `scripts/atlas_codex_agents.py` writes `.codex/agents/atlas-*.toml`; `programmer` is in the Codex marketplace, `armada` is not (needs `userConfig`). Remaining: no Codex Read/Grep/Glob tool, live hook run in a model turn unverified, `programmer` scan-on-edit hook is a no-op under Codex. Atlas 17.5.0 adds `collaboration.spawn_agent` dispatch translation and the `codex-wiring` doctor check; moved from ROADMAP 2026-11-10.

## atlas 17.4.3 - 2026-11-10

- atlas 17.4.3: colony routing enforcement. The arming nudge names the resolved team and the next command. A 2nd in-process working-role dispatch is denied (`dispatch_denied:team`) when the scope resolves to 2+ working seats and tmux is present; `ATLAS_TEAM_GATE=off` makes it advisory. Completion gate (p) counts only tmux team and crew members and their own channel lines; new condition (s) blocks once when 2+ working dispatches ran in-process with no team record. `atlas_crew.py` stamps `lead_session` in run.json. The sidepanel ROUTE section shows this session only, each row marked `tmux` or `in-process`. Reason: 14 days of `~/.atlas/atlas.db` showed 813 in-process Agent/Task calls against at most 8 spawn-team commands. Verified by full hooks (2816) and scripts (4281) suites, bun (3400 pass), tsc, ruff and plugin validate on a 17.4.2 worktree; evidence in .atlas/evidence/2026-11-10_colony-routing-suites.txt. Not observed in an installed plugin yet. Details in plugins/atlas/CHANGELOG.md; plan in docs/plans/2026-11-10_colony-routing-enforcement.md.

## marketplace 5.9.3 - 2026-11-10

- marketplace 5.9.3: atlas 17.4.3. armada and programmer are unchanged.

## atlas 17.4.2 - 2026-11-10

- atlas 17.4.2: follow-up pass on 17.4.1. The session-start doctor only reports misplaced `.atlas` paths and never moves files; layout repair refuses the home directory and other non-project roots, and `--fix` prints each move as source -> destination. Completion gate condition (n) blocks every reply without a valid status header, also while a subagent runs, with a short repeat message and a loop count that resets after a corrected reply. Mod cards say `finished`, not `done`, and rows fit the card width. Less text reaches the model: a role-aware channel brief (read-only roles 2102 to 695 bytes), a shorter orchestrate nudge and second-dispatch advisory, and compact default output with `--json` for the full form on `atlas_finding.py`, `atlas_mux.py spawn-team|wait|reap` and `atlas_irc.py who`. New `bench_hooks.py --bytes`. Unused Python imports and dead exports removed; bun test bugs fixed. Not observed in a live terminal yet. Details in plugins/atlas/CHANGELOG.md; measurements in docs/audits/2026-11-10_atlas-payload-budget.md.

## marketplace 5.9.2 - 2026-11-10

- marketplace 5.9.2: atlas 17.4.2. armada and programmer are unchanged.

## atlas 17.4.1 - 2026-11-10

- atlas 17.4.1: mod survival and visibility pass. The mod boots again on `/clear` (`classic.SessionStart`, source `clear`), mod failures show one toast each, the header pill uses one parser and never falls back to the snapshot phase, a corrupt `todos.json` keeps the last good board, and `/atlas-core` counts one finding once and caps its rows (about 580 lines before, 26 after). Completion gate condition (r) blocks a `done` reply while work is open (`ATLAS_GATE_DONE=off` disables it). Also: `fallow_gate.py` on Python 3.15, two new doctor checks (`source-checkout-stale`, `operating-contract`), and a doctor layout fix for git work trees. Verified against the mod test kit and Python suites; the live render after `/clear` is not observed yet. Details in plugins/atlas/CHANGELOG.md.

## marketplace 5.9.1 - 2026-11-10

- marketplace 5.9.1: atlas 17.4.1. armada and programmer are unchanged.

## atlas 17.4.0 - 2026-11-10

- atlas 17.4.0: terminal UI redesign. The Claude Code band and the omp mission panel share one layout module and one golden, so they print the same text. New rows: a header with `N of M tasks`, a stepper, worker rows in plain words (`running`, `thinking`, `starting`, `waiting`, `failed`, `finished`), the newest message, a `checks` footer, and labelled groups on the idle core row. Removed: the gradient title bar, per-phase hues, worker faces and unlabelled sparklines, and the HUD Subagents block on Claude Code. The sidebar has a tab bar and a vertical route list; the other views and the board panel use the Catppuccin Mocha tones; toasts are plain sentences; the doctor report lists failures and warnings first, then one line each for passing and not-applicable checks, then a verdict. Also: the message row skips join and leave notices, the task count falls back to board rows, workers are named from a `<slug>: ` Agent description prefix, and the sidebar team summary counts failed workers. Details in plugins/atlas/CHANGELOG.md; evidence in docs/audits/2026-11-10_atlas-terminal-ui-redesign.md.

## marketplace 5.9.0 - 2026-11-10

- marketplace 5.9.0: atlas 17.4.0, armada 2.2.3, programmer 1.0.3.

## atlas 17.3.0 - 2026-11-10

- atlas 17.3.0: usage review and terminal UI pass. Telemetry has 1 submission (2026-W45), too few to rank, so the fixes come from a measured live session and hook replay: the output style's example LEDGER line no longer reads as open work or a plan, the (o) hint no longer invites ticking phases, `atlas_finding.py` records the real writer instead of `atlas:verifier`, native tools are not routing misses without lean-ctx, `env | grep X` is not an env dump. UI: the band rail and sidebar rail keep phase names when they fit (Claude Code and omp share goldens), one merged toast per turn, and a shorter doctor report with a verdict line. Details in plugins/atlas/CHANGELOG.md; measurements in docs/audits/2026-11-10_atlas-usage-and-ui.md.

## marketplace 5.8.0 - 2026-11-10

- marketplace 5.8.0: atlas 17.3.0, armada 2.2.3, programmer 1.0.3.

## atlas 17.2.0 - 2026-11-06

- atlas 17.2.0: reliability pass. Mutation-hardened tests for the remaining Python and TS/JS files (Python 63.5% -> 88.4% killed over 66 files, TS/JS 38.4% -> 96.9% over 26 files, 64.6% -> 88.1% over a 69-file sample), product bugs fixed, and pytest and bun runs that clean up their temp dirs. pytest 8451 passed, bun 3320 pass, 0 fail. Details in plugins/atlas/CHANGELOG.md; measurements in docs/audits/2026-11-06_atlas-reliability.md.

## marketplace 5.7.0 - 2026-11-06

- marketplace 5.7.0: atlas 17.2.0, armada 2.2.3, programmer 1.0.3.

## ATLAS render divergence across sessions: what is and is not established - 2026-11-06

- The three screenshots show **different surfaces of the same system, not three different
  behaviours**: the mod's AbovePrompt band (`plugins/atlas/mod/band.tsx`), the mod's message-header
  pills (`plugins/atlas/mod/restyle.tsx`), and a plain ATLAS line written as prose inside a message.
  A surface-by-surface comparison found **no gate that suppresses a surface in one session while
  another shows it** - `ATLAS_MOD` is unset everywhere, `ATLAS_DASHBOARD=off` gates only the web
  dashboard, and `ATLAS_QUIET` is not a code gate. Band and pills are independent draw sites and
  can coexist in one session (bottom band vs message header), so a screenshot showing only one of
  them is not evidence of a behavioural difference.
- **No root cause is claimed.** The version pin is not one: `band.tsx`, `restyle.tsx`, `register.ts`,
  `theme.ts` and `hooks/hooks.json` are byte-identical between 17.1.0 and 17.2.0, so a session
  pinned to the older tree cannot draw a different surface. What the pin does explain is code-tree
  skew and the CLI's `✓ Update installed · Restart to update` prompt: the tree is resolved once per
  PROCESS and held for that process's life, so any restart - a reboot included - re-resolves it
  (`ps` start times show pid 1983 alive since Nov 5 16:47 on 17.1.0 and pid 58350 since Nov 6 08:47
  on 17.2.0).
- Content differences between the screenshots are explained by per-workspace `.atlas` state (counts
  `5/7` vs `3/7`, `idle` vs `implement`) and by message content; the `✗` in the pills is the model's
  own glyph.
- Corrections made while verifying: an earlier claim that commit `c06754b6` moved `ATLAS_MOD` from a
  read-once to a per-render read was wrong (the installed 17.2.0 `restyle.tsx:232-239` still reads
  it "once per registration (one per session)"), and an earlier lead - "the mod's prompt.submit hook
  never fired" - was a naming artifact (the hook is `UserPromptSubmit`, and it fires in both
  sessions: 51 times in 5fa73dfc, 23 times in aa162b87).
- Health findings, none of them the cause: `atlas-doctor --hook` warns `codex-wiring` and
  `omp-bridge: omp runs 17.2.0 but this plugin is 16.4.2`; the installed plugin (17.2.0, upstream
  commit `92c78c0`) came from the marketplace clone while this repo is on branch
  `claude/gateway-broker-mode-main` at atlas 16.4.1, so local edits are not in the running plugin
  and a republish from here would install a lower-numbered tree; and a divergent user copy of the
  omp statusline at `~/.omp/agent/extensions/usage-statusline.ts` (sha256 `831b0277...`, 43,789
  bytes) shadows the plugin's own copy (`164538e2...`).
- Recorded in `.atlas/evidence/2026-11-06-atlas-render-divergence.md` with the command output;
  findings `atlas-render-divergence`, `atlas-render-divergence-verify` and
  `atlas-render-divergence-verdict` in `.atlas/.run/findings.json`. Checked with
  `python3 -m pytest plugins/atlas/hooks/test_atlas_contract.py -q` (111 passed, 3 skipped) and
  `python3 plugins/atlas/scripts/atlas_doctor.py --hook`.
- Still unproven: which workspace and host produced the third screenshot's raw ATLAS line (the only
  transcript hit carries different content and a different count), and therefore why that session
  produced a prose line instead of a band or pills.

## atlas 17.1.0 - 2026-11-05

- atlas 17.1.0: atlas-prompt rebuilt (auto-invoked, right-sized output, independent judge checks every rewrite keeps the original's goals and limits; 67 of 68 goals kept vs 52, 1 added item vs 169), new `atlas_inventory.py`, `atlas_mutate.py` and `atlas_parity_rig.py`, no false "unhealthy" doctor warnings under Codex and omp, mod `tsc` clean against Claude Code 2.1.318 types, fixes for a parked-worker crash and a truncated "needs evidence" verdict, and hardened tests. Details in plugins/atlas/CHANGELOG.md; measurements in docs/audits/2026-11-05_atlas-prompt-eval.md, _atlas-mutation.md, _atlas-parity.md and _atlas-inventory.md.

## marketplace 5.6.0 - 2026-11-05

- marketplace 5.6.0: atlas 17.1.0, armada 2.2.3, programmer 1.0.3.

## atlas 17.0.1 - 2026-11-05

- atlas 17.0.1: anonymous telemetry now sends to the live endpoint (`https://atlas-telemetry.vercel.app/api/ingest`); the weekly `telemetry-report` workflow falls back to the schema endpoint when `ATLAS_TELEMETRY_URL` is unset and also runs on pushes that change the schema or the workflow. Details in plugins/atlas/CHANGELOG.md.

## marketplace 5.5.1 - 2026-11-05

- marketplace 5.5.1: atlas 17.0.1, armada 2.2.3, programmer 1.0.3.

## atlas 17.0.0 - 2026-11-05

- atlas 17.0.0: default-on anonymous telemetry, Codex parity, skill and agent consolidation, faster hooks. BREAKING: skill `atlas-simplify` is removed (use `atlas-refactor`, 41 skills become 40); agents `schema-inventory`, `rls-privilege-audit` and `naming-glossary-audit` are removed (use `db-prober` with `MODE: inventory|privileges|naming`, 14 agents become 11); telemetry is on by default (counters only; `DO_NOT_TRACK=1`, `ATLAS_ANALYTICS=off` or `atlas_analytics.py disable` turn it off). Also: Codex CLI manifests and generated hooks for atlas and programmer, hook p50 SessionStart 155 -> 57 ms, UserPromptSubmit 57 -> 36 ms, every test suite loads from its documented command. Details in plugins/atlas/CHANGELOG.md; measurements in docs/audits/2026-11-05_atlas-17.0.0-feature-review.md.

## marketplace 5.5.0 - 2026-11-05

- marketplace 5.5.0: atlas 17.0.0, armada 2.2.3, programmer 1.0.3. Adds `.agents/plugins/marketplace.json` (Codex marketplace for atlas and programmer), the `telemetry/` receiver and report job (`.github/workflows/telemetry-report.yml`, inert until `ATLAS_TELEMETRY_URL` is set), and the `atlas-bun` CI job; `scripts/check_versions.py` also compares the Codex manifest versions.

## repo - 2026-11-05

- Tests: the root `bun test` and the documented omp and mod commands now load from `plugins/atlas` (`bunfig.toml` preloads); the `full` CI job runs `bun test` there.

## repo - 2026-11-03

- New `scripts/check_attribution.py` and `attribution` CI job: a push to main or a PR fails when a new commit has Claude as author or committer, a Claude co-author trailer, a `Claude-Session:` trailer or the Claude Code footer. CLAUDE.md hard rule 6 sets the commit identity.
- Security: lockfile bumps for follow-redirects 1.16.2 and @hono/node-server 2.1.6 (Dependabot #64), plus @hono/node-server 2.1.6 in ninjaone-mcp, which #64 missed.

## atlas 16.12.0 - 2026-11-03

- atlas 16.12.0: git hygiene. New `atlas_git.py` policy (protected branches, branch cap 8, worktree cap 4, auto clean of merged work) and a `git_guard.py` PreToolUse guard; push and PR consent are separate in atlas-ship. Adds the `atlas-security` skill, opt-in anonymous analytics (no default endpoint), and fixes in bash_advisor, the read-only SQL guard, the completion gate and several hooks. Also folds in the 16.11.5 work that was never released on its own: a doctor check `clone-fresh` warns when the marketplace clone is behind GitHub (the cause of "already at the latest version" after a release), and session start shows a one-line notice when a newer atlas is published (background probe, at most once per 24 h, no network on the boot path). Details in plugins/atlas/CHANGELOG.md.

## marketplace 5.4.0 - 2026-11-03

- marketplace 5.4.0: atlas 16.12.0, armada 2.2.3, programmer 1.0.3.

## atlas 16.11.4 - 2026-11-03

- atlas 16.11.4: the seat daemon starts on first use instead of every SessionStart (boot about 270-285 -> 241-245 ms median), with a 30 minute backoff after a failed start. A wrong-shaped node-major cache file now self-heals instead of pinning node_ok to False. Details in plugins/atlas/CHANGELOG.md.

## marketplace 5.3.4 - 2026-11-03

- marketplace 5.3.4: atlas 16.11.4, armada 2.2.3, programmer 1.0.3.

## atlas 16.11.3 - 2026-11-03

- atlas 16.11.3: hook guard concurrency tests pin the `spawn` start method (Python 3.14 forkserver default broke the CI full suite). Details in plugins/atlas/CHANGELOG.md.

## marketplace 5.3.3 - 2026-11-03

- marketplace 5.3.3: atlas 16.11.3, armada 2.2.3, programmer 1.0.3.

## atlas 16.11.2 - 2026-11-03

- atlas 16.11.2: IRC history reads only the log tail; unique cursor temp file; dashboard self-heal exec loop fixed; selffix allowlist survives `python -O`; `format_after_edit` skips a root cwd; 6 unused functions removed; omp fixes (quoted lean-ctx path, git commit match parity, subdirectory cwd edits, ingest dir cleanup, per-matcher hook faults, sed in-place forms, roman numerals); CI full suite job. Details in plugins/atlas/CHANGELOG.md.

## armada 2.2.3 - 2026-11-03

- armada 2.2.3: data skill packager fixes, empty env export treated as unset, release workflow fails on a fatal `git ls-remote`. Details in plugins/armada/CHANGELOG.md.

## programmer 1.0.3 - 2026-11-03

- programmer 1.0.3: `--diff` finding loss fixed; SEC001, SEC002, STATE001 and RES001 precision fixes. Details in plugins/programmer/CHANGELOG.md.

## marketplace 5.3.2 - 2026-11-03

- marketplace 5.3.2: atlas 16.11.2, armada 2.2.3, programmer 1.0.3.

## atlas 16.11.1 - 2026-11-02

- atlas 16.11.1: inline-edit deny scopes to the payload cwd; omp claude-mem match anchored like the Python recall gate; hooks hardening (fallow probe timeout, eval wrapper, rm root variants, null prompt, non-dict tool_input, crew_worker sleep, nudge on empty DB); atlas_irc, atlas_mux, atlas_resolve, atlas_crew and atlas_doctor fixes; script `--help` and failure exit codes; location-independent tripwire tests. CI: new tests workflow. Details in plugins/atlas/CHANGELOG.md.

## armada 2.2.2 - 2026-11-02

- armada 2.2.2: `discover-brand` reference paths fixed, `mcp/_env/load.py --help`, release zip drops caches and tests. Details in plugins/armada/CHANGELOG.md.

## programmer 1.0.2 - 2026-11-02

- programmer 1.0.2: scanner false-positive and false-negative fixes (BOM files, FN004 depth, SEC001, SEC002, RES001, CFG001, CQS001, STATE001, ERR001, LIT001, WIN001), per-file rule crash reporting, `--write-baseline` exit 2 on parse errors. Details in plugins/programmer/CHANGELOG.md.

## marketplace 5.3.1 - 2026-11-02

- marketplace 5.3.1: atlas 16.11.1, armada 2.2.2, programmer 1.0.2. Root `conftest.py`, strict semver check and skill-count test; tests workflow in CI.

## atlas 16.11.0 - 2026-10-31

- atlas 16.11.0: omp-style TODO and Subagents widgets in Claude Code in both renderers, the status line agents row removed (agents-running.json is no longer written), and a new atlas-doctor display-renderer check.

## atlas 16.10.0 - 2026-10-30

- atlas 16.10.0: Claude Code HUD keeps Subagents visible under a tight prompt slot (root cause: the ladder dropped Subagents before the TODO tree, a no-more rung hid agents silently, and the HUD could get fewer than 2 rows; seen in real Claude Code 2.1.314 sessions), `Research:` style phase grouping, and the omp TODO tree (root cause: omp draws its tree only from its own `todo` tool and the omp prompt also told the lead to write the plan with `atlas_todo.py set`, so a board-only lead showed Subagents but no tree; fix: the prompt names `todo` as the plan record and a fallback tree is drawn from the board). atlas-doctor gains `display-omp-todo` and `display-hud` with `--fix`. The Claude Code status line also shows `agents N running: a, b` (fed by `.atlas/.run/agents-running.json`, written by the mod on change) when the HUD shows fewer agent rows than are running. atlas-doctor `--fix` no longer crashes on memory migration (`migrate_global_to_projects()` now gets `home` and `db_path`). The status line row was checked live at 200x24 in Claude Code 2.1.314; at that height it takes the place of Claude Code's own agent list rows. Evidence: `.atlas/evidence/2026-10-30_display-parity-16.10.0/`.

## atlas 16.9.0 - 2026-10-30

- atlas 16.9.0: fresh-install audit of the Claude Code display against omp. The TODO tree, Subagents block and Mission Control band now match omp (label phases like `[docs]`, plan-only counts 2/11, prefix-free board row, `provider/model`, tool descriptions, omp spacing, lead channel name), and atlas-doctor's `display-todo-tools` now sets `CLAUDE_CODE_ENABLE_TASKS=0` so Claude Code's own checklist stops squeezing Atlas to 6 rows. Evidence: `.atlas/evidence/2026-10-30_display-parity-16.9.0/`.

## atlas 16.8.0 - 2026-10-29

- atlas 16.8.0: Claude Code shows the same TODO tree, Subagents block and Mission Control band as omp (`mod/hud.ts`), the board mirrors `TaskCreate`/`TaskUpdate`, and atlas-doctor gains `display-` checks with `--fix` for the task-tools env flag and the status line. Evidence: `.atlas/evidence/2026-10-29_display-parity-16.8.0/`.

## atlas 16.7.0 - 2026-10-29

- atlas 16.7.0: warm lead. `atlas_warm_lead.py start|send|status|stop` keeps a tmux-hosted Claude Code lead started and idle (recycled after each task by default) and hands it a task as a stream-json line; `send --wait` waits for background agents and returns the last result with a `results` count. Team timing is measured from hand-off to an already-running lead. Notes: [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md). Benchmark: see docs/audits/2026-10-29_atlas-16.7.0-warm-lead.md

## atlas 16.6.0 - 2026-10-29

- atlas 16.6.0: crew trims the critical file and checks earlier. Workers omit stub docstrings (`irc check` restores them), a worker waiting on peers checks its own code early, and `ATLAS_CREW_WORKER_EFFORT` / `ATLAS_CREW_WORKER_MODEL` override the worker effort and model. Against one Claude prompt: 11.8-16.8% of the tokens and 23.0-27.8% of the wall time (the 25% target is met at 30 modules, 52.3 s against 57.0 s; missed at 8 and 18). Notes: [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md); evidence: [audits/2026-10-29_atlas-16.6.0-crew-benchmark.md](audits/2026-10-29_atlas-16.6.0-crew-benchmark.md).

## atlas 16.5.0 - 2026-10-29

- atlas 16.5.0: crew critical path. Critical workers launch first, workers write through a stage dir instead of shell heredocs, the final check is sharded and starts before workers exit, DONE records owned-file digests (hooks skip re-checks, the supervisor skips test files a worker already passed on the same bytes), generation weight comes from spec section size, workers that would only wait are staggered, and `irc check` runs speculatively once the peer files are installed. Against one Claude prompt: 12-17% of the tokens and 24.8-28.2% of the wall time (the 25% target is met at 30 modules, 56.5 s against 57.0 s; missed at 8 and 18). Notes: [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md); evidence: [audits/2026-10-29_atlas-16.5.0-crew-benchmark.md](audits/2026-10-29_atlas-16.5.0-crew-benchmark.md).

## CIPP connector: remote MCP with OAuth client id - 2026-10-28

- The CIPP connector is now a **remote MCP server configured by the instance URL and the app
  registration's OAuth client id**. `plugins/armada/.mcp.json` declares
  `"cipp": { "type": "http", "url": "${user_config.cipp_mcp_url}", "oauth": { "clientId": "${user_config.cipp_client_id}" } }`,
  and the plugin's user config replaces the five old CIPP fields (base URL, API key, tenant ID,
  client ID, client secret) with `cipp_mcp_url` (the instance's `/api/ExecMcp` endpoint) and
  `cipp_client_id` (public client id, working default, no secret). The client id is what makes
  Claude Code use the app registration instead of dynamic client registration. CIPP runs the
  sign-in: the client sends the user to Microsoft, and every call runs with that user's own CIPP
  role. The `oauth.clientId` shape comes from Claude Code's MCP config
  (`claude mcp add --transport http --client-id`); the client-id sign-in was not exercised against
  a live CIPP instance in this change. The live notes below cover dynamic client registration.
- Verified live against the CIPP instance: dynamic client registration at
  `POST /api/PublicMcpRegister` answered 201 with a public client
  (`token_endpoint_auth_method: none`), the PKCE sign-in returned a code, and the token exchange
  issued a Bearer token (`scope=https://<host>/user_impersonation`, refresh token included). Two
  details the instance's own metadata gets wrong, which the connector has to handle: request
  `scope=openid profile offline_access https://<host>/user_impersonation` and **no** `resource`
  parameter (sending the advertised `resource` makes the tenant answer `AADSTS9010010`), and
  register the loopback redirect as `http://localhost:<port>/callback` (`127.0.0.1` is rejected with
  `AADSTS50011`).
- The gateway keeps its own CIPP backend: `catalog/overrides.json` now carries the command, args and
  env prefix for `cipp`, so the connector still reaches the gateway although the plugin entry became
  a remote URL, and `scripts/gen-catalog.mjs` learned to read remote (`type: http`) entries. The
  generated `catalog/catalog.json` is byte-identical to before this change.
- The bundled `mcp_servers/cipp-mcp` server is unchanged and still serves the gateway's REST path.
  Its stored credential is not accepted by this instance, and the MCP endpoint itself answers
  `Access to this CIPP API endpoint is not allowed, the user does not have the required permission`
  after a successful sign-in - the signed-in user needs a CIPP role that covers MCP.

## MCP gateway connector credentials - 2026-10-28

- Every vendor credential the gateway uses is now a **Key Vault reference**, not a
  copy: the 29 vendor secrets live in `gwh-mcp-gateway-kv`, each container secret
  is `{ secretRef: policy-yaml, keyvaultref: https://gwh-mcp-gateway-kv.vault.azure.net/secrets/<name> }`,
  and the container's user-assigned identity `gwh-mcp-gateway-id` holds Key Vault
  Secrets User on the vault. No secret value is stored in the container app
  template, so a template read no longer exposes a credential. The connector env
  vars are UPPER_CASE (`AUVIK_API_KEY`, `THREATLOCKER_ORGANIZATION_ID`, ...) and
  are forwarded by the gateway's prefix allowlist; a lowercase env name is
  dropped silently, which was hit and fixed during this work.
- Live verification through the deployed gateway: a real Entra sign-in issued a
  token (`Bearer`, `expires_in 900`, `scope mcp`) and `tools/list` returned
  **384 tools**, byte-identical across two calls, up from 208 - falcon (4 ->
  145), connectwise (2 -> 49), auvik (2 -> 39) and spanning (2 -> 13) gained
  their full credential sets, and panos (60 -> 0) left with the policy. All six
  of falcon, connectwise, ninjaone, auvik, spanning and threatlocker answer
  "authenticated" through the gateway, the first three returning real data.
  Paylocity exposes 0 tools because its grant is the `hr` role and the test
  user holds `company`/`it`: the role model working as designed. This
  supersedes the "7 of 13 connectors have no credentials" line in the
  broker-mode entry below.
- Four connectors were sourced from 1Password and validated against the vendor
  APIs (HTTP 200): **paylocity**, **threatlocker** (the new API token, shard
  `h`), **auvik** and **spanning**. The values were seeded into
  `gwh-mcp-gateway-kv` and are live in the gateway.
- Two container-wiring gaps were found while making that live and fixed:
  `auvik-api-key` and `spanning-api-token` were in the vault and in
  `~/.config/atlas/atlas.env` but were **not** in the container app's secret
  list or its env list, so both connectors started with no credential
  ("NOT CONFIGURED" / "Missing SPANNING_ADMIN_EMAIL or SPANNING_API_TOKEN")
  even though a valid one existed. A credential in the vault is not a
  credential in the container - the `env` entry is a separate, silent step.
- Still without a usable credential: **knowbe4** and **vanta** (the stored values
  are rejected 401 by the vendor), and **blumira**, **cipp** and **sonicwall**
  (no value found). Their role grants are already in place, so each works as
  soon as a valid value is stored.
- **PAN-OS stays local-only** by decision: `PANOS_HOST` is `REDACTED-internal-ip` on the
  corporate VPN and is unreachable from Azure. The grant was removed by
  regenerating `policy.yaml` from the org's real answers input (the regenerated
  file was byte-identical to the published one except for the single `panos`
  line) and storing it as the `policy-yaml` secret - never by hand-editing the
  generated secret. Custom domain `mcp.henssler.com` is not bound: henssler.com's
  nameservers are not in any reachable subscription, so the gateway answers on its
  Container Apps hostname.
- Runbook: [architecture/mcp-gateway-broker-runbook.md](architecture/mcp-gateway-broker-runbook.md)
  ("Connector credentials (2026-10-28)"). Evidence:
  [../.atlas/evidence/2026-10-28-mcp-gateway-credentials.md](../.atlas/evidence/2026-10-28-mcp-gateway-credentials.md).

## Dynamics connector Entra permissions - 2026-10-28

- The `gwh-dynamics-connector` app registrations now declare the Dataverse delegated resource and are
  reproducible from this repo. Root cause: the two Entra app registrations declared no
  `requiredResourceAccess`, so Entra could never issue the delegated token for the org-scoped Dynamics
  scope and the consent POST was rejected. Both registrations now declare the first-party Dataverse
  app `00000007-0000-0000-c000-000000000000` with scope id
  `78ce3f0f-a1ce-49c2-8cde-64b5c0896db4` (`user_impersonation`) under AllPrincipals admin consent, and
  the stray grants against the Power Pages resource `71234da4-b92f-429d-b8ec-6e62652e50d7` were
  deleted. The fix lives on the Entra app objects, so it survives a container redeploy and is lost only
  if the app registrations are recreated.
- Added `scripts/assert-dynamics-connector-entra-perms.sh` (read-only `--check` by default, idempotent
  `--apply`, exit 0 pass / 1 fail / 2 environment problem) and
  `docs/runbooks/dynamics-connector-entra-permissions.md`. Live run against tenant
  `REDACTED-tenant-id`: 8 PASS rows (4 checks x 2 app registrations), exit 0.
  Verification also caught and fixed three defects: the script and runbook first carried two
  non-existent application ids (Graph 404s both - the real ones are
  `96c7a2a1-7598-48cc-bab6-85dd4c1a4370` and `a53421ea-1768-40a3-b0ac-62e469d386c4`); the
  declared-scope check used a JMESPath form that always returned 0; and `set -e` let az read failures
  escape as exit 3 instead of the documented 2. `.gitignore` gained one line
  (`!scripts/assert-dynamics-connector-entra-perms.sh` allow rule in the Root scripts block) because
  the repo is a deny-by-default allowlist and `/**` ignored the new script.
- The `--apply` path was deliberately not executed against the live tenant: the tenant already
  satisfies the target state. Observed-behaviour evidence:
  `../agent-penny/.atlas/evidence/2026-10-28-entra-perms-check.md`.

## atlas 16.4.1 - 2026-10-28

- atlas 16.4.1: crew fixes. `auto_plan` now orders a worker after the peers its own tests import, and `irc check` restores the stub docstrings a worker's rewrite dropped. Measured against one Claude prompt on 8, 18 and 30 modules: 11-16% of the tokens and 29-33% of the wall time (25% target still missed). Notes: [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md); evidence: [audits/2026-10-28_atlas-16.4.0-crew-benchmark.md](audits/2026-10-28_atlas-16.4.0-crew-benchmark.md).

## MCP gateway broker-mode cutover - 2026-10-28

- The `gwh-mcp-gateway` Container App moved from direct mode (Entra ID as
  the OAuth authorization server) to broker mode: the gateway is now its
  own OAuth 2.1 authorization server (`oidc-provider`), federated to Entra
  as the upstream IdP. The 26 flat per-vendor `<Vendor>.Read`/`<Vendor>.Write`
  app roles (plus an orphaned `TypeSafe` pair) were pruned and replaced
  with 6 named gateway roles (`it`, `compliance`, `accounting`, `hr`,
  `planning`, `company`), each assigned to a real Entra group rather than
  an individual. The Anthropic-only IP allowlist on ingress was removed;
  access control is now Entra sign-in plus the role grant plus the audit
  log. Design: [architecture/enterprise-mcp-gateway.md](architecture/enterprise-mcp-gateway.md);
  historical direct-mode record:
  [architecture/mcp-gateway-design.md](architecture/mcp-gateway-design.md);
  reproduction steps:
  [architecture/mcp-gateway-broker-runbook.md](architecture/mcp-gateway-broker-runbook.md);
  full evidence: `.atlas/findings/2026-10-28_gateway-live-state.md`.
- Two defects found and fixed during the cutover's live verification: the
  consent-form POST was rejected 403 in every real browser because
  `Referrer-Policy: no-referrer` on the consent page made Chrome send
  `Origin: null`, which the CSRF guard refused - fixed by sending
  `Referrer-Policy: same-origin` instead (`src/broker/interactions.ts`);
  and the token endpoint failed closed with `membership_check_unavailable`
  because the Entra group-membership re-check had only the managed
  identity as its Graph token source and that identity holds no Graph
  application permissions - fixed by adding a fallback to the
  application's own client credentials, with a one-shot retry on a
  401/403 from Graph, with fail-closed semantics unchanged
  (`src/broker/entra-membership.ts`, `src/broker/provider.ts`). A third,
  unrelated defect was also fixed: the admin `discover` tool sent
  `Accept: application/json` to Graph's `/$count` endpoint, which only
  speaks `text/plain`, so discovery failed with HTTP 415
  (`src/admin/discover.ts`).
- Verification: a real browser sign-in through Entra SSO against the live
  gateway issued a token (`Bearer`, `expires_in 900`, `scope mcp`, refresh
  token present), `tools/list` returned 208 tools scoped to exactly the
  signed-in user's role grants (zero Paylocity tools), byte-identical
  across two independent sign-ins, and two read-only NinjaOne calls
  succeeded against the real backend. The gateway's test suite: 17 files,
  223 tests, `npx tsc --noEmit` clean. Still open: 7 of 13 connectors
  (auvik, blumira, cipp, falcon, paylocity, spanning, sonicwall) have no
  credentials in Key Vault yet; the `mcp.henssler.com` custom domain
  remains unbound (the gateway answers on its Container Apps hostname).
- The runbook was corrected to the commands that were actually run: the
  admin CLI's discover/plan/provision sequence with the existing app id
  pinned, the real cookie-key generation command, the real
  `az containerapp update --yaml` form, and the real skill reference path.
  Observed-behaviour evidence for the cutover:
  [../.atlas/evidence/2026-10-28-mcp-gateway-broker-mode.md](../.atlas/evidence/2026-10-28-mcp-gateway-broker-mode.md).

## atlas 16.4.0 - 2026-10-28

- atlas 16.4.0: `/atlas:atlas-crew` skill (the crew starts before the lead's first model call), peer interfaces in each worker's context, verified DONE (`irc check`), new-only `irc wait`, a sleep deny, an early exit after a re-verified passing check, and lean worker traffic. Against one Claude prompt: 13-16% of the tokens and 28-30% of the wall time (25% target still missed). Notes: [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md); evidence: [audits/2026-10-28_atlas-16.4.0-crew-benchmark.md](audits/2026-10-28_atlas-16.4.0-crew-benchmark.md).

## atlas 16.3.0 - 2026-10-28

- atlas 16.3.0: crew, a parallel build team on tmux and IRC (one worker per file, file leases, per-worker check gate, lean workers), and a fix for tmux workers inheriting the lead's session id. Benchmark against one Claude prompt: 36-47% of the tokens and 36-37% of the wall time. Notes: [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md); evidence: [audits/2026-10-28_atlas-16.3.0-crew-benchmark.md](audits/2026-10-28_atlas-16.3.0-crew-benchmark.md).

## atlas 16.2.0, armada 2.2.1, marketplace 5.3.0 - 2026-10-27

Release: cuts the work that landed on main after the last bumps, and adds release automation.

- atlas 16.2.0: atlas core mods, including removal of the atlas status-line entries (PR #60). Notes: [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md).
- armada 2.2.1: SonicWall bundle rebuilt after the CodeQL alert 43 error-message fix. Notes: [plugins/armada/CHANGELOG.md](../plugins/armada/CHANGELOG.md).
- marketplace 5.3.0: armada and programmer entries now carry explicit `version` fields.
- Releases: `.github/workflows/release.yml` now publishes a GitHub release `<plugin> <ver>` (tag `<plugin>-v<ver>`) for atlas, armada and programmer. `scripts/check_versions.py`, run by `.github/workflows/version-check.yml` and the atlas contract tests, fails on drift between plugin.json, marketplace.json, CHANGELOGs and the README "Current versions:" line.


### Fixed

- Dependabot: vitest moves to ^4.1.12 (vite 8.3.5, @vitest/mocker 4.1.12, esbuild >= 0.28.1) in `mcp_node/node-sonicwall`, `mcp_node/node-panos`, `mcp_node/node-ninjaone` and `mcp_servers/panos-mcp`; `npm audit` reports 0 in all four. node-sonicwall gets the `esbuild` override the panos packages already carry.
- CodeQL: `atlas_status_segment.py` hashes its cache keys with SHA-256 instead of SHA-1 (old `status-*-<hash>.json` cache files are ignored and rebuild once); node-sonicwall builds its HTTP error message without the `/ +:/` regex; the mcp-gateway test fixture bounds its `\w` match and the broker test's tag check is case-insensitive.

### Repo hygiene

- node_modules links untracked and ignored (12 tracked `node_modules -> node_modules.nosync.noindex` symlinks removed from the index; `.gitignore` now has `**/node_modules`, which also matches a symlink; each package installs a plain `node_modules` with `npm ci`), `plugins/programmer/Books/` and `*.egg-info/` ignored, stale untracked `plugins/atlas/mcp` removed.

## atlas 16.0.1, armada 2.1.0, programmer 1.0.0, marketplace 5.1.0 - 2026-10-27

Release: one merge onto main that adds what main 16.0.0 (ea78927) did not carry.

- programmer 1.0.0: rebuilt as a tested principles checker (20 detected rules, 2 skills, 1 judge agent). Notes: [plugins/programmer/CHANGELOG.md](../plugins/programmer/CHANGELOG.md).
- armada 2.1.0: enterprise mode (`armada-enterprise`), with the harbor plugin folded into `plugins/armada/enterprise/`. The `harbor` marketplace entry is removed.
- atlas 16.0.1: test hermeticity fix for `HOME` under a scratch root. Notes: [plugins/atlas/CHANGELOG.md](../plugins/atlas/CHANGELOG.md).
- Marketplace health check audit: [docs/audits/2026-10-27_marketplace-health/](audits/2026-10-27_marketplace-health/README.md). Its two patches are already applied on this tree.

## mcp-gateway 0.3.1 - 2026-10-27

### Fixed

- Membership check now runs on the sign-in `authorization_code` exchange as well as on refresh, so a disabled user cannot get new tokens through an existing broker session.
- Entra "Revoke sessions" is honored: the check reads `signInSessionsValidFromDateTime` and treats the grant as revoked when it is later than the time the user authenticated upstream (`authTime` on the code or refresh token). A missing value fails closed.
- `provision` and `parsePlan` reject a Graph application permission whose id is not the built-in id for its value, an unknown `adminConsent.consentType`, and a non-GUID `resourceAppId`; the dry run prints the permission id; the resource filter is OData-escaped.
- With `--managed-identity-principal-id` the Graph application permissions go to the managed identity only, not also to the gateway service principal. `Application.Read.All` stays: the role map read needs it.
- `provision --prune` builds its disable and remove role PATCH bodies from the role set after the update PATCH, so one run no longer reverts role edits it just made.
- Refresh evaluates `policy.yaml` against the claims captured at sign-in (stored on the account record as `policyClaims`), replacing only `roles` and `groups` with live Graph answers. Groups from the sign-in `groups` claim are re-checked live too. Having no app role is no longer revoked on its own: the policy decides, and zero gateway roles still revokes. Disabled, deleted, "Revoke sessions" and removal from a group or role still revoke.
- A user's direct app role assignments are read live on every check (`GET /users/{oid}/appRoleAssignments`, filtered to the gateway service principal), so removing one takes effect at the next refresh. Role definitions and group-to-role assignments stay cached for `ENTRA_MEMBERSHIP_CACHE_SECONDS`. Each check makes one more Graph call.
- The shared in-flight Graph token and role map fetches run on their own timeout; one caller's abort or deadline no longer fails the other waiters.
- `ENTRA_GRAPH_BASE_URL`, `ENTRA_AUTHORITY_HOST` and the admin CLI's `GRAPH_BASE_URL` accept only Microsoft cloud hosts (global, US Government, China) and fail startup with the allowed list otherwise. `ENTRA_ALLOW_UNSAFE_HOST=1` / `GRAPH_ALLOW_UNSAFE_HOST=1` lift this for local test fakes and log a warning.
- The gateway logs one startup line for the membership check: off, on fail-closed, or a WARNING when `ENTRA_MEMBERSHIP_FAIL_OPEN=1`.
- `discover` folds user-count buckets and group names smaller than `--min-cell` (default 5, `0` = off) into "other (suppressed)", so counts of 1 do not identify a person.

## mcp-gateway 0.3.0, armada 2.1.0 - 2026-10-27

### Added

- mcp-gateway 0.3.0: admin setup tool (`dist/admin/cli.js`: `discover`, `plan`, `provision`). `plan` turns an org model and answers file into `plan.json` and a gateway `policy.yaml`; `provision` creates the Entra app registration, app roles, group assignments, tenant-wide consent for the delegated scopes and the Graph application permissions the membership check needs (`Application.Read.All`, `GroupMember.Read.All`, `User.Read.All`). Dry run by default, idempotent, `--prune` to remove, `--managed-identity-principal-id` to grant a managed identity too.
- mcp-gateway 0.3.0: refresh-time membership check (`ENTRA_MEMBERSHIP_CHECK=1`, Entra upstream). A refresh re-resolves the user's roles through Graph with the managed identity or the app's client credentials; a disabled user or a user with no role fails with `invalid_grant`. Fail-closed unless `ENTRA_MEMBERSHIP_FAIL_OPEN=1`; audit reasons `membership_revoked` and `membership_check_unavailable`.
- Bicep: the Container App has a system-assigned managed identity (output `gatewayPrincipalId`), and `extraEnv` replaces a built-in variable of the same name.

### Changed

- mcp-gateway: `TOKEN_CLOCK_TOLERANCE_SECONDS` default 60 -> 5.
- harbor is folded into armada 2.1.0 (`plugins/armada/enterprise/`); the `harbor` plugin directory is removed.

## mcp-gateway 0.2.0, armada 2.1.0 - 2026-10-27

### Added

- mcp-gateway 0.2.0: broker mode (`GATEWAY_MODE=broker`) with an OAuth 2.1 authorization server (oidc-provider), upstream OIDC sign-in (Entra, Google, generic), dynamic client registration, the jwt-bearer grant for IdP-signed ID-JAG assertions, and in-memory state (one replica). Default-deny `policy.yaml` by connector and effect class, `mcp-gw.audit/1` audit lines, connector catalog (`catalog/`, `scripts/gen-catalog.mjs`), `scripts/gen-jwks.mjs`. See [mcp_servers/mcp-gateway/README.md](../mcp_servers/mcp-gateway/README.md).
- armada 2.1.0 (enterprise mode, Azure first): `armada-enterprise` skill with setup, policy, audit and connect procedures, Bicep template, saved audit queries, example policy. Google Cloud Terraform kept, not yet supported. See [plugins/armada/CHANGELOG.md](../plugins/armada/CHANGELOG.md).

### Changed

- mcp-gateway Dockerfile copies `catalog/` and `scripts/gen-jwks.mjs` and pins the uv image to 0.9.0. `scripts/acr-build.sh` has no default registry, resource group or subscription; it requires all three.
- Direct mode (Entra) keeps working without env changes.

## 16.0.0 - 2026-10-27

Release: atlas 16.0.0, armada 2.0.0, marketplace 5.0.0. Relative to main 15.2.1 (9c20c37). Consumer migration: [plugins/armada/README.md](plugins/armada/README.md#upgrading-connectors-moved-from-atlas-to-armada).

### BREAKING

- Vendor connectors moved from atlas to armada: `plugins/armada/.mcp.json` and `plugins/armada/mcp/` hold the 13 servers, and armada `plugin.json` carries the 57 connector `userConfig` keys. Tool names change from `mcp__plugin_atlas_<svc>__*` to `mcp__plugin_armada_<svc>__*`. Credentials saved under `atlas@tech-tools` are still read as a fallback; `~/.config/atlas/atlas.env` still works. `connector_credential_watch` stays an atlas hook and fires only when both plugins are installed. Dashboard and control plane resolve armada through `scripts/armada_root.py`.

### Added

- Worker teams: `atlas_mux` claude workers get `--allowedTools` scoped by `tools_profile` (read, edit, exec; `Bash(cmd *)` rules for test runners and read-only git); `--tools-profile` flag on spawn and run-worker. `atlas_panefeed` tolerates non-dict stream events (`permission_denied`).
  - `claude-bg` workers (`_spawn_claude_bg`) now get the same scoped rules: `worker_allow(tools_profile)` is merged into the `--settings` `permissions.allow` list, so a `dontAsk` worker can run its verification commands.
- Shared gate rules in `atlas_scope.py` (`is_target_code`, `is_scratch_path`, `is_verification_command`, ...) used by the tripwire, Stop gate and delegation prewarn.
- `hooks/event_dispatch.py`: one hook process per PreToolUse/PostToolUse event; deny > ask > allow, additionalContext concatenated in order. Measured Pre+Post blocking time per call: Bash 303 ms -> 167 ms, Edit 261 -> 105, Read 182 -> 107.
- `atlas_doctor` recognizes `synced` (claude.ai) and `--plugin-dir` loads and tolerates a missing `installed_plugins.json`.
- `atlas_doctor` `orchestration-wiring` understands the `event_dispatch.py` layout: it accepts either a direct `dispatch_tripwire.py` entry or an `event_dispatch.py` entry whose outer matcher and `BINDINGS` tripwire matcher both cover Agent, Task and Skill. Fixes the false "atlas plugin is unhealthy" warning on the 16.0.0 tree.

### Changed

- Stop completion gate arms when `docs/` exists or `atlas_scope.gates_armed`, sees shell-changed files via the run-start dirty snapshot, and applies the c/d/e/h/f checks only when the run shipped code and `docs/` exists. Test, lint and typecheck commands no longer count as inline work.
- Stop advisories go out as `systemMessage` (no extra turn). Session-start injection names only installed tools (2425 -> 1991 bytes).
- Untrusted-data handling: board messages and recalled memory framed as untrusted, NPI/SSN redaction at ingest, selffix treats finding text as untrusted and holds test-infra edits for review, allowlisted verify command with scrubbed env, locked and quarantining findings ledger.
- ConnectWise: per-request TLS dispatcher, redacted token-exchange errors.

### Fixed

- CLAUDE.md effort-alias claim; connector counts in manifests and docs; `types/index.d.ts` declares `atlas.todoExpanded` so `claude plugin validate plugins/atlas` passes.

### Verified

- Hermetic tests: `ATLAS_*`/`CLAUDE_*` scrubbed in `_test_isolation`, root-safe chmod test, fake plugin registry, path-independent fixtures, omp stubs, deterministic hook-bridge clock; `InstalledParityContract` opt-in via `ATLAS_CHECK_INSTALL_PARITY=1`.

## 15.2.1 - 2026-10-26

### Changed

- Project memories now live in the project: `memory_capture.py` resolves `atlas_paths.project_root(cwd)` and writes user corrections, assumption admissions and improvements to `<root>/.atlas/memory/MEMORY.md` (`atlas_memory.py` `root=` parameter; same cap, lock and archive rotation under `<root>/.atlas/memory/archive/`). Subagent and worktree sessions now attribute to their main project instead of being dropped. `~/.atlas/memory/MEMORY.md` keeps cross-project lessons only. Session start shows the project store first inside the existing 450-char memory budget (`hooks/session_boot_core.py`).
- Findings reach `.atlas/findings/` automatically: a verified or rejected stamp through `scripts/atlas_finding.py` writes or updates one record per finding id (`<YYYY-MM-DD>_<id-slug>.md`, history of prior verdicts kept) and rebuilds `.atlas/findings/INDEX.md`. `atlas_finding.py recent` lists the newest records. Open and needs-evidence verdicts get no file; a write error never fails the stamp.

### Added

- `atlas_memory.migrate_global_to_projects(home, db, apply, only_root)` moves tagged global entries into their project (dry run by default; ambiguous names stay put; remeasure stamps go to the archive; with `only_root` the named project is used directly). `atlas_finding.backfill_findings(root, apply)` writes records for existing terminal findings.
- `atlas_doctor` `project-memory` check: terminal findings without a record and global entries tagged with this project; `--fix` runs both migrations for the current project.

### Verified

- tmux team t4b1d0e (per-member worktrees) built both slices; merged main: scripts suite OK, hooks only `InstalledParityContract` (reinstall); `test_project_memory` 10 OK, doctor/memory/finding modules Ran 220 OK; seeded faults fail the routing, one-file-per-id and only_root tests; real `~/.atlas/memory` unchanged by the suites (md5 before/after).
- Applied to this repo: 414 finding records written to `.atlas/findings/` (34 id-less rows skipped); 12 `tech-tools` entries moved from `~/.atlas/memory/MEMORY.md` to `.atlas/memory/MEMORY.md` (backup `~/.atlas/backups/MEMORY.md.2026-10-26.bak`).

## 15.2.0 - 2026-10-26

Audit and testing proof run: the `atlas-audit` and `atlas-testing` skills were exercised on this tree and fixed where they failed. Nothing is committed yet, so there are no commit SHAs. Evidence and defect table: `docs/audits/2026-10-26_atlas-audit-testing-proof.md`.

### Added

- Skill reference check: `OPTIONAL_EXTERNAL_SKILLS` allowlist (12 names), `_unknown_skill_references` and `test_referenced_skills_exist_or_are_optional_externals` in `plugins/atlas/scripts/test_skill_agent_conformance.py:159,333`, plus detector test `:921`; `Workflow` added to `_KNOWN_CLAUDE_TOOLS` (`:502`).
- `unittest` detection in `plugins/atlas/skills/atlas-testing/scripts/testscope.py` (`detect_unittest`, `TOOL_AREAS` entry `:604`, `command_rows` branch `:1050`): one `python3 -m unittest discover [-s <dir> -p '<pat>']` per test dir, skipped when pytest is detected. Tests: `test_testscope.py:388,402` and `:375` (17 -> 21 tests).
- Live `atlas-testing` write and mutate run: `.atlas/evidence/2026-10-26-atlas-testing-live/` (`report.md`).
- Layout doctor: `plugins/atlas/scripts/doctor_layout.py` and `atlas_doctor` checks `atlas-layout` (stray, nested, `~/.atlas/.run` project files, container), `docs-naming` report, `project-identity` (`--fix` re-points runs and facets after a DB backup) and a `scoring` check (warns on a non-loopback URL, counts 2048-token context errors). SessionStart auto-archives stray `.atlas` dirs limited to the project, never ancestors; containers stay manual. Findings S2-doctor-layout; examination `docs/audits/2026-10-26_atlas-state-examination.md`.
- Per-member tasks: `atlas_mux.py spawn-team --task-file` accepts `## member: <role>[-N]` sections. Finding P1 parity.
- `dispatch_tripwire` denies a second concurrent in-process `atlas:*` dispatch in Claude Code and prints the `spawn-team` command (advisory under `ATLAS_MUX=off`, never on omp).

### Changed

- `plugins/atlas/skills/atlas-audit/SKILL.md` and `references/{output-format,act-on-finding,launch-checklist,synthesis-framework}.md`: graphify is conditional with a git-churn/fan-in fallback; security-review, codeql and quality-playbook have "when installed ... else" fallbacks; literal `atlas_finding.py` verified/rejected commands; hub glob is `docs/audits/*atlas-audit*/hub/manifest.json`, newest by mtime; `allowed-tools` gains AskUserQuestion and Workflow; operating-contract fence added.
- `plugins/atlas/skills/atlas-testing/SKILL.md`, `references/workflow.md`, `types-mutation.md`, `lang-python.md`: unittest stdlib fallback when detection returns `[]`; minimal `[tool.mutmut]` table; uvx interpreter note; subprocess-invisible tests; safe seeded-fault revert; `--root` semantics and mutmut triage.
- Dead skill name `atlas-work` reworded in `plugins/atlas/skills/atlas-plan/SKILL.md` (3 lines) and `references/handoff.md` (1 line).
- Post-install validation (installed 15.1.0, two fresh agents following the skill text): atlas-testing `run` on `plugins/atlas/hooks` ran 1589 tests OK from the testscope-emitted command; atlas-audit act mode, Phase 1 fallback and `build_hub.py` without a graph all worked. Five wording gaps they hit are closed: the Phase 1 churn command is root-scoped (`-- <root>`), N = 20 hot spots and size = `wc -l` are defined, `ctx_callgraph` is marked call-edges-only with serena `find_referencing_symbols` for symbol fan-in (`atlas-audit/SKILL.md:103-107`); the act glob picks the newest `manifest.json` by its mtime (`references/act-on-finding.md:21`, `launch-checklist.md:9`); emitted test commands run from the `--root` directory (`atlas-testing/SKILL.md:43`, `references/workflow.md:86`). Evidence: `.atlas/evidence/2026-10-26-atlas-testing-installed/`.
- Project root: `scripts/atlas_paths.py` `project_root()` is git-first, cuts at the first `.atlas` component, and never treats `$HOME`'s `.atlas` as a root. `atlas_todo`, `atlas_db` (sentinel and `mark_orchestrating`), `atlas_finding`, `docs_drift`, `session_boot_core` and `worker_inbox` delegate to it; `register_project` callers pass the resolved root. Finding S1-root-resolver.
- Docs naming: dated records are `YYYY-MM-DD_slug` (underscore). `--fix` migrates hyphen-dated names and rewrites references; `docs/meetings` and `docs/handoffs` are dated dirs; loose `docs/` root files route by keyword into dated folders, keywordless ones go to `docs/architecture/` undated; embedded US dates (9.3.26) are parsed; canonical root files are exempt. Finding S3-docs-underscore.
- TypeSafe scoring: a base or full `/v1/systemone` URL both work; a local Ollama tag against a hosted URL is refused before any request; the knob text states hosted scoring is a third-party disclosure; `ATLAS_TYPESAFE_URL` is `http://127.0.0.1:11434` on this machine. Missing-formatter skips no longer write friction or hook faults (once per formatter and project per day to `~/.atlas/formatter_missing.json`). Finding S5-typesafe-url.
- Mux is on by default: `atlas_mux.py` uses tmux when installed, `ATLAS_MUX=off` disables it (`scripts/atlas_mux.py:586`). Docs that called `ATLAS_MUX=tmux` required were corrected in `plugins/atlas/omp/README.md:29`, `plugins/atlas/skills/atlas-orchestrate/references/subagent-kit.md:234-236`, `docs/reference/atlas-reference.md`, `docs/architecture/atlas-colony.md` and `atlas-workboard.md`.
- `atlas_resolve.py` prints one JSON object on every error path.
- P2 todo board: `atlas_todo` carry-expiry no longer archives live-session items or items updated in the last 2 h (`scripts/atlas_todo.py` `_CARRY_FRESH_S`); `rotate_archive` moves items archived over 7 days (`_ARCHIVE_AGE_S`) to `.atlas/.run/archive/todos-<YYYY-MM>.jsonl`; `list` hides archived items unless `--all`.
- P2 phase tree: roman-numbered phase headings with done/total and nested items in `plugins/atlas/mod/todo-panel.tsx` and `plugins/atlas/omp/todo-panel.ts`, both tested against one fixture (`plugins/atlas/contracts/todo-tree-fixture.ts`). The omp native todo is copied into the board.
- P2 empty-board nudge: `hooks/todo_capture.py` `_nudge_if_board_empty` prints one advisory per session when an `atlas:*` worker is dispatched onto a board with no item for the session. `hooks/hooks.json` PostToolUse matcher is now `TodoWrite|Agent|Task|Bash` (measured 36 ms per Bash call).
- P5 quiet mode: `ATLAS_QUIET` (default on, `ATLAS_QUIET=off` restores old output). `hooks/nudge.py:93` stays silent unless the turn changed non-docs files; `hooks/worker_inbox.py` keeps acknowledgement and progress board notes (`_is_ping`) off the transcript; the inline-op counter in `hooks/dispatch_tripwire_core.py` no longer counts `.atlas/.run/briefs/` or scratchpad writes (`_is_brief_or_scratch`).
- P3 status segment: `scripts/atlas_status_segment.py`, used by the Claude statusline (`scripts/atlas_statusline.py`) and `omp/usage-statusline.ts`, shows phase n/m, live workers, gates, last verified age and scoring ok/stale/error (cold 0.41 ms, cached 0.04 ms). Tests: `scripts/test_atlas_status_segment.py`, `omp/usage-statusline.test.ts`.
- `spawn-team` gives each edit-role member (`implementer`, `test-engineer`, `docs-curator`) its own worktree `.claude/worktrees/atlas-<team>-<member>` on branch `atlas/<team>/<member>`; verifier and explorer stay in the main root; `reap` lists the worktrees (`scripts/atlas_mux.py`). `split_member_tasks` now resolves a bare role section to the first unclaimed member of that role.
- Completion gate condition (m) exempts `atlas_mux` workers (`ATLAS_WORKER_NAME` set, `hooks/completion_gate_core.py`).
- Dispatch tripwire keeps the slot for background Agent launches (`run_in_background`) and treats nan or inf `ATLAS_BURST_SECS` as the 10 s default (`hooks/dispatch_tripwire_core.py:496-500`).
- `lint_docs_names.py` also rewrites `.template` and `.example` files and prints a stderr line for each failed write instead of skipping silently. `.env.template` now points at `docs/architecture/atlas-turn-scoring.md` and says scoring is local by default.

### Fixed

- `plugins/atlas/scripts/test_atlas_control.py:67-76` and `test_typesafe_client.py:47`: `setUp` scrubs `ATLAS_*` env, so the three baseline failures (two `TestBehaviorKnobs` precedence tests, `test_retries_429_then_succeeds`) pass under Claude Code settings env (`ATLAS_TRIPWIRE_THRESHOLD=4`, `ATLAS_TYPESAFE_MODEL=tev1:4b`). Finding P6-env-scrub stamped verified.
- Incident: a doctor test run touched real paths before its guards existed. It archived 12 stray `.atlas` dirs in this repo (kept under `.atlas/archive/`), and `~/MEGA/Projects/.atlas` (old research-platform runtime state) was lost. Guards and isolation tests now prevent this (`doctor_layout.py`, project-limited auto-archive). Detail: `docs/audits/2026-10-26_atlas-state-examination.md`.

### Verified

- P4 band parity: `plugins/atlas/contracts/band-fixture.ts` and `contracts/band-golden.ts` hold one state and its 7 expected rows at 120 columns; `mod/band-golden.test.ts` and `omp/mission-panel-golden.test.ts` both render it. Renderers aligned to the golden rows: omp title mark and separators plus `wave N`, Claude title gate count, Claude RUN/THINK/START lane chips, omp lane geometry at 120+ columns and absolute sparkline steps. A seeded separator change fails only the edited harness. Results on main: `claude plugin test plugins/atlas` mod tests all pass (including band-golden); omp `bun test` 491 pass, 1 fail (pre-existing bridge tripwire test). Not unified: START lane text ("working" in omp, "starting" in Claude) and layouts below 120 columns.
- Parity round: tmux team t5c2996 (2 implementers + verifier, transport tmux) ran P2+P5 and P3; finding P1-verify verified by atlas:verifier. Suites after cleanup: hooks Ran 1610 with only the two InstalledParityContract failures (clear on plugin reinstall); scripts Ran 2337 OK; omp `bun test` 490 pass, 1 fail (bridge tripwire test, also failing on the prior commit).
- Baseline before changes: hooks Ran 1589 OK (skipped=3); scripts Ran 2255, FAILED (failures=3, the env leak above); omp `bun test` 486 pass; dashboard_ui `bun test` 154 pass.
- Final suites after the change (lead-run, same tree): hooks `Ran 1589 tests ... OK (skipped=3)`, exit 0; scripts `Ran 2257 tests`, exit 0, zero FAIL or ERROR lines; `test_skill_agent_conformance` Ran 40 OK; `test_testscope` Ran 21 OK.
- Findings stamped verified: P1-audit-skill, P2-skill-refs-test, P3-testscope-unittest, P4-testing-live, P5-testing-docs, P6-env-scrub.

- Shipped-work suites: scripts `Ran 2305 ... OK`; hooks `Ran 1591`, only `InstalledParityContract` fails (clears on reinstall); omp `bun test` 486 pass; mod tests pass under `claude plugin test plugins/atlas` (0 mod failures).
- Findings stamped verified: S1-root-resolver, S2-doctor-layout, S3-docs-underscore, S5-typesafe-url (`.atlas/.run/findings.json`).
## 15.2.0 (part 1) - 2026-10-23

- Dashboard battery cost: `ATLAS_DASHBOARD` now defaults to `off` (knob in `scripts/atlas_control.py`, hook default in `hooks/session_boot_core.py`), and the UI loops in `terminal.js`, `activity.js`, `api.js` (polling plus the SSE stream) and `agents-store.js` (projects timer) skip work while the tab is hidden and resume on `visibilitychange`. Tests: `scripts/test_dashboard_battery.py`.

Twelve changes from the 2026-10-23 proposal landed on main after `c06754b6`. Per-item evidence: `docs/audits/2026-10-23_atlas-proposal-evidence.md`. This file is the current changelog (its top section is the unreleased 15.1.0 work); `plugins/atlas/CHANGELOG.md` was not edited because its top entry, 15.1.0, is already dated.

### Added

- Owner tokens for board notes (`6412d17f`, delivery `f4c56642`): secret `.atlas/.run/owner-token.secret` (0600), markers `.atlas/.run/owner-tokens/<name>`, HMAC-SHA256 token, `note --owner-token` or `ATLAS_OWNER_TOKEN`; `owner_token_required` and `owner_token_invalid` exit 1. Tests: `scripts/test_atlas_channels.py:539` (`OwnerTokens`), `scripts/test_atlas_mux.py:3129` (`OwnerTokenDeliveryTests`).
- `friction_events` columns `role`, `gate_letter`, `tool_name`, schema version 2 (`6fd53a03`); writers `gate_block`, `gate_block_loop`, `dispatch_denied`, `orchestration_flag_arm_failed`, `formatter_skipped` fill them (`1693e1cd`, `26041b77`). Test: `scripts/test_atlas_db.py:1220`.
- `doctor --mine` prints a `gate_block` spike line (`e9ad1349`). Test: `scripts/test_atlas_doctor.py:2450`.
- `doctor --fix` appends the atlas-tooling block to an existing `AGENTS.md` (`d9974d07`). Test: `scripts/test_atlas_doctor.py:2279`.
- herdr seats support `atlas_seats.capture` via `pane.read` (`73f4baae`); the dashboard herd capture no longer returns 501 under herdr. Test: `scripts/test_atlas_seats.py:117`.

### Changed

- Completion gate counts evidence under `.atlas/evidence/` at any depth (`728273d5`). Tests: `hooks/test_completion_gate.py:1215`.
- Live panefeed repaints at most every 0.1 s (`c80c54c6`). Test: `scripts/test_atlas_panefeed.py:327`.
- tmux team layout is width-gated for 3 or more workers (`2eed40ef`). Test: `scripts/test_atlas_mux.py:2708`.
- Dashboard project selector drops marker-less directories (`254ab55e`). Test: `scripts/test_atlas_dashboard.py:1476`.
- All 39 skill descriptions carry a literal "Use when" (`7ccdfb03`; 19 lacked it). Test: `scripts/test_skill_agent_conformance.py:713`.

### Verified

- Final suites on main `f85d6f3e`: hooks Ran 1589 OK (skipped=3); scripts Ran 2248, FAILED (failures=3), the same 3 tests that failed at `c06754b6` (two `test_atlas_control` `TestBehaviorKnobs`, one `test_typesafe_client` `test_retries_429_then_succeeds`).

## 15.1.0 (2026-10-22, unreleased)

### Added

- Settings page as five tabs (Dashboard, Behavior, Models, Integrations, Agents) replacing the 13-category sidebar; `#/settings?tab=<slug>`, legacy `?cat=` mapped. Plan: `docs/plans/2026-10-22_settings-tabs-plan.md`.
- `plugins/atlas/scripts/atlas_env.py` `apply_store_env()` at the top of all 17 hook entry points (`plugins/atlas/hooks/hooks.json`): the settings store overrides the session-start environment, so every knob applies on the next hook run.
- 66 typed knobs in seven groups (`plugins/atlas/scripts/atlas_control.py`); `GET /api/behavior` shape `groups, advanced, paths, hidden, note`; `POST` of `ATLAS_HOME`, `ATLAS_DB` or `ATLAS_DASHBOARD_PORT` returns 400 `read_only`.

### Changed

- omp extension knobs `ATLAS_STOP_BRIDGE`, `ATLAS_INGEST`, `ATLAS_STYLE`, `ATLAS_LEAN_SHELL`, `ATLAS_MANDATES`, `ATLAS_GATES`, `ATLAS_CHANNELS`, `ATLAS_TRIPWIRE_HARD` and `ATLAS_GATE` now go through `atlasKnob()` (`plugins/atlas/omp/knobs.ts`), which re-reads the Atlas store on every call; a dashboard save applies to a running omp on its next use. Not routed: `ATLAS_STATUSLINE`, `ATLAS_WORKER_SCHEMA`, `ATLAS_TODO_EXPANDED`. The output style block stays frozen per session. Tests: `style.test.ts`, `shell-route.test.ts`, `stop-bridge.test.ts`.

### Fixed

- Toggles `ATLAS_GATE`, `ATLAS_HOOK_BRIDGE` and `ATLAS_ADVISOR_GATE` were dead on the Settings page (empty on value, so a click sent no request). The catalog now uses on="on", off="off", default="on", and `isOn()` treats unset as on when the default equals the on value. Tests: `test_no_toggle_has_an_empty_or_ambiguous_on_value`, two in `settings.test.js`; verified on the live dashboard.
- Number rows saved with Enter no longer show "unchanged"; text rows save on blur; a no-op commit keeps a verified status.

### Removed

- Integrations inventory panel and the Advanced category.

### Verified

- Settings tabs layout was user-approved and checked in a real browser at 1024 and 1440 columns (`docs/plans/2026-10-22_settings-tabs-plan.md`); moved from ROADMAP 2026-10-27.

## 15.0.1 (2026-10-22, unreleased)

### Removed

- The 14.0.0 rework and the 15.0.0 Command Center are withdrawn. The dashboard code under `plugins/atlas/scripts`, `hooks/test_atlas_contract.py` and `agents/ui-runtime-tester.md` is restored from 13.0.0 (commit `5aa2c48f`); the 14.0.0 and 15.0.0 entries below are history only.
- Design notes `docs/architecture/command-center-redesign.md` and `docs/plans/2026-10-22-command-center-v15-*.md` are kept and marked withdrawn.

## 15.0.0 (2026-10-22, unreleased)

### Added

- Command Center v15 (band and rail), commits `6a3055d1..4a8d5593` on main. Six routes: Run, Agents, Board, Channels, Health, Settings (`plugins/atlas/scripts/dashboard_ui/js/router.js`, `pages/run.js`). The shell is a band (title row, chevron phase rail, live counts; `js/band.js`) over a seats rail, a channel feed with a steer bar and a right column of needs-you, gates chips and a last-7-days table.
- Steer bar posts to `POST /api/v2/channels` with the text in field `body` (`js/steer.js`); a 409 now shows the server reason, not the raw code (`bddead4b`).
- `GET /api/v2/gates?project=<abs root>|session=<id>` (token required, read-only): `plugins/atlas/scripts/atlas_dash_gates.py`, registered in `atlas_dashboard.py:1972,2006`. Lines are `{id,label,ok,detail,fix}`. Test: `plugins/atlas/scripts/test_atlas_dash_gates.py`.
- Keys `1 2 3 f i m h Escape` (`RUN_KEYMAP_IDS`, `pages/run.js:123`) and `/` for the command palette (`js/keys.js`, `js/palette.js`, `js/app.js`). Nine palette commands: Go to each of the six routes, Steer lead, Hold selected seat, Toggle theme. Modifier chords are ignored (`5b88ca74`); typing in an input or `.xterm` blocks every key except Escape.
- Glyph and role tables `js/glyph-table.js`, pinned to `plugins/atlas/mod/theme.ts` by `test_dashboard_glyphs_match_theme_ts` in `plugins/atlas/hooks/test_atlas_contract.py`.
- Shared region states (loading, empty, error with Retry): `js/region-state.js`, `js/region.js`.

### Changed

- Old hashes redirect: `#/overview` to `#/run`, `#/activity` to `#/channels`, `#/improve` to `#/health`, `#/projects` to `#/settings`, `#/colony` to `#/agents`, `#/terminal` to `#/agents?tab=terminal` (`js/router.js:7-12,30-31`). Replaces the v14 sidebar shell and nine pages.
- Tokens come from `BRAND` in `plugins/atlas/mod/contract.ts:103` (`dashboard_ui/css/tokens.css`); `dashboard_ui/design/contrast.py` is restored and is the contrast gate (`ac86d7fb`). Vendored Geist fonts are kept (`dashboard_ui/fonts/`).
- Agents, Board, Channels, Health and Settings restyled onto the band shell (`f3052302`). Settings keeps all 214 controls: 214 before and 214 after with identical id/label/tag lists (`.atlas/evidence/2026-10-22-T8-receipt.md:23`).
- Fallow suppressions and baselines refreshed (`767b0cee`, `899ea19f`).

### Removed

- The v14 sidebar, the Overview, Activity, Improve and Projects pages as routes (their hashes redirect).

### Fixed

- Band count dots, svg mark and live dot (`bb477c06`); steer error message and band owner guard (`bddead4b`).

### Known

- Band shows project, branch and lead, no wave number. Phase n/m is not wired: `app.js:49-50` and `run-data.js:37` pass `n: null, m: null` and the header is null. See ROADMAP "Command Center v15 follow-ups".

Verified: findings T1..T8 and `cc15-wave-a` in `.atlas/.run/findings.json`; reviews `.atlas/evidence/2026-10-22-T1-review.md` through `T8-review.md` (plus `T3-rereview-r1`, `T6-rereview-r1`, `T7a-rereview-r1`); receipts `2026-10-22-T*-receipt.md`. Design: `docs/plans/2026-10-22_command-center-v15-design.md`; plan: `docs/plans/2026-10-22_command-center-v15-plan.md`. Tasks 9 (version bump) and 10 (runtime acceptance) are not done.

## 14.0.0 (2026-10-22, unreleased)

### Added

- Command Center v14 redesign. `dashboard_ui/` rebuilt as a sidebar shell with nine flat pages (Overview, Agents, Board, Channels, Activity, Health, Improve, Projects, Settings), Geist fonts, component kit `js/ui.js`, and a terminal in the Agents drawer (`POST /api/v2/term/ticket` then `ws?ticket=`). Settings: every `ATLAS_*` key has a row (20 new `_AD` rows in `scripts/atlas_control.py`), typed controls, and `behavior_state()` returns `current`, `live`, `editable`, `read_only_reason`. Breaking: Colony and Terminal pages and the lenses are removed; `#/colony`, `#/terminal`, `#/herd`, `#/work`, `#/irc` redirect. Narrative and Known items: `plugins/atlas/CHANGELOG.md` 14.0.0; contract: `docs/architecture/command-center-redesign.md`. Test: `scripts/test_atlas_control_settings.py`.

## 13.0.0 (2026-10-22, unreleased)

### Added

- Command Center overhaul. Terminal is a seat grid of real terminals (`GET /api/v2/term/seats`, shell and TUI seats, single-use `POST /api/v2/term/ticket` then `ws?ticket=`, `ATLAS_TERM_IDLE_S` idle close); Settings is one category at a time with `kind options range effect applies scope layers` on every knob, verified saves (`{ok,key,wanted,layers[],applies}`), writable shell-scope rows (claude settings `env`, omp `config.yml` `env`, `~/.atlas/env.sh` plus one guarded `~/.zshenv` line) and an Ollama model picker (`/api/v2/ollama/*`); Agents has Roster, Supervise and Board lenses with `#/colony`, `#/board`, `#/supervise` as aliases, one send path and Channels on the SSE `irc` event. Also: tmux is the default worker transport; automatic GitHub release per atlas version. Breaking: Terminal semantics (`atlas_tui` is one TUI seat), `token=` ws auth deprecated. Narrative, verdict lines and Known items: `plugins/atlas/CHANGELOG.md` 13.0.0; plan: `docs/plans/2026-10-22_command-center-overhaul.md`. Verified: findings W1-*, W2-*, W3-*, `transport-default`, `releases` in `.atlas/.run/findings.json`; runtime reports `.atlas/.run/cc-w1-runtime.md`, `cc-w2-runtime.md`, `cc-w3-runtime.md`. Open: see ROADMAP "Command Center next".
- Live-UI checks are headless only. `agents/ui-runtime-tester.md` and `atlas-orchestrate/references/tool-routing.md` forbid headed browser windows (Playwright MCP via `PLAYWRIGHT_MCP_HEADLESS=1`, chrome-devtools-mcp via `--headless`; a headed-only driver reports `[unverified: no headless browser]`). Root `.prettierignore` keeps the `format_after_edit` hook off markdown so agent frontmatter stays single-line for `test_atlas_contract`. Verified: `test_atlas_contract` Ran 110 OK; findings `headless-browser-rule`, `headless-rule-reapply`; evidence `.atlas/evidence/headless-rule-contract-test.txt`.

## 12.8.0 (2026-10-22, unreleased)

### Added

- Atlas statusline. omp: `plugins/atlas/omp/usage-statusline.ts` registered from the extension (off with `ATLAS_STATUSLINE=off`; skipped when a personal copy exists). Claude Code: `plugins/atlas/scripts/atlas_statusline.py` with `install`/`uninstall`; both read `~/.omp/agent/usage-statusline.json`. Claude Code omits the critter lane, tok/s, tools, runs, multi-provider rows and the pi-lens merge. `omp/tsconfig.json` gains pi-catalog and pi-tui paths. Narrative, field mapping and smoke render: `plugins/atlas/CHANGELOG.md` 12.8.0; plan: `docs/plans/2026-10-22_atlas-statusline.md`. Verified: `test_atlas_statusline.py` Ran 7 OK; `bun test` in `plugins/atlas/omp` 476 pass 0 fail; the two tsc errors (`index.ts:760`, `mission-panel.ts:11`) are unchanged from baseline.

## 12.7.0 (2026-10-21)

### Added

- SonicWall connector `sonicwall` (SonicOS 7.x REST). 41 tools: 29 read, 11 mutating (`DESTRUCTIVE:` prefixed) and 1 unprefixed mutating, `sonicwall_request`. Client `mcp_node/node-sonicwall` (19 vitest tests), server `mcp_servers/sonicwall-mcp` (inventory `sonicos-endpoints.json`, 2877 rows; boot probe), bundle `plugins/atlas/mcp/sonicwall/server.mjs` (1,019,315 bytes), six `SONICWALL_*` userConfig keys wired in `plugins/atlas/.mcp.json` and `plugin.json`. Narrative, decisions and verification: `plugins/atlas/CHANGELOG.md` 12.7.0; contract: `docs/architecture/sonicwall-connector-design.md`. Evidence: `.atlas/evidence/2026-10-21-S3-sonicwall-merged-verify.md` (findings S2-U1..U4 and S3-sonicwall verified). Live hardware validation NOT performed.

## 12.6.0 (2026-10-20)

Cost tiering, the Atlas Colony workspace TUI, a single-sourced status header, context cuts and the codex contract block (summary of `plugins/atlas/CHANGELOG.md` 12.6.0; the installed-parity test stays red until the plugin is reinstalled).

### Added

- Atlas Colony workspace TUI (SESSIONS, CHANNEL, PEEK, STEER): plan `docs/plans/2026-10-20_atlas-colony-tui.md`, goldens in `plugins/atlas/scripts/fixtures/golden/`, docs in `docs/architecture/atlas-colony.md`. Moved here from ROADMAP; evidence: `plugins/atlas/CHANGELOG.md` 12.6.0.

### Changed

- Cost tiering (agent `model`/`effort`/`tier_allow`, resolver emits model, tripwire tier accept), status header single-sourced, context budget cuts, dashboard error visibility (stale-data banner, reaper health). Moved here from ROADMAP; evidence: `plugins/atlas/CHANGELOG.md` 12.6.0 and the `ContextBudget` contract tests.

## 12.5.13 (2026-10-19)

### Fixed

- Session start only opens a lead channel in existing atlas projects; the scripts and hooks test suites are green again. Details in `plugins/atlas/CHANGELOG.md`.

## 12.5.12 (2026-10-19)

### Fixed

- Session start no longer creates `.atlas/` in non-project directories (`channel-open --only-project`).

## 12.5.11 (2026-10-19)

### Fixed

- omp sessions that outlive a plugin upgrade keep running atlas hooks (the omp extension resolves the install at call time and falls back to the newest one), so a new session again replaces a stale dashboard; your live session appears in the TUI at session start; stop/msg fixes across projects. Details in `plugins/atlas/CHANGELOG.md`.

## 12.5.10 (2026-10-19)

### Fixed

- Dashboard on :7421 self-heals when a plugin upgrade deletes its install dir (it showed `ui_missing` for hours); `--launch` restarts a stale `atlas-tui` session instead of reusing it.

### Changed

- Command Center TUI modelled on the OpenRig team workspace: seats in the tree, a WALL of every seat's live output, an agent detail page with communication, and attach/kill for atlas-mux sessions. Details in `plugins/atlas/CHANGELOG.md` and `docs/architecture/atlas-colony.md`.

## 12.5.9 (2026-10-19)

### Changed

- Command Center TUI is actionable: single-click rows, clickable `[ msg ]` / `[ view ]` / `[ term ]` / `[ stop ]` / `[ msg all ]` buttons with key equivalents, and a seat view that shows the in-process subagent's own transcript (omp and Claude Code) instead of "no tmux pane". Details in `plugins/atlas/CHANGELOG.md` and `docs/architecture/atlas-colony.md`.

## 12.5.8 (2026-10-19)

### Fixed

- `/atlas-tui` works from omp, Claude Code and Codex, not only from tmux: omp gets a `/atlas-tui` command that runs the TUI in the omp terminal, the skill no longer depends on `${CLAUDE_PLUGIN_ROOT}`, `--launch` opens a visible terminal window, and in-process subagent colonies show as live with their harness and member names. The omp extension now finds the newest atlas install after an upgrade, so running sessions keep registering subagents. Details in `plugins/atlas/CHANGELOG.md` and `docs/architecture/atlas-colony.md`; commit `8449a9cd`.

## 12.5.7 (2026-10-19)

### Fixed

- Release of already-committed but unpushed fixes so installs pick them up: cached colony snapshot for `/api/v2/term/snapshot` (`90482b17`), stable dashboard version after upgrade and finished-colony grace without `ended_at` (`c7192521`), and the completion gate's non-strict payload readability probe (`plugins/atlas/hooks/completion_gate_core.py`, test `test_payload_guards`). Version bumped in `plugins/atlas/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`; pushed as `1fdf90b9`.

## 12.5.0 (2026-10-16)

### Added

- Atlas Colony terminal workspace (Command Center `#/terminal`): a live tmux card grid of every colony worker; Enlarge opens an interactive attach over a websocket PTY (`scripts/atlas_dash_term.py`, `js/pages/terminal.js`, vendored xterm.js + fit addon under `dashboard_ui/vendor/xterm/`).
- Atlas Command Center TUI, `/atlas-tui` (`scripts/atlas_tui.py`, `skills/atlas-tui/`), on a shared colony model (`scripts/atlas_colony_model.py`) that the dashboard also reads.
- Codex worker harness in `atlas_mux.py` / `atlas_panefeed.py` (stream fixture `scripts/fixtures/codex_stream.jsonl`).

### Changed

- tmux is the default colony transport whenever it is installed (session `atlas-<run>`, one window per worker); `claude-bg` is only the fallback and `ATLAS_COLONY_TRANSPORT=herdr|tmux|claude-bg` still forces one.
- Removed the herdr Terminal iframe page (`js/pages/herdr.js`); the Terminal page is the native tmux workspace.

## Release detail for atlas 17.30.2 and armada 2.5.0 - 2026-11-18

### Security

- Security: gateway mode (`AUTH_MODE=gateway`) in the connectwise-manage and threatlocker MCP servers kept each request's header credentials in `process.env` and never cleared them, so a later request with no headers, or a concurrent one, ran with the previous caller's credentials (CodeQL alerts 61 and 62, `js/user-controlled-bypass`). Credentials now live only in a per-request `AsyncLocalStorage` context, the same design as auvik-mcp and knowbe4-mcp, and `process.env` is never written from a request. Stdio and env-configured mode read env as before. New tests per server prove a request without headers does not see the previous request's credentials. Versions: connectwise-manage-mcp 1.5.5, threatlocker-mcp 1.5.2; armada bundles rebuilt.

- Removed: Blumira connector (deprecated): blumira-mcp, node-blumira, armada bundle and references.
- CodeQL triage, 2026-11-18: 44 alerts fixed in code; 54 dismissed on GitHub (false positive, used in tests, won't fix), each with its reason as the dismissal comment. The per-alert verdicts are in `.atlas/.run/codeql/*.verdicts.tsv`. A verifier checked the 16 security-sensitive reasons and refuted alerts 61/62 (blumira gateway credential reuse); those two closed when Blumira was removed in d2185df9. Alert 162 (a test-only regex in `telemetry/server/test/summary.test.js:105`) was dismissed as used in tests. Open alerts after this pass: 0 CodeQL, 0 Dependabot.
- Dependabot, second pass (81 alerts): every MCP server lockfile `hono`→4.13.19 and `@hono/node-server`→2.1.9 (lockfile-only, no version bumps); telemetry/server `zod`→4.6.7 through a yarn `resolutions` pin (`@vercel/blob` pins 4.1.11 exactly); node-spanning `minimatch`→11.0.9 for `@typescript-eslint/typescript-estree` through an npm `overrides` entry; armada bundles rebuilt under Node 22.
- CI trim: removed the `atlas-mod-gate-latest` job, the weekly `schedule:` triggers in `tests.yml` and `armada-bundles.yml`, and `version-check.yml` (`tests` runs `scripts/check_versions.py` on PRs and pushes; `full` now runs it too).
- CodeQL vendor-area remediation: ninjaone-mcp `oauth/browser.ts` only opens http(s) URLs and uses `rundll32` instead of `cmd /c start` on Windows; armada `_env/load.mjs` and `scripts/rebuild_armada_bundles.mjs` drop exists-then-use races (open+fstat, ENOENT handling); test-only fixes: mcp-gateway `admin-helpers.ts` uses dirent types, telemetry `summary.test.js` script regex is case-insensitive. PAN-OS/SonicWall TLS-off paths stay opt-in (`*_VERIFY_TLS=false`, default verify ON).
- Dependabot remediation (all 120 open alerts). Runtime: falcon `pyjwt` 2.13.0→2.15.1, `anyio` 4.9.0→4.15.1, `urllib3` 2.7.0→2.8.0; node-auvik `axios` 1.18.1→1.20.0; node-panos `fast-xml-parser` 4.5.7→5.11.2 (major, parser options unchanged, leading-zero strings preserved); every MCP server `qs`→6.16.1, `@hono/node-server`→1.19.17/2.1.5 (the SDK accepts `^1.19.9 || ^2.0.5`), auvik/panos `find-my-way`→9.10.0. Dev: `vitest`/`@vitest/mocker`→4.1.11+, `postcss`→8.5.30, `js-yaml`→4.3.2/3.15.2, `browserslist`, `esbuild`, `baseline-browser-mapping`.
- Patch-bumped (package.json = manifest.json): auvik-mcp 0.4.3, blumira-mcp 1.1.6, cipp-mcp 0.2.5, connectwise-manage-mcp 1.5.4, kaseya-spanning-backup-mcp 1.1.4, knowbe4-mcp 1.1.3, ninjaone-mcp 1.8.3, panos-mcp 0.2.1, paylocity-mcp 0.1.5, threatlocker-mcp 1.5.1, vanta-mcp 0.2.4; node libs auvik 1.0.2, blumira 1.0.3, panos 1.0.1, paylocity 1.0.2, spanning 1.0.3, threatlocker 1.2.1, vanta 1.0.1. `.mcpb` packs and `plugins/atlas/mcp/<svc>/server.mjs` bundles rebuilt; `node test-mcp-tools.mjs` PASS for all 12 connectors.
- No upstream fix, removed from the tree instead: `node-forge` 1.4.0 came only from the `@anthropic-ai/mcpb` devDependency in blumira-mcp and cipp-mcp, which is dropped (the pack scripts already run `npx --yes @anthropic-ai/mcpb`, like the other servers; blumira `validate:mcpb` now does too). `sprintf-js` came from `argparse@1` under jest→istanbul→`js-yaml@3`; cipp-mcp overrides `argparse` to `^2.0.1` (js-yaml 3 needs argparse only for its CLI, never its library). Both trees verified clean; cipp jest 31/31, blumira vitest 19/19, both packs and boot tests pass.
- Lockfiles regenerated with npm 11: npm 10.9.8 crashes (`reading 'edgesOut'`) on the vitest 4.1.11 peer set. node-blumira `vitest.config.ts` now excludes `node_modules.nosync.noindex`.
- `mcp_servers/*/scripts/pack-mcpb.js` (all 11 copies): staging now drops in-root paths that `package-lock.json` marks `dev: true`, because `npm ls --omit=dev` misreports dev packages as production when `node_modules` is a symlink to `node_modules.nosync.noindex`. `tsup` moved to `devDependencies` in ninjaone-mcp, knowbe4-mcp and connectwise-manage-mcp. The `.mcpb` packs that had been shipping vitest, rollup, typescript and eslint (16 to 34 MB) are now 2.5 to 3.4 MB.
- CodeQL (vendor MCP layer): spanning/paylocity trailing-slash stripping is now a linear scan, not a backtracking regex (js/polynomial-redos); panos-mcp logger redacts credential-named context keys, auvik probe script no longer prints env values, falcon `base.py` debug log lists parameter keys only (clear-text-logging); `_shared` and cipp test URL assertions anchor the host (incomplete-url-substring-sanitization). PAN-OS `verifyTls` and ConnectWise `CW_MANAGE_REJECT_UNAUTHORIZED` stay explicit opt-ins that default to verify (dismissed won't fix). Bumped kaseya-spanning-backup-mcp 1.1.5, paylocity-mcp 0.1.6, panos-mcp 0.2.2, node-spanning 1.0.4, node-paylocity 1.0.3; packs and bundles rebuilt.

### Fixed

- Agents tab: `joinAgents` joins on the store's real shape: the store reads `/api/v2/projects`, whose rows carry `root`. `root_path` (the `/api/projects` shape) is now also accepted defensively. The live join gives lead panes their project's open items.
- Completion gate (m): shell dirt that another session's `tool_calls` (any `is_sidechain`) wrote after this run's start is no longer blamed on this session, so a second session sharing the worktree no longer trips the "zero dispatches" block. Fails open on errors.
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
- `atlas_db.reap_stale_worker_runs`: the dashboard `reap_tick` closes worker runs idle for over 1 hour; before, only the lead Stop hook closed them.
- New `plugins/atlas/bunfig.toml`: `bun test` from `plugins/atlas` preloads test isolation so `ATLAS_HOME` is a temp dir; 4 `convert exploded` rows came from such a run.
- Completion gate (m) delegation mandate no longer false-blocks later turns of a session that already dispatched: shell-written code (diffed against the SessionStart snapshot, so session-scoped) is now checked against session-wide dispatch evidence, while Write/Edit records stay run-scoped. It also recognises omp dispatches (case-insensitive `task`, `toolCall` transcript blocks).
- Atlas no longer scaffolds junk into `$HOME` or a non-project root: `scaffold_docs.py` refuses to run when the root is `$HOME` or lacks both a `.git` entry and a `docs/` dir. The unused `.atlas/nudge/` directory is removed from the scaffold, session boot, and the gitignore seed; nudge hook state lives in `~/.atlas/hookstate` instead.
- `worker_inbox.drain` no longer creates a `<worker>.json.lock` file for an idle worker with no cursor. Session boot prunes `.atlas/.run/inbox` and `.atlas/.run/autonames` files untouched for 7 days.
- `atlas_todo.sweep` archives manual board items past their TTL when their owner was set and is no longer live; the sweep now runs on both Stop and SessionEnd, not only when the dashboard Work tab opens. A finished worker's dispatch item is closed even without a report: it is set to `blocked`, with evidence `worker finished without a valid report: <reason>`, not archived as `worker_finished`.
- Terminal panel no longer shows empty when herdr is up: `atlas_seats.agents()` returns the union of rig and herdr rows, deduped by pane ID; the backend picks herdr when rig holds no rigs. `atlas_seats.close_run` closes runs in every live source so mux reap tears down rigs too; `atlas_rig.close_run` retries `rig down` with a throwaway tmux keepalive session when no tmux server exists, because `rig` misread "no tmux server" as "seat not confirmed gone" and refused with `deleteBlocked`.
- Empty colony view fixed: dashboard colony handlers normalize the picked project to its repo root; the dashboard project list and reap drop junk rows ($HOME, subdirs of other repos, `.claude/worktrees`, `~/.omp/wt`, the omp plugin cache, `~/.atlas/worktrees`).
- Mux reap now marks team members finished and leaves the lead channel; `atlas_mux status` usage names `--run|--team`.
- `atlas_faults.record` no longer writes the real `~/.atlas/hook-faults.jsonl` when `PYTEST_CURRENT_TEST` is set and `ATLAS_HOME` is unset, so tests cannot pollute it again (116 rows on 2026-10-06 came from tests).
- `atlas_mux._log_tmux_failure` writes its failure log to the nearest ancestor directory that has `.atlas/.run`, not the cwd. It never creates `.atlas` itself (`plugins/atlas/scripts/atlas_mux.py:187-205`).
- An omp worker's final yield report came through as "Result submitted.", so `check_report` did not read it as STATUS/STEPS text and the board item stayed open. `renderReport` now turns the yield's `details.data` report into the STATUS text form, and `finalReportOf` uses it for the last message (`plugins/atlas/omp/stop-bridge.ts:360-389`). When the final text is empty, `finalReportOf` now falls back to the newest non-empty assistant text or yield report instead of leaving the item open (`plugins/atlas/omp/stop-bridge.ts:385-391`).
- omp dispatch board items now get `origin: dispatch` and a `BOARD ITEM: <id>` line in the worker prompt (`plugins/atlas/omp/channels.ts:126-146`). `atlas_todo add --origin` used to be dropped silently; the flag is now read and passed through (`plugins/atlas/scripts/atlas_todo.py:1816,1853`). The Agents Tasks tab still joins an omp worker to its board item by owner name.
- The Agents Tasks tab showed no tasks for a lead pane with no exact owner match. It now falls back to the lead's project's open and in-progress board items, because a lead's subagents have no pane of their own (`plugins/atlas/scripts/dashboard_ui/js/agents-store.js:94-99`). `projectFor` now matches a project root with a trailing slash (`plugins/atlas/scripts/dashboard_ui/js/agents-store.js:68-75`).
- `worker_report_gate_core.check_report` runs the FAILING_RE check on the last numbered EVIDENCE row only, not on every row. A TDD report with an early red row and a later green row now passes.
- `atlas_todo.sweep` no longer age-archives a board item whose status is `blocked`.
- Dashboard: `_todo_view` now maps status `blocked` to the UI `blocked` state (before, only the `blocked` flag set it, so a blocked item showed as open) and exposes `session_id` and `channel`. `build_agents` copies each pane's `session_id`. `agents-store` matches a lead pane's tasks by `session_id` or its `lead-<sid6>` channel, and falls back to the project's open items when neither matches.
- `atlas_herdr._agent_row` exposes `session_id` (the file stem only, never the full path). New `plugins/atlas/conftest.py` pins `HERDR_SOCKET_PATH`, so tests can no longer reach the live herdr server.
- `atlas_doctor.self_manifest` falls back to its own manifest when `CLAUDE_PLUGIN_ROOT` points at a removed install. This was the cause of the `miner:recurring_friction` ENOENT faults reported against 12.4.4.

## 12.4.6 (2026-10-14)

### Added

- `atlas-testing` skill (atlas): plans, generates, and runs tests in any language - detects the stack and existing tests, maps gaps across every testing type (unit through mutation, fuzz, load, security, accessibility), recommends the highest-value next test, writes it, runs it, and reports evidence. Ships a canonical testing-type taxonomy, per-language reference files, and the read-only `testscope.py` detector (detect/gaps/commands).
- `atlas:test-engineer` agent (atlas): authors and runs tests for ONE bounded slice per the atlas-testing skill; proves each new test fails against a seeded fault (or mutation) and passes on real code; reports exact commands, outputs, pass/fail counts, and mutation killed/survived. Never weakens assertions or deletes failing tests to go green; never edits production code unless the brief says so.
- Scope matrix `test` task class (atlas): (low/medium/high) team shapes dispatching `test-engineer`, with a `test/high` parity row in `omp/resolve.test.ts`.

## 12.4.5 (2026-10-14)

### Fixed

- `atlas_herdr ensure` now starts the headless herdr server itself (`ensure_server`, up to 5 s) before reporting unavailable; when it still cannot start, the message points at `$ATLAS_HOME/herdr-ensure.log` instead of telling the user to run `herdr` in a terminal.

## 12.4.4 (2026-10-14)

### Fixed

- omp `agent-guard.ts` now denies misused `write`/`edit` calls for every role including the lead: a bare tool name or `mcp__*` device name as path, a prose/JSON/multi-line path, swapped args (`content` = `agent://...` with a non-scheme path), and `full` / `100-150` content over an existing file larger than 200 bytes. The deny names the right forms (`agent://<id>`, `xd://<tool>`, `read`).

## 12.4.2 (2026-10-14)

### Added

OpenRig seat backend (atlas). The colony's worker panes now run on [OpenRig](https://openrig.dev) (`@openrig/cli` 0.6.10, Apache-2.0) behind one facade; the session boot installs, starts and checks the runtime silently. Evidence: `.atlas/evidence/openrig-spike.md`, `.atlas/evidence/openrig-adapter-live.md`. Architecture: `docs/architecture/atlas-colony.md`, "Seat backend".

- `plugins/atlas/scripts/atlas_rig.py`: OpenRig adapter with the `atlas_herdr.py` public surface plus `capture` and `install`; `rig` CLI with `--json`, health from `GET /healthz`; workers are `terminal` seats (one rig per run or team, one member per worker), so worker commands and `ATLAS_*` env pins are unchanged.
- Private install and isolation: `npm install --prefix $ATLAS_HOME/openrig/npm` (Node 22 or 24), `OPENRIG_HOME=$ATLAS_HOME/openrig/home`, `--no-kernel --host 127.0.0.1 --port 7437` (`ATLAS_RIG_PORT`), `CODEX_HOME` inside that home; the daemon's unconditional skill vendoring into `~/.claude/skills` and `~/.agents/skills` is neutralised by leaving empty marker-less directories it skips.
- `plugins/atlas/scripts/atlas_seats.py`: seat-backend facade (`rig` by default, `herdr` fallback, `none`; `ATLAS_SEAT_BACKEND=rig|herdr|off`); `status()` carries `backend` and `web_ui`.
- Silent autostart at SessionStart through `atlas_seats` (seat-status cache, detached `ensure`, no terminal output; failures in `colony-boot.log` and `seat-ensure.log`).
- `atlas_mux.py` and `spawn-team` run workers and teams as seats whenever a backend is up (tmux layout as fallback); dashboard, launch and remote access call the facade; new `GET /api/v2/herd/capture`.
- Dashboard UI is backend-neutral ("agent runtime", "Start runtime"); the inspector Terminal tab shows a polled text capture when the backend has no web UI.

### Fixed

- Colony boot failures are logged to `$ATLAS_HOME/colony-boot.log` instead of being swallowed; the herdr `ensure` message no longer claims Atlas cannot start herdr; the dashboard reaper logs once per distinct error.
- Hook-fault accounting: doctor and dashboard share `atlas_faults.live_faults`, so their counts agree.
- Dispatch tripwire no longer counts a subagent's tool calls as the lead's inline ops.
- omp advisor gate tracks every advisor note (nits included), caps stop refusals per user turn, and reminds the model of open items at each prompt.
- Dashboard fixes from the 2026-10-14 runtime audit (`docs/audits/2026-10-14_atlas-runtime-audit.md`): consistent agent and silent-failure counts, junk and stale channels hidden, "Unattributed" project bucket, real-project rule for project lists, Terminal in the nav, version in the server header, and the `/api/v2/channels` hang (uncached `rig ps` per project root) fixed with a 3 s cached probe.
- atlas no longer writes `.atlas/.run` into non-project dirs such as `~` and `~/Downloads`: `reap_channels` and `sweep` return early unless `<root>/.atlas/.run` already exists, the dashboard reaper skips such rows (and `_junk_root` rows), `_reg_update` rewrites `channels.json` only when it changed, session boot skips todo carry-over and channel reaping for a dir with neither `.atlas/.run` nor `.git` (and never for `$HOME`/`~/Downloads`), and `register_project` refuses only exactly `$HOME`, exactly `~/Downloads` and the bare temp roots (children such as `~/Downloads/clippy` register normally).
- Test pollution from `test_atlas_doctor` (`CLAUDE_PLUGIN_ROOT` leaked into later modules) fixed; herdr route tests pin `ATLAS_SEAT_BACKEND=herdr`.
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
- Performance: completion_gate, dispatch_tripwire, prompt_optimizer, session_boot and worker_report_gate are thin shims over `*_core.py` modules, so Python caches their bytecode instead of recompiling the script on every call. worker_inbox skips the atlas_todo import when no board notes dir exists. The 12.4.0 prompt optimizer and worker_report_gate changes are carried into the core files. Suites: omp 435/0; the hooks and scripts suite failures are a subset of the 12.4.0 baseline failures (environment-dependent, unchanged by this merge).

## 12.4.0 (2026-10-14)

### Added
- Band footer is a row of clickable Buttons `r: route  t: team  c: channel  g: gates  o: board`; `o` toggles the todo board panel. Hotkeys are unique per site and checked against Claude Code default keybindings. Verified live in tmux (keys and an SGR mouse click); mod tests pass on main.
- Role characters: a 3-cell face per role (role eyes, state mouth); running cycles 5 frames, thinking 3, done/failed/blocked one. Drawn in Claude band lanes, omp lanes and the tmux pane header (4 Hz); a Python mirror test guards drift.
- Shared todo board panel: collapsed animated progress bar, expanded one row per item. Each atlas dispatch creates a board item (owner, role, BOARD ITEM id in the prompt); a valid `STATUS: DONE` report completes it with evidence; BLOCKED or FAILED marks it blocked (new `blocked` status). Unit-tested. `ATLAS_TODO_EXPANDED=1` in omp.
- `atlas_mux.py status --team T` lists every team pane (member, role, pane id, alive/dead, command, exit status, last note); pane titles are "name [role]". Live private-tmux e2e test.
- Colony IRC: lead kickoff note at spawn-team and wrap-up note at reap; the run-worker wrapper posts each worker's start note; the brief asks for a progress note, peer sync and one reply per peer note. Worker brief 1147 -> 635 bytes. Claude team workers get `--allowedTools` for lean-ctx, context-mode and serena navigation (fixes ctx_shell permission denials). Projected 20-23 channel messages per 3-worker team vs 12 (projection, not measured live).
- omp worker panes run `omp --mode json` and `atlas_panefeed` renders their tool rows; Claude team workers record per-call timestamps so omp lanes draw sparklines.
- `plugins/atlas/scripts/validate_skills.py` checks every skill (37/37 pass) and runs in the scripts suite.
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

## [12.1.1] - 2026-10-13 -- hook counts and README list include edit_read_nudge

### Fixed
- Hook counts (19 hook programs / 25 bindings) in plugin.json and README, and `edit_read_nudge.py` in the README hook list, so DocsMatchCodeContract passes. Detail: `plugins/atlas/CHANGELOG.md` 12.1.1.

## [12.1.0] - 2026-10-13 -- atlas 12.1.0: colony reaper, scope resolver, branded band, omp parity

Detail: `plugins/atlas/CHANGELOG.md` 12.1.0. Docs: `docs/architecture/atlas-channels.md` (Channel lifecycle, Scope resolver, omp parity notes), `docs/architecture/atlas-mod.md` (band, route tab, turn timer).

Added
- Channel reaper: `atlas_todo.py channel-reap [--max-idle S] [--keep LEAD] [--dry-run]` archives dead lead channels to `.atlas/.run/archive/channels-YYYYMM.jsonl` before deleting them (59eebe95). Baseline before: 32 channels, 535 members, 444 never finished (`.atlas/evidence/optimize-2026-10-13/baseline.md`).
- Scope resolver: `contracts/scope-matrix.json`, `scripts/atlas_resolve.py <class> <effort> [--paths]`, `omp/resolve.ts`, and an advisory `SCOPE: <class>/<effort>` dispatch line checked in `dispatch_tripwire` (53329d86).
- `edit_read_nudge` advisory hook (e9a12494).
- Band: ATLAS brand pill, per-phase activity frames, tool target on the live-worker segment, severity-colored meter (e56294e3).
- omp widget: ATLAS status header (phase, progress bar, live-worker count, gates) and live roster rows (0f738da0; `.atlas/evidence/optimize-2026-10-13/omp-widget-before-after.md`).

Changed
- Implementer agent effort is `medium` (53329d86, `agents/implementer.md`).
- Route is the default pane tab, and reopening the pane returns to it (d59094ad).
- omp: `delegation_prewarn.py` and `edit_read_nudge.py` are bridged (`contracts/hook-bridge.json`); lead shutdown spawns a detached `channel-reap`; a failed or disabled style render falls back to a minimal header rule (e56294e3).
- Opening a lead channel reaps dead channels first, keeping the opener's own (59eebe95).

Fixed
- Claude `SubagentStop` now finishes the colony member: `dispatch_tripwire` records the `agent_id` to member mapping and `worker_report_gate.finish_member` marks it finished and leaves its channels (2e5a04d4, 59eebe95).
- Band worker age counts from first sight (`startedAt`), not the last tool call; parked workers no longer count as live; the receipt duration is capped by a mod-owned turn timer after the host showed 9m02s for a 77s turn (d59094ad).
- omp: a stale install missing `scripts/atlas_todo.py` records one deduped "install is stale" fault per cwd instead of one fault per dispatch (e56294e3).

## [12.0.0] - 2026-10-13 -- atlas 12.0.0: Command Center redesign

Detail: `plugins/atlas/CHANGELOG.md` 12.0.0.

- Header: the contract header (`ATLAS | <phase> | <sentence>`) now actually draws on the reply, pipes kept.
- Band: one borderless status row (was three bordered gutter rows), built from the same live-worker list the Team tab reads.
- Pane: a hotkey tab strip (route/team/channel/gates) over one view; docks only when fullscreen and 110+ columns, else `/atlas-cc` opens a 12-row inline pane.
- Removed: `svg.ts`, the per-persona sprite modules, the session/collab data readers, the portrait panel, and other Client-pane leftovers that drew nothing.
- Sprite review moved to `scripts/sprite_review.ts`, rendering the same fold the terminal paints.
- `claude plugin test plugins/atlas`: 249 pass, 0 mod fail (169 expected non-mod `colony/**`/`omp/**` residual); `tsc --noEmit` 0 errors.
- Live demo capture of the installed 12.0.0 mod (idle band, four pane tabs, band and team table during a real `atlas:explorer` run, header row, receipt): `.atlas/evidence/mod-cc-2026-10-13/demo-live-160x45.md`. Noted there: with the pane open, typed text goes to the pane input until Ctrl+X x returns focus to the composer.

## [11.1.7] - 2026-10-13 -- atlas 11.1.7: quiet hooks, honest boot, repaired installs

Detail: `plugins/atlas/CHANGELOG.md` 11.1.7.

- Hooks: `format_after_edit` ignores files outside the payload cwd; the 7314 friction-row fix lands on main.
- Doctor: `--fix` repairs the omp install and quarantines non-registered cache versions.
- Boot: dashboard ensure takes its singleton lock non-blocking; a 15-second ensure timeout is recorded as a hook fault.
- Tests: `hooks/testenv.py` scrubs settings-injected `ATLAS_*` knobs so the hook suite passes under a real install's environment.
- Docs: `docs/wiki/glossary.md` added (hook fault, friction row, quiet reason, selffix branch, omp bridge, boot window, singleton lock, stale asset).

## [11.1.6] - 2026-10-12 -- hook guard hardening

Detail: `plugins/atlas/CHANGELOG.md` 11.1.6.

## [11.1.5] - 2026-10-12 -- atlas 11.1.5: Health page tells the truth

Detail: `plugins/atlas/CHANGELOG.md` 11.1.5. Also: sidebar polish (route label alignment, shared gate count including unreadable sources, stale roster fix, band lead dot mood, portrait and team-cap row thresholds).

## [11.1.4] - 2026-10-12 -- atlas 11.1.4: rich sidebar restored

Detail: `plugins/atlas/CHANGELOG.md` 11.1.4.

- Mod: bordered sections, readable-name member chips, portrait and speech bubble, per-phase mini bars, grouped collapsible gates, `m` and `g` hotkeys, stale lead and idle members dropped.

## [11.1.1] - 2026-10-12 -- atlas 11.1.1: accurate cost reporting

Detail: `plugins/atlas/CHANGELOG.md` 11.1.1.

- Mod: the turn receipt shows this turn's cost (engine session cost at turn end minus at turn start) as `turn $X`, never the session total and never a figure when the host keeps no ledger; receipt tokens are the turn's own usage and context fill is labelled `ctx N%`. The bytes/4 "tokens kept" estimate is replaced by measured bytes, and the atlas-doctor skill no longer pins a third-party price.

## [11.1.0] - 2026-10-12 -- atlas 11.1.0: native interactive sidebar, theme-aware colors, subagent gate fix

Detail: `plugins/atlas/CHANGELOG.md` 11.1.0.

- Mod: the Command Center and band are native elements instead of `Client` modules, so the keyboard works (ctrl+x tab, Tab, Enter). One docked sidebar shows the operating-contract route with every phase and its tasks, the team with a message field to any member, gates (completion conditions, tripwire, tool routing, reply header) and advisor notes. Colors are Claude Code theme keys, readable on light and dark themes; sections use rounded frames, contract phase glyphs and persona sprite badges. New `scripts/atlas_gates.py`; `completion_gate.evaluate()` is shared by the Stop hook and the sidebar.
- Hooks: a payload carrying `agent_id` is a subagent call (`dispatch_tripwire`, `delegation_prewarn`, `worker_inbox`), so `atlas:implementer` writes are no longer denied as lead edits.
- Hooks: `format_after_edit` finds prettier by walking up from the edited file; a missing formatter or a parse error is friction-only, not a fault (434 of 476 hook faults). Hook payload JSON is parsed with `strict=False` in `dispatch_tripwire` and `atlas_hook_guard`. New PostToolUse `delegation_prewarn` warns once per session before completion-gate condition (m) blocks (18 hook programs / 23 bindings).
- Dashboard: one shared daemon per port (flock, patient health probe, replace only if unhealthy or older), log rotation at 5 MB, and the browser client refreshes `DASH_TOKEN` on a 401 with backoff.
- Selffix: `sweep_stale` removes terminal or orphaned selffix worktrees older than 7 days from `tick()`; CLI `--sweep [--dry-run]`.
- omp: channel-open failures record exit code/timeout and stderr head; the worker brief says "You do not dispatch subagents".

## [11.0.4] - 2026-10-12 -- atlas 11.0.4: Board/Colony data plane, readable sprites, band host-gutter fix

Marketplace and plugin version bumped `11.0.3` -> `11.0.4` (`plugins/atlas/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`). Detail: `plugins/atlas/CHANGELOG.md` [11.0.4].

- Dispatch gate: built-in agent types (`Explore`, `general-purpose`, `Plan`, empty) are denied every time in armed orchestrator sessions with a role mapping and a paste-ready `atlas:*` dispatch block (`ATLAS_BUILTIN_AGENT_NUDGE=off` opts out); the name/TOOLS/steps denies carry the same ready-to-paste block.
- Dispatch gate: an otherwise-valid unnamed `atlas:*` dispatch is no longer denied; the hook injects a unique `name` (`<role>-<description slug>`, <=24 chars, `-2`/`-3` per session) through `updatedInput`. `ATLAS_AUTONAME=off` restores the paste-ready deny; the agent-teams carve-out is unchanged.
- Dispatch gate/band/report: injected names drop a role-echo/label prefix and keep up to 3 whole words (`explorer-board-todo`, never `boardgr`); a dispatch missing only `REPORT:` gets the default REPORT line injected (same `ATLAS_AUTONAME` switch) so parallel batches are never split; band chips drop the shared prefix (`…board-todo` vs `…row-cap`); report lines skip ALL-CAPS bookkeeping (`FILES_CHANGED: none`).
- Dispatch gate/band: an auto-name is reserved only when the dispatch spawns (SubagentStart / PostToolUse:Agent), so a call a later hook denies no longer burns it (`explorer-band-tsx-row-2`); parallel same-description calls still get distinct names via a 10 s in-flight hold. Report lines also skip a header-only line (`EVIDENCE:`) and take the first content line, bullet stripped.
- Board tab (`mod/pane/board.tsx`) redrawn as a grouped scroll list over `snapshot.todoGroups`: one header line per contract-phase/department group with live items under it; items with no resolvable phase go to an `unsorted`/`UNSORTED` group rather than a default phase; non-live items collapse into one backlog count line.
- Colony tab (`mod/pane/colony.tsx` + `mod/pane/orchestra.tsx`) is now a multiplexer view: one bordered panel per live session (`snapshot.sessions`) with a header and a live tail, built from merged subagent-transcript tails and `atlas_mux.py status` rows, each tagged by transport (`subagent`/`claude-bg`/`tmux`/`herdr`).
- Channel tab (`mod/pane/channel.tsx`) traffic now distinguishes lead→worker, worker→lead and worker→worker exchanges, with `lead`/`lead-<id>` always folded to one human-labelled `lead` nick.
- Band phase pill (`mod/band.tsx`) is the current session's contract progress (`contractProgress`), never the board-wide backlog count; `buildBand` reserves a `HOST_GUTTER = 4`-column strip so band text never draws under a host terminal's own pane-toggle control (gutter width itself unverified live).
- Sprite API (`mod/sprites/api.ts`, `mod/sprites/art.ts`): hand-drawn pixel-art personas replace the earlier procedural sprites at sizes `m` (12x12px / 12x6 cells) and `l` (16x16px / 16x8 cells); a new `badge(persona, mood, frame)` one-row 3-cell nick chip backs `spriteRows(..., 's')` and is wired directly into the Colony panel header and the Channel nick list, replacing the old `chrome.tsx` `chip()` placeholder.
- Agent identity, report line, lifecycle, pane UX: squad labels skip the generic `general-purpose`/`unknown` persona fallback; a worker's report line is its first informative line (skips a bare `STATUS:` marker); the `verified` lifecycle stage requires a finding naming that exact worker; `/atlas-cc` takes a tab argument and the pane chrome shows a `ctrl+x tab focus` hint; per-surface Client props slicing (`mod/props.ts`, `props-budget.test.ts`) keeps every Client under a 40,000-character budget, well under the engine's 100,000-character hard limit that a full real-size snapshot (roughly 1400 todos, 200 comms, a dozen sessions) would otherwise exceed.
- Honesty: observed live in the user's Ghostty terminal (tab 2) - the Colony tab with `EX`-style persona badges on named workers, the Board tab grouped by contract phase/department, the IRC-style Channel tab with `dispatch`/`report`/`join`/`quit` markers, and the band. Not observed live this wave: worker-to-worker Channel traffic, the `merged` lifecycle stage and worktree merge flow end to end, the delegation-suggestion toast, and the big hand-drawn sprite at pane rows `>= 24` (fixture/unit-tested and checked against real `.atlas/.run/` data only). The blank-rows-below-the-prompt report was investigated - the mod adds no padding of its own (open/close of `/atlas-cc` returns to the baseline row count); the likely cause is Claude Code's classic renderer shrinking its agent panel combined with a 5-7 row custom statusline, so a [fullscreen renderer](https://code.claude.com/docs/en/fullscreen) and a constant-height statusline are the recommended fix. tmux probes could not log in to re-run any live check this wave or last, so nothing band- or pane-related has a tmux-specific live observation; the band's `HOST_GUTTER = 4` reserve is a reasoned, not measured, guard for the same reason.

## [11.0.3] - 2026-10-12 -- atlas 11.0.3: adaptive band budget, docked Colony/Channel panes, worktree-isolated workers

Marketplace and plugin version bumped `11.0.2` -> `11.0.3` (`plugins/atlas/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`). Detail: `plugins/atlas/CHANGELOG.md` [11.0.3].

- Band height budget: 1 row idle, 2 rows with any live worker, a 3rd only while a worker is blocked or failed, capped at `maxRows` and a hard `BAND_MAX_ROWS = 3` (`mod/band.tsx` `buildBand`, `liveWorkers`, `leadSentence`).
- Command Center pane opens as a narrow right-docked request - `columns: 44, rows: 12` - that the host may not grant exactly; every pane module lays out to whatever it actually receives (`mod/register.ts:28` `PANE_OPEN`).
- New orchestration data plane (`mod/data/orchestration.ts`): event reducers for `agent.spawn`/`tool.call`/`turn.complete` feed per-agent activity and a synthesized comms log, folded with `channels.json`, board notes, `.atlas/.run/findings.json` and `scripts/atlas_wt.py status` into the snapshot's `activity`, `comms`, `lifecycle` and token-savings fields.
- New Colony pane (`mod/pane/orchestra.tsx`): lead status card, per-worker cards with a lifecycle track (`spawned > working > reported > verifying > verified > merged`), a merge queue row, and a kept-tokens meter; big sprites and the lead's speech bubble appear only at pane rows >= 24.
- New IRC-style Channel pane (`mod/pane/channel.tsx`): header/topic, a nick list with sprites (columns >= 64), an `HH:MM` log with dispatch/report/join/leave markers and `@mention` highlighting, a typing indicator, and a composer that posts through the same `/atlas-say` note path.
- Sprite API additions (`mod/sprites/api.ts`): `spriteRows`, `speechBubble`, `personaStyle`.
- New `mod/pane/validity.test.ts`: draws every pane module and checks the resulting tree against the documented Claude Code mods element table, including the rule that a `Button`/`Text` may only hold strings and `Text` children.
- Isolated-worker workflow: `scripts/atlas_wt.py add/status/merge/prune` manages one git worktree (`.atlas/wt/<agent>`) and branch (`worker/<agent>`) per parallel implementer; `merge` refuses without a `verified` findings.json entry naming the branch/agent and never pushes or force-deletes. Protocol documented in `agents/implementer.md` and `skills/atlas-orchestrate/references/implementation-units.md`; enforced by completion-gate condition (q) (`ATLAS_WT_GATE=off` to disable).
- Honesty: all of the above is Claude-Code-only (no omp `ui.render` counterpart); turn-level behavior was observed live in one Ghostty session with two generic `general-purpose` workers; sprites at rows >= 24 and the delegation toast are unit-tested only; known live defects are a duplicated lead nick in the Channel nick list and workers displaying as generic `general-purpose` labels instead of their persona name.

## [11.0.2] - 2026-10-12 -- atlas 11.0.2: band redesign, tabbed Command Center, context discipline, agent identity

Marketplace and plugin version bumped `11.0.1` -> `11.0.2` (`plugins/atlas/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`). The mod's band (`mod/band.tsx`), Command Center (`mod/pane/`), restyled sites (`mod/restyle.tsx`) and context discipline (new `mod/discipline.ts`) are redesigned:

- Band: three rows with ` ATLAS `/` USAGE `/` SQUAD ` gutter chips, collapsing to one row under 80 columns or `maxRows < 3` (`band.tsx:298`); every glyph comes from a width-safe single-cell allowlist in `theme.ts` (`theme.test.ts` enforces the range).
- Command Center: five tabs (Colony, Squad, Board, Channel, Collab), keys 1-5/arrows to switch, Enter to inspect, Esc to close; the Board evidence `Input` and the Channel composer both post through the same `intentToArgv` call the `/atlas-say` command uses.
- Restyles: braille spinner (8 frames) with a live agent count, an `Agent`/`Task` deployment card, a one-line summary for `Bash`/`Read`/`Grep` output at or above 8000 bytes, and a `TurnDuration` receipt.
- Context discipline (new): 4+ heavy (>=4000 char) inline `Read`/`Grep`/`Glob`/`Bash` calls in one turn with no delegation raise one toast plus a `$.prompt.suggest` naming `atlas:explorer`/`atlas:runner`; a missing contract header raises a drift toast; toasts are capped at one per 30s; a vague short prompt gets a model-only `atlas facts:` line. Unit-tested only (`discipline.test.ts`); the delegation toast has not yet been captured live.
- Agent identity: squad rows are labelled by teammate id, else persona, else lowercased agent type, else a 6-char id fallback (`syncAgentsFromList`).
- The rebuild change-fingerprint now includes the live agent list, usage and header phase/misses, so a subagent finishing (no file write) still triggers a redraw.
- Claude-Code-only: omp has no `ui.render`/`AbovePrompt`/`Pane`/`PromptHint`/`TurnDuration` dispatch vocabulary, so none of this lands on the omp widget.

## [11.0.1] - 2026-10-12 -- atlas 11.0.1: mod shows true data, state in $.state, animated spinner

The mod band, `/atlas-cc` and the turn receipt drew, but almost every value was wrong. Fixed in `plugins/atlas/mod/`:

- Header phase: `headerPhaseOf` read a bracketed `[phase]`; it now takes the first phase word of the live `ATLAS | <glyph> <phase> | ...` header (shared `PHASE_RE` from `restyle.tsx`).
- Phantom agents: `data/herdr.ts` `mergeSquad` skips any member with role `lead` (past leads such as `selffix` showed as "running"); a member with no pane and no note is `parked`, not running.
- Board: `data/todos.ts` keeps open (pending/in_progress) items from any session, so a new session shows the backlog instead of `0/0`; completed items stay session-scoped.
- Roster: `snapshot.ts` re-reads channel members on every build (was once at boot).
- Band geometry: `clientPropsFor` matches the engine's `mod/band.tsx` module path.
- herdr polling runs only after the Command Center was opened; a `ui.fault` hook and the boot/rebuild catches now log to the debug log instead of failing silently.
- State: snapshot, tab, usage, task agents, header phase/misses, last-seen seq, kill switch, interactive and pane-opened flags live in `$.state` (contract `plugins/atlas/types/index.d.ts`, named by `plugin.json` `"types"`); drawings redraw from state reads, and the blanket `$.ui.invalidate('ui.render')` is gone. Registrar signatures changed (`registerRestyle(on)`, `registerNotify(on, { soundEnabled })`, routing deps take the snapshot).
- Spinner: the globe advances on a 250 ms `$.state` tick (`atlas.spinnerTick`) that redraws only the Spinner and stops when it unmounts.

Evidence: `claude plugin test plugins/atlas` 239 pass, 0 mod failures (169 remaining failures are omp/colony bun tests the mod runner cannot load); `claude plugin validate plugins/atlas` passed; `tsc -p mod --noEmit` exit 0. Live (`claude --plugin-dir plugins/atlas`, tmux 180 cols): band `⟦RESEARCH 0/12⟧`, `no live agents` (was phantom `selffix`), Command Center `ARCHIVE 12 open`, no refusals in the debug log. Not yet observed live: spinner animation and header-phase change (need a logged-in turn).

## [11.0.0] - 2026-10-12 -- atlas 11.0.0: mod text-first, live render proven

Marketplace version bumped with atlas `10.5.1` -> `11.0.0` (`plugins/atlas/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`).

The mod band and the `/atlas-cc` Command Center are text-first: the band is an always-on plain-text status line, and the Command Center renders text rows - the decorative block art (pixel logo, 8-frame globe, pixel colony) is removed by default, and persona sprites remain only behind the explicit opt-in `/atlas-sprites` pane. The mod loads silently (no auto-open); `/atlas-cc` opens the Command Center only on command or click. The early-wave `logo.ts` is deleted. Live render is proven (`.atlas/.run/live-mod-boot.txt`, `.atlas/.run/live-mod-cc.txt`); `docs/architecture/atlas-mod.md` is updated to match the verified behaviour.

## Unreleased - 2026-10-09 -- atlas Claude Code mod implemented in source (gated 11.0.0)

The atlas Claude Code mod is now implemented in this tree: a new mod module `plugins/atlas/mod/` (the contract-track band, the `/atlas` Command Center with Colony/Channel/Board/Squad tabs, restyled built-in sites, persona model/effort routing, sprites including 16 validated personas, a Collab pane), with entrypoint `plugins/atlas/mod/register.ts` (~399 lines; unit-tested 4/4 by `plugins/atlas/mod/register.test.ts`), wired by the `modules` entry at `plugins/atlas/hooks/hooks.json:192` (its path now corrected to `../mod/register.ts` so the shipped validator resolves it; landing this run), typed at `plugins/atlas/types/index.d.ts` (the plugin adds a `types` entry and an `atlas_mod_sound` boolean userConfig, default false), documented in `docs/architecture/atlas-mod.md`, and covered by the new tests `plugins/atlas/scripts/test_atlas_collab.py` and `plugins/atlas/scripts/test_atlas_herdr_prompt.py`. Unit-verified this run: `bunx tsc --noEmit -p tsconfig.json` exit 0 in `plugins/atlas/mod`; routing 23/23, data/todos 13/0, sprites 46/46.

All validator blockers from the first build wave were cleared this run (`claude plugin validate --json plugins/atlas` succeeds with 0 errors: the duplicate un-matchered `turn.complete` registrations are gone - `notify.ts` registers `{ reason: 'answer' }` and is wired into the entrypoint; the `hooks.json` module path now resolves as `../mod/register.ts`; `register.ts` no longer binds the `$.fs` noun; every `Client` mount is a literal module path). Nothing is released yet: the stage 0 live checks (animated `Client` band in iTerm2/herdr, per-subagent `turn.step` effort, observable only in a live Claude Code session) remain pending, and the mod ships as atlas 11.0.0 only after they pass. Requires Claude Code v2.1.287+; `ATLAS_MOD=off` is the kill switch. Detail in `plugins/atlas/CHANGELOG.md`.

### Native adoption (2026-10-10) - confirmed parity gaps shipped and verified

Shipped per the user-confirmed plan `docs/plans/2026-10-10_claude-code-native-parity.md`: `atlas_mux.py` dispatches Claude workers on the native `claude --bg` transport by default (`--name/--agent/--model/--effort/--permission-mode` all live-accepted; status parses `claude agents --json`; kill `claude stop` - works on busy and done rows); herdr/tmux panes stay opt-in through `ATLAS_COLONY_TRANSPORT` and omp workers keep pane transports. Optional native wake: `ATLAS_LEAD_AGENT` passthrough plus a brief paragraph instructing a follow-up `SendMessage` beside the mandated board note (byte-identical brief when unset; `contracts/worker-protocol.json` records the step). Completion gate block loop is env-tunable (`ATLAS_GATE_BLOCK_LOOP`, default 3, clamped 1-7, fail-open, documented against Claude Code's native Stop-hook block cap 8). Mod routing no longer rewrites models on `agent.spawn` - persona model/effort pins come from agent-definition frontmatter (all 13 verified carrying them); `turn.step` keeps the per-phase effort pin; dead `resolvePin` removed. The dashboard agents endpoint `/api/v2/herd/agents` merges claude-bg worker rows additively (`source: claude-bg`), leaving herdr rows byte-identical. Verified: pytest mux 75 passed (+30 subtests), launch 19 + 184 passed, gate 325 passed (+13 subtests), dash 59 + 107 passed, ruff clean; mod suite 206 pass / 0 fail across 16 files; `bunx tsc` exit 0; `claude plugin validate --json plugins/atlas` success true / 0 errors. Follow-up ledger (2026-10-10): every claude-bg spawn in `atlas_mux.py` `_spawn_claude_bg` now passes `--settings '{"crossSessionInbound":"accept"}'` (claude-bg path only; omp pane spawns unchanged; `FORWARDED_ENV`/`ATLAS_WORKER_NAME` forwarding already present and set-only; live probe accepted), and `atlas_control.py` received a 23-item pi-lens blocker cleanup (imports sort, guards/narrowing, logging in two excepts, two `lens_diagnostic_mark` suppressions on false positives) with zero behavior change - verified by mux 77 passed / 30 subtests, launch 19 passed, gate+control 362 passed / 13 subtests. S5 shipped 2026-10-10: an opt-in `ATLAS_TASKS_MIRROR` paragraph in the bg brief mirrors a worker's board claim to the native teams task list (`TaskCreate` subject "[<phase>] <content>", one completion) while the atlas board stays the source of truth (unset = byte-identical brief; mux 77+2 new tests → 79 passed / 30 subtests with launch 19 passed). E2E (2026-10-10, lead): a real unattended `claude --bg` worker ran end-to-end - spawn → report note landed on the board (`e2e-s8` seq 217 "e2e-s1 ok") → `status` done → cleanup; the one-time user-scope claude-mem MCP server-trust dialog is the only interactive step on a fresh machine (exempt from permission modes; `--settings` allow rules handle the recurring calls). Research records: R2 records-resolved; R3/R4 live-confirmed (unattended `claude -p` cross-session send; structured `agents --json` rows); S5 shipped as the opt-in `ATLAS_TASKS_MIRROR` brief paragraph (TaskCreate availability probed live: plain claude-bg workers report NONE task-list tools - the mirror is inert there and applies only where TaskCreate is in the worker toolset, e.g. agent-teams sessions); R1 (animated band in iTerm2/herdr) remains the single user-run check and the 11.0.0 gate. A persisted stop-gate finding set naming nonexistent test files and already-fixed items was refuted and recorded (`.atlas/.run/findings.json` LENS-PHANTOM-1010); fresh `lens_diagnostics mode=full` (incl. a 43s gitleaks run) reports 0 blockers / 0 secrets.

## [10.5.1] - 2026-10-11 -- atlas 10.5.1: mod band honesty, gate fail-open visibility, omp fixes

Marketplace `4.6.2`; atlas `10.5.1`.

The mod band shows `--` for unmeasured ctx/tok/$ instead of `0` and syncs the squad from the host agent list (`$.agent.list`), recording generic task spawns; the Squad pane gets the same honesty fix. `completion_gate.py` prints a model-visible FAIL-OPEN line for unreadable Stop payloads (with regression tests). omp: `style.ts` regex fixed so omp no longer leaks `CLAUDE_CODE_ENABLE_TODO_TOOLS`; the bridge test is updated to advisory-then-deny. `hooks/test_atlas_status.py` gains the isolation import. Live-test evidence: `claude -p --plugin-dir` source load (50 skills, 13 agents), hooks black-box 15 cases, colony HTTP verbs. Detail in `plugins/atlas/CHANGELOG.md`.

## [10.5.0] - 2026-10-10 -- atlas 10.5.0: gate fixes, 3 new skills, solo mode, colony verbs

Marketplace `4.6.2`; atlas `10.5.0`.

Skill fleet 47 -> 50: new `atlas-status` (stakeholder rollup with verified-vs-assumed claims), `atlas-run-watch` (provider-agnostic long-run watcher with a run ledger), `atlas-tour` (manual guided first session); plus `references/skill-finder.md` and `references/findings-schema.md`. Gates and hooks: `completion_gate.py` re-blocks delta-only, drops phantom targets, names triggering files with next-action hints, makes fail-open model-visible, and gains `ATLAS_MODE=solo`; `dispatch_tripwire.py` accepts harness-autofilled pinned models (pin-selector match, `DOCSCUR` class), parses the `TOOLS` block line-anchored, accepts any `ctx_*`/`xd://` nav token, makes the first spec-shape deny per session advisory, retries inline-op DB failures once, and keys verifier watch on session + slot; `fallow_gate.py` audit timeout 60s with an explicit unparseable-verdict notice; `format_after_edit.py` writes a fault row on every terminal skip; `bash_advisor.py` gains a secrets-in-command-output advisory class (FTC Safeguards / GLBA / SEC Reg S-P framing); `hooks/validate-readonly-query.sh` is kept and documented manual-only. Skills: `atlas-review` queue mode (batch PR review with a cross-PR triage table and a review ledger), `atlas-audit` optional framework mapping (FTC Safeguards, GLBA, SOC 2 CC, OWASP ASVS). Colony: `atlas_dash_colony.py` `pause`/`resume`/`cancel` verbs with graceful default semantics and queued/refused send receipts surfaced. Detail in `plugins/atlas/CHANGELOG.md`.

Post-review hardening under 10.5.0: dispatch tripwire pin-tier twin contract-guarded against `omp/atlas-agents.ts`; `atlas-status` Recent work anchors on version-shaped tags only; `atlas-tour` cites hook symbols instead of line numbers.

## [10.4.3] - 2026-10-09 -- atlas 10.4.3: colony identity, harness parity, ops health, release cleanup

Marketplace `4.6.2`; atlas `10.4.3`.

Workers no longer steal a lead's todos; a Claude Code lead pins `ATLAS_LEAD_NAME` so mux workers join its subchannel. omp gets Command Center settings, the doctor hook bridge, `${user_config.*}` credential resolution, model-role fallbacks, a live channel widget and subagent `ended_at`. Ops health: dashboard daemon isolation, durable settings and transcripts, hook/gate/tripwire/mux hardening. Release cleanup: over-complex dashboard and omp functions split (no behaviour change), ruff fixes in three hooks, omp test env preload, CRAP-only fallow findings re-baselined. Verified: pytest 2845 passed, bun omp 373 pass, dashboard js 29 pass, fallow audit pass (`.atlas/evidence/release-10.4.3/tests-final.txt`). The Claude Code mod is designed, not built: `docs/plans/2026-10-09_atlas-mod.md`; 11.0.0 is reserved for it. Detail in `plugins/atlas/CHANGELOG.md`.

## [10.4.2] - 2026-10-08 -- atlas 10.4.2: Colony Kill checks pid identity

Marketplace `4.6.2`; atlas `10.4.2`.

The registry records `pid_start` (process start time) beside a member's harness `pid`; Colony liveness and Kill count the pid as the member's only when it is alive and the start time matches. A recycled or start-less pid is `dead`, Kill returns 409 `member_dead` and sends no signal. Known limit: 1 s `lstart` resolution (see Residuals in `docs/ROADMAP.md`). Detail in `plugins/atlas/CHANGELOG.md`.

## [10.4.1] - 2026-10-08 -- atlas 10.4.1: headless workers exempt from the dispatch tripwire

Marketplace `4.6.1`; atlas `10.4.1`.

A headless atlas worker (non-blank `ATLAS_WORKER_NAME`, pinned by `atlas_mux`/`atlas_launch`) is never armed as an orchestrator (`dispatch_tripwire._arm_orchestrating`, `prompt_optimizer.arm_orchestration`, `omp_runstate cmd_arm`) and is never denied by the tripwire deny tier or sent STOP advisories; leads are unchanged. Trust model is the same as the omp leaf marker (see Residuals in `docs/ROADMAP.md`). Detail in `plugins/atlas/CHANGELOG.md`.

## [10.4.0] - 2026-10-08 -- atlas 10.4.0: channel delivery, mux reports, Colony roster and Channels pages repaired

Marketplace `4.6.0`; atlas `10.4.0`.

The colony channel now delivers each note once and only inside its channel: membership is granted lead-side only and a non-member's note never reaches a lead. A mux worker posts one `kind=report` note and its full output goes to `.atlas/.run/logs/<worker>.log`. `#/colony` is an Atlas-scoped roster (`GET /api/v2/colony`, `POST /api/v2/colony/<name>/send|kill`), `#/channels` is its own page, and the herdr iframe moved to `#/terminal`. Completion gate (p) counts only registered members' notes on the run's lead channel. Health, improve and doctor fixes and test isolation are listed in `plugins/atlas/CHANGELOG.md`. Known limitations (self-asserted note owner, unregistered workers post to main) are tracked under Residuals in `docs/ROADMAP.md`. Sessions on an older installed cache keep the old behavior until atlas is updated or reinstalled from the marketplace; docs: `docs/architecture/atlas-channels.md`, `docs/architecture/atlas-colony.md`.

## 2026-10-07 -- atlas: colony rebuilt on herdr with the Atlas dashboard as the shell, BREAKING Colony routes

Release notes for the plugin live in `plugins/atlas/CHANGELOG.md`; the architecture, install/pin/update procedure, security model and troubleshooting are in `docs/architecture/atlas-colony.md`.

\1- The Channel lens is one simple column (header with member chips, a log that is the only scroller, an always-visible `To` + textarea + Send composer); the channel tree, Members column, Messages/Board tabs, mode toggle, "Load earlier messages" and per-message path links are removed, and the rail's Fleet/Board/Channel items are one Agents item. Detail in `plugins/atlas/CHANGELOG.md` and `docs/architecture/atlas-channels.md`.
\2 the recurring "unclassified" tool errors onto `model_misuse` / `environment` (272 to 26 unknown-with-snippet events over 14 days); the Overview KPI "Open findings" is renamed "Doctor findings" and the top-bar pill says "attention items" so Needs attention, the pill and the KPI each name what they count. Detail in `plugins/atlas/CHANGELOG.md`.

### Breaking

- Workers run as panes of a **herdr** workspace (`atlas-<run>`), not tmux windows. `atlas_mux.transport()` returns `herdr` by default and `tmux` only when `ATLAS_COLONY_TRANSPORT=tmux` is set or the herdr socket does not answer. `atlas_launch.launch()` keeps its signature. `ATLAS_MUX=tmux` is still the opt-in gate for `atlas_mux.py spawn`.
- `scripts/atlas_dash_colony.py` and the tmux Colony dashboard page (`dashboard_ui/js/pages/colony.js`) are deleted. Removed routes: `GET /api/v2/colony`, `colony/agent`, `colony/capture`; `POST colony/send`, `colony/kill`, `colony/spawn-help`, `colony/attach-command`. The SSE topics are now `herd`, `agents`, `todos`, `irc`, `health`, `improve` (no `colony`). Operate is now Fleet, Board and Channel (lenses of the Agents page) plus the Colony page (see below).
- The dashboard no longer computes per-agent states (`infer_state`), the `diagnose_stuck` verdict, the `typing_guard`/`input_pending`/`force` overrides or `probe_pane`: agent state is herdr's (`working`, `blocked`, `idle`, `done`, `unknown`) and prompts are delivered to idle agents only.

### Added

- **Colony is one page: the herdr UI, edge to edge.** `#/colony[?pane=<id>]` (`dashboard_ui/js/pages/herdr.js`) is only the herdr-web-ui `?chrome=full&theme=<t>` iframe filling the canvas: no page header, no lens bar, no Console/Map toggle. Operate = Agents (lenses Fleet, Board, Channel, Supervision) and Colony; the rail has two entries there, Agents and Colony. The legacy routes `#/herd`, `#/herdr`, `#/console` and `#/agents?lens=colony` redirect to `#/colony`; the mobile bottom bar / More menu has a single `Colony` entry (`MOBILE_TABS`, `js/nav-order.js`). The page shows a recovery card only when a layer is down: "herdr isn't running" (**Recheck**) or "The terminal service isn't running. The agent list is live; terminals need it." (**Start terminal service** = `POST herd/ensure`, **Recheck**); a slow-load card follows after 12 s and a recursion guard replaces the frame when the dashboard is itself framed. The Fleet inspector button is "Open in Colony" (`#/colony?pane=<id>`). Removed in this entry: the Herdr console page and rail entry, the Colony lens (`pages/colony-lens.js`, which was never committed), the Console | Map control, the `g x` chord (`g c` opens Colony), every "Herdr console" label, the `view` URL parameter and the `atlas.colony.view` sessionStorage key; the settings navigation editor lists `Colony` (`js/pages/settings.js`, `js/nav-order.js`). **The frame node stays put:** `pages/herdr.js` `noteFramePane(pane)`, called by the `herdr:selected-pane` handler in `js/app.js`, records the pane the frame itself reported, so the iframe is not rebuilt (no reload, no flash) when the frame reports its own pane, nor on store or SSE ticks; a pane that arrives from outside (deep link, Fleet "Open in Colony", route change) still navigates it. Tests: `js/colony-embed.test.js`, `js/nav-order.test.js`. Lead supervision (subagents, per-member todo boards) is the Agents Supervision lens, not Colony.
- **The Atlas dashboard is the shell; the Colony page and the Fleet inspector frame herdr-web-ui.** herdr-web-ui is vendored at `plugins/atlas/colony/herdr-web-ui` (MIT; it is patched, every server and app source change is listed under `ATLAS-PATCHES` in its `UPSTREAM.md`) and runs as the one colony web UI: `atlas_herdr.py ensure` mirrors it to `$ATLAS_HOME/colony`, builds it and binds `127.0.0.1:7317` when that port is free, otherwise a fallback port (a user-run upstream instance on 7317 is never touched; `status` prints the `takeover` hint). The dashboard's own nav (Observe, Operate, Improve, Configure) is the only Atlas navigation: framed inside it the herdr-web-ui app has no Atlas navigation, header chip or nested dashboard. There are no herd or irc page files: Operate is the Fleet, Board and Channel lenses of `pages/agents.js` plus the Colony page `pages/herdr.js`.
- Front door: the Bun server redirects browsers from `/` to `/atlas/#/herd` (the router redirects that alias to `#/colony`). Flow: browser -> `tailscale serve :8443` -> herdr-web-ui Bun server; after its own auth, a plain browser navigation of `/` gets `302 /atlas/#/herd` (`server/atlas-landing.ts`; an `embed`, `pane`, `machine` or `chrome` query serves the SPA) and `/atlas/**` is proxied to the loopback dashboard (`server/atlas-gateway.ts`). The Colony page frames `/?chrome=full`, the Fleet inspector frames `/?pane=<id>&machine=local&chrome=pane&theme=<t>`; the legacy `?embed=1` is retired and rewritten by the host. `ATLAS_LANDING=off` disables the redirect; `ATLAS_DASHBOARD_URL` (loopback only, default `http://127.0.0.1:7421`) points the gateway at the dashboard.
- Taking 7317 from an upstream herdr-web-ui: stop it first (`herdr plugin action invoke stop --plugin devswha.herdr-web-ui`), then `herdr plugin disable devswha.herdr-web-ui`, `rm -f $ATLAS_HOME/colony/port`, `atlas_herdr.py ensure`, `atlas_remote.py apply --yes --replace`; disabling first makes `stop` fail with `plugin_disabled`. Verified 2026-10-07: the vendored build was then the sole 7317 listener, `/atlas/api/health` returned the dashboard JSON locally and over the tailnet `:8443` URL, `/` redirected to `/atlas/#/herd`, and a forwarded unauthenticated request got `pairing_required`.
- `atlas_dash_colony.py` split into `atlas_dash_work.py` (`/api/v2/todos`) and `atlas_dash_irc.py` (`/api/v2/irc`; delivery to an idle interactive `claude`/`omp` pane through `atlas_herdr.send_prompt`, stamped `delivery=delivered|refused` so `hooks/worker_inbox.py` never injects it twice). New Herd routes `GET /api/v2/herd/colony`, `POST /api/v2/herd/panes`, `POST /api/v2/herd/panes/<pane>/kill`.
- `atlas_herdr.py` manages the one vendored colony web UI (healthy -> reused, `managed.ts` present -> wait, else mirror to `$ATLAS_HOME/colony/herdr-web-ui`, `bun install --frozen-lockfile` + `bun run build`, then `bun scripts/plugin.ts start` under the flock; never starts herdr), checks the herdr binary against `colony/herdr/PIN.json` (`install-check`), and has the new verb `create-pane`. `status` reports `duplicates` for extra `managed.ts` processes and `upstream_plugin_on_port` + `takeover` commands when a user-run upstream herdr-web-ui holds the port.
- `scripts/atlas_remote.py status|plan|apply --yes [--replace]|disable --yes|url`: tailnet-only `tailscale serve` of the web UI; never funnel, never port 443, refuses when auth is open. Reference: `skills/atlas-orchestrate/references/remote-access.md`.
- `hooks/session_boot.py` `ensure_colony()`: fail-open; reads a cached `atlas_herdr.py status` (`$ATLAS_HOME/herdr-status-cache.json`) and starts `atlas_herdr.py ensure` detached under the shared flock when herdr runs but the web UI does not (never a second instance).
- `public/sw.js` bumped to `v6`: top-level navigations to `/` are not handled by the service worker, so the landing redirect to `/atlas/#/herd` keeps working after the first visit; every older cache is deleted on activation.
- `?chrome=full` hides the herdr rail and header when framed by the dashboard (Colony page). Upstream takeover order: stop -> disable -> `rm` colony/port -> ensure.
- **Dispatch fix (omp `--thinking`).** `scripts/atlas_mux.py` `_frontmatter` strips one matched pair of surrounding quotes from agent frontmatter scalars. `omp/gen-agents.ts` writes `thinkingLevel: "medium"` into all 13 `omp/agents/*.md`, and omp rejected the resulting `--thinking="medium"` (exit 2). The regression was a quoted generator against a reader that did not unquote; the generator keeps quoting, the reader unquotes. `scripts/test_atlas_mux.py` (`ShippedOmpAgentsThinkingTests`) runs every shipped `omp/agents/*.md` through the argv builder, the pane command and the `spawn` CLI and asserts a valid, quote-free `--thinking` level.
- **Channel registration is automatic.** An omp `task` dispatch (`omp/channels.ts`), a Claude Code `Task`/`Agent` dispatch (`hooks/dispatch_tripwire.py` `_channel_dispatch`) and a mux/launch worker (`atlas_todo._register_worker`, on its first channel-less board note) register the worker in the lead's subchannel `<main>/<lead>` (main = `<folder>@<branch>`, `@<short-sha>` on a detached HEAD, the folder name outside git; a mux worker with no open lead joins `<main>/lead`). `channel-open --root` canonicalizes a subdirectory to the project root; `default_channel` routes notes from owner `lead` to the newest lead subchannel; `channel_board` groups the lead's own plan items under the lead. A `channel-open` or dispatch-hook failure is recorded in `hook-faults.jsonl` instead of printing to stderr. The registry lock wait is bounded: `atlas_memory._file_lock(path, timeout=None)` keeps blocking by default and, given seconds, polls a non-blocking flock and raises `LockTimeout`; `atlas_todo.CHANNEL_LOCK_TIMEOUT_S = 2.0` is passed by `_register_worker`, `open_lead_channel` and the dispatch hook, so a stuck lock costs a note or a dispatch at most 2 s, never a hang. A timeout is recorded as `atlas_todo.register_worker.lock_timeout` (mux worker note) or `dispatch_tripwire.channel_lock_timeout` (Claude Code dispatch), other failures under `atlas_todo.register_worker` / `dispatch_tripwire`, and the note or dispatch still proceeds. The dispatch hook decides whether to open a channel with `_is_deny(out)`, which parses the emitted hook JSON (`hookSpecificOutput.permissionDecision == "deny"`) instead of matching literal text, so spacing or key order cannot hide a denial; a denied dispatch never opens a channel. `ATLAS_CHANNELS=off` disables the wiring. Tests: `scripts/test_atlas_channels.py`, `omp/channels.test.ts`, `hooks/test_channel_dispatch.py`.
- **Health hooks row severity.** `scripts/atlas_dash_insights.py` (hooks subsystem) is `fail` only while the newest `hook_burst_tripped` is newer than (or equal to) the newest successful hook run; when an older trip is still in the window and a later hook run exists it is `warn` and the detail names the trip (`last trip <ISO timestamp> (session <12-char id>)`); with no trip it is `ok`, and swallowed hook crashes still make it `warn`. Hook fault entries keep their own severity. Tests: `scripts/test_atlas_dash_insights.py` (`test_old_breaker_trip_with_newer_hook_run_is_warn_naming_the_trip`, `test_breaker_trip_newer_than_last_hook_run_is_fail`, `test_no_breaker_trip_is_ok`). The dashboard daemon on `127.0.0.1:7421` imports its Python modules at start, so the live Health row changes only after that daemon restarts (the UI files are served from the repo directly).
- **Test fixtures no longer write the real `~/.atlas`.** The omp bridge tests point `ATLAS_HOME` (and `ATLAS_DB` in `omp/index.test.ts`) at a temp directory (`omp/hook-bridge.test.ts` and `omp/stop-bridge.test.ts` via per-test `ATLAS_HOME`, `omp/index.test.ts` in `beforeEach`), so the hook faults they provoke land in a temp `hook-faults.jsonl`.
- **Updating the plugin.** The running omp and Claude Code runtimes load the **installed plugin cache**, so the `--thinking` fix, the channel registration and the Colony page reach a live session only after this tree is committed, released and the plugin is reinstalled or updated from this marketplace repo. The dashboard daemon on `127.0.0.1:7421` serves `dashboard_ui/` from the repo directly, so only the UI part is live without an update.

### Environment variables

`ATLAS_COLONY` (`off` skips `ensure_colony`), `ATLAS_COLONY_TRANSPORT` (`tmux` forces the fallback), `ATLAS_REMOTE_PORT` (default 8443), `ATLAS_DASHBOARD_URL` (gateway upstream, loopback only), `ATLAS_LANDING` (`off` disables the `/` redirect), `HERDR_WEB_URL` (web UI base URL, loopback only), `HERDR_WEB_TOKEN` (shared token for the web UI).

### Verification status

The documentation in this entry was written by reading the source on 2026-10-07; no live browser or runtime result is claimed. Behavior verified by reading the source on 2026-10-07 (file:line references are in `docs/architecture/atlas-colony.md`). Not observed here: a live end-to-end round trip on a clean machine (see `docs/ROADMAP.md`, In Progress).

### Fixed

- The `.atlas-build` stamp covers the whole vendored tree (not only `package.json`, `bun.lock`, `UPSTREAM.md`), and `atlas_herdr.py ensure` now rebuilds and restarts only the vendored server when the mirror is stale while a colony is already running (`action: restarted`, `reason: stale_mirror`; it builds first and a failed build leaves the running server untouched).

## 2026-10-06 -- atlas 10.1.2: updates no longer leave an old dashboard running

### Fixed

- After updating atlas, a dashboard daemon started by an older plugin version
  kept serving its old UI on port 7421, because `ensure_daemon` reused any
  daemon whose database matched. `/api/health` now reports the plugin
  `version`; `ensure` replaces a daemon whose version is missing or older than
  its own script's, and keeps a newer one so harnesses on different versions do
  not restart each other's daemon. `stop_daemon` now stops only the listening
  process and waits for the old daemon to exit; it no longer signals browser
  or other client processes. Update, then restart the session (SessionStart
  runs `ensure`). Verified by an independent verifier: `pytest hooks scripts`
  2230 passed, 0 failed, and the new tests fail against the previous
  `ensure_daemon`. Not yet observed: a real upgrade from an older install on a
  user machine.

## 2026-10-06 -- atlas: Workboard v2 dashboard (static UI, SSE, /api/v2), BREAKING request guard

### Breaking

- The dashboard now guards every route and method: `Host` must be
  `127.0.0.1:<port>` or `localhost:<port>` (403), POST/PUT need
  `Content-Type: application/json` (415), a present `Origin` must be that loopback
  origin (403), and every mutation, `GET /api/v2/stream` and the sensitive GETs
  (`/api/v2/irc`, `/api/v2/colony/capture`, `/api/v2/colony/agent`,
  `.../transcript`) need the per-daemon `X-Atlas-Token` (401). The token is
  regenerated on each daemon start and delivered only as
  `<meta name="atlas-token">` in `GET /`; `?token=` works on the stream only.
  External callers that POST to the dashboard must fetch `GET /` first, read the
  token from the meta tag, and send `X-Atlas-Token` plus the JSON `Content-Type`.
  `/api/health` and `/health` stay token-exempt.
- `Access-Control-Allow-Origin` is removed from all responses and `OPTIONS`
  answers 204 with `Allow` only; cross-origin pages can no longer call the
  dashboard.

### Added

- New static-asset UI (`plugins/atlas/scripts/dashboard_ui/`) replaces the inline
  `UI_HTML` page: nine pages (Overview, Activity, Health, Colony, Work, IRC,
  Self-improvement, Projects, Settings) on one design system, no build step and no
  CDN.
- `GET /api/v2/stream` (SSE: hash-gated `colony`, `todos`, `irc`, `health`,
  `tick`, 15 s heartbeat, 8 s polling fallback) and 21 `/api/v2` routes in
  `atlas_dash_colony.py` (colony, IRC, todos) and `atlas_dash_insights.py`
  (projects, overview, health, activity, improve, prefs).
- `POST /api/v2/colony/send`: interactive `claude`/`omp` panes are typed into;
  shell, python, node and other non-harness panes are refused with 409; headless
  `-p` mux workers are queued as board notes.
- Health returns policy enforcement (`gate_deny`, `gate_block`) as a stream
  separate from real failures.
- Worker inbox delivery: queued board notes reach a mux worker as hook
  `additionalContext` from the PostToolUse branch of `dispatch_tripwire.py`
  (`hooks/worker_inbox.py`); omp receives it through the existing hook bridge
  (`dispatch_tripwire.py` is a bridged hook), with no `omp/index.ts` change.
  Messages carry `status: queued|read|delivered|refused`
  (`queued`/`read` for `-p` workers, `delivered` when typed into an interactive
  pane, `refused` for a shell pane). `POST /api/v2/colony/send` returns 409 on
  refusal; `POST /api/v2/irc` returns HTTP 200 with `ok:false` and
  `error:"pane_not_steerable"`.
- Settings connector credential form and Agents editor are present in the v2
  UI: password inputs (set/missing only, nothing echoed, token carried, unsaved
  draft guard) post to `POST /api/connectors/env`; the Agents editor saves or
  resets per-project overrides through `POST /api/agents`.

### Changed

- `plugins/atlas/skills/atlas-orchestrate/references/dashboard-api.md` rewritten
  from `atlas_dashboard.py`, `atlas_dash_colony.py`, `atlas_dash_insights.py` and
  `dashboard_ui/`: request guard, legacy and v2 routes (21 v2), SSE events and the
  8 s polling fallback, pages, prefs file, shortcuts, design tokens, components.
- `plugins/atlas/README.md` and `plugins/atlas/references/connector-config-flow.md`
  no longer describe the removed inline page or polling as the update path.
- New `docs/architecture/atlas-workboard.md`: overview, information architecture, OpenRig-derived
  concepts and an OpenRig-to-atlas mapping table. Full detail in
  `plugins/atlas/CHANGELOG.md` [Unreleased].

## 2026-10-06 -- atlas: minimal-task worker tier, deterministic reports, header/phase/colony gates

- New `atlas:runner` agent and `contracts/worker-protocol.json`: singular,
  step-driven tasks for cheap low-effort models; every dispatch requires a
  `REPORT:` container; SubagentStop `worker_report_gate.py` and omp
  `worker-report.ts` enforce it. `completion_gate` gains (n)(o)(p); omp gains
  an agent tool guard; footprint arming; connector status tools work without
  credentials. Docs audited claim-by-claim and corrected (see
  `plugins/atlas/CHANGELOG.md` [Unreleased]).
- omp now calls `omp_runstate.py begin` on every main-session turn
  (`before_agent_start`), so a session that continues after a Stop gets a new
  open run and the DB gates (`dispatch_tripwire` `current_run_id`) keep firing;
  calls are serialized on one promise tail.

## 2026-10-06 -- advisor board import is idempotent

- omp replays the whole message history into the advisor gate's `context`
  handler on restart/resume, and the in-memory dedupe was lost, so each replay
  re-added every note as a new pending board item (126 items for ~60 notes).
- `atlas_todo.py add --unique` returns the existing item (`duplicate: true`)
  for the same session and exact content in any status; the gate now uses it.
- The omp recall gate persisted nothing, so resuming a session re-armed it and
  forced a second claude-mem recall. `omp/mandates.ts` now shares the Python
  gate's per-session marker (same directory, filename scheme, `O_EXCL` create);
  the same session id stays satisfied after `session_start`/`session_switch`,
  a new id must still recall, and no session id or an fs error fails open to
  the in-memory gate.
- omp model-override guard: on a marketplace install the pinned colony agents
  are not discovered, so omp resolves the child to the parent's live model and
  the `before_subagent_spawn` handler denied every atlas dispatch as an
  override (`overrides model with 'anthropic/claude-sonnet-5-5:low'`). A
  selector equal to `ctx.model` (`provider/id`, optionally one thinking-level
  suffix) is now no override; other concrete selectors still deny.

## 2026-10-05 -- atlas 9.5.1: IRC no longer denied by the delegation gates; IRC mirrored to the project board; stale plugin root

- `write agent://<name>` (IRC) and `write xd://...` reach the hooks as a `Write`
  whose path is a URI. In an orchestrating session `dispatch_tripwire` denied
  every IRC message as an inline edit of target code, the inline-op counter and
  `completion_gate` counted them as shipped code, and the PostToolUse hooks
  (`docs_drift_watch`, `format_after_edit`) treated them as file edits. URI-scheme
  paths (`atlas_db.is_uri_path`) are now non-file writes everywhere; real source
  writes are still denied. Regression tests in `hooks/` and `scripts/test_atlas_db.py`.
- omp extension: IRC messages are appended to the project board
  (`.atlas/.run/board/<sender>.jsonl`, delivered messages only), so colony
  conversation is stored in the project and readable with `atlas_todo.py notes`.
- omp extension: `ensureClaudePluginRoot` replaces a stale `CLAUDE_PLUGIN_ROOT`
  (a long-lived omp process keeps the pre-upgrade cache path; the board CLI
  was unresolved for workers). Restart omp after a plugin upgrade.
- README.md rewritten as a current reference (install for Claude Code and omp,
  hooks, skills, agents, connectors, colony, troubleshooting).

## 2026-10-05 -- Local System One model on ambiguous prompt arming and turn scoring

- Ambiguous user prompts can be classified by a local Ollama System One model
  (`plugins/atlas/hooks/prompt_decision.py`, default `http://127.0.0.1:11434`,
  model `nimble`, 4 second timeout). Stack traces, strong engineering verbs,
  and a common verb plus a file, path, or declaration still arm from the regex
  with no model call. A conversation label at confidence >= 0.7 vetoes a
  generic-noun arm. A `code_change` or `investigation` label at that
  confidence can arm a regex miss only when the prompt also names an
  engineering object (a gate, a hook, a test, a schema, a file extension).
  A bare question is not promoted. Timeout, low confidence, a bare defect
  label, and `ATLAS_DECISION=off` keep the regex answer.
- Completion-gate conditions, the dispatch tripwire, recall, bash advice, and
  fallow stay code. They are not model calls.
- `typesafe_client` scores against an explicit loopback `ATLAS_TYPESAFE_URL`
  with no API key and no `Authorization` header. The hosted default still
  requires `TYPESAFE_API_KEY`. Set `ATLAS_TYPESAFE_MODEL` to the local tag.
- Turn-scoring questions are one observable each. Three stored judgment ids
  (`literal_ask_delivered`, `done_claim_unverified`, `buried_decision`) are
  folded in code. The doctor still mines those ids.
- Measured on this machine: warm nimble choice about 190ms; a cold load about
  3 seconds. A sandbox slugify task scored `code_change` at confidence 0.978,
  and the reply nouls for a quoted pytest count were 0.998. Hook replay of
  that tree blocked completion on condition (m) and allowed the Edit.
  Detail: `docs/architecture/atlas-turn-scoring.md` and `plugins/atlas/CHANGELOG.md`.

## 2026-10-05 -- Skills and agents rewritten to Anthropic's agent-skills best practices; omp mux/hook parity audit

Marketplace `4.5.1`; atlas `9.0.0`.

- All 47 SKILL.md descriptions rewritten third person with a "Use when ..."
  clause, each <=400 chars (was 29 over 400, 2 over the 1024 hard limit; 21
  had no when-to-use clause; 3 were first/second person). Total preloaded
  description+when_to_use chars across all 47 skills, measured with a YAML
  parser against HEAD: 29074 -> 17454 (about -40%), saved on every session
  start.
- 46 reference files over 100 lines gained a table of contents; 42 orphaned
  reference files are now linked from their SKILL.md; no reference requires
  another through a markdown link, and every `${CLAUDE_PLUGIN_ROOT}` path was
  kept literal (141 directives in 8.7.1, 141 now); all 12 agent descriptions
  reworded to the same third-person/"Use when" shape.
- New `TestAnthropicSkillChecklist`/`TestAnthropicAgentChecklist` conformance
  tests (35 in the module) enforce the format going forward. An independent
  verifier found the orphan-file test passed with an orphan present; it was
  tightened and now fails on one.
- Two older defects fixed on the way: `atlas-orchestrate/references/hooks-automation.md`
  pointed at an `install_hooks.py` path that never existed, and
  `atlas-dogfood`'s description was invalid YAML.
- omp/mux parity fixes: `atlas_mux.py` now forwards 18 lead environment
  switches into tmux colony worker panes (was 2; a tmux pane does not inherit
  the spawning client's environment, so switches like `ATLAS_MANDATES=off`
  were silently lost); omp plugin-enablement detection now reads
  `~/.omp/plugins/omp-plugins.lock.json` instead of only
  `~/.claude/settings.json`; the omp output style no longer injects Claude's
  `outputStyle` override line or a broken `TodoWrite`-gating paragraph.
- No skill was renamed and no frontmatter key was removed; `bun test` (245
  pass) and the atlas hooks and scripts pytest suites verify the change, but
  the omp-side fixes were not exercised in a live omp session, and the user's
  installed omp plugin cache (8.6.0) only picks up 9.0.0 after an upgrade or
  reinstall from the marketplace. Full detail in `plugins/atlas/CHANGELOG.md`.

## 2026-10-03 -- omp colony dispatch no longer self-denies; prompt prefix is stable; tool state stops tripping the delegation gate

Marketplace `4.5.1`; atlas `8.7.1`.

- Fixed five false denies that sent the omp lead off the atlas roles on a fixed
  three-module task (model-override expanded-pattern compare, `xd://` writes counted as
  inline edits, `ToolSearch` demanded for the TOOLS block, batch `context` dropped by the
  tripwire, tool-state dirs counted as lead-written code). Per-run counts 3-4, 1-5, 2-3,
  2-3 and one false gate block, all 0 after. Details in `plugins/atlas/CHANGELOG.md`.
- The omp output style, a new lead addendum and the recall line render once per session
  and stay frozen, removing one 54,956-token cache rewrite observed in a transcript.
- Claude Code behavior is unchanged: its output style, agents, skills, commands and
  hooks.json are byte-identical; `dispatch_tripwire.py` gained two branches that only
  run when the omp bridge sets `ATLAS_TOOLKIT_LOAD=omp`.
- Fixed the tmux colony (`atlas_mux`) for omp: a worker is a standalone `omp -p` that omp
  reports as a main session, so it was armed as an orchestrator from its own task prompt
  and every edit it was spawned to make was denied (one baseline worker left its module
  a stub). Workers now carry the leaf marker `ATLAS_WORKER_NAME` through the bridge
  (`ATLAS_ENGINE_ARM=off`, no Python hook changed) and the delegation check. `atlas_mux`
  can pin workers to one atlas tree (`--omp-extension` / `ATLAS_MUX_OMP_EXTENSION`;
  unpinned they load whichever atlas omp has installed) and forwards the lead's
  `ATLAS_DB` and `ATLAS_GATE` into the pane.
- Measured cost and time deltas (-26%, -22% median) are **not statistically
  significant** at n=2 per side; the mechanism counts are the evidence.

## 2026-10-02 -- atlas runs its definition-of-done gate, ingest, chronicle and tripwire rules in omp

Marketplace `4.5.0`; atlas `8.7.0`.

- `plugins/atlas/omp/stop-bridge.ts` bridges `session_stop`, `session_shutdown`
  and `auto_compaction_start`; `scripts/omp_transcript.py` converts omp sessions
  to the Claude transcript shape and `scripts/omp_runstate.py` records the run
  state the gate needs, so the unchanged Claude hooks run in omp.
- Each gate condition (a)-(l) is tested individually on omp-derived state;
  `dispatch_tripwire.py` dispatch-spec, one-GOAL and production-edit denies are
  tested against the real hook through the bridge.
- Fixed a per-ingest temp-directory leak in the detached ingest child.
- `docs/architecture/atlas-harness-parity.md` rows moved from gap only where tested; memory
  capture's durable write and the connector watch are not shown on a live omp run,
  and the inline-op, production-edit and dispatch-spec denies are tested against
  the real hook but not observed live.
- Fixed: the inline-op threshold deny never fired in omp (the bridge skipped the
  tripwire's PreToolUse for Read/Grep/Glob/Bash); plaintext session copies are now
  deleted after use; a main conversion no longer deletes a running subagent's
  transcript. `dispatch_tripwire.py` gained one env-gated guard
  (`ATLAS_NATIVE_POLICY=off`, set only by the omp bridge); unset, Claude Code is
  unchanged.

## 2026-10-01 -- One contract per rule across Claude Code and omp, omp output style, tool mandates, tmux colony mode

Marketplace `4.4.0`; atlas `8.6.0`.

- `plugins/atlas/contracts/` holds the native-tool, mandate and tool-name
  contracts; the Python hooks and the omp extension both read them, and both
  test suites run the same shared cases.
- omp main sessions receive the atlas-orchestrator output style rendered from the
  single `.md` source (`omp/style.ts`); subagents do not.
- claude-mem recall and ponytail-before-commit mandates in both harnesses
  (`ATLAS_MANDATES=off`).
- `scripts/atlas_mux.py`: opt-in tmux colony mode (`ATLAS_MUX=tmux`).
- `omp/hook-bridge.ts` runs the bridgeable Claude Code hooks from
  `hooks/hooks.json` in omp (session boot, prompt optimizer, bash advisor, fallow
  gate, format-after-edit, docs-drift watch); `contracts/hook-bridge.json` lists
  the rest and why.
- omp now also has: a worker output-token clamp (the cause of subagent HTTP 402s),
  an advisor gate that turns advisor concerns into board items and blocks stop
  until they are closed, `lean-ctx -c` shell routing, and a temp-file process
  transport for hooks.
- Both harnesses: exploration-only shell commands denied toward lean-ctx,
  claude-mem recall required once per session, shell-written code counted by the
  delegation gate. Session ingest fixed for subagent transcripts (Claude) and
  worker files (omp).
- `docs/architecture/atlas-harness-parity.md`: status per rule, a miner-measured paired
  benchmark, the open delegation-policy decision, and remaining gaps.

## 2026-10-01 -- Nudge-marker, ingest dispatch-name, and omp indentation fixes

Marketplace `4.3.1`; atlas `8.5.1`.

- The tripwire's once-per-session native-tool nudge is no longer lost when the
  inline-op threshold deny replaces it; the marker is claimed only on print.
- Session ingest keeps dispatch identity (`name`, `subagent_type`, omp batch
  `names`) ahead of the 500-char summary cap, so `colony_adherence`'s
  named-dispatch rate measures real adoption.
- `plugins/atlas/omp/.editorconfig` pins tab indentation; omp's formatOnWrite
  had been reindenting those files to one space (content sniffing on a JSDoc
  ` *` line).
- Known limitations: plugin-supplied lean-ctx MCP servers are not detected
  (falls back to the nudge); marketplace installs still don't surface
  `omp/agents/` (deferred).

## 2026-10-01 -- Availability-aware native-tool enforcement, inline-op deny regression fix, colony adherence miner

Marketplace `4.3.0`; atlas `8.5.0`.

- Fixed (regression since 8.3.0): in `docs/` projects the Claude Code
  tripwire returned early for every native Read/Bash/Grep/Glob, so an armed
  orchestrator past the inline-op limit was never denied for them. Allowed
  native calls now reach the threshold deny; a deny replaces the nudge.
- Claude Code: native Grep/Glob are denied only when lean-ctx is reachable
  (binary on PATH AND a lean-ctx MCP server configured for the project); the
  deny names the `ToolSearch("select:mcp__<server>__ctx_search")` load step.
  Otherwise a one-time allow-nudge.
- omp: grep/glob deny arms per call only when a replacement is live in the
  session (`pi.getActiveTools()`): a bare `ctx_*` tool, or a lean-ctx `xd://`
  device plus the `write` tool. Binary-on-PATH alone no longer arms it.
- New `colony_adherence` miner in `atlas_doctor.py --mine`: per-harness
  native-reader share, delegation rate, and named-dispatch rate, with
  findings that name the enforcement surface. Baseline: Claude Code 0.784 /
  0.556, omp 0.989 / 0.804 (share / delegation).
- Verification: pytest 1649 passed / 3 skipped / 0 failed; bun 38 pass; hook
  subprocess smoke (nudge without MCP config, deny with `.mcp.json`); real
  omp runs (deny with full tools, allow-nudge with `--tools=grep`).

## 2026-10-01 -- Colony board safety, dispatch tripwires, native omp agents

Marketplace `4.2.0`; atlas `8.4.0`.

- Board safety (`plugins/atlas/scripts/atlas_todo.py`): a linked git worktree
  resolves to the main repo's board (workers with `isolation: "worktree"`
  previously wrote separate, invisible boards); the lead's TodoWrite mirror
  no longer reverts a worker's completed-with-evidence item or reopens a
  worker-claimed in_progress item; an unparseable
  `todos.json` is moved aside to `todos.json.corrupt-<ns>` instead of being
  silently replaced by an empty board. Locking was already correct (flock
  plus tmp+os.replace): 8 processes racing for 40 items produced exactly 40
  claims.
- New notes channel: append-only per-worker files
  `.atlas/.run/board/<owner>.jsonl` (one writer per file, no contention), with
  `atlas_todo.py note --owner <name> [--to <name|all>] [--item <id>] "<text>"`
  and `atlas_todo.py notes [--to <name>] [--since <ts>]`.
- `hooks/dispatch_tripwire.py` gains two `atlas:*` denies: a dispatch whose
  `model` param overrides the agent definition's own `model:` frontmatter
  (`inherit`/absent accept anything; unreadable definitions fail open), and a
  dispatch with no `name` (named dispatches hand a subagent the sibling roster
  and SendMessage). Both follow the existing `atlas:*` gating and
  `ATLAS_TRIPWIRE_HARD=off`; the name-required deny is lifted under
  `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`, where a named main-conversation
  dispatch launches as a teammate inheriting the lead's effort and cwd.
- Agent bodies call the board CLI through `${CLAUDE_PLUGIN_ROOT}`: Claude Code
  substitutes it inline in agent markdown bodies but does not set it in the
  Bash environment; the omp extension sets `process.env.CLAUDE_PLUGIN_ROOT` on
  load when unset, and omp subagents inherit it.
- Colony protocol prose: `## Colony protocol (siblings)` in
  `subagent-kit.md`, a Siblings paragraph in each `agents/*.md`, and lines in
  `output-styles/atlas-orchestrator.md` and `hooks-automation.md`. Stated
  plainly: Claude Code has no per-subagent thinking setting -- subagents
  inherit the session's thinking (per code.claude.com/docs/en/sub-agents), so
  worker cost there is controlled by the existing `model:`/`effort:`
  frontmatter.
- Native omp agents: `plugins/atlas/omp/agents/*.md`, generated by
  `bun plugins/atlas/omp/gen-agents.ts` from `plugins/atlas/agents/*.md`,
  carry omp-understood `thinkingLevel` (off/low/medium tiers) and ordered
  `model` lists with built-in fallbacks: `["@atlas-worker", "@smol"]` for
  workers, `["@atlas-verifier", "@default", "@smol"]` for the verifier tier,
  so the verifier falls back to the session's main model, not the cheapest
  one, and to `@smol` only when `modelRoles.default` is unset. `spawns: "none"`
  makes dispatch lead-only. omp discards the `model` of Claude-format plugin
  agents, so atlas agents previously ran on omp's default model. Optional
  `modelRoles.atlas-worker`/`atlas-verifier` in the omp config, plus a
  one-time nudge to name atlas task items (siblings address each other with
  `write agent://<name>`).
- `plugins/atlas/omp/package.json` makes `omp/` its own extension package;
  load it as a DIRECTORY (`omp --extension <abs>/plugins/atlas/omp`, or add
  that directory to `extensions:` in `~/.omp/agent/config.yml`). This replaces
  the previous `omp/index.ts` instruction; agents are only discovered from a
  directory entry.
- New omp todo mirror: on the main thread in a `docs/` project the extension
  mirrors the lead's omp `todo` plan into `<project>/.atlas/.run/todos.json`
  through `atlas_todo.py set --root <project> --session <omp-session-id>` --
  the omp counterpart of Claude Code's TodoWrite mirror; detached, fails open.
- Verification: `cd plugins/atlas && python3 -m pytest hooks/ scripts/ -q`
  -> 1625 passed, 3 skipped, 0 failed; `bun test plugins/atlas/omp`
  -> 35 pass, 0 fail; the generator is idempotent ("omp agent files up to
  date (12 files)"). Real omp runs proved the notes CLI (exit 0 with the
  environment unset at launch), the todo mirror (board held the lead's items,
  pending -> completed), and the model fallbacks (verifier tier resolved to
  the default model at :medium; unconfigured worker role fell back to
  `@smol`).

## 2026-10-01 -- Delegation mandate and native tool routing in Claude Code and omp

Marketplace `4.1.0`; atlas `8.3.0`.

- `completion_gate.py` gains condition (m), bringing the gate to thirteen
  conditions: main-thread non-docs code shipping with zero `Task`/`Agent`
  dispatches blocks once even without an orchestration flag. It is scoped
  to `docs/` projects, exempts sidechains, fails open on errors, and respects
  `ATLAS_GATE=off`.
- `dispatch_tripwire.py` denies native `Grep`/`Glob` in `docs/` projects
  with lean-ctx on PATH, including subagents, independently of orchestration.
  It points at `ctx_search`/`ctx_glob`; `Read`/`Bash` get one nudge per
  session toward `ctx_read` and `ctx_shell`/context-mode `ctx_execute`, with
  markers under `.atlas/.run/native_nudges/`.
- New `plugins/atlas/omp/index.ts` is the first atlas enforcement in omp:
  native `grep`/`glob` are blocked toward the lean-ctx MCP tools, `read`/`bash`
  get a one-time nudge, and `session_stop` blocks once for main-thread
  non-docs `edit`/`write` calls without a `task` dispatch. The extension is
  registered in `plugins/atlas/package.json` and documented in
  `plugins/atlas/omp/README.md`. Install with
  `omp --extension <abs>/plugins/atlas/omp/index.ts`, or add that absolute
  path to `extensions:` in `~/.omp/agent/config.yml`.
- Both harnesses use `ATLAS_TRIPWIRE_HARD=off` to disable native-tool
  enforcement and `ATLAS_GATE=off` to disable the delegation Stop gate.
- Measured in `~/.atlas/atlas.db` over 14 days: 62 omp sessions with zero
  orchestration flags, about 8.1k native read/grep/bash calls versus about
  400 lean-ctx calls; Claude Code had 410 native versus 255 ctx calls and
  three code-shipping runs with no dispatch. The new independent checks
  close the never-armed-run gap rather than adding another prose rule.
- Verification: `cd plugins/atlas && python3 -m pytest hooks/ scripts/ -q`
  -> 1598 passed, 3 skipped; `bun test plugins/atlas/omp/index.test.ts`
  -> 18 pass. Subprocess smoke confirmed (m) blocks an unflagged run,
  clears after a `Task` dispatch, denies `Grep`/`Glob`, and nudges `Read`
  once before staying silent.

## 2026-10-01 -- TypeSafe scoring enabled, omp ingest, scoring-error visibility

- Scoring enabled (`ATLAS_TYPESAFE_SCORING=on` in `~/.claude/settings.json`
  env; `TYPESAFE_API_KEY` comes from `~/.zshrc`, so hooks in GUI-launched
  Claude Code sessions will not see the key).
- `session_ingest.py --backfill-agent omp` ingests omp sessions (74 sessions,
  538 prompts live) so they can be scored.
- `--status` and the doctor `typesafe-scoring` WARN report recorded scoring
  errors. The `turn_quality` style metrics now count Claude Code sessions only.
- `docs/architecture/atlas-turn-scoring.md` names TypeSafe as a third-party processor of
  possible NPI under GLBA/Reg S-P (ZDR is enterprise-only) and how to exclude
  a project.
- First 14-day pass: 400 calls, 1.27M input tokens, 0 errors, `turn_quality`
  findings in the doctor. Full hooks + scripts suite: 1581 passed, 3 skipped.

## 2026-09-29 -- MCP connectors: server instructions, honest status, typecheck fixes

- Every node connector (auvik, blumira, cipp, connectwise, knowbe4, ninjaone,
  panos, paylocity, spanning, threatlocker, vanta) now sends MCP server
  `instructions`: what it covers, which list tool finds IDs, and "on
  401/403/440 or not-configured, call `<vendor>_status` once and report it".
  Claude Code's MCP Tool Search loads only tool names plus `instructions` at
  startup, so this is the one place tool-choice guidance always reaches Claude.
- `*_status` no longer claims "all tools are available at all times" /
  "registered upfront" while the credential gate lists only status and
  navigate (threatlocker, vanta, paylocity, panos, knowbe4, ninjaone).
- Blumira lists all domain tools once credentials resolve, instead of hiding
  them behind per-session `blumira_navigate` state; `blumira_back` removed.
- SDK floor raised to `^1.29.0` where it was lower.
- Typecheck: `@shared/*` alias fixed to `../_shared/*`, `_shared`'s SDK type
  import mapped to each server's `node_modules`, `rootDir` dropped from
  spanning, `as unknown as` casts in blumira/spanning. `tsc --noEmit` is 0
  errors in all 11 servers.
- New `plugins/atlas/scripts/test_connector_protocol.py` boots every bundle
  unconfigured over stdio and asserts instructions, a callable status tool,
  and no false availability claim. Result with the wiring suite: 13 tests OK.
- Root cause of "tools missing" in live sessions: the installed atlas 8.0.1
  predates the `_env/load.mjs` change that reads `~/.config/atlas/atlas.env`,
  so keys stored only there never reach the server. Ships with the next
  release.

### Wave 2: McpServer, validated input, live auth checks

- All 11 node connectors moved from the low-level `Server` +
  `setRequestHandler` to `McpServer.registerTool` (MCP TS SDK 1.29 guidance).
  Tool names are unchanged (baseline-diffed per bundle); every tool carries
  `title`, `readOnlyHint` and `destructiveHint`.
- Input validation: new `mcp_servers/_shared/zod-shape.ts` converts each tool's
  existing JSON `inputSchema` to zod, so the SDK rejects wrong-typed arguments
  ("Input validation error") before any vendor call. Unsupported schema
  features throw at startup. Tests: `_shared/__tests__/zod-shape.test.ts` (9).
- Every `<vendor>_status` makes one live authenticated read (10 s cap) and
  reports `Auth check: OK | FAILED HTTP <code> | SKIPPED`, so a rejected key
  shows up in status instead of "Configured" followed by 401s.
- Shared error envelope: bare "Authentication failed" errors classify as
  `FORBIDDEN` (was `INTERNAL_ERROR`); FORBIDDEN hints now say to stop retrying;
  credential-named fields in vendor error bodies are redacted (ThreatLocker's
  440 body echoed the API token). PAN-OS REST 401 with no PAN-OS code now
  classifies as `FORBIDDEN` (was `VENDOR_ERROR`).
- auvik, connectwise and cipp import the canonical `_shared` modules; their
  drifted `src/_shared` forks are deleted. connectwise/cipp `npm run build`
  now type-checks with tsc and emits `dist/` with tsup (plain tsc does not
  rewrite `@shared`).
- NinjaOne: EU/OC/CA/US2/FED tenants were routed to the US base URL because
  the region fallback never ran; fixed in `src/utils/client.ts`. The 11
  failing ninjaone tests are fixed (178 pass). vitest configs in blumira,
  connectwise and ninjaone exclude `node_modules.nosync.noindex`, which was
  pulling vendored dependency test files into the run.
- Shared server scaffolding: `_shared/mcp-server-kit.ts` (tool registration,
  navigate, credential-gated status, auth-check timing/formatting),
  `_shared/server-entry.ts` (stdio/HTTP entry, health, signals) and
  `_shared/clean-env.ts` replace per-server copies; ninjaone/knowbe4
  `callTool` and the ThreatLocker domain handlers are name -> handler maps.
  Stdio probes are byte-identical before/after each refactor. New
  `.fallowrc.json` excludes the generated `plugins/atlas/mcp/*/server.mjs`
  bundles; `fallow audit` passes with 0 introduced dead code, complexity or
  duplication. Fixed copy-paste tool titles ("Vanta: panos ..." in panos and
  paylocity).
- Live read-only smoke (real credentials, counts and status codes only):
  ninjaone and connectwise authenticate and return data; threatlocker (440 on
  every instance b-h), vanta, knowbe4 and panos (401) have rejected
  credentials; auvik, blumira, cipp, spanning and paylocity have no
  credentials configured in any source.

## 2026-09-29 -- Atlas TypeSafe turn scoring and `turn_quality` miner

- Added `docs/architecture/atlas-turn-scoring.md` and the feature it documents: model-scored
  reply judgments (`turn_scores`), the `turn_quality` doctor miner with
  predictive-value reporting, metric findings, the `typesafe-scoring` WARN
  check, three `ATLAS_TYPESAFE_*` knobs, and the `TYPESAFE_API_KEY` entry in
  `.env.template`. Live smoke: 5 calls, 34 rows, 18,364 input tokens on one
  session; 0 findings (below the 20-turn minimum). See
  `plugins/atlas/CHANGELOG.md`.

## 2026-09-29 -- Atlas Orchestrator output style rewritten from transcript evidence

- Rewrote `plugins/atlas/output-styles/atlas-orchestrator.md` against
  https://code.claude.com/docs/en/output-styles.md and a mining pass over
  `~/.claude/projects` and `~/.omp/agent/sessions`. Top measured failures:
  `done` on an answer in the wrong shape or missing a named deliverable
  (~12 Claude sessions, 12 omp), users repeating the same correction (3-49x
  in 9 omp sessions), scope drift and reverting unrelated changes, edits
  aimed at the plugin cache, code-only verification of UI bugs ("still
  broken", 5x), missing headers on resumed replies (~16% in the largest
  project), and completion-gate loops on docs/CHANGELOG drift (155 blocks in
  one project). Each now has a dedicated rule; the glyph table, ASCII section,
  and todo section were compressed since the style is sent on every request.
  `session_boot` and `atlas_doctor` now describe the explicit-user-`outputStyle`
  case as a risk (docs say the plugin style wins; atlas 5.25.0 observed header
  loss) instead of asserting either. Full hooks + scripts suite: 1573 passed,
  3 skipped.

## 2026-09-28 -- atlas scaffolding now propagates tool routing to new/existing repos; test-isolation bug fixed

- atlas-setup's `scaffold_docs.py` scaffolded `AGENTS.md`/`CLAUDE.md` from
  static templates that carried zero tool-routing guidance
  (`grep -r 'context-mode|lean-ctx|claude-mem' skills/atlas-setup/templates/`
  returned nothing), so every project atlas-setup scaffolded got no
  claude-mem/context-mode/serena+lean-ctx/ponytail routing rules in its own
  docs, even though the atlas plugin's own skills were fully wired
  internally. Added `ensure_tooling_block()`: inserts a marker-delimited
  `<!-- atlas-tooling -->` block into `AGENTS.md` (full canonical routing
  rules) and `CLAUDE.md` (short cross-reference, per that template's own
  no-duplication rule) on first scaffold, and replaces the span in place on
  every later run so a content change propagates to already-scaffolded
  repos. Verified live: fresh empty repo (block inserted both files), a repo
  with a pre-existing hand-written `AGENTS.md` (block appended, existing
  content untouched), an idempotent re-run (`tooling block unchanged`, one
  marker pair, no duplication), and a direct content bump
  (`tooling block updated`, old span replaced, hand-written content
  preserved). `python3 -m pytest skills/atlas-setup/scripts/test_scaffold_docs.py -q`
  -> 13 passed (unchanged).
- `atlas_doctor` gained a `context-tooling` check (C11): reads the current
  project's `AGENTS.md` for the `<!-- atlas-tooling -->` marker planted by
  the above. Given **WARN severity**, a new field on `add()`'s result dict
  that both `failed = [...]` filters in `main()` and the `--hook`
  SessionStart-warning path now exclude -- this is a signal about the
  *consuming project*, not the plugin install, and would otherwise print
  "ATLAS-DOCTOR WARNING: plugin is unhealthy" on every session start in any
  repo predating atlas-tooling, a user-visible regression caught before
  merge. Two tests exercise the severity-filtering logic itself (both stub
  `run_checks` with a synthetic warn-severity result, since this class's
  shared fixture is a deliberately-unhealthy sandbox): one shows `--hook`
  exits 0 with no warning text when only the warn-severity check fails, the
  other shows `CHECK` mode prints `WARN  context-tooling ...` without
  flipping the `HEALTHY` summary or exit code. Neither exercises the check
  against a real repo's `AGENTS.md` end-to-end beyond the direct
  `check_context_tooling()` unit tests.
- `atlas_db.context_tool_health()`'s per-server IN-list grew from
  `('context-mode','claude-mem','ponytail')` to include `'lean-ctx'` and
  `'serena'` (confirmed as the real `tool_calls.server` values against the
  live `~/.atlas/atlas.db`). Re-running the query with the new IN-list
  against that same DB (1718 sessions, 2026-04-16 to 2026-09-28) gives the
  first-ever visibility into their usage: `lean-ctx` 3333 calls / 113 errors
  (3.4%) / 136 sessions (7.9% of all sessions); `serena` 99 calls / 14
  errors (14.1%) / 26 sessions (1.5%). For comparison, the two tools already
  in the IN-list: `context-mode` 3848 calls / 194 errors (5.0%) / 379
  sessions (22.1%); `claude-mem` 145 calls / 28 errors (19.3%) / 88 sessions
  (5.1%). No historical baseline exists for lean-ctx/serena before this
  change (they were invisible to this telemetry), so there is nothing to
  compare these first numbers against; serena's 14.1% error rate and
  claude-mem's 19.3% are both notably higher than context-mode's and lean-
  ctx's, and are flagged here as open questions, not fixed in this pass.
- Fixed a cross-file test-isolation bug: `hooks/test_status_contract.py`'s
  `BootMainStyleTest.setUp()` replaced `sys.modules["atlas_curator"]`/
  `["atlas_memory"]` with `MagicMock`s to isolate `session_boot.main()` but
  never restored them, so any later test in the same pytest process doing
  `import atlas_curator` (`scripts/test_atlas_curator.py`) got the mock
  instead of the real module, silently defeating
  `mock.patch("atlas_curator.shutil.move", ...)`. Reproduced
  (`pytest hooks/ scripts/test_atlas_curator.py` -> 2 failed;
  `pytest scripts/test_atlas_curator.py` alone -> 38 passed; bisected to
  this one file), fixed with a `tearDown` restoring the original
  `sys.modules` entries. Full combined suite:
  `pytest hooks/ scripts/ skills/atlas-setup/scripts/ -q` -> 1560 passed, 0
  failed (was 2 failed, 1540 passed before this fix).
- Confirmed the fork/branch audit for this pass: `gh api
  repos/w159/tech-tools/forks` shows one fork,
  `henssler-financial/tech-tools`, 0 commits ahead / 69 behind (stale
  mirror, nothing to port). `git diff main...origin/atlas-marketplace-hardening`
  across all 16 `plugins/atlas/**` paths it touches is fully superseded by
  main (bash_advisor already replaces bash_guard, `atlas-validate` already
  exists as a richer skill, etc.) -- zero ports needed, safe to delete.
  Live `context_tool_health()` query against `~/.atlas/atlas.db` shows the
  session cache-hit ratio rose from 0.912 (older half, Apr 16 - Jul 15) to
  0.980 (newer half, Jul 15 - Sep 28). That trend is measured, real, and
  favorable, but the *cause* is not isolated: prompt cache-hit rate also
  moves with harness version, model, and session length, and nothing in
  this telemetry separates a tool-routing effect from those. Read it as a
  directional signal, not proof that context-mode/lean-ctx adoption alone
  drove it. The adoption baseline itself is the real unmeasured-footprint
  gap this pass closes visibility into: context-mode in ~22% of sessions,
  claude-mem in ~5% (with a 19.3% error rate), lean-ctx in ~7.9%, serena in
  ~1.5% -- most sessions in this history used none of the code-nav pair at
  all, which this changelog entry's `context-tooling` doctor check and
  scaffold-time routing block exist to start correcting going forward, not
  retroactively.

## 2026-09-28 -- atlas doctor surfaces session cache health; setup docs close lean-ctx check gap

- atlas_doctor: `atlas_db.context_tool_health()` (cache-read share plus
  call/error counts for context-mode/claude-mem/ponytail) was documented for
  the manual audit lens but never surfaced by the doctor itself -- the
  `--mine` path covered per-tool error rates (`tool_error_rate_high`) but
  nothing reported a low session cache-hit ratio. Added the
  `cache_hit_ratio_low` miner (registered in `MINERS`): fires MED,
  dimension "context efficiency", when `cache_hit_ratio` < 0.5 with at least
  100k tokens of cache+fresh input, so thin or codex-only histories stay
  quiet; the ratio is the remeasurable baseline the self-telemetry lens
  prescribes. Test: `test_low_cache_hit_miner` (thin DB silent, low ratio
  fires with metric 0.0, healthy ratio silent). `python3 -m pytest
  plugins/atlas/scripts/test_atlas_doctor.py plugins/atlas/scripts/test_atlas_db.py -q`
  -> 139 passed.
- atlas-setup checks-matrix: the doctor's eight checks are install-integrity
  only, and none of the session-augmentation trio / code-nav pair appeared in
  the matrix. Added an "Additional surface checks" bullet documenting the
  real per-tool check surface (session_boot absent-list for the trio,
  `tool_routing.scan_stack` for serena's `.serena/project.yml` `languages:`,
  `lean-ctx doctor` effective roots for lean-ctx) and that these do not
  affect the doctor's exit code.
- atlas-setup install.md Stage 1: lean-ctx had a mention where serena had a
  concrete check; added the `lean-ctx doctor` effective-roots reachability
  check inline in the minimum-bar list.
- atlas-setup repair.md: documented `--fix`'s actual scope explicitly -- it
  repairs plugin/marketplace install state only and has no MCP remediation
  for any of the five tools (claude-mem/context-mode/ponytail/serena/lean-ctx
  equally); the repair for a missing MCP entry is the install command from
  install.md Stage 1. No code change: there was no existing per-tool MCP
  remediation pattern in `apply_fixes` to extend, and `plugin-health.py` is
  read-only by design (skill/agent counts), so no speculative remediation was
  invented.

## 2026-09-28 -- atlas and programmer hook reliability and gate integrity pass

Driven by an evaluation of both plugins (hooks, skills/agents, connectors)
and a feedback report of the programmer plugin blocking prompts. Every item
below has a verified entry in `.atlas/.run/findings.json` with the test
command that proves it. Delivery is source-only: users must reinstall the
atlas and programmer plugins for the fixes to take effect.

- programmer 0.2.1: the Pragmatic Programmer nudge was a `type: "prompt"`
  UserPromptSubmit hook. Prompt hooks can only return `{ok, reason}`
  (code.claude.com/docs/en/hooks, "Response schema"), cannot emit
  `additionalContext`, and `ok: false` on UserPromptSubmit ends the turn.
  The hook therefore stopped subagent hand-backs, task notifications, and
  meta-questions with "Operation stopped by hook". Replaced by the
  deterministic command hook `hooks/tpp_nudge.py`, which always exits 0 and
  also removes one model call per prompt.
- atlas completion_gate: conditions (a) evidence and (b) verified finding
  now only credit artifacts produced during the current run (file mtime and
  `verified_at` at or after run start). Previously one stale file and one
  stale row satisfied both forever.
- atlas_hook_guard: throttle, circuit-breaker, and emit-dedupe state updates
  hold a bounded `fcntl.flock` and write atomically. Parallel Stop hooks
  (the docs state all matching hooks run in parallel) could lose updates.
- atlas_dashboard `serve` refuses a non-loopback `--host` unless
  `--allow-remote` is passed; the dashboard has no auth and shows data from
  a GLBA / Reg S-P regulated environment.
- Agent definitions: the Write-disallowed database audit agents and
  db-prober no longer instruct themselves to write files; they return their
  reports and atlas-db-audit persists them. verifier and explorer state they
  must be dispatched fresh. A contract test enforces the read-only rule.
- dispatch_tripwire: no longer denies orchestrator writes to the system
  temp dir, and accepts plural spec labels (`DELIVERABLES:`).
- prompt_optimizer: ignores subagent hand-backs and task notifications, so
  they no longer re-arm orchestration or inject the orchestrate nudge.
- completion_gate stays silent while a `subagent`, `workflow`, or `teammate`
  entry in the Stop input's `background_tasks` is still in flight (shell and
  monitor tasks never suppress it), its `atlas_finding.py` hint now includes
  the required `--title`, and `python -m unittest` counts as a test run.
- README: the blanket "hooks fail open" claim is replaced with the actual
  fail-closed hooks, and documents the two writers of the orchestrating
  flag the completion gate depends on.
- Not changed, by decision: atlas-ship, atlas-worktree, and atlas-commit keep
  model invocation. Other skills compose them, and
  `disable-model-invocation` would block those callers.
- Follow-up to the pass above, closing three residual gaps left open by it:
  - completion_gate's orchestration flag (`atlas_db.mark_orchestrating`) is
    armed by `prompt_optimizer.arm_orchestration` and two `dispatch_tripwire`
    call sites, both of which fail-open silently on a DB write error so a
    genuinely-orchestrating session could go ungated with zero telemetry
    distinguishing that from a session that legitimately never orchestrated.
    All three call sites now record one `friction_events` row
    (category `orchestration_flag_arm_failed`) before falling through to the
    existing fail-open return; the friction write itself is guarded so a
    doubly-failing DB still cannot raise out of the hook. Tests force
    `mark_orchestrating` to raise and assert both the friction row and the
    unchanged fail-open behavior (`hooks/test_prompt_optimizer.py`,
    `hooks/test_dispatch_tripwire.py`).
  - The "verifier and explorer must be dispatched fresh" doctrine (previous
    entry above) lived only as prose in `agents/verifier.md` /
    `agents/explorer.md`, with no test pinning it -- a future edit could
    delete the sentence unnoticed. `hooks/test_atlas_contract.py` gained
    `test_verifier_and_explorer_refuse_forking`, asserting both files still
    carry the fresh-dispatch commitment independent of whether
    `skills/atlas-orchestrate/references/subagent-kit.md` is loaded.
  - `atlas-frontend` and `atlas-component` SKILL.md `paths:` globs were
    byte-identical on two entries (`**/*.tsx`, `components/**`). `paths` is a
    real, if under-documented, SKILL.md frontmatter field that glob-matches
    edited files to scope auto-activation (agentscamp.com SKILL.md frontmatter
    reference; anthropics/claude-code#39105). `atlas-component` now scopes to
    `components/**` only; `atlas-frontend` keeps `**/*.tsx`, `**/*.css`,
    `**/*.scss` and drops `components/**`. `hooks/test_atlas_contract.py`
    gained `SkillPathsContract.test_no_two_skills_share_identical_paths_globs`,
    a fleet-wide regression guard against any two skills sharing a literal
    paths glob. Scope: this removes the literal-list duplication only. A
    `.tsx` file under `components/**` still matches both skills' remaining
    globs and both still co-activate for it -- the field has no documented
    negation syntax, so full mutual exclusion is not achievable this way, and
    arguably should not be: a reusable component is legitimately both a
    design-system concern and an interaction-state concern.
  - `test_atlas_contract.py`'s `_run_hook` did not isolate
    `ATLAS_HOOKSTATE_DIR`, unlike `test_completion_gate.py` and
    `test_nudge.py`, which already did. `CompletionGateContract`'s tests use
    fixed literal session ids (`no-such-run`, `s-block`, `s-quiet`), and
    `atlas_hook_guard`'s circuit breaker persists to disk keyed by session id
    (trips after 5 Stop events within 120s, with events under 2s apart
    collapsed): enough repeated runs of this suite against a real `~/.atlas`
    permanently silences `completion_gate.py` for that session id, not just
    in-process. Reproduced with a shared hookstate dir and >2s spacing
    between calls (needed since events under `STOP_EVENT_DEDUP_SECONDS`
    (2s) apart collapse into one) -- a genuine block goes silent after the
    5th call. Fixed: `_run_hook` now always points `ATLAS_HOOKSTATE_DIR` at
    a scoped `tempfile.TemporaryDirectory()` per call (or the caller's
    `hookstate=` dir, via `contextlib.nullcontext`, when reuse across calls
    is wanted) instead of the developer's real `~/.atlas/hookstate/`. New
    test `test_run_hook_isolates_the_circuit_breaker_across_calls` proves
    both directions with no sleeps: pre-seeding a shared dir's state file
    with `breaker_tripped: true` silences the gate immediately (the real
    read path `should_run` exercises), then a default call is made with
    `ATLAS_HOOKSTATE_DIR` forced to that same tripped dir in `os.environ`
    (`mock.patch.dict`, simulating a stale value inherited from a parent
    shell/CI env) and must still block -- proving `_run_hook` unconditionally
    overrides with a fresh dir rather than only setting the key when a
    caller passes `hookstate=` explicitly. Proven red against exactly that
    narrower regression (explicit override still respected, only the
    default path loses isolation) and green against the real fix.

## 2026-09-28 -- ThreatLocker connector gains policy, application, Config Manager, DAC, system-audit, and tag read tools

Marketplace threatlocker-mcp `1.5.0`; node-threatlocker `1.2.0`.

The connector covered computers, computer groups, approval requests, the
Unified Audit, and organizations; it had no way to examine what is actually
*configured* -- Application Control policies and applications, Config
Manager device-configuration policies, or the DAC Health Center's
storage/network risk findings. Added 11 new read-only tools, all following
the connector's existing names-not-GUIDs convention:

- `threatlocker_policies_list` / `threatlocker_policies_get` (Application
  Control policies via `Policy/PolicyGetByParameters` and `PolicyGetById`).
- `threatlocker_applications_list` / `threatlocker_applications_get`
  (`Application/ApplicationGetByParameters`, `ApplicationGetById`).
- `threatlocker_config_manager_configurations_list` /
  `threatlocker_config_manager_policies_list` (the device-configuration
  catalog and the Config Manager policies actually enforced per
  org/group/computer, via `CMConfiguration/CMConfigurationGetWithCategoryByIsEnabled`
  and `CMPolicy/CMPolicyGetbyParameters`).
- `threatlocker_dac_results_list` / `threatlocker_dac_item_get` (Defense
  Against Configurations Health Center risk findings, via
  `DACAnalysisResult/DACAnalysisResultsGetByParameters` and
  `DACAnalysisItem/DACAnalysisItemGetById`).
- `threatlocker_system_audit_search` (the Portal's own administrator/login
  audit trail via `SystemAudit/SystemAuditGetByParameters` -- distinct from
  the existing `threatlocker_audit_search`, which covers endpoint Unified
  Audit events, not portal admin actions).
- `threatlocker_tags_list` (`Tag/TagGetDowndownOptionsByOrganizationId`).
- `threatlocker_approvals_get_storage_approval`, added to the existing
  `approval_requests` domain (`ApprovalRequest/ApprovalRequestGetStorageApprovalById`),
  mirroring the existing app-control `get_permit_application` tool.

`resolvePolicy` and `resolveApplication` were added to
`mcp_servers/threatlocker-mcp/src/utils/resolve.ts`, following the existing
`resolveComputer` pattern exactly (case-insensitive exact-name match via
`.list({ searchText })`, GUID accepted as-is, fail closed with candidate
names on zero or several matches), so `threatlocker_policies_get` and
`threatlocker_applications_get` take a name, not only a GUID.

**Storage Control and Network Control policies are not covered.** Neither
has a documented list/get endpoint in the ThreatLocker KB or the live,
unauthenticated swagger fetched from two separate instances
(`portalapi.b.threatlocker.com` and
`portalapi.h.threatlocker.com/swagger/public/swagger.json`, 92 paths each,
identical tag sets: no `NetworkAccessPolicy` or `StoragePolicy` read tag;
the KB-documented `NetworkAccessPolicyInsert` doesn't appear at all). That
is weaker evidence than it first looks: the same live swagger also omits
`Policy/PolicyGetByParameters`, which this connector does ship, because it
is KB-documented -- the swagger is a known partial subset, not a complete
catalog, so its silence on Storage/Network Control proves the capability is
**unprobed, not confirmed absent**. Worded that way (not as a proven
limitation) in three places (`dac.ts` tool description, `manifest.json`
`long_description`, README/armada skill doc):
`threatlocker_dac_results_list` (category `storage-policy` /
`network-policy`) is the closest available read source for that posture
today, not a substitute for a real policy listing.

`plugins/atlas/mcp/threatlocker/server.mjs` was rebuilt via `npm run
bundle:atlas` so the deployed connector actually ships the new tools.

Two items surfaced during this work and were deliberately left untouched,
each flagged rather than silently fixed: (1) live swagger exposes
`GET /RingfencePolicy/{ringfencePolicyId}` on both instances, a dedicated
ringfencing-policy detail-by-id endpoint -- low priority, since
`ringfencingOptions` is already returned inline by `PolicyGetById`
(`threatlocker_policies_get`); (2) `src/domains/audit_log.ts`'s `ACTION_ID`
map uses `deny: 99`, but the live swagger's `ActionLogGetByParametersV2`
documents the `ActionId` enum as `Permit=1 | Deny=2 | DenyOptionToRequest=3
| InstallMode=4 | MissingCoreFiles=5 | Ringfenced=6 | AnyDeny=7` -- a
genuine, unresolved tension against the 2026-09-01 entry below, which
claims `99` was independently verified live. Worth a dedicated follow-up
with a working credential; not changed here.

Evidence: `npm run build && npx tsc --noEmit && npm test` clean in both
`mcp_node/node-threatlocker` (5 files / 23 tests) and
`mcp_servers/threatlocker-mcp` (2 files / 10 tests, 15 pre-existing
`@shared/*` rootDir lint errors unchanged). Standalone stdio boot of the
rebuilt bundle from an empty `/tmp` cwd with a dummy key: `initialize` ->
`{name: threatlocker-mcp, version: 1.5.0}`; `tools/list` -> 30 tools;
`tools/call threatlocker_policies_list` -> clean `{code: FORBIDDEN, message:
"HTTP 440", detail: TOKEN_REVOKED}` envelope, no stack trace, exit 0.
**Live-data verification was not possible**: the configured production key
(`plugins/atlas/.env`, prefix `6507...`) returns `HTTP 440 TOKEN_REVOKED` on
every instance b-h, confirmed directly via a real `threatlocker_status`
call against the live connector in this session. A second candidate file,
`~/.config/atlas/atlas.env`, was checked directly (length/prefix compared,
value never printed): it holds the byte-identical `6507...` key, and a raw
`curl` auth probe against instance h with it returned the same `HTTP 440
TOKEN_REVOKED`. Both credential sources are the one dead key. New request
bodies are therefore verified against the documented/live-swagger DTOs
only, not exercised against real data; findings.json entry
`threatlocker-policy-config-audit-expansion-2026-09-28`.


## [Unreleased] -- atlas-doctor/gate machinery: decisions survive re-mines, verdicts tell the truth, self-attestation no longer passes law 5

Four defects in atlas-doctor's machinery (one in `atlas_db.py`'s finding
store, three in `atlas_doctor.py`'s miners and remeasure loop) and one in the
completion gate, all surfaced by a doctor run fed its first fully enriched
facet set (264/264).

`upsert_finding` rewrote `status` and `created_at` on every re-mine
(`COALESCE(excluded...)` across all columns), silently resetting
accepted/rejected/applied verdicts to open - six decided tool-reliability
findings were reset mid-run before the fix was noticed. Decision and
provenance fields are now insert-only; evidence fields still refresh.
Regression-tested.

`remeasure()` judged every metric lower-is-better, so `verifier_coverage`
collapsing 0.381 -> 0.062 against a 0.7 target was recorded as verdict
"improved". Direction is now per metric (`HIGHER_IS_BETTER_METRICS`).

The missing-facets observability miner counted all history (1446 and climbing)
against a target of 0 that the all-time backlog could never reach even with
capture working - the real fix (capture hooks no longer silenced on blocked
Stops) was already live, so the metric read "regressed" forever. It now counts
only sessions from the last 14 days (`RECENT_WINDOW_DAYS`, shared with the
friction miner), the window
where a live capture hole can actually be seen.

The tool-error miner flagged by-design control flow as defects: Write's
read-before-edit gate rejecting a blind write (23% of 1857 calls), ctx_patch's
stale-anchor CONFLICT routing the caller through a re-read (47%), WebFetch
site-side failures (50%). Per-tool threshold overrides keep those out of the
findings list while a genuine defect on those tools still surfaces above the
higher bar.

The completion gate's condition (g) accepted any `status:"verified"`
findings.json entry stamped during the run as implementer pairing credit -
self-attestation, since the same session that shipped the code could write the
stamp. Runs shipped with implementer dispatches, zero verifier dispatches, and
no test command at all while the gate stayed green (average coverage across
recent orchestrator runs measured 0.06 against the 0.7 threshold). Credit now
requires an actually executed test-runner command in the run window
(pytest, vitest, cargo test, ...); a deterministic test remains the cheapest
valid pairing, which was the point of the doctrine change.

Follow-up (same session): the initial fix matched only `tool_name='Bash'`,
but this workspace's own CLAUDE.md mandates `lean-ctx`'s `ctx_shell` and
`context-mode`'s `ctx_execute`/`ctx_batch_execute`/`ctx_execute_file` MCP
tools for shell commands, reserving native Bash for mutating state and short
fixed output - so a run that followed that convention and ran pytest through
`ctx_shell` would have earned no (g) credit at all. `_tests_executed_this_run`
now also matches `target IN ('lean-ctx.ctx_shell', 'context-mode.ctx_execute',
'context-mode.ctx_batch_execute', 'context-mode.ctx_execute_file')`, derived
from `session_ingest.classify()`'s actual `mcp__<server>__<tool>` parsing.
Two regression tests cover the MCP-shell path directly.

Full suite: 1462 passed, 3 skipped, 75 subtests
(`python3 -m pytest scripts/ hooks/ -q` from `plugins/atlas/`). Consumers pick
up the fix on their next marketplace update / plugin reinstall.

Second pass (same day): condition (f)'s commit-scan extension was written, then
REVERTED after the premise failed checking. It paired a docs path with a commit
carrying one of the run's own non-docs paths, on the story that runs were being
blocked for docs they had already committed. Pulling the evidence instead of
trusting the story: for a session where (f) fired, `run_changed_paths` held no
docs path AND the commit touching its code (`5619171d`, gwh-firstrespondersapp)
carried no docs either - a correct block. With the false-positive class
unreproduced and the extension costing a `git log` per Stop plus path
normalization, it is rolled back to the dirty-tree cross-check and the finding
recorded open. The same check killed a claimed win: an initial note said the
gate's fail-open cascade was resolved per-condition; with `ATLAS_DB` pointed at
an unusable path the gate still exits silently (rc 0, empty stdout), so the
2026-07-09 lesson stays open.

Friction measurement was the other real defect found here. The
recurring-friction miner counted lifetime `friction_events`, so its baselines
could never be met however well behavior improved - it now shares
`RECENT_WINDOW_DAYS` (14) with the missing-facets miner. And sampling the
snippets showed the classifier minting signals from quoted text: fenced code and
markdown table rows are now stripped before matching, and `CORRECTION`'s `no,?`
arm was matching the fleet's own "no stop condition was hit" boilerplate.
Measured on the live corpus before the guard: user_correction 15 -> 9 matching
rows, the legacy `friction` bucket 5 -> 0, assumption_admission 51 -> 49
(assumption_admission is genuinely behavioral; user_correction was ~40% noise).

The remaining clusters got measured-cause fixes. context7: of its 19 errored
calls, 13 lacked the required `query` arg and 6 lacked `libraryName`, none of
the 19 carried both, and 17 of 25 successes carried both - the call shape
explains every recorded error, and it is now documented in
`capability-routing.md`. Credentials: where an installed copy reads them
(`ATLAS_ENV_FILE=${CLAUDE_PLUGIN_ROOT}/.env`, which resolves into a cache with no
`.env`) and the two failure shapes that must not be conflated (missing-var /
NOT CONFIGURED vs keys-present-but-stale 400 Invalid Token / TOKEN_REVOKED) are
documented in `.env.example` without machine-specific state;
`anti-rationalization.md` gained rows for after-the-fact assumptions and skipped
restatement.

Full suite after the second pass: 1467 passed, 3 skipped, 75 subtests (measured on the working tree; the 1469 figure was from the pass-2 gate tests, which were reverted with the (f) work).

Third pass (same session, after the second pass above): three more gaps in
condition (g), found during review rather than assumed fixed - the review
comments predate any fix, dispatching a verifier came after. First,
`hooks.json` runs `completion_gate.py` BEFORE `ingest_session.py` at Stop, so
`tool_calls` (populated only by ingestion) does not yet hold the CURRENT
turn's own test-runner command when the gate evaluates - an honest run got
blocked once, spuriously, self-correcting only on the next Stop cycle.
`_transcript_test_commands` now scans the raw Stop transcript directly (the
same technique `_latest_transcript_todos` already used for conditions i/k)
as a second signal OR'd with the DB query. Independently verified with
mutation-test proof (agent NarrowMouse); findings.json entry
`verify-9f9eaa2-completion-gate-transcript-fallback`.

Second, `_TEST_RUNNER_RE` matched any MENTION of a runner name anywhere in a
command string - `grep -n pytest .`, `ls pytest.ini`, `echo pytest` all
"earned" credit without running anything, which is exactly the
self-attestation shape this whole line of fixes exists to close. The regex is
now anchored to a command-start position (after `;`/`&`/`|`/`&&`/`||`/a JSON
`"command":`/`"code":` prefix/start-of-string). Independently verified with
mutation-test proof (agent SpontaneousFish); findings.json entry
`verify-7e4876b-test-runner-anchor-and-undated-transcript`.
`completion-gate-mcp-shell-credit-2026-09-24` covers the earlier MCP-shell
detection follow-up above.

Third, both callers search `json.dumps(...)` output, so an embedded newline in
a multi-line ctx_execute `code` string is JSON-escaped to the literal two
characters `\n`, never a real newline byte - the anchor's `\n` alternative
only matched a real newline byte, so an honest multi-line test run earned no
credit. Added a literal `\\n` alternative. Caught a vacuous test in the same
pass: the first version of the regression test called a helper that wrote its
own unrelated matching row, so the test passed even with the fix reverted;
fixed by isolating the row under test, then mutation-tested (fails without the
fix, passes with it). Independently verified with mutation-test proof
(agent ResponsibleRaccoon, including a mutation that re-introduced the
confounding call to reproduce the vacuous-test shape and confirm it would
wrongly pass); findings.json entry `verify-3bbce5a-test-runner-regex`.

Full suite after the third pass: 1471 passed, 3 skipped, 75 subtests
(`python3 -m pytest scripts/ hooks/ -q` from `plugins/atlas/`; a fresh
detached-worktree run by the verifier showed 1469 passed, 5 skipped -
benign environment-dependent fixture-skip variance, no failures either way).

## [Unreleased] -- mcp-gateway: one Entra-authenticated remote connector for every vendor (IN PROGRESS, not verified)

New package `mcp_servers/mcp-gateway/`: a single Streamable HTTP endpoint for
Claude Enterprise custom connectors. Entra ID is the authorization server
directly; the gateway only serves RFC 9728 protected resource metadata and
validates v2 access tokens. Each vendor bundle under `plugins/atlas/mcp/` runs
as a stdio child with only its own env prefix. Per-vendor app roles
(`<Vendor>.Read` / `<Vendor>.Write`, 26 total) filter `tools/list` and gate
`tools/call`; tools without `readOnlyHint: true` require Write. Every call is
audited (oid, upn, tool, decision), never arguments or results.

Azure (tenant Henssler Financial, RG `gwh-mcp-gateway-rg`): Entra app
"Henssler MCP Gateway" (appId `REDACTED-gateway-app-id`),
identifier URI `https://mcp.henssler.com/mcp`, v2 tokens, scope
`access_as_user`, redirect `https://claude.ai/api/mcp/auth_callback`, user
assignment required, admin consent granted. Hosting (ACR, Key Vault, Container
Apps) is being provisioned. Design and runbook: `docs/architecture/mcp-gateway-design.md`.

Status: gateway build/tests and deployment not yet verified. This entry is
updated when they are.

## [Unreleased] -- the boot harness the checklist required, which nothing had ever written

`AGENTS.md:95` makes `node test-mcp-tools.mjs <svc>` a mandatory propagation
check ("Boot test passes without tool-count regression"), `AGENTS.md:94` requires
its probes to still target tools that exist, and `AGENTS.md:77` lists the harness
itself as part of the product surface. The file did not exist. `.gitignore:154`
even carried an explicit `!test-mcp-tools.mjs` negation to keep it tracked - an
allowlist entry for a file nothing had ever created. Every connector change to
date passed that gate by never being able to run it.

It exists now: stdlib only, no test framework. It launches each connector exactly
as `plugins/atlas/.mcp.json` declares it - the Node connectors at
`plugins/atlas/mcp/<name>/server.mjs` over MCP stdio, `falcon` through its
`uv run --project plugins/atlas/mcp/falcon ...` entry - with placeholder
credentials built from scratch (`PATH`/`HOME` only, `ATLAS_ENV_FILE` pointed at
a nonexistent path), so no configured vendor secret in the parent environment
can reach a server and no probe can touch a live appliance. Four checks per
connector: **BOOT** (the bundle answers `initialize` + `tools/list`), **FLOOR**
(tool count has not regressed below the observed baseline recorded in the file),
**AGREEMENT** (any tool whose description starts `DESTRUCTIVE:` or
`VISIBLE-TO-OTHERS:` carries `readOnlyHint: false`, and no tool is missing
`readOnlyHint` entirely), and **SHAPE** (non-empty description, object
`inputSchema`). `node test-mcp-tools.mjs` probes every connector,
`node test-mcp-tools.mjs <svc>` probes one, `--list` prints the known names, and
an unknown name exits 2 with the valid names listed.

**The first run found a live mislabel.** `ninjaone_devices_service_control` -
"DESTRUCTIVE: Start, stop, pause, or restart a Windows service on a device
(POST /v2/device/{id}/windows-service/{serviceId}/control). Stopping a service
can take a production application offline" - shipped `readOnlyHint: true`.
`readOnlyHint` is the flag a client reads to decide it may run a tool without
asking the operator first, so the prose warned a human while the machine-readable
half invited unattended execution of the thing the prose warns about.

Root cause: nine connectors (auvik, blumira, cipp, kaseya-spanning-backup,
knowbe4, ninjaone, paylocity, threatlocker, vanta) inferred MCP annotations from
a regex over the tool *name* and returned `"read"` for any name no table matched.
`service_control` matched nothing - `DESTRUCTIVE_PATTERNS` has `restart`,
`reboot`, `reset` and `delete` entries but no `control` - so a tool that can take
production offline was classified as a read. The other eight connectors' mutating
tools passed only because their names happened to match a pattern. A default of
"read" fails toward unattended execution, which is the wrong direction for a
default to fail in.

Fixed across all nine plus the `mcp_servers/_shared/annotate-tool.ts` master they
were copied from: the `DESTRUCTIVE:` / `VISIBLE-TO-OTHERS:` description marker is
now authoritative, `classifyTool()` returns `ToolClass | undefined` with no
default, an unmatched name fails closed to mutating and is named on stderr
(stdout is the JSON-RPC channel), and 25 names that name-matching got wrong or
never matched are declared explicitly in per-connector `CLASS_OVERRIDES` tables
(auvik 6, blumira 2, knowbe4 7, ninjaone 9, threatlocker 1). Fleet safety-signal
mismatches went 1 -> 0. `grep -rn 'return "read";' mcp_servers --include=*.ts`
still returns 10 hits and every one is guarded by an actual
`matchesAny(name, READ_PATTERNS)` match; the no-match outcome is
`return undefined;`.

**Then the second-order question: what can the AGREEMENT check not catch?** It
compares prose against annotations, so it only ever catches *disagreement*. A
connector that marks nothing as mutating agrees with itself and passes
vacuously - which is exactly what auvik, connectwise, knowbe4, paylocity and
vanta do. The harness refuses to hide that: those rows read
`ok (no prose effect markers - agreement check vacuous here)` and never a bare
`ok` (`test-mcp-tools.mjs:302`). `.atlas/.run/vacuous-check.mjs` probes the
blind spot from the other side: tools that *look* like writes (an HTTP verb in
the description, a mutating verb in the name) while carrying
`readOnlyHint: true` and no effect marker. Heuristic by design - it produces candidates for review, not verdicts.
Of its four candidates, three were false positives (`ninjaone_queries_run` is a
GET, `ninjaone_devices_os_patch_installs` is GET patch history,
`threatlocker_organizations_for_move_computers` lists organizations) and one was
real: `panos_keygen` mints a long-lived PAN-OS API key into the transcript while
annotated read-only.

`panos_keygen` gets a fourth annotation class rather than being forced into an
existing one, because neither was honest: read-only would say it is safe to run
unattended when its output is credential material, and destructive would
overstate a call that destroys nothing.
`CREDENTIAL_ISSUING_ANNOTATIONS` / `credentialIssuingTool()` is
`readOnlyHint: false` (issuance is a real side effect),
`destructiveHint: false` (nothing on the appliance is destroyed),
`idempotentHint: true` (PAN-OS returns the same key for the same credentials)
and `openWorldHint: true`. It carries no `DESTRUCTIVE:` prefix: it is not
destructive, and its description already warns about transcript exposure. The
boot probe's former one-name allowlist became a name -> exact-four-flags pin for
`panos_op` and `panos_keygen`, so a pinned name cannot drift on its other flags;
both directions were proven by temporarily reverting each.

As shipped, verified 2026-09-17:

- `node test-mcp-tools.mjs` -> exit 0, PASS: 348 tools across 11 probed
  connectors, 0 safety-signal mismatches.
- `falcon` reports SKIP: it is the Python connector and ships no `server.mjs`
  bundle to boot.
- `blumira` reports `GATED (2 tools)`: `blumira_navigate` + `blumira_status` are
  the whole credential-less surface because its remaining tools register only
  after a `blumira_navigate` domain selection. Recorded as gated rather than
  passing cleanly on 2 tools, since a vacuous pass is the failure mode this whole
  entry is about.
- `cd mcp_servers/panos-mcp && npm run test:boot` -> PROBE PASS, annotation
  classes `read=26, mutating=32, unprefixed-mutating=2` (`panos_op` and
  `panos_keygen`) = 60.

The contract is written down at `docs/standards/connector-safety-signals.md`,
including the vacuous-pass limitation, so the next connector is held to it
without re-deriving it from the code.

## [Unreleased] -- the PAN-OS connector

New vendor: `panos`, covering Palo Alto firewalls and Panorama. 60 tools across
eleven domains, sourced from the vendor's own `PAN-OS XML API` postman
collection (71 requests) rather than from recollection. `mcp_node/node-panos`
holds the client; `mcp_servers/panos-mcp` holds the server; the bundle lands at
`plugins/atlas/mcp/panos/server.mjs` and is registered in `.mcp.json` with seven
`CFG_PANOS_*` values.

The design is written down first, in `docs/architecture/panos-connector-design.md`, because
five agents built against it concurrently and a contract in prose is cheaper
than a merge conflict in code.

Three decisions are worth reading before touching this connector.

**PAN-OS reports failure with HTTP 200.** An authorization failure, a bad xpath,
and a malformed element all come back `200 OK` carrying
`<response status="error" code="403">`. A client that checks `res.ok` calls every
one of those a success. `PanosApiError` is therefore raised off the parsed
`status` attribute and never off the HTTP status, and that is the invariant the
test file exists to hold.

**Objects and policies go over the JSON REST API, not xpath strings.** A model
composing an xpath from memory writes to the wrong node silently; the REST API
is schema'd per resource and rejects a bad shape. Where an xpath is unavoidable,
`action=complete` ships as a first-class tool so the model can enumerate a node's
valid children, and every xpath-taking write tool's description ends by telling
it to ground the path first. `panos_policies_move` is the one policy tool still
on XML: Palo Alto publishes no REST move endpoint, so the connector builds the
rule's xpath itself from validated arguments, which keeps the no-invented-xpath
rule intact.

**The API key travels in an `X-PAN-KEY` header and `type=keygen` is a POST.** The
postman collection shows both as query-string GETs. A key in a URL lands in proxy
logs, access logs and shell history, which is the wrong answer under the
Safeguards Rule and Reg S-P, so the collection is not copied here.

Writes touch the candidate config only and never commit; `panos_commit` is a
separate, explicit call. 32 of the 60 tools carry the `DESTRUCTIVE:` prefix and
`panos_system_reboot` additionally carries `VISIBLE-TO-OTHERS:`, since it drops
traffic for every user behind the firewall.

`PANOS_HOST` is required and has no default, which is a deliberate exception to
the base-URL rule in `AGENTS.md`: PAN-OS publishes no API base URL because the
base URL is the appliance. The manifest says so rather than leaving a future
reader to assume the invariant broke by accident.

`tests/boot-probe.mjs` (`npm run test:boot`) drives the bundled server over MCP
stdio and asserts the progressive-disclosure gate in all three credential states,
that unresolved `${user_config.*}` placeholders degrade to the no-credential
state, and that the destructive prefixes are actually present on the tools that
mutate. It stands in for `test-mcp-tools.mjs`, which `AGENTS.md` names as the
boot harness but which is absent from this tree.

Not shipped: `type=user-id` (IP-to-user mapping, dynamic address and user
groups).

**Then it was run against a real firewall, and four defects fell out.** Until
2026-09-17 no call in this connector had touched hardware; every request shape
was grounded in the collection and the vendor docs, which turns out to be a
different claim than "it works". The appliance: a PA-460 on PAN-OS 11.1.13-h6, a
standalone firewall with `multi-vsys: off` - not Panorama - serving its
self-signed factory certificate, so `PANOS_VERIFY_TLS=false` was the documented
exception rather than a shortcut. It was driven through the shipped bundle
exactly as `plugins/atlas/.mcp.json` launches it, not through `dist/` and not by
calling the client library directly. `tools/list` returned 60 tools and 14 of 14
read-only steps passed, `panos_config_complete` among them, which matters because
every write tool's description tells the model to ground its xpath with that
tool. The HTTP-200-with-`status="error"` path this connector is designed around
is now confirmed on real firmware and not only on captured shapes. Redacted
evidence: `.atlas/evidence/2026-09-17-panos-live-validation.md`.

**The load-bearing find was XML numeric coercion.** `fast-xml-parser` ran with
its default value parsing, so `<serial>023009014025</serial>` came back as the
*number* `23009014025`. Every Panorama-routed call addresses a firewall by
`target=<serial>`; a serial read from the appliance and passed straight back as
`target` would have addressed nothing, silently, on whatever device the truncated
string did or did not match. `av-version` and `family` were coerced the same way.
The fix is two options - `parseTagValue: false`, `parseAttributeValue: false` -
and three failing-first guards, taking `mcp_node/node-panos` from 6 tests to 9.
No mock-only suite was ever going to catch it: a fixture author writes the serial
they already expect to read back, so the coercion only shows up when the string
comes off real wire. The parser options are now contract in
`docs/architecture/panos-connector-design.md`, with the reason attached, because the next
person to "clean up" the parser config needs to know what they would be breaking.

The other three were smaller and all in the same family - the connector knew
something and did not say it.

`panos_devices_list` answered PAN-OS code 17 with "Check PANOS_HOST and
PANOS_API_KEY are set correctly", in a session where thirteen other calls
succeeded on those same credentials. `show devices` is Panorama-only; on a
standalone firewall code 17 is a topology fact, and sending an operator to
rotate a working credential is the worst available answer. A bad xpath, meanwhile,
produced a bare "PAN-OS API error" with the appliance's own `<msg>` thrown away:
`PanosApiError` carries `httpStatus`, not `.status`, so the shared classifier fell
through to its plain-`Error` branch and dropped `responseText`. Both are fixed by
one new module, `mcp_servers/panos-mcp/src/utils/panos-error.ts`, mapping vendor
code -> vendor meaning -> failure class -> canonical code -> hint. 30 call sites
across the ten domain modules plus one in `src/server.ts` report through it, and
`src/domains/_helpers.ts` pointedly does not re-export the generic
`toolErrorFromCatch`, so a domain cannot fall back to a classifier that cannot
read a `PanosApiError`. The rule the incident produced is now written down: only
the credential failure class may name `PANOS_API_KEY` or `panos_keygen`, and
every other class says the request authenticated successfully.

Fourth, log-query and report job ids turn out to live in a namespace of their
own. `panos_logs_query` and `panos_report_*` return ids that are not in
`<show><jobs>`: `panos_job_status` on one answers code 7, and so does a
hand-built `<show><jobs><id>NNN</id></jobs></show>`, which is what proves it is
PAN-OS behavior and not bad command construction here. `panos_job_status` on a
commit job is fine and returned `FIN`/100/`OK` live. The descriptions now route a
log id to `panos_logs_retrieve` and a report id to `panos_report_get`, and both
job tools say they see only job-table jobs. And `panos_status`, which had been
echoing a prefix of the API key into the transcript, now reports it as
`configured (<n> chars)`, with the boot probe failing on any 6-or-more-character
prefix of the key appearing in that output.

**A fifth defect was in the safety signals themselves, and it was the one a
client could act on.** Every mutating tool carried `DESTRUCTIVE:` in its
description, as the design contract required - and simultaneously shipped
`readOnlyHint: true` in its MCP annotations, which is the flag a client reads to
decide it may run something without asking. The prose said do not do this
unattended; the machine-readable half said help yourself. The cause was
inference: annotations came from a regex classifier over the tool's *name*, and a
name-pattern classifier has to default somewhere. It defaulted to "read", so
every mutating tool whose name it did not match - `panos_commit` and
`panos_software_install` among those the deleted code's own comment names -
inherited the safe answer.

Name-pattern classification is gone rather than patched, because the defect is
structural: a classifier that guesses from names will keep being wrong for names
nobody anticipated, and its failure mode is silent and biased toward unsafe. A
tool now declares its effect class once, at its declaration site, through one of
`readOnlyTool()` / `destructiveTool()` / `unknownEffectTool()` in
`src/domains/_helpers.ts`, and that single decision emits both the `DESTRUCTIVE: `
prefix a human reads and the `readOnlyHint` / `destructiveHint` /
`idempotentHint` flags a client automates on - so the two cannot disagree again,
because there is only one of them. A tool that goes through none of the three
fails closed to mutating, never to read-only, and `annotate()` names it on stderr
(stdout is the JSON-RPC channel, so a complaint cannot go there).

The split is 27 read, 32 mutating, 1 passthrough - 60 exactly, nothing
unclassified. The passthrough is `panos_op`, whose `<cmd>` is arbitrary XML: it
can show the clock or reboot the appliance, so its effect is not knowable at
declaration time. It takes the mutating annotations and keeps its own unprefixed
description, since a blanket `DESTRUCTIVE: ` would claim every op command mutates
while its description already spells out the hazard. Tool counts are otherwise
unchanged: 60 with a key, 32 `DESTRUCTIVE:`-prefixed, 2 with no credentials, 3 in
the bootstrap state. Mutating tools also drop `idempotentHint` from true to
false, which was simply wrong before: a second commit pushes whatever landed in
the candidate config meanwhile, and a second install or reboot takes the box down
again, so a client must not treat a retry as free.

`mcp_servers/panos-mcp` is `0.2.0` for all of this: error text, several tool
descriptions, the safety annotations, and `panos_status` output are user-visible
and all changed, with no tool removed or renamed.

**What is still unproven is stated as unproven.** Every mutating tool - config
set/edit/delete/rename/clone/move/override, every REST create/update/delete,
commit, commit_all, content and software download/install, system reboot,
certificate generate/renew/revoke/import, GlobalProtect disconnect - was
deliberately never called. The appliance is the user's live production firewall,
the user was away from keyboard, and the safety contract requires approval at the
point of risk for each of those calls. Sixty tools exist; the fourteen read paths
exercised above are the ones with evidence behind them.

## [6.4.0] - 2026-09-17 -- the statusline could never be where it was asked to be

atlas `6.4.0`.

The ATLAS statusline segment is removed. Not reworked, not relocated: deleted.

It was built to put the durable todo board at the prompt input. Claude Code
renders `statusLine` *below* the prompt input, and what was asked for was the
list *above* it. That single fact was never checked, and three releases went into
the segment's plumbing instead: `5.27.2` rebuilt it as a real list after the
one-line counter was rejected, `6.0.1` promoted it to "the plan surface" and took
a major bump for it, `6.0.2` found the documented wiring drained its own stdin.
Each was a correct fix to a real defect in a thing that could not satisfy its own
requirement.

Gone with it: `scripts/atlas_statusline.py` and its renderer tests, the
`~/.atlas/atlas_statusline.py` shim `session_boot.py` re-synced on every boot, the
`StatuslineContract` and
`DocsMatchCodeContract.test_readme_statusline_snippet_captures_stdin` contract
cases, the README section with its `statusLine` JSON, and the output-style
paragraph telling the orchestrator that the segment was what the user reads. The
`ATLAS_STATUSLINE` switch no longer exists because there is nothing to switch off.

The board itself is unchanged and is still the plan record:
`<project>/.atlas/.run/todos.json`, `atlas_todo.py`, `todo_capture.py`, and the
dashboard Work tab. The surface the orchestrator owes the user is the one-line
`LEDGER` under the status header.

No replacement above-the-input surface ships in this release. Claude Code
documents no way to pin content above the prompt input, so atlas claims none. The
user's own `statusLine` block and their `~/.atlas/atlas_statusline.py` shim were
removed from their machine at their explicit request, outside plugin source.

## [6.3.0] - 2026-09-15 -- conformance that fixes itself, in any repo

Marketplace `3.20.0`; atlas `6.3.0`.

6.2.0 could *detect* a non-conformant docs tree. It could not repair one, and
the repair is the part that matters when atlas is dropped into a repo it has
never seen.

`scripts/lint_docs_names.py` is now the same tool in three modes, with no
per-project configuration: changed-files (the gate), `--all --structure` (whole
tree plus missing durable subfolders), and `--all --fix` (rename, then rewrite
every reference). The fixer never invents a date -- it prefers the date already
embedded in the name, because a name like `2026-07-07_atlas-harden-2` is the
author's own claim about what the artifact is *about*, which beats whenever the
file happened to land in git; then the first-commit date; then the mtime.
Renames go through `git mv` so history follows the file. References are rewritten
tree-wide afterwards -- full path, bare filename, bare stem, longest pattern
first so a path is never corrupted by a name substitution -- across markdown,
code and comments alike, because a rename that leaves dangling references has
traded one defect for a worse one.

Structure is repaired rather than reported. `session_boot.py` creates any missing
durable `docs/` subfolder at SessionStart, so the curator always has somewhere to
write. That split is deliberate: an empty scaffolder-owned directory is
mechanical and safe, so blocking on it would spend a gate block and a model turn
to avoid a `mkdir`, while anything needing judgement -- a file's name, a
CHANGELOG entry -- stays a hard block. It fires only when `docs/` already exists;
onboarding a project that never asked for one belongs to atlas-setup, and boot
says so in one line instead of scaffolding behind the user's back.
`ATLAS_DOCS_REPAIR=off` disables it.

Two things went wrong and are worth recording. A hard gate condition (m) for
missing subfolders was written, measured, and removed: it failed 67 existing gate
tests, because every fixture builds a bare `docs/` dir and any project with a
minimal tree would have been wedged on its first Stop. And the first real `--fix`
run rewrote the fixer's *own* fixtures -- they cite example artifact names as
documentation -- inverting one assertion to
`is_dated_name("<compliant name>") is False` and failing three of its own tests.
The rewriter now excludes its own source and tests: a fixer must never rewrite
its own definition of the thing it fixes.

Migration is complete. The three frozen audit hubs are date-first
(`2026-06-29_atlas-cohesion`, `2026-07-07_atlas-harden`, `2026-07-17_atlas-audit`):
3 renames, references rewritten in 12 files, and **0** occurrences of any old
name remain outside the tool's own fixtures. Whole-tree recheck reports
`docs structure OK` and `docs naming OK (47 path(s) checked, whole tree)`. The
CHANGELOGs were included in the rewrite on purpose -- a resolvable link was
judged worth more than the exact historical spelling of a path, and every
rewritten file is listed in the command output so the change is auditable.

Verified live: a project with a bare `docs/` gained all 7 subfolders on boot and
was silent on the second run; a project with no `docs/` got the notice and no
directory. 1430 tests pass; 12 new.

## [6.2.0] - 2026-09-15 -- docs the gate could not actually see

Marketplace `3.19.0`; atlas `6.2.0`.

Three separate reasons the docs tree went unmaintained, none of which was the
part anyone suspected.

**The naming convention contradicted itself in three places.** `docs-ssot.md`
specified `docs/plans/<task-slug>.md` while the scaffolded
`templates/plans/README.md` specified `<YYYY-MM-DD>-<slug>.md`; audits were
specified date-LAST (`atlas-<scope>-<YYYY-MM-DD>/`); and the decisions and specs
templates specified undated names. With no single answer and nothing checking,
the tree filled with leading sequence numbers and trailing dates that sort by
subject instead of by time. `docs-ssot.md` now states one rule with an explicit
split: an artifact recording an **event** (plan, spec, lesson, decision, audit,
finding, evidence) is `<YYYY-MM-DD>-<slug>`; one describing **living state**
(architecture, features, wiki) is a bare slug, because it is revised in place
and a date would lie. `scripts/lint_docs_names.py` enforces it as gate
condition (l), run-scoped via git so historical names never wedge a run. A
sequence number after the date is still fine, which is how a same-day ordered
set keeps its order.

**Condition (f) was satisfiable by touching any single document.**
`docs_drift()` returned "no drift" the moment any `docs/` path appeared in the
diff, so a one-line edit to a `docs/architecture/` scratch file kept the gate
quiet indefinitely while the CHANGELOG, the ROADMAP and the README rotted. The
question it needs to answer is whether the *record of this change* was written,
and `docs-ssot.md` already named the CHANGELOG for exactly that. (f) now
requires `docs/CHANGELOG.md` specifically. A docs-only run is still never
drift.

**Nothing verified that a documented number was true.** `DocsMatchCodeContract`
checked that the README listed every wired hook, but no count anywhere was
checked against disk, so any skill or agent added without touching the
manifests left atlas advertising a wrong figure. Three tests now derive
skills/agents/hook-programs/bindings from the filesystem and `hooks.json` and
assert `plugin.json`, the plugin README and `marketplace.json` agree. Today's
21/12/15/19 are correct; from here drift fails a test instead of rotting.

What is still *not* automatic, and cannot be made so by a hook: hooks are shell
programs that advise or block. They cannot dispatch a subagent or author prose.
`atlas:docs-curator` appears in three hooks only as a string inside a message --
no code path invokes it, and none can. "Automatic docs maintenance" has always
meant "the gate blocks and the model is told to dispatch". What is now genuinely
automatic is the verification: (f) catches an unwritten record, (l) catches a
misnamed one, and the contract tests catch a false count.

Migration: `docs/plans/*` and `docs/decisions/*` renamed date-first with
`git mv`, dates taken from each file's first commit rather than invented. The
three frozen `docs/audits/` hubs were left alone -- they carry many internal
cross-references and renaming an archived record rewrites history for nothing;
(l) is run-scoped so they never block. Verified live: (f) blocks a run shipping
`src/app.py` with only `docs/architecture/notes.md` and passes once the
CHANGELOG is in the diff; (l) blocks both `00-MASTER-plan.md` and
`packer-consolidation-2026-09-15.md` and passes `2026-09-15-packer-consolidation.md`.
25 permanent tests.

## [6.1.0] - 2026-09-15 -- the contracts nothing was checking

Marketplace `3.18.0`; atlas `6.1.0`.

Two of atlas's load-bearing rules were prose only, and both failed in the same
direction: the orchestrator was *told* to plan and *told* to keep dispatches
small, and nothing verified either.

The todo list was never mandatory. Completion gate condition (i) enforced
*draining* a list and said so in its own docstring; an absent list has zero
open items, so a run that never planned anything passed it trivially. Every
surface downstream - the widget, the statusline, the durable board, the
dashboard Work tab - was wired correctly and simply had nothing to render. The
preceding three releases chased the surfaces (`6.0.1` the statusline,
`6.0.2` the stdin capture, `5.27.2` the model gate and
`CLAUDE_CODE_ENABLE_TODO_TOOLS`) without touching the reason the board was
empty. New condition (k) blocks a code-shipping run when no plan surface ever
carried a single item: no transcript `TodoWrite` call, no non-manual board item
for the session, no `LEDGER` line. Manual items are a human's notes and never
satisfy it. `_open_todos` moved onto a `_latest_transcript_todos` helper so
"drained a list" and "never made one" are distinguishable at all, and
`_has_ledger_line` reads presence rather than arithmetic, since a drained `3/3`
still proves a plan existed.

Dispatch size was unbounded. `subagent-kit.md` has specified GOAL, DELIVERABLE,
SUCCESS CRITERIA, OUT OF SCOPE and STOP CONDITIONS for versions; the tripwire
checked only that a dispatch named its code-nav tools. A subagent with no
DELIVERABLE has nothing to stop at, with no OUT OF SCOPE it wanders into
neighbouring code, and with no STOP CONDITIONS it pushes through a blocker
instead of reporting back - which is how single dispatches reached 30-60
minutes. The deny tier now rejects an `atlas:*` dispatch missing any of the five
blocks (naming which), and separately rejects one carrying more than a single
line-anchored `GOAL:`, because a wave compressed into one context is the
orchestrator's own sprawl moved a level down rather than delegated. Forks and
non-`atlas:*` agents are exempt; `ATLAS_TRIPWIRE_HARD=off` still disables it.

One real bug fell out of the new fixtures: `atlas_todo.mirror` rebuilt the board
as `manual + fresh` and so deleted every non-manual item owned by a *different*
session. Concurrent terminals share one project board, so a `TodoWrite` mirror
in one session destroyed a parallel run's plan and any carried-over work. Now
`manual + others + fresh`.

Verified live, not just in unit tests: an unbounded dispatch and a two-GOAL
dispatch both denied as subprocesses while a compliant one passed silently; the
gate blocked a code-shipping run with an empty board and passed the same run
once one completed item was mirrored onto it. 9 permanent tests. Pre-existing
gate fixtures were fixed at the fixture level (a shared `_seed_plan` helper)
rather than re-pinned to the new text, so each still tests the condition it
names.

## [6.0.2] - 2026-09-15 -- the wiring drained its own payload

Marketplace `3.17.1`; atlas `6.0.2`.

6.0.1 made the statusline the surface the plan reaches the user on, then
documented a `statusLine` snippet that could not work next to an existing
statusline script. Claude Code pipes the status JSON to the command once. Stdin
is single-use, so a first segment doing `input=$(cat)` consumes it and every
later segment reads empty. `atlas_statusline.py` is fail-open by design: empty
payload, exit 0, no output. The board was full and the prompt showed nothing,
which reads as a broken board rather than a broken pipe.

Measured on a live four-item board: wired per 6.0.1, the `statusLine` command
printed the project line and the context-mode line and no ATLAS block. Capturing
the payload once (`input=$(cat)`) and piping a copy to each segment printed
`✓ ATLAS Todos 4/4` with all four items. The same capture also restored the
payload to `context-mode statusline`, which had been reading empty for the same
reason.

The README now carries the complete `statusLine` JSON, names the trap, and gives
a one-line way to test the renderer on its own. `test_atlas_contract.py` gains
`DocsMatchCodeContract.test_readme_statusline_snippet_captures_stdin`, which
fails if that wiring ever loses its stdin capture. No runtime code changed.

## [6.0.1] - 2026-09-15 -- the statusline is the plan surface

Marketplace `3.17.0`; atlas `6.0.1`.

5.27.2 attributed the missing todo list to gated model families and pointed at
`CLAUDE_CODE_ENABLE_TODO_TOOLS=1`. A user reported that setting it changed
nothing, and this session found out why: the env var clears one of three
conditions, not all of them.

With `CLAUDE_CODE_ENABLE_TODO_TOOLS=true` and `ENABLE_TOOL_SEARCH=true` both set
in `~/.claude/settings.json`, `TodoWrite` was present in the session but
*deferred* behind `ToolSearch`, so its schema had to be fetched before it could
be called at all. Fetching it and calling it then produced no visible checklist,
which the user confirmed: the widget draws inline with the tool call, and focus
mode suppresses tool calls. So on a focus-mode session the native widget cannot
be made to appear by configuration at all.

`atlas_statusline.py` is unchanged from 5.27.2 (same list format, same 8-item
cap, same fail-open, same `ATLAS_STATUSLINE=off`). What changed is its standing:
the docstring, the README section, and the output style now describe all three
conditions, the output style tells the orchestrator to open with
`ToolSearch("select:TodoWrite")` instead of concluding the tool is gone, and it
forbids treating a `TodoWrite` call as having communicated anything to the user.
Major bump because the `statusLine` block is no longer optional garnish, it is
the documented way the plan reaches the reader.

Branch hygiene: `fix/atlas-stop-hook-loop` deleted locally after confirming its
tip is an ancestor of `main` (`git merge-base --is-ancestor`, exit 0); the only
worktree is the main checkout.

## [5.27.2] - 2026-09-09 -- statusline segment rebuilt as a real todo list

Marketplace `3.16.2`; atlas `5.27.2`.

The user rejected the 5.27.0 segment on two grounds, both fair: a one-line
counter is not a todo list, and it looked bad. They also correctly noted the
statusline modification itself had never been requested; the wiring note below
is the only change outside plugin source. `atlas_statusline.py` now renders the
durable board as a compact ATLAS-branded list: a `⎇ ATLAS Todos n/m done`
header (a green `✓ ATLAS Todos` variant when everything is complete), then one
line per item - `✓` completed in green, `❯` in progress in cyan, `○` pending
dim - capped at 8 items with a `+ N more` line. The user's
`statusline-command.sh` call changed from a single-line `%b` print to a
multi-line-safe `%s` print. Session preference, whole-board fallback (carried
items still show), fail-open on missing boards, and `ATLAS_STATUSLINE=off` are
unchanged. Verified live against the repo's real board:

```
⎇ ATLAS Todos 0/1 done
  ❯ prove ATLAS statusline renders at the prompt
```

9 renderer tests (`test_atlas_statusline.py` rewritten to the list contract,
including the 8-item cap and `+ N more`).

Correction to the 5.27.0 entry below: its root-cause claim (auto mode drops
`TodoWrite`) is wrong. The documented mechanism is the model gate: Opus 4.8+/Sonnet
5/Fable 5+ sessions lack `TodoWrite` and the task tools unless
`CLAUDE_CODE_ENABLE_TODO_TOOLS=1` (docs: tools-reference), and the env var
restores them on every model and provider. Applied to the user's `~/.zshrc`
with their approval (2026-09-09); the native todo list returns on their next
`claude` launch, and atlas's board mirrors it via `todo_capture.py`. The
native widget has no branding surface (docs: interactive-mode), so the
ATLAS-branded list remains a statusline choice the user wires themselves.

## [5.27.1] - 2026-09-09 -- sentinel root resolution (live-install test pass)

Marketplace `3.16.1`; atlas `5.27.1`.

The user reinstalled (cache now runs 5.27.0) and asked for a live-install test
pass. All three `InstalledParityContract` tests ran and passed for the first
time (`test_installed_version_matches_manifest`,
`test_installed_hook_files_match_repo`, `test_installed_hook_bindings_match_repo`),
the shim at `~/.atlas/atlas_statusline.py` was byte-identical to source, and the
statusline rendered the board. The pass also caught a real defect: this session
had been opened with cwd inside `plugins/atlas/`, so hook payloads carried that
subdirectory as cwd, and `atlas_db._write_orchestration_sentinel` wrote the
advisory `atlas-orchestrate.active` sentinel at the raw cwd, re-growing a
`.atlas/.run/` tree inside product source (the exact contamination 5.26.0
purged). The stray `.atlas` marker then made `atlas_todo.find_root()` stop
there, so an `atlas_todo.py set` run from that cwd wrote the durable todo board
into the plugin source tree and the statusline (reading the project root)
showed nothing. Fix: the sentinel writer walks up to the nearest project marker
(.git, .atlas, docs) before writing, matching `find_root`'s markers, so runtime
state always lands at the project root. Verified: failing test first
(`test_sentinel_walks_up_to_project_root`), then green with
`test_sentinel_stays_at_cwd_without_any_marker` guarding the fail-open fallback;
suites 650 scripts OK + 86 hooks OK; board relocated to the repo root and the
statusline renders it: `ATLAS 1/2 | now: prove ATLAS statusline renders at the
prompt | 1 left`.

## [5.27.0] - 2026-09-09 -- ATLAS statusline: the todo board as a static line at the prompt

Marketplace `3.16.0`; atlas `5.27.0`.

The user ran atlas after reinstall and saw no todo list in the terminal: their
`settings.json` sets `"defaultMode": "auto"`, which drops the `TodoWrite` tool, so
Claude Code's native todo widget can never render and no hook can brand it. The
durable board (`<project>/.atlas/.run/todos.json`) is the plan, so atlas now
renders it statically at the prompt: `scripts/atlas_statusline.py` reads the board
and prints one ATLAS-branded line (counts, current item, remaining) that sits at
the prompt input while output scrolls. It prefers the current session's items and
falls back to the whole project board so carried-over work still shows; it prints
nothing when the board is empty or unreadable (fail-open) and `ATLAS_STATUSLINE=off`
disables it. `session_boot.py` copies the self-contained script to
`~/.atlas/atlas_statusline.py` so the statusline command calls a stable path that
survives plugin reinstalls. Verified live: with a seeded board, the user's
`statusline-command.sh` renders line 4 as `ATLAS 1/3 | now: wire the ATLAS
statusline | 2 left`; with no board it renders nothing. 7 renderer unit tests plus
3 permanent `StatuslineContract` cases in the atlas contract suite.

Also in this release: the dispatch tripwire's PreToolUse deny tier now skips
dispatched subagents (transcript_path detection, `SubagentDenyTierSkipTest`).
The tier polices the orchestrator's own inline drift; a subagent's Read/Edit/
Write is the delegated work, and its payload can carry the parent's flagged
session_id.

## [5.26.0] - 2026-09-09 -- durable todo board, gate drain fallback, dashboard Work/Agents tabs

Marketplace `3.15.0`; atlas `5.26.0`.

The user's charge that started this release: "the dashboard doesn't actually do
anything ... there's zero way to know how much is needed, remaining, or complete."
Four pillars closed: run insight, behavior/agent customization, shared memory for
parallel subagents, and the todo list built and used every session.

- `hooks/todo_capture.py` (PostToolUse TodoWrite, `ATLAS_TODO=off` disables)
  mirrors every todo plan into `<project>/.atlas/.run/todos.json`;
  `scripts/atlas_todo.py` is the CLI (list/set/add/claim/complete/reopen/remove/
  counts/carry). Claims survive mirrors on matching content; manual-origin and
  other-session items never block the gate.
- `completion_gate.py` drain fallback: transcript TodoWrite count first, then the
  board (same session, non-manual), then the `LEDGER | n/m` line the orchestrator
  emits in auto mode, so a CLI re-plan or auto-mode run cannot slip past the gate
  with open todos.
- `session_boot.py` carries unfinished board items into the next session's plan
  (the accepted carry-over decision: carried items land in the active list).
- Dashboard Work tab: counts (needed/remaining/complete/claimed), add/claim/
  complete/reopen/remove, and the shared memory snapshot from `~/.atlas/memory/`;
  Agents tab: same-name overrides under `<project>/.claude/agents/` (frontmatter
  required, safe names only) with Reset to plugin source. New endpoints `/api/todo`,
  `/api/agents`, `/api/memory`.
- Subagent claim protocol documented in `subagent-kit.md` and the orchestrator
  style; 6 permanent `TodoBoardContract` tests + 9 live HTTP `WorkBoardApiTest`
  cases + 8 gate `TodoBoardDrainTest` fixtures. Suites at this writing:
  test_completion_gate 151 OK, test_atlas_dashboard 17 OK, test_atlas_contract
  81/83 (the 2 installed-parity failures resolve when the cache moves to 5.26.0).

## [5.22.0] - 2026-09-02

### Fixed
- Node MCP atlas bundles now inject `createRequire` so ESM self-contained builds no longer crash on dynamic `require` (auvik/cipp init failures).
- Progressive credential-gated tool disclosure verified unconfigured for all 11 connectors (status/navigate shell only).
- CIPP HTTP ListTools uses per-request gateway credentials when present; stdio remains env-gated to `cipp_status`.
- Rebuilt knowbe4/connectwise/auvik/cipp and remaining node connector bundles into `plugins/atlas/mcp/*/server.mjs`.

## 2026-09-01 -- ThreatLocker connector rebuilt around names: hostnames, users, files, policies, never GUIDs

Marketplace `3.11.0`; atlas `5.21.0`; threatlocker-mcp `1.4.0`; node-threatlocker `1.1.0`.

Once auth worked (previous entry), the user tested the tools from a second
session and every data call still returned nothing or errored, and the tools
that did answer led with GUIDs. The requirement stated then: never make a human
reference an ID; address devices, users, applications, and policies by name.

Contract fixes, each traced to a live probe against instance `h` and the public
swagger at `portalapi.h.threatlocker.com/swagger/public/swagger.json` (88 paths,
97 DTOs; the `/swagger/v1` document is empty):

- `buildSearchBody` in node-threatlocker was the shared root cause: it emitted
  six pagination fields and dropped everything else. Approvals never sent
  `statusId` (500), audit never sent `startDate`/`endDate` (417), check-ins
  never sent `computerId`. Replaced by per-resource bodies built from the
  swagger DTOs (`ComputerParameterDto`, `ApprovalRequestParametersDto`,
  `ActionLogParamsDto`, `ComputerCheckinParametersDto`).
- `ActionLogGetByParametersV2` needs the `usenewsearch: true` header (500
  without it) and dates without fractional seconds; `HttpClient.request` now
  accepts per-request headers. `ActionLogGetAllForFileHistoryV2` needs
  `hostname` or `computerId` beside `fullPath` (417 with the path alone).
- `ComputerGroupGetGroupAndComputer` returns a picker tree, never `.groups`;
  the dropdown endpoint returns the flat `{label, value, numericValue}` list
  and is what the groups tools read now. `OrganizationGetForMoveComputers`
  returns `{label, value}` too, so the old `.organizations || []` was always
  empty. `ApprovalRequestGetCount` takes `includeChildOrganizations` as a
  query parameter.
- Audit `action` filter: `actionId 99` is the documented "Any Deny"; verified
  live it returns only Deny rows across action types. `actionId 1` is Permit.
- Audit filters, probed one by one against 50 baseline rows: top-level
  `hostname` filters; top-level `username` and `fullPath` are silently ignored
  (identical row set, or zero rows). The Advanced Search list
  (`paramsFieldsDto`, `filterType 1`) is what filters `username` (partial
  tolerated), `fullPath`, `applicationName`, and `policyName`, all exact; no
  filterType produced a substring match. The tool exposes `path`,
  `application`, `policy` as exact server-side filters and `contains` as a
  labeled client-side substring over the fetched page.
- `computers_list group:` resolves the group name to its GUID through the
  dropdown list (the DTO rejects a name with 400) so the filter is server-side
  and `totalDevices` is the true group count (Workstations: 141 of 148).
  `mode:` maps to the DTO `action` field, verified live (Secure 128, Learning
  20).

Name-first surface (`mcp_servers/threatlocker-mcp/src/utils/resolve.ts`):

- `resolveComputer` turns a hostname (case-insensitive exact match on hostname
  or computer name) into the row, and `resolveApprovalRequest` turns hostname
  plus a path fragment into exactly one request. Zero or several matches return
  NOT_FOUND with the candidate names; approve is destructive and fails closed.
- Default summaries carry names only: computers `hostname, user, OS, group,
  organization, mode, lastCheckin, agentVersion, deniesLast7Days`; approvals
  `requestedAt, hostname, user, file, organization, status, requestor, reason`;
  audit `time, hostname, user, action, actionType, application, policy, path`.
  GUIDs and hashes sit behind `full:true`. Every list is prefixed with a
  one-line summary (`totalDevices` from the per-row `totalRows`,
  `pendingApprovals`, the audit window). Approval status and OS enums are
  translated both ways. Elicitation prompts on list tools are gone (the
  `elicitation.ts` module was deleted); approvals default to Pending, audit to
  the last 24 hours.
- New tool `threatlocker_computers_maintenance_modes`. Tool names unchanged.

Evidence: end-to-end stdio run of the rebuilt bundle against instance `h` with
the real key, 24 checks, all passing on the final run: `tools/list` 19 tools;
`Auth check: OK`; `computers_list` -> `{"totalDevices":148,...}` with five
name-only rows and no GUID in the output; `computers_get` by lowercased
hostname returns make/model and serial; unknown hostname -> `NOT_FOUND` with
the search hint; check-ins, maintenance modes, groups (6, with OS names),
organizations (`Henssler Financial`), pending count `1`, approvals list
Pending and Approved with status names, `approvals_get` and permit
application resolved by hostname plus `pathContains`, audit search over 48h
with no id fields in default rows, Deny filter returns only Deny rows, audit
by hostname returns only that host, file history by hostname plus path (25
events), `audit_get` from a `full:true` id, and INVALID_ARGS on a bad status
and a bad date. Unit: `_shared` 67 pass; node-threatlocker pagination 3 pass;
wiring 9 pass; fake-key smoke and no-key status PASS.

## 2026-09-01 -- ThreatLocker 440 TOKEN_REVOKED is an auth failure, and the hint now says what it means

Marketplace `3.10.1`; atlas `5.20.1`; threatlocker-mcp `1.3.1`.

Report: every `threatlocker_*` tool returned `HTTP 440 {"error":"TOKEN_REVOKED"}`
and the user read the wording as a connector bug. Investigation against the
ThreatLocker docs (`threatlocker.kb.help/getting-started-with-threatlocker-portalapis/`)
and the live API showed the wiring is correct and the credential is not:
`node-threatlocker` sends the raw token in `Authorization` and the org GUID in
`managedOrganizationId`, exactly as documented, and the portal answers
`440 TOKEN_REVOKED` for any token it does not recognize (a zero-filled token and
the literal string `not-a-token` get the same body; no header at all gets 403).
The configured key received the same 440 on every reachable instance (b through h).

- `mcp_servers/_shared/error-envelope.ts`: HTTP 440 now classifies as `FORBIDDEN`
  instead of falling through to `INVALID_ARGS`. Test added in
  `_shared/__tests__/response-quality.test.ts`.
- `mcp_servers/threatlocker-mcp/src/domains/_helpers.ts`: a local
  `toolErrorFromCatch` wrapper replaces the per-call-site "verify the env vars
  are set" hint with a 440-specific one: the token is unknown to ThreatLocker
  (expired after the inactivity window, deleted, mistyped, or the organization
  Auth Key pasted in place of an API User token), how to mint a new API User
  token, check the instance letter, and restart the server since credentials
  are read at launch.
- `threatlocker_status` now makes one authenticated call (pending approval
  count) and reports `Auth check: OK (...)` or `Auth check: FAILED HTTP 440
  TOKEN_REVOKED: ...`, with `isError` set on failure. "Configured" only ever
  meant a value was present, and a session read it as "reachable" and told the
  user the connector worked when the very next call was rejected. Status also
  prints the first four characters of the loaded key,
  so the credential a server actually loaded is visible in one call. That is how
  the second defect surfaced: the running server was sending a key (prefix
  `CB23`, already failing on 2026-08-26) that exists in neither
  `plugins/atlas/.env` nor settings.json `pluginConfigs` (both hold the newer
  `6507` value the dashboard saved on 2026-08-28). `threatlocker_api_key` is
  `sensitive: true` in `plugin.json`, and Claude Code stores sensitive
  userConfig in secure storage, not settings.json
  (`code.claude.com/docs/en/plugins-reference.md`, user configuration). On this
  Mac that is the Keychain item `Claude Code-credentials`, whose
  `pluginSecrets["atlas@tech-tools"].threatlocker_api_key` still holds the old
  `CB23` token. The installed plugin (cache `5.20.0`) ships no `.env`, so
  `ATLAS_ENV_FILE` points at nothing and the `CFG_` fallback is what Claude Code
  substituted from Keychain. Net: the dashboard credentials form writes to two
  places the installed plugin never reads for sensitive fields. Not changed in
  this entry; recorded as an open item.
- `mcp_servers/threatlocker-mcp/tsup.bundle.config.ts` is the reproducible
  recipe for `plugins/atlas/mcp/threatlocker/server.mjs` (noExternal, minified,
  `@shared` aliased); the bundle is rebuilt from it.

Evidence: `node --experimental-strip-types --test mcp_servers/_shared/__tests__/response-quality.test.ts`
-> 67 pass, 0 fail (66/1 before the envelope change). Stdio smoke against the
rebuilt bundle with a fake key: `threatlocker_status` shows `prefix 0000...`,
`threatlocker_computer_groups_list` returns `code: FORBIDDEN`, `HTTP 440`, hint
starting `HTTP 440 TOKEN_REVOKED: ThreatLocker does not recognize this token`.
`pytest plugins/atlas/scripts/test_connectors_wiring.py` -> 9 passed.
Follow-up in the same day, shipped as marketplace `3.10.2`; atlas `5.20.2`;
threatlocker-mcp `1.3.2`; node-threatlocker `1.0.4`.

Resolution, found after the user minted a third token and it still got 440: the
organization lives on ThreatLocker instance `h`, and the connector's default base
URL assumes instance `g`. A token is only known to the instance that issued it,
and every other instance answers the same `440 TOKEN_REVOKED`, so a wrong
instance letter is indistinguishable from a dead token. Probing the new key
against `b` through `h`: `h` returned `200` (pending count `1`), all others 440.

- `threatlocker_status` now probes every instance on a 440 and names the one that
  accepts the key, with the exact `THREATLOCKER_BASE_URL` to set. The 440 hint
  leads with the instance-letter cause and points at status.
- `plugin.json` `threatlocker_base_url` description, `plugins/atlas/.env.example`,
  and the `_shared/base-url.ts` vendor table now say the `g` default is not
  universal and how to find the instance letter.
- The user's `threatlocker_base_url` plugin option was set to instance `h`.
  A `/reload-plugins` is needed for the running server to pick it up.

With auth working, the first real calls exposed two response-shape bugs in
`mcp_node/node-threatlocker` (now `1.0.4`), invisible while every call was 440:

- `unwrapPaginatedResponse` only looked for `items` / `data` / `results`
  envelopes, but the PortalAPI `*GetByParameters` endpoints (Computer,
  ApprovalRequest, ComputerCheckin, verified live) return a bare JSON array with
  the total repeated on every row as `totalRows`. Every list tool returned `[]`
  against a tenant with 148 devices. Arrays are now unwrapped and `total` comes
  from `totalRows`. Unit test: `tests/unit/pagination.test.ts`.
- `getPendingCount` read `response.count`; the endpoint returns a bare number.
- `threatlocker_computers_list` summary used field names the API does not send
  (`hostName`, `computerGroup`, `policyStatus`); it now maps `computerId`,
  `hostname`, `operatingSystem`, `lastCheckin`, `group`, `action`,
  `organization`, and `totalRows`.

Evidence (rebuilt bundle, real key, instance `h`): `threatlocker_status` ->
`Auth check: OK (authenticated; pending approvals: 1)`, `isError: false`;
`threatlocker_computers_list` -> rows with hostName, OS, group, `policyStatus:
"Secure"`. At the `g` default the same bundle reports `FAILED HTTP 440 ... but
instance "h" accepts this key. Set THREATLOCKER_BASE_URL=...h...`.
`vitest run tests/unit/pagination.test.ts` (setup file bypassed: the library's
`msw` dev dependency is not installed in this checkout, so the pre-existing
suite cannot load) -> 3 passed.

## 2026-09-01 -- CrowdStrike Falcon joins the bundled connectors

Marketplace `3.10.0`; atlas `5.20.0`.

Falcon is the eleventh bundled connector and the first Python one. CrowdStrike's
`falcon-mcp` 0.18.0 source is vendored at `plugins/atlas/mcp/falcon/` with no
`.git`, no submodule, and no remote, so nothing fetches from CrowdStrike's
repository again; runtime dependencies still resolve from PyPI against the
vendored `uv.lock`.

- Every other connector is a Node ESM bundle, so this needed a second launch
  shape: `uv run --project mcp/falcon python mcp/_env/load.py falcon_mcp.server`.
  The new `mcp/_env/load.py` is the Python twin of the Node env preloader, with
  the same precedence (`.env` beats `CFG_*`, empty or unexpanded values never
  promote). Empty-value suppression carries more weight here: a blank
  `FALCON_BASE_URL` would otherwise beat the vendored server's own default in
  `os.environ.get(key, default)`.
- Connector discovery, the wiring test, the dashboard connector list and its Test
  button now recognize a Python connector (`mcp/<name>/pyproject.toml`) alongside
  a Node bundle, through the new `atlas_control.connector_entry()`.
- Four userConfig keys, all defaulting to `""`: `falcon_client_id`,
  `falcon_client_secret`, `falcon_base_url`, `falcon_member_cid`.

Evidence: `atlas_control.test_connector("falcon")` completed an MCP initialize
plus `tools/list` handshake -- Falcon MCP Server 0.18.0, 144 tools, 1091 ms --
with no credentials set, confirming inert-by-default still holds. Suites green:
`plugins/atlas/scripts` 611 tests OK, `plugins/atlas/hooks` 624 tests OK
(skipped=3). The user-scope `falcon-mcp` entry in `~/.claude.json` was removed so
the plugin connector is the only Falcon server.

## 2026-08-29 -- Dashboard becomes a control plane, not just a viewer

Marketplace `3.9.0`; atlas `5.19.0`.

The dashboard could observe sessions and take credentials, and nothing else. It
now configures atlas and surfaces the rest of the install.

- **Behavior** page: the `ATLAS_*` knobs the hooks read, each showing the
  `file:line` that reads it. Writes land in `~/.claude/settings.json` `"env"`,
  verified as the block Claude Code exports into hook subprocesses.
- **Ecosystem** page: hook wiring with a present/missing verdict per binding, 48
  installed plugins with enable toggles, 26 MCP servers (plugin and user scope)
  with enable / add / remove, and the skills, agents and output styles reachable
  here.
- **Connectors**: editable non-secret values, a real connection test against the
  connector's own bundle, a per-connector enable switch, bulk `.env` import and
  redacted export.
- New `plugins/atlas/scripts/atlas_control.py` plus 21 tests. Full suite green:
  611 scripts tests, 624 hooks tests (77 of them the atlas contract suite).

Evidence and the API table: `plugins/atlas/skills/atlas-orchestrate/references/dashboard-api.md`.


## 2026-08-28 -- Atlas multi-session dashboard + version bump

- Marketplace `3.7.0`; atlas `5.17.0`; armada `1.1.1`; programmer `0.1.1`.
- Atlas dashboard: shared UI at `http://127.0.0.1:7421/` for concurrent agent terminals (project/session switcher).
- Kimi dual-manifest packaging removed earlier the same day.


## 2026-08-28 -- Remove Kimi Code CLI dual-manifest support

Removed all Kimi marketplace / dual-manifest packaging from this repo. The tech-tools marketplace is Claude Code only (atlas, armada, programmer via `.claude-plugin/marketplace.json`).

Deleted:
- root `.kimi-plugin/` (marketplace.json, import-plan.json, import-report.json)
- root `kimi.plugin.json`
- `plugins/atlas/.kimi-plugin/`, `plugins/armada/.kimi-plugin/`, `plugins/programmer/.kimi-plugin/`

Updated living docs (README, plugins/README, AGENTS.md, docs/AGENTS.md, .gitignore) and tests that required claude/kimi version parity.


Newest entry on top. Dates are ISO 8601 (YYYY-MM-DD).

---

## 2026-08-20 -- atlas ran on Bash and kept no todo list: both were Claude Code auto mode

Two complaints, one cause. Neither was an atlas regression: `permissionMode:
"auto"` is recorded in 201 session transcripts, earliest 2026-07-21, a month
before the 5.15.0 refactor that got blamed.

**Auto mode injects a bash-first steer.** It lands after CLAUDE.md and after the
output style, so it outranks `assets/rules/mcp-tools.md`:

> Do your work through the Bash tool wherever it can accomplish the job: read
> files with cat, head, or sed -n, search with grep and find, and make file
> changes with sed, heredocs, or short scripts, rather than using the dedicated
> Read, Edit, or Write tools.

Tool census over the last eight sessions matches the directive exactly - MCP is
reached for only where Bash cannot do the job:

| Session | Bash | MCP |
|---|---|---|
| hyper_plugins `eddacb2c` | 24 | 0 |
| hyper_plugins `0dd963bf` | 106 | 0 |
| tech-tools `e9d694ab` | 29 | 0 |
| thfg-crowdstrike `d50e88dd` | 1 | 14 |

The switch, in the 2.1.237 bundle: `bashFirst = hasBash && hasEdit/Write &&
TYo()`, where `TYo()` returns `G.CLAUDE_CODE_THRIFTY_SONIC` verbatim when that
env var is defined, otherwise the `tengu_thrifty_sonic` gate. The emitter returns
nothing when `steerOnly` is set but `bashFirst` is not, so falsifying `TYo()`
removes the block. Fix, applied to `~/.claude/settings.json` env:

    "CLAUDE_CODE_THRIFTY_SONIC": "false"

Auto mode stays on. Probe (`claude -p --permission-mode auto --model opus`,
asking whether the system prompt contains "Do your work through the Bash tool"):

    before                 -> YES
    THRIFTY_SONIC=""       -> YES   (empty string reads as unset)
    THRIFTY_SONIC=0        -> NO
    THRIFTY_SONIC=false    -> NO
    from settings.json     -> NO    (no inline env var)
    permission-mode default (control) -> NO

`tengu_thrifty_sonic` is an undocumented experiment gate. A CLI upgrade can
rename or drop it and silently restore the steer, so re-run that probe after
upgrades.

**Auto mode also strips `TodoWrite` from the toolset.**

    claude -p --permission-mode auto    --model opus  -> TodoWrite absent
    claude -p --permission-mode default --model opus  -> TodoWrite present
    CLAUDE_CODE_AUTO_MODE_EDIT_REMOVAL=false / =0     -> still absent

No override restores it. The atlas todo contract therefore named a tool that
could not be called on any auto-mode run, which is the whole of `todoWrite=0`
across 14 consecutive hyper_plugins transcripts. It was never a discipline
failure. `plugins/atlas/output-styles/atlas-orchestrator.md` now names the
absence and gives an executable fallback - a one-line `LEDGER | 3/5 | now: ... |
left: ...` under the status header - with the verified-only rule intact.
`OrchestrationContract.test_todo_contract_degrades_when_todowrite_is_absent`
locks it in; 77 contract tests pass.

**What was checked and found fine.**

- `outputStyle: "concise"` does not suppress the atlas style. The style declares
  `force-for-plugin: true` and applies on top wherever the plugin is enabled;
  probing a live auto-mode session from the repo returns YES for both
  "Atlas Orchestrator" and the new "LEDGER |". No settings change was needed.
- serena is healthy. The `unhealthy` record in `mcp-health-cache.json` expired
  2026-08-05 and came from `--project-from-cwd` resolving into a deleted
  worktree. `~/.serena/serena_config.yml` lists 5 projects, 0 missing, and a live
  `find_symbol("main", plugins/atlas/hooks/completion_gate.py)` returns lines
  420-553.
- The session reported as hung was not. `eddacb2c` finished at 12:08:08 with a
  full `ATLAS | verify` message and a `turn_duration` of 340108 ms; the spinner
  screenshot was taken about 20 seconds early.

**One real trap worth remembering.**
`~/.claude/plugins/cache/tech-tools/atlas/5.15.0` is a copy of `plugins/atlas`,
not a link - different inodes. Editing the repo does not change what a running
session loads until the plugin is reinstalled. That is a genuine
"my change did nothing" cause, independent of everything above.

Evidence: `.atlas/.run/2026-08-20-tooling-diagnosis.md`, `.atlas/.run/findings.json`
batch `2026-08-20-tooling`.

---

## 2026-08-19 -- ninjaone-mcp 1.8.0: five endpoints were wrong, and the 404s read as a permissions problem

An agent reported that the NinjaOne connector "can only list scripts" and that
the API app's permissions needed updating. Neither was true. Five endpoints
were transcribed wrong, and the error envelope told the agent to blame
credentials for every failure including a 404.

**The five wrong endpoints**, each checked against `NinjaRMM-API-v2.json`:

| Tool | 1.7.0 sent | The spec says |
|---|---|---|
| `ninjaone_scripts_list` | `GET /v2/scripts` | `GET /v2/automation/scripts` -- `/v2/scripts` does not exist |
| `ninjaone_devices_script_run` | body `{scriptId, parameters, runAs}` | `{type: SCRIPT\|ACTION, id, uid, parameters, runAs}` |
| `ninjaone_devices_reboot` | `POST /v2/device/{id}/reboot` | `POST /v2/device/{id}/reboot/{NORMAL\|FORCED}` -- mode is a path segment |
| `ninjaone_devices_inventory` kind=`scripting-options` | `/v2/device/{id}/scripting-options` | `/v2/device/{id}/scripting/options` |
| `ninjaone_devices_maintenance` | `POST /maintenance`, no body | `PUT /maintenance` with a required `end` |

Windows service start/stop/restart were also wrong: the SDK called
`/windows-service/{name}/start`, `/stop` and `/restart`, none of which exist.
The spec has one `POST /windows-service/{serviceId}/control` with the verb in
the body.

Live red evidence, this session, against the installed 1.7.0 bundle:

```
ninjaone_scripts_list
-> {"code":"NOT_FOUND","message":"ninjaone_scripts_list failed: HTTP 404",
    "hint":"Verify NINJAONE_CLIENT_ID, NINJAONE_CLIENT_SECRET, and NINJAONE_REGION are set."}
```

That hint is the second defect. Every handler passed a fixed credentials hint
regardless of status, so an agent reading a wrong-path 404 concluded the API
app lacked permissions and told the user to change them. `toolErrorFromCatch`
in `mcp_servers/_shared/error-envelope.ts` now overrides the hint on
`NOT_FOUND` with an explicit "this is NOT a credentials or permissions failure,
do not tell the user to change API permissions", keeping the caller's hint
appended. This applies to all ten connectors at source. Only the ninjaone bundle was rebuilt this session, so the
other nine pick the change up on their next rebuild.

**New capability.** 39 tools to 45, and the existing tools reach far more of the
API:

- `ninjaone_devices_patch_run` -- OS and third-party patch scan and apply
  (`POST /v2/device/{id}/patch/{os|software}/{scan|apply}`), the four endpoints
  that make patching actionable rather than read-only.
- `ninjaone_devices_service_control` -- START/STOP/PAUSE/RESTART a Windows service.
- `ninjaone_devices_search` -- free-text lookup by hostname, user or IP, so an
  agent can resolve a name to the numeric `device_id` every other tool needs.
- `ninjaone_activities_list` -- the tenant-wide activity log, which is where a
  script's actual result lands.
- `ninjaone_tasks_list` -- scheduled tasks.
- `ninjaone_vulnerability_scan_groups` -- scan groups. Scope note stated in the
  tool description: the public v2 API exposes scan-group configuration only,
  not per-device CVE findings. Real vulnerability posture comes from
  `os-patches` (severity=CRITICAL), `software-patches` and `antivirus-threats`.
- `ninjaone_devices_inventory` -- 9 kinds to 15, adding `software-patches`,
  `os-patch-installs`, `software-patch-installs`, `jobs`, `policy/overrides`,
  `windows-services`, and the corrected `scripting/options`. Patch kinds now
  forward `status`, `type` and `severity`, which were previously undeclared.
- `ninjaone_queries_run` -- 13 query names to all 24 in the spec, adding
  `antivirus-threats`, `device-health`, `software-patches`,
  `software-patch-installs`, `raid-controllers`, `raid-drives`, `backup/usage`,
  the detailed and scoped custom-field variants, and `windows-services`. Each
  is described in one line on the tool schema so an agent can pick one without
  reading the REST docs, and `severity`/`type`/`productName`/`productState`
  filters are forwarded.
- `ninjaone_devices_script_run` -- gained `type` and `action_uid`, so built-in
  actions (the "run a command" surface) are reachable, not just catalog scripts.
- `ninjaone_devices_reboot` -- gained `mode`.
- `ninjaone_devices_maintenance` -- gained `end`, `start`, `disabled_features`
  and `reason`; `action=start` without `end` is now rejected locally instead of
  being refused by the API.

**A third inert-parameter defect, same class as the two recorded in `6df018c`.**
`ninjaone_devices_list` declared `device_class` and `online`, logged them, and
never sent them: `/v2/devices` accepts no such params, so a
`device_class=WINDOWS_SERVER` request returned the whole tenant and read like a
scoped answer. Its `cursor` param was inert for the same reason, since that
endpoint pages by `after` (last device ID). All three filters now compile into
one `df` expression, `cursor` is replaced by `after`, and `device_filter` lets a
caller write the df directly. A regression test pins the compiled expression.

Tool descriptions were rewritten to say what an agent should reach for and in
what order: which tool yields the ID the next one needs, when a fleet query
beats a per-device loop, and that a script run returns when queued rather than
when finished.

**SDK** (`mcp_node/node-ninjaone` 1.4.0 -> 1.5.0): the five path/body fixes,
`controlService` replacing the three phantom per-verb methods, plus
`getScriptingOptions`, `runPatchAction`, `getActiveJobs`, `getPolicyOverrides`,
`resetPolicyOverrides`, `getDashboardUrl`, `search`, `listDetailed`,
`automation.listTasks`, and a new `VulnerabilityResource`.
`getInventoryByKind` now forwards query params and accepts multi-segment tails.

**Docs.** `docs/vendors/ninjaone/api-reference.md` listed `/scripts`, the
`{scriptId}` body and `POST /maintenance` -- the code was written from that
table, so the table was corrected and the 16 missing endpoints added.

Evidence:

- Red: the live `ninjaone_scripts_list` 404 above, against installed 1.7.0.
- `mcp_node/node-ninjaone`: `npm run typecheck` clean, `npm test` 111 passed
  (was 94). 17 new msw tests assert one spec-verified path per endpoint;
  `onUnhandledRequest: 'error'` means a drifted path fails the suite.
- `mcp_servers/ninjaone-mcp`: `npm run typecheck` clean, `npm test` 162 passed /
  11 failed. The same 11 fail on `6df018c` with this change stashed (response-
  shaper and credential-resolution assertions, unrelated); baseline was 142
  passed / 11 failed.
- `mcp_servers/_shared`: 66 passed / 0 failed, including two new tests pinning
  the 404 hint override.
- `plugins/atlas/mcp/ninjaone/server.mjs` rebuilt with esbuild (bundled ESM,
  minified, no `node_modules`). Copied alone into an empty directory it
  completes an MCP initialize handshake as `ninjaone-mcp 1.8.0` and returns 45
  tools, with `ninjaone_devices_inventory` offering 15 kinds and
  `ninjaone_queries_run` 24 queries.
- `python3 -m pytest plugins/atlas/scripts/test_connectors_wiring.py
  plugins/atlas/hooks/test_atlas_contract.py -q`: 82 passed, 3 skipped.

UNVERIFIED - needs user retest: no live API call was made against the corrected
paths. The MCP server in this session still runs the old 1.7.0 bundle until
Claude Code restarts, and the write paths (script run, reboot, patch apply,
service control, maintenance) must not be smoke-tested against production
endpoints. After a restart, `ninjaone_scripts_list` should return the script
catalog instead of HTTP 404.

---

## 2026-08-19 -- atlas 5.14.0: the plugin talked too much and tracked too little

Released as atlas 5.14.0 (`plugins/atlas/.claude-plugin/plugin.json:3`).

**Noise.** Every routine event had a voice, and none of it was actionable.
`format_after_edit.py` printed "auto-formatted X with ruff" on every successful
edit; `prompt_optimizer.py` printed a two-line colored stderr banner on every
optimized prompt; `session_boot.py` opened each session with eight lines of
methodology recital plus a status line for claude-mem, context-mode, and
ponytail *whether present or absent*, capped at 9000 characters. Volume is not
neutral: a user who learns atlas output is skimmable stops reading the one line
that is a real blocker.

The rule is now uniform, and an advisory hook says nothing on the happy path.
`format_after_edit.py:118-121` returns silently on success. The optimizer banner is
opt-in via `ATLAS_OPTIMIZE_VERBOSE` (was opt-out via `ATLAS_OPTIMIZE_QUIET`) and
is one line when it fires (`hooks/prompt_optimizer.py:458-489`).
`session_boot.py:466-486` emits one posture line plus a single `Setup gap:` line
naming only what is missing, capped at 3000 chars with the memory snapshot cut
at 700 on a record boundary. `dispatch_tripwire.py` and `docs_drift_watch.py`
keep their content and lose their padding. Measured: the boot block went from
~5k chars to 1,744.

**The todo list.** The orchestrator had no user-visible progress surface and no
mechanical guard against dropping a stage. `TodoWrite` is now mandatory in
`plugins/atlas/skills/atlas-orchestrate/SKILL.md:92-109`: the stage map mirrors
into it at plan time, an item flips to `completed` only when its
`findings.json` entry reads `verified`, and re-reading the list is close-out
step 1. `TodoWrite` and `AskUserQuestion` were added to the skill's
`allowed-tools`, since mandating a forbidden tool is a dead rule.

**Mid-run steering.** A user message arriving during a wave is classified before
it is acted on (`SKILL.md:111-123`): a correction stops the affected work now,
new scope is inserted into the todo list at its dependency position, a process
change applies from the next wave. Ambiguity routes to `AskUserQuestion`.

**Worktree close-out.** Waves with more than one writer get
`isolation: "worktree"`, and a worktree containing changes does not clean itself
up. The done gate (`SKILL.md:174-192`) now requires committing inside a dirty
worktree first, merging into the local branch, removing the tree, then
*offering* the push. Pushing on atlas's own initiative was never allowed and is
now stated where the gate can be read.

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
dropped to haiku; both read and report, neither renders a judgment. `verifier`
and `completeness-critic` stay sonnet/medium on purpose, because cheapening the
adversarial pass works against the reason the noise was cut. Colors are assigned
by role family (cyan discovery, blue planning, green code writes, purple docs
writes, pink runtime testing, yellow/orange probe and audit, red verdict) and
pinned to Claude Code's eight-color palette. That palette is a closed set, not a
style preference: the frontmatter value is a key into the CLI's own color map
(`{red:"red",...,purple:"magenta",orange:"colour208",pink:"colour205",cyan:"cyan"}`,
confirmed by grepping the shipped binary), so a value outside it misses the map
and the dispatch renders uncolored. `ui-runtime-tester` had been set to
`magenta`, which appears in that map only as a value (what `purple` resolves to)
and never as a key, so it was rendering uncolored. Moved to `pink`.

**Verification.** `hooks/test_atlas_contract.py` gained `NoiseContract` and
`OrchestrationContract` (11 checks) so the next hook that narrates itself, or a
dropped todo/worktree rule, fails the suite. Full run:
`python3 -m pytest -q` in `plugins/atlas/hooks` -> 578 passed, 3 skipped, 67
subtests. The 3 skips are `InstalledParityContract`, which is inert until the
plugin is reinstalled at 5.14.0.

**Known gap.** Nothing above is live until the plugin reinstalls; the running
copy is 5.13.0.

---

## 2026-08-18 -- atlas 5.13.0: the NinjaOne connector listed tools it could not call

Released as atlas 5.13.0 (`plugins/atlas/.claude-plugin/plugin.json:3`,
`.kimi-plugin/plugin.json:3`), ninjaone-mcp 1.7.0, node-ninjaone 1.4.0.

**Root cause of "tools that do not work."** `mcp_servers/ninjaone-mcp/src/index.ts`
routed `tools/call` through four hardcoded `name.startsWith("ninjaone_<domain>_")`
branches and answered `Unknown tool` to everything else. Any tool whose name does
not encode its own domain was listed by `tools/list` and uncallable. Replaced with
`getDomainForTool()` (`src/index.ts:74-93`), a name -> domain index built from the
handlers' own `getTools()` at first call. `src/__tests__/flattened-navigation.test.ts`
now pins routability rather than naming.

**Coverage.** `mcp_node/node-ninjaone` covered five resources; everything in
`docs/vendors/ninjaone/api-reference.md:81-158` had no client code. Added
`resources/queries.ts`, `resources/automation.ts`, `resources/directory.ts`, and
extended `resources/devices.ts` with per-device inventory, `runScript`,
`startMaintenance`, `cancelMaintenance`. All wired onto `NinjaOneClient`
(`src/client.ts`). Tool count 26 -> 39; near-identical endpoints collapse behind
an enum (`ninjaone_queries_run` covers all 13 `/v2/queries/*`,
`ninjaone_devices_inventory` covers 9 per-device paths) rather than one tool each.

**Verified behaviors.** Tenant scoping builds `df: "org = <id>"`, never
`organizationId` -- those endpoints have no such parameter, so passing one filters
nothing while returning a whole-tenant result that reads scoped. Unparseable
`installed_after` / `installed_before` drop the filter instead of sending `NaN`.
`ninjaone_devices_activities` now actually sends its `activity_type` as `type`
(`api-reference.md:79`); the property was declared and never read.

**Annotations.** `src/annotate-tool.ts` classified by name pattern:
`ninjaone_devices_maintenance` fell through to the read-only default while
mutating state, and `ninjaone_queries_run` was marked a write because its name
contains "run". Explicit overrides plus `src/__tests__/annotations.test.ts`,
which fails if a mutation-implying name lands in the read class.

**Supersedes 5.12.0's placement.** `ninjaone_devices_os_patch_installs` moved
from the devices domain to queries and shares one routing path with
`ninjaone_queries_run`. The duplicate client methods
`devices.getOsPatchInstalls` / `listOsPatchInstalls` and their orphaned
`unwrapQueryResults` helper are removed (node-ninjaone 1.4.0).

**Deliberately unshaped.** NinjaOne apidocs are JS-rendered and return nothing, so
response field names for the new endpoints are unverifiable. Records pass through
without summary functions rather than being narrowed against guessed names.

**Fixed: node-ninjaone's suite could not run.** Nine test files, a vitest
config, an empty `scripts` block, and no `msw` or `vitest` in devDependencies.
Added both plus `@vitest/coverage-v8` and the missing scripts; the 82 existing
tests pass unchanged. New `tests/integration/resources.test.ts` asserts that
`queries`, `automation`, and `directory` are reachable on `NinjaOneClient` and
that each method hits its documented path, which is the failure mode this
release hit. Suite: 94 passed.

**Evidence.** `tsc --noEmit` clean. Suite 142 passed / 11 failed vs a pre-change
baseline of 94 / 11 -- 48 tests added, zero new failures; the 11 are pre-existing
mock-shape mismatches. Isolated bundle handshake against
`plugins/atlas/mcp/ninjaone/server.mjs`: ninjaone-mcp 1.7.0, 39 tools, all 35
domain tools reached a handler with zero `Unknown tool`.

**Open.** No new endpoint has been exercised against the live API.


## 2026-08-18 -- atlas 5.12.0: NinjaOne OS patch history

Released as atlas 5.12.0 (`plugins/atlas/.claude-plugin/plugin.json:3`,
`.kimi-plugin/plugin.json:3`), ninjaone-mcp 1.6.3, node-ninjaone 1.3.0.

The NinjaOne connector could not answer patch questions. Its four domains
(devices, organizations, alerts, tickets) wrap no part of the `/v2/queries/*`
API, and the only fallback, `ninjaone_devices_activities`, truncates at the
40,000-char response cap while saturated with remote-session records, so it
cannot reach back a week on a busy device.

- New tool `ninjaone_devices_os_patch_installs`
  (`mcp_servers/ninjaone-mcp/src/domains/devices.ts`). With `device_id` it hits
  `/v2/device/{id}/os-patch-installs`; without one it hits
  `/v2/queries/os-patch-installs`. Filters: `status` (INSTALLED/FAILED),
  `installed_after`, `installed_before`, `organization_id` or `device_filter`,
  `limit`, `cursor`. Requires the `monitoring` API scope.
- Tenant-wide scoping goes through NinjaOne's `df` device filter, not
  `organizationId`, which those endpoints do not accept. The tool builds
  `df: "org = <id>"`; an explicit `device_filter` overrides it. Pinned by test.
- `installed_after` / `installed_before` accept ISO 8601 or epoch seconds. An
  unparseable value drops the filter instead of sending NaN, so a typo cannot
  return an empty result that reads as a real answer.
- Patch records are returned unshaped. NinjaOne's apidocs pages are JS-rendered
  and the response schema could not be verified, so nothing narrows the record
  to guessed field names.
- SDK: `devices.getOsPatchInstalls()` and `devices.listOsPatchInstalls()`
  (`mcp_node/node-ninjaone/src/resources/devices.ts`), both normalizing the bare
  array and `{ cursor, results }` envelope shapes to an array.

Evidence: `npm run typecheck` clean. `vitest src/__tests__/domains/devices.test.ts`
18 passed, 2 failed; both failures reproduce on `81af28f` with the change stashed
and are unrelated response-shaper assertions. `plugins/atlas/mcp/ninjaone/server.mjs`
rebuilt (esbuild, bundled ESM, minified, no `node_modules`); copied alone into an
empty directory it completes an MCP initialize handshake as ninjaone-mcp and
returns 27 tools, up from 26, including the new tool with all ten schema
properties.

Not fixed here: `ninjaone_devices_activities` declares an `activity_type`
property that its handler never reads, so the filter is inert.

---

## 2026-08-18 -- atlas 5.11.0: cut the terminal noise, make decisions block

Released as atlas 5.11.0 (`plugins/atlas/.claude-plugin/plugin.json:3`,
`.kimi-plugin/plugin.json:3`).

**The boot banner was the noise, and it was measurable.** `hooks/session_boot.py`
emitted 9,820 bytes on every SessionStart. 10,874 chars of that was the memory block,
because `scripts/atlas_memory.py:load_snapshot()` injected the whole of MEMORY.md, whose
cap is 20,000 chars. The content: ~40 lines of `Tool 'Write' errored 2x in
agent-a870d7a4169e4bb8b`, six near-identical copies of one user correction filed once per
subagent scope, and fragments cut mid-word. New `filter_for_recall()` filters injection
only and never the file -- drops tool-error telemetry and junk scopes (`agent-<hex>`,
`.run`, `.atlas`), collapses near-duplicates by normalizing away the `(project)` qualifier,
and caps at 8 entries / 1,200 chars newest-first. Measured after: SessionStart 9,820 ->
3,649 bytes, memory block 10,874 -> 1,068 chars.

**The junk was still being written.** `hooks/memory_capture.py` refuses subagent scopes,
never captures tool-error tallies (the counts stay in atlas_db for atlas-audit; recall was
their only consumer), truncates on a word boundary, and is unbound from `SubagentStop` in
`hooks/hooks.json` -- per-dispatch capture is what produced one copy per agent, and the
parent `Stop` already resolves subagent sessions.

**Two Stop hooks narrated their own bookkeeping.** `memory_capture` announced "captured N
memory fact(s)" on every Stop. additionalContext on Stop costs a whole model turn to say
nothing, the same defect `nudge.py` carried until 5.9.0. Silent on success now.

**Decisions stop the line.** `output-styles/atlas-orchestrator.md` asked for a
`DECISION NEEDED:` label and only "preferred" AskUserQuestion; a label scrolls past in a
fast-moving terminal. A decision that gates the next step now MUST go through
AskUserQuestion and wait, up to three batched into one call. Prose is reserved for an FYI
decision that does not gate the work and names the default already taken.
`skills/atlas-orchestrate/SKILL.md` closes the other lost path: a subagent returning
`DECISION NEEDED:` makes AskUserQuestion the orchestrator's very next action, before
further dispatch or synthesis.

Verification: `python3 -m pytest plugins/atlas/hooks plugins/atlas/scripts -q` -- 1136
passed. New coverage: `RecallFilterTest` (8), `QuietTerminalContract` (5, including a hard
byte ceiling on SessionStart so this cannot creep back), `DecisionsAreBlockingContract` (2).

---

## 2026-08-18 -- atlas 5.10.0: no nested subagents, and stop sending a squad after a one-file change

Released as atlas 5.10.0 (`plugins/atlas/.claude-plugin/plugin.json:3`,
`.kimi-plugin/plugin.json:3`). Both rules were asserted in prose and enforced nowhere.

**Subagents launched subagents.** No agent definition listed `Agent` or `Task` in
`disallowedTools`, and no hook denied a nested dispatch. A nested agent is invisible to
the orchestrator that owns the task: its dispatch is never counted toward verifier
coverage, its verdict never reaches `findings.json`, its context is unreachable. Fixed in
two independent layers so a change to either alone cannot reopen the hole: all 12 specs in
`plugins/atlas/agents/` now carry `Agent, Task` in `disallowedTools` plus a "You do not
dispatch" section, and `hooks/dispatch_tripwire.py:123` denies any `Agent`/`Task` whose
`transcript_path` is a `subagents/` transcript. That deny runs before the `ATLAS_TRIPWIRE`
kill switch (a structural invariant is not a taste setting) and before any DB call, because
a subagent's session_id has no run row and everything downstream of `current_run_id()`
returns early.

**Every task cost two subagents.** Law 5 (`skills/atlas-orchestrate/SKILL.md:111`) required
an `atlas:verifier` dispatch to pair each implementer, "no exceptions, no it is trivial",
and completion-gate condition (g) enforced exactly that. A one-file change with a passing
test still needed a second agent, which contradicts atlas's own doctrine that verification
is a test run, not a subagent. Condition (g) is now
`max(0, unpaired_implementer_dispatches - verified_findings_stamped_this_run)`
(`hooks/completion_gate.py`): a `verified` entry written during the run pairs an
implementer exactly like a verifier dispatch, scoped to the run window so an inherited or
undated entry earns nothing. `SKILL.md` gains a wave-sizing ladder.

**The orchestrator still never does the work.** Right-sizing is about how many subagents,
never about working inline. The deny tier got tighter, 8 inline ops to 6
(`hooks/dispatch_tripwire.py:32`). Tightening is safe because the count now excludes the
orchestrator's own `docs/` and `.atlas/` writes via
`atlas_db.unsanctioned_inline_ops_since_last_dispatch` -- counting those was a latent
deadlock, since the completion gate orders exactly those writes at closeout and the
tripwire would have denied them.

Verification: `python3 -m pytest plugins/atlas/hooks plugins/atlas/scripts -q` -- 1129
passed. New coverage: `NestedSubagentDenyTest` (7), `TestRunPairsAnImplementerTest` (5),
`UnsanctionedInlineOpsTest` (5), `NoNestedSubagentsContract` (4),
`RightSizedDelegationContract` (4).

---

## 2026-08-18 -- atlas 5.9.0: the four atlas-side defects the usage-insight report measured

Released as atlas 5.9.0 (`plugins/atlas/.claude-plugin/plugin.json:3`,
`.kimi-plugin/plugin.json:3`). Source: `~/.claude/usage-data/report-2026-08-18-075202.html`,
6,284 messages across 369 sessions, 2026-07-02 to 2026-08-17.

**1. The verifier had no write path for its verdict.**
`plugins/atlas/agents/verifier.md:7` declares `disallowedTools: [Write, Edit, MultiEdit,
NotebookEdit]`, and the file never mentioned `findings.json`. The completion gate's
condition (b) (`plugins/atlas/hooks/completion_gate.py:85`) reads
`.atlas/.run/findings.json` for `status: "verified"`. The contract required a file the
agent was structurally prevented from writing and never told about, so verdicts came back
as prose and the gate re-tripped. Fixed with `plugins/atlas/scripts/atlas_finding.py` (a
Bash-invocable atomic append the verifier can actually run), a MANDATORY final step in
`agents/verifier.md:72`, and a `PreToolUse`/`PostToolUse` bracket around every `*verifier*`
dispatch in `hooks/dispatch_tripwire.py:227` that flags a returned verifier which added no
row.

**2. Closeout gates turned a handoff request into a fresh dispatch wave.** The gate's block
text led with "dispatch atlas:completeness-critic", and `atlas-handoff` had no preflight.
`hooks/completion_gate.py:250` now orders remediation smallest-first (write the unwritten
record inline; dispatch only for evidence that does not exist yet; never start a dispatch
that cannot finish), and `skills/atlas-handoff/SKILL.md:19` gains a Step 0 gate preflight
ahead of the summary body.

**3. Stale MCP credentials ate whole sessions.** New
`plugins/atlas/hooks/connector_credential_watch.py`, wired `PostToolUse` on `mcp__.*`
(`hooks/hooks.json`): on the first 401/403, or a 400 whose body names the token, from any
MCP tool, inject one instruction to restart the server rather than sweep the remaining
endpoints. Once per server per session, advisory only, `ATLAS_CONNECTOR_WATCH=off`.

**4. nudge.py announced its own success on Stop.** additionalContext on Stop prompts
another model turn. `hooks/nudge.py` is now silent on the success path.

Also closed here (moved out of `docs/ROADMAP.md`): the "[active] Reinstall after the
5.6.0 bump" item. `InstalledParityContract` no longer skips -- all three assertions run
and pass against the installed 5.9.0 cache.

Verification: `python3 -m pytest plugins/atlas/hooks plugins/atlas/scripts -q` -- 1082
passed. New coverage: `scripts/test_atlas_finding.py` (9),
`hooks/test_connector_credential_watch.py` (11), `VerifierVerdictBracketTest` in
`hooks/test_dispatch_tripwire.py` (6), and
`hooks/test_atlas_contract.py::InsightRemediationContract` (7 permanent invariants pinning
each fix).

---

## 2026-08-11 -- atlas 5.8.0: subagents fell back to Bash grep because serena died first

Released as atlas 5.8.0 (`plugins/atlas/.claude-plugin/plugin.json:3`, `.kimi-plugin/plugin.json:3`).

Measured across the 12 most recent recorded subagent transcripts under
`~/.claude/projects/*/subagents/`: 378 Bash calls (190 `cd`, 61 `grep`, 25 `cat`, 15 `sed`)
against 8 successful MCP calls. All 9 serena calls failed. Zero lean-ctx calls in any run.
Three of the twelve never called `ToolSearch` at all. The agents were not ignoring their
tools - they were taking a documented fallback that fired on every single dispatch.

Three defects in series:

- The mandated batched `ToolSearch("select:...")` named serena only. serena failed on the
  target repo (`KeyError: 'languages'`), and since nothing else had been loaded, `Bash grep`
  was the only reader left. lean-ctx sat in the agents' tool tables but never in the line
  that loads a schema (`plugins/atlas/agents/*.md`).
- 5.7.1 taught agents to recognize the broken `.serena/project.yml` and fall back; nothing
  ever repaired the file, so the fallback fired forever.
- A dispatch could omit its TOOLS block and nothing objected.

Fixes: one batched `ToolSearch` per agent spanning lean-ctx + serena + context-mode with an
explicit serena-down ladder to `ctx_search`/`ctx_read`
(`plugins/atlas/agents/*.md`); `heal_serena_project()` in
`plugins/atlas/hooks/session_boot.py` appends the required `languages:` key at SessionStart
(idempotent, never creates an absent config, fails open); a PreToolUse deny in
`plugins/atlas/hooks/dispatch_tripwire.py` for an `atlas:*` dispatch that orders no
`ToolSearch`, bound via `hooks.json` on `Agent|Task`; and the same block in
`skills/atlas-orchestrate/references/subagent-kit.md`. 10 contract tests added; full hook
suite 500 passed.

---

## 2026-08-11 -- atlas 5.7.1: serena was never activating a project

Released as atlas 5.7.1 (`plugins/atlas/.claude-plugin/plugin.json:3`, `.kimi-plugin/plugin.json:3`).

5.7.0 made every agent name serena's tools correctly and serena still did nothing. Two
configuration defects sat in series underneath it:

- serena 1.6 made `languages:` a `ProjectConfig` field with no default. Every
  `.serena/project.yml` on this machine predates the rename and carries only
  `language_servers:`, so `serena_config.py:569` raises `KeyError: 'languages'`, the project
  is skipped at load, and every symbol tool answers `No active project`.
- `~/.mcp.json:57` - the entry the session actually reads - launched the server with
  `--context claude-code` and no `--project`, so nothing activated even where the yml was
  valid.

Together they produced the always-empty status bar, the `tools/list`-then-silence logs, and a
29% serena tool error rate (against 4.6% for context-mode and 6.8% for lean-ctx) that read as
a bad tool rather than a bad config.

The first determination, "the native `LSP` tool subsumes serena, remove it", was wrong and is
recorded as such. `LSP` takes `(filePath, line, character)` and returns locations;
`find_symbol` takes a name and returns a body. Serena's symbol-edit tools have no native
equivalent, and its `claude-code` context excludes `read_file`, `search_for_pattern` and four
others by construction, so it never overlapped lean-ctx or context-mode at all.

Changed: all 12 agents load the symbol toolset in one up-front `ToolSearch`; the dispatch
brief carries a `NON-INTERACTIVE` clause overriding serena's `interactive` default mode, which
tells subagents to ask the user questions they cannot ask; `lsp-and-symbols.md` and
`capability-routing.md` document the serena-vs-`LSP` split and the active-project
preconditions; three contract tests enforce all of it. Full detail in
`.atlas/findings/2026-08-11-serena-never-activated.md`.

Known gap: ~40 other `.serena/project.yml` files on the machine still lack `languages:`; the
sweep was declined. Repos with no project.yml are unaffected.

---

## 2026-08-06 -- atlas 5.7.0: subagents call the MCP tools, at the right tier

Released as atlas 5.7.0 (`plugins/atlas/.claude-plugin/plugin.json:3`, `.kimi-plugin/plugin.json:3`), marketplace 3.6.0.

**The defect.** Atlas subagents were told to "use `serena`" and to "route noisy output through `context-mode`" in prose. Those are deferred MCP tools: the schema is not in a subagent's tool list until it calls `ToolSearch`, so an agent looking for a tool literally named `serena` finds nothing and falls back to `Grep` + `Read` without saying so. `lean-ctx` and `claude-mem` appeared in no agent body at all. Three agents (`schema-inventory.md:4`, `rls-privilege-audit.md:4`, `naming-glossary-audit.md:4`) additionally carried a `tools:` frontmatter allowlist, which excludes every `mcp__*` tool by construction, so the routing could not have worked there even if the names had been right.

**The fix, agent side.** All 12 agents in `plugins/atlas/agents/` now carry a tool-routing table ahead of their Method section: need, exact callable tool name, and what it replaces. The names are real (`ctx_compose`, `get_symbols_overview`, `find_symbol`, `find_referencing_symbols`, `replace_symbol_body`, `get_diagnostics_for_file`, `ctx_callgraph`, `ctx_search`, `ctx_batch_execute`, `ctx_execute_file`, `ctx_fetch_and_index`, `query-docs`, claude-mem `search`/`timeline`/`get_observations`), each agent gets only the rows its job needs, and every agent is told to `ToolSearch` for schemas first and to search by keyword because server prefixes differ per install. The three `tools:` allowlists are removed; `disallowedTools` already carried the read-only guarantee.

**The fix, tier side.** `effort` is a real plugin-agent frontmatter key (`low`/`medium`/`high`/`xhigh` or an integer, confirmed against the CLI's own validator strings) and is the only reasoning-depth lever available to a subagent - there is no `thinking` key. Every agent now declares one. Sonnet is the ceiling for `atlas:*`: `rls-privilege-audit` drops from opus, and the `SKILL.md` tier table no longer routes `planner`, `completeness-critic`, or critical `verifier` work to opus. Effort is `low` for the nine roles that execute a spec the orchestrator already wrote and `medium` for the three that render an independent verdict against evidence they were not handed. The rationale is stated where it can act: a subagent that appears to need a bigger model is an underspecified prompt, and the fix is the prompt.

**The fix, orchestrator side.** The routing table in `capability-routing.md` already existed and did not change behavior, because nothing required the orchestrator to put those names into a dispatch. The enforcement point moved into the prompt feed: `subagent-kit.md`'s dispatch spec now has a required `TOOLS` block, `prompt-optimization.md` makes naming exact tools a per-dispatch rule with the failure mode spelled out, and `capability-routing.md` gains a Step 2b table of the names to paste, plus the claude-mem worker-runtime argument shapes that caused its historical error rate. `subagent-kit.md` also now warns that a fork inherits the parent's model and effort, so an agent file's `model: sonnet` / `effort: low` do not apply to a forked dispatch.

**Contract test.** `plugins/atlas/hooks/test_atlas_contract.py` gains `AgentTierContract` (7 tests) rather than a verifier subagent: every agent declares a valid `effort`; no agent exceeds sonnet; only `verifier`, `completeness-critic`, and `rls-privilege-audit` get `medium`; no agent carries a `tools:` allowlist; every agent names a `ToolSearch` instruction and at least one context-mode/lean-ctx tool; the five code-facing agents name a serena symbol tool.

Evidence: `python3 -m pytest plugins/atlas/hooks/test_atlas_contract.py -q` -> **31 passed, 48 subtests passed in 2.03s**. Negative control: setting `planner` to `model: opus` and stripping its `effort` line fails 3 of the 7 new tests (`effort tier drift: ['planner.md: None (want low)']`), restored after.

Not addressed: nothing enforces at runtime that a dispatched subagent actually called an MCP tool. The contract test proves the instruction is present and callable, not that the model obeyed it. Per-dispatch tool-use telemetry already lands in `~/.atlas/atlas.db`; measuring MCP-tool share per agent from it is the follow-up.

---

## 2026-08-06 -- armada 1.1.0: setup you can actually run, branding first

Released as armada 1.1.0 (`plugins/armada/.claude-plugin/plugin.json:3`, `.kimi-plugin/plugin.json:3`), marketplace 3.5.0.

**The defect.** Claude Code discovers only `plugins/<p>/skills/<name>/SKILL.md`, `plugins/<p>/commands/*.md` and `plugins/<p>/agents/`. armada had no `commands/` directory at all and exactly one skill directory, so its 123 department commands and 156 department skills -- all nested under `skills/armada/departments/` -- were invisible. The single visible skill opened with an `## Elicitation` section instructing it to ask an `AskUserQuestion` (org setup / department onboarding / brand enforcement / connector provisioning) before doing anything, and there was no skill to route any of those answers to. `/armada` therefore asked a question, had nowhere to send the answer, and burned the turn.

**The fix: three setup skills promoted to the discoverable level, in run order.** `armada-brand` (step 1) detects org name, logo, colors, voice and commit style from `package.json`, `README.md`, theme files and `git log`, asks at most one question covering only what it could not detect, and writes the `org:` and `branding:` blocks of `.atlas/org-config.yaml`, merging rather than truncating. `armada-department` (step 2) refuses to run before branding exists, resolves a department name (with aliases), reads the real `skills/` and `commands/` listings out of the plugin tree, and writes `.atlas/departments/<dept>.yaml` from the existing seed template; with no argument it prints the 11-department table with live state and stops. `armada-connect` (step 3) reports which vendor connectors are live in-session versus missing credentials, and names the exact `userConfig` keys -- credentials stay on the atlas plugin and are never accepted in chat.

**Departments activate by config, not by copying.** Department skills and commands stay in the plugin tree as the department agent's reference library; the yaml is the activation record. One copy of the content, so it cannot drift from the plugin, and nothing is written into the user's `.claude/`. The department files are not slash commands in a project, and the root skill and new README now say so instead of implying otherwise.

**The root `armada` skill no longer elicits.** Its `## Elicitation` section is gone, `allowed-tools` is read-only (`Read, Glob, Grep, Bash`), and its job is a state scan that ends in exactly one recommended next command.

**Contract test.** `plugins/armada/tests/test_armada_contract.py` (14 tests) locks the invariants that broke: the four setup skills resolve as `skills/<name>/SKILL.md`, dir names match frontmatter names, names are unique, the root skill contains no `AskUserQuestion` and declares no write tools, every `${CLAUDE_PLUGIN_ROOT}/...` path cited in any skill resolves to a real file (this caught a bad seed path during authoring), all 11 department dirs have their agent, and the two manifests agree on version while declaring no credentials.

Evidence: `python3 plugins/armada/tests/test_armada_contract.py` -> **14 tests, OK**. Against the pre-change tree the same assertions fail: `git show HEAD:plugins/armada/skills/armada/SKILL.md | grep -c AskUserQuestion` -> `1`, `git ls-tree --name-only HEAD plugins/armada/skills/` -> `plugins/armada/skills/armada` (one skill), `git ls-tree HEAD plugins/armada/commands/` -> empty.

Not addressed: the per-department `.mcp.json` files under `skills/armada/departments/*/` are equally undiscovered (only a plugin-root `.mcp.json` loads). Connectors work today because atlas declares them; armada's copies are dead files.

---

## 2026-08-06 -- atlas 5.6.0: the carried gaps closed, and the gate's own blind spot with them

Released as atlas 5.6.0 (`plugins/atlas/.claude-plugin/plugin.json:3`, `.kimi-plugin/plugin.json:3`). Every item below was a gap this repo had recorded and left open, either in ROADMAP or as an honest caveat inside an earlier CHANGELOG entry. Evidence: `.atlas/evidence/2026-08-06-atlas-5.6.0-gap-closure.md`.

**The one pre-existing test failure, explained and fixed.** `scripts/test_connectors_wiring.py` still discovered connectors by globbing `*.mcpb`, a layout the 2026-07-31 release replaced with vendored ESM bundles. Discovery returned an empty dict, so three of its four bundle tests passed vacuously and `test_every_mcp_server_has_a_bundle` failed. Discovery now keys on `mcp/<name>/server.mjs`; a new `test_connectors_are_discoverable_at_all` fails loudly if discovery ever goes empty again, and `test_mcp_server_runs_vendored_bundle_through_env_preloader` asserts the real `node --import ${CLAUDE_PLUGIN_ROOT}/mcp/_env/load.mjs .../server.mjs` shape instead of the retired `launch.sh` contract. 9 passed.

**Gate-block persistence (`facets.gate_block_count` was permanently NULL).** `completion_gate.py` now writes one `friction_events` row per block (category `gate_block`, weight = number of failed conditions, snippet naming them: `conditions: a,b,f`), and `chronicle_facet.py` counts them into the facet. Wiring it surfaced a second defect: `_sync_friction_events` deleted *every* friction_events row for the session before re-mirroring `signals`, which silently erased both the new `gate_block` rows and `memory_capture`'s `memory_drop` rows -- neither of which any signal can reinsert. The delete is now scoped to the categories that hook actually owns (`chronicle_facet.py:_sync_friction_events`).

**The gate's no-telemetry blind spot.** Conditions (a), (b), (f) and (g) key off the atlas_db run-write signal, which could not distinguish "this run wrote no files" from "nothing was ever recorded". A session whose telemetry never landed therefore got a gate that enforced only "the docs files exist" -- the skipped-reads-as-passed failure mode, previously asserted as a KNOWN GAP in `test_atlas_contract.py`. `_run_written_paths` now falls back to the git working tree when the run has zero `events` AND zero `tool_calls`; a run that logged activity and reports no writes is still trusted, so the dirty-tree false block the 2026-08-06 entry below fixed stays fixed. Both halves are asserted (`test_no_telemetry_falls_back_to_git_condition_f`, `test_gate_trusts_a_run_row_that_reports_no_writes`).

**SECURITY: ten more secret shapes were trackable inside allowlisted folders.** The 2026-08-05 entry closed the ordering bug but explicitly did not claim full coverage. Probing with `git check-ignore` found `*.pgdump`, `*.dmp`, `*.rdb`, `*.bacpac`, `*.sqlite`, `*.sqlite3`, `*.db`, `*.jceks`, `*.keytab` and `*.p7b` still trackable under `docs/`, `.atlas/` and `plugins/`; the shapes that entry named as unverified (`*.jks`, `*.keystore`, `*.p8`, `id_ecdsa`, `.git-credentials`, `secrets.yml`) were in fact already covered. All ten are now in the terminal block. No tracked file matches any new pattern (`git ls-files` verified), and `docs/CHANGELOG.md`, `README.md` and `.atlas/findings/INDEX.md` remain trackable. A new `GitignoreSecretContract` probes 24 paths on every test run so this cannot regress silently.

**`skill_factory.py` deleted.** 5.5.0 unwired `auto_skill.py` but left the script that actually wrote the SKILL.md files sitting in `scripts/`, callable by anything, and `atlas-setup` still verified its presence as a deployment step. Both the script and `test_skill_factory.py` are gone, `atlas-setup` no longer checks for it, and `test_no_script_writes_a_skill_either` asserts no script under `scripts/` writes a SKILL.md (reading one is still fine -- the asset auditor inventories them).

**Facet enrichment is a command, not a prose step.** `atlas_doctor.py --enrich-facet <session_id> '<json>'` validates keys against `atlas_db.FACET_COLUMNS` and writes the LLM-judged columns; unknown columns, non-object payloads and unparseable JSON all exit 2. The judgment stays the model's; the write is now deterministic and testable.

**Manifest and README drift corrected.** Both plugin manifests still advertised `auto-skill` and "automatic skill creation from session transcripts"; the Kimi manifest claimed 22 skills and 16 task skills (real: 21 and 14) and 11 hooks (real: 12, and `docs_drift_watch.py` was never listed). The plugin README repeated the same auto-skill claim and a 22-skill count.

Evidence: `cd plugins/atlas && python3 -m pytest hooks scripts -q` -> **1028 passed, 3 skipped, 56 subtests passed**. The 3 skips are `InstalledParityContract` (installed cache at 5.5.0 vs manifest 5.6.0); they un-skip and pass after reinstall.

---

## 2026-08-06 -- Stop-hook noise: stop gating research-only runs and stop narrating passes, stop injecting nudge into subagent replies

A user-reported transcript showed a chain of Stop-hook messages each forcing another assistant turn, burying the actual decision point. Three defects fixed:

- **`completion_gate.py` conditions (a) evidence and (b) verified-finding no longer apply to a run that shipped zero non-docs code.** A prior run answered a question (no code shipped) and was still blocked on "no verified finding" -- the model then edited `findings.json` purely to satisfy the gate, inventing a schema key and corrupting the ledger. (a) and (b) now reuse the exact `_nondocs_changed` run-write signal already computed for (f)/(g): both are skipped when this run's own activity wrote no non-docs files. Conditions (c)/(d)/(e)/(h) (docs files existing, ROADMAP reconciled) are unaffected and still evaluated unconditionally. When code did ship this run, (a)/(b) block exactly as before.
- **The gate no longer narrates a pass.** It previously emitted `[atlas] completion_gate: this run wrote zero non-docs files, so conditions (f)... and (g)... were not evaluated this Stop` as `additionalContext` on every zero-code-change Stop -- in a long session this fired every single turn, pure noise that invited a reply. The gate is now silent on every pass; it speaks only when it blocks. (Telemetry/logging of the same signal, if any is later added, is a separate concern from what reaches the model.)
- **`nudge.py` removed from the `SubagentStop` binding in `plugins/atlas/hooks/hooks.json`** (now `Stop` only). The self-improvement nudge injected "capture the reusable lesson / confirm docs match" into a dispatched subagent's context immediately before it composed its final response; four of six dispatched agents in the reported session answered that prompt instead of returning their deliverable, each costing a full resume round trip. A subagent reports its lesson to its orchestrator in the deliverable -- it has no business writing to the ledger on its own. `ingest_session.py` was confirmed to emit nothing into the model's context on `SubagentStop` (silent DB mirroring only), so it was left untouched as instructed. `memory_capture.py` was also left untouched per explicit scope, but investigation found it does **not** match the "captures silently" assumption: it emits an `additionalContext` summary of what it captured on both `Stop` and `SubagentStop` (`memory_capture.py:413-422`) -- a real instance of the same class of noise this fix targeted for `nudge.py`, flagged here rather than silently changed.

`plugins/atlas/hooks/test_completion_gate.py` gained tests: a run with zero non-docs changes and no evidence/findings passes the gate with empty stdout; the same run still blocks on missing evidence/findings once it has shipped code; a DB read error on the run-write query fails open to a silent pass rather than a warn. `plugins/atlas/hooks/test_nudge.py` gained a `hooks.json`-binding test asserting `nudge.py` is present under `Stop` and absent under `SubagentStop`.

Evidence: `python3 -m pytest plugins/atlas/hooks -q` -> 467 passed (was 460), 8 subtests passed, 0 failures. This entry's `.atlas/.run/findings.json` record is `needs-verification`, not self-certified `verified` -- an independent verifier owns promoting it.

## 2026-08-06 -- docs_drift_watch.py: session-scoped debounce, cached git calls, atomic state writes

An independent verifier confirmed the mechanical claims in the entry below but found three defects in `plugins/atlas/hooks/docs_drift_watch.py`, fixed in this pass:

- **Debounce was repo-global, not session-scoped.** The state file at `.atlas/.run/docs_drift_watch.json` carried no session identity, so a fresh session could inherit a prior session's streak and stay silent through its first drifting edits -- breaking the module's own "first drifting edit always warns" guarantee. Fixed: the state file now stores the `session_id` from the PostToolUse payload; a differing or missing `session_id` resets the streak to 0 before it increments.
- **The git subprocess ran on every qualifying edit, debounce or not.** Measured ~38ms avg / 46ms max per edit (two `git diff` calls plus one `git rev-parse`) on a near-empty repo. Fixed: the git result is cached in the same state file, keyed on `time.monotonic()`, and reused for `GIT_CACHE_TTL_SECONDS = 2` (no config knob). Re-measured on the same kind of repo: ~20.8ms avg / ~34.3ms max per edit. Bailing out before any git call on `docs/`/`.atlas/` paths, no-`docs/`-root, and `ATLAS_GATE=off` was already in place and unaffected. The tradeoff: within the 2s window a burst of edits can report a slightly stale non-docs file count; the drift/no-drift boolean itself is unaffected because same-direction bursts (all-docs or all-non-docs) don't change that outcome mid-burst.
- **State writes were not atomic.** `_save_state` did a bare `path.write_text(...)`; a crash mid-write could corrupt the file. Fixed: write to a temp file in the same directory, then `os.replace()` onto the target (atomic on POSIX), with temp-file cleanup on any failure. A lost increment under concurrent invocations remains an accepted, fail-open tradeoff.

`plugins/atlas/hooks/test_docs_drift_watch.py` gained 6 tests: differing/missing/same `session_id` streak handling, git-cache reuse-then-refresh (call counted via monkeypatch, no real sleep), docs/`.atlas` paths never reaching git, and atomic replace leaving no partial file on a simulated write failure. One pre-existing test (`test_drift_cleared_then_reintroduced_warns_again`) now sleeps past the 2s cache TTL where it needs to observe a real git-state change made moments earlier -- a direct consequence of the new cache, not a flaky test.

Evidence: `python3 -m pytest plugins/atlas/hooks -q` -> 460 passed (was 454), 0 failures. `pyright` on both touched files -> 0 errors, 0 warnings (the one pre-existing `memory_capture.py:84` error is untouched and unrelated). This entry's `.atlas/.run/findings.json` record is `needs-verification`, not self-certified `verified` -- an independent verifier owns promoting it.

## 2026-08-06 -- Inline docs-drift warning (PostToolUse), so completion_gate's Stop check is a backstop, not the first notice

`completion_gate.py` condition (f) only ever fires at Stop -- often many edits after the moment code drifted from `docs/`. New PostToolUse hook `plugins/atlas/hooks/docs_drift_watch.py` (matcher `Edit|Write|MultiEdit`) surfaces the same signal inline, immediately after the edit that caused it.

- `_find_root`, `_docs_drift`, and `_git_changed_paths` were extracted out of `completion_gate.py` into a new shared module, `plugins/atlas/hooks/docs_drift.py` (public names `find_root`, `docs_drift`, `git_changed_paths`). `completion_gate.py` imports and re-aliases them to their old underscored names, so its own tests and public behavior are unchanged (verified: `test_completion_gate.py` unmodified, still green).
- `docs_drift_watch.py` is a silent no-op when: no project root with `docs/` is found, `ATLAS_GATE=off`, the edited file is itself under `docs/`, or under `.atlas/`. Otherwise it computes drift via the shared helper and warns once, naming the count of non-docs files changed and the instruction to dispatch `atlas:docs-curator` before Stop.
- Debounced via run-scoped state at `.atlas/.run/docs_drift_watch.json` (own file, distinct from `atlas_db`): warns on the first drifting edit, then every 5th one after, and resets the streak the moment a `docs/` file reappears in the diff so a later regression warns again immediately. Fails open on any error, including an unreadable/corrupt state file.
- Wired into `plugins/atlas/hooks/hooks.json` under `PostToolUse`, alongside the existing `format_after_edit.py` entry. Hook count corrected from 12 to 13 in `plugins/atlas/README.md` and `docs/architecture/atlas-plugin-map-2026-07-17.md` (the latter was also missing `chronicle_facet.py` from its table; folded in while touching the count).

Evidence: `python3 -m pytest plugins/atlas/hooks -q` -> 454 passed (was 445 before this change; 9 new tests in `test_docs_drift_watch.py`), 0 failures. `pyright plugins/atlas/hooks/` -> 1 pre-existing, unrelated error in `memory_capture.py:84` (confirmed present before this change), 0 errors in any file touched by this entry.

## 2026-08-05 -- Chronicle/insights schema, atlas-doctor self-improvement skill, and two root-cause fixes for a learning stall

**Released as atlas 5.4.0** (`plugins/atlas/.claude-plugin/plugin.json:3`), marketplace 3.2.0
(`.claude-plugin/marketplace.json:5`), commit `da0f90e`. Manifest descriptions in both files
were corrected to the verified counts: 21 skills (`atlas-doctor` was missing) and 12 hooks
(`chronicle_facet` was missing); they had read 20 and 11. Per-plugin release notes live in
`plugins/atlas/CHANGELOG.md`.

Root-cause investigation (`.agents/notes/atlas-self-improvement-rootcause.md`) found that atlas's own capture pipeline worked but consumption of what it captured was dead: `improvements` was 24 days stale, `asset_verdicts` 27 days stale, and lessons written to `MEMORY.md` after 2026-07-16 were silently discarded. This entry ships the schema and skill that let atlas mine, review, and apply its own findings, plus fixes for both silent-drop causes.

- Added three tables to `plugins/atlas/scripts/atlas_db.py`: `facets` (`atlas_db.py:43-52`, one deterministic+LLM-enriched insight row per session, primary key `session_id`), `friction_events` (`atlas_db.py:57-60`, categorized friction events), and `findings` (`atlas_db.py:62-67`, doctor-produced findings with a `UNIQUE fingerprint` and a `status` lifecycle of `open|accepted|rejected|applied|verified|regressed`). `improvements` extended additively with `finding_id`, `metric`, `baseline_value`, `target_value`, `measure_after_runs`, `remeasured_at`, `remeasured_value`, `verdict` (`atlas_db.py:165-172,613-620`). `facets` and `findings` are deliberately left out of `TELEMETRY_TABLES` (`atlas_doctor.py:40-53`) so they are never row-capped like per-event telemetry. Verified: migrating a copy of the live 119MB `~/.atlas/atlas.db` left all 12 pre-existing tables' row counts identical and `improvements` kept its 38 rows.
- New Stop hook `plugins/atlas/hooks/chronicle_facet.py` (191 lines) writes one deterministic `facets` row per session from data `ingest_session.py` already stored, and mirrors this session's `signals` into `friction_events` via `FRICTION_CATEGORY_BY_SIGNAL` (`chronicle_facet.py:24-29`). Writes NULL, not a fabricated 0, for counts on a session that was never ingested. Wired into the Stop chain in `plugins/atlas/hooks/hooks.json` (line 85), after `ingest_session.py`, before `memory_capture.py`.
- New skill `plugins/atlas/skills/atlas-doctor/SKILL.md`: an interactive self-improvement loop, promoted out of `atlas-setup` into its own skill. Five phases: enrich pending facets, mine findings, ask the user per finding (apply/skip/modify), apply accepted changes as real edits, record a baseline and re-measure later.
- `plugins/atlas/scripts/atlas_doctor.py`: added a `MINERS` registry of 8 miners (`atlas_doctor.py:925-933`: `memory_capture_silent_drop`, `doctor_hook_stale_verdicts`, `gate_block_silences_capture`, `facet_uningested_hardcoded_zero`, `inline_dispatch_ratio_high`, `verifier_coverage_low`, `tool_error_rate_high`, `recurring_friction`); a new CLI (`--mine`, `--list-findings`, `--set-status`, `--baseline`, `--remeasure`, `--pending-facets`, `--json`); and `record_hook_verdict()` (`atlas_doctor.py:460`) wired into the `--hook` path (`atlas_doctor.py:1233`), which fixes cause 2 below. Verified end to end: `mine` -> `set-status` -> `baseline` -> `remeasure` produced a real `improved` verdict; re-running `--mine` did not duplicate findings (fingerprint-keyed upsert).
- `completion_gate.py` conditions (f) docs-drift and (g) verifier-coverage rescoped from the whole git working tree to only the files this run wrote, via the `atlas_db` run signal (`completion_gate.py:346-370`, helpers `_run_written_paths`/`_docs_drift`/`_unpaired_implementer_dispatches` at `completion_gate.py:450-488`). A dirty tree inherited from a previous session no longer blocks a run that touched nothing; (f) now WARNs instead of blocking when a run wrote zero non-docs files (`completion_gate.py:376-393`).

### Root cause 1: `stop_hook_active` was silencing atlas's own telemetry, not just its retry loops

`atlas_hook_guard.should_run()` gained a `kind` parameter, `"capture"` or `"emit"` (default `"emit"`), documented at `atlas_hook_guard.py:140-159`. The `stop_hook_active` short-circuit (`atlas_hook_guard.py:162`) now suppresses only `kind="emit"` hooks (nudge/auto_skill/completion_gate re-emitting a message or block decision, which is what the guard was built to stop). `ingest_session.py:29`, `memory_capture.py:329`, and `chronicle_facet.py:155` all now pass `kind="capture"`. Root cause: whenever `completion_gate` blocked, Claude Code re-fired Stop with `stop_hook_active=true`, and the old unconditional guard silenced every atlas Stop hook on that retry -- so the gate's false-positive blocks (the whole-tree drift check fixed above) had been switching off atlas's own capture hooks since late July. See `.atlas/findings/2026-08-05-stop-hook-active-silenced-capture-hooks.md`.

### Root cause 2: `MEMORY.md`'s 4000-byte cap silently discarded every lesson since 2026-07-16

`plugins/atlas/scripts/atlas_memory.py`: `WORKING_CAP_CHARS` raised from `4_000` to `20_000` (`atlas_memory.py:53`), with rotation to a dated `archive/<NAME>-<YYYY-MM>.md` file (`atlas_memory.py:76-79`) instead of outright rejection when the cap is still hit. Root cause: the user's real `MEMORY.md` sat at 4058 bytes against the old 4000-byte cap, so `atlas_memory.add()` returned `success=False` with no error surfaced, and `memory_capture.py` silently swallowed it. Verified: a forced rotation of 50 entries produced 41 live + 10 archived + 1 new with zero entries lost; the user's actual 4058-byte file gains a new entry cleanly with the original content untouched. Companion fix: `plugins/atlas/hooks/memory_capture.py` added `_record_drop()` (`memory_capture.py:280-296`) and else-branches at both `atlas_memory.add()` call sites (`memory_capture.py:387,397`) so an unstorable lesson is now recorded to `friction_events` (category `memory_drop`) and surfaced on stderr instead of vanishing. Verified: the `mine_memory_capture_silent_drop` miner reported this defect before the fix and reports no finding after. See `.atlas/findings/2026-08-05-memory-cap-silently-dropped-lessons.md`.

### Decision: anonymized feedback exporter built, then removed

An exporter meant to share anonymized session facets/findings was built (`atlas_feedback.py`, `test_atlas_feedback.py`), then deleted this session at the user's direction after an adversarial verifier proved it leaked the user's vendor stack (MCP connector UUIDs, vendor tool names, internal skill codenames) into what was meant to be a shareable export. See `docs/decisions/no-anonymized-feedback-exporter-without-designed-in-redaction.md`. The underlying facets/findings data keeps accumulating, so the exporter can be rebuilt later with anonymization designed in rather than retrofitted.

Evidence: `python3 -m pytest scripts hooks -q` from `plugins/atlas` -> 1045 passed, 1 pre-existing failure (`test_connectors_wiring::test_every_mcp_server_has_a_bundle`, confirmed unrelated by reproducing it on a clean stashed tree).

Known gaps, not shipped this run -- see ROADMAP:
- Gate-block persistence (which condition fired, to `atlas.db`) is not implemented; `facets.gate_block_count` stays NULL.
- Phase 1 facet enrichment has no deterministic CLI flag; it is an LLM judgment driven by the `atlas-doctor` skill reading `--pending-facets`.
- No unit test yet asserts a memory drop is recorded to `friction_events`.

### SECURITY: secret-pattern re-exclusions sat above the allowlist, so every `!docs/**`/`!.atlas/**` rule re-admitted them -- pre-existing, not introduced this session

`.gitignore`'s Section 3 secret patterns (`*.key`, `*.pem`, `id_rsa`, `credentials.json`, etc., `.gitignore:66-91` before the fix) sat above Section 4's allowlist (`!docs/`, `!.atlas/`, and their per-subdir `!docs/<subdir>/**` / `!.atlas/<subdir>/**` entries). Because later `.gitignore` rules win, every one of those allowlist entries silently re-admitted the secret patterns underneath it. This was **pre-existing** and dated back to whenever the per-subdir allowlist entries were added (see the 2026-07-17 canonical-structure-scaffolding and 2026-07-31 `.mcpb` entries above); it was not caused by this session's `docs/decisions/` addition, which merely inherited the same flaw. It affected every allowlisted secret-adjacent folder identically, confirmed for `docs/audits/` and `docs/specs/` as well as `docs/decisions/`, not just the folder this session happened to be writing to.

Verified with `git check-ignore` **before** the fix -- all trackable (i.e. the bug was live):
`docs/decisions/secret.key`, `docs/decisions/foo.pem`, `docs/decisions/id_rsa`, `docs/decisions/credentials.json`, `docs/audits/secret.key`, `docs/specs/id_rsa`. Only `.env` variants were safe, because they alone had a dedicated post-allowlist re-exclusion block (`**/.env` family).

Fix (`.gitignore:341-371`): added a "Global secret re-exclusion (MUST stay after the allowlist)" block immediately before the `plugins/atlas/.env` re-exclusion, mirroring the existing `**/.env` pattern for the rest of the secret set (`**/*.key`, `**/*.pem`, `**/*.p12`, `**/*.pfx`, `**/*.crt`, `**/*.cer`, `**/*.der`, `**/*.asc`, `**/*.gpg`, `**/id_rsa`, `**/id_ed25519`, `**/*_rsa`, `**/*_ed25519`, `**/credentials.json`, `**/secrets.json`, `**/secrets.yaml`, `**/service-account*.json`, `**/firebase-adminsdk*.json`, `**/.netrc`, `**/.npmrc`, `**/.pypirc`, `**/*.tfstate`, `**/*.tfstate.*`).

Verified after the fix: all 8 probe paths (`docs/decisions/{secret.key,foo.pem,id_rsa,credentials.json}`, `docs/audits/secret.key`, `docs/specs/id_rsa`, `plugins/atlas/private.pem`, `.atlas/findings/id_rsa`) -> IGNORED. Real docs still trackable (`docs/CHANGELOG.md`, the new ADR, `.atlas/findings/INDEX.md`). `git ls-files | wc -l` -> 1650, with no already-tracked file matching the new patterns.

Not comprehensively verified: an atlas verifier is separately auditing pattern coverage for secret shapes this list may still miss (e.g. `*.jks`, `*.keystore`, `*.p8`, `id_ecdsa`, `.git-credentials`, `secrets.yml` vs `secrets.yaml`). This entry covers only what was checked above; it does not claim all secret shapes are now blocked. See `.atlas/findings/2026-08-05-gitignore-secret-patterns-above-allowlist.md`.

---

## 2026-07-31 -- All 10 atlas MCP connectors were dead on arrival; replaced .mcpb launchers with vendored ESM bundles

`.gitignore` had `*.mcpb`, so the 10 vendored MCP connector bundles were never committed. An installed plugin's `mcp/<name>/` folder held only `extract.sh` and `launch.sh`; `launch.sh` called `extract.sh <name>`, which had no `<name>.mcpb` to find, so no server ever started and zero `mcp__plugin_atlas_*` tools existed in any session. Separately, `.mcpb` is a Claude Desktop installation format that Claude Code plugins cannot execute natively (`code.claude.com/docs/en/plugins-reference.md`), so the extract-and-exec wrapper was never going to work as a plugin mechanism.

- Replaced the `.mcpb` + `launch.sh` + `extract.sh` mechanism with one self-contained ESM bundle per server: `plugins/atlas/mcp/<key>/server.mjs`, built with tsup `noExternal:[/.*/]`, no `dist/`, no `node_modules/`. Removed the 4 domain subfolders (`hr`, `it-operations`, `microsoft-365`, `security`), the 8 shell scripts, and the 10 `.mcpb` bundles; layout is now one folder per connector key (auvik, blumira, cipp, connectwise, knowbe4, ninjaone, paylocity, spanning, threatlocker, vanta). `plugins/atlas/mcp/` went from 31 MB to 4.3 MB.
- `plugins/atlas/.mcp.json`: all 10 entries rewired from `bash .../launch.sh` to `command: "node"`, `args: ["--import", "${CLAUDE_PLUGIN_ROOT}/mcp/_env/load.mjs", "${CLAUDE_PLUGIN_ROOT}/mcp/<key>/server.mjs"]` (e.g. `plugins/atlas/.mcp.json:99-105` for ninjaone).
- Added `plugins/atlas/mcp/_env/load.mjs`, a dependency-free ESM preloader: loads `ATLAS_ENV_FILE` (default `${CLAUDE_PLUGIN_ROOT}/.env`) with override semantics, then promotes `CFG_<NAME>` to `<NAME>` only when `<NAME>` is unset, non-empty, and not an unexpanded `${...}` literal (`load.mjs:5-34`). Never writes to stdout, since stdout is reserved for JSON-RPC. `.env` now takes precedence over the plugin's `userConfig` Keychain values (which remain as fallback), because node's `--env-file` does not override variables already present in the environment, so `userConfig` would otherwise always win. Added `plugins/atlas/.env.example` covering all 40 credential variables, commented, no values.
- `.gitignore:307-314`: added `!plugins/atlas/mcp/` + `!plugins/atlas/mcp/**` (re-included after the generic `dist/`/`node_modules/` excludes) so the bundles actually ship; `plugins/atlas/.env` explicitly re-excluded at `.gitignore:339-340`, `.env.example` stays tracked. `*.mcpb` rule retained.
- Marketplace metadata: removed the stray root `marketplace.json`, which duplicated all 3 plugins and produced 6 cards for 3 plugins in the plugin browser. `plugins/programmer/.claude-plugin/plugin.json:5` author corrected `"Jerry"` -> `"w159"`. Corrected stale counts in `.claude-plugin/marketplace.json:4,13`: "22 plainly named skills" -> 20, "16 task skills" -> 14.

Known limitation, recorded honestly: Claude Code has no per-MCP-server enable/disable, only plugin-level `defaultEnabled` (`plugins-reference.md:509-518`). All 10 servers load together; those without credentials sit in a reduced diagnostic mode.

Evidence (independently verified by a fresh-context verifier): all 10 servers complete an MCP initialize handshake and return `tools/list` (auvik-mcp 0.4.2, 39 tools; blumira-mcp 1.1.5, 2 credential-gated; cipp-mcp 0.2.2, 43; connectwise-manage-mcp 1.5.2, 2 without credentials / 52 with; kaseya-spanning-backup-mcp 1.1.3, 14; mcp-server-knowbe4 1.1.2, 30; ninjaone-mcp 1.6.2, 26; paylocity-mcp 0.1.4, 16; threatlocker-mcp 1.3.0, 18; vanta-mcp 0.2.3, 28), all exit cleanly. `ninjaone/server.mjs` copied alone into an empty temp dir ran and returned its full 26-tool list with no `node_modules` present. All 10 bundles confirmed git-addable; `plugins/atlas/.env` confirmed ignored. 40 `userConfig` keys reconcile exactly across `plugin.json`, `.mcp.json`, and `.env.example` with none renamed, dropped, or orphaned. Credential precedence verified in all four cases (`.env` beats `CFG_`, `CFG_` used when `.env` omits, unexpanded `${user_config.x}` not promoted, empty `CFG_` not promoted). Preloader stdout-safety verified against malformed input, a missing file, and a directory passed instead of a file: zero stdout bytes in every case, never throws.

Not yet verified: this has not been proven working from an installed plugin cache, since that requires this commit to be pushed first.

---

## 2026-07-29 -- Marketplace renamed atlas -> tech-tools (repo rename follow-up)

The GitHub repo was renamed from `w159/atlas` to `w159/tech-tools` (confirmed via `gh api repos/w159/atlas -q .full_name` returning `w159/tech-tools`, the old URL now a live redirect). This is a naming-inconsistency fix, not the "marketplace source mismatch" the 2026-07-28 entry and ROADMAP had guessed at: `atlas_doctor.py` derives its expected repo straight from the `atlas` plugin's own `repository` field in `plugin.json`, and that field still read the pre-rename URL.

- Marketplace catalog name changed `atlas` -> `tech-tools` in `.claude-plugin/marketplace.json:3`. Plugin references now read `atlas@tech-tools`, `programmer@tech-tools`, `armada@tech-tools`. The two Kimi-schema catalogs (`marketplace.json`, `.kimi-plugin/marketplace.json`) have no top-level marketplace name field to change (schema `"version": "2"`, `id`/`displayName`/`source` per plugin); their per-plugin `source` URLs were repointed from `w159/atlas` to `w159/tech-tools`.
- Plugin identities are unchanged: `atlas`, `programmer`, and `armada` still each carry `"name": "<plugin>"` in their own `plugin.json` / Kimi manifest. Only the `repository` and `homepage` URLs in all six plugin manifests (`.claude-plugin/plugin.json` and `.kimi-plugin/plugin.json` for each of the three plugins), the two armada `department-config.json` files (security-compliance, microsoft-365), and doc links in `README.md` / `plugins/README.md` were repointed to `github.com/w159/tech-tools`.
- `plugins/atlas/scripts/atlas_doctor.py`: added `LEGACY_REPO_ALIAS = "w159/atlas"`; the `marketplace-source` check now accepts either the current `expected_repo` (derived from the plugin's own `repository` field, now `w159/tech-tools`) or the legacy pre-rename URL, since GitHub's redirect means an unmigrated install is not actually broken. Still a warning-only check in `--hook` mode, never a hard failure. New test: `test_legacy_pre_rename_repo_url_accepted_as_marketplace_source` in `test_atlas_doctor.py`.
- Corrects `docs/ROADMAP.md`: the open item describing this as an `atlas_doctor` "marketplace-source repair" / mismatch has been resolved and removed from Backlog; it was this same naming inconsistency, not a fork or a real source-of-truth problem.

Evidence: `python3 -m pytest plugins/atlas/scripts/test_atlas_doctor.py -q` -> 36 passed. Every `*.json` file in the repo still parses (`python3 -c "import json,glob; [json.load(open(f)) for f in glob.glob('**/*.json', recursive=True) if '.git' not in f and 'node_modules' not in f]"`).

---

## 2026-07-28 -- atlas 5.2.0: shared Stop-hook guard module with a session circuit breaker

The point fix earlier this date (`ab67df4`) patched `memory_capture.py` directly. The user pushed back that this was insufficient: the invariant "a Stop hook must not re-emit identical feedback forever" was still hand-implemented inconsistently across five hooks, and any new hook would inherit nothing. This release is the structural answer: one shared module plus a session-wide circuit breaker that can see the Stop chain thrashing as a whole, which no per-hook throttle can do.

- New module `plugins/atlas/scripts/atlas_hook_guard.py` (about 218 lines). API: `read_payload()`, `should_run(payload, hook_name, window_seconds=None)`, `emit(payload, hook_name, message)`. Per-session JSON state at `~/.atlas/hookstate/<session_id>.json`, overridable via `ATLAS_HOOKSTATE_DIR` for tests. Tracks `last_run` per hook, `stop_events` for the breaker, and emitted message hashes (sha256, first 16 hex chars).
- Circuit breaker: `STOP_BURST_LIMIT = 5`, `STOP_BURST_WINDOW = 120` seconds. More than 5 Stop events inside 120 seconds trips it for the rest of the session, silencing every atlas Stop hook. Writes one line to stderr, never stdout (stdout output would itself become hook feedback and could re-enter the loop it is meant to stop).
- All five Stop hooks rewired to the guard, each keeping its previous throttle window now expressed through it: `nudge.py` 900s, `auto_skill.py` 600s, `memory_capture.py` 900s; `ingest_session.py` and `completion_gate.py` carry no throttle of their own (breaker only).
- Design decision: `completion_gate.py` uses `should_run()` only, not `emit()`. Its definition-of-done block message is meant to repeat identically every Stop until the conditions are actually met; content-hash dedupe would silently defeat the gate. Only the breaker can silence it. Verified: three consecutive subprocess calls returned the identical block; a 7-call burst silenced it at call 6 via the breaker.
- `memory_capture.py` keeps its separate fact-level seen-marker (`~/.atlas/.memory_capture_seen`) unchanged. That marker is about facts; the guard's dedupe is about messages. Two different mechanisms, both retained deliberately.
- Version bumped 5.1.1 -> 5.2.0 in `plugins/atlas/.claude-plugin/plugin.json:3` and `plugins/atlas/.kimi-plugin/plugin.json:3` (minor bump: new capability plus a bug fix, no breaking change). No marketplace manifest carries a per-plugin atlas version (`.claude-plugin/marketplace.json` entries hold only name, source, description, category, keywords; the Kimi registries hold only id, displayName, source), so those two plugin manifests are the entire version surface. The registry's own `3.1.0` in `.claude-plugin/marketplace.json` is unrelated and was correctly left alone.

Evidence: 23 passed in `test_atlas_hook_guard.py`; 129 passed across the five wired hook suites; 562 passed in `plugins/atlas/scripts`; 427 passed in `plugins/atlas/hooks`; ruff clean on all touched files. Incident replay end to end against the real `memory_capture.py` hook, same session, 4 calls about 1 second apart: call 1 emitted `additionalContext`, calls 2, 3, and 4 emitted nothing, exit 0 throughout. Breaker probe on a 13-second cadence: allowed, allowed, allowed, allowed, allowed, then blocked at Stop 6 (t=65s); after tripping, `should_run` returned False for all five hook names. Breaker probe on a legitimate slow cadence, 5 Stops over 10 minutes: never trips. Breaker is per-session: tripping session A does not silence session B. Fail-open held under ten adversarial probes, including corrupt JSON state, the state path being a directory, a chmod 000 state dir, malformed stdin, a missing `session_id`, and a poisoned schema; no exception escaped any of them.

Known pre-existing operational issue, not introduced by this work: `atlas_doctor.py` reports the plugin's marketplace source pointing at `w159/tech-tools` where it expects `w159/atlas`. See ROADMAP.

---

## 2026-07-28 -- Fixed endless Stop-hook self-improvement loop that burned a usage limit

A Claude Code session entered an endless Stop-hook loop: every turn re-emitted "[atlas] Self-improvement: captured 1 memory fact(s) and 0 project fact(s) from this session..." roughly every 13 seconds until the usage limit was exhausted. Root cause was two-fold: `memory_capture.py` had no loop guard and its per-cwd fact string defeated its own dedupe, and `session_ingest.py`'s signal detector could promote the hooks' own announcement text into a durable `user_correction` signal, which then kept `_should_capture()` returning true forever.

- `plugins/atlas/hooks/memory_capture.py`: added the `stop_hook_active` early-exit guard (`memory_capture.py:316-317`), mirroring the existing pattern at `plugins/atlas/hooks/completion_gate.py:319-320`. The same guard was added to `plugins/atlas/hooks/ingest_session.py:25`, `plugins/atlas/hooks/auto_skill.py:69`, and `plugins/atlas/hooks/nudge.py:90` -- previously only `completion_gate.py` checked this payload flag.
- `memory_capture.py`: replaced the per-cwd formatted-string dedupe with a content-hash seen-marker. `_hash_key()` (`memory_capture.py:60`) hashes the raw signal snippet, not the per-cwd formatted fact string, so a varying subagent working-directory label can no longer defeat the dedupe. The seen-hash set is persisted at `~/.atlas/.memory_capture_seen` and loaded before any output is built (`memory_capture.py:357`), so a fully-deduped batch now exits silently.
- `memory_capture.py`: added a 900-second throttle (`CAPTURE_WINDOW_SECONDS`, `memory_capture.py:25,44`) with a marker file at `~/.atlas/.atlas_memory_capture`, mirroring `nudge.py`'s existing throttle pattern. The `ATLAS_MEMORY_CAPTURE=off` kill switch is unchanged.
- `plugins/atlas/scripts/session_ingest.py`: `detect_signals()` previously ran its CORRECTION/ADMISSION regexes against any user-role transcript text with no filter, so the hooks' own output could be promoted into a durable `user_correction` signal (the CORRECTION regex matches "you never...", and the hooks emit "You NEVER edit the target codebase yourself"). Added `MACHINE_MARKERS` and `_is_machine_authored()`; `detect_signals()` now returns no signal for machine-authored text. Known accepted cost: this is a wholesale suppression -- a genuine human correction that shares a message with pasted hook output is a false negative.
- Test coverage: `python3 -m pytest plugins/atlas/hooks/test_memory_capture.py plugins/atlas/hooks/test_ingest_session.py plugins/atlas/hooks/test_auto_skill.py plugins/atlas/hooks/test_nudge.py -q` -> 84 passed (confirmed by direct run: memory_capture 30, ingest_session 15, auto_skill 10, nudge 29). New `MemoryCaptureLoopGuardTest` (`test_memory_capture.py:611`) fails against pre-fix code. Live subprocess proof: first hook invocation emits `hookSpecificOutput.additionalContext`, an identical second invocation emits nothing, exit 0. `session_ingest` fix: 94 passed; 3 of 4 new tests fail against pre-fix code; the real incident announcement string now yields `[]` from `detect_signals()`.

`plugins/atlas/scripts/session_ingest.py`: `_is_machine_authored()`'s substring match on the `[atlas]` marker also swallowed ordinary human prose that happened to contain it (for example "the [atlas] plugin is broken, you never verified the fix"). Narrowed to a per-line, start-anchored check: `any(line.lstrip().startswith("[atlas]") for line in text.splitlines())`. `"[atlas]"` was removed from the substring-anywhere `MACHINE_MARKERS` tuple, which now holds only `"hook feedback:"` and `"Self-improvement: captured"`. `NOISE_PREFIXES` and `_is_real_prompt` were untouched. Diff: 45 insertions, 0 deletions. Evidence: 97 passed in `test_session_ingest.py`, ruff clean, the four pre-existing filter tests still pass unmodified. Verifier probe confirmed real hook output still suppressed in five forms (plain, indented, buried on line 3, "Stop hook feedback:" prefixed, last line with no trailing newline), and confirmed genuine human prose naming the plugin now correctly mints a `user_correction` again; prefixes such as `[atlas-orchestrate]` and `[atlassian]` are correctly not suppressed because the anchor requires the closing bracket.

`plugins/atlas/scripts/session_ingest.py`: the line-start anchor above was still defeated by markdown-blockquoted hook output, since `lstrip()` strips whitespace but not markdown quote markers (a line like `> [atlas] Definition-of-done gate: ... you never ran the tests` was not suppressed). Fixed by adding `_QUOTE_PREFIX = re.compile(r"^[\s>]*")` and a helper `_strip_quote_prefix(line)` (`session_ingest.py:157-165`); `_is_machine_authored()` now applies `_strip_quote_prefix(line).startswith("[atlas]")` instead of `line.lstrip().startswith("[atlas]")` (`session_ingest.py:179-182`). The docstring was corrected so it no longer overclaims what is caught. `MACHINE_MARKERS` behavior, `NOISE_PREFIXES`, `_is_real_prompt`, and the `detect_signals` call site were untouched; `NOISE_PREFIXES` and `_is_real_prompt` confirmed byte-identical to HEAD. Diff: 66 insertions, 0 deletions. Pre-fix reproduction confirmed the bug (`detect_signals` returned `[('user_correction', 1.5, '> [atlas] Definition-of-done gate: ...')]`); post-fix it returns `[]`. Evidence: 101 passed in `test_session_ingest.py`, ruff clean. Adversarial verifier probe: all blockquote forms suppressed (`>`, `>>`, `> >`, leading whitespace then `>`, `>` with no space, hook line buried on line 3 of a blockquoted paste, and the full real incident string); genuine human corrections still fire, including the two closest calls, "> means greater than, and you never explained that" and "> atlas plugin you never ran the tests" (no brackets); a 2000-space, 5000-char line caused no crash or slowdown since the anchored `[\s>]*` does not backtrack. Verifier closing verdict: the blockquote gap is closed without opening a false-positive hole.

Accepted trade-off, by design, pre-dating this fix: suppression in `_is_machine_authored()` is wholesale. Any message containing a machine marker anywhere is suppressed entirely, so a genuine human correction that shares a message with pasted hook output is a false negative. This is deliberate, pinned by `test_correction_wholesale_suppressed_when_sharing_a_message_with_hook_output`, and was judged cheaper than a signal that never expires.

---

## 2026-07-22 -- Kimi marketplace installation fixed: all 3 plugins now installable

Fixed Kimi marketplace installation by adding missing `.kimi-plugin/plugin.json` manifests for armada and programmer plugins, and adding repo root `kimi.plugin.json` and `.kimi-plugin/marketplace.json` with GitHub source URLs.

- Added `plugins/armada/.kimi-plugin/plugin.json` (v1.0.0) - Armada org deployment plugin manifest
- Added `plugins/programmer/.kimi-plugin/plugin.json` (v0.1.0) - Programmer plugin manifest  
- Added root `kimi.plugin.json` (v2) listing all 3 plugins with local paths: `./plugins/atlas`, `./plugins/armada`, `./plugins/programmer`
- Added `.kimi-plugin/marketplace.json` with GitHub URLs for all 3 plugins: `https://github.com/w159/atlas/tree/main/plugins/atlas`, `https://github.com/w159/atlas/tree/main/plugins/armada`, `https://github.com/w159/atlas/tree/main/plugins/programmer`
- Root `marketplace.json` also updated with GitHub URLs (was using local paths)
- All 3 plugins (atlas v5.1.1, armada v1.0.0, programmer v0.1.0) now installable via Kimi marketplace

Evidence: `kimi.plugin.json:1-8`, `.kimi-plugin/marketplace.json:1-8`, `marketplace.json:1-8`, `plugins/armada/.kimi-plugin/plugin.json:1-11`, `plugins/programmer/.kimi-plugin/plugin.json:1-11`

---

## 2026-07-21 -- README updated with accurate inventory and marketplace 3.1.0

Documentation sync: README.md updated to reflect real skill and plugin counts, marketplace version bump, and structural additions.

- Corrected skill count: 22 → 20 (README.md:16, 37, 164). Two skills were consolidated or removed in the v5.1.1 plugin release but README had not been synced.
- Bumped marketplace catalog version: 3.0.0 → 3.1.0 (README.md:19-20, 27, 382).
- Corrected plugin manifest file path reference: `plugins/atlas/.claude-plugin/plugin.json:3` → `:2` (README.md:19).
- Added marketplace catalog path reference: `.claude-plugin/marketplace.json:5` (README.md:20).
- Added "Other plugins in this marketplace" section (README.md:300-321) documenting the three plugins now shipped in the unified catalog:
  - `atlas` (v5.1.1) - core agent and skill framework
  - `armada` (v1.0.0) - organizational deployment (11 departments, 156 skills)
  - `programmer` (v0.1.0) - Pragmatic Programmer auditor with 2 skills and 89-concept glossary
- Updated quickstart instructions to name all three plugins in the marketplace listing (README.md:76-84).
- Added "Prerequisites and configuration" clarification that `programmer` is optional and independent (README.md:424-426).
- Fixed repository layout tree: added `programmer/` to plugin section (README.md:396).
- Fixed malformed closing `</div>` tag (README.md:473).

---

## 2026-07-21 -- Added `programmer` plugin (Pragmatic Programmer auditor) to the marketplace

Moved the standalone `pragmatic-programmer` plugin into the `atlas` marketplace as a new plugin named `programmer`, with skills namespaced `tpp-*`.

- New plugin at `plugins/programmer/`: 2 skills (`tpp-audit`, `tpp-principles`, renamed from `pragmatic-audit`/`pragmatic-principles`), 1 agent (`tpp-auditor`, renamed from `pragmatic-auditor`), 1 UserPromptSubmit hook, and an 89-concept glossary under `skills/tpp-principles/references/concepts/`.
- Renamed internal cross-references throughout `agents/tpp-auditor.md`, `skills/tpp-audit/SKILL.md`, `skills/tpp-audit/references/dimensions.md`, `README.md`, and `LICENSE` to match the new `tpp-*` naming.
- Registered `programmer` in `.claude-plugin/marketplace.json`: version `3.0.0` → `3.1.0`, plugin added with `source: ./plugins/programmer`, `category: developer-tools`.
- Verified by two independent `atlas:verifier` passes: first pass REFUTED on a stale `LICENSE:3` path reference (`skills/pragmatic-principles/references/concepts/` → `skills/tpp-principles/references/concepts/`); fixed and re-verified CONFIRMED on all 9 checks. Full evidence: `.atlas/evidence/2026-07-21-programmer-plugin-move.md`.

---

## 2026-07-21 -- Removed atlas-m365 and atlas-vendor-assessment skills

Deleted two unused auto-trigger skills from the atlas plugin: `plugins/atlas/skills/atlas-m365/` and `plugins/atlas/skills/atlas-vendor-assessment/`, including their SKILL.md and references. Neither had callers; `atlas-m365` overlapped with armada's own M365 coverage, `atlas-vendor-assessment` was a niche security-evaluation skill.

- Atlas plugin skill count: 22 → 20 (16 → 14 task skills). Verified via `plugins/atlas/skills/atlas-setup/scripts/plugin-health.py plugins/atlas` → `skills: actual=20, PASS`.
- Updated: `plugins/atlas/README.md`, `plugins/atlas/.claude-plugin/plugin.json` (description), `plugins/atlas/skills/atlas/SKILL.md`, `plugins/atlas/skills/atlas-setup/SKILL.md`, `plugins/atlas/skills/atlas-setup/references/manual-vs-auto-map.md`, `plugins/atlas/skills/atlas-setup/references/skill-routing.md`, `plugins/atlas/skills/atlas-setup/templates/reference_files/README.md`, root `README.md`.
- Full record: `.atlas/findings/2026-07-21-remove-m365-vendor-assessment.md`.

---

## 2026-07-17 -- Residual Dependabot alerts cleared, mcp_servers/_shared restored, commit adace06

Follow-up to the 711fb10 remediation below. Closes both defects that entry tracked as out
of scope, plus the minimatch ReDoS residual, via a simpler path than originally planned.

- Restored `mcp_servers/_shared/` (deleted by `56d1a9f`, 9 files: `error-envelope.ts`,
  `response-shaper.ts`, `base-url.ts`, `annotate-tool.ts`, `pack-mcpb.js`, `package.json`,
  `tsconfig.json`, `ADOPTION.md`, `__tests__/response-quality.test.ts`). The `@shared/*`
  imports in `mcp_servers/threatlocker-mcp/src/domains/_helpers.ts:15,21,26` (same pattern
  in `blumira-mcp` and `vanta-mcp`) now resolve; `npm run build` verified passing in each of
  the three previously-broken servers. Resolves ROADMAP item "Bug: blumira-mcp,
  threatlocker-mcp, vanta-mcp fail to build."
- Added npm `overrides` across all 17 `mcp_servers/*` and `mcp_node/*` projects:
  - `esbuild ^0.28.1` - clears the dev-only esbuild low left over from 711fb10, repo-wide
    (e.g. `mcp_servers/blumira-mcp/package.json`, `mcp_node/node-blumira/package.json`).
  - `minimatch ^3.1.2` (resolves to 3.1.5) - clears the ReDoS high in
    `connectwise-manage-mcp`, `knowbe4-mcp`, `ninjaone-mcp`, and `cipp-mcp` without the
    eslint-9 / `@typescript-eslint` 8 migration the 711fb10 entry and ROADMAP originally
    called for (`mcp_servers/connectwise-manage-mcp/package.json`,
    `mcp_servers/cipp-mcp/package.json`). Resolves ROADMAP item "Tech debt: eslint 9 /
    @typescript-eslint 8 migration to clear minimatch ReDoS residual" by pinning the
    transitive instead of the major-version migration.
  - `tmp ^0.2.4` - clears the `cipp-mcp` / `blumira-mcp` `tmp` advisory pulled in via
    `@anthropic-ai/mcpb` (`mcp_servers/cipp-mcp/package.json`,
    `mcp_servers/blumira-mcp/package.json`).
- Result: every one of the 17 projects now reports `npm audit` = 0 vulnerabilities. No
  source edits beyond the `_shared` restore; `node_modules` symlink convention preserved.
- Not fixed here, remains open in ROADMAP: the vitest 4 / `node_modules.nosync.noindex`
  symlink test-glob issue (unrelated to dependency pins or the `_shared` restore).

---

## 2026-07-17 -- Dependency remediation: 17 Node MCP projects (Dependabot), commit 711fb10

Remediated GitHub Dependabot alerts across 10 `mcp_servers/*` and 7 `mcp_node/*`
Node projects. Baseline before this commit: 344 open alerts (16 critical, 82 high,
199 medium, 47 low). Two changes only, `package.json` + `package-lock.json` per
project; no source files touched (`git show --stat 711fb10`, 32 files changed,
27872 insertions(+), 86960 deletions(-)):

- Removed unused `semantic-release` + `@semantic-release/*` dev tooling from every
  project that carried it. No `.github/workflows` in this repo invokes it; its
  bundled npm dragged in vulnerable `sigstore`, `tar`, `handlebars`, and
  `minimatch` transitively.
- Bumped `vitest` from 1.x/2.x to `4.1.10` in projects with real tests (clears the
  critical vitest advisory plus the vulnerable `vite`/`esbuild` chain it pulled
  in); dropped `vitest` entirely from projects with no tests.
- Runtime dependencies re-resolved in-range via clean lockfile regeneration.

Result: per-project `npm audit` after the change drops to 1 low (residual
dev-only `esbuild` advisory `GHSA-g7r4-m6w7-qqqr`) for most projects. Verified
residual exceptions, confirmed by `npm audit` on 2026-07-17:
- `connectwise-manage-mcp`, `knowbe4-mcp`, `ninjaone-mcp`: 6 high each, a
  `minimatch` ReDoS chain via `@typescript-eslint/eslint-plugin` `^6`
  (`@typescript-eslint/utils` 6.16.0-7.5.0) - needs an eslint 9 /
  `@typescript-eslint` 8 major migration to clear (tracked in ROADMAP).
- `cipp-mcp`: 11 vulnerabilities (4 low, 7 high) via `@inquirer/prompts` <=6.0.1
  pulled in by `@anthropic-ai/mcpb`.
- `blumira-mcp`: 6 vulnerabilities (5 low, 1 high), same `@anthropic-ai/mcpb`
  chain.

Two pre-existing defects were found during verification and are explicitly out
of scope for this remediation (not fixed here, tracked in ROADMAP):
1. `mcp_servers/_shared/` was deleted in commit `56d1a9f` and never restored.
   `blumira-mcp`, `threatlocker-mcp`, and `vanta-mcp` still import `@shared/*`
   (e.g. `mcp_servers/threatlocker-mcp/src/domains/_helpers.ts:15,21,26`) with no
   local fallback, so `npm run build` fails for all three (reproduced:
   `cd mcp_servers/threatlocker-mcp && npm run build` -> esbuild "Could not
   resolve ... mcp_servers/_shared/response-shaper.js" and 2 more, 3 errors).
2. `vitest` 4's default file glob follows the `node_modules ->
   node_modules.nosync.noindex` symlink convention used in this repo and picks
   up test files belonging to vendored packages inside it. Reproduced:
   `cd mcp_servers/threatlocker-mcp && npm test -- --run` -> 15 of 184 test files
   fail, all under `node_modules.nosync.noindex/zod/...` and
   `node_modules.nosync.noindex/node-threatlocker/...`
   (`mcp_servers/threatlocker-mcp/vitest.config.ts` has no `exclude` override).

---

## 2026-07-17 -- Full audit remediation and marketplace truth pass (v5.1.1)

Follow-up to the entry below: the remaining defects in
`2026-07-17_atlas-audit.md` were reproduced, fixed, and verified
(972 passed, 0 failed). Root `SKILL.md` moved to `skills/atlas/`
(the root file never loaded; /atlas now works), skill factory output
redirected to `~/.claude/skills/`, trigger flags reconciled
(22 skills: 2 manual, 20 auto), CLI exit codes hardened, prompt-optimizer
timeout wired, and every stale count/version/path in README.md,
plugins/README.md, plugin manifests, and atlas-setup references corrected.
Audit-review verdicts recorded in `2026-07-17-atlas-audit-review.md`.
Detail: `plugins/atlas/CHANGELOG.md` 5.1.1.

---

## 2026-07-17 -- Security/correctness remediation from atlas-audit CODE 2026-07-17

Findings from `docs/audits/2026-07-17_atlas-audit/report.md` (baseline: 967 tests passing).
Verified: `python3 -m pytest plugins/atlas/ -q` -> 973 passed, 8 subtests passed.

**Hook contract fix (H1-H4):** `additionalContext` was emitted as a bare top-level JSON key,
which Claude Code drops silently; report H1 traced this to
`test_session_boot.py` asserting on `data["additionalContext"]` at top level instead of the
real contract shape (report.md:40). Now nested under `hookSpecificOutput` with the firing
`hookEventName`, restoring the SessionStart injection path:
- `plugins/atlas/hooks/session_boot.py:419-421` (`hookEventName: "SessionStart"`)
- `plugins/atlas/hooks/auto_skill.py:86`
- `plugins/atlas/hooks/memory_capture.py:291`
- `plugins/atlas/hooks/nudge.py:137`
- `plugins/atlas/hooks/test_session_boot.py` (19 assertions across the file rewritten to read
  `data["hookSpecificOutput"]["additionalContext"]` / `["hookEventName"]`, e.g. line 92, 115)

**atlas_memory.py data-loss and injection fixes (H5-H6):**
- `_read_file` (`plugins/atlas/scripts/atlas_memory.py:99`) no longer swallows a read error
  and then overwrites the file on the next write.
- `add()` (`atlas_memory.py:189`) now runs entries through `_sanitize_entry`
  (`atlas_memory.py:121`, called at `atlas_memory.py:191` and in `apply_batch` at
  `atlas_memory.py:325,330`) to collapse newlines and strip control chars, closing a
  stored-prompt-injection path into `~/.atlas/memory/MEMORY.md` that SessionStart re-injects.
- Regression tests added in `plugins/atlas/scripts/test_atlas_memory.py` (67 insertions).

**Other CODE-audit fixes, each with a regression test in the suite above:**
- `atlas_context_optimizer.py` `disable_skill` (`plugins/atlas/scripts/atlas_context_optimizer.py:260`):
  fixed frontmatter corruption where the closing `---` was glued onto the last field,
  producing invalid YAML.
- `skill_factory.py` `_build_skill_md` (`plugins/atlas/scripts/skill_factory.py:76`): the
  `description` field is now escaped via `json.dumps` (comment at line 72) so an embedded
  quote cannot break the generated `SKILL.md` frontmatter.
- `atlas_curator.py` `_skill_activity_time` (`plugins/atlas/scripts/atlas_curator.py:103`):
  now skips the curator's own `.stale`/`.pinned` marker files
  (`CURATOR_MARKER_FILES` at `atlas_curator.py:39`), fixing an infinite
  mark-stale/reactivate oscillation that had prevented the 90-day archive path from ever
  firing.
- `prompt_optimizer.py`: env ints/floats now parsed defensively via `_env_num`
  (`plugins/atlas/hooks/prompt_optimizer.py:80-84`) so a non-numeric env value falls back to
  the default instead of crashing the never-block hook; the CSI regex
  (`prompt_optimizer.py:68`) was broadened from `[0-9]*` to `[0-9;]*` so multi-param ANSI
  color codes (e.g. `38;5;108m`) are matched and stripped instead of leaking into cleaned
  text, with a matching `try`/`except` guard at `prompt_optimizer.py:103-106`.

**Build break fix:** commit `56d1a9f` deleted the top-level `mcp_servers/_shared/`
(`error-envelope.ts`, `response-shaper.ts`, `base-url.ts`, etc.), leaving `auvik-mcp`'s
imports at `mcp_servers/auvik-mcp/src/tools/shared.ts:12,17` and
`mcp_servers/auvik-mcp/src/tools/status.ts:5` dangling. Restored a per-server
`mcp_servers/auvik-mcp/src/_shared/` (`base-url.ts`, `response-shaper.ts`,
`error-envelope.ts`) and repointed the imports from `../../../_shared/...` to
`../_shared/...`, matching the per-server pattern already in use by
`connectwise-manage-mcp/src/_shared/` and `cipp-mcp/src/_shared/`.

## 2026-07-17 -- atlas canonical project structure: full scaffold/repair + enforcement across all surfaces

`atlas-setup` previously only seeded a handful of `docs/` and `.atlas/` subfolders and left
new/refreshed root files, `docs/api`, and several `.atlas/` subfolders (`decisions/`,
`understand-anything/`, `graphify/`, orientation `.atlas/CLAUDE.md`/`.atlas/AGENTS.md`) out of
scope, so repos scaffolded by an older run silently missed structure the rest of the fleet
(docs-curator, docs-auditor, session_boot advisory, atlas-gitignore) already assumed existed.
This change makes the canonical structure one definition, scaffolded/repaired idempotently, and
enforced consistently everywhere it is read.

- Canonical structure definition expanded and mirrored byte-identical in both docs-ssot
  references: root README/AGENTS/CLAUDE.md; project-adaptive `docs/` tree (base subfolders
  plus `docs/api` only when an API signal is detected); full `.atlas/` tree including dated
  `.atlas/findings/`, `.atlas/audits/`, `.atlas/decisions/`, `.atlas/archive/`,
  `.atlas/understand-anything/`, `.atlas/graphify/`, and orientation `.atlas/CLAUDE.md` +
  `.atlas/AGENTS.md`; the zero-trust `.gitignore` contract; learning-loop and
  tooling-activation sections.
  (`plugins/atlas/skills/atlas-loop/references/docs-ssot.md` (275 lines),
  `plugins/atlas/skills/atlas-orchestrate/references/docs-ssot.md` (275 lines, byte-identical
  mirror))
- `scaffold_docs.py` scaffolds and repairs the full tree idempotently: `DURABLE_ENTRIES`
  (`plugins/atlas/skills/atlas-setup/scripts/scaffold_docs.py:45`), `ATLAS_ENTRIES`
  (`scaffold_docs.py:90`), project-adaptive API detection via `detect_api()`
  (`scaffold_docs.py:331`, signals at `scaffold_docs.py:154-167`), and `.gitignore` seeding via
  `ensure_gitignore()` (`scaffold_docs.py:367`). New `templates/` dir at
  `plugins/atlas/skills/atlas-setup/templates/` (root README/AGENTS/CLAUDE.md, `docs/`,
  `.atlas/decisions/`, `.atlas/findings/`, `.atlas/graphify/`,
  `.atlas/understand-anything/`, `docs/api/`, `endpoints.md`). New
  `plugins/atlas/skills/atlas-setup/scripts/test_scaffold_docs.py` (207 lines, 13 tests, all
  passing); superseded the stale duplicate at `plugins/atlas/scripts/test_scaffold_docs.py`
  (deleted).
- `atlas-setup` `SKILL.md` (264 lines), `references/install.md` (154 lines), and
  `references/recommendation-engine.md` (154 lines) rewritten for full-structure onboarding,
  always-repair routing, structural-completeness recommendation, and tech-stack tooling
  activation (claude-mem, context-mode, ponytail, gate hooks) recorded to `.atlas/decisions/`.
- `docs-curator` agent now owns and enforces the structure: `.gitignore` hygiene
  (`plugins/atlas/agents/docs-curator.md:35`), structure-completeness check that recommends
  `atlas-setup` rather than silently inventing missing paths (`docs-curator.md:36`), archive
  discipline into `.atlas/archive/` (`docs-curator.md:37`), knowledge-graph refresh
  (`docs-curator.md:38`). `docs-auditor` agent (34 lines) is read-only and audits the full
  `.atlas/` structure completeness (`plugins/atlas/agents/docs-auditor.md:22`) and
  `.gitignore` zero-trust drift via `git check-ignore` outcomes (`docs-auditor.md:23`).
- `session_boot.py` SessionStart advisory now checks the full 25-path canonical set, advisory
  and non-blocking (`plugins/atlas/hooks/session_boot.py:185`).
- `atlas-gitignore` zero-trust seed allowlists the full `.atlas/` tree, including the
  un-ignore-parent-then-reignore-contents pattern for `.atlas/.run/` so only
  `.atlas/.run/findings.json` survives
  (`plugins/atlas/skills/atlas-gitignore/templates/gitignore.seed:107-145`); the validator
  checks structural pairing plus live `git check-ignore` outcomes against the docs-ssot path
  set (`plugins/atlas/skills/atlas-gitignore/scripts/validate_gitignore.sh:1-44`);
  `plugins/atlas/skills/atlas-gitignore/SKILL.md` (58 lines) updated to match.
- `atlas-orchestrate` references corrected to the `.atlas/` split layout: archive moves to
  `.atlas/archive/`, not `docs/archive/`
  (`plugins/atlas/skills/atlas-orchestrate/references/scaffolding.md:31-57`,
  `plugins/atlas/skills/atlas-orchestrate/references/session-lifecycle.md:22,68-90`).
- Root `AGENTS.md` Section 0 (`AGENTS.md:5-36`) states atlas/armada are products developed in
  this repo, not tools to run here; `plugins/README.md:3-6` points to it; new
  `docs/architecture/plugin-development-scope.md` (148 lines) records the scope rule in `docs/`.
- Regression fixed same-day: `plugins/atlas/skills/atlas-setup/SKILL.md:73` carried a dead
  `references/docs-ssot.md` link that failed `test_no_dangling_skill_references`; reworded to
  a descriptive pointer, restoring `test_skill_agent_conformance.py` to 13/13.

- This repo's own root `.gitignore` had drifted from the expanded contract above: it
  allowlisted only `.atlas/evidence/` and `.atlas/audits/` (`.gitignore:237-241` before this
  fix), so `.atlas/findings/`, `.atlas/decisions/`, `.atlas/archive/`,
  `.atlas/understand-anything/`, `.atlas/graphify/`, `.atlas/self-improvement/`,
  `.atlas/memory/`, `.atlas/nudge/`, `.atlas/CLAUDE.md`, and `.atlas/AGENTS.md` were all
  silently gitignored - `git check-ignore -q .atlas/findings/INDEX.md` returned rc=0
  (ignored) before the fix. Added the missing `!.atlas/<subfolder>/` + `!.atlas/<subfolder>/**`
  allowlist pairs (`.gitignore:237-259`, docs-curator `.gitignore` hygiene duty at
  `plugins/atlas/agents/docs-curator.md:35`). After the fix, `git check-ignore -q` on
  `.atlas/findings/INDEX.md` returns rc=1 (not ignored, tracked).

Verified: `python3 -m pytest plugins/atlas/skills/atlas-setup/scripts/test_scaffold_docs.py -q`
-> 13 passed; `python3 -m pytest plugins/atlas/hooks/test_session_boot.py -q` -> 33 passed;
`python3 -m pytest plugins/atlas/hooks/test_completion_gate.py -q` -> 53 passed;
`python3 -m pytest plugins/atlas/scripts/test_skill_agent_conformance.py -q` -> 13 passed.
Live proof in a scratch temp dir: `scaffold_docs.py <tmpdir>` produced "OK: full docs/ +
.atlas/ + root canonical structure is in place" (9/9 `docs/` entries, 11/11 `.atlas/` entries,
root files, seeded `.gitignore`); `git check-ignore -q` on the resulting repo confirmed
`docs/CHANGELOG.md` and `.atlas/findings/INDEX.md` are NOT ignored (rc=1),
`.atlas/.run/STATE.md` IS ignored (rc=0), and `.atlas/.run/findings.json` is NOT ignored
(rc=1, i.e. tracked) - the zero-trust contract behaves exactly as documented. The root
`.gitignore` fix above was confirmed the same way against the real repo (not the scratch
dir). Note: `bash plugins/atlas/skills/atlas-gitignore/scripts/validate_gitignore.sh
.gitignore` still FAILs on pre-existing, session-unrelated em dashes in `.gitignore` comment
prose - tracked as a new ROADMAP backlog item, not fixed here (out of scope for this
change). Independent verifier evidence for this change, including the same scratch-dir
proof and an idempotency re-run (second pass: zero `seeded:` lines, all `keep existing:`),
is recorded at `.atlas/evidence/2026-07-17-atlas-canonical-structure/verification.md`. One
pre-existing, unrelated test failure noted there
(`test_skill_factory.py::test_cli_auto`, KeyError on `created` with no DB) is out of scope:
`skill_factory.py` was not touched this session.

## 2026-07-16 -- atlas plugin 5.1.0: connector wiring repaired, path conventions unified

Full details and per-fix evidence: `plugins/atlas/CHANGELOG.md` (5.1.0 entry)
and `.atlas/evidence/2026-07-16-atlas-5.1.0-wiring-repair.md`.

- `plugins/atlas/.mcp.json` moved from `.claude-plugin/` to the plugin root so
  the manifest's `mcpServers: "./.mcp.json"` actually resolves; all 10
  connector servers were silently unregistered before this.
- Agent evidence writes (`ui-runtime-tester`, `db-prober`) redirected from
  `docs/evidence/` to `.atlas/evidence/` to match the completion gate.
- Operating-contract fallback in 14 skills anchored at
  `${CLAUDE_PLUGIN_ROOT}/references/operating-contract.md`.
- Deleted git-tracked legacy run markers `plugins/atlas/docs/.run/*.active`
  (pre-5.0 layout; made the completion gate grade the wrong root).
- Em dash sweep (18 lines), rename residue in atlas-launch/atlas-audit,
  absolute-path and unanchored-path fixes in atlas-wiki/atlas-db-audit,
  plugin CHANGELOG 5.1.0 entry added to match the manifest version.
- Verified: `python3 -m pytest hooks scripts -q` -> 960 passed; independent
  atlas:verifier pass recorded in `.atlas/.run/findings.json`.

## 2026-07-15 -- SSOT correction: atlas-internal content moved from docs/ to .atlas/

The previous `.atlas/docs/` → `docs/` refactor (2026-07-14) moved paths but left
atlas-internal content in `docs/` - the exact dual-SSOT problem it was supposed
to solve. This correction moves all atlas-internal content to `.atlas/` and
restores the correct split: `docs/` is the project wiki (CHANGELOG, ROADMAP,
dynamic subfolders including graphify results); `.atlas/` is atlas's auditable
self-improvement surface (evidence, audits, plans, specs, architecture, lessons,
wiki, nudge, self-improvement, memory, .run state).

- Moved `docs/audits/` → `.atlas/audits/` (2 audit trees, 29 files).
- Moved `docs/evidence/` → `.atlas/evidence/` (6 files, merged with existing 9).
- Moved `docs/lessons/` → `.atlas/lessons/` (1 file).
- Moved `docs/plans/` → `.atlas/plans/` (11 files).
- Moved `docs/specs/` → `.atlas/specs/` (1 file).
- Moved `docs/architecture/` → `.atlas/architecture/` (1 file).
- Moved `docs/superpowers/` → `.atlas/plans/` + `.atlas/specs/` (4 files).
- Deleted `docs/.run/` (stale, untracked; `.atlas/.run/` is the live location).
- Deleted `docs/self-improvement/` (empty).
- `docs/` now holds only: CHANGELOG.md, ROADMAP.md, AGENTS.md, README.md,
  standards/ (18 files). Vendored upstream clones (aider/, claude-code/, cline/,
  etc.) remain in docs/ pending a separate cleanup decision.
- Updated `scaffold_docs.py`: `ATLAS_ENTRIES` expanded from 3 to 11 subdirs
  (evidence, audits, plans, specs, architecture, lessons, wiki, nudge,
  self-improvement, memory, .run). `DURABLE_ENTRIES` remains minimal
  (CHANGELOG.md, ROADMAP.md) - the wiki grows dynamically.
- Rewrote `docs-ssot.md` (atlas-orchestrate + atlas-loop): new contract with
  correct split. docs/ = project wiki (dynamic); .atlas/ = self-improvement
  surface (auditable tracking, skill generation/disabling, subagent management).
- Updated `atlas-launch` SKILL.md + references: `docs/audits/` → `.atlas/audits/`.
- Updated `atlas-orchestrate` SKILL.md: `docs/plans/` → `.atlas/plans/`.
- Fixed 14 stale `.atlas/docs/` references in `.atlas/architecture/skills-mastery.md`
  and `.atlas/plans/skills-mastery-rebuild.md`.
- Added 4 new tests in `test_scaffold_docs.py`:
  `test_legacy_atlas_docs_with_only_run_marker_proceeds` (Bug 1 regression),
  `test_legacy_atlas_docs_empty_dir_proceeds`, `test_scaffold_creates_minimal_docs_and_full_atlas`,
  `test_no_atlas_internal_dirs_in_docs`.

## 2026-07-14 -- fix: flaky `test_orchestration_with_no_capture_nudges_to_capture` (test isolation)

- What changed: `plugins/atlas/hooks/test_nudge.py:115-124` now mocks
  `nudge._check_memory_captured` and `nudge._check_skill_created` to `False`
  around its `_run_main` call, matching the pattern already used in the three
  sibling tests below it in the same file.
- Why: the two `nudge.py` functions (`nudge.py:46-57`, `:60-75`) read real
  global state under `~/.atlas/memory/MEMORY.md` and `~/.atlas/skills/*/SKILL.md`.
  Any process touching either within 60 seconds (e.g. `auto_skill.py`'s
  skill-factory) flipped this test's "nudge to capture" assertions to fail.
  `nudge.py` itself was not modified -- test-only fix.
- Evidence: `.atlas/evidence/nudge-test-isolation-fix.md`. `pytest
  plugins/atlas/hooks/test_nudge.py -v` -> 29 passed; `pytest
  plugins/atlas/hooks/ -q` -> 428 passed, 8 subtests passed. Independent
  `atlas:verifier` reproduced the original failure via `git stash` against a
  faked `~/.atlas/skills/__verify_tmp_skill__/SKILL.md`, then confirmed the
  fix eliminates it. Verdict: verified (`.atlas/.run/findings.json`, batch
  `nudge-test-isolation-fix`).

## 2026-07-14 -- docs consolidation: `.atlas/docs/` retired, `docs/` is the sole project-documentation SSOT

`.atlas/docs/` and `docs/` had drifted into two independent, partially-overlapping copies
of CHANGELOG.md, ROADMAP.md, AGENTS.md, and the durable subfolders (architecture/, plans/,
specs/, features/, wiki/, reference_files/, lessons/) -- exactly the duplication this entry
closes. Per explicit instruction: `.atlas/` never contains a `docs/` subdirectory again;
project documentation, wiki, ROADMAP.md, and CHANGELOG.md live solely under `docs/` and its
subdirectories; `.atlas/` is reserved for atlas's own self-improvement, evidence, findings,
`.run/` state, audits, and coding-agent-relevant details.

- Moved: `.atlas/docs/architecture/skills-mastery.md` -> `docs/architecture/skills-mastery.md`;
  `.atlas/docs/plans/skills-mastery-rebuild.md` -> `docs/plans/skills-mastery-rebuild.md`.
- Relocated (atlas-internal, not project docs): `.atlas/docs/evidence/` -> `.atlas/evidence/`;
  `.atlas/docs/.run/` -> `.atlas/.run/`; `.atlas/docs/audits/` -> `.atlas/audits/`.
- Unique entries from `.atlas/docs/CHANGELOG.md` (2026-07-13, 2026-07-14) and
  `.atlas/docs/ROADMAP.md` (zero-defect-loop Z1-Z9, live item L1) merged below/into
  `docs/ROADMAP.md`; unique orientation sections (Stack, Architecture, Conventions, Commands)
  from `.atlas/docs/AGENTS.md` merged into `docs/AGENTS.md`.
- `.atlas/docs/` deleted entirely (was: AGENTS.md, CHANGELOG.md, ROADMAP.md, and 7
  boilerplate-only `README.md` placeholders under architecture/, audits/, features/, lessons/,
  plans/, reference_files/, specs/, wiki/ -- content-free, not migrated).
- Every `.atlas/docs/*` path reference across `plugins/atlas/skills/**` (SKILL.md files,
  `references/*.md`, `templates/*`) and `plugins/armada/skills/armada/references/org-config-schema.md`
  rewritten: durable/project paths now read `docs/*`; atlas-internal paths now read
  `.atlas/evidence/`, `.atlas/audits/`, `.atlas/.run/`.
- Evidence: `find .atlas -type d -name docs` -> empty (no `.atlas/**/docs/` directory exists);
  `grep -rl '\.atlas/docs' plugins .atlas docs README.md .gitignore` -> no matches outside
  historical CHANGELOG prose (append-only logs are not rewritten).
- Verdict: done -- directory structure and every live skill/reference path updated; independent
  verification pending a fresh `atlas:verifier` pass (see ROADMAP.md).

## 2026-07-14 -- atlas-orchestrate -- README.md self-contradiction fix: version-counter split and duplicate-SSOT claim clarified

- What changed: root README.md:26-32 added a clarifying paragraph after the marketplace/plugin
  version mentions, stating the marketplace wrapper version (`3.0.0`,
  `.claude-plugin/marketplace.json:3`) and the plugin version (`5.0.0`,
  `plugins/atlas/.claude-plugin/plugin.json:3`) are two independent counters bumped together
  in commit `ad7313c`, not a stale reference. This entry's own claim of a `.atlas/docs/` vs
  `docs/` split is superseded by the 2026-07-14 consolidation entry above: the two directories
  are no longer independent SSOTs, `docs/` is now the only one.
- Evidence: `cat .claude-plugin/marketplace.json` -> `"version": "3.0.0"`; `cat
  plugins/atlas/.claude-plugin/plugin.json` -> `"version": "5.0.0"`; `git log --oneline -1
  -S'"version": "3.0.0"' -- .claude-plugin/marketplace.json` -> `ad7313c` (same commit as the
  plugin's 5.0.0 bump, confirming two counters moved together, not drift).
- Verdict: done -- docs-only prose change, no source code touched.

## 2026-07-14 -- atlas:docs-curator -- README.md fleet section rewritten with detailed skills/agents/hooks/architecture tables

- What changed: root README.md:238-380 replaced the old thin skills-table/agent-list/hooks-prose
  under "## The atlas fleet" with four detailed tables sourced from an atlas:explorer inventory
  pass: 21 skills (Skill/Path/Description/When-to-Use), 12 agents
  (Agent/Role/Model/Color/Tool-Restrictions), hooks (Event/Handlers/Purpose/Evidence). Added a
  new "## Architecture & design principles" section: single-source-of-truth list, 5 key design
  laws, testing/quality-gate table, stack/commands table.
- Evidence: `grep -c "&amp;" README.md` -> `0` (no stray HTML-entity artifacts from the source
  inventory); `wc -l README.md` -> 428 lines (was 345 before the edit).
- Verdict: done -- docs-only/prose change, no source code touched.

## 2026-07-13 -- atlas:docs-curator -- zero-defect hardening complete: all batches verified, coverage 17%->98% hooks / 63%->99% scripts

- Final state (fresh gates this session): hooks `Ran 365 tests in 4.012s, OK`; scripts `Ran 502
  tests in 0.659s, OK` (867 total, up from 495). Coverage: hooks TOTAL 3962 63 98%; scripts
  TOTAL 6708 40 99%. `ruff check plugins/atlas/hooks plugins/atlas/scripts` -> `All checks
  passed!`. `npx pyright plugins/atlas/hooks plugins/atlas/scripts` -> `0 errors, 0 warnings,
  0 informations`. Coverage bars MET (lines/functions/branches/statements all >=85).
- Batches verified (findings.json: 14/14 "verified"): 1, 2a, 2b, 2c, lint-zero, 3a, 3b, 4
  (folded into 4a-1/4a-2/4b-1/4b-2), 4a-1 (6 zero-coverage hooks -> 96%), 4a-2 (4 partial hooks
  -> 97-100%), 4b-1 (5 lowest scripts -> 99-100%), 4b-2 (7 mid scripts -> 99-100%),
  pyright-cleanup (pyrightconfig.json extraPaths + 18 test errors cleared), dry-rounds (K=3
  consecutive clean + bars met).
- Batch 3a (frontmatter): 10 SKILL.md files fixed (missing closing `---`) and
  `test_valid_frontmatter` added. Evidence: `.atlas/evidence/batch-3a-verification.md`.
- Batch 3b (pyright types): `plugins/atlas/scripts/test_session_ingest.py:614` int-iterable,
  `plugins/atlas/scripts/verify_install_hooks.py:41-42` ModuleSpec|None,
  `plugins/atlas/scripts/atlas_db.py:656-658` Literal['agent'] resolved; pyrightconfig
  import-resolution added. Evidence: `.atlas/evidence/batch-3b-verification.md`.
- Batch 4a/4b (coverage): 4 false-green test files fixed (test_dispatch_tripwire, test_nudge,
  test_session_boot_db, test_prompt_classifier); tests added for previously untested
  hooks/scripts. Per-batch evidence: `.atlas/evidence/batch-4a-1/4a-2/4b-1/4b-2-verification.md`.
- pyright-cleanup: pyrightconfig.json extraPaths (atlas_db/scaffold_docs/atlas_memory
  import-resolution), 18 test errors cleared. Evidence:
  `.atlas/evidence/pyright-cleanup-verification.md`.
- Law 5 (verifier on every shipping change) enforced throughout: every batch closed by a fresh
  atlas:verifier pass captured in findings.json and the evidence files above.
- LIVE ACTION ITEM (not closed): the installed marketplace plugin (5.0.0) is stale vs this
  working tree. See ROADMAP.md.
- Verdict: done -- see ROADMAP.md for the still-open live action item.

## 2026-07-12 -- README rewrite follow-up: correct the 12-plugin catalog mismatch

The README rewritten in the v5.0.0 entry above still described a 12-plugin Claude Code
catalog that no longer matches the repo. The new README (344 lines) corrects four
load-bearing facts to match the on-disk state, supersedes the v5.0.0 README claim.

- The Claude Code marketplace lists 2 plugins (`atlas`, `armada`), not 12
  (`.claude-plugin/marketplace.json:8-29`).
- The Kimi manifest ships 12 plugins but does not list `armada`: it is `atlas` plus
  11 legacy domain clusters (`.kimi-plugin/marketplace.json:4-63`).
- The `mcp_servers/` directory has 11 entries: `_shared/` plus 10 vendor folders
  (Auvik, Blumira, CIPP, ConnectWise Manage, Kaseya Spanning, KnowBe4, NinjaOne,
  Paylocity, ThreatLocker, Vanta).
- The `plugins/` directory on disk holds 2 plugin folders (`atlas`, `armada`);
  the 11 Kimi-manifest entries reference legacy plugin folders that are not in
  the active Claude Code marketplace.

Caught by an atlas:completeness-critic sweep after the v5.0.0 README rewrite.
The new README is 344 lines and is not US-ASCII: it contains 21 em-dashes
(U+2014) on lines 66, 68, 70, 74, 81, 83, 87, 88, 90, 94, 97, 99, 101, 102,
220, 223, 226, 229, 234, 331, 333 (`README.md`, verified with `rg -n '[--]'`).
This supersedes the "Manifests made honest" line at `docs/CHANGELOG.md:26` of
the v5.0.0 entry. The earlier "343 lines, US-ASCII, 0 banned chars" claim in
this entry and the matching sub-bullet at `plugins/atlas/CHANGELOG.md:44` were
wrong; follow-up still needed to replace the 21 em-dashes per `writing-style.md`
and correct the plugin changelog sub-bullet.

---

## Atlas v5.0.0 -- skill consolidation: mythology retired, 21 plain names, armada split out, runtime-evidence gate (2026-07-12)

Driven by forensics on a 4.7-hour production session export (38 subagent
dispatches, exactly 1 skill auto-invocation, zero self-improvement actions):
the mythological names never routed, the fleet was 3x its working set, and
verifiers CONFIRMED changes the running app contradicted (backend gates ran
against in-memory SQLite while the dev DB sat at migration rev 129).

- Renames: atlas-metis -> atlas-orchestrate, atlas-chronos -> atlas-loop,
  atlas-odysseus -> atlas-ux-test.
- Merges: athena + ariadne + argus -> atlas-audit (code/architecture/self
  modes); olympus + hephaestus + hermes + doctor -> atlas-setup
  (onboard/install/connectors/repair modes). atlas-nestor deleted.
- armada moved to its own plugin (`plugins/armada`, v1.0.0) with the 11
  department agents; new marketplace entry; atlas keeps 12 core agents.
- Verifier doctrine: `verified` now requires runtime parity (live UI pass or
  migration-parity check), not just green suites; atlas-orchestrate's
  definition-of-done gained the same fourth condition, and Law 2 now forces
  worktree isolation or serialization for concurrent writers.
- Manifests, README, and setup references rewritten for the honest 21-skill
  inventory (`plugins/atlas/.claude-plugin/plugin.json:3` version 5.0.0).

## Atlas v4.0.0 -- skills mastery rebuild: 184-skill fleet rebuilt and verified (2026-07-11)

Full atlas skills mastery rebuild. The 184-skill fleet (28 top-level plus
156 armada across 11 departments) was rebuilt to the Claude Code Skills
Mastery Framework standard. 23 agents. 2 manual skills
(atlas-olympus, atlas-doctor, `disable-model-invocation: true`); the other
26 top-level are auto-trigger; all 156 armada are auto-trigger behind
atlas-armada. All 11 armada departments were rebuilt and independently
verified by fresh atlas:verifier passes (CONFIRMED each). S10 content
fixes (em-dash removal, manual-vs-auto-map 184/28, plugin.json 184
count) verified. Version 3.3.0 -> 4.0.0
(`plugins/atlas/.claude-plugin/plugin.json:3` version 4.0.0).

- Mastery framework standard applied to every skill: three-layer
  progressive disclosure (L1 metadata, L2 SKILL.md under 500 lines, L3
  references/scripts/templates loaded on demand). Authoritative spec at
  `plugins/atlas/skills/atlas-olympus/references/mastery-framework.md`.
- Gate flips: 2 manual, 26 auto. Verified by grep for
  `disable-model-invocation` across `plugins/atlas/skills/*/SKILL.md`
  (returns only atlas-doctor and atlas-olympus). The manual-vs-auto map
  at `plugins/atlas/skills/atlas-olympus/references/manual-vs-auto-map.md`
  lists 28 top-level (2 manual, 26 auto) and all 156 armada.
- atlas-wiki producer skill added (top-level now 28, total 184):
  `plugins/atlas/skills/atlas-wiki/SKILL.md` (198 lines, auto-trigger),
  ships `scripts/check_wiki_freshness.sh` (emits FRESH, MISSING, STALE).
- Inert `triggers:` field removed from all armada skills; keywords
  folded into `description` and `when_to_use`.
- S7 armada all 11 departments CONFIRMED: design, productivity, data,
  it-ops, support, finance, hr, security, engineering, m365, product.
- S10 content fixes verified: 3 security SKILL.md
  (audit-forensics, evidence-gap-hunter, framework-audit-readiness)
  gained L2 read-directive to `references/audit-rubric.md`; 5 engineering
  Sentry skills (sentry-api-patterns, sentry-issue-triage,
  sentry-error-investigation, sentry-release-health,
  sentry-seer-root-cause) had allowed-tools corrected to
  `mcp__io_github_getsentry_sentry-mcp__*` (real server key
  `io.github.getsentry/sentry-mcp`); manual-vs-auto-map updated to 28
  top-level; pre-existing em-dash at
  `metis/references/multi-stage-planning.md:79` replaced with ASCII.
- 9 reserved placeholder directories (advisory, not deleted): 3 hr
  (new-hire-flow, pay-rate-audit, roster-snapshot), 5 finance
  (ramp-api-patterns, ramp-bill-vendor-reconciliation,
  ramp-card-controls, ramp-reimbursement-review, ramp-spend-triage),
  1 engineering (sonarqube-quality-gate).
- Evidence: `.atlas/docs/.run/findings.json` (S1-S8 and S10 all status
  "verified"). See `plugins/atlas/CHANGELOG.md` 4.0.0 entry for the full
  per-wave breakdown.

## Atlas v3.1.3 -- close the rest of the Windows invalid-path class (2026-07-10)

An independent atlas:verifier (agentId a10e294b3d3b68c55) confirmed the 3.1.2 fix
line by line but flagged that the "fixes the root cause" framing was overstated:
the same defect was still live in three writers the 3.1.2 commit never touched.
3.1.3 closes them. Version 3.1.2 -> 3.1.3
(`plugins/atlas/.claude-plugin/plugin.json:3`).

- Canonical slug rule added to `atlas-metis/references/docs-ssot.md` "Naming
  conventions": one filesystem-safe algorithm (Windows-reserved set `< > : " / \
  | ? *`, reserved device names) covering every `<slug>`/`<id>`/`<scope>` the
  docs SSOT defines - `docs/plans/<slug>.md`, `docs/features/<feature-slug>.md`,
  `docs/runs/<id>/`, evidence dirs, ADRs, lessons. This is load-bearing for all
  atlas-metis output, so a raw `frontend:auth` task name flowing into a plan
  path would have reproduced the identical checkout failure.
- `atlas-chronos/SKILL.md` loop-creation (`loops/<id>.md`) and
  `session-lifecycle.md` run-archive (`docs/runs/<id>/`) now require a
  filesystem-safe id and point to the canonical rule.
- Verifier verdict recorded at `docs/.run/findings.json` (status verified),
  including the hole and its closure.

## Atlas v3.1.2 -- filesystem-safe audit filenames (2026-07-10)

atlas-ariadne and atlas-athena wrote per-feature and per-finding files from
raw, model-chosen names. When a name carried a colon (e.g.
`charts/frontend:public-site-and-auth.md`), Git on Windows rejected the entire
checkout with `error: invalid path`, blocking everyone from syncing the repo.
The generators now slug every filename before writing. Version 3.1.1 -> 3.1.2
(`plugins/atlas/.claude-plugin/plugin.json:3`); commit `940087e`.

- Slug rule added to `plugins/atlas/skills/atlas-ariadne/SKILL.md:84-95`
  ("Filename safety"): lowercase; replace any character outside `a-z 0-9 . _ -`
  (the Windows-reserved set `< > : " / \ | ? *` plus spaces) with `-`; collapse
  and trim; guard reserved device names and slug collisions. The human-readable
  name still heads the file, so nothing is lost.
- Inline reminders at both write points (`SKILL.md:40` charts, `:66` handoffs)
  plus slugged placeholders in the output tree.
- `plugins/atlas/skills/atlas-athena/SKILL.md:87` carries the matching constraint
  at its `handoffs/<finding-id>.md` write point (same latent exposure).
- `build_hub.py` ruled out as a source: it only reads existing handoff files via
  `os.listdir` (`build_hub.py:118`) and writes fixed names; the fix is in the
  orchestrator prompts, not the script.
- Observed-behavior proof: the documented slug rule applied to all seven real
  colon filenames from the git error produces Windows-valid, colon-free,
  collision-free names; edge-case guards (reserved device name, all-reserved
  string, whitespace-only) fire. Evidence:
  `docs/evidence/2026-07-10-cartographer-slug-fix.md`. Independently confirmed by
  atlas:verifier (`docs/.run/findings.json`).
- Scope: fixes the generator only. Files already committed to
  `gwh-firstrespondersapp` still need renaming (colon -> hyphen) from a
  macOS/Linux checkout; Windows cannot check that branch out to fix in place.

## Atlas v3.1.1 -- phase glyphs in the status header (2026-07-10)

The `ATLAS | <phase> | <state>` output-style header gained a per-phase emoji so
the current engine stage reads at a glance in the terminal
(`plugins/atlas/output-styles/atlas-orchestrator.md`). Scoped ASCII exception:
the eight header glyphs are permitted; prose stays emoji-free. Commit `a9ba716`.

## Atlas v3.1.0 -- enforcement teeth, fork doctrine, sextant multi-agent chronicle, de-overlap (2026-07-09)

Full overhaul of the atlas plugin as the load-bearing orchestration layer. Every
shipping change carries an independent atlas:verifier record in
`docs/.run/findings.json`; regression 115/115 tests green; version bumped
3.0.2 -> 3.1.0 (`plugins/atlas/.claude-plugin/plugin.json:3`).

- Arm-early classifier: `prompt_optimizer.py` now classifies each UserPromptSubmit
  and arms the orchestration flag for substantive engineering prompts (error
  signal / strong verb / common-verb-with-code-anchor tiers), injecting a one-line
  engine nudge; trivial prompts untouched; `ATLAS_ENGINE_ARM=off` escape
  (`plugins/atlas/hooks/prompt_optimizer.py:297-398`). Broke the chicken-and-egg
  where the flag was only ever set after a dispatch happened. Looped back once:
  the first verifier refuted the initial point-scoring design with conversational
  false positives; the two-tier rework re-verified clean with one accepted,
  documented residual (dual-use verbs like "audit"/"debug").
- Tripwire deny tier: `dispatch_tripwire.py` gains a PreToolUse path that denies
  the 9th undelegated inline op (`DENY_THRESHOLD = 8`) and any inline
  Edit/Write/MultiEdit to non-docs production paths, orchestration-flagged
  sessions only, using the documented `permissionDecision: "deny"` form;
  `ATLAS_TRIPWIRE_HARD=off` disables only the deny tier; the PostToolUse advisory
  at 4 is unchanged (`plugins/atlas/hooks/dispatch_tripwire.py:26,57-64,70`;
  `plugins/atlas/hooks/hooks.json` PreToolUse registration).
- Completion gate condition (g): Law 5 machine-enforced - Stop is blocked when
  code changed and `atlas_db.unpaired_implementer_dispatches(conn, run_id) > 0`,
  naming the count and atlas:verifier (`plugins/atlas/hooks/completion_gate.py:290-354`).
- Verifier coverage re-sourced: `derive_run_metrics` computes `verifier_coverage`
  from the `dispatches` table (agent_type pairing; NULL when zero implementer
  dispatches) instead of the mismatch-prone `tool_calls` targets
  (`plugins/atlas/scripts/atlas_db.py:342-411`).
- Fork routing doctrine: `subagent-kit.md` documents `subagent_type: "fork"`
  (full-history inheritance, prompt-cache reuse, `CLAUDE_CODE_FORK_SUBAGENT=1`,
  dispatch-time only, no nested forks) routed to planner/completeness-critic/
  docs-curator/synthesis; verifier and explorer stay fresh-context per Law 5
  (`plugins/atlas/skills/atlas-metis/references/subagent-kit.md:60-82`). The env
  var was enabled globally in `~/.claude/settings.json` (user-approved, verified
  against live docs). Exercised live this run: the completeness critique and this
  docs reconciliation both ran as forks.
- Output style resurrected: `atlas-orchestrator.md` gains `force-for-plugin: true`
  (auto-applies when the plugin is enabled) and was trimmed 66 -> 49 lines with a
  fork-vs-fresh section; zero claude.ai behavior-prompt content
  (`plugins/atlas/output-styles/atlas-orchestrator.md:1-5`).
- Observer-session pollution fixed and purged: `is_synthetic_session` excludes
  `.claude-mem/observer-sessions` transcripts at ingest
  (`plugins/atlas/scripts/session_ingest.py:204-214`), and
  `purge_observer_sessions` removed the existing 14,078 polluted session_logs
  rows plus 98,940 child rows from the live DB (backup taken; runs/dispatches
  untouched) - before/after capture in `docs/evidence/2026-07-09-observer-purge.md`.
- Sextant chronicles codex: `session_logs` gains an `agent` column (default
  'claude', idempotent migration) and a generic adapter registry with a codex
  JSONL adapter; the gated real backfill ingested 170 codex sessions (68
  observer-cwd files correctly excluded; claude rows byte-identical; idempotency
  proven) - `docs/evidence/2026-07-09-codex-backfill.md`. Known limitation
  documented: codex token deltas are only partially persisted (undercount), see
  `plugins/atlas/skills/atlas-argus/SKILL.md:270-280`.
- De-overlap wave: 33 of 40 frontmatter descriptions rewritten to tight unique
  triggers (plugin.json description 1548 -> 281 chars, sextant 1177 -> 447,
  atlas-prompt 648 -> 157); zero duplicate or first-60-char-identical
  descriptions; atlas-nestor command is routes-only; docs-auditor is the sole
  owner of docs-drift; verifier confirmed every diff touched exactly the
  description line. Two weakened triggers (m365 "Graph", doctor symptom clause)
  were caught by the verifier and restored.
- Docs synced to the new enforcement reality: engine SKILL.md, hooks-automation.md
  ("seven conditions"), plugin README hook table, and the sextant public-API list
  all reconciled against the shipped code by a dedicated pass, then re-verified
  claim-by-claim against the implementation.

## Unreleased -- atlas harden: agent-roster cleanup, spec conformance, routing, marketplace repoint (2026-07-07)

Audit: `docs/audits/2026-07-07_atlas-harden/` (orientation, decisions, per-stage
reports, red baseline, green-gate cross-check, final report). No plugin.json version
bump in this pass - release timing left to Jerry.

- Removed the five `ux-*` agent specs (`ux-cartographer`, `ux-persona`, `ux-fuzzer`,
  `ux-accuracy-oracle`, `ux-reporter`) and `api-usage-map`, guarded by a pre-delete grep
  for live skill/command dispatches (`docs/audits/2026-07-07_atlas-harden/stage-removals.md:13-41`).
  UX testing's canonical owner is now `atlas-odysseus`; `ux-test-swarm.md` collapsed
  to an 11-line pointer at that skill (`stage-removals.md:75-78`). Struck all
  references to the six removed names from `plugins/atlas/README.md` (roster count
  corrected 18 -> 12), `output-styles/atlas-orchestrator.md`,
  `skills/atlas-metis/SKILL.md`, and `skills/atlas-odysseus/references/personas.md`
  (`stage-removals.md:46-84`).
- Added three routing rows to
  `plugins/atlas/skills/atlas-metis/references/capability-routing.md` for
  atlas-hephaestus (project boot/onboarding), atlas-metis's own self-entry
  (orchestration), and atlas-nestor (skill selection); annotated 12 built-in/global
  agent-type mentions (`codebase-explorer`, `Explore`, `Plan`, `debugger`, etc.) with a
  `*` footnote marking them as not shipped under `plugins/atlas/agents/`
  (`docs/audits/2026-07-07_atlas-harden/stage-routing.md:6-14`).
- Added named-field Report-back sections to the three agent specs that lacked one
  (`naming-glossary-audit.md`, `rls-privilege-audit.md`, `schema-inventory.md`) and
  explicit hallucination-control grounding language ("I don't know" is a valid
  result, cite what was actually read, unproven gaps stay `[unverified]`) across all
  12 remaining agent specs
  (`docs/audits/2026-07-07_atlas-harden/stage-conformance.md:7-36`).
- Repointed the tech-tools marketplace registration from the stale
  `henssler-financial/tech-tools` fork to canonical `w159/tech-tools` via
  `atlas_doctor.py --fix`, which rewrote `known_marketplaces.json`'s source URL and
  reset the marketplace clone's git remote/HEAD; doctor now reports `HEALTHY - atlas`
  with 0 problems (`docs/audits/2026-07-07_atlas-harden/stage-marketplace.md:37-105`).
- Hardened repo-root `.gitignore`: added a re-exclusion for `**/.in_use/` (and
  `**/.in_use/**`) after the `!plugins/**` allowlist, the one dev-runtime pattern of
  four checked that was not already covered
  (`docs/audits/2026-07-07_atlas-harden/stage-gitignore.md:19-39`).
- Deleted untracked dev caches (`plugins/atlas/.pytest_cache`,
  `plugins/atlas/.ruff_cache`, `plugins/atlas/scripts/.claude`) and the empty
  `plugins/atlas/references/` directory; no tracked file was affected
  (`docs/audits/2026-07-07_atlas-harden/stage-removals.md:96-107`).
- Known residue carried into the audit's final report for owner follow-up (not fixed
  in this pass; see `docs/audits/2026-07-07_atlas-harden/final-report.md` section 4):
  a prior commit (`d1be66b`) already baked the local-relative-path marketplace scheme
  into `.kimi-plugin/marketplace.json` before this session's revert step ran, so the
  intended revert was a no-op and reverting it now requires a history-changing commit
  outside this audit's authority; and the Magic/Plaid credential strings previously
  flagged in `.kimi-plugin/import-plan.json`'s git history remain unrotated and
  unrewritten.

## Atlas v2.6.0 -- vendor connectors single-sourced to domain plugins (2026-07-03)

All 10 vendor `.mcpb` bundles atlas carried in `plugins/atlas/mcp/` were confirmed
byte-identical (SHA-256) to the copies already shipped by the four domain plugins that
own each vendor - it-operations (auvik, connectwise-manage, ninjaone, spanning),
security-compliance (blumira, knowbe4, threatlocker, vanta), microsoft-365 (cipp), and
hr-payroll (paylocity). Atlas now stops carrying them: `plugins/atlas/mcp/` (10 `.mcpb`
files + `extract.sh` + `launch.sh`, ~27 MB) and `plugins/atlas/.mcp.json` are removed,
and `plugins/atlas/.claude-plugin/plugin.json` drops the `mcpServers` key and the
entire `userConfig` block of vendor credential keys (version bumped to 2.6.0). The
domain plugins already declare their own `userConfig`/`.mcp.json` per vendor and are
now the single source. `atlas-hermes` is rewritten from "enable atlas's bundled
connectors" to a cross-plugin setup guide: it detects which domain plugins are
installed, shows enabled/disabled state per vendor against the *owning* plugin's
config, and directs credential entry to that plugin's `/plugin config`; `vendors.md`
updated to match, with a migration note. Stale bundling/`.mcpb`/`userConfig` claims
swept from `capability-catalog.md`, `atlas-metis/SKILL.md`,
`scripts/discover_capabilities.py`, `commands/atlas.md`, and `README.md`. The
marketplace entry description for atlas was re-synced from the updated plugin
manifest. MIGRATION: credentials previously entered on atlas's own plugin config
(e.g. `paylocity_client_id`) must be re-entered on the owning domain plugin via
`/plugin` - atlas's copies of those keys no longer exist.

## Atlas v2.5.0 -- deterministic orchestration wiring + docs gate widened (2026-07-03)

Session audit found the plugin's connective tissue was prose, not machinery: the
orchestration marker was never set automatically (so the tripwire and completion gate
stayed inert in normal use), the gate ignored ROADMAP/README/docs-drift, both
atlas-metis and `atlas-prompt` explicitly forbade asking the user scoping questions, and
five orphan pre-rename skill dirs plus cache debris sat on disk. All fixed in
`plugins/atlas/CHANGELOG.md` 2.5.0: auto-marking via the dispatch tripwire (Skill +
`atlas:*` dispatch signals), a 6-condition completion gate with blocking docs-drift,
one-round AskUserQuestion elicitation, docs-curator-owned graphify regeneration, and
leftover removal. Expanded in the same session: new atlas-nestor skill/command
(AskUserQuestion-driven skill stacking), elicitation guidance in all nine skills plus a
subagent DECISION-NEEDED bubbling rule, atlas-doctor `stale-assets` +
`orchestration-wiring` checks with quarantine-based --fix and an asset-count fix
(.DS_Store no longer counted as a skill), and quarantine of the ghost pre-atlas assets
(orchestrate.backup-*, uxt-swarm, self-improving, connector-ops skeletons and 36 orc-*
agent files) that polluted the slash/agent pickers. 73 hook/script tests pass. Also
repaired the dev repo itself: `.git/HEAD` + `.git/config` were missing (MEGA sync loss)
and 276 deleted tracked files were restored via `git restore`.

## Atlas v2.4.0 -- atlas-doctor installation self-repair (2026-07-01)

Root-caused and fixed the plugin-rollback incident: the tech-tools marketplace entry in
`~/.claude/plugins/known_marketplaces.json` tracked the stale henssler-financial fork with
autoUpdate on, so `/plugin` updates silently rolled atlas back to 1.0.1 (no subagents, no
hooks, no engine). Marketplace repointed to w159/tech-tools; atlas re-registered.

- **atlas-doctor** (`scripts/atlas_doctor.py`, `/atlas-doctor`): eight-check CHECK/SET/VERIFY
  health pass over the installation itself -- marketplace source vs the canonical repo from
  the plugin's own manifest, clone remote, version sync, rollback high-water mark
  (`~/.atlas/doctor-state.json`), `.orphaned_at` GC markers, hooks wiring, asset inventory.
  `--fix` auto-repairs; 7 sandbox unit tests recreate the incident.
- **SessionStart rollback guard**: `atlas_doctor.py --hook` (warn-only, exit 0) added to
  `hooks/hooks.json` so any future downgrade is announced at the top of the session.
- Marketplace manifest 1.6.1; counts reconciled (17 launchers, doctor hook) across
  plugin.json, marketplace.json, and the plugin README.

## Atlas v2.3.0 -- cohesion program (2026-06-30)

The five-workstream Atlas cohesion program plus three adoption follow-ups. Each workstream was
independently reviewed before merge. Plans + evidence under `docs/audits/2026-06-29_atlas-cohesion/`.

- **WS1 - hook misfires**: per-session orchestration marker (`runs.orchestrating` + `mark-orchestrating`
  CLI). The dispatch tripwire, completion gate, and nudge now gate on it, so non-orchestration sessions
  are never nagged or blocked. Hook inventory reconciled to the real 8 across all surfaces.
  (`plugins/atlas/hooks/*`, `plugins/atlas/scripts/atlas_db.py`)
- **WS2 - instrumentation**: most was already shipped in v2.2.3 (dispatch logging, metric derivation,
  classifier). Net-new: a `record_recall` signal (`record-recall <session> hit|miss` CLI) so the engine
  Orient step records recall hit/miss. Validated to survive `derive_run_metrics`.
- **WS3 - graphify scoping**: per-root scoping + a non-interactive size gate (`GRAPHIFY_NONINTERACTIVE`)
  so audits never stall on whole-monorepo scope; repo `.graphifyignore`. (`skills/graphify/SKILL.md`,
  `plugins/atlas/skills/atlas-athena/SKILL.md`)
- **WS4 - knowledge-graph hub + launcher**: `scripts/build_hub.py` (file-granular node<->finding
  manifest + branded Atlas hub HTML) and the new `/atlas-launch` command closing the audit->remediation
  loop. Survey/cartographer/engine wired. (15 -> 16 launchers)
- **WS5 - adoption**: memo with user-confirmed verdicts (no assets pruned). Follow-ups landed:
  `/atlas menu` discoverability mode; claude-mem worker-runtime call conventions
  (`references/memory-access.md`) fixing the 44% error rate; supermemory pointed at cloud.

### Sextant self-improvement run (2026-06-30, post-WS5)

Two further fixes from an `atlas-argus` self-improvement pass, plus two related changes outside
the plugin.

- **Fixed: the `dispatches` run-health metric was a stale snapshot, not a delegation gap.**
  `derive_run_metrics` now recomputes `dispatches = COUNT(*) FROM dispatches WHERE run_id=?` onto
  the metrics row instead of trusting the one-shot snapshot `finalize_run` takes at the first Stop.
  Dispatches landing in later turns of the same session (via the `dispatch_tripwire` last-run
  fallback) were never recounted, so `metrics.dispatches` read 0 even when the `dispatches` table
  had rows -- across the DB, 46 dispatch rows existed across 10 runs but only 3 metrics rows showed
  `dispatches>0`; run 52 had 7 dispatch rows with `metrics.dispatches=0`, now corrected to 7. This
  reframes the recurring "zero subagent dispatches" investigations from prior sessions (the v2.2.3
  work) as chasing a REPORTING bug, not a delegation failure -- delegation was happening; the metric
  was not counting it.
  (`plugins/atlas/scripts/atlas_db.py:380-397`)
- **Added: auto-derived session resume on SessionStart.** `session_boot.py` gained `resume_block(root)`
  plus helpers `_relative_time`, `_claude_mem_summary`, `_atlas_session_context` (198 lines added).
  On boot it derives and prints a "## Resuming &lt;project&gt;" block from three read-only sources:
  claude-mem's `session_summaries`/observations, the atlas mirror (last session, last user prompt,
  last edited file, unverified-claim count), and the newest transcript mtime for freshness.
  Fail-silent; never blocks boot. Deliberately replaces a rejected "continue from last session"
  command -- resume state is derived, never re-typed by the user. Known gap, intentionally
  deferred: there is no Stop-time `next_step` signal, so the part of resume state that depends on
  what-to-do-next still relies on claude-mem's `session_summaries.next_steps` field rather than a
  dedicated atlas signal.
  (`plugins/atlas/hooks/session_boot.py:31-216`)
- The claude-mem worker-runtime calling convention shipped in WS5 above
  (`plugins/atlas/skills/atlas-metis/references/memory-access.md`) proved insufficient on its own:
  two sessions after that commit still mis-called `observation_search` in worker runtime. The rule
  was promoted to the user's global, always-loaded `~/.claude/CLAUDE.md` so it loads regardless of
  whether the skill is in context. Cross-referenced, not duplicated, in `memory-access.md`.
  (`plugins/atlas/skills/atlas-metis/references/memory-access.md:36`)
- The user's global verification protocol (`agentic-tools/rules/verification-protocol.md`, outside
  this repo) was independently strengthened in response to mined signals -- 29 unverified-claim
  findings across 7 projects and 64 assumption-admission findings across 12 -- closing a
  prediction-phrase loophole and adding an assumption gate and claim-evidence adjacency requirement.
  No file in this repo changed for this item; noted here for cross-project traceability. See
  `plugins/atlas/skills/atlas-metis/references/verification-and-grounding.md:78` for the
  cross-reference.

## Atlas v2.2.3 (released 2026-06-29)

Four work items extending the observability layer shipped in v2.2.1/2.2.2. Not yet released.

- **Run-kind tagging**: tag each session/run as orchestrator or worker so Trends aggregates exclude
  short-lived sidechain worker sessions from run-health metrics. Requires a `run_kind` column in
  the `runs` table and hook-side detection of background/subagent launches.
  (`plugins/atlas/scripts/atlas_db.py`)
- **Docs-freshness advisory completion gate**: `completion_gate.py` will emit a one-time advisory
  when `docs/CHANGELOG.md` or `docs/ROADMAP.md` have not been updated since the last run that
  touched skill or hook files. Advisory only; fail-open; disable with `ATLAS_GATE=off`.
  (`plugins/atlas/hooks/completion_gate.py`)
- **Late-dispatch drop hardening**: a `current_or_last_run_id` helper to replace the
  `current_run_id`-after-Stop NULL pattern that caused the 2.2.2 `latest_run_id` fix; ensures
  post-Stop hooks attach metric derivation regardless of hook ordering.
  (`plugins/atlas/scripts/atlas_db.py`)
- **Docs SSOT backfill**: repo-level `docs/CHANGELOG.md`, `docs/ROADMAP.md`, and `docs/AGENTS.md`
  brought current with v2.2.1 and v2.2.2 (previously recorded only in `plugins/atlas/CHANGELOG.md`).
  (`docs/CHANGELOG.md`, `docs/ROADMAP.md`, `docs/AGENTS.md`)

---

## 2026-06-29 -- Atlas v2.2.2: run-metrics population fix and defect corrections

Commit 1d0f6c4. Corrects three defects found by end-to-end testing against the live hooks that
left `est_context_tokens`, `verifier_coverage`, `parallel_waves`, `in_flight_peak`, and
`wall_clock_s` NULL on every real (non-test) run after v2.2.1.

- `derive_run_metrics` wired into `ingest_transcript`: v2.2.1 added the function but nothing
  called it outside tests, so the four computed metrics stayed NULL on every live run. Now called
  after each mirror refresh (Stop / SubagentStop / SessionEnd / PreCompact).
  (`plugins/atlas/scripts/session_ingest.py`)
- `finalize_run` defaults `wall_clock_s`: the Stop hook called `finalize_run(run_id)` with no
  duration, so `wall_clock_s` was NULL on every historical run. It now defaults to
  `max(0.0, time.time() - started_at)` when the argument is omitted.
  (`plugins/atlas/scripts/atlas_db.py:179`)
- COALESCE order corrected in `derive_run_metrics` upsert: the previous form
  `COALESCE(excluded.wall_clock_s, wall_clock_s)` overwrote finalize's authoritative value with
  the (often zero) transcript span. Flipped to `COALESCE(wall_clock_s, excluded.wall_clock_s)`
  so derive only fills a wall clock that finalize never set (backfill-only sessions).
  (`plugins/atlas/scripts/atlas_db.py:276`)
- `trends()` now returns the full metric set: the selector previously chose three columns while
  the `atlas-argus` Trends table compares five; it now returns all metrics including
  `verifier_coverage` and `parallel_waves`.
  (`plugins/atlas/scripts/atlas_db.py:325`)
- `latest_run_id(conn, session_id)` added: resolves the most recent run open or closed so
  post-Stop metric derivation attaches regardless of hook ordering.
  (`plugins/atlas/scripts/atlas_db.py`)
- `atlas-argus` SKILL.md corrected: `derive_run_metrics` marked auto-wired, `latest_run_id`
  documented, Trends column list and the example (which used `current_run_id`, NULL after Stop)
  fixed.
  (`plugins/atlas/skills/atlas-argus/SKILL.md`)

---

## 2026-06-26 -- Atlas v2.2.1: session transcript ingestion, hook exec-bit fix, run metrics

Commit 0c792dd. Adds a session-forensics lens to atlas-argus: the observability DB now indexes
the lossless JSONL session transcripts Claude Code writes, so sextant can see every message,
tool call, and token-usage number instead of only the sparse live-event counters. Also fixes a
hook exec-bit defect that logged "Permission denied" on every PostToolUse call, and adds
`derive_run_metrics()` to compute `wall_clock_s` and `est_context_tokens` per run.

### Session transcript ingestion

- New `scripts/session_ingest.py`: parses transcripts incrementally by byte cursor (reads only
  new lines per call), classifies each tool call as builtin/skill/mcp/agent, scrubs secrets from
  input summaries, records per-message token and cache usage, and tags three behavioral signals
  (assumption_admission, unverified_claim, user_correction). `--backfill` walks
  `~/.claude/projects` idempotently; single-session mode for the hook.
  (`plugins/atlas/scripts/session_ingest.py`)
- New `hooks/ingest_session.py` wired in `hooks.json` on Stop, SubagentStop, SessionEnd, and
  PreCompact; fail-open and fast (reads only new bytes). Disable with `ATLAS_INGEST=off`.
  (`plugins/atlas/hooks/ingest_session.py`, `plugins/atlas/hooks/hooks.json`)
- Five new mirror tables in the observability DB, joinable to `projects`/`runs` by `session_id`:
  - `session_logs`: one row per transcript file with byte cursor and file size.
    (`plugins/atlas/scripts/atlas_db.py:44`)
  - `messages`: per-message token/cache usage and sidechain flag.
    (`plugins/atlas/scripts/atlas_db.py:56`)
  - `tool_calls`: per-call classification (kind, target, server), input summary, result excerpt.
    (`plugins/atlas/scripts/atlas_db.py:64`)
  - `user_prompts`: normalized human prompts with machine-generated openings excluded.
    (`plugins/atlas/scripts/atlas_db.py:73`)
  - `signals`: behavioral signals deduped per message per signal_type.
    (`plugins/atlas/scripts/atlas_db.py:79`)
- Six read helpers added to `atlas_db.py`: `tool_usage`, `idle_assets`, `context_tool_health`,
  `signal_counts`, `signal_rollup`, `repeated_prompts`. Token totals recomputed from child rows
  so re-ingest never double-counts. Machine-generated openings excluded from `user_prompts` so
  the repeated-request signal reflects real human asks.
  (`plugins/atlas/scripts/atlas_db.py`)

### Hook exec-bit fix

`hooks.json` previously invoked hooks by bare path, requiring the execute bit.
`dispatch_tripwire.py` shipped mode 0644 (no execute bit), so every PostToolUse call logged
"Permission denied" and the tripwire did not fire. All hooks now invoked as
`python3 "${CLAUDE_PLUGIN_ROOT}/hooks/X.py"`, making them exec-bit-independent and
path-space-safe.
(`plugins/atlas/hooks/hooks.json`)

### Run metrics

`derive_run_metrics()` added to `atlas_db.py`: derives `est_context_tokens` (peak input+cache_read
over main-thread messages) and `wall_clock_s` (session span from the mirror) and upserts them into
the `metrics` table. Recall hits/misses stay NULL and are filled by atlas-argus on demand.
(`plugins/atlas/scripts/atlas_db.py:268`)

### Tests and version

New `scripts/test_session_ingest.py` covers classification, secret redaction, result join, signal
detection, token aggregates, idempotency/incremental, truncation reset, and machine-prompt
filtering. Derive test added to `test_atlas_db.py`. Full suite: 15 tests green. Plugin bumped
2.0.0 -> 2.2.1.
(`plugins/atlas/scripts/test_session_ingest.py`, `plugins/atlas/scripts/test_atlas_db.py`,
`plugins/atlas/.claude-plugin/plugin.json`)

## 2026-06-25 -- Atlas v2.0.0: final 8-skill redesign, observability DB, de-hardcoded swarms

Completed the atlas plugin skill-set redesign. Every skill is now canonically named under the
`atlas-*` prefix; the five retired names (atlas-loop, atlas-connectors, atlas-self-improving,
atlas-uxt-swarm, atlas-operating-contract) no longer appear in the plugin or its docs except in
historical CHANGELOG entries below.

### Skill renames and retirements

- `atlas-loop` -> `atlas-chronos`: same loop library, canonical name dropped the ambiguous "loop" suffix.
- `atlas-connectors` -> `atlas-hermes`: vendor MCP connector setup skill; name reflects the "safe harbor"
  for external integrations.
- `atlas-self-improving` retired; replaced by `atlas-argus`: the new skill reads a SQLite observability
  DB (`~/.atlas/atlas.db`) populated by the session/tripwire/completion hooks, computes wall-clock, inline-ops, dispatches, parallel
  waves, context, recall, and verifier-coverage scores, and proposes metric-backed improvement targets
  (baseline -> target). Measurable; not motivational.
- `atlas-uxt-swarm` retired; its pipeline (cartographer -> persona -> fuzzer -> oracle -> reporter) is now
  the implementation detail of `atlas-odysseus`. atlas-odysseus adds app-discovery: it auto-finds
  routes and form fields in any live web app with no hardcoded paths, so it works on any project.
- `atlas-operating-contract` retired; the operating contract itself (`operating-contract.md`) still ships
  as a reference file under atlas-metis/references/. The skill wrapper was not necessary.

### New skills

- `atlas-ariadne`: produces an evidence-grounded architecture map of any codebase, identifies
  structural duplicates (DRY-at-the-module level), and writes `docs/architecture/boundaries.md` as a
  persistent artifact a future agent can load instead of re-discovering structure.
- `atlas-odysseus`: app-discovering UX swarm. Discovers routes/fields from a live app via a cartographer
  phase, then runs the full persona + fuzz + accuracy-oracle + reporter pipeline. No hardcoded paths;
  works on any web app.
- `atlas-athena`: discovery-first comprehensive quality and security audit swarm. Covers code quality
  (complexity, dead code, test coverage, error handling), security (OWASP Top 10, SANS 25, secrets,
  auth, injection, SSRF), and dependency risk. Returns severity-graded findings and an actionable
  remediation plan.
- `atlas-argus` (detailed above).

### Manifest and docs reconciliation

- `plugins/atlas/.claude-plugin/plugin.json` bumped 1.2.1 -> 2.0.0 (MAJOR: breaking change - four skills
  renamed and `atlas-operating-contract` removed, so any external reference to an old skill name breaks);
  description updated to enumerate all 8 skills with their one-line purpose and the 8-hook count; 5 new
  keywords added (observability-db, architecture-audit, owasp, security-audit, ux-swarm).
- `plugins/atlas/README.md` updated: "What ships" table expanded to all 8 skill rows; layout tree
  updated to show all 8 skill directories.
- `plugins/atlas/skills/atlas-metis/references/capability-catalog.md` updated: 3 new signal rows added
  for atlas-ariadne, atlas-athena, atlas-odysseus.
- `plugins/atlas/skills/atlas-metis/references/capability-routing.md` updated: atlas-odysseus added
  to the UX-sweep row; 6 new routing rows added for atlas-athena, atlas-ariadne, atlas-chronos,
  atlas-hermes, atlas-argus, and the app-routes-unknown expedition path.
- `.claude-plugin/marketplace.json` atlas entry updated: description and keywords now match plugin.json.

## 2026-06-23 -- Connector .mcpb bloat fixed; marketplace install repaired; atlas connectors made standalone-resolvable

Diagnosed why connector-heavy plugins did not appear (or appeared empty) when adding the marketplace in
Claude Desktop. Root cause was bundle weight, not manifest structure: the marketplace catalog, all 12
plugin.json manifests, userConfig/mcp.json key parity, and component frontmatter were all valid and
git-tracked (confirmed via the plugin-dev plugin-validator agent).

### Packer fix (root cause)

`mcp_servers/_shared/pack-mcpb.js` copied each `file:`-linked vendor lib with a recursive `cpSync`, which
dragged in that lib's nested `node_modules` and its iCloud `node_modules.nosync.noindex` twin (dev toolchain:
esbuild, vite, typescript, rollup, msw). That was the entire bloat. Two earlier per-server packer variants
attempted a fix but their regexes only matched `node_modules` followed by a separator, so they missed the
`.nosync.noindex` twin. The fix dereferences the symlinked vendor (`realpathSync`) and filters out both
nested `node_modules` and any `.nosync*` directory, plus a defensive staging cleanup and `.mcpbignore`
entries. Propagated the one canonical packer to all 10 per-server copies (they had drifted into 3 variants;
now a single md5, all `node --check` clean).

### Bundles rebuilt and verified (staged in /tmp, never npm-installed under iCloud)

| connector | before | after |
| --- | --- | --- |
| spanning | 99 MB | 2.78 MB |
| blumira | 60 MB | 2.61 MB |
| vanta | 51 MB | 2.77 MB |
| threatlocker | 47 MB | 2.76 MB |
| paylocity | 25 MB | 2.77 MB |

Tracked `.mcpb` total dropped from ~283 MB to ~14 MB across these five; largest single bundle is now 3.3 MB
vs GitHub's 104.8 MB hard push limit. Each rebuild was adversarially verified: size <= 20 MB, entry point
present, zero `.nosync` entries, and a credential-free stdio launch returning a full `tools/list` (spanning,
blumira, vanta ~30 tools, threatlocker 18, paylocity 17).

### atlas connectors resolvable standalone

`plugins/atlas/mcp/extract.sh` searched only the operator data dir, an env override, and a source checkout -
none exist on a marketplace install, so all 10 declared atlas connectors were "declared but not set up."
Added a `${CLAUDE_PLUGIN_ROOT}/mcp/<name>.mcpb` search candidate and shipped all 10 slimmed bundles (~27 MB
total) under `plugins/atlas/mcp/` named `<svc>-mcp.mcpb`. Verified end to end: extract resolves the bundled
copy and launch boots vanta credential-free with full tools/list. Connectors stay INERT until credentials
are supplied.

### bash_advisor.py exec bit

`plugins/atlas/hooks/bash_advisor.py` (the PreToolUse Bash advisor) was missing its execute bit while the six
peer hooks had it; hooks.json wires it as a bare command path, so a direct execve could fail to launch the
catastrophic-command advisor. `chmod +x` and `git update-index --chmod=+x` (mode 100644 -> 100755) so a fresh
clone keeps the bit. Verified: script exits 0 on a sample Bash event.

### docs / .gitignore

Corrected the `.gitignore` comment that wrongly assured connector bundles were "~3 MB, well under GitHub's
limit" (they were up to 99 MB); it now states the slim-pack requirement and the regression risk. Refreshed
`PLUGIN_INVENTORY.md` to document the slim packer and atlas standalone bundling.

## 2026-06-23 -- Atlas optimization Phase 2/3: Architect Mode, ponytail/loop-library/connector discovery, session-lifecycle docs, visual layer

Independently verified (adversarial verifier, 14/14 after fixing one pre-existing broken script path).
All additive and opt-in; default sessions are unchanged.

### atlas-hephaestus: Architect Mode + no-args scan

The architect turns the session into a pure orchestrator: it rewrites vague or incomplete prompts into
structured, reference-backed tasks (operating contract + doc quotations), delegates research/impl/test to
parallel subagents, and routes every claimed change to an adversarial verifier for red -> green evidence.
With no task/args, any atlas skill runs a standard scan and reports the gap to atlas standard. Bootstrap
now treats claude-mem + context-mode + ponytail as the session-augmentation trio and surfaces the
loop-library and connector built-ins.
(`plugins/atlas/skills/atlas-hephaestus/SKILL.md`)

### Discovery: ponytail, loop-library, connectors

capability-catalog and discover_capabilities.py now recommend ponytail (always), loop-library (via
atlas-loop), and connectors (when `mcp_servers/` or `*.mcpb` present). session_boot reports ponytail
status and points at the no-prompt scan. Fixed a pre-existing broken path: the discover script is now
anchored at `${CLAUDE_PLUGIN_ROOT}/scripts/discover_capabilities.py` in both the skill and the catalog.
(`plugins/atlas/scripts/discover_capabilities.py`, `plugins/atlas/skills/atlas-metis/references/capability-catalog.md`, `plugins/atlas/hooks/session_boot.py`)

### Session docs lifecycle

New `references/session-lifecycle.md`: START reconciles recent claude-mem/context-mode work against docs/
(correct invalid, archive outdated) before new work; END runs a docs-curator that moves every completed
ROADMAP task to CHANGELOG with date and evidence. Wired as pointers into atlas-metis and docs-ssot.
(`plugins/atlas/skills/atlas-metis/references/session-lifecycle.md`)

### Visual layer (opt-in)

18 subagents given role-family colors (explorer cyan, implementer green, verifier red, db yellow, ux
purple, docs orange, planner blue). New opt-in "Atlas Orchestrator" output style and an opt-in colored
statusline script. No default changed; no settings.json touched.
(`plugins/atlas/agents/`, `plugins/atlas/output-styles/`, `plugins/atlas/statusline/`)

## 2026-06-23 -- Atlas optimization Phase 1: skill rename, loop-library + atlas-loop, all 10 connectors (disabled), self-improvement settings

Verified zero-degradation by an independent adversarial verifier (12/12 claims PASS).

### Skill naming fixed (atlas-* prefix)

`operating-contract` -> `atlas-operating-contract`, `self-improving` -> `atlas-self-improving`,
`uxt-swarm` -> `atlas-uxt-swarm`. Folders, `name:` fields, and every in-plugin reference updated.
The reference files `atlas-metis/references/operating-contract.md` and `references/self-improving.md`
were intentionally left as-is (they are docs the commands read, not the skills).
(`plugins/atlas/skills/`)

### New: loop-library + atlas-loop skill

`atlas-loop` discovers and instantiates the best-fit reusable loop for a recurring or iterative task.
Ships 12 loops (loop-until-dry, fan-out-adversarial-verify, red-green-tdd, doc-reconcile, incident-triage,
dependency-bump-sweep, flaky-test-hunt, migration-pipeline, perf-profile-iterate, security-finding-verify,
build-fix-loop, code-review-iterate) plus an INDEX catalog, read progressively.
(`plugins/atlas/skills/atlas-loop/`)

### New: atlas connectors (all 10, disabled by default, extract-on-demand)

atlas declares all 10 repo MCP servers via `.mcp.json`, inert by default (40 userConfig keys, all
required:false default:""). `mcp/launch.sh` + `extract.sh` extract a vendor bundle on demand so atlas
stays small (no ~297MB bundled), and emit a clear not-set-up message instead of crashing. New
`atlas-connectors` skill runs guided setup. plugin.json bumped 1.1.0 -> 1.2.0 (purely additive).
(`plugins/atlas/.mcp.json`, `plugins/atlas/mcp/`, `plugins/atlas/skills/atlas-connectors/`)

### New: project self-improvement settings

`.claude/settings.json` re-enables claude-mem auto-memory for this project (overrides the global
`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` that was silently disabling the atlas nudge), sets
`ATLAS_BUILD_DIR=/tmp` for iCloud-safe builds, and pre-approves context-mode/docs MCP tools plus
safe Bash to cut approval friction. No hooks declared (the plugin auto-loads them).
(`.claude/settings.json`)

## 2026-06-22 -- MCP server hardening pass: error-envelope fix, ThreatLocker approve tool, vanta vitest suite, description and risk-prefix quality sweep

### Error-envelope HTTP classifier fixed (shared + connectwise + cipp private copies + auvik mapper)

`_shared/error-envelope.ts` `classifyError()` previously returned INTERNAL_ERROR for all
HTTP failures because it inspected `error.status` only; the vendor clients surface the code
on `error.statusCode` and the body on `error.response`. Both fields are now read before
falling back to INTERNAL_ERROR. The same fix was applied to two private copies of the
classifier (`connectwise-manage-mcp/src/_shared/error-envelope.ts` and
`cipp-mcp/src/_shared/error-envelope.ts`) and to auvik-mcp's private error mapper
(`auvik-mcp/src/errors.ts`). CIPP and auvik were real misclassification bugs: both servers
carried `statusCode` on their error objects but the code read only `status`, so HTTP
401/403/404/429/5xx all returned as INTERNAL_ERROR with no vendor detail. All three private
copies now verified to classify a `statusCode:403` error as FORBIDDEN with vendor detail.
Downstream effect: node-threatlocker, node-vanta, connectwise-manage, cipp, and auvik now
emit FORBIDDEN (403), NOT_FOUND (404), and RATE_LIMITED (429) correctly.
(`mcp_servers/_shared/error-envelope.ts`,
`mcp_servers/connectwise-manage-mcp/src/_shared/error-envelope.ts`,
`mcp_servers/cipp-mcp/src/_shared/error-envelope.ts`,
`mcp_servers/auvik-mcp/src/errors.ts`)

### New tool: threatlocker_approvals_approve (DESTRUCTIVE)

Added `threatlocker_approvals_approve` to threatlocker-mcp. Calls
`POST /ApprovalRequest/ApprovalRequestPermitApplication` to approve a pending application
request. Prefixed DESTRUCTIVE per the tool-quality contract.
ThreatLocker Portal API exposes no deny endpoint; deny must be performed in the Portal UI.
threatlocker-mcp version bumped 1.2.0 -> 1.3.0; tool count 17 -> 18.
(`mcp_servers/threatlocker-mcp/src/domains/approvals.ts`,
`mcp_servers/threatlocker-mcp/manifest.json`)

### Vanta-mcp: README and vitest suite added

vanta-mcp gained a README.md (setup, auth, env vars, tool index) and 20 vitest unit specs
covering the main domain handlers. vanta-mcp version bumped 0.2.0 -> 0.2.3.
(`mcp_servers/vanta-mcp/README.md`, `mcp_servers/vanta-mcp/src/__tests__/`)

### Auvik: 39 tool descriptions rewritten verb-first

All 39 auvik-mcp tool descriptions rewritten to start with a verb and state what the tool
returns and when an agent should call it. No tool count change. Version bumped 0.4.1 -> 0.4.2.
(`mcp_servers/auvik-mcp/src/domains/`)

### Blumira: 6 tools re-prefixed DESTRUCTIVE / VISIBLE-TO-OTHERS

Six blumira-mcp tools that create, update, or send data gained the required
DESTRUCTIVE or VISIBLE-TO-OTHERS prefix per the tool-quality contract.
Version bumped 1.1.4 -> 1.1.5.
(`mcp_servers/blumira-mcp/src/domains/`)

### All 10 .mcpb bundles rebuilt and plugin copies refreshed

After the above source changes all 10 servers were rebuilt (`npm run build`) and repacked
(`npm run pack:mcpb`). Plugin copies under `plugins/*/mcp/` updated to match.
Version table (all 10 bumped):
auvik 0.4.1 -> 0.4.2 | blumira 1.1.4 -> 1.1.5 | cipp 0.2.0 -> 0.2.2 |
connectwise-manage 0.1.0 -> 1.5.2 | kaseya-spanning-backup 1.1.2 -> 1.1.3 |
knowbe4 1.1.0 -> 1.1.2 | ninjaone 1.6.0 -> 1.6.2 | paylocity 0.1.3 -> 0.1.4 |
threatlocker 1.2.0 -> 1.3.0 | vanta 0.2.0 -> 0.2.3.
Grand total: 298 tools across 10 servers.
(`mcp_servers/*/manifest.json`, `plugins/*/mcp/*.mcpb`)

---

## 2026-06-22 -- Ramp connector removed from finance plugin; marketplace keyword parity fix

### Ramp connector removed from finance plugin (version 1.4.0 -> 1.4.1)

Decision reversed from "pending - wire when Ramp publishes an endpoint." Ramp publishes no
wireable hosted MCP endpoint; the five ramp-* skill folders are no longer API-pattern value
enough to justify the dead references in the manifest.

- Deleted skill folders: `ramp-api-patterns`, `ramp-bill-vendor-reconciliation`,
  `ramp-card-controls`, `ramp-reimbursement-review`, `ramp-spend-triage`.
  (`plugins/finance/skills/`)
- Removed Ramp section from `plugins/finance/CONNECTORS.md`.
  (`plugins/finance/CONNECTORS.md`)
- Removed keywords `ramp`, `spend-management`, `card-controls` from finance `plugin.json`
  and the finance entry of `.claude-plugin/marketplace.json`.
  (`plugins/finance/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`)
- Finance plugin version bumped 1.4.0 -> 1.4.1.
  (`plugins/finance/.claude-plugin/plugin.json`)
- Verified: 0 ramp references remain in `plugins/finance/`; both JSON files are valid.

To restore: recover from git history and wire via the pax8/pandadoc `.mcp.json` pattern
once Ramp ships an official MCP server.

### Marketplace keyword parity fix (all 12 plugins)

Keyword lists in `.claude-plugin/marketplace.json` were out of sync with the corresponding
`plugin.json` files in four plugins. Brought all 12 into parity.

- `finance` marketplace entry: added missing keywords `pax8`, `pandadoc`.
  (`.claude-plugin/marketplace.json`)
- `it-operations` marketplace entry: added missing keyword `endpoint`.
  (`.claude-plugin/marketplace.json`)
- `security-compliance` marketplace entry: added missing keyword `email-security`.
  (`.claude-plugin/marketplace.json`)
- Verified: all 12 plugins now have matching keyword lists between `plugin.json` and
  `marketplace.json`; `marketplace.json` is valid JSON.

---

## 2026-06-22 -- atlas plugin Phase 1 optimization (hook contract, manifests, reliability guidance)

### Hard contract: atlas hooks are advisory-only, never approval-blocking

Atlas hooks now carry a non-negotiable contract: no hook emits `permissionDecision` and no hook
exits with code 2 to block a tool call. The only permitted influence channels are
`additionalContext` (factual, advisory) and a one-time fail-open `Stop`-event reminder.
Verified by independent smoke tests and atlas:verifier pass (see
`docs/evidence/2026-06-22-atlas-hook-contract.md`).

- `plugins/atlas/hooks/bash_guard.py` renamed to `bash_advisor.py` and rewritten advisory-only.
  (`plugins/atlas/hooks/bash_advisor.py`)
- `bash_advisor.py` now emits `additionalContext` ONLY on catastrophic, near-irreversible
  commands (`rm -rf /`, fork bomb pattern, `mkfs`, `dd` to a raw disk device). The prior "ask"
  list (`sudo`, force push, `curl|sh`) was removed -- those are not near-irreversible.
  (`plugins/atlas/hooks/bash_advisor.py`)
- `hooks.json` updated to wire `bash_advisor.py` under `PreToolUse` for `Bash`.
  (`plugins/atlas/hooks/hooks.json`)
- `session_boot.py`: strengthened the orchestrator-delegation statement injected at `SessionStart`,
  making the delegation intent explicit.
  (`plugins/atlas/hooks/session_boot.py`)
- `completion_gate.py`: docstring corrected from "opt-in" to "opt-out" (on by default when
  `docs/` exists; disable with `ATLAS_GATE=off`). Behavior unchanged: one-time, fail-open
  `Stop` reminder.
  (`plugins/atlas/hooks/completion_gate.py`)

### Stale "orchestrate" output tokens replaced with "atlas"

All wired hooks and scripts that emitted `[orchestrate ...]` prefixes in their `additionalContext`
or log output now emit `[atlas ...]`. `install_hooks.py` updated accordingly.
Zero residuals confirmed by grep across `plugins/atlas/hooks/`, `plugins/atlas/scripts/`, and
`plugins/atlas/skills/.claude-plugin/`.
(`plugins/atlas/scripts/install_hooks.py`)

### Manifest accuracy: 18-agent count, new launchers, version bump to 1.1.0

- `plugin.json` and the marketplace.json atlas entry now correctly state "18-agent subagent squad"
  (disk count confirmed: 18 agents under `plugins/atlas/agents/`; prior claim was 14).
  (`plugins/atlas/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`)
- Both manifests enumerate all launchers including `atlas-prompt` and the new `atlas-validate`.
  (`plugins/atlas/.claude-plugin/plugin.json`)
- Marketplace top-level description changed from "the orchestrate multi-agent coding meta-agent"
  to "the atlas multi-agent coding meta-agent".
  (`.claude-plugin/marketplace.json`)
- Atlas plugin version bumped from 1.0.1 to 1.1.0.
  (`plugins/atlas/.claude-plugin/plugin.json`)
- `plugins/atlas/README.md` reconciled to match manifest claims.
  (`plugins/atlas/README.md`)

### New launcher: atlas-validate

`plugins/atlas/skills/atlas-validate.md` added. Drives `plugin-dev:plugin-validator` and
`plugin-dev:skill-reviewer` over a target plugin, providing structured quality gates without
requiring the full atlas orchestration path.
(`plugins/atlas/skills/atlas-validate.md`)

### Reliability guidance added (path verification, ToolSearch-before-deferred, timeout+retry)

Grounded in error telemetry (claude-mem obs #14075): path/file-not-found errors account for
approximately 56% of all atlas session errors; timeouts are second; InputValidationError
accounts for approximately 6,800 occurrences. Three mitigations documented:

- **Path-exists verification** -- agents must confirm a path exists before using it as an
  argument to any tool.
- **ToolSearch before deferred/MCP tool calls** -- any tool whose schema is not loaded (deferred
  in the harness) requires a `ToolSearch` call before invocation; calling without the schema
  produces `InputValidationError`.
- **Timeout and retry** -- long-running tool calls should set explicit timeouts and retry once
  on transient failure before escalating.

Added to:
(`plugins/atlas/references/verification-and-grounding.md`,
`plugins/atlas/references/subagent-kit.md`,
`plugins/atlas/agents/explorer.md`,
`plugins/atlas/agents/implementer.md`)

### Phase 3 -- finance connectors wired, productivity/nudge made standalone, ASCII normalization complete (shipped 2026-06-22)

#### finance plugin: pax8 + pandadoc connectors wired

`plugins/finance/.mcp.json` created with two remote connector entries. Pax8 uses
`https://mcp.pax8.com/v1/mcp` with an `x-pax8-mcp-token` header; pandadoc uses
`https://developers.pandadoc.com/mcp` with an `Authorization: API-Key` header; both
transport via the `npx mcp-remote` stdio pattern.

`plugins/finance/.claude-plugin/plugin.json` updated: `"mcpServers": "./.mcp.json"`
added; `userConfig` block declares `pax8_mcp_token` and `pandadoc_api_key` (both
marked sensitive); version bumped 1.3.0 -> 1.4.0; pax8 and pandadoc keywords added.
Finance README and CONNECTORS documentation updated.

Verified: userConfig keys match the `${user_config.*}` references in `.mcp.json`
exactly; both JSON files are valid.

- `plugins/finance/.mcp.json` (created)
- `plugins/finance/.claude-plugin/plugin.json` (version 1.3.0 -> 1.4.0)

Remaining caveat: the Ramp connector is NOT wired. Ramp has no documented public MCP
endpoint. The `ramp-*` skills remain available as API-pattern references only. Will
wire once Ramp publishes an official MCP endpoint.

#### productivity/nudge made standalone (macOS launchd dependency removed)

`plugins/productivity/commands/nudge.md` rewritten to remove the macOS launchd/plist
dependency. Install now scaffolds `~/.nudge` state and documents portable scheduler
options (cron, systemd, Task Scheduler). kick/eval/status subcommands run on demand
with no background daemon required. The command is now OS-agnostic.

- `plugins/productivity/commands/nudge.md`

#### ASCII normalization complete across all 12 plugins

All 12 plugins plus `plugins/_templates/` and `plugins/CLAUDE.md` normalized to pure
ASCII. Transformations applied: em/en dashes -> "-", arrows -> "->", box-drawing
characters -> "+", "-", "|", status emoji -> bracketed labels (e.g. "[PASS]"),
math symbols -> "<=", ">=", "+", "-", "x". Final scan confirms 0 non-ASCII codepoints
across all `plugins/**/*.md`.

- `plugins/_templates/` (all markdown files)
- `plugins/CLAUDE.md`
- All 12 plugin clusters (normalized in place)

#### Verification summary (2026-06-22 Phase 3)

- 362 frontmatter files parsed with PyYAML, 0 failures. Corruption class remains
  fully closed.
- 0 non-ASCII codepoints across all `plugins/**/*.md`.
- `plugins/finance/.mcp.json` and `plugins/finance/.claude-plugin/plugin.json` valid
  JSON; userConfig keys match `.mcp.json` `${user_config.*}` references exactly.
- `marketplace.json` lists 12 plugins matching disk.

---

### Phase 2 -- marketplace-wide hygiene (shipped 2026-06-22)

Validated all 12 marketplace plugins; corrected frontmatter corruptions and non-ASCII
characters across four plugin clusters; repaired stale references in root README.md and
plugin READMEs; re-verified 362 frontmatter files parse cleanly (0 failures).

- **Full plugin validation pass**: ran `plugin-dev:plugin-validator` across all 12 non-atlas
  marketplace plugins. `marketplace.json` matches disk exactly (12/12). The `.env.template`
  gap from obs #13987 was already resolved prior to this phase; all 10 connectors' vars
  are present. No new structural gaps found.
- **YAML frontmatter critical fixes (2 files)**: unquoted `description` values containing
  an internal colon-space sequence caused PyYAML parse failures. Fixed by wrapping in double
  quotes.
  (`plugins/finance/skills/ramp-api-patterns/SKILL.md`,
  `plugins/engineering/skills/dead-code-cleanup/SKILL.md`)
- **Non-ASCII frontmatter fixes (12 files)**: em dashes and right-arrow characters inside
  YAML frontmatter blocks replaced with ASCII equivalents across four plugin clusters:
  hr-payroll, finance, engineering, data. All 12 files now pass PyYAML parse.
- **Root README.md stale references fixed**: removed all remaining `orchestrate` plugin
  references; corrected broken link `plugins/orchestrate` -> `plugins/atlas`; updated
  counts to 15 launchers and 18 subagents.
  (`README.md`)
- **plugins/it-operations/README.md name fix**: updated old "operations" plugin name to
  current name.
  (`plugins/it-operations/README.md`)
- **Leaked personal path removed**: a local filesystem path was removed from the install
  command in `plugins/productivity/commands/nudge.md`.
  (`plugins/productivity/commands/nudge.md`)
- **Re-verification**: 362 frontmatter files across all plugins re-parsed with PyYAML; 0
  failures. This closes the claude-mem obs #13947 corruption class.

---

## 2026-06-09 -- Shared response-quality layer, marketplace, skills consolidation

### Shared response-quality layer (mcp_servers/_shared/)

All 10 MCP servers adopted a shared response-quality layer shipped in `mcp_servers/_shared/`. Three modules:

- **response-shaper** -- list/get tools now default to compact summaries. Callers can pass `fields=[...]` to select
  specific fields or `full=true` to get the raw vendor payload. This eliminated the ConnectWise
  context-flooding defect: a single `cw_list_tickets` response shrank from 158,777 bytes to 5,960 bytes
  (green vs. red in the harness) without losing any information the agent needs for triage.
- **error-envelope** -- all tool errors now return a structured object
  `{error:{code, message, detail, hint}}` instead of raw exception strings. The `hint` field names
  the env var to set, the endpoint to enable, or the vendor doc page to consult.
- **base-url** -- each server hardcodes its vendor's documented default base URL. The corresponding
  `<VENDOR>_BASE_URL` env var is optional -- missing/empty resolves to the default with no warning
  and no error. Manifest `user_config` entries updated to `"required": false`.

### ThreatLocker default base URL corrected

Default corrected from the old shard URL to `https://portalapi.g.threatlocker.com/portalapi`.
The `.env.template` comment and manifest description updated to match.

### Blumira auth surface expanded

`blumira-mcp` manifest now accepts `BLUMIRA_CLIENT_ID` / `BLUMIRA_CLIENT_SECRET` / `BLUMIRA_BASE_URL`
in addition to the original `BLUMIRA_JWT_TOKEN`. Default base URL is `https://api.blumira.com/public-api/v1`.

### Pack-script transitive-dependency filter

All 10 server `scripts/pack-mcpb.js` wrappers and `_shared/pack-mcpb.js` gained a filter that
prevents nested transitive dependencies of `file:`-linked `mcp_node` libraries from poisoning
the bundle's `node_modules`. Bundles are now smaller and reproducible across machines.

### Manifest version bumps

All 10 server `manifest.json` files were version-bumped to reflect the response-quality surface change.
Current versions: auvik 0.4.0, blumira 1.1.0, cipp 0.2.0, connectwise-manage 0.1.0,
kaseya-spanning-backup 1.1.0, knowbe4 1.1.0, ninjaone 1.6.0, paylocity 0.1.1,
threatlocker 1.2.0, vanta 0.2.0.

### Status tools boot without credentials

Every server's `<vendor>_status` tool now boots and returns a structured status report even when
credentials are absent. The report names which env vars are missing and which endpoints to configure.

### Verified tool counts (2026-06-09)

auvik 39, blumira 30, cipp 43, connectwise 52, kaseya-spanning 14, knowbe4 30,
ninjaone 26, paylocity 16, threatlocker 17, vanta 28.

### Plugin marketplace (26 plugins + minutes)

`.claude-plugin/marketplace.json` created at the repo root, listing 26 plugins with name, source
path, description, category, and keywords. The `plugins/minutes` plugin (contains a nested Rust
application) is excluded from marketplace auto-install and documented separately.

All plugin `plugin.json` manifests normalized to a consistent structure.

### Skills consolidated 25 -> 13

The `skills/` directory was pruned from 25 skills to 13. New skills added: `msoffice-docs`,
`database-optimization`, `security-audit`. Skills merged into survivors: `codeql` and
`pytest-coverage` -> `security-audit`; `prompt-optimizer` and `self-improving` ->
`orchestrate` (as referenced sub-patterns). Remaining retirements had overlapping scope
with the 13 survivors.

Final 13: `az-cost-optimize`, `azure-deployment-preflight`, `cloud-design-patterns`,
`codebase-brain`, `database-optimization`, `entra-agent-user`, `graphify`, `msgraph-sdk`,
`msoffice-docs`, `orchestrate`, `scrapling-official`, `security-audit`, `webapp-testing`.

---

## 2026-06-02 -- Prompt-optimizer hook

- `UserPromptSubmit` hook wired in `always` mode, routing non-trivial prompts through local
  ollama `prompt-optimizer:latest` before they reach the main session.
- Two follow-ups deferred: command collision with the existing `/prompt-optimizer` skill, and
  whether `always` mode latency (~25-45s per first turn) warrants switching to `trigger` mode.

---
