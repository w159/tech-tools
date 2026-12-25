# Scoping the question

Required read before the go-ahead message, in every run.

## Getting the question

Accept a prompt, a brainstorm path, a plan path, or an empty invoke. An empty invoke still uses this session: if the conversation already names what to try, start from that. Ask only when you cannot tell. If you are inferring from messy history, say what you inferred - do not silently guess.

A run in a repo is about that product unless the user says otherwise. Read the conversation and any supplied brainstorm or plan. If the repo still has to be checked, do the `atlas:explorer` step here with a bounded GOAL/DELIVERABLE/STOP-CONDITIONS brief (per `plugins/atlas/skills/atlas-orchestrate/references/subagent-kit.md`) rather than judging first how big the search is - you cannot tell until you are in it. Ask the explorer for exactly what the question touches - the page, component, or flow you will recreate - with its file paths, what it does today, and the constraints on it. Do not scan the tree yourself and do not let the explorer scan it either; a targeted read of the touched surface is the deliverable.

Before building, you need the product surface, the question, and any hard constraints (must keep, must not change). You do not need the user to have named how it should work or feel - that is this skill's job. If the surface or the constraints are missing, ask for those. Do not ask them to invent the answer in chat.

Name the parts that can only be settled against a real artifact, or take the user's named question. Start with the question that would be most expensive to get wrong. Combine parts in one prototype when the question is how they work together.

If a supplied brainstorm or plan already records a settled visual-probe decision for this question (a display-only sketch the user already judged), do not rebuild that question.

## Narrow vs wide

Classify the question before you build.

- **Narrow** - a specific detail with a small similar set (this control vs that control, this placement, this transition). Put two or three close variants on one surface. Do not invent a wildly different mechanism.
- **Wide** - the space is open (make this more fun to use, explore how this could work). Diverge first: name three to five distinct avenues - different mechanisms, not tweaks of one idea. Give each a plain line about what the user would see or do, not a coined name and a verdict on it. The user picks, or you put a comparable subset on one surface. Then converge against the built ones. Do not start by building one idea as if it were the answer.

If width is unclear, ask once whether this is a close comparison or an open exploration. Do not default to either.

## Size the build

Size the prototype to the uncertainty, not to "small." The ambitious bet, the combination that only makes sense together, and the open space with no mechanism yet all take a bigger build; a separable choice can be decided on its own in something smaller. Do not start with the leftover easy question because it feels cheap. The go-ahead names that split, so this decision is made before it, not after.

Also name the containment mode in the go-ahead (isolated run directory vs scratch worktree vs user-requested overlay - see the containment boundary in `SKILL.md`), so the user knows whether anything will touch the product tree before you build.

## The go-ahead message

Before starting a preview, building must be authorized. A request that already is to prototype this named thing is that authorization after scoping. The go-ahead message is owed when the request is only whether to prototype, or when the split, the containment mode, or an inferred question would surprise them. The point of the message is so they can redirect an expensive build, not so they can read a briefing. Stay high-level: what you will try, why, how it is split, and where the code will live. If you inferred from messy history, say so. Leave a way to name a different question. When the message is owed, wait for proceed or correction. Do not build until building is authorized.

## Between questions

Once they have tried something and decided, work out which questions are still worth building for. A decision often answers a later question too, makes one pointless, or turns up one nobody had thought of. When that list changes, say what changed in the next go-ahead. If what they decide changes what they want to build rather than answering the question you asked, stop and hand back what you learned instead of building for a question they have moved past. Otherwise stay in this skill for it. Do not bounce to brainstorm or plan while a related question still needs an artifact, and do not keep prototyping once they settle.
