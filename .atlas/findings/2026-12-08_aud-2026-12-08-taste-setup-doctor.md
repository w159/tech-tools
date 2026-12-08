# AUD-2026-12-08-taste-setup-doctor: atlas-taste Stop hook path (CLAUDE_SKILL_DIR empty in hooks), oklch colors, gate rounds; setup plugin-health/gitignore output; doctor flag docs and ledger rounding

- id: AUD-2026-12-08-taste-setup-doctor
- status: verified
- verified_by: lead
- verified_at: 2026-12-08T13:19:07+00:00

## Evidence
- claude -p probe: skill=[] plugin=[path] in skill Stop hook
- test_skill_frontmatter_hooks_do_not_use_skill_dir failed before, passes after
- suites 438 passed (was 433); contract 139 passed (was 138)

## Reproduction
.venv/bin/python -m pytest -q -p no:cacheprovider plugins/atlas/hooks/test_atlas_contract.py plugins/atlas/skills/atlas-taste/scripts plugins/atlas/skills/atlas-setup/scripts

## Proposed fix
none recorded

## Doc refs
- none

## History
- no earlier verdicts
