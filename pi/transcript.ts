// The Claude-shaped transcript the hooks read. The Stop gates, the phase gate's red-run harvest, the session ingest and
// the done-claim check all open `transcript_path`, and Pi's own session file has another format. This keeps one file per
// session next to the Atlas state and appends to it as the session grows.
import { appendFileSync, existsSync, mkdirSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { claudeRecord, type TranscriptInfo } from "./claude-shape.ts";

const KEEP_MS = 14 * 24 * 60 * 60 * 1000;
const safe = (id: string) => id.replace(/[^\w.-]/g, "_");

export function transcriptPath(info: TranscriptInfo): string {
	const base = join(process.env.ATLAS_HOME || join(homedir(), ".atlas"), "pi-transcripts");
	return info.agent ? join(base, safe(info.session), "subagents", `agent-${safe(info.agent)}.jsonl`) : join(base, `${safe(info.session)}.jsonl`);
}

export class Transcript {
	private ids: string[] = [];
	private path = "";
	constructor(private plugins?: string) {}

	/** Bring the file up to date with the session's current branch and return its path; undefined when it cannot be written. */
	sync(entries: readonly any[], info: TranscriptInfo): string | undefined {
		try {
			const path = transcriptPath(info);
			// Same file and the known entries are still the branch's start: append. Anything else (/tree, /new) rewrites it.
			const kept = path === this.path && existsSync(path) && this.ids.length <= entries.length && this.ids.at(-1) === entries[this.ids.length - 1]?.id;
			if (!kept) this.ids = [];
			const fresh = entries.slice(this.ids.length);
			const lines = fresh.flatMap((entry) => claudeRecord(entry, info, this.plugins) ?? []).map((record) => `${JSON.stringify(record)}\n`);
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
