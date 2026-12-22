// chomp-lanes.ts: the SUBAGENTS body as one text row per agent. `name  mark  [Chomp-bot head] <food track>`: braille beetles carrying the text of a tool call crawl in from the right,
// one cell left per frame; the jaw goes ajar two cells before the mouth and chomps while an item passes it, and the item is clipped at the mouth, so the beetle and then the
// label letters vanish one cell per frame. Pure: every frame is a function of (agent row, cols, ui, now); no clock, no randomness.
import { cells, clipEll, ellOf, fitName, nameColW, PALETTE5, PALETTES, roleHex, type Run, type Ui } from '../../design/atlas-ui';
import { roleOf } from '../../design/theme';
import { FRAME_MS } from '../band/band-motion';
import { type AgentRow, actionOutcome, flat, markRun } from './hud-model';
import { BUG_COLORS, BUG_W, HEAD_W, type BotMood, type Cell, type Jaw, beetleCells, headCells, when } from './chomp-art';

const LABEL_MAX = 20;
const GAP = 4; // clear road between one label's last letter and the next beetle
const NAME_MAX = 12;
const BLINK_EVERY = 23; // frames
const TIME_W = 7; // `m:ss` up to `h:mm:ss`: fixed so the head never jumps
const EATEN_MAX_AGE = 80; // frames: a swallowed todo is gone long before

/** A completed todo being swallowed: its label and the frames since it completed. */
export type Eaten = { label: string; age: number };

const hash = (s: string): number => { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; };
const SPACE: Cell = { ch: ' ' };

/** The lane's clock text, padded to TIME_W cells. */
const laneTime =(r: Pick<AgentRow, 'elapsed'>): string => clipEll(r.elapsed || '-', TIME_W, '').padEnd(TIME_W);

const laneBase = (r: Pick<AgentRow, 'name' | 'id'>): string => (flat(r.name) || flat(r.id ?? '') || 'agent').replace(/^atlas:/, '');
const laneRole = (r: Pick<AgentRow, 'name' | 'id' | 'persona'>): string => roleOf(r.persona, laneBase(r));

/** The name a lane shows: `atlas:` stripped, fitted to `w` cells without losing its tail (the role colour already says the role). */
export const laneName = (r: Pick<AgentRow, 'name' | 'id'> & { persona?: string }, w = NAME_MAX, _ui: Pick<Ui, 'ascii'> = { ascii: false }): string => fitName(laneBase(r), w, laneRole(r));

/** The name column of a set of lanes: the longest name (at least NAME_MAX), never above `max`. */
const nameColOf = (rows: readonly AgentRow[], max: number): number => Math.max(NAME_MAX, nameColW(rows.map((r) => ({ name: laneBase(r), role: laneRole(r) })), max));

/** A tool call's label: the tool name capitalised as the host reports it, then its short target when known (`Bash bun test mod`, `Read`). */
const callLabel =(tool: string, target = ''): string => { const t = flat(tool); const name = t.charAt(0).toUpperCase() + t.slice(1); return [name, flat(target)].filter((x) => x !== '').join(' '); };

/** What an agent is chewing on: its current tool call, in one format (the call line if it has one, else the bare tool name); empty when it has made none. */
export function foodsOf(r: AgentRow): string[] {
  const { action, outcome } = actionOutcome(r);
  const call = action ? callLabel(action) : callLabel(outcome);
  return call === '' ? [] : [call];
}

const STATE_MOOD: Partial<Record<AgentRow['state'], BotMood>> = { failed: 'failed', done: 'done', queued: 'queued' };
const moodOf = (r: AgentRow, hasFood: boolean): BotMood => STATE_MOOD[r.state] ?? (r.state === 'running' && hasFood ? 'run' : 'think');

/** What a lane leads with once it stops: the outcome, else the last tool, else (done only) its call or task. */
const endHead = (r: AgentRow): string => actionOutcome(r).outcome || flat(r.tool) || doneText(r) || r.state;
const doneText = (r: AgentRow): string => (r.state === 'done' ? actionOutcome(r).action || flat(r.task ?? '') : ''); // a queued or failed lane never shows a call it did not make

/** The text a finished lane shows: the outcome (or the last call, or the task), then task, call count and clock. */
function endText(r: AgentRow): string {
  const head = endHead(r);
  return [head, flat(r.task ?? ''), r.calls ? `${r.calls} calls` : '', r.elapsed ?? ''].filter((x, i) => x !== '' && (i === 0 || x !== head)).join(' · ');
}

const runOf = (c: Cell): Run => ({ t: c.ch, tone: c.tone ?? 'text', ...when(c.fg, { fg: c.fg! }), ...when(c.bg, { bgHex: c.bg! }), ...when(c.bold, { bold: true }) });
const sameStyle = (a: Run, b: Run): boolean => a.fg === b.fg && a.bgHex === b.bgHex && !!a.bold === !!b.bold && a.tone === b.tone;

const toRuns = (cellsRow: readonly Cell[]): Run[] => {
  const out: Run[] = [];
  for (const c of cellsRow) {
    const next = runOf(c);
    const last = out[out.length - 1];
    if (last && sameStyle(last, next)) last.t += c.ch;
    else out.push(next);
  }
  return out;
};

const nameTone = (r: AgentRow): Run['tone'] => (r.state === 'done' ? 'muted' : 'text');

/** What the plain row says: the current call, else the outcome, else the task, else the state. */
const whatOf = (r: AgentRow): string => {
  const { action, outcome } = actionOutcome(r);
  return [action, outcome, flat(r.task ?? '')].find(Boolean) || r.state;
};

/** The ASCII / narrow form: one plain text row per agent, `name  mark  what it is doing`. */
function textRow(r: AgentRow, cols: number, ui: Ui, now: number, nameW: number): Run[] {
  const head: Run[] = [{ t: laneName(r, nameW, ui).padEnd(nameW + 1), tone: nameTone(r) }, markRun(r.state, { ui, now, tick: Math.floor(now / FRAME_MS) }), { t: ` ${laneTime(r)} `, tone: 'sub' }];
  const room = Math.max(0, cols - (nameW + 1) - cells(head[1]!.t) - TIME_W - 2);
  return [...head, { t: clipEll(whatOf(r), room, ellOf(ui)), tone: r.state === 'failed' ? 'bad' : 'sub' }];
}

type Item = { x: number; label: string; color: string };

/** The food items on the track at frame `f`: item `id` sits `x` cells right of the mouth (negative once the jaw has taken its first cells), foods cycle in order, each with its own beetle colour. */
function itemsOf(foods: readonly string[], fieldW: number, f: number, own: number, ell: string): Item[] {
  const labels = foods.map((x) => clipEll(x, LABEL_MAX, ell));
  const lens = labels.map((x) => [...x].length + BUG_W + 1 + GAP);
  // Each item appears once: the queue enters at the right edge, crawls to the mouth and is eaten, then the track stays blank until the pass restarts.
  // ponytail: a row carries no arrival stamp, so the pass restarts on a fixed period; give each item its arrival frame to enter exactly when it arrives.
  const pass = fieldW + 2 + lens.reduce((a, b) => a + b, 0);
  let x = 2 + fieldW - ((f + own) % pass);
  return labels.map((label, k) => { const it = { x, label, color: BUG_COLORS[(k + own) % BUG_COLORS.length]! }; x += lens[k]!; return it; });
}

/** One lane's track and head state: the jaw follows the nearest item that is not yet fully eaten. */
function trackOf(r: AgentRow, mood: BotMood, foods: readonly string[], eaten: readonly Eaten[], fieldW: number, f: number, ui: Ui): { field: Cell[]; jaw: Jaw } {
  return mood === 'run' ? runTrack(r, foods, eaten, fieldW, f, ui) : { field: endField(r, mood, fieldW, ui), jaw: 0 };
}

const blankField = (fieldW: number): Cell[] => Array.from({ length: fieldW }, () => SPACE);

/** A lane that is not running: its end text (a thinking lane has no tool call yet, so no food and no text). */
function endField(r: AgentRow, mood: BotMood, fieldW: number, ui: Ui): Cell[] {
  const field = blankField(fieldW);
  // G7 (round 8): a lane with no call to chew on says what it is doing in words (`lead ◐ 0:03 ▕◉ ▬▌ working`), never a bare row of glyphs
  if (mood === 'think') { [...clipEll(r.state === 'queued' ? 'queued' : 'working', fieldW, ellOf(ui))].forEach((ch, k) => { field[k] = { ch, tone: 'sub' }; }); return field; }
  const tone = mood === 'failed' ? 'bad' : 'muted';
  [...clipEll(endText(r), fieldW, ellOf(ui))].forEach((ch, k) => { field[k] = { ch, tone }; });
  return field;
}

/** Swallowed todos go to the front of the queue: oldest first at the mouth, each clear of the one before it; `end` is the cell past the last of them. */
function frontOf(eaten: readonly Eaten[], own: number, ell: string): { items: Item[]; end: number } {
  const items: Item[] = [];
  let end = -Infinity;
  [...eaten].filter((e) => e.age >= 0 && e.age < EATEN_MAX_AGE).sort((a, b) => b.age - a.age).forEach((e, k) => {
    const label = clipEll(e.label, LABEL_MAX, ell);
    const x = Math.max(2 - e.age, end + GAP);
    end = x + BUG_W + 1 + [...label].length;
    if (end > 0) items.push({ x, label, color: BUG_COLORS[(own + k) % BUG_COLORS.length]! });
  });
  return { items, end };
}

/** The open items behind the swallowed ones, pushed right by the room those take, then the swallowed ones. */
function queueBehind(queue: readonly Item[], front: { items: Item[]; end: number }): Item[] {
  const first = queue.find((it) => it.x > 0);
  const push = front.items.length > 0 && first ? Math.max(0, front.end + GAP - first.x) : 0;
  return [...queue.map((it) => (it.x > 0 ? { ...it, x: it.x + push } : it)), ...front.items];
}

const put = (field: Cell[], x0: number, parts: readonly Cell[]): void => parts.forEach((p, k) => { const x = x0 + k; if (x >= 0 && x < field.length) field[x] = p; });

const chipOf = (ui: Ui): { fg: string; bg: string } => ({ fg: PALETTES[ui.theme].sub, bg: ui.theme === 'latte' ? PALETTES.latte.queued_fill : PALETTE5.rule }); // a dim chip from the palette tokens

const jawFor =(it: Item, f: number): Jaw => (it.x <= 0 ? (f % 2 ? 2 : 1) : it.x <= 2 ? 1 : 0);

function runTrack(r: AgentRow, foods: readonly string[], eaten: readonly Eaten[], fieldW: number, f: number, ui: Ui): { field: Cell[]; jaw: Jaw } {
  const own = hash(r.name);
  const ell = ellOf(ui);
  const chip = chipOf(ui);
  const field = blankField(fieldW);
  let jaw: Jaw = 0;
  for (const it of queueBehind(itemsOf(foods, fieldW, f, own, ell), frontOf(eaten, own, ell))) {
    if (it.x + BUG_W + 1 + [...it.label].length <= 0) continue; // fully eaten
    put(field, it.x, [...beetleCells(f, it.color), SPACE, ...[...it.label].map((ch) => ({ ch, ...chip }))]);
    jaw = Math.max(jaw, jawFor(it, f)) as Jaw;
  }
  return { field, jaw };
}

/**
 * The lanes of `rows`: one text row per agent, `maxRows` rows at most. ASCII or a pane too narrow for the head and a useful track gets the plain text row. Every row is at most `cols` cells.
 * `foods` overrides what a beetle carries (default: the agent's current call, last tool word and task), for previews that need a stable menu.
 */
export function chompLanes(rows: readonly AgentRow[], o: { cols: number; maxRows: number; ui: Ui; now: number; foods?: (r: AgentRow) => readonly string[]; eaten?: (r: AgentRow) => readonly Eaten[] }): Run[][] {
  const { cols, ui, now } = o;
  const f = Math.floor(now / FRAME_MS);
  const agents = rows.slice(0, Math.max(0, o.maxRows));
  const rest = 3 + TIME_W + 1; // space, mark, space, clock, space: what the name column leaves
  // The name column holds the longest name; the track gives up room before it, down to 16 cells (below that the plain row, whose text gives up room first).
  const nameW = nameColOf(agents, cols - rest - HEAD_W - 2 - 16);
  const fieldW = cols - (nameW + rest) - HEAD_W - 1 - 1;
  if (ui.ascii || fieldW < 16) return agents.map((r) => textRow(r, cols, ui, now, nameColOf(agents, cols - rest - 8)));
  const pick = sourcesOf(o);
  return agents.map((r) => laneRow(r, { ...pick, fieldW, nameW, f, ui, now }));
}

const noEaten = (): readonly Eaten[] => [];
const sourcesOf = (o: { foods?: (r: AgentRow) => readonly string[]; eaten?: (r: AgentRow) => readonly Eaten[] }): Pick<LaneCtx, 'foods' | 'eaten'> => ({ foods: o.foods ?? foodsOf, eaten: o.eaten ?? noEaten });
const blinks = (name: string, f: number, mood: BotMood): boolean => mood !== 'queued' && mood !== 'failed' && (f + hash(name)) % BLINK_EVERY === 0;

/** The lane's left side: name in its role colour, mark, clock. */
function leftRuns(r: AgentRow, ui: Ui, now: number, f: number, nameW: number): Run[] {
  const fg = r.state === 'failed' ? undefined : roleHex(roleOf(r.persona, r.name), ui.color, ui.theme);
  return [{ t: laneName(r, nameW, ui).padEnd(nameW), tone: nameTone(r), ...(fg ? { fg } : {}) }, { t: ' ', tone: 'text' }, markRun(r.state, { ui, now, tick: f }), { t: ` ${laneTime(r)} `, tone: 'sub' }];
}

type LaneCtx = { foods: (r: AgentRow) => readonly string[]; eaten: (r: AgentRow) => readonly Eaten[]; fieldW: number; nameW: number; f: number; ui: Ui; now: number };

function laneRow(r: AgentRow, c: LaneCtx): Run[] {
  const foods = c.foods(r);
  const eaten = c.eaten(r);
  const mood = moodOf(r, foods.length > 0 || eaten.length > 0);
  const { field, jaw } = trackOf(r, mood, foods, eaten, c.fieldW, c.f, c.ui);
  const head = toRuns([...headCells(jaw, blinks(r.name, c.f, mood), mood), SPACE, ...field]);
  return [...leftRuns(r, c.ui, c.now, c.f, c.nameW), ...head, { t: ' ', tone: 'text' }];
}
