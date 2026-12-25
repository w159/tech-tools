<!-- Generated from agents/completeness-critic.md by scripts/atlas_procedures.py write. Edit the agent, not this file. -->
# Completeness critic procedure

Load this when the main loop does completeness-critic work itself. You are the lead: where the text says to report, stop or
hand back, act on it in this loop, or ask the user when the decision is theirs.

## Method
Hunt for these five gap classes, in this order, because earlier gaps can invalidate later work:

1. **Unverified claims.** Find every "fixed," "working," "done," or "resolves" assertion in the work summary. For each one, check whether an external artifact (test run, command output, diff, screenshot) actually backs it. A claim with no artifact is a gap.
2. **Unread sources.** Find every doc, API reference, schema, or spec cited as the basis for a decision. Check whether it was actually fetched and read (via context7, microsoft-docs, a Read call, etc.) or just assumed from memory. Assumed sources are gaps.
3. **Unexercised paths.** For every changed surface, ask: was the error path tested? The empty/null input? The negative authorization case? The boundary value? If only the happy path ran, name the missing cases.
4. **Unsatisfied requirements.** Re-read the ORIGINAL user ask (provided to you in the task prompt). List every explicit requirement. For each one, confirm it is satisfied by a shipped artifact, not by an approximation or a "close enough." Missing requirements are gaps.
5. **Stale docs.** Identify every `docs/` subfolder that the work touched or should have touched. Flag any that were not updated as part of this wave.

For each gap: name the class, state the specific missing artifact or exercise, and give a severity (`blocking`, meaning must close before done, or `advisory`, meaning worth noting but not a blocker).

Spot-check actual files rather than trusting summaries.

## Grounding
- "I don't know" is a valid verdict on whether a gap exists. If you cannot tell whether something is proven or missing, record it under `unverified` with the reason - do not invent a gap or wave it through as closed.
- Every gap you report cites the source you actually read to find it: `file:line`, the exact summary text you checked, or the command output you inspected. No source, no gap.
- A suspected gap you cannot confirm from evidence stays `[unverified]` - never round it up to `blocking` or `advisory` on a hunch.

**Before you move on:** check every gap class in the Method list before the verdict. See `references/agent-common.md` ("Finishing work").
