// Phase ledger reader for the Atlas mod (spec docs/plans/2026-12-21-phase-gates.md section 7): pure logic over FsLike.
import type { FsLike } from '../contract';

export interface LedgerView {
  /** The phase the status surfaces show; undefined when there is no usable ledger. */
  display?: string;
}

/** The session id becomes a file name, so it is sanitized as atlas_phase.py and the prompt hook do (word characters, dot, dash). */
const safe = (sid: string): string => sid.replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 128);
const PHASES = new Set(['research', 'theory', 'test', 'validate', 'implement', 'verify', 'done', 'blocked']);

/** Maps a parsed ledger document to the phase the surfaces show. `docs` is a ledger phase with no header id; it shows as verify
 * (atlas_phase.display_phase does the same). Set.has is false for a non-string, so no typeof check is needed. */
function viewOf(doc: { display?: unknown; phase?: unknown }): LedgerView {
  const shown = doc.phase === 'docs' ? 'verify' : (doc.display ?? doc.phase);
  return PHASES.has(shown as string) ? { display: shown as string } : {};
}

/** Reads .atlas/.run/phase/<sid>.json. Never throws: a missing or unreadable ledger is `{}`, so the caller falls back to the old phase sources.
 * The signature is not checked here (the HMAC key lives outside the project); the gates group carries the tamper verdict. */
export async function readLedger(fs: FsLike, root: string, sessionId: string): Promise<LedgerView> {
  try {
    const raw = await fs.read(`${root.replace(/\/+$/, '')}/.atlas/.run/phase/${safe(sessionId)}.json`);
    return raw === undefined ? {} : viewOf(JSON.parse(raw));
  } catch {
    return {};
  }
}
