/**
 * The live picture of one lead session for the Pi and omp panels. The host reports its events (prompt, tools, replies,
 * turn end); what only the disk knows (plan, phase, gates, workers, run history) is read from <root>/.atlas on a timer
 * that runs while something is moving and is off at rest. `view()` is what mod/ui draws. Node APIs only. Never throws
 * into the host: a bad file is an empty part of the picture.
 */
import { execFile } from "node:child_process";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import * as nodePath from "node:path";
import { ownPlan, planPhase } from "../mod/data/todos";
import type { CoreModel } from "../mod/data/core";
import { openGateCount, parseGates } from "../mod/host/gates";
import { type AgentIn, type BoardRow, type GateGroup, type Raw, type ToolEvent, type View, doingOf, viewOf } from "../mod/ui/model";
import { fileId, goalOf, headerPhase, isCheck, isCode, ledgerOf, phaseFrom, questionOf, runsOf, sentBackOf } from "../mod/ui/sources";
import { boardRoot } from "./board-root";
import { createCoreSource } from "./core-source";
import { type Member, type Note, type RunFiles, laneTool, laneToolOf, sessionMembers, sessionNotes } from "./lanes";
import { pluginRoot, pluginScript } from "./plugin-path";

const POLL_MS = 1000;
const GATES_MS = 8000;
const KEEP_TOOLS = 60;

export interface LiveOptions {
	cwd: string;
	session: string;
	env?: Record<string, string | undefined>;
	/** The picture may have changed: ask the host for a repaint. */
	changed?: () => void;
	context?: () => Raw["context"];
	now?: () => number;
	/** Reads the gates; the default runs scripts/atlas_gates.py. */
	gates?: (session: string, root: string) => Promise<GateGroup[]>;
}

/** stdout of a command; rejects on a nonzero exit or after 8 seconds. */
export function spawnText(argv: string[]): Promise<string> {
	return new Promise((resolve, reject) => {
		execFile(argv[0]!, argv.slice(1), { timeout: 8000, maxBuffer: 16 * 1024 * 1024 }, (error, stdout) => {
			if (error) reject(new Error(`exit ${error.code ?? error.signal}`));
			else resolve(stdout);
		});
	});
}
const readGates = async (session: string, root: string): Promise<GateGroup[]> =>
	parseGates(await spawnText(["python3", pluginScript("atlas_gates.py"), "--session", session, "--root", root, "--json"]))
		.map((g) => ({ id: g.id, title: g.title, lines: g.lines }))
		.filter((g) => g.lines.length > 0);

/** Files re-read only when their size or time moved. */
class Files implements RunFiles {
	#seen = new Map<string, { key: string; text: string }>();
	text(path: string): string {
		try {
			const st = statSync(path);
			const key = `${st.size}:${st.mtimeMs}`;
			const hit = this.#seen.get(path);
			if (hit?.key === key) return hit.text;
			const text = readFileSync(path, "utf8");
			this.#seen.set(path, { key, text });
			return text;
		} catch {
			this.#seen.delete(path);
			return "";
		}
	}
	names(dir: string): string[] {
		try {
			return readdirSync(dir).sort();
		} catch {
			return [];
		}
	}
}

const versionOf = (): string | undefined => {
	try {
		return JSON.parse(readFileSync(nodePath.join(pluginRoot(), ".claude-plugin", "plugin.json"), "utf8")).version;
	} catch {
		return undefined;
	}
};

export class LiveSession {
	readonly root: string;
	readonly #o: LiveOptions;
	readonly #now: () => number;
	readonly #files = new Files();
	readonly #core = createCoreSource();
	#timer: ReturnType<typeof setInterval> | undefined;
	#disposed = false;

	// what the host reported
	#goal: string | undefined;
	#working = false;
	#checking = false;
	#startedAt: number | undefined;
	#endedAt: number | undefined;
	#error: string | undefined;
	#aborted = false;
	#question: string | undefined;
	#header: string | undefined;
	#tools: (ToolEvent & { id: string })[] = [];
	#toolCount = 0;
	#edited = new Set<string>();
	#codeAt = 0;
	#proof: Raw["proof"];
	#limits: { label: string; percent: number }[] = [];
	#cost: number | undefined;
	#extra: { label: string; value: string }[] = [];
	#hosted = new Map<string, AgentIn>();
	#expected = new Map<string, { role?: string; at: number }>();
	#lanes = new Map<string, AgentIn>();

	// what the disk said last
	#todos: BoardRow[] = [];
	#phase: string | undefined;
	#ledgerProof: Raw["proof"];
	#sentBack: string[] | undefined;
	#runs: Raw["runs"] = [];
	#notes: Note[] = [];
	#gates: GateGroup[] | undefined;
	#gatesAt = 0;
	#gatesBusy = false;
	#gatesDue = false;
	#branch: string | undefined;
	readonly #version = versionOf();

	constructor(options: LiveOptions) {
		this.#o = options;
		this.#now = options.now ?? Date.now;
		this.root = boardRoot(options.cwd, options.env ?? process.env);
		this.#read();
		this.#refreshGates();
	}

	get live(): boolean {
		return this.#working || this.#checking;
	}
	/** Something on screen moves without an event of the host: a turn, or a worker that outlives it. */
	get moving(): boolean {
		return this.live || this.#agents().some((a) => a.state === "running" || a.state === "queued");
	}

	// ---- events of the host ---------------------------------------------------------------------------------------------

	/** The person sent a message. Mid-turn it only steers: the clock and the figures go on. */
	prompt(text: string): void {
		const goal = goalOf(text, this.#goal);
		if (this.live) return void (this.#goal ??= goal);
		this.#goal = goal;
		this.#begin();
	}
	/** The agent loop runs. Without a prompt before it (a continuation, a wake-up) the last goal stands. */
	start(): void {
		if (!this.live) this.#begin();
		this.#checking = false;
		this.#working = true;
		this.#touch();
	}
	#begin(): void {
		this.#working = true;
		this.#checking = false;
		this.#startedAt = this.#now();
		this.#endedAt = this.#error = this.#question = this.#header = this.#sentBack = undefined;
		this.#aborted = false;
		this.#tools = [];
		this.#toolCount = 0;
		this.#edited.clear();
		for (const [id, a] of this.#hosted) if (a.endedAt !== undefined) this.#hosted.delete(id);
		for (const [name, a] of this.#lanes) if (a.endedAt !== undefined) this.#lanes.delete(name);
		for (const name of this.#expected.keys()) if (!this.#lanes.has(name)) this.#expected.delete(name);
		this.#touch();
	}
	tool(id: string, name: string, input: unknown): void {
		const { tool, target: seen } = laneToolOf(name, input);
		const args = (input ?? {}) as { name?: unknown; agent?: unknown };
		const target = seen || (/(?:agent|task)$/.test(tool) ? String(args.name || args.agent || "") : "");
		this.#toolCount += 1;
		this.#tools = [...this.#tools, { id, tool, ...(target ? { target } : {}), at: this.#now() }].slice(-KEEP_TOOLS);
		this.#o.changed?.();
	}
	/** `text` is the output of a failed call: a refusal of Atlas says so in its own words. */
	toolEnd(id: string, name: string, input: unknown, failed: boolean, text = ""): void {
		const row = this.#tools.find((t) => t.id === id);
		const at = this.#now();
		const denied = failed ? /\[atlas\]\s*([\s\S]{4,400})/i.exec(text)?.[1] : undefined;
		if (row) Object.assign(row, { endedAt: at, ...(failed ? { error: true } : {}), ...(denied ? { denied } : {}) });
		const args = (input ?? {}) as Record<string, unknown>;
		if (!failed) for (const path of editedPaths(name, args)) {
			this.#edited.add(path);
			if (isCode(path)) this.#codeAt = at;
		}
		const command = typeof args.command === "string" ? args.command : "";
		if (command && !denied && isCheck(command)) this.#proof = { state: failed ? "red" : "green", label: command.split("\n")[0]!.slice(0, 80), at };
		this.#gatesDue = true;
		this.#touch();
	}
	/** A reply of the lead: its header names the phase, and it may ask the person something. */
	reply(text: string): void {
		if (!text.trim()) return;
		this.#header = headerPhase(text) ?? this.#header;
		this.#question = questionOf(text);
		this.#o.changed?.();
	}
	/** The turn ended and the Stop gate reads the work. */
	check(): void {
		if (!this.live) return;
		this.#checking = true;
		this.#o.changed?.();
	}
	/** The turn is over. */
	end(how: { error?: string; aborted?: boolean } = {}): void {
		if (!this.live) return;
		this.#working = this.#checking = false;
		this.#endedAt = this.#now();
		this.#error = how.error;
		this.#aborted = how.aborted === true;
		for (const t of this.#tools) t.endedAt ??= this.#endedAt;
		this.#read();
		this.#gatesAt = 0;
		this.#refreshGates();
		this.#touch();
	}
	limits(next: { label: string; percent: number }[]): void {
		this.#limits = next;
	}
	/** Lines of the host for the board's overview. */
	extra(lines: { label: string; value: string }[]): void {
		this.#extra = lines;
		this.#o.changed?.();
	}
	cost(dollars: number | undefined): void {
		this.#cost = dollars;
	}
	/** A worker the host runs itself (Pi's atlas_agent). */
	agent(id: string, patch: Partial<AgentIn> & { name: string }): void {
		const seen = this.#hosted.get(id);
		this.#hosted.set(id, { state: "running", startedAt: this.#now(), ...seen, ...patch });
		this.#touch();
	}
	/** Workers that were sent off: queued until the registry lists them; `done` closes them all (a team was reaped). */
	expect(names: readonly string[], done = false): void {
		const at = this.#now();
		for (const name of names) {
			if (done) {
				const lane = this.#lanes.get(name);
				if (lane && lane.endedAt === undefined) this.#lanes.set(name, { ...lane, state: "done", endedAt: at });
				this.#expected.delete(name);
			} else if (!this.#lanes.has(name)) this.#expected.set(name, { at });
		}
		this.#touch();
	}
	dispose(): void {
		this.#disposed = true;
		clearInterval(this.#timer);
	}

	// ---- the disk -------------------------------------------------------------------------------------------------------

	/** Read now, and keep reading while something moves. */
	#touch(): void {
		if (this.#disposed) return;
		if (this.moving && !this.#timer) {
			this.#timer = setInterval(() => this.#poll(), POLL_MS);
			this.#timer.unref?.();
		}
		this.#o.changed?.();
	}
	#poll(): void {
		this.#read();
		if (this.#gatesDue) this.#refreshGates();
		if (!this.moving) {
			clearInterval(this.#timer);
			this.#timer = undefined;
		}
		this.#o.changed?.();
	}
	/** Read again now (a panel opened, a test). */
	refresh(): void {
		this.#read();
		this.#refreshGates();
		this.#o.changed?.();
	}
	#read(): void {
		const run = nodePath.join(this.root, ".atlas", ".run");
		const { session } = this.#o;
		try {
			const items = JSON.parse(this.#files.text(`${run}/todos.json`) || "{}").items;
			this.#todos = ownPlan((Array.isArray(items) ? items : []).filter((i: { archived?: boolean }) => !i.archived), session) as BoardRow[];
		} catch {
			// a half-written board: the last good rows stay
		}
		const ledger = ledgerOf(this.#files.text(`${run}/phase/${fileId(session)}.json`));
		this.#phase = ledger.phase;
		this.#ledgerProof = ledger.proof;
		this.#sentBack = this.#startedAt === undefined ? undefined : sentBackOf(this.#files.text(`${run}/stop-verdict.json`), session, this.#startedAt - 1000);
		this.#runs = runsOf(this.#files.text(nodePath.join(this.root, ".atlas", "memory", "quality.json")));
		this.#branch = /^ref: refs\/heads\/(.+)$/m.exec(this.#files.text(nodePath.join(this.root, ".git", "HEAD")))?.[1]?.trim();
		if (session) {
			this.#foldLanes(sessionMembers(this.#files, run, session));
			this.#notes = sessionNotes(this.#files, run, session);
		}
	}
	/** The registry forgets a team once it is reaped; the panel keeps what it saw until the next prompt. */
	#foldLanes(members: Member[]): void {
		const now = this.#now();
		const listed = new Set(members.map((m) => m.name));
		const since = this.#startedAt ?? 0;
		for (const m of members) {
			const ended = m.ended !== undefined || m.exit !== undefined;
			if (ended && !this.#lanes.has(m.name) && (m.ended ?? 0) * 1000 < since) continue; // an earlier prompt's worker
			const tool = ended ? undefined : laneTool(this.root, m.name);
			const seen = this.#lanes.get(m.name);
			this.#expected.delete(m.name);
			this.#lanes.set(m.name, {
				...seen,
				name: m.name,
				state: ended ? (m.exit ? "failed" : "done") : "running",
				...(m.role ? { role: m.role } : {}),
				...(m.model ? { model: m.model } : {}),
				...(m.joined ? { startedAt: m.joined * 1000 } : seen?.startedAt ? {} : { startedAt: now }),
				...(ended ? { endedAt: seen?.endedAt ?? (m.ended ? m.ended * 1000 : now) } : {}),
				...(tool ? { doing: doingOf(tool) } : {}),
			});
		}
		for (const [name, lane] of this.#lanes) if (!listed.has(name) && lane.endedAt === undefined) this.#lanes.set(name, { ...lane, state: "done", endedAt: now });
	}
	#refreshGates(): void {
		if (this.#gatesBusy || this.#disposed || this.#now() - this.#gatesAt < GATES_MS || !existsSync(nodePath.join(this.root, ".atlas"))) return;
		this.#gatesBusy = true;
		this.#gatesDue = false;
		this.#gatesAt = this.#now();
		(this.#o.gates ?? readGates)(this.#o.session || "-", this.root)
			.then((groups) => void (this.#gates = groups))
			.catch(() => {}) // the last reading stays; with none the card says no gate has run
			.finally(() => {
				this.#gatesBusy = false;
				if (!this.#disposed) this.#o.changed?.();
			});
	}

	// ---- the picture ----------------------------------------------------------------------------------------------------

	#agents(): AgentIn[] {
		const hosted = [...this.#hosted.values()];
		const names = new Set(hosted.map((a) => a.name));
		return [
			...hosted,
			...[...this.#lanes.values()].filter((a) => !names.has(a.name)),
			...[...this.#expected.keys()].filter((n) => !names.has(n) && !this.#lanes.has(n)).map((name): AgentIn => ({ name, state: "queued" })),
		];
	}
	#proofNow(): Raw["proof"] {
		const [a, b] = [this.#ledgerProof, this.#proof];
		// the ledger counts whole seconds, so a tie goes to the run seen here
		const last = a && (!b || (a.at ?? 0) > (b.at ?? 0) + 1000) ? a : b;
		return last?.state === "green" && this.#codeAt > (last.at ?? 0) + (last === a ? 1000 : 0) ? { ...last, state: "stale" } : last;
	}
	raw(withCore = false): Raw {
		const context = this.#o.context?.();
		const todoPhase = this.#todos.length ? planPhase(this.#todos as { status?: string; phase?: string }[]) : undefined;
		const proof = this.#proofNow();
		return {
			now: this.#now(),
			goal: this.#goal,
			working: this.#working,
			checking: this.#checking,
			startedAt: this.#startedAt,
			endedAt: this.#endedAt,
			error: this.#error,
			aborted: this.#aborted,
			question: this.#question,
			...phaseFrom(this.#phase, this.#header, todoPhase),
			todos: this.#todos,
			agents: this.#agents(),
			tools: this.#tools,
			toolCount: this.#toolCount,
			files: this.#edited.size,
			...(proof ? { proof } : {}),
			...(this.#sentBack ? { sentBack: this.#sentBack } : {}),
			...(this.#gates ? { gates: this.#gates } : {}),
			runs: this.#runs,
			...(context ? { context } : {}),
			limits: this.#limits,
			...(this.#cost !== undefined ? { cost: this.#cost } : {}),
			notes: this.#notes.map((n) => ({ from: n.owner ?? "?", ...(n.to ? { to: n.to } : {}), text: n.text ?? "", at: (n.ts ?? 0) * 1000 })),
			core: withCore ? this.#coreModel() : null,
			extra: this.#extra,
			project: nodePath.basename(this.root),
			...(this.#branch ? { branch: this.#branch } : {}),
			...(this.#version ? { version: this.#version } : {}),
		};
	}
	view(withCore = false): View {
		return viewOf(this.raw(withCore));
	}
	#coreModel(): CoreModel | null {
		try {
			return this.#core.build(this.root, { sessionId: this.#o.session, openGates: openGateCount((this.#gates ?? []) as never), ...(this.#startedAt ? { since: this.#startedAt } : {}) });
		} catch {
			return null;
		}
	}
}

const EDITS = /^(?:edit|write|multiedit|ast_edit|notebookedit|apply_patch|hashline_edit)$/i;
/** The files one call changed: its path argument, or the file headers of a patch. */
export function editedPaths(tool: string, args: Record<string, unknown>): string[] {
	if (!EDITS.test(tool)) return [];
	const path = [args.path, args.file_path, args.notebook_path].find((p): p is string => typeof p === "string" && p !== "");
	if (path) return path.includes("://") ? [] : [path];
	const patch = [args.input, args.patch].find((p): p is string => typeof p === "string") ?? "";
	return [...patch.matchAll(/^(?:\*\*\* (?:Add|Update|Delete) File: |¶|\[)([^\s#\]]+)/gm)].map((m) => m[1]!);
}
