// Cuts large tool results down to Pi's own limits (docs/extensions.md, "Output Truncation") and keeps the whole text
// in a private file. Registered before registerHooks: tool_result handlers chain in registration order, so the
// hooks' context is appended after the cut and is never lost to it.
import { DEFAULT_MAX_BYTES, DEFAULT_MAX_LINES, type ExtensionAPI, formatSize, truncateHead, truncateTail } from "@earendil-works/pi-coding-agent";
import { randomUUID } from "node:crypto";
import { lstatSync, mkdirSync, mkdtempSync, readdirSync, statSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";

/** These cut their own output; codemode also has a per-script limit the model may raise on purpose. */
const SELF_CUT = new Set(["read", "bash", "powershell", "grep", "find", "ls", "codemode"]);
/** Logs and command output matter at the end. */
const TAIL = /(shell|bash|command|terminal|exec|execute|logs?)($|_)/i;
const KEEP_DAYS = 7;

/** Chars held for the hooks, over all calls not yet read. */
const HELD_CHARS = 4_000_000;
/** The full text of each cut result: the hooks and their transcript read it, the model never does. */
const held = new Map<string, string>();

/** The whole text of a result that was cut, handed out once. */
export function takeFullText(toolCallId: string): string | undefined {
	const text = held.get(toolCallId);
	held.delete(toolCallId);
	return text;
}

// errors and auth failures sit at either end of a huge result
const bothEnds = (text: string) => (text.length > HELD_CHARS ? `${text.slice(0, HELD_CHARS / 2)}\n[...]\n${text.slice(-HELD_CHARS / 2)}` : text);

/** Drops the oldest texts until the rest fit; the one just added always stays. */
function evictOldest(newestId: string) {
	let size = [...held.values()].reduce((total, kept) => total + kept.length, 0);
	for (const [id, kept] of held) {
		if (size <= HELD_CHARS || id === newestId) break;
		held.delete(id);
		size -= kept.length;
	}
}

function hold(toolCallId: string, text: string) {
	held.set(toolCallId, bothEnds(text));
	evictOldest(toolCallId);
}

let dir: string | undefined;

// a shared /tmp: never write into a directory or link someone else made, or one others can open
function isOurDirectory(path: string): boolean {
	const stat = lstatSync(path);
	if (!stat.isDirectory()) return false;
	if (!process.getuid) return true;
	return stat.uid === process.getuid() && (stat.mode & 0o077) === 0;
}

const sharedDirPath = () => join(tmpdir(), `atlas-pi-output-${process.getuid?.() ?? "user"}`);

function outputDir(): string {
	if (dir) return dir;
	const shared = sharedDirPath();
	mkdirSync(shared, { recursive: true, mode: 0o700 });
	return (dir = isOurDirectory(shared) ? shared : mkdtempSync(`${shared}-`));
}

function pruneOldFiles(at: string) {
	for (const name of readdirSync(at)) {
		try {
			if (Date.now() - statSync(join(at, name)).mtimeMs > KEEP_DAYS * 86_400_000) unlinkSync(join(at, name));
		} catch {
			// another process pruned it
		}
	}
}

/** The path of the saved text, or undefined when it could not be saved. */
function save(text: string): string | undefined {
	try {
		const at = outputDir();
		pruneOldFiles(at);
		const path = join(at, `${Date.now()}-${randomUUID().slice(0, 8)}.txt`);
		writeFileSync(path, text, { mode: 0o600, flag: "wx" });
		return path;
	} catch {
		dir = undefined; // the directory may have been cleaned away: make it again next time
		return undefined;
	}
}

// truncateHead returns nothing when the first line alone is over the limit (one long JSON line).
const firstBytes = (text: string) => Buffer.from(text).subarray(0, DEFAULT_MAX_BYTES).toString().replace(/\uFFFD+$/, "");

/** A worker's STATUS line must reach the lead wherever it sits. */
function cutStatusLines(text: string, body: string): string[] {
	const kept = new Set(body.split("\n"));
	const status = text.split("\n").filter((line) => /^\W{0,4}STATUS:/.test(line) && !kept.has(line));
	return status.length ? ["", "STATUS lines from the part cut off:", ...status.slice(-20).map((line) => line.slice(0, 300))] : [];
}

function truncationNotice(tail: boolean, body: string, cut: ReturnType<typeof truncateHead>, path: string): string {
	const shownBytes = Buffer.byteLength(body);
	const shownLines = body.split("\n").length;
	return `[Output truncated, ${tail ? "last" : "first"} part shown: ${shownLines} of ${cut.totalLines} lines, ${formatSize(shownBytes)} of ${formatSize(cut.totalBytes)}. Full output: ${path}]`;
}

const cutToLimit = (text: string, tail: boolean) => (tail ? truncateTail : truncateHead)(text, { maxLines: DEFAULT_MAX_LINES, maxBytes: DEFAULT_MAX_BYTES });

/** The shortened text with its notice, or undefined to leave the result as it is. */
export function shorten(text: string, tail: boolean): string | undefined {
	const cut = cutToLimit(text, tail);
	if (!cut.truncated) return;
	// Without the file the cut would lose data: better a long result.
	const path = save(text);
	if (!path) return;
	const body = cut.content || firstBytes(text);
	return [body, ...cutStatusLines(text, body), "", truncationNotice(tail, body, cut, path)].join("\n");
}

// a skill is instructions: half of one is worse than a long one
const isSkillFile = (input: unknown) => /(^|[\\/])SKILL\.md$/.test(String((input as { path?: unknown }).path ?? ""));

// atlas_agent and MCP tools name the file when they already cut (20KB for MCP)
function namesFullOutput(details: unknown): boolean {
	const named = details as { fullOutput?: unknown; fullOutputPath?: unknown } | undefined;
	return Boolean(named?.fullOutput || named?.fullOutputPath);
}

function staysWhole(event: { parentToolCallId?: string; toolName: string; input: unknown; details?: unknown }): boolean {
	// A nested call's result goes to the codemode script, not to the model.
	if (event.parentToolCallId || SELF_CUT.has(event.toolName)) return true;
	return isSkillFile(event.input) || namesFullOutput(event.details);
}

export function registerTruncation(pi: ExtensionAPI) {
	if (knobOff("ATLAS_PI_TRUNCATE")) return;
	pi.on("tool_result", (event) => {
		if (staysWhole(event)) return;
		const text = event.content.flatMap((c) => (c.type === "text" ? [c.text] : [])).join("\n");
		const short = shorten(text, event.isError || TAIL.test(event.toolName));
		if (!short) return;
		hold(event.toolCallId, text);
		const first = event.content.findIndex((c) => c.type === "text");
		return {
			content: event.content.flatMap<(typeof event.content)[number]>((c, i) => (c.type !== "text" ? [c] : i === first ? [{ type: "text" as const, text: short }] : [])),
		};
	});
}
