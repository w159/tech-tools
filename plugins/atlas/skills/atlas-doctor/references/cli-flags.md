# atlas_doctor.py CLI flags

Flags of `scripts/atlas_doctor.py` not covered in the phase sections of SKILL.md. Meanings come from the argparse help text.

| Flag | What it does | Access |
|---|---|---|
| `--verbose` | List every check, including the not-applicable ones | read-only |
| `--update-check` | Background probe: record the published plugin version for the boot notice | writes (version record) |
| `--plugin NAME` | Plugin to check (default `atlas`) | read-only |
| `--ledger` | Print the improvement ledger counts and each regressed row's windows | read-only |
| `--note TEXT` | Free-text note stored with `--baseline` | writes (with `--baseline`) |
| `--run-id N` | Run id to attach `--baseline` to (default 0) | writes (with `--baseline`) |
| `--purge` | Purge atlas.db telemetry tables to the row cap, then exit | writes |
| `--purge-cap N` | Row cap for `--purge` (default is the built-in telemetry row cap) | writes (with `--purge`) |
| `--purge-tmp-sessions` | Remove test/benchmark sessions whose transcript is under the OS temp dir, then temp-dir project rows nothing references; dry run unless `--apply` | read-only; writes with `--apply` |
| `--redact-history` | Run the secret/NPI redactor over messages, prompts, tool_calls, session_logs and memory files; dry run with counts unless `--apply` | read-only; writes with `--apply` |
| `--apply` | Makes `--purge-tmp-sessions` delete and `--redact-history` rewrite | writes |
| `--fix` | Repair what the check finds | writes |
