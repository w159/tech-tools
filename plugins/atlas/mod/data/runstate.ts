// runstate.ts: the one derivation of run state that the band, the checks row and the side panel share. Pure.
//   gates  = every gate group that holds data (lines or an error), the header contract included.
//   checks = those same groups, one entry each (a group is ok when no line fails and it has no error).
// So `3/4 green` on the gates tab and `checks ... 3 ok` on the band are the same figure.
import { groupOpenCount } from '../host/gates';
import { textWidth } from '../design/theme';
import type { GateGroup } from '../view/panel/pane/sidebar-types';
import { elapsedClock, type UiState } from '../design/atlas-ui';
import { todoState } from './todos';
import { plannedText, type Route } from './core';

/** The lead is mid-turn: a plan row reads `running` (the HUD's TODO rule, todoState). One that only its returned owner keeps open does not count. First hit wins, no allocation. */
export const planBusy = (items: readonly { status: string; owner?: string | null }[], owners: ReadonlyMap<string, UiState>): boolean =>
  items.some((it) => todoState(it.status, it.owner ? owners.get(it.owner) : undefined).state === 'running');

/** The lead is mid-turn on its OWN work: a tool in flight (`working`) or a model step between tools (`thinking`), as the host's tool.call / turn.step hooks record it
 * (data/orchestration activity.lead). The live host lists no worker and no plan row for a lead that only runs a shell command, so planBusy alone read `idle` then
 * (critique 11, f0025). A finished (`done`), aborted (`idle`) or failed turn is not busy. */
export const leadBusy = (s: { activity?: Readonly<Record<string, { mood?: string } | undefined>> }): boolean => {
  const mood = s.activity?.lead?.mood;
  return mood === 'working' || mood === 'thinking';
};

/** `name`: only on a failing check, what the blocked reason calls it (the failing line's own words). */
/** `pending`: the group's only failing lines are conditions Stop alone decides (every completion line); it counts as not failing and reads `◇ pending` until Stop decides (critique 16 A4, fix1728). */
export type GateCheck = { id: string; ok: boolean; name?: string; pending?: true };
/** `stop`: the completion gate's last Stop verdict for this session (the `stop-verdict` line atlas_gates.py reads from completion_gate_core's record): `gates` are the
 * refusing gates' names, lowercased. null when no Stop has been recorded. Only a blocked Stop makes the band BLOCKED. */
export type StopVerdict = { blocked: boolean; gates: string[] };
export type GateTally = { total: number; green: number; failing: string[]; names: string[]; checks: GateCheck[]; stop: StopVerdict | null };

/** The id of the informational line that carries the Stop verdict: a record, never a check or a gate. */
export const STOP_LINE = 'stop-verdict';

/** The header contract is a check from the first frame, before any reply has been matched: it is pending then (never a failure), so a `3/3` never becomes `x/4` (critique 14). */
const hasData = (g: GateGroup): boolean => g.lines.some((l) => l.id !== STOP_LINE) || !!g.error || g.id === 'header';

const NAME_MAX = 16;
/** Kept for callers that name the two first-known Stop-only lines: `i` (Todos drained) and `s` (Team gate). Since fix1728 every completion line is Stop-only (see withPending). */
export const STOP_ONLY_LINES: ReadonlySet<string> = new Set(['i', 's']);
export const isPendingLine = (l: unknown): boolean => !!(l as { pending?: boolean }).pending;
/** Every completion-group line is a condition only Stop decides (`Evidence captured`, `Verified finding recorded`, `Required phases marked`, the docs rows, `Todos drained`, `Team gate`):
 * atlas_gates.py computes them as a pure function of current state, so mid-run anything not done YET reads as failed. Until a Stop has refused they read PENDING: `ok` with `pending`
 * set, drawn `◇`, never counted as a failure, a denial or a green mark (critique 16 A4, fix1728). A refused Stop returns the groups untouched, so its failing lines are red. */
export function withPending<G extends { id: string; lines: readonly unknown[] }>(groups: readonly G[]): readonly G[] {
  const blocked = !!stopOf(groups as unknown as readonly GateGroup[])?.blocked;
  const stopOnly = (l: { id: string; ok: boolean }): boolean => !l.ok && l.id !== STOP_LINE;
  return groups.map((g) => {
    // A phase the ledger has not met yet is work still to do, not a denial: mark it whatever Stop did. A tamper line (state 'tamper') stays failing.
    if (g.id === 'phases') {
      const lines = g.lines as readonly { state?: string; pending?: boolean }[];
      return lines.some((l) => l.state === 'pending' && !l.pending) ? { ...g, lines: lines.map((l) => (l.state === 'pending' ? { ...l, pending: true } : l)) } : g;
    }
    if (blocked || g.id !== 'completion') return g;
    const lines = g.lines as readonly { id: string; ok: boolean }[];
    return lines.some(stopOnly) ? { ...g, lines: lines.map((l) => (stopOnly(l) ? { ...l, ok: true, pending: true } : l)) } : g;
  });
}

/** The header contract as ONE evaluation: the core row's `n of m` replies that opened with the ATLAS header (the transcript's tally) also decides the gates tab's
 * `Header contract` line, so `header 6 of 8` amber beside `Header contract passing` can not happen. A header group without a tally, or a tally with no replies yet, keeps its own line. */
export function withHeaderTally<G extends { id: string; lines: readonly unknown[] }>(groups: readonly G[], header: { ok: number; total: number } | null | undefined): readonly G[] {
  if (!header || header.total <= 0) return groups;
  const line = { id: 'header-matched', label: 'Replies with header matched', ok: header.ok >= header.total, detail: `${header.ok} of ${header.total}` };
  return groups.map((g) => (g.id === 'header' ? { ...g, lines: [line] } : g));
}

/** The id of the line the core's dispatch plan adds to the routing group. */
export const DISPATCH_LINE = 'dispatch-plan';

/** The core model's two verdicts as ONE evaluation for every gates figure (the band's checks row, the side panel's tab, the route tab, omp): the header contract (withHeaderTally)
 * and the dispatch plan. A route that ran differently from its plan (the core row's red `off plan`) fails the routing group with a line that says how, so `■ 3x explorer off plan`
 * beside `Tool routing passing` and `● routing` can not happen (critique 12 B2). A core without a drifted route changes nothing. */
export function withCoreTally<G extends { id: string; lines: readonly unknown[] }>(groups: readonly G[], core: { contract: { header: { ok: number; total: number } }; routes: readonly Pick<Route, 'cls' | 'effort' | 'seats' | 'drift'>[] } | null | undefined): readonly G[] {
  const withHeader = withPending(withHeaderTally(groups, core?.contract.header));
  const drifted = [...(core?.routes ?? [])].reverse().find((rt) => rt.drift.length > 0); // the newest drifted route, the one the core row names
  if (!drifted) return withHeader;
  const line = { id: DISPATCH_LINE, label: 'Dispatches followed the plan', ok: false, detail: plannedText(drifted) };
  return withHeader.map((g) => (g.id === 'routing' ? { ...g, lines: [...g.lines, line] } : g));
}

/** What a failing group is called in a reason: its first failing line lowercased (`team gate`) when that is short, else the group id. */
function reasonName(g: GateGroup): string {
  const label = g.error ? '' : (g.lines.find((l) => !l.ok)?.label ?? '').replace(/\s+/g, ' ').trim().toLowerCase();
  return label !== '' && textWidth(label) <= NAME_MAX ? label : g.id;
}

/** The gates figure for every surface: the side panel's `green of total`, the band's checks row and its blocked reason. `failing` holds group ids, `names` the reason words. */
export function gateTally(raw: readonly GateGroup[]): GateTally {
  const groups = withPending(raw); // idempotent: withCoreTally has already applied it to the groups every surface draws
  const data = groups.filter(hasData);
  const checks = data.map((g): GateCheck => (groupOpenCount(g) === 0 ? { id: g.id, ok: true, ...(g.lines.some(isPendingLine) ? { pending: true as const } : {}) } : { id: g.id, ok: false, name: reasonName(g) }));
  const failing = checks.filter((c) => !c.ok).map((c) => c.id);
  // Critique 18 A2: `green` is the count of green marks drawn (`●`): a pending group (`◇`, Stop alone decides) and a failing one (`▲`) are not green, so `3/4 green` never sits beside 2 green marks.
  return { total: checks.length, green: checks.filter((c) => c.ok && !c.pending).length, failing, names: checks.filter((c) => !c.ok).map((c) => c.name!), checks, stop: stopOf(groups) };
}

/** One refusing gate's word, lowercased; a bare gate letter (`r`) or the stand-in `gate` never reaches the band: it reads `stop refused`. */
const plainStop = (x: string): string => {
  const w = x.trim().toLowerCase();
  return w === '' ? '' : /^[a-z]$/.test(w) || w === 'gate' ? 'stop refused' : w;
};

/** The Stop verdict line in any group; `Last Stop blocked` + `Team gate, Todos drained` reads as blocked by `team gate`, `todos drained`. */
function stopOf(groups: readonly GateGroup[]): StopVerdict | null {
  for (const g of groups) {
    const l = g.lines.find((x) => x.id === STOP_LINE);
    if (l) return l.label.endsWith('blocked') ? { blocked: true, gates: (l.detail ?? '').split(',').map((x) => plainStop(x)).filter(Boolean) } : { blocked: false, gates: [] };
  }
  return null;
}

/** The plain words of a refused Stop for the band, parsed from the refusal's own text (the counts completion_gate_core `_done_claim_why` parses): `1 agent running`, `2 dispatch rows open`, `1 todo open`. */
export function refusalWhy(block: string): string[] {
	const out: string[] = [];
	const plural = (n: string, word: string): string => `${n} ${word}${n === '1' ? '' : 's'}`;
	let m = /(\d+) running agent/.exec(block);
	if (m) out.push(`${plural(m[1]!, 'agent')} running`);
	m = /(\d+) open dispatch row/.exec(block);
	if (m) out.push(`${plural(m[1]!, 'dispatch row')} open`);
	m = /(\d+) open todo/.exec(block);
	if (m) out.push(`${plural(m[1]!, 'todo')} open`);
	return out;
}

/** The gate groups with a refused Stop written in, from the hook result alone (critique 28: `blocked` drew one frame after the Stop error because the band waited for the verdict file). The host's
 * `classic.Stop` hook calls this the moment the completion gate answers `block`; the file poll later replaces the line with the recorded one (register.ts withStopVerdict). */
export function stopRefusal(groups: readonly GateGroup[], block: string): GateGroup[] {
	const line = { id: STOP_LINE, label: 'Last Stop blocked', ok: true, detail: refusalWhy(block).join(', ') || 'gate' };
	if (!groups.some((g) => g.id === 'completion')) return [...groups, { id: 'completion', title: 'Completion gate', lines: [line] }];
	return groups.map((g) => (g.id === 'completion' ? { ...g, lines: [...g.lines.filter((l) => l.id !== STOP_LINE), line] } : g));
}

const OPEN_GATE = /\bopen\b|todos? drained/;
/** Every refusing gate is about open work (`1 dispatch row open`, `todos drained`) or has no words (`stop refused`, `retry stop`): the open rows themselves are the reason (wave 33), named by the band as `1 dispatch open`. */
export const openWorkOnly = (stopGates: readonly string[]): boolean => stopGates.every((g) => OPEN_GATE.test(g) || g === 'stop refused' || g === 'retry stop');

/** The ONE blocked wording (state 38): a blocked band and a blocked card print exactly this and nothing else. Two reasons come first: `stop refused` (the Stop hook refused, or the store holds an open dispatch row that Stop will refuse on) and, otherwise,
 * `N failed`. Neither: the lead's own declared reason (`why`, a blocked plan row's evidence: `needs your approval on the schema change`), else '' (a bare `blocked`). `secs` (the run clock) rides after it (`stop refused 0:37`). */
export const STOP_REFUSED = 'stop refused';
export function blockedText(o: { refused: boolean; failed: number; secs?: number | undefined; why?: string | undefined }): string {
	const why = o.refused ? STOP_REFUSED : o.failed > 0 ? `${o.failed} failed` : (o.why ?? '').replace(/\s+/g, ' ').trim();
	return why !== '' && o.secs !== undefined && Number.isFinite(o.secs) ? `${why} ${elapsedClock(o.secs)}` : why;
}

/** What the store holds open right now, for a reason that must agree with the todo figure beside it: `allDone`: the plan reads n/n; `openLeft`: open rows past the plan's own. */
export type OpenNow = { allDone: boolean; openLeft: number };

/** Why a run is blocked, in plain words: the ONE two-reason table (blockedText). `stop refused` when a gate refused the Stop, else `N failed` (`failed`: the failed workers the caller counts), else the bare `run blocked`.
 * `dispatchTitle` and `now` stay in the signature for callers that still pass them; the reason never names a row, a todo or a gate any more. */
export function blockReasons(_declared: boolean, stopGates: readonly string[], _dispatchTitle?: string, _now?: OpenNow, failed = 0): { long: string; short: string } {
	const why = blockedText({ refused: stopGates.length > 0, failed }) || 'run blocked';
	return { long: why, short: why };
}

/** The lead's reply waits on the person (critique 18 A4): it says so in words (`Waiting on your decision`, `Choose one:`, `say so and I'll write it`). Then the band reads
 * `blocked: needs you` and the route phase reads `blocked` on the same tick, whatever phase word the reply's header carries. Plain statements of progress never match. */
const ASKS: readonly RegExp[] = [
  /\bwaiting (?:on|for) (?:your|you\b|the user)/i,
  /\bawaiting your\b/i,
  /\bneeds? your (?:decision|input|call|approval|go-ahead|answer)\b/i,
  /^\s*choose one\b/im,
  /\b(?:which|what) (?:do|would) you (?:want|prefer|like)\b/i,
  /\bsay so and i(?:'|’)ll\b/i,
  /\bblocked on you\b/i,
];
export const asksUser = (text: string | null | undefined): boolean => !!text && ASKS.some((re) => re.test(text));

/** A failing check while the Stop gate did not refuse is a warning, never BLOCKED: `tripwire warning`, `2 gates warning`. */
export const warningText = (failing: readonly string[]): string => `${failing.length === 1 ? failing[0] : `${failing.length} gates`} warning`;

/** Workers that really ran: the host-listed ones plus every dispatch row's owner (the host forgets a finished worker). */
export function ranWorkers(listed: readonly string[], dispatchOwners: readonly string[]): string[] {
  return [...new Set([...listed, ...dispatchOwners])];
}

/** Work that resumes this soon after the clock closed is the same run (a worker ends a beat before the next starts). Later than this the closed run is final: its clock never counts on (truth 39, live-150-2 f0106: `working 3:11` after a `0:39` run). */
export const RESUME_MS = 3_000;
/** The run clock as ONE reading (wave 35): whole seconds since the run began, whether its clock is open (`startMs`) or closed a beat early (`ranMs` frozen at `endedMs`; work that resumes within RESUME_MS is the same run).
 * A closed clock past that window reads its frozen total, never the total plus the rest. The band's `working 0:31`, the run finish card and the toast read this one function, never a subtraction of their own. undefined before any run began. */
export const runElapsed = (c: { startMs: number | null; ranMs?: number; endedMs?: number }, now: number): number | undefined => {
  if (c.startMs !== null) return Math.max(0, Math.floor((now - c.startMs) / 1000));
  if (c.ranMs !== undefined && c.endedMs !== undefined) {
    const rest = Math.max(0, now - c.endedMs);
    return Math.floor((c.ranMs + (rest <= RESUME_MS ? rest : 0)) / 1000);
  }
  return undefined;
};

/** The blocked debounce (wave 36, critique 35: one false `blocked` frame while the host was still working). The band may read blocked only on the host's Stop event (`stopEvent`: the completion gate refused the Stop),
 * or after two consecutive renders that both computed blocked while the host turn is NOT active; while the host works it never reads blocked. `streak` counts the consecutive host-idle renders that computed blocked.
 * `allow` is what the band is told (`BandModel.blockedConfirmed`). */
export function stepBlocked(streak: number, computed: boolean, hostActive: boolean, stopEvent: boolean): { streak: number; allow: boolean } {
  if (!computed) return { streak: 0, allow: false };
  if (stopEvent) return { streak: streak + 1, allow: true };
  if (hostActive) return { streak: 0, allow: false };
  const next = streak + 1;
  return { streak: next, allow: next >= 2 };
}
