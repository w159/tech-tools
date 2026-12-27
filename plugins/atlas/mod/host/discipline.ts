// Context discipline: say when bulky output fills the lead's context, remind each prompt of the reply header, give a vague
// prompt the facts of the project, and run a worker at the effort its role asks for. Every hook fails open, only adds
// model-only context or one toast at a time, and never rewrites what the person typed.
import type { EngineInterface, On } from 'claude-code';
import { HEADER_TEMPLATE } from '../contract-pattern';
import type { Raw } from '../ui/model';
import { feed, here, redraw } from './feed';

/** A result this long (about 1k tokens) is bulky. */
export const HEAVY_CHARS = 4000;
/** Bulky results in one turn with no worker used, before Atlas says so. */
export const HEAVY_LIMIT = 4;
/** New context in one turn that is worth a word. */
export const BIG_TURN_TOKENS = 30_000;
const TOAST_GAP_MS = 30_000;
const BULKY = new Set(['Read', 'Grep', 'Glob', 'Bash']);
const EFFORTS = ['low', 'medium', 'high'] as const;
type Effort = (typeof EFFORTS)[number];

const turn = { heavy: 0, delegated: false, toastAt: -Infinity };

function toastOnce($: EngineInterface, text: string): void {
  if (feed.now - turn.toastAt < TOAST_GAP_MS) return;
  turn.toastAt = feed.now;
  $.ui.toast(text, { timeoutMs: 8000 });
}

/** Short, and nothing in it to hold on to: no path, number, quote or word of acceptance. */
export function isVague(text: string): boolean {
  const t = text.trim();
  return t !== '' && !t.startsWith('/') && t.length <= 60 && t.split(/\s+/).length <= 8 && !/["'`\u201c\u201d]|[\w.-]+\/[\w./-]+|\.\w{1,5}\b|\d|\b(?:tests?|should|must|until|expect|passes)\b/i.test(t);
}
/** `atlas facts: repo /r; branch main; phase test; open todos: a | b`. */
export function factsLine(root: string, raw: Pick<Raw, 'branch' | 'phase' | 'todos'>): string {
  const open = raw.todos.filter((t) => t.status !== 'completed').slice(0, 3).map((t) => String(t.content ?? '').slice(0, 80));
  return `atlas facts: ${[`repo ${root}`, `branch ${raw.branch ?? 'none'}`, `phase ${raw.phase ?? 'research'}`, ...(open.length ? [`open todos: ${open.join(' | ')}`] : [])].join('; ')}`;
}

/** The one `prompt.submit` hook ends here: the header reminder, and for a vague prompt the facts, ride along as context. */
export async function submitPrompt<E extends { text: string; context?: readonly string[]; origin?: { kind: string } }, R>($: EngineInterface, e: E, next: (e: E) => Promise<R>): Promise<R> {
  const session = await here($).catch(() => null);
  if (!session || !feed.interactive) return next(e);
  const raw = session.raw();
  const vague = (e.origin?.kind ?? 'composer') === 'composer' && isVague(e.text);
  return next({ ...e, context: [...(e.context ?? []), `atlas contract: open replies with ${HEADER_TEMPLATE} (phase: ${raw.phase ?? 'research'})`, ...(vague ? [factsLine(session.root, raw)] : [])] });
}

/** A turn of the lead ended: a large one that read a lot itself gets a word. */
export function afterAnswer($: EngineInterface, usage?: { input_tokens?: number; cache_creation_input_tokens?: number }): void {
  const grew = (usage?.input_tokens ?? 0) + (usage?.cache_creation_input_tokens ?? 0);
  if (feed.interactive && grew >= BIG_TURN_TOKENS && turn.heavy > 0 && !turn.delegated) toastOnce($, `atlas: that turn added ${Math.round(grew / 1000)}k tokens; a worker can take the next bulky read`);
  turn.heavy = 0;
  turn.delegated = false;
}

/** The effort in the frontmatter of agents/<role>.md, once per role. The model is pinned by the host itself. */
const efforts = new Map<string, Effort | undefined>();
const roles = new Map<string, string>(); // agent id -> role
/** An `atlas:<role>` worker started. */
export const noteRole = (agentId: string, role: string): void => void roles.set(agentId, role);
async function effortOf($: EngineInterface, role: string): Promise<Effort | undefined> {
  if (!efforts.has(role)) {
    const text = await $.fs.read(`${$.plugin.root}/agents/${role}.md`).catch(() => '');
    const word = /^effort:\s*(\w+)\s*$/m.exec(text.split(/^---\s*$/m)[1] ?? '')?.[1];
    efforts.set(role, EFFORTS.find((x) => x === word));
  }
  return efforts.get(role);
}

export function registerDiscipline(on: On): void {
  /** Every tool call of the lead and of its workers, for the panels and the meter. */
  on('tool.call', async ($, e, next) => {
    const session = await here($).catch(() => null);
    if (!session) return next(e);
    const id = String(e.tool_use_id ?? `${e.tool}:${feed.now}`);
    if (e.agentId === undefined) session.tool(id, e.tool, e);
    else session.agentTool(e.agentId, e.tool, e);
    await redraw($);
    let result: any;
    try {
      result = await next(e);
      return result;
    } finally {
      feed.now = await $.clock.now().catch(() => feed.now);
      if (e.agentId === undefined) {
        const text = String(result?.deny ?? result?.text ?? '');
        session.toolEnd(id, e.tool, e, result === undefined || result.isError === true || typeof result.deny === 'string', text);
        feed.gatesDue = true;
        if (e.tool === 'Agent') Object.assign(turn, { delegated: true, heavy: 0 });
        else if (feed.interactive && BULKY.has(e.tool) && text.length >= HEAVY_CHARS && ++turn.heavy === HEAVY_LIMIT) toastOnce($, `atlas: ${turn.heavy} large results in this context; a worker can take the next bulky one`);
      }
    }
  });
  on('turn.step', async function* ($, e, next) {
    const role = e.agentId === undefined ? undefined : roles.get(e.agentId);
    const effort = role && (await effortOf($, role).catch(() => undefined));
    yield* effort ? next({ ...e, effort }) : next(e);
  });
}
