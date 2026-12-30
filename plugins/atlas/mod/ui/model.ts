// The one picture of a session that every Atlas panel draws: Pi, omp and Claude Code each fill a `Raw` from what they
// can see, `viewOf` turns it into a `View`, and card.ts and board.ts draw the View. No host API and no Node in here, so
// the three can not disagree on a number or a word.
import type { CoreModel } from './core';
import { conditionNamed, CONDITIONS } from './conditions';
import { type Loop, loopLive, loopShort, untilNext } from './loop';
import { clock, plain, sentence } from './words';

export const PHASES = ['research', 'theory', 'test', 'validate', 'implement', 'verify', 'done'] as const;
export type PhaseName = (typeof PHASES)[number];

/** ready: nothing asked yet. checking: the turn ended and the Stop gate is still reading it. between: a timed loop waits for its next round. */
export type Status = 'ready' | 'between' | 'working' | 'checking' | 'waiting' | 'blocked' | 'failed' | 'stopped' | 'done';
export type RowState = 'done' | 'now' | 'next' | 'failed' | 'held';

export interface BoardRow {
  content?: string;
  status?: string;
  owner?: string | null;
  origin?: string;
  phase?: string;
  evidence?: string | null;
  claimed_at?: number | null;
  completed_at?: number | null;
}
export interface AgentIn {
  name: string;
  role?: string;
  state: 'running' | 'queued' | 'waiting' | 'done' | 'failed';
  /** What it was sent to do, one line. */
  goal?: string;
  /** What it does right now: a tool and its target. */
  doing?: string;
  startedAt?: number;
  endedAt?: number;
  calls?: number;
  model?: string;
  /** The class and effort of its brief. */
  scope?: string;
}
export interface GateLine { id: string; label: string; ok: boolean; detail?: string; fix?: string; error?: boolean }
export interface GateGroup { id: string; title: string; lines: GateLine[] }
/** One finished prompt, from `.atlas/memory/quality.json` (scripts/atlas_quality.py writes it on every harness). */
export interface RunRecord { at: number; secs: number; score?: number; ok: boolean; tests?: 'green' | 'red'; files: number }
export interface ToolEvent { tool: string; target?: string; at: number; endedAt?: number; error?: boolean; denied?: string }
export interface NoteIn { from: string; to?: string; text: string; at: number }

export interface Raw {
  now: number;
  /** What the person asked for, in their words: the headline while it runs. */
  goal?: string;
  /** A turn is running. */
  working: boolean;
  /** The turn ended and the Stop verdict is not read yet. */
  checking?: boolean;
  /** The lead is at rest until a worker it sent off comes back. */
  awaiting?: boolean;
  startedAt?: number;
  endedAt?: number;
  /** The provider or the harness ended the turn with an error. */
  error?: string;
  aborted?: boolean;
  /** The last reply asks the person something. */
  question?: string;
  phase?: string;
  /** The gates hold this session to the phase (a ledger exists): the phases before it were passed. Without one they are only behind. */
  phaseHeld?: boolean;
  /** The lead says that it can not go on. */
  stuck?: boolean;
  todos: readonly BoardRow[];
  agents: readonly AgentIn[];
  /** Commands that run on while the lead is at rest; their end wakes it. */
  jobs?: readonly AgentIn[];
  tools: readonly ToolEvent[];
  toolCount: number;
  files: number;
  /** One of them is code, so tests matter. */
  code?: boolean;
  /** The named check of the phase ledger, or the newest test run seen. */
  proof?: { /** stale: it passed, and code changed after that. */ state: 'red' | 'green' | 'stale'; label?: string; at?: number };
  /** The conditions the last Stop was refused for, in the gate's words; [] when the gate let it through. */
  sentBack?: readonly string[];
  gates?: readonly GateGroup[];
  runs: readonly RunRecord[];
  context?: { percent?: number; tokens?: number; window?: number };
  limits?: readonly { label: string; percent: number }[];
  /** Dollars really charged this session (a per-token login only). */
  cost?: number;
  notes?: readonly NoteIn[];
  core?: CoreModel | null;
  loop?: Loop;
  /** Screenshots of the work so far; `newest` is a path inside the project. */
  looks?: { count: number; newest: string };
  project?: string;
  branch?: string;
  version?: string;
  extra?: readonly { label: string; value: string }[];
}

export interface PlanRow { text: string; state: RowState; owner?: string; secs?: number; proof?: string }
export interface AgentRow { name: string; role?: string; state: AgentIn['state']; goal?: string; doing?: string; secs?: number; calls?: number; model?: string }
export interface Problem { title: string; fix?: string }
export interface View {
  now: number;
  status: Status;
  /** The one line a person reads first: what is happening, in words. */
  headline: string;
  /** What it was about, once the headline says how it ended. */
  about?: string;
  /** The step the lead is on, when it is not the headline itself. */
  step?: string;
  /** The word beside the clock. */
  word: string;
  startedAt?: number;
  secs?: number;
  /** 0..1 of the plan that is finished; undefined without a plan. */
  progress?: number;
  phase?: PhaseName;
  /** Index of the phase in PHASES; -1 while no phase is known. */
  phaseAt: number;
  phaseHeld: boolean;
  plan: PlanRow[];
  planDone: number;
  agents: AgentRow[];
  jobs: AgentRow[];
  problems: Problem[];
  /** What the person can do, once the turn ended with something left. */
  next?: string;
  /** What the lead does this second. */
  doing?: string;
  tools: readonly ToolEvent[];
  toolCount: number;
  files: number;
  /** One of them is code, so tests matter. */
  code?: boolean;
  proof?: Raw['proof'];
  gates: { total: number; open: Problem[]; known: boolean; /** The Stop gate let this turn end. */ accepted: boolean };
  gateGroups: readonly GateGroup[];
  runs: readonly RunRecord[];
  context?: Raw['context'];
  limits: readonly { label: string; percent: number }[];
  cost?: number;
  notes: readonly NoteIn[];
  core?: CoreModel | null;
  /** Shown until the person asks for something else. */
  loop?: Loop;
  /** Screenshots of the work so far; `newest` is a path inside the project. */
  looks?: { count: number; newest: string };
  project?: string;
  branch?: string;
  version?: string;
  extra: readonly { label: string; value: string }[];
}

const PREFIX = /^\s*\[(?:research|theory|test|validate|implement|verify|docs|done)\]\s*/i;
const HARNESS = new Set(['stop-verdict']);

/** A plan row's own words: the phase tag and the markdown go, the first letter is raised. */
const title = (content: string): string => sentence(plain(content.replace(PREFIX, '')));

function rowState(row: BoardRow, live: boolean): RowState {
  const s = row.status;
  if (s === 'completed') return 'done';
  if (s === 'blocked') return 'held';
  if (s === 'failed') return 'failed';
  // An item stays `in_progress` on the board when the turn ends early: nobody works on it then.
  return s === 'in_progress' ? (live ? 'now' : 'held') : 'next';
}

const seconds = (from: number | null | undefined, to: number): number | undefined =>
  typeof from === 'number' && from > 0 ? Math.max(0, Math.round(to - from)) : undefined;

/** The plan as rows: hook bookkeeping (dispatches) and advisor notes are not steps. */
export function planRows(todos: readonly BoardRow[], live: boolean, now: number): PlanRow[] {
  return todos
    .filter((t) => (t.content ?? '').trim() !== '' && t.origin !== 'dispatch' && t.origin !== 'advisor')
    .map((t) => {
      const state = rowState(t, live);
      const secs = state === 'done' ? (t.completed_at && t.claimed_at ? seconds(t.claimed_at, t.completed_at) : undefined) : state === 'now' ? seconds(t.claimed_at, now / 1000) : undefined;
      return {
        text: title(t.content!),
        state,
        ...(t.owner && t.owner !== 'lead' ? { owner: t.owner } : {}),
        ...(secs ? { secs } : {}),
        ...(t.evidence ? { proof: plain(t.evidence) } : {}),
      };
    });
}

const agentRow = (a: AgentIn, now: number): AgentRow => {
  const ended = a.state === 'done' || a.state === 'failed';
  const secs = a.startedAt === undefined ? undefined : Math.max(0, Math.round(((ended ? a.endedAt ?? now : now) - a.startedAt) / 1000));
  return {
    name: a.name,
    state: a.state,
    ...(a.role && a.role !== a.name ? { role: a.role } : {}),
    ...(a.goal ? { goal: sentence(plain(a.goal)) } : {}),
    ...(a.doing && !ended ? { doing: a.doing } : {}),
    ...(secs !== undefined ? { secs } : {}),
    ...(a.calls ? { calls: a.calls } : {}),
    ...(a.model ? { model: a.model } : {}),
  };
};
const AGENT_ORDER = { failed: 0, waiting: 1, running: 2, queued: 3, done: 4 } as const;

/** What to do about a gate line, without the name of the problem in front of it. */
export const fixOf = (l: GateLine): string => problemOf(l.fix ?? l.detail ?? '').fix ?? sentence(plain(l.fix ?? l.detail ?? ''));

/** A failing line says what is wrong; the gate's own label (`Evidence captured`) says what would be right. */
export const gateTitle = (g: GateGroup, l: GateLine): string => (g.id === 'completion' ? CONDITIONS[l.id]?.title : undefined) ?? l.label;

/** Groups that count what already happened (a refused dispatch, a native call): the board lists them, but there is
 * nothing left in them to meet before the turn is done. */
const RECORDS = new Set(['tripwire', 'routing']);
/** The checks that are open now: a failing line of any gate, as a person says it. */
function openChecks(groups: readonly GateGroup[]): Problem[] {
  return groups.filter((g) => !RECORDS.has(g.id)).flatMap((g) => g.lines.filter((l) => !l.ok && !l.error && !HARNESS.has(l.id)).map((l) => ({ title: gateTitle(g, l), ...(l.fix || l.detail ? { fix: fixOf(l) } : {}) })));
}

/** `docs drift; add this run's change to docs/CHANGELOG.md` is a name and what to do about it. */
export function problemOf(text: string): Problem {
  const clean = plain(text.replace(/^\s*\(?[a-z]\)\s*/i, '').replace(/^still open:\s*/i, ''));
  const letter = /^\s*\(([a-z])\)\s/i.exec(text)?.[1]?.toLowerCase();
  const [head = '', ...rest] = clean.split(/;\s+/);
  const known = conditionNamed(head) ?? (letter ? CONDITIONS[letter] : undefined);
  if (known) return { title: known.title, ...(rest.length ? { fix: sentence(rest.join('; ')) } : known.fix ? { fix: known.fix } : {}) };
  return rest.length ? { title: sentence(head), fix: sentence(rest.join('; ')) } : { title: sentence(clean) };
}

/** A tool call in words: `Editing cart.py`. */
export const doingOf = (t: Pick<ToolEvent, 'tool' | 'target'>): string => {
  const name = t.tool.toLowerCase();
  const word = /^(read|ctx_read|notebookread)$/.test(name) ? 'Reading' : /^(edit|write|multiedit|ast_edit|notebookedit)$/.test(name) ? 'Editing' : /^(bash|shell|ctx_shell|ctx_execute)$/.test(name) ? 'Running' : /(grep|find|glob|search|ls)$/.test(name) ? 'Searching' : /team$/.test(name) ? 'Waiting for the team' : /(agent|task)$/.test(name) ? 'Waiting for' : /^todo/.test(name) ? 'Updating the plan' : `Using ${t.tool}`;
  if (word === 'Waiting for') return `Waiting for ${t.target ?? 'an agent'}`;
  return t.target && !/plan$|team$/.test(word) ? `${word} ${t.target}` : word;
};

const waitingFor = (agents: readonly AgentIn[]): string => {
  const out = agents.filter((a) => a.state === 'running' || a.state === 'queued');
  return `Waiting for ${out.length === 1 ? out[0]!.name : `${out.length} agents`}`;
};

const plural = (n: number, one: string): string => `${n} ${n === 1 ? one : `${one}s`}`;

/** The session's loop until the person moves on to something else after its end. */
const shownLoop = ({ loop, startedAt }: Raw): Loop | undefined => (loop?.ended !== undefined && startedAt !== undefined && loop.ended < startedAt ? undefined : loop);

function statusOf(raw: Raw, plan: PlanRow[]): Status {
  if (raw.working) return raw.checking ? 'checking' : 'working';
  if (raw.checking || (loopLive(raw.loop) && raw.loop!.checking)) return 'checking';
  if (loopLive(raw.loop)) return untilNext(raw.loop, raw.now) === undefined ? 'checking' : 'between';
  if (raw.error) return 'failed';
  if (raw.aborted) return 'stopped';
  if (raw.startedAt === undefined) return 'ready';
  if (raw.sentBack?.length) return 'blocked';
  if (raw.question) return 'waiting';
  if (raw.stuck) return 'blocked';
  if (loopShort(shownLoop(raw))) return 'stopped';
  // A server that stays up after a finished plan is no work left; anything else that runs is what the lead waits for.
  if (raw.jobs?.length && !(plan.length && plan.every((p) => p.state === 'done'))) return 'between';
  // A turn that left plan rows open did not finish the job, whatever the reply says.
  return plan.some((p) => p.state !== 'done') ? 'stopped' : 'done';
}

function headlineOf(raw: Raw, status: Status, plan: PlanRow[], problems: Problem[]): string {
  const open = plan.filter((p) => p.state !== 'done');
  const now = plan.find((p) => p.state === 'now') ?? open[0];
  switch (status) {
    case 'ready': return 'Ready';
    case 'between': return loopLive(raw.loop) ? sentence(plain(raw.loop!.task)) : `Waiting for ${raw.jobs!.length === 1 ? raw.jobs![0]!.name : `${raw.jobs!.length} background jobs`}`;
    case 'checking': return raw.loop?.checking ? 'Checking whether it is done' : 'Checking the work';
    case 'working': return raw.goal ? sentence(plain(raw.goal)) : now?.text ?? (raw.toolCount ? 'Working on it' : 'Reading your request');
    case 'waiting': return raw.question ? sentence(plain(raw.question)) : 'Waiting for you';
    case 'failed': return sentence(plain(raw.error ?? 'The turn ended with an error'));
    case 'blocked': return problems.length ? `Not finished: ${plural(problems.length, 'check')} still open` : 'Blocked';
    case 'stopped': return raw.aborted ? 'Stopped by you' : loopShort(shownLoop(raw)) ? 'Not done yet' : open.length ? `Paused with ${plural(open.length, 'step')} left` : 'Stopped';
    case 'done': return plan.length ? `Finished ${plan.length === 1 ? 'the step' : `all ${plan.length} steps`}` : 'Finished';
  }
}
/** What gets it going again. A loop that ended says so in its own line. */
function nextOf(raw: Raw, status: Status): string | undefined {
  if (shownLoop(raw)?.status === 'paused') return undefined; // its own line has the way back in
  if (raw.jobs?.length && status !== 'failed') return undefined;
  const e = raw.error ?? '';
  if (status === 'failed') {
    return /too (?:large|long|many tokens)|context (?:length|window)/i.test(e) ? 'Compact the session or pick another model, then send it again.'
      : /\b40[13]\b|api key|unauthori|credential|sign in|log ?in/i.test(e) ? 'Sign in or set a valid key, then send it again.'
      : /\b(?:429|5\d\d)\b|overload|rate.?limit|timed? ?out/i.test(e) ? 'Wait a little, then send it again.' : 'Nothing runs now. Send it again to retry.';
  }
  return status === 'blocked' || (status === 'stopped' && !loopShort(shownLoop(raw))) ? 'Nothing runs now. Say "go on" to finish it.' : undefined;
}
const WORDS: Record<Status, string> = { ready: '', between: 'next round', working: 'working', checking: 'checking', waiting: 'your turn', blocked: 'blocked', failed: 'failed', stopped: 'stopped', done: 'done' };

export function viewOf(raw: Raw): View {
  const live = raw.working || raw.checking === true;
  const plan = planRows(raw.todos, live, raw.now);
  const planDone = plan.filter((p) => p.state === 'done').length;
  const status = statusOf(raw, plan);
  const loop = shownLoop(raw);
  // a finished loop took all its rounds, not only the last one
  const from = status === 'done' && loop?.ended !== undefined ? loop.started ?? raw.startedAt : raw.startedAt;
  // a job's clock runs on while the turn's stands still
  const job = status === 'between' && !loopLive(raw.loop) ? raw.jobs![0]!.startedAt : undefined;
  const groups = raw.gates ?? [];
  const open = openChecks(groups);
  // While work runs, unmet conditions are simply work to do. They are problems once the gate has sent the turn back.
  const denied = [...raw.tools].reverse().find((t) => t.denied);
  const deniedNow = live && denied !== undefined && raw.tools.length - raw.tools.indexOf(denied) <= 4 && !raw.tools.slice(raw.tools.indexOf(denied)).some((t) => t.tool === denied.tool && t.endedAt !== undefined && !t.error);
  const problems = raw.sentBack?.length ? raw.sentBack.map(problemOf) : deniedNow ? [{ title: `Atlas held back ${denied.tool}${denied.target ? ` ${denied.target}` : ''}`, fix: sentence(plain(denied.denied!)) }] : !live && (status === 'blocked' || status === 'stopped') ? open : [];
  const phase = status === 'done' && plan.length && !raw.phaseHeld ? 'done' : raw.phase === 'docs' ? 'verify' : raw.phase;
  const phaseAt = PHASES.indexOf(phase as PhaseName);
  const running = [...raw.tools].reverse().find((t) => t.endedAt === undefined);
  const last = raw.tools.at(-1);
  const step = plan.find((p) => p.state === 'now')?.text;
  return {
    now: raw.now,
    status,
    headline: headlineOf(raw, status, plan, problems),
    ...(raw.goal && !live && status !== 'ready' && status !== 'between' ? { about: sentence(plain(raw.goal)) } : {}),
    ...(step && raw.goal ? { step } : {}),
    ...(nextOf(raw, status) ? { next: nextOf(raw, status)! } : {}),
    word: status === 'between' && !loopLive(raw.loop) ? 'running in the background' : status === 'between' ? `next in ${clock(untilNext(raw.loop, raw.now)!)}` : WORDS[status],
    ...(raw.startedAt === undefined ? {} : { startedAt: raw.startedAt }),
    ...(job !== undefined ? { secs: Math.max(0, Math.floor((raw.now - job) / 1000)) } : from !== undefined ? { secs: Math.max(0, Math.floor(((live ? raw.now : raw.endedAt ?? raw.now) - from) / 1000)) } : {}),
    ...(plan.length ? { progress: planDone / plan.length } : {}),
    ...(phaseAt >= 0 ? { phase: PHASES[phaseAt] } : {}),
    phaseAt,
    phaseHeld: raw.phaseHeld === true,
    plan,
    planDone,
    agents: raw.agents.map((a) => agentRow(a, raw.now)).sort((a, b) => AGENT_ORDER[a.state] - AGENT_ORDER[b.state]),
    jobs: (raw.jobs ?? []).map((j) => agentRow(j, raw.now)),
    problems,
    ...(live && raw.checking ? { doing: 'Reading the evidence' } : live && running ? { doing: doingOf(running) } : live && raw.awaiting ? { doing: waitingFor(raw.agents) } : live ? { doing: last && raw.now - (last.endedAt ?? last.at) < 1500 ? doingOf(last) : 'Thinking' } : {}),
    tools: raw.tools,
    toolCount: raw.toolCount,
    files: raw.files,
    code: raw.code === true,
    ...(raw.proof ? { proof: raw.proof } : {}),
    gates: { total: groups.length, open, known: groups.length > 0 && !groups.every((g) => g.lines.some((l) => l.error)), accepted: !live && raw.sentBack !== undefined && raw.sentBack.length === 0 },
    gateGroups: groups,
    runs: raw.runs,
    ...(raw.context ? { context: raw.context } : {}),
    limits: raw.limits ?? [],
    ...(raw.cost !== undefined ? { cost: raw.cost } : {}),
    notes: raw.notes ?? [],
    core: raw.core ?? null,
    ...(loop ? { loop } : {}),
    ...(raw.looks ? { looks: raw.looks } : {}),
    ...(raw.project ? { project: raw.project } : {}),
    ...(raw.branch ? { branch: raw.branch } : {}),
    ...(raw.version ? { version: raw.version } : {}),
    extra: raw.extra ?? [],
  };
}
