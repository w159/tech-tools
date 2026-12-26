// The host's side of a loop, the same for Pi, omp and Claude Code. scripts/atlas_rounds.py decides every step (which round,
// whether the check passes, when to stop) and keeps the state; this reports how a turn ended, sends the round the script
// hands out, and waits out the interval of a timed loop. A round is a message of Atlas, never words of the person, so
// nothing in it counts as their approval. No host API here.
import { questionOf } from './sources';

export const LOOP = 'atlas-loop';
export const LOOP_HELP = "Work in rounds until a command proves it done: /atlas-loop --until 'bun test' fix the failing tests, or /atlas-loop every 5m --until '<check>' <task>. pause, resume, stop; nothing for the state";
/** The check may take nine and a half minutes (atlas_rounds.py CHECK_TIMEOUT); Claude Code ends any command at ten. */
export const STEP_TIMEOUT_MS = 600_000;
/** A round that was sent reaches the model within this time, or the loop pauses and says so. */
const START_MS = 30_000;
const LONGEST_WAIT = 2 ** 31 - 1;

interface State { status: string; task: string; round: number; max: number }
interface Answer { error?: string; say?: string; ask?: string; loop?: State | null; do?: 'round' | 'wait' | 'none'; prompt?: string; at?: number }
/** What a message is about: a round, or the turn that works out the check. */
export interface Round { task: string; n?: number; max?: number }
type Send = (text: string) => unknown;
export interface LoopHost {
  /** Runs atlas_rounds.py for this session with these arguments; its output. */
  run(verb: string, args: string[]): Promise<string>;
  /** The session has a state file. Without one there is no loop, and no end of a turn costs a process. */
  any(): boolean | Promise<boolean>;
  after(ms: number, then: () => void): { cancel(): void };
  now(): number | Promise<number>;
  /** No turn runs. */
  idle(): boolean;
  /** Starts a turn with this message once the session is idle. */
  send: Send;
  /** Stops the turn that runs. */
  abort(): unknown;
  /** The state file changed. */
  changed(): void;
  /** Why no Atlas loop may start here (the host's own loop runs). */
  taken?(): string | undefined;
}

export class LoopDriver {
  readonly #host: LoopHost;
  readonly #runner = `r${Math.random().toString(36).slice(2, 12)}`;
  #timer: { cancel(): void } | undefined;
  /** `sent`: a round is out and has not reached the model. `on`: its turn runs. */
  #round: 'sent' | 'on' | undefined;
  #queue: Promise<unknown> = Promise.resolve();
  #closed = false;

  constructor(host: LoopHost) {
    this.#host = host;
  }
  async #ask(verb: string, ...args: string[]): Promise<Answer> {
    try {
      return JSON.parse(await this.#host.run(verb, args)) as Answer;
    } catch {
      return { error: 'atlas: the loop script gave no answer' };
    }
  }
  /** One step at a time: two ends of a turn never ask twice at once. */
  #next<T>(task: () => Promise<T>): Promise<T> {
    const run = this.#queue.then(task);
    this.#queue = run.catch(() => undefined);
    return run;
  }
  #wait(ms: number, then: () => void): void {
    this.#timer?.cancel();
    this.#timer = this.#host.after(Math.min(LONGEST_WAIT, Math.max(1, ms)), then);
  }
  #step(ended?: string, note = '', act?: Send): Promise<void> {
    return this.#next(async () => {
      if (this.#closed || !(await this.#host.any())) return;
      this.#timer?.cancel();
      const asked = this.#ask('step', '--runner', this.#runner, ...(ended ? ['--ended', ended] : []), ...(note ? ['--note', note] : []));
      this.#host.changed(); // the card says that it checks
      const out = await asked;
      this.#host.changed();
      if (this.#closed) return;
      // busy when the time comes: the end of that turn asks
      if (out.do === 'wait' && out.at) this.#wait(out.at * 1000 - (await this.#host.now()), () => void (this.#host.idle() && this.#step()));
      if (out.do !== 'round' || !out.prompt) return;
      this.#round = 'sent';
      const sent = this.#send(out.prompt, act);
      if (act) await sent;
      this.#wait(START_MS, () => {
        if (this.#round === 'sent' && this.#host.idle()) void this.#next(() => this.#lost('its turn did not start'));
      });
    });
  }
  /** Not waited for: a host may answer only once the turn runs. */
  async #send(text: string, act?: Send): Promise<void> {
    try {
      await (act ?? this.#host.send)(text);
    } catch (error) {
      await this.#lost(error instanceof Error ? error.message : String(error));
    }
  }
  async #lost(why: string): Promise<void> {
    if (this.#round !== 'sent') return;
    this.#round = undefined;
    await this.#ask('step', '--runner', this.#runner, '--ended', 'error', '--note', why);
    this.#host.changed();
  }

  /** The round reached the model. */
  began(): void {
    if (this.#round === 'sent') this.#round = 'on';
  }
  /** The session was opened: a loop that a dead process left behind comes back paused. */
  async open(): Promise<void> {
    await this.#next(async () => {
      if (await this.#host.any()) await this.#ask('open', '--runner', this.#runner);
    });
    this.#host.changed();
  }
  /** The person's turn or a round is over, its Stop gates included. */
  settled(how: { reply?: string; aborted?: boolean; error?: string }): Promise<void> {
    this.#round = undefined;
    return this.#step(how.aborted ? 'aborted' : how.error ? 'error' : questionOf(how.reply ?? '') ? 'asked' : 'ok', how.error);
  }
  /** What the person typed after /atlas-loop, or a chip they pressed. Returns the words to show. `act` sends as part of what they just did. */
  async command(raw: string, act?: Send): Promise<string> {
    const word = raw.trim().toLowerCase();
    const taken = /^(?:|status|pause|stop)$/.test(word) ? undefined : this.#host.taken?.();
    if (taken) return taken;
    const out = await this.#ask('say', '--', raw);
    this.#host.changed();
    if (out.error) return out.error;
    if (word === 'stop' || word === 'pause') {
      this.#timer?.cancel();
      if (this.#round === 'on') await this.#host.abort();
    } else if (out.ask) {
      try {
        await (act ?? this.#host.send)(out.ask);
      } catch (error) {
        return `atlas: the loop could not be set up: ${error instanceof Error ? error.message : String(error)}`;
      }
    } else if (word === 'resume' && act && this.#host.idle()) await this.#step(undefined, '', act);
    else if (out.loop?.status === 'waiting' && word && word !== 'status' && this.#host.idle()) void this.#step();
    return out.say ?? '';
  }
  /** The session closes: nothing runs on without it. */
  async close(): Promise<void> {
    if (this.#closed) return;
    this.#closed = true;
    this.#timer?.cancel();
    if (await this.#host.any()) await this.#ask('pause', '--why', 'The session was closed');
  }
}

/** The task and round of a brief (`Atlas loop, round 2 of 10.`, `Atlas loop, to set up.`); undefined for any other text. */
export function roundOf(text: string): Round | undefined {
  if (!text.startsWith('Atlas loop, ')) return undefined;
  const task = /^Task: (.+)$/m.exec(text)?.[1] ?? /^Atlas loop, [^:]*: (.+)$/m.exec(text)?.[1] ?? '';
  const n = /^Atlas loop, round (\d+) of (\d+)/.exec(text);
  return { task, ...(n ? { n: Number(n[1]), max: Number(n[2]) } : {}) };
}
/** One line for a transcript where the brief can travel behind it. The turn that works out a check is sent whole. */
export function headOf(brief: string): string {
  const r = roundOf(brief);
  return r?.n ? `Atlas loop, round ${r.n} of ${r.max}: ${r.task}` : brief;
}
