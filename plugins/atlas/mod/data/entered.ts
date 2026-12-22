// entered.ts: the one record of the rail steps a run was actually in (R2, round 5). The band records it on every render (it always draws, pane open or not),
// with the run state it shows; the side panel reads the band's record, and records its own only where no band does (omp, fixtures). So the band's `done 1/6`
// and the panel's rail light the same steps. Per channel; it starts over when a finished or idle run starts working again.
const entered = new Map<string, string[]>();
const lastKind = new Map<string, string>();
const banded = new Set<string>();

/** Forget every record (tests, a session reset). */
export const forgetEntered = (): void => { entered.clear(); lastKind.clear(); banded.clear(); };

/** Record the lit step `phase` for the run state `kind` and return the steps entered so far, in the order the run entered them. `by` names the
 * recorder: once the band records a channel, only the band moves its record. An idle render never enters a step. */
export function recordEntered(key: string, ids: readonly string[], phase: string, kind: string | undefined, by: 'band' | 'panel' = 'panel'): string[] {
  if (by === 'band') banded.add(key);
  else if (banded.has(key)) return [...(entered.get(key) ?? [])];
  const prev = lastKind.get(key);
  if ((prev === 'done' || prev === 'idle') && kind === 'working') entered.delete(key);
  if (kind) lastKind.set(key, kind);
  const seen = entered.get(key) ?? [];
  entered.set(key, seen);
  if (kind !== 'idle' && ids.includes(phase) && !seen.includes(phase)) seen.push(phase);
  return [...seen];
}

/** The steps the run entered, as last recorded; undefined when nothing recorded this channel. */
export const enteredFor = (key: string): string[] | undefined => (entered.has(key) ? [...entered.get(key)!] : undefined);
