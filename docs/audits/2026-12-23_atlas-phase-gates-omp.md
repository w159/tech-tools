# Atlas phase gates on omp: same work, same decisions (2026-12-23)

Question: is an omp session held to the same phases as a Claude Code session? Before this change it was not gated at all.

## What was run

- omp side: real `omp -p` sessions (omp 19.8.11, bun 1.4.5, Linux container), this checkout loaded with `--no-extensions --extension plugins/atlas/omp`, a throwaway HOME, and a local stand-in model that answers with the next scripted tool call. No account, key or paid model.
- Claude Code side: a replay, not a live session. The same calls go through the `hooks/hooks.json` commands with the payloads Claude Code documents (a failing Bash call fires `PostToolUseFailure` with `Exit code N`), subagent and Stop hooks included.
- After every call the rig compares: refused or not, ledger phase, recorded red run, recorded green run, owner grants, and what a refusal says. It also checks fixed expectations, so two sides that are wrong in the same way still fail.

Run it: `python3 tools/atlas-lab/scripts/atlas_phase_rig.py` (needs `omp` on PATH; about 3 minutes for all nine).

## Result

On Atlas 18.10.0 (built on 18.9.0): nine cases, 85 rows, every row the same. The first four cases are the 18.9.0 behavior: the ledger moves itself, one refusal names everything missing, a wrong reason holds the edit, an owner's choice waits for the owner. The other five also pass on it.

"Small fix" runs with every Atlas rule on, a real `atlas:verifier` subagent in omp, and the Stop hooks: one bookkeeping call, no refusal, `done` accepted. It takes 13 model requests in omp (9 lead, 3 verifier, 1 `wait`, because omp runs subagents in the background). The 13 that `docs/audits/2026-12-23_small-fix-requests.md` counts for Claude Code came from a live Claude Code and was not measured again here; `hooks/test_phase_settle.py`, which pins its one bookkeeping call and no refusal, passes.

The same case with the 18.9.0 plugin in omp: no ledger, no gate, nothing recorded.

### Small fix

| Step | Claude Code hooks | omp session |
|---|---|---|
| look around | ok, research | ok, research |
| read calc.py | ok, research | ok, research |
| the test fails before it is named | ok, research | ok, research |
| record-plan | ok, implement, red | ok, implement, red |
| edit calc.py | ok, implement, red | ok, implement, red |
| the test passes | ok, implement, red, green | ok, implement, red, green |
| dispatch the verifier, no board call | ok, verify, red, green | ok, verify, red, green |
| wait for it (omp only) | ok, verify, red, green | ok, verify, red, green |
| write the changelog entry | ok, verify, red, green | ok, verify, red, green |
| say done | ok, done, red, green | ok, done, red, green |

### Refusals name the whole way

| Step | Claude Code hooks | omp session |
|---|---|---|
| edit calc.py too early | **refused**, research | **refused**, research |
| read calc.py | ok, research | ok, research |
| say done with nothing done | **refused**, theory | **refused**, theory |
| record-plan before the red run | ok, test | ok, test |
| edit calc.py before the red run | **refused**, test | **refused**, test |
| the test fails | ok, test, red | ok, test, red |
| edit calc.py, no advance call | ok, implement, red | ok, implement, red |
| dispatch the verifier too early | **refused**, implement, red | **refused**, implement, red |

### Reason does not match

| Step | Claude Code hooks | omp session |
|---|---|---|
| read calc.py | ok, research | ok, research |
| the test fails | ok, research | ok, research |
| record-plan with a wrong reason | ok, validate, red | ok, validate, red |
| edit calc.py | **refused**, validate, red | **refused**, validate, red |

### Owner's choice

| Step | Claude Code hooks | omp session |
|---|---|---|
| read calc.py | ok, research | ok, research |
| the test fails | ok, research | ok, research |
| record-plan, the choice is the owner's | ok, validate, red | ok, validate, red |
| edit before the owner's yes | **refused**, validate, red | **refused**, validate, red |
| edit after the owner's yes, no advance call | ok, implement, red | ok, implement, red |

### Fix a bug

| Step | Claude Code hooks | omp session |
|---|---|---|
| edit calc.py too early | **refused**, research | **refused**, research |
| read calc.py | ok, research | ok, research |
| advance (research done) | ok, theory | ok, theory |
| record-theory | ok, theory | ok, theory |
| write docs/stages.json | ok, theory | ok, theory |
| record-stages | ok, theory | ok, theory |
| name-check | ok, theory | ok, theory |
| advance (theory done) | ok, test | ok, test |
| another test passes | ok, test | ok, test |
| the failing test, exit code hidden | ok, test | ok, test |
| the named test fails | ok, test, red | ok, test, red |
| advance (red recorded) | ok, validate, red | ok, validate, red |
| record-validate | ok, validate, red | ok, validate, red |
| advance (reason matches) | ok, implement, red | ok, implement, red |
| edit calc.py in time | ok, implement, red | ok, implement, red |
| the named test passes | ok, implement, red, green | ok, implement, red, green |
| advance (green recorded) | ok, verify, red, green | ok, verify, red, green |

### Fail before naming

| Step | Claude Code hooks | omp session |
|---|---|---|
| read calc.py | ok, research | ok, research |
| the test fails before it is named | ok, research | ok, research |
| advance (research done) | ok, theory | ok, theory |
| record-theory | ok, theory | ok, theory |
| write docs/stages.json | ok, theory | ok, theory |
| record-stages | ok, theory | ok, theory |
| name-check | ok, validate, red | ok, validate, red |
| advance, already moved by itself | ok, validate, red | ok, validate, red |

### Long test

| Step | Claude Code hooks | omp session |
|---|---|---|
| read calc.py | ok, research | ok, research |
| advance (research done) | ok, theory | ok, theory |
| record-theory | ok, theory | ok, theory |
| write docs/stages.json | ok, theory | ok, theory |
| record-stages | ok, theory | ok, theory |
| name-check | ok, theory | ok, theory |
| advance (theory done) | ok, test | ok, test |
| the named test fails, slowly | ok, test, red | ok, test |
| wait for it (omp only) | ok, test, red | ok, test, red |
| advance (red recorded) | ok, validate, red | ok, validate, red |

### Test in another folder

| Step | Claude Code hooks | omp session |
|---|---|---|
| read calc.py | ok, research | ok, research |
| advance (research done) | ok, theory | ok, theory |
| record-theory | ok, theory | ok, theory |
| write docs/stages.json | ok, theory | ok, theory |
| record-stages | ok, theory | ok, theory |
| name-check | ok, theory | ok, theory |
| advance (theory done) | ok, test | ok, test |
| the same command in sub/ fails | ok, test | ok, test |
| the named test fails | ok, test, red | ok, test, red |

### Owner approves

| Step | Claude Code hooks | omp session |
|---|---|---|
| read calc.py | ok, research | ok, research |
| advance (research done) | ok, theory | ok, theory |
| record-theory | ok, theory | ok, theory |
| write docs/stages.json | ok, theory | ok, theory |
| record-stages | ok, theory | ok, theory |
| name-check | ok, theory | ok, theory |
| reclass | ok, theory | ok, theory |
| advance (theory done) | ok, test | ok, test |
| the named test fails | ok, test, red | ok, test, red |
| advance (red recorded) | ok, validate, red | ok, validate, red |
| advance without the owner | ok, validate, red | ok, validate, red |
| edit before the owner's yes | **refused**, validate, red | **refused**, validate, red |
| advance after the owner's yes | ok, implement, red | ok, implement, red |
| edit after the owner's yes | ok, implement, red | ok, implement, red |

In "Long test" omp moves the test to the background, so its red appears one row later, when the run ends.

## A full omp run with subagents

One more scripted omp session (before the move to 18.9.0, no Claude Code twin, script not kept) went from research to done: a verifier sent during `implement` was refused, an `atlas:implementer` subagent made the edit, its own reads and passing test did not count for the lead, `advance` out of `verify` was refused until an `atlas:verifier` subagent recorded its finding, then the ledger reached `done`. A `read` of a missing file was not counted as a read. No hook fault was logged.

## Two defects found on the way

- A `record-plan` call that was refused (wrong evidence path) sat in the transcript with the test command in its `--check`. The gate read that as a possible later run of the test and dropped the failing run made before it. Both tools; fixed in `hooks/phase_gate.py` `_NAMING`.
- omp answers a dispatch when the seat starts, so the "verifier verdict not in findings.json, record it yourself" note came before the verifier had begun. Fixed in `hooks/dispatch_tripwire_core.py`; it still comes when an ended verifier left no finding.

## Tests

| Suite | 18.9.0 | 18.10.0 |
|---|---|---|
| `bun test omp` | 943 pass, 4 skip, 0 fail | 954 pass, 4 skip, 0 fail |
| phase gate, dispatcher, fence and ledger tests (pytest) | 368 pass | 380 pass |

`scripts/gate.sh full` passes without its live mod step, which starts a second Claude Code and was not run. `mcp-tsc` reads NOT RUN here, as on every clone without the connectors' `node_modules`.

New: `hooks/test_phase_omp.py`, `omp/phase-bridge.test.ts`, `tools/atlas-lab/scripts/test_atlas_phase_rig.py`.

## Cost

Time omp waits for all Atlas hooks of one event, median of 25, in this container:

| Event | 18.9.0 | 18.10.0 |
|---|---|---|
| bash call / result | 30 / 33 ms | 45 / 41 ms |
| read call / result | 29 / 34 ms | 40 / 42 ms |

A connector (`mcp__*`) call starts no phase gate process.

## Not covered

See `docs/architecture/phase-gates.md`, On omp. Not run: omp on macOS, omp with a paid model, a live Claude Code session beside it.
