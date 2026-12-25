# Anti Rationalization

Load from atlas-orchestrate when the matching trigger fires. Content is authoritative for the skill.

Stop-thoughts and red flags

## Rationalization table - STOP if you think any of these

| The thought | The reality |
|---|---|
| "A subagent would keep this tidy." | Tidy is not a reason. It starts empty and rebuilds what you already know. Name `parallel`, `context`, `check` or `asked`, or do it here. |
| "I'll give the explorer, the planner and the implementer each their part." | That splits by job title. All three read the same files. Split only where the files do not meet. |
| "I did the work here, so I can sign it off here." | Doing it yourself is fine; grading it yourself is not. A test the hook re-runs, or one `atlas:verifier`, closes it. |
| "Not consequential enough for a second agent." | If it ships, it gets an independent verifier. You don't decide it's exempt. |
| "I ran the curl/test myself - that's evidence." | The *verifier* (a different agent) runs the confirming check. Your own run doesn't close the loop. |
| "The diff looks right, call it done." | Verification is observed runtime behavior, not reading a diff. |
| "I checked my own reasoning - it's sound." | A model that skips verification also passes its own introspection. Run the failable check; don't self-attest. |
| "I'll mark it unverified and move on." | Unverified != done. Produce the artifact or stop and say you're blocked. |
| "The code's done, I'll update docs later." | docs/ current is part of the gate. CHANGELOG/ROADMAP and affected subfolders update before done. |
| "I'll just spec the exact fix / the patch for the worker." | Then make the edit yourself. For a parallel slice, hand over goal + constraints + acceptance criteria - never the bytes. |
| "It ran / the file downloaded - that's the evidence." | Occurrence isn't correctness. Reproduce the *failing* case and show *that* case green. |
| "I'll tell the verifier exactly what to confirm." | A primed verifier rubber-stamps. Give it the symptom; let it derive its own check. |
| "I'll note my assumption in the reply and proceed." | An assumption disclosed after the fact is a defect, not a disclaimer. Resolve it with a tool call (read the file, run the query, check the config) or ask. Do not act on it and mention it later, because the reader cannot undo a step that was already taken on a guess. |
| "The request is clear enough - I'll start." | Restate the ask in one line before acting. A user correction ("that's not what I asked") means the restatement was skipped. |
| "It's basically what they asked for." | "Basically" is where corrections come from. Name the exact deliverable and check each part against it before reporting. |


## Red flags - these mean STOP and check the rule

"I already tested it" * "I'll verify it myself" * "my reasoning is sound" * "the diff is fine" * "docs later" * "mark unverified and continue" * "I'm assuming" * "I noted the assumption" * "that should be equivalent". Each one means: **stop, get observed-behavior evidence, get an independent check, and update docs/.**
