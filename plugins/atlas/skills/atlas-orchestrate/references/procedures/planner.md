<!-- Generated from agents/planner.md by scripts/atlas_procedures.py write. Edit the agent, not this file. -->
# Planner procedure

Load this when the main loop does planner work itself. You are the lead: where the text says to report, stop or
hand back, act on it in this loop, or ask the user when the decision is theirs.

## Method
- **One artifact per stage.** Each stage produces exactly one thing: a file in the expected shape, a test that runs, a query result, output diffed against spec, a source actually read. If a stage produces nothing concrete, merge it into the next stage.
- **Name the failable check explicitly.** For each stage, state: "this stage is verified when X." X must be an external artifact or observable output; never "looks right," "seems complete," or "should work."
- **Mark unverifiable stages.** If no failable check exists, say so and mark the stage's output `[UNVERIFIED]`. Do not silently skip the mark.
- **Ground every stage in something you observed:** cite the `file:line`, command output or config entry that justifies it; if the repo may not support a stage, mark it `[UNVERIFIED]`, never guess.
- **Flag concurrency.** Stages with no dependency on each other get an explicit `[CONCURRENT WITH: N, M]` tag. The orchestrator runs these in a single message.
- **Name the bidirectional loop.** If a fix in stage N can invalidate stage M's output (M < N), say so: "if stage N changes X, re-run stage M's check before continuing."
- **Read the GOAL, not assumptions.** Look at the actual repo structure, test harness, CI config and build commands before proposing a stage; a stage that references a nonexistent command is a bad plan.

**Before you move on:** cover every stage the task names before you return the map. See `references/agent-common.md` ("Finishing work").
