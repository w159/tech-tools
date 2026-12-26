// Atlas loops in Claude Code: /atlas-loop, its chips and the turns of its rounds, on the engine Pi and omp use too. Its own
// /loop and /goal stay as they are. A round is submitted as a message of the atlas plugin.
import type { EngineInterface } from 'claude-code';
import { headOf, LoopDriver, roundOf, STEP_TIMEOUT_MS } from '../ui/loop-driver';
import { fileId } from '../ui/sources';
import { feed, refresh } from './feed';

let driver: LoopDriver | null = null;
let turnId: string | undefined;

/** One line for the transcript; hooks/prompt_optimizer.py puts the rest of a round's brief behind it, for the model. */
async function submit($: EngineInterface, text: string, consent?: string): Promise<void> {
  const { drop } = await $.prompt.submit({ text: headOf(text), ...(consent ? { consent } : {}) });
  if (drop !== undefined) throw new Error(drop);
}
/** A session opened. The loop of the one before it is paused. */
export async function openLoop($: EngineInterface): Promise<void> {
  const before = driver;
  driver = null;
  await before?.close();
  const session = feed.session;
  if (!session || !feed.interactive) return;
  const [id, cwd] = [feed.id, await $.session.cwd()];
  driver = new LoopDriver({
    run: async (verb, args) => (await $.process.run(['python3', `${$.plugin.root}/scripts/atlas_rounds.py`, verb, '--root', cwd, '--session', id, ...args], { timeoutMs: STEP_TIMEOUT_MS })).stdout,
    any: () => $.fs.exists(`${session.root}/.atlas/.run/loops/${fileId(id)}.json`).catch(() => false),
    after: (ms, then) => $.clock.after(ms, then),
    now: () => $.clock.now(),
    idle: () => !session.live,
    abort: () => (turnId === undefined ? undefined : $.turn.abort({ turnId }).catch(() => undefined)),
    changed: () => void refresh($).catch(() => undefined),
    send: (text) => submit($, text),
  });
  await driver.open();
}
export async function closeLoop(): Promise<void> {
  await driver?.close();
  driver = null;
}
/** After Esc the host takes no prompt from a plugin until the person acts: a pressed Resume or a typed command is that act, and only the `$` of its hook can say so, while it runs. */
export async function loopCommand($: EngineInterface, raw: string): Promise<string> {
  return driver ? driver.command(raw, (text) => submit($, text, 'Asked for the Atlas loop to go on')) : 'atlas: loops need an interactive session with the Atlas mod on';
}
/** A turn starts with this text. */
export function loopTurn(id: string, text: string): void {
  turnId = id;
  const round = roundOf(text); // a plugin's own submit does not come past its own `prompt.submit` hook
  if (!round) return;
  feed.session?.prompt(round.task);
  driver?.began();
}
export const loopSettled = (how: { reply?: string; aborted?: boolean; error?: string }): void => {
  turnId = undefined;
  void driver?.settled(how);
};
