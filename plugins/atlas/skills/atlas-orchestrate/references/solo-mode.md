# Solo mode (ATLAS_MODE=solo)

The main loop is the default since Atlas 19, so solo adds one thing to it. `export ATLAS_MODE=solo` (case-insensitive) before the run.

**Relaxes** (completion_gate only):

- **(g) verifier coverage**: one real test-runner command executed during the run (pytest, vitest, cargo test, ... - the same detection the stamped-entry credit uses) pairs one unpaired implementer without a stamped findings entry. A stamp with no executed test, or no check, still blocks; one test run covers one implementer.
- **(m) unchecked change**: direct main-thread changes to **at most 5 non-docs source files** are acknowledged. Another block states `(m) solo mode: direct changes acknowledged for <N> files; verifier still required for shipped work`. Six or more files fall back to the normal (m) check, which a green test run clears.

**Not relaxed**: the spec gate, (a) evidence and (b) the verified finding, and every other letter; list in `references/laws-and-gates.md` (Solo mode).
