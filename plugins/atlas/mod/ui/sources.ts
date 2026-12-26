// What Atlas writes on disk, and what a prompt or a reply says, as the parts of a `Raw`. Text in, values out: Pi and omp
// read the files with Node, Claude Code through its own file API, and all three parse them here. Pure; bad text is empty.
import { asksUser } from '../data/runstate';
import type { Raw, RunRecord } from './model';
import { plain } from './words';

type Fields = Record<string, unknown>;
const record = (v: unknown): Fields => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Fields) : {});
const parse = (text: string | undefined): Fields => {
  try {
    return record(JSON.parse(text ?? ''));
  } catch {
    return {};
  }
};
const num = (v: unknown): number | undefined => (typeof v === 'number' && Number.isFinite(v) ? v : undefined);
const ms = (secs: number | undefined): number | undefined => (secs === undefined ? undefined : secs * 1000);

/** The session id as the file name atlas_phase.py uses. */
export const fileId = (session: string): string => session.replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 128);

/** `.atlas/memory/quality.json`: the finished prompts of this project, oldest first. A run nobody finished has no end time. */
export function runsOf(text: string | undefined, keep = 24): RunRecord[] {
  const rows = parse(text).runs;
  return (Array.isArray(rows) ? rows : []).map(record).flatMap((r): RunRecord[] => {
    const at = num(r.ended);
    if (at === undefined) return [];
    const score = num(r.score);
    return [{ at: at * 1000, secs: num(r.wall_s) ?? 0, ok: r.accepted === true, files: Array.isArray(r.code) ? r.code.length : 0, ...(score === undefined ? {} : { score }), ...(typeof r.final_red === 'boolean' ? { tests: r.final_red ? 'red' as const : 'green' as const } : {}) }];
  }).slice(-keep);
}

/** `.atlas/.run/stop-verdict.json`: why the last Stop of this session was refused; undefined when it was allowed. */
export function sentBackOf(text: string | undefined, session: string, since = 0): string[] | undefined {
  const v = record(record(parse(text).sessions)[session]);
  if (v.blocked !== true || (num(v.at) ?? 0) * 1000 < since) return undefined;
  const why = (Array.isArray(v.why) && v.why.length ? v.why : Array.isArray(v.letters) ? v.letters.map((l) => `check ${String(l)} is still open`) : []).map(String);
  return why.length ? why : undefined;
}

/** `.atlas/.run/phase/<session>.json`: the phase the gates hold this session to, and the check that proves the work. */
export function ledgerOf(text: string | undefined): { phase?: string; proof?: Raw['proof'] } {
  const doc = parse(text);
  const phase = doc.phase === 'docs' ? 'verify' : typeof doc.display === 'string' ? doc.display : typeof doc.phase === 'string' ? doc.phase : undefined;
  const check = record(doc.check);
  const [green, red] = [record(check.green), record(check.red)];
  const state = check.green ? 'green' as const : check.red ? 'red' as const : undefined;
  const label = typeof check.cmd === 'string' ? plain(check.cmd) : undefined;
  const at = ms(num((state === 'green' ? green : red).at));
  return { ...(phase ? { phase } : {}), ...(state ? { proof: { state, ...(label ? { label } : {}), ...(at ? { at } : {}) } } : {}) };
}

/** One phase for every panel: what the gates hold, else what the lead's reply header said, else the plan's own. */
export const phaseFrom = (ledger: string | undefined, header: string | undefined, plan: string | undefined): Pick<Raw, 'phase' | 'phaseHeld' | 'stuck'> => {
  const phase = ledger ?? (header === 'blocked' ? undefined : header) ?? plan;
  return { ...(phase ? { phase } : {}), phaseHeld: ledger !== undefined, stuck: header === 'blocked' };
};

const FOLLOW_UP = /^(?:(?:yes|yep|yeah|y|ok|okay|k|sure|go|ahead|on|do it|continue|carry on|proceed|next|please|thanks|thank you|now|then|with it|it|[1-9]|[a-e])\b[\s.!,]*){1,5}$/i;
/** The person's request as a headline: its first sentence, without a command prefix. A bare `yes` or `go on` keeps the goal it answers. */
export function goalOf(prompt: string, before?: string): string | undefined {
  const text = prompt.replace(/^\s*<[^>]+>[\s\S]*?<\/[^>]+>\s*/g, '').replace(/^\s*\/[\w:.-]+\s*/, '').replace(/```[\s\S]*?(?:```|$)/g, ' ');
  if (before && FOLLOW_UP.test(prompt.trim())) return before;
  const line = text.split('\n').map(plain).find((l) => /[\p{L}\p{N}]/u.test(l));
  if (!line) return plain(prompt).slice(0, 160) || before;
  const first = /^.{12,}?[.!?](?=\s+\S)/u.exec(line)?.[0] ?? line;
  return first.slice(0, 200);
}

/** The question a reply ends on, when the reply waits for the person. */
export function questionOf(reply: string): string | undefined {
  if (!asksUser(reply) && !/\?["'*_)\s]*$/.test(reply)) return undefined;
  const asks = reply.split('\n').flatMap((l) => plain(l.replace(/^\s*(?:[-*>#]+|\d+[.)])\s*/, '')).match(/[^.!?]*[^\s.!?][^.!?]*\?/g) ?? []).map((q) => q.trim());
  return asks.at(-1) ?? 'Atlas waits for your answer';
}

/** A command that runs tests, type checks or a build: its exit code is the proof the panel shows. */
export const isCheck = (command: string): boolean => /(?:^|[\s;&|/])(?:pytest|py\.test|unittest|vitest|jest|mocha|ava|tox|nox|rspec|phpunit|ctest|gradlew?|mvn|tsc|(?:bun|deno|cargo|go|npm|pnpm|yarn|dotnet|swift|mix|make|just|rake|zig)\s+(?:run\s+|exec\s+)?(?:test|check|t\b|tests\b)[\w:.-]*)/.test(command);
/** Docs and notes never make a passing test old. */
export const isCode = (path: string): boolean => !/(?:^|\/)(?:docs?|\.atlas)\/|\.(?:md|mdx|txt|rst|adoc|json5?l?|lock|svg|png)$/i.test(path);

const HEADER = /^\s*(?:\*\*ATLAS\*\*|ATLAS)\s*\|[^|]*?\b(research|theory|test|validate|implement|verify|done|blocked)\b/;
/** The phase the lead's reply header names (`**ATLAS** | 🔧 implement 2/5 | ...`). */
export const headerPhase = (reply: string): string | undefined => HEADER.exec(reply)?.[1];
