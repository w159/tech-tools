# reader-tier: audit-class explorers on sonnet; fix/medium explorer stays haiku; no read-size hook exists in atlas

- id: reader-tier
- status: verified
- verified_by: lead
- verified_at: 2026-12-09T12:57:57+00:00

## Evidence
- verifier-1cf4: test_atlas_resolve 13 OK new, FAILED(1) on old matrix; resolver audit low -> sonnet

## Reproduction
python3 plugins/atlas/scripts/atlas_resolve.py audit low; cd plugins/atlas/hooks && python3 -m unittest test_atlas_resolve

## Proposed fix
none recorded

## Doc refs
- none

## History
- 2026-12-09T12:56:06+00:00 verified by implementer-d76c: audit-class explorers run on sonnet; fix/medium explorer stays haiku
