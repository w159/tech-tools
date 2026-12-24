#!/usr/bin/env node
// Runs one Pi worker (an atlas_agent child or a tmux seat) as a durable task, so a worker that dies picks up where it
// stopped instead of starting over.
//
// Pi Durable (@earendil-works/pi-durable, README "Persist and Resume") keeps the run: what was asked, which attempt it
// is on, how often it crashed, and the finished report. Pi itself does the work with its session saved, because the
// Durable harness has no Pi extensions, so none of the Atlas gates, connectors or skills would run inside it.
//
//   node durable-worker.mjs --dir <run dir> [--text] [--prompt-file <file> -- <pi command> [args...]]
//
// The same command starts a run, resumes one that was cut off, and returns the report of one that finished (without a
// model call). With --dir alone it resumes what is stored there. Output is Pi's JSON event stream; --text prints the
// final report only. Exit: 0 report delivered, 1 the run failed, 75 cut off and resumable.
import { execFileSync, spawn } from "node:child_process";
import { closeSync, existsSync, mkdirSync, openSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync, writeSync } from "node:fs";
import { basename, join, resolve } from "node:path";

const MAX_CRASHES = 3; // relaunches of a Pi child that died, within one life of this process
const BACKOFF_MS = 1_000;
const KILL_GRACE_MS = 5_000;
const RESUMABLE = 75; // sysexits EX_TEMPFAIL

/** Pi answers a dangling tool call with "No result provided" (pi-ai dist/api/transform-messages.js), and a model takes
 * that as "it did not run". Measured: 2 of 3 reports right with a bare "continue", 3 of 3 with this text. */
const RESUME =
	"You were cut off in the middle of this task and are continuing in the same session. Your earlier steps above are done: do not repeat them. " +
	"The last tool call may have partly or fully run even if it shows no result, so check its effect before you run it again. " +
	"Finish the task and end with the report it asks for.";

function parseArgs(argv) {
	const options = { text: false };
	for (let i = 0; i < argv.length; i++) {
		const arg = argv[i];
		if (arg === "--") {
			options.command = argv.slice(i + 1);
			break;
		}
		if (arg === "--text") options.text = true;
		else if (arg === "--dir") options.dir = argv[++i];
		else if (arg === "--prompt-file") options.promptFile = argv[++i];
		else throw new Error(`unknown option ${arg}`);
	}
	if (!options.dir) throw new Error("--dir is required");
	return options;
}

const alive = (pid) => {
	try {
		process.kill(pid, 0);
		return true;
	} catch (error) {
		return error.code === "EPERM";
	}
};

/** One process drives a run. A second one (the lead came back while the first still works) waits for it. */
async function lock(dir) {
	const file = join(dir, "worker.pid");
	for (;;) {
		try {
			const fd = openSync(file, "wx");
			writeSync(fd, String(process.pid));
			closeSync(fd);
			return () => rmSync(file, { force: true });
		} catch (error) {
			if (error.code !== "EEXIST") throw error;
		}
		let owner = 0;
		try {
			owner = Number(readFileSync(file, "utf8"));
			if (!owner && Date.now() - statSync(file).mtimeMs < 5_000) owner = process.pid; // being written right now
		} catch {
			continue; // released in between
		}
		if (owner && alive(owner)) await new Promise((done) => setTimeout(done, 500));
		else rmSync(file, { force: true });
	}
}

/** A worker killed outright leaves its Pi child running. Two of them on one session would do the work twice. */
async function reapOrphan(dir) {
	const file = join(dir, "pi.pid");
	let pid = 0;
	try {
		pid = Number(readFileSync(file, "utf8"));
	} catch {
		return;
	}
	const ours = () => {
		try {
			return pid > 1 && execFileSync("ps", ["-ww", "-o", "command=", "-p", String(pid)], { encoding: "utf8" }).includes(join(dir, "session"));
		} catch {
			return false; // gone, or another program has the pid now
		}
	};
	for (const signal of ["SIGTERM", "SIGKILL"]) {
		for (let tries = 0; tries < 50 && ours(); tries++) {
			if (!tries) process.kill(pid, signal);
			await new Promise((done) => setTimeout(done, 100));
		}
	}
	rmSync(file, { force: true });
}

const hasSession = (dir) => existsSync(dir) && readdirSync(dir).some((name) => name.endsWith(".jsonl"));

/** The reader may be gone (the lead died): the work goes on, its report is stored. */
let readerGone = false;
process.stdout.on("error", () => (readerGone = true));
const say = (line) => {
	if (!readerGone) process.stdout.write(`${line}\n`);
};

let child; // the running Pi process, for signals
let stopping; // set once this process was told to stop

let latest; // the command line given now: the stored one may name a Pi that was upgraded away since

/** Run Pi once over the saved session. Resolves with how it ended and the last thing it said. */
function runPi(input, dir, text) {
	const sessions = join(dir, "session");
	const resuming = hasSession(sessions);
	const [command, ...args] = latest ?? input.command;
	const argv = [...args, "--mode", "json", "--session-dir", sessions, "--session-id", input.id, "--", resuming ? RESUME : input.prompt];
	const env = { ...process.env, ATLAS_PI_RUN: dir, ...(resuming && { ATLAS_PI_RESUMED: "1" }) };
	return new Promise((done) => {
		const end = { report: "", error: undefined, settled: false };
		let pending = "";
		let stderr = "";
		child = spawn(command, argv, { cwd: input.cwd, env, stdio: ["ignore", "pipe", "pipe"] });
		if (child.pid) writeFileSync(join(dir, "pi.pid"), String(child.pid));
		const read = (line) => {
			if (!line.trim()) return;
			let event;
			try {
				event = JSON.parse(line);
			} catch {
				return;
			}
			if (!text) say(line);
			if (event.type === "agent_settled") end.settled = true;
			if (event.type !== "message_end" || event.message?.role !== "assistant") return;
			const { content = [], stopReason, errorMessage } = event.message;
			end.report = content.map((part) => (part.type === "text" ? part.text : "")).join("") || end.report;
			end.error = stopReason === "error" || stopReason === "aborted" ? errorMessage || `stopped: ${stopReason}` : undefined;
		};
		child.stdout.setEncoding("utf8").on("data", (chunk) => {
			const lines = (pending + chunk).split("\n");
			pending = lines.pop();
			lines.forEach(read);
		});
		child.stderr.setEncoding("utf8").on("data", (chunk) => {
			// the first lines usually name the cause, the last ones the failure
			stderr += chunk;
			if (stderr.length > 4_000) stderr = `${stderr.slice(0, 2_000)}\n[...]\n${stderr.slice(-2_000)}`;
		});
		child.on("error", (error) => done({ ...end, error: error.message, crashed: false }));
		child.on("exit", () => {
			// a grandchild can hold the pipes open after a kill; drop them so "close" still fires
			if (stopping) child.stdout.destroy(), child.stderr.destroy();
		});
		child.on("close", (code, signal) => {
			read(pending);
			rmSync(join(dir, "pi.pid"), { force: true });
			const crashed = Boolean(signal) || (code !== 0 && !end.error && !end.settled);
			done({ ...end, crashed, error: end.error ?? (code === 0 ? undefined : stderr.trim() || `pi ended with ${signal ?? `exit ${code}`}`) });
		});
	});
}

/** The run as a durable task. A phase reruns from its top after a crash, and `run` looks at the saved session to see
 * whether it starts or continues, so a rerun never repeats finished steps. */
function workerTask(defineTask, dir, text) {
	return defineTask({
		name: "atlas.pi-worker",
		version: 1,
		initial: () => ({ phase: "run", crashes: 0 }),
		phases: {
			run: async (task, runtime, context) => {
				const { crashes } = task.state.checkpoint;
				const end = await runPi(task.input, dir, text);
				if (stopping) return stopping.wait; // told to stop: leave the checkpoint for the next start
				if (end.crashed && crashes + 1 < MAX_CRASHES) {
					process.stderr.write(`atlas: the worker died (${end.error}); resuming it from its saved session\n`);
					return runtime.sleepUntil(runtime.now() + BACKOFF_MS * 2 ** crashes, { phase: "run", crashes: crashes + 1 }, context);
				}
				const result = { report: end.report, error: end.error ?? null, crashes };
				await runtime.commit(() => ({ status: "terminal", outcome: { status: "completed", result } }), context);
			},
		},
		abort: (_task, runtime, context) => runtime.commit(() => ({ status: "terminal", outcome: { status: "aborted" } }), context),
	});
}

/** What a new run is made of. Its id is the folder's name, which is also the Pi session id. */
function newInput(options, dir) {
	const prompt = options.promptFile && readFileSync(options.promptFile, "utf8");
	if (!options.command?.length || !prompt) throw new Error(`nothing is stored in ${dir}: pass --prompt-file and the pi command`);
	return { id: basename(dir).replace(/[^\w.-]/g, "_"), cwd: process.cwd(), command: options.command, prompt };
}

function finish(result, text, replayed) {
	if (text) say([result.report, result.error].filter(Boolean).join("\n"));
	else say(JSON.stringify({ type: "atlas_run_end", ...result, replayed }));
	return result.error ? 1 : 0;
}

/** Without pi-durable (a local checkout: Pi does not install its dependencies) the same steps over a plain file. What is
 * lost is the crash count across restarts and SQLite's atomic writes, not the resume: that lives in Pi's session. */
async function runPlain(options, dir) {
	const file = join(dir, "run-plain.json");
	const saved = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : { input: newInput(options, dir) };
	if (saved.result && !saved.result.error) return finish(saved.result, options.text, true);
	const store = (result) => {
		writeFileSync(`${file}.tmp`, JSON.stringify({ input: saved.input, result }), { mode: 0o600 });
		renameSync(`${file}.tmp`, file);
	};
	store();
	for (let crashes = 0; ; crashes++) {
		const end = await runPi(saved.input, dir, options.text);
		if (stopping) return RESUMABLE;
		if (end.crashed && crashes + 1 < MAX_CRASHES) {
			await new Promise((done) => setTimeout(done, BACKOFF_MS * 2 ** crashes));
			continue;
		}
		const result = { report: end.report, error: end.error ?? null, crashes };
		store(result);
		return finish(result, options.text, false);
	}
}

async function main() {
	const options = parseArgs(process.argv.slice(2));
	const dir = resolve(options.dir);
	latest = options.command;
	let halt;
	const halted = new Promise((done) => (halt = done));
	for (const signal of ["SIGTERM", "SIGINT", "SIGHUP"]) {
		process.on(signal, () => {
			if (stopping) return;
			if (!child || child.exitCode !== null || child.signalCode) process.exit(RESUMABLE); // nothing runs: all is stored
			stopping = { wait: new Promise(() => {}) };
			child.once("close", halt);
			child.kill("SIGTERM");
			setTimeout(() => child.kill("SIGKILL"), KILL_GRACE_MS).unref();
		});
	}
	mkdirSync(dir, { recursive: true, mode: 0o700 });
	const unlock = await lock(dir);
	try {
		await reapOrphan(dir);
		const durable = await Promise.all([
			import("@earendil-works/chord/context"),
			import("@earendil-works/pi-durable"),
			import("@earendil-works/pi-durable/storage/sqlite/node"),
		]).catch((error) => {
			if (error.code !== "ERR_MODULE_NOT_FOUND") throw error;
		});
		return durable ? await runDurable(options, dir, durable, halted) : await runPlain(options, dir);
	} finally {
		unlock();
	}
}

async function runDurable(options, dir, [{ BACKGROUND_CONTEXT: context }, { createRegistry, defineExtension, defineTask, Harness }, { openNodeSqliteStorage }], halted) {
	const storage = await openNodeSqliteStorage(join(dir, "run.sqlite"));
	const Worker = workerTask(defineTask, dir, options.text);
	const registry = createRegistry();
	registry.install(defineExtension({ name: "atlas", tasks: [Worker] }));
	const harness = await Harness.open(
		storage,
		{
			registry,
			models: () => {
				throw new Error("the durable worker calls no model itself");
			},
			onReport: (report) => process.stderr.write(`atlas: durable ${report.kind}: ${report.error?.message ?? report.error ?? ""}\n`),
		},
		context,
	);
	const root = await harness.root(context);
	const { items } = await storage.scanTasks({ order: "descending" }, 1, undefined, context);
	const last = items[0];
	let id = last?.id;
	const finished = last?.state.status === "terminal" && last.state.outcome.status === "completed" && !last.state.outcome.result.error;
	// A run that ended in an error is tried again over the same session: its finished steps stay done.
	if (!last || (last.state.status === "terminal" && !finished)) {
		const input = last?.input ?? newInput(options, dir);
		id = await harness.commit((tx) => tx.createTask(Worker, input, { ownership: { kind: "conversation", conversationId: root.id }, conversationId: root.id }), context);
	}
	harness.resume();
	const settled = await Promise.race([harness.waitForTask(id, context), halted]);
	await Promise.race([harness.close(context), new Promise((done) => setTimeout(done, 2_000))]);
	if (!settled) return RESUMABLE;
	const { outcome } = settled.state;
	const result = outcome.status === "completed" ? outcome.result : { report: "", error: outcome.error?.message ?? outcome.reason ?? `the run ended ${outcome.status}` };
	return finish(result, options.text, Boolean(finished));
}

// node:sqlite prints an "experimental" notice that would end up in the lead's error text.
process.removeAllListeners("warning");
process.on("warning", (warning) => warning.name !== "ExperimentalWarning" && process.stderr.write(`${warning.stack}\n`));

main().then(
	(code) => {
		process.exitCode = code;
		process.stdout.write("", () => process.exit(code));
	},
	(error) => {
		process.stderr.write(`atlas: ${error?.stack ?? error}\n`);
		process.exit(1);
	},
);
