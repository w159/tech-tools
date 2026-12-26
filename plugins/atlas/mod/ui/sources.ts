// What Atlas writes on disk, and what a prompt or a reply says, as the parts of a `Raw`. Text in, values out: Pi and omp
// read the files with Node, Claude Code through its own file API, and all three parse them here. Pure; bad text is empty.
import type { Raw, RunRecord } from './model';
import { plain } from './words';

/** What a dispatched worker is for: the GOAL line of its brief, or its first line. */
export const goalOfBrief = (brief: unknown): string | undefined => {
  const text = String(brief ?? '');
  return plain(/^\W*GOAL:?\W*(.+)$/m.exec(text)?.[1] ?? text.split('\n').find((l) => l.trim()) ?? '').slice(0, 120) || undefined;
};

/** `implement/medium` of a brief's SCOPE line. */
export const scopeOfBrief = (brief: unknown): string | undefined => /^\W*SCOPE:\W*([\w-]+\/\w+)/m.exec(String(brief ?? ''))?.[1];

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

/** `.atlas/.run/stop-verdict.json`: why the last Stop of this session was refused: [] when the gate let it through, undefined when no Stop was judged since `since`. */
export function sentBackOf(text: string | undefined, session: string, since = 0): string[] | undefined {
  const v = record(record(parse(text).sessions)[session]);
  if ((num(v.at) ?? 0) * 1000 < since || typeof v.blocked !== 'boolean') return undefined;
  const words = (x: unknown): string[] => (Array.isArray(x) ? x.map(String).filter(Boolean) : []);
  // `open` stays after the gate gave up: let through is not accepted.
  const still = [words(v.why), words(v.open), words(v.letters).map((l) => `check ${l}`)].find((w) => w.length) ?? [];
  return v.blocked || words(v.open).length ? still : [];
}

/** A provider's error without its JSON: `401: The API key is not valid any more`. */
export function errorOf(text: string): string {
  const message = /"message"\s*:\s*"((?:[^"\\]|\\.)*)"/.exec(text)?.[1]?.replace(/\\(.)/g, '$1');
  const code = /\b([45]\d\d)\b/.exec(text)?.[1];
  // omp adds the error's type and the file it kept the request in
  const bare = text.replace(/\s*\braw-http-request=\S+/g, '').replace(/\s*\(type=[\w.-]+\)/g, '').replace(/^\s*(?:API Error:\s*)?([45]\d\d)\s+(?=\S)/, '$1: ');
  return plain(message ? `${code ? `${code}: ` : ''}${message}` : bare).slice(0, 300) || 'The turn ended with an error';
}

/** The words of an Atlas refusal: `[atlas] ...` or `DENY (phase gate) - ...`. Undefined for any other failure. */
export function denialOf(output: string): string | undefined {
  const m = /(?:^|\n)\s*(?:DENY\s*\([^)]*\)\s*-\s*|\[atlas\]\s*(?:DENY\s*[-:]?\s*)?)([\s\S]{4,600})/.exec(output);
  if (!m) return undefined;
  const phase = /needs ledger phase `?(\w+)`?; at `?(\w+)`?/.exec(m[1]!);
  if (phase) return phase[1] !== 'implement' ? `Opens at ${phase[1]}; this work is at ${phase[2]}` : phase[2] === 'validate' ? 'Edits wait for the plan to be checked' : 'Edits wait for a failing test';
  return plain(m[1]!.split(/\n\n|(?<=[.!])\s/)[0]!);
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
  // `done` over a plan with open steps is a claim, not a phase.
  const said = header === 'blocked' || (header === 'done' && plan !== undefined && plan !== 'done') ? undefined : header;
  const phase = ledger ?? said ?? plan;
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

/** A reply that waits on the person says so in words (`Waiting on your decision`, `Choose one:`). Plain statements of progress never match. */
const ASKS: readonly RegExp[] = [
  /\bwaiting (?:on|for) (?:your|you\b|the user)/i,
  /\bawaiting your\b/i,
  /\bneeds? your (?:decision|input|call|approval|go-ahead|answer)\b/i,
  /^\s*choose one\b/im,
  /\b(?:which|what) (?:do|would) you (?:want|prefer|like)\b/i,
  /\bsay so and i(?:'|’)ll\b/i,
  /\bblocked on you\b/i,
];
const asksUser = (text: string): boolean => ASKS.some((re) => re.test(text));

/** The question a reply ends on, when the reply waits for the person. */
export function questionOf(reply: string): string | undefined {
  if (!asksUser(reply) && !/\?["'*_)\s]*$/.test(reply)) return undefined;
  const asks = reply.split('\n').flatMap((l) => plain(l.replace(/^\s*(?:[-*>#]+|\d+[.)])\s*/, '')).split(/(?<=[.!?])\s+/)).filter((s) => /\w.*\?/.test(s)).map((s) => s.slice(0, s.lastIndexOf('?') + 1).trim());
  return asks.at(-1) ?? 'Atlas waits for your answer';
}

const RUNNER = /^(?:(?:\w+=\S*|time|timeout\s+\S+|npx|bunx|uvx?(?:\s+run)?|poetry\s+run|pipenv\s+run|sudo|env)\s+)*(?:\S*\/)?(?:python[\d.]*\s+(?:-(?!m\b)\S+\s+)*-m\s+)?(?:(?:pytest|py\.test|unittest|vitest|jest|mocha|ava|tox|nox|rspec|phpunit|ctest|tsc)(?=\s|$)|(?:gradlew?|mvn|bun|deno|cargo|go|npm|pnpm|yarn|dotnet|swift|mix|make|just|rake|zig)\s+(?:-\S+\s+)*(?:run\s+|exec\s+)?(?:test|tests|check|verify|typecheck|t)(?:[:.-]\S*)?(?=\s|$))/;
/** The last part of `command` that runs tests, a type check or a build check; undefined when none does. */
const checkPart = (command: string): string | undefined => command.split(/&&|\|\||;|\n/).map((p) => p.trim().replace(/^\(|\)$/g, '')).filter((p) => RUNNER.test(p)).at(-1);
export const isCheck = (command: string): boolean => checkPart(command) !== undefined;
/**
 * What one shell call proves. The exit code decides, except where it belongs to something else (`pytest | tail`, a part
 * after the check): then the counts in the output do, and without counts it proves nothing.
 */
export function proofOf(command: string, failed: boolean, output: string, at: number): Raw['proof'] {
  const part = checkPart(command);
  if (!part) return undefined;
  const label = plain(part).slice(0, 80);
  const bad = /\b[1-9]\d* (?:failed|failures?|errors?|failing)\b|^FAILED\b|\bfailures?=[1-9]/im.test(output);
  const good = /\b[1-9]\d* (?:passed|pass|passing)\b|^OK\b|^ok\b/m.test(output);
  const last = !/\|(?!\|)/.test(part) && command.trim().endsWith(part);
  if (bad || (failed && last)) return { state: 'red', label, at };
  return good || (last && !failed) ? { state: 'green', label, at } : undefined;
}
/** Docs and notes never make a passing test old. */
export const isCode = (path: string): boolean => !/(?:^|\/)(?:docs?|\.atlas)\/|\.(?:md|mdx|txt|rst|adoc|json5?l?|lock|svg|png)$/i.test(path);

const HEADER = /^\s*(?:\*\*ATLAS\*\*|ATLAS)\s*\|[^|]*?\b(research|theory|test|validate|implement|verify|done|blocked)\b/;
/** The phase the lead's reply header names (`**ATLAS** | 🔧 implement 2/5 | ...`). */
export const headerPhase = (reply: string): string | undefined => HEADER.exec(reply)?.[1];
