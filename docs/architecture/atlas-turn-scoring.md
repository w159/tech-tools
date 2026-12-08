# Atlas turn scoring (removed)

Removed 2026-12-07. Atlas no longer scores turns with a hosted model.

## Why

The scorer sent prompts and assistant replies to a third-party API after a
regex redaction. That redaction could miss names, addresses and unlabeled
account numbers. The firm is regulated under Reg S-P and GLBA, so the owner
removed the feature rather than harden it.

## What was removed

- `scripts/turn_scoring.py` and `scripts/typesafe_client.py`.
- The detached scorer spawn at SessionEnd in `hooks/ingest_session.py`.
- The environment knobs for the scorer (scoring toggle, model, call cap,
  endpoint URL and API key) and the "Turn scoring" settings group.
- `scripts/atlas_curator.py` and its boot call. It archived `atlas-auto`
  skills, and nothing in atlas creates those.
- The `typesafe-scoring` and `turn_quality` checks in `atlas_doctor.py`. The
  doctor has no model-scoring miner.

## What stays

- The loopback `systemone` wire protocol in `hooks/prompt_decision.py`, which
  talks only to the configured local decision endpoint
  (`ATLAS_DECISION_PROTOCOL`, see the reference page).
- The `turn_scores` table is not written by atlas any more. Existing rows age
  out under `ATLAS_DB_RETENTION_DAYS`.
