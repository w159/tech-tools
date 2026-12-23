// The Claude-shaped transcript the hooks read. The Stop gates, the phase gate's red-run harvest, the session ingest and
// the done-claim check all open `transcript_path`, and Pi's own session file has another format. This keeps one file per
// session next to the Atlas state and appends to it as the session grows.
import { appendFileSync, existsSync, mkdirSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { claudeRecord, flat, type TranscriptInfo } from "./claude-shape.ts";

/** The session entry hooks.ts writes for each message the owner typed. Pi's own user entries don't say who sent them (an
 * extension's sendUserMessage looks the same), and only the owner's words may approve a commit (hooks/owner_answer.py). */
export const TYPED = "atlas-typed";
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
	constructor(private plugins?: string) {}

	/** Bring the file up to date with the session's current branch and return its path; undefined when it cannot be written. */
	sync(entries: readonly any[], info: TranscriptInfo): string | undefined {
		try {
			const path = transcriptPath(info);
			// Same file and the known entries are still the branch's start: append. Anything else (/tree, /new) rewrites it.
			const kept = path === this.path && existsSync(path) && this.ids.length <= entries.length && this.ids.at(-1) === entries[this.ids.length - 1]?.id;
			if (!kept) {
				this.ids = [];
				this.typed = [];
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
		const record = claudeRecord(entry, info, this.plugins) as Record<string, unknown> | undefined;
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
