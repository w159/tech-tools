// One lead session, counted the same way in Pi, omp and Claude Code. The host reports its events (prompt, tools, replies,
// turn end); what only the disk knows (plan, phase, workers, run history) `read` parses out of the run folder. `view()`
// is what card.ts and board.ts draw. No host API, no Node, no timers: omp/live.ts (Pi, omp) and mod/host/feed.ts (Claude
// Code) own those. A bad file is an empty part of the picture, never an error.
import type { CoreModel } from './core';
import { coreOf } from './core-source';
import { openGateCount } from './gates';
import { ownPlan, planPhase } from './plan';
import { type Loop, loopLive, loopOf } from './loop';
import { type AgentIn, type BoardRow, doingOf, type GateGroup, type Raw, type ToolEvent, type View, viewOf } from './model';
import { denialOf, errorOf, fileId, goalOf, headerPhase, isCode, ledgerOf, phaseFrom, proofOf, questionOf, runsOf, sentBackOf } from './sources';
import { laneCalls, laneTool, laneToolOf, leadChannel, type Member, type Note, type RunFiles, sessionMembers, sessionNotes } from './workers';

const KEEP_TOOLS = 60;
/** Screenshots of what is being built, numbered in the order they were taken (atlas-orchestrate references/build-loop.md). */
const LOOKS = '.atlas/.run/looks';

export interface SessionOptions {
	/** The project: the folder that holds .atlas. */
	root: string;
	session: string;
	/** The lead's name on its channel (workers.ts leadName). */
	lead: string;
	files: RunFiles;
	/** Where the plugin is installed (its version, the scope matrix). */
	plugin: string;
	now: () => number;
	/** The picture may have changed. */
	changed?: () => void;
	context?: () => Raw["context"];
	/** The commands the host runs in the background now. */
	jobs?: () => AgentIn[];
}

export class Session {
	readonly root: string;
	protected readonly o: SessionOptions;

	// what the host reported
	#goal: string | undefined;
	#working = false;
	#checking = false;
	#jobs: AgentIn[] = [];
	#awaiting = false;
	#startedAt: number | undefined;
	/** When this run's prompt came: what the disk says from before it belongs to earlier work. */
	#since = 0;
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
	#expected = new Map<string, { role?: string; goal?: string }>();
	#lanes = new Map<string, AgentIn>();

	// what the disk said last
	#todos: BoardRow[] = [];
	#phase: string | undefined;
	#ledgerProof: Raw["proof"];
	#sentBack: string[] | undefined;
	#runs: Raw["runs"] = [];
	#notes: Note[] = [];
	#gates: GateGroup[] | undefined;
	/** Per turn: its last reply opened with the header; undefined while it has none. */
	#replies: (boolean | undefined)[] = [];
	#branch: string | undefined;
	#loop: Loop | undefined;
	#pictures: string[] = [];
	/** Pictures that were there before this session or this prompt: they show earlier work. shortcut: known by name, so one saved again under its old name stays hidden; read the file times if that happens. */
	#oldPictures = new Set<string>();

	constructor(options: SessionOptions) {
		this.o = options;
		this.root = options.root;
		this.#oldPictures = new Set(this.#pictureNames());
	}
	/** An event changed the picture. The host's copy reads the disk from here on, for as long as something moves. */
	protected touched(): void {
		this.o.changed?.();
	}

	get live(): boolean {
		return this.#working || this.#checking;
	}
	/** Something on screen moves without an event of the host: a turn, or a worker that outlives it. */
	get moving(): boolean {
		return this.busy || this.#jobs.length > 0;
	}
	/** Work of the lead, its workers or its loop: more than a job that only runs on. */
	get busy(): boolean {
		return this.live || this.agentsRunning || loopLive(this.#loop);
	}

	get loop(): Loop | undefined {
		return this.#loop;
	}
	/** The channel the lead and its workers talk on. */
	get channel(): string | undefined {
		return leadChannel(this.o.files, `${this.root}/.atlas/.run`, this.o.lead);
	}
	/** The lead ended its turn and a worker's result is to wake it. */
	get waiting(): boolean {
		return this.#awaiting;
	}

	get agentsRunning(): boolean {
		return this.#agents().some((a) => a.state === "running" || a.state === "queued");
	}

	// ---- events of the host ---------------------------------------------------------------------------------------------

	/** The person sent a message. Mid-turn it only steers: the clock and the figures go on. */
	prompt(text: string): void {
		const goal = goalOf(text, this.#goal);
		if (this.live) return void (this.#goal ??= goal);
		this.#goal = goal;
		this.#begin();
	}
	/** The agent loop runs. Without a prompt before it (a continuation, a worker's result) it is the last run that goes on: its figures stand and its clock leaves out the rest between. */
	start(): void {
		if (!this.live && this.#startedAt === undefined) this.#begin();
		else if (!this.live) {
			this.#startedAt! += Math.max(0, this.o.now() - (this.#endedAt ?? this.o.now()));
			this.#endedAt = this.#error = undefined;
			this.#aborted = false;
		}
		this.#checking = this.#awaiting = false;
		this.#working = true;
		this.touched();
	}
	#begin(): void {
		this.#working = true;
		this.#checking = false;
		this.#startedAt = this.#since = this.o.now();
		this.#endedAt = this.#error = this.#question = this.#header = this.#sentBack = undefined;
		this.#aborted = false;
		this.#tools = [];
		this.#toolCount = 0;
		this.#replies.push(undefined);
		this.#edited.clear();
		this.#oldPictures = new Set(this.#pictureNames());
		for (const [id, a] of this.#hosted) if (a.endedAt !== undefined) this.#hosted.delete(id);
		for (const [name, a] of this.#lanes) if (a.endedAt !== undefined) this.#lanes.delete(name);
		for (const name of this.#expected.keys()) if (!this.#lanes.has(name)) this.#expected.delete(name);
		this.touched();
	}
	tool(id: string, name: string, input: unknown): void {
		const { tool, target: seen } = laneToolOf(name, input);
		const args = (input ?? {}) as { name?: unknown; agent?: unknown };
		const target = seen || (/(?:agent|task)$/.test(tool) ? String(args.name || args.agent || "") : "");
		this.#toolCount += 1;
		this.#tools = [...this.#tools, { id, tool, ...(target ? { target } : {}), at: this.o.now() }].slice(-KEEP_TOOLS);
		this.o.changed?.();
	}
	/** `text` is the call's output: a refusal of Atlas says so in its own words. */
	toolEnd(id: string, name: string, input: unknown, failed: boolean, text = ""): void {
		const row = this.#tools.find((t) => t.id === id);
		const at = this.o.now();
		const denied = failed ? denialOf(text) : undefined;
		if (row) Object.assign(row, { endedAt: at, ...(failed ? { error: true } : {}), ...(denied ? { denied } : {}) });
		const args = (input ?? {}) as Record<string, unknown>;
		if (!failed) for (const path of editedPaths(name, args)) {
			this.#edited.add(path);
			if (isCode(path)) this.#codeAt = at;
		}
		const command = typeof args.command === "string" ? args.command : "";
		if (command && !denied) this.#proof = proofOf(command, failed, text, at) ?? this.#proof;
		this.touched();
	}
	/** A reply of the lead: its header names the phase, and it may ask the person something. */
	reply(text: string): void {
		if (!text.trim()) return;
		const phase = headerPhase(text);
		this.#replies[Math.max(0, this.#replies.length - 1)] = phase !== undefined;
		this.#header = phase ?? this.#header;
		this.#question = questionOf(text);
		this.o.changed?.();
	}
	/** The turn ended and the Stop gate reads the work. */
	check(): void {
		if (!this.live) return;
		this.#checking = true;
		this.o.changed?.();
	}
	/** The lead ended its turn and waits for its workers: their result wakes it. */
	wait(): void {
		this.#awaiting = true;
		this.#checking = false;
		this.o.changed?.();
	}
	/** The turn is over. */
	end(how: { error?: string; aborted?: boolean } = {}): void {
		if (!this.live) return;
		this.#working = this.#checking = this.#awaiting = false;
		this.#endedAt = this.o.now();
		this.#error = how.error === undefined ? undefined : errorOf(how.error);
		this.#aborted = how.aborted === true;
		for (const t of this.#tools) t.endedAt ??= this.#endedAt;
		this.touched();
	}
	/** The words of the error, where the host brings them after the end of the turn. */
	reason(text: string): void {
		if (this.#error === undefined || this.live) return;
		this.#error = errorOf(text);
		this.touched();
	}
	limits(next: { label: string; percent: number }[]): void {
		this.#limits = next;
	}
	/** Lines of the host for the board's overview. */
	extra(lines: { label: string; value: string }[]): void {
		this.#extra = lines;
		this.o.changed?.();
	}
	cost(dollars: number | undefined): void {
		this.#cost = dollars;
	}
	/** A worker the host runs itself (Pi's atlas_agent). */
	agent(id: string, patch: Partial<AgentIn>): void {
		this.#hosted.set(id, { name: id, state: "running", startedAt: this.o.now(), ...this.#hosted.get(id), ...patch });
		this.touched();
	}
	/** A tool call of a worker the host runs itself. */
	agentTool(id: string, name: string, input: unknown): void {
		const seen = this.#hosted.get(id);
		if (seen) this.agent(id, { doing: doingOf(laneToolOf(name, input)), calls: (seen.calls ?? 0) + 1 });
	}
	/** Workers that were sent off: queued until the registry lists them; `done` closes them all (a team was reaped). */
	expect(workers: readonly { name: string; role?: string; goal?: string }[], done = false): void {
		const at = this.o.now();
		for (const { name, ...about } of workers) {
			if (done) {
				const lane = this.#lanes.get(name);
				if (lane && lane.endedAt === undefined) this.#lanes.set(name, { ...lane, state: "done", endedAt: at });
				this.#expected.delete(name);
			} else if (!this.#lanes.has(name)) this.#expected.set(name, about);
		}
		this.touched();
	}
	/** What scripts/atlas_gates.py says now. */
	gates(groups: GateGroup[]): void {
		this.#gates = groups;
		this.o.changed?.();
	}

	// ---- the disk -------------------------------------------------------------------------------------------------------

	#pictureNames(): string[] {
		return this.o.files.names(`${this.root}/${LOOKS}`).filter((n) => /\.(?:png|jpe?g|webp|gif)$/i.test(n));
	}
	read(): void {
		this.#jobs = this.o.jobs?.() ?? [];
		this.#pictures = this.#pictureNames().filter((n) => !this.#oldPictures.has(n));
		const { session, files, lead } = this.o;
		const run = `${this.root}/.atlas/.run`;
		try {
			const items = JSON.parse(files.text(`${run}/todos.json`) || "{}").items;
			this.#todos = ownPlan((Array.isArray(items) ? items : []).filter((i: { archived?: boolean }) => !i.archived), session) as BoardRow[];
		} catch {
			// a half-written board: the last good rows stay
		}
		const ledger = ledgerOf(files.text(`${run}/phase/${fileId(session)}.json`));
		this.#phase = ledger.phase;
		this.#ledgerProof = ledger.proof;
		this.#sentBack = this.#startedAt === undefined ? undefined : sentBackOf(files.text(`${run}/stop-verdict.json`), session, this.#since - 1000);
		this.#runs = runsOf(files.text(`${this.root}/.atlas/memory/quality.json`));
		this.#branch = /^ref: refs\/heads\/(.+)$/m.exec(files.text(`${this.root}/.git/HEAD`))?.[1]?.trim();
		this.#loop = session ? loopOf(files.text(`${run}/loops/${fileId(session)}.json`)) : undefined;
		if (session) {
			this.#foldLanes(sessionMembers(files, run, lead), run);
			this.#notes = sessionNotes(files, run, lead);
		}
	}
	/** The registry forgets a team once it is reaped; the panel keeps what it saw until the next prompt. */
	#foldLanes(members: Member[], run: string): void {
		const { files } = this.o;
		const now = this.o.now();
		const listed = new Set(members.map((m) => m.name));
		const since = this.#since;
		for (const m of members) {
			const ended = m.ended !== undefined || m.exit !== undefined;
			if (ended && !this.#lanes.has(m.name) && (m.ended ?? 0) * 1000 < since) continue; // an earlier prompt's worker
			const tool = ended ? undefined : laneTool(files, run, m.name);
			const seen = this.#lanes.get(m.name);
			const calls = laneCalls(files, run, m.name).length;
			this.#lanes.set(m.name, {
				...this.#expected.get(m.name),
				...seen,
				name: m.name,
				state: ended ? (m.exit ? "failed" : "done") : "running",
				...(m.role ? { role: m.role } : {}),
				...(m.model ? { model: m.model } : {}),
				...(m.joined ? { startedAt: m.joined * 1000 } : seen?.startedAt ? {} : { startedAt: now }),
				...(ended ? { endedAt: seen?.endedAt ?? (m.ended ? m.ended * 1000 : now) } : {}),
				...(tool ? { doing: doingOf(tool) } : {}),
				...(calls ? { calls } : {}),
			});
			this.#expected.delete(m.name);
		}
		for (const [name, lane] of this.#lanes) if (!listed.has(name) && lane.endedAt === undefined) this.#lanes.set(name, { ...lane, state: "done", endedAt: now });
	}
	// ---- the picture ----------------------------------------------------------------------------------------------------

	#agents(): AgentIn[] {
		const hosted = [...this.#hosted.values()];
		const names = new Set(hosted.map((a) => a.name));
		return [
			...hosted,
			...[...this.#lanes.values()].filter((a) => !names.has(a.name)),
			...[...this.#expected].filter(([n]) => !names.has(n) && !this.#lanes.has(n)).map(([name, about]): AgentIn => ({ ...about, name, state: "queued" })),
		];
	}
	#proofNow(): Raw["proof"] {
		const [a, b] = [this.#ledgerProof, this.#proof];
		// the ledger counts whole seconds, so a tie goes to the run seen here
		const last = a && (!b || (a.at ?? 0) > (b.at ?? 0) + 1000) ? a : b;
		return last?.state === "green" && this.#codeAt > (last.at ?? 0) + (last === a ? 1000 : 0) ? { ...last, state: "stale" } : last;
	}
	raw(withCore = false): Raw {
		const context = this.o.context?.();
		const todoPhase = this.#todos.length ? planPhase(this.#todos as { status?: string; phase?: string }[]) : undefined;
		const proof = this.#proofNow();
		const version = /"version"\s*:\s*"([^"]+)"/.exec(this.o.files.text(`${this.o.plugin}/.claude-plugin/plugin.json`))?.[1];
		return {
			now: this.o.now(),
			goal: this.#goal,
			working: this.#working,
			checking: this.#checking,
			awaiting: this.#awaiting,
			startedAt: this.#startedAt,
			endedAt: this.#endedAt,
			error: this.#error,
			aborted: this.#aborted,
			question: this.#question,
			...phaseFrom(this.#phase, this.#header, todoPhase),
			todos: this.#todos,
			agents: this.#agents(),
			jobs: this.#jobs,
			tools: this.#tools,
			toolCount: this.#toolCount,
			files: this.#edited.size,
			code: [...this.#edited].some(isCode),
			...(proof ? { proof } : {}),
			...(this.#sentBack ? { sentBack: this.#sentBack } : {}),
			...(this.#gates ? { gates: this.#gates } : {}),
			runs: this.#runs,
			...(context ? { context } : {}),
			limits: this.#limits,
			...(this.#cost !== undefined ? { cost: this.#cost } : {}),
			notes: this.#notes.map((n) => ({ from: n.owner ?? "?", ...(n.to ? { to: n.to } : {}), text: n.text ?? "", at: (n.ts ?? 0) * 1000 })),
			core: withCore ? this.#coreModel() : null,
			...(this.#loop ? { loop: this.#loop } : {}),
			...(this.#pictures.length ? { looks: { count: this.#pictures.length, newest: `${LOOKS}/${this.#pictures.at(-1)}` } } : {}),
			extra: this.#extra,
			project: this.root.split("/").pop() || this.root,
			...(this.#branch ? { branch: this.#branch } : {}),
			...(version ? { version } : {}),
		};
	}
	view(withCore = false): View {
		return viewOf(this.raw(withCore));
	}
	#coreModel(): CoreModel | null {
		try {
			return coreOf(this.o.files, this.root, this.o.plugin, {
				session: this.o.session,
				lead: this.o.lead,
				openGates: openGateCount(this.#gates ?? []),
				header: { ok: this.#replies.filter(Boolean).length, total: this.#replies.filter((r) => r !== undefined).length },
				dispatches: [...this.#hosted.values()].map((a) => ({ name: a.name, type: a.role, scope: a.scope, model: a.model, at: a.startedAt })),
				...(this.#since ? { since: this.#since } : {}),
			});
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
