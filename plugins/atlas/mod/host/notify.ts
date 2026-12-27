// What the person may miss while they look elsewhere: a note a worker wrote to them. Everything else the card says. Also
// the next step as the prompt's suggestion, and one sound as the work moves to its next phase (the atlas_mod_sound option).
import type { EngineInterface } from 'claude-code';
import { clip } from '../ui/line';
import { plain } from '../ui/words';
import { feed } from './feed';

const seen = { notes: -1, phase: undefined as string | undefined };
/** A new session: what is on the board already is not news. */
export const resetNotices = (): void => void Object.assign(seen, { notes: -1, phase: undefined });

export function notify($: EngineInterface, sound: boolean): void {
  const raw = feed.interactive ? feed.session?.raw() : undefined;
  if (!raw) return;
  const mine = (raw.notes ?? []).filter((n) => /^human$/i.test(n.to ?? ''));
  const fresh = seen.notes < 0 ? [] : mine.filter((n) => n.at > seen.notes);
  seen.notes = Math.max(0, seen.notes, ...mine.map((n) => n.at));
  // The host's toast is 40 cells wide and wraps what is longer in the middle of a word.
  if (fresh.length) $.ui.toast(clip(`${fresh.at(-1)!.from}: ${plain(fresh.at(-1)!.text)}`, 40), { timeoutMs: 6000 });
  const moved = raw.phase !== undefined && seen.phase !== undefined && raw.phase !== seen.phase;
  seen.phase = raw.phase ?? seen.phase;
  if (moved && sound) void $.audio.play({ asset: 'mod/advance.wav' }).catch(() => undefined);
  const step = raw.working || raw.question ? undefined : raw.todos.find((t) => t.status === 'in_progress');
  if (step) void $.prompt.suggest({ text: `${raw.phase ?? 'next'}: ${plain(String(step.content).replace(/^\[[a-z]+\]\s*/, ''))}` }).catch(() => undefined);
}
