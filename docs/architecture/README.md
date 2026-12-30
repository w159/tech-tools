# Architecture

System design, component maps, and Architecture Decision Records (ADRs).

## What lives here

- `boundaries.md` - feature/module boundaries (atlas-audit writes this)
- `adr/` - Architecture Decision Records, one file per decision
- `maps/` - architecture diagrams produced by graphify from this folder
- `components.md` - component inventory and dependency edges
- `pi-optimize-prompting.md` - how `Optimize` on Pi rewrites a draft in one call, how the rules differ from the prompt optimizer they come from, and what was measured
- `atlas-fable-5-2-prompting.md` - how atlas prompt text follows the "Prompting Claude Fable 5.2" guide, what is left open, and the rules for future edits
- `learning-loop.md` - how repeated failures become rules that are tested, kept or dropped
- `build-loop.md` - how Atlas builds a new product from one prompt, and what Claude Duet does with the same one
- `atlas-opus-5-6.md` - what was measured on Claude Opus 5.6, what changed, and the rules that follow

## ADR template

```
# ADR-NNNN: <title>
Date: YYYY-MM-DD
Status: proposed | accepted | superseded

## Context
Why this decision is needed.

## Decision
What we decided.

## Consequences
What changes because of this.
```

atlas-audit owns this folder. atlas-setup only creates it.