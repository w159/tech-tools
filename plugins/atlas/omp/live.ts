/**
 * The Session of mod/ui/session.ts on Node, for the Pi and omp panels: it reads <root>/.atlas with node:fs on a timer
 * that runs while something moves and is off at rest, and runs atlas_gates.py after tool calls. Never throws into the host.
 */
import { execFile } from "node:child_process";
import { closeSync, existsSync, fstatSync, openSync, readFileSync, readSync, readdirSync, statSync } from "node:fs";
import * as nodePath from "node:path";
import { readGates } from "../mod/ui/gates";
import type { AgentIn, GateGroup, Raw } from "../mod/ui/model";
import { Session } from "../mod/ui/session";
import { leadName, type RunFiles, TAIL_BYTES } from "../mod/ui/workers";
import { boardRoot } from "./board-root";
import { pluginRoot, pluginScript } from "./plugin-path";

const POLL_MS = 1000;
const GATES_MS = 3000;

export interface LiveOptions {
	cwd: string;
	session: string;
	env?: Record<string, string | undefined>;
	/** The picture may have changed: ask the host for a repaint. */
	changed?: () => void;
	context?: () => Raw["context"];
	jobs?: () => AgentIn[];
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
const gatesNow = async (session: string, root: string): Promise<GateGroup[]> => readGates(await spawnText(["python3", pluginScript("atlas_gates.py"), "--session", session, "--root", root, "--json"]));

function tailOf(path: string, size: number): string {
	const fd = openSync(path, "r");
	try {
		const buf = Buffer.alloc(Math.min(size, TAIL_BYTES));
		readSync(fd, buf, 0, buf.length, Math.max(0, fstatSync(fd).size - buf.length));
		return buf.toString("utf8");
	} finally {
		closeSync(fd);
	}
}

/** The run folder on disk; a file is read again only when its size or time moved. */
export class DiskFiles implements RunFiles {
	#seen = new Map<string, { key: string; text: string }>();
	#read(path: string, how: string, get: (size: number) => string): string {
		const id = `${how}${path}`;
		try {
			const st = statSync(path);
			const key = `${st.size}:${st.mtimeMs}`;
			const hit = this.#seen.get(id);
			if (hit?.key === key) return hit.text;
			const text = get(st.size);
			this.#seen.set(id, { key, text });
			return text;
		} catch {
			this.#seen.delete(id);
			return "";
		}
	}
	text(path: string): string {
		return this.#read(path, "", () => readFileSync(path, "utf8"));
	}
	tail(path: string): string {
		return this.#read(path, "tail:", (size) => tailOf(path, size));
	}
	names(dir: string): string[] {
		try {
			return readdirSync(dir).sort();
		} catch {
			return [];
		}
	}
}

export class LiveSession extends Session {
	readonly #gatesOf: NonNullable<LiveOptions["gates"]>;
	#timer: ReturnType<typeof setInterval> | undefined;
	#disposed = false;
	#gatesAt = 0;
	#gatesBusy = false;
	#gatesDue = false;

	constructor(options: LiveOptions) {
		const { cwd, session, env = process.env, now = Date.now, gates, ...host } = options;
		super({ root: boardRoot(cwd, env), session, lead: leadName(session, env), files: new DiskFiles(), plugin: pluginRoot(), now, ...host });
		this.#gatesOf = gates ?? gatesNow;
		this.read();
		this.#refreshGates();
	}

	/** Keep reading while something moves. */
	protected override touched(): void {
		if (this.#disposed) return;
		if (this.moving && !this.#timer) {
			this.#timer = setInterval(() => this.#poll(), POLL_MS);
			this.#timer.unref?.();
		}
		super.touched();
	}
	#poll(): void {
		this.read();
		if (this.#gatesDue) this.#refreshGates();
		if (!this.moving) {
			clearInterval(this.#timer);
			this.#timer = undefined;
		}
		super.touched();
	}
	override toolEnd(...call: Parameters<Session["toolEnd"]>): void {
		this.#gatesDue = true;
		super.toolEnd(...call);
	}
	override end(how?: Parameters<Session["end"]>[0]): void {
		if (!this.live) return;
		super.end(how);
		this.#gatesAt = 0;
		this.refresh();
	}
	/** Read again now (the turn ended, a panel opened, a test). */
	refresh(): void {
		this.read();
		this.#refreshGates();
		this.touched();
	}
	dispose(): void {
		this.#disposed = true;
		clearInterval(this.#timer);
	}
	#refreshGates(): void {
		const { now, session } = this.o;
		if (this.#gatesBusy || this.#disposed || now() - this.#gatesAt < GATES_MS || !existsSync(nodePath.join(this.root, ".atlas"))) return;
		this.#gatesBusy = true;
		this.#gatesDue = false;
		this.#gatesAt = now();
		this.#gatesOf(session || "-", this.root)
			.then((groups) => {
				if (!this.#disposed) this.gates(groups);
			})
			.catch(() => {}) // the last reading stays; with none the card says no gate has run
			.finally(() => {
				this.#gatesBusy = false;
			});
	}
}
