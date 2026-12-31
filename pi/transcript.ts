// The Claude-shaped transcript the hooks read. The Stop gates, the phase gate's red-run harvest, the session ingest and
// the done-claim check all open `transcript_path`, and Pi's own session file has another format. This keeps one file per
// session next to the Atlas state and appends to it as the session grows.
import { appendFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { claudeNested, claudeRecord, flat, type TranscriptInfo } from "./claude-shape.ts";

/** The session entry hooks.ts writes for each message the owner typed. Pi's own user entries don't say who sent them (an
 * extension's sendUserMessage looks the same), and only the owner's words may approve a commit (hooks/owner_answer.py). */
export const TYPED = "atlas-typed";
/** The session entry for a command Atlas changed before it ran: {id, command}. */
export const RAN = "atlas-ran";
/** The session entry for an option the owner picked in the question dialog (ask.ts): what that option allows. */
export const CHOICE = "atlas-choice";
export interface Allow {
	action: "commit" | "push" | "merge" | "pr" | "plan";
	/** The one branch it is about. */
	ref?: string;
}
export interface Typed {
	text: string;
	/** Typed while the lead was working: an order or a refusal, never the answer to its last question. */
	queued: boolean;
}

const KEEP_MS = 14 * 24 * 60 * 60 * 1000;
const safe = (id: string) => id.replace(/[^\w.-]/g, "_");

export function transcriptPath(info: TranscriptInfo): string {
	const base = join(process.env.ATLAS_HOME || join(homedir(), ".atlas"), "pi-transcripts");
	return info.agent ? join(base, safe(info.session), "subagents", `agent-${safe(info.agent)}.jsonl`) : join(base, `${safe(info.session)}.jsonl`);
}

export class Transcript {
	private ids: string[] = [];
	private path = "";
	private typed: Typed[] = [];
	/** Inputs of calls made inside codemode, for the ones Pi's own record leaves out. */
	readonly nestedArgs = new Map<string, Record<string, unknown>>();
	/** Whole text of results the model got cut, until their entry is written.
	 * shortcut: a rewrite after /tree has only the cut text; keep these per branch if a gate ever needs more. */
	readonly fullResults = new Map<string, string>();
	/** Commands Atlas changed before they ran, by call. Pi's own record keeps what the model typed. */
	private readonly corrected = new Map<string, string>();
	constructor(private plugins?: string) {}

	/** The gates that run a check again, and what is learned from it, go by the command that ran. */
	correct(id: string, command: string) {
		this.corrected.set(id, command);
		if (!this.path || !existsSync(this.path)) return;
		const lines = readFileSync(this.path, "utf8").split("\n");
		const at = lines.findLastIndex((line) => line.includes('"tool_use"') && line.includes(JSON.stringify(id)));
		if (at < 0) return;
		lines[at] = JSON.stringify(this.withCorrections(JSON.parse(lines[at]!)));
		writeFileSync(this.path, lines.join("\n"), { mode: 0o600 });
	}

	private withCorrections(record: any) {
		for (const block of Array.isArray(record?.message?.content) ? record.message.content : [])
			if (block?.type === "tool_use" && this.corrected.has(block.id)) block.input = { ...block.input, command: this.corrected.get(block.id) };
		return record;
	}

	/** Bring the file up to date with the session's current branch and return its path; undefined when it cannot be written. */
	sync(entries: readonly any[], info: TranscriptInfo): string | undefined {
		try {
			const path = transcriptPath(info);
			// Same file and the known entries are still the branch's start: append. Anything else (/tree, /new) rewrites it.
			const kept = path === this.path && existsSync(path) && this.ids.length <= entries.length && this.ids.at(-1) === entries[this.ids.length - 1]?.id;
			if (!kept) {
				this.ids = [];
				this.typed = [];
				// a resumed session: what ran stands after the call in Pi's record, and the call is written first
				for (const entry of entries) if (entry.type === "custom" && entry.customType === RAN) this.corrected.set(entry.data.id, entry.data.command);
			}
			const fresh = entries.slice(this.ids.length);
			const lines = fresh.flatMap((entry) => this.records(entry, info)).map((record) => `${JSON.stringify(record)}\n`);
			if (!kept) {
				mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
				writeFileSync(path, lines.join(""), { mode: 0o600 });
			} else if (lines.length) appendFileSync(path, lines.join(""));
			this.path = path;
			this.ids.push(...fresh.map((entry) => entry.id));
			return path;
		} catch {
			return; // no transcript: the gates that need one stay silent, as they do for a missing file
		}
	}

	private records(entry: any, info: TranscriptInfo): object[] {
		if (entry.type === "custom" && entry.customType === TYPED) this.typed.push(entry.data);
		if (entry.type === "custom" && entry.customType === CHOICE) return [{ type: CHOICE, sessionId: info.session, timestamp: entry.timestamp, isSidechain: Boolean(info.agent), allows: entry.data.allows, refuses: entry.data.refuses ?? [], said: entry.data.said ?? [] }];
		const full = entry.type === "message" && entry.message.role === "toolResult" ? this.fullResults.get(entry.message.toolCallId) : undefined;
		if (full !== undefined) {
			this.fullResults.delete(entry.message.toolCallId);
			// the first text block is the cut one; the rest is hook context added after it
			const content = [...entry.message.content];
			content[content.findIndex((c: any) => c.type === "text")] = { type: "text", text: full };
			entry = { ...entry, message: { ...entry.message, content } };
		}
		const record = this.withCorrections(claudeRecord(entry, info, this.plugins)) as Record<string, unknown> | undefined;
		const nested = entry.type === "message" ? claudeNested(entry, info, this.plugins, this.nestedArgs) : [];
		if (nested.length && record) return [...nested, { ...record, parentUuid: nested.at(-1)!.uuid }];
		if (entry.type !== "message" || entry.message.role !== "user" || !record) return record ? [record] : [];
		const text = flat(entry.message.content).trim();
		// a /skill or template arrives expanded, so its text differs from what was typed
		const at = this.typed.findIndex((t) => t.text.trim() === text || t.text.startsWith("/"));
		if (at < 0) return [record];
		const [{ queued }] = this.typed.splice(at, 1) as [Typed];
		const origin = { kind: "human" };
		if (!queued) return [{ ...record, origin }];
		const { message: _message, ...base } = record;
		return [record, { ...base, type: "attachment", attachment: { type: "queued_command", prompt: text, origin } }];
	}

	/** A session Pi keeps in memory only (`--no-session`) must not leave a copy behind. */
	discard() {
		if (this.path) rmSync(this.path, { force: true });
		this.path = "";
	}
}

/** Drop copies of sessions nobody touched for two weeks. Pi keeps the originals. */
export function pruneTranscripts() {
	const base = dirname(transcriptPath({ session: "x", cwd: "" }));
	for (const name of existsSync(base) ? readdirSync(base) : []) {
		const path = join(base, name);
		if (Date.now() - statSync(path).mtimeMs > KEEP_MS) rmSync(path, { recursive: true, force: true });
	}
}
