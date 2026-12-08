# Solo mode (ATLAS_MODE=solo)

For small direct changes in one-developer repos: `export ATLAS_MODE=solo` (case-insensitive) before a run whose work you are doing yourself on the main thread. Unset (or any other value) leaves every gate unchanged.

**Relaxes** (completion_gate only):

- **(m) delegation mandate**: direct main-thread changes to **at most 5 non-docs source files** are acknowledged instead of demanded into an implementer dispatch. Another block states `(m) solo mode: direct changes acknowledged for <N> files; verifier still required for shipped work`. Six or more files fall back to the normal (m) block.
- **(g) verifier coverage**: one real test-runner command executed during the run (pytest, vitest, cargo test, ... - the same detection the stamped-entry credit uses) pairs one unpaired implementer without a stamped findings entry. A stamp with no executed test, or no check, still blocks; one test run covers one implementer.

**Not relaxed**: the spec gate, (a) evidence and (b) the verified finding, and every other letter. Solo removes the dispatch ceremony, not the proof of work; list in `references/laws-and-gates.md` (Solo mode).
