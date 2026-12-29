import { afterAll, expect, mock, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as tuiStub from "./tui-stub.ts";

// A bun mock is shared by every test file, so the keys are the ones the other screens stand in for, plus ours.
const KEYS: Record<string, string> = { right: "\x1b[C", left: "\x1b[D", up: "\x1b[A", down: "\x1b[B", tab: "\t", "shift+tab": "\x1b[Z", escape: "\x1b", enter: "\r", space: " ", "ctrl+c": "\x03", q: "q", s: "s", r: "r", y: "y", n: "n" };
mock.module("@earendil-works/pi-tui", () => ({ ...tuiStub, matchesKey: (data: string, id: string) => data === KEYS[id] }));

delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_PROOF;

const { board } = await import("./kit.ts");
const { checksIn, claimsDone, proofReminder, registerProof } = await import("./proof.ts");

const home = mkdtempSync(join(tmpdir(), "atlas-pi-proof-"));
afterAll(() => rmSync(home, { recursive: true, force: true }));
writeFileSync(join(home, "a.ts"), "");

const plain = (lines: string[]) => lines.map((l) => l.replace(/\x1b\[[0-9;]*m/g, ""));

function host(branch: any[] = []) {
	const events: Record<string, any> = {};
	const commands: Record<string, any> = {};
	const renderers: Record<string, any> = {};
	const h = { events, commands, renderers, branch, component: undefined as any, closed: false, labels: {} } as any;
	registerProof(
		{ on: (name: string, handler: any) => void (events[name] = handler) } as any,
		{
			appendEntry: (customType: string, data: any) => branch.push({ type: "custom", customType, data }),
			registerEntryRenderer: (type: string, renderer: any) => (renderers[type] = renderer),
			registerCommand: (name: string, command: any) => (commands[name] = command),
			registerShortcut: (key: string) => (h.shortcut = key),
			setLabel: (id: string, label: string) => (h.labels[id] = label),
		} as any,
	);
	h.ctx = {
		cwd: home,
		mode: "tui",
		sessionManager: { getBranch: () => branch, getLabel: (id: string) => h.labels[id] },
		ui: {
			custom: (factory: any) =>
				new Promise<void>((done) => {
					h.component = factory({ requestRender() {}, terminal: { rows: 40 } }, {}, {}, () => ((h.closed = true), done()));
				}),
		},
	};
	h.say = (text: string, source = "interactive") => events.input({ text, source }, h.ctx);
	h.tool = (toolName: string, input: any, extra: any = {}) => events.tool_result({ toolName, input, content: [{ type: "text", text: "" }], isError: false, ...extra }, h.ctx);
	h.run = (command: string, code = 0) => h.tool("bash", { command }, { isError: code !== 0, structuredContent: { exit_code: code } });
	h.reply = (text: string) => {
		events.message_end({ message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text }] } }, h.ctx);
		events.agent_settled({}, h.ctx);
	};
	h.warnings = () => branch.filter((e) => e.customType === "atlas-proof-warning").map((e) => e.data.text);
	return h;
}

async function started(branch: any[] = []) {
	const h = host(branch);
	await h.events.session_start({}, h.ctx);
	return h;
}

test("a check counts only when its failure would fail the command", () => {
	for (const line of ["bun test ./pi", "cd x && npm run typecheck", "tsc --noEmit && eslint . 2>&1", "set -e\nbun test\necho ok", "set -o pipefail; cargo test | tail", "python3 -m pytest -q", "./scripts/gate.sh", "FOO=1 bun run build", "make", `bash -lc "swift test"`])
		expect([line, checksIn(line).some((c) => c.counts)]).toEqual([line, true]);
	for (const line of ["bun test | tail -5", "bun test || true", "bun test; true", "bun test && echo ok || echo no", "bun test\necho done", "(bun test) || true", "bun test &"])
		expect([line, checksIn(line).map((c) => c.counts)]).toEqual([line, [false]]);
	for (const line of ["ls", "git commit -m 'bun test'", "echo bun test", "bash -n x.sh", "node --check a.js", "tsc --version", "npm install", "make clean"]) expect([line, checksIn(line)]).toEqual([line, []]);
});

test("edits are unproven until a check passes after them", async () => {
	const h = await started();
	expect(board().proof.state).toBe("clean");
	h.tool("write", { path: "notes.md" });
	h.tool("edit", { path: "gone.ts" }, { isError: true });
	expect(board().proof.state).toBe("clean");
	h.tool("edit", { path: join(home, "a.ts") });
	expect(board().proof).toMatchObject({ state: "unproven", files: ["a.ts"] });
	h.run("bun test | tail");
	expect(board().proof.state).toBe("unproven");
	h.run("bun test", 1);
	expect(board().proof).toMatchObject({ state: "failed", check: "bun test" });
	h.run("bun test");
	expect(board().proof).toMatchObject({ state: "proven", files: ["a.ts"] });
	h.tool("mcp__lean_ctx__ctx_patch", { ops: [{ path: "b.ts" }] });
	expect(board().proof).toMatchObject({ state: "unproven", files: ["b.ts"] });
	h.tool("ctx_execute", { language: "shell", code: "bun test" }, { isError: true, content: [{ type: "text", text: "Exit code: 1" }] });
	expect(board().proof.state).toBe("failed");
});

test("a background check counts when it ends, unless a file changed meanwhile", async () => {
	const h = await started();
	const end = (id: string, status = "completed") => h.events.message_end({ message: { role: "custom", customType: "background-task-notification", details: { id, status, exitCode: status === "completed" ? 0 : 1 } } }, h.ctx);
	const launch = (id: string) => h.tool("bg_run", { command: "bun test" }, { details: { task: { id } } });
	h.tool("edit", { path: "a.ts" });
	launch("1");
	expect(board().proof.state).toBe("unproven");
	h.tool("edit", { path: "a.ts" });
	end("1");
	expect(board().proof.state).toBe("unproven");
	launch("2");
	end("2");
	expect(board().proof.state).toBe("proven");
});

test("asks come from what the owner typed; only the owner closes them", async () => {
	const h = await started();
	h.say("fix the footer\nand more detail");
	h.say("x".repeat(300));
	for (const skipped of ["continue", "OK.", "keep going", "/proof", "!ls", "yes"]) h.say(skipped);
	h.say("from an extension", "extension");
	expect(board().asks.map((a) => a.text)).toEqual(["fix the footer", "x".repeat(160)]);
	h.reply("All done.");
	expect(board().asks.every((a) => !a.done)).toBe(true);
	expect(h.warnings()).toEqual([]); // nothing edited, nothing to prove
});

test("a claim without proof warns the owner once, naming the files", async () => {
	expect(claimsDone("Fixed the bug.")).toBe(true);
	for (const text of ["It is not done yet.", "I will report once it is verified.", "STATUS: PARTIAL\nThe parser is done.", "```\ndone\n```", "Is it fixed?"]) expect([text, claimsDone(text)]).toEqual([text, false]);
	const h = await started();
	h.tool("edit", { path: "a.ts" });
	h.reply("Done, it works.");
	h.events.agent_settled({}, h.ctx);
	expect(h.warnings()).toEqual(["Claimed done without proof (no passing check since the change): a.ts"]);
	const line = h.renderers["atlas-proof-warning"]({ data: { text: h.warnings()[0] } }, {}, {}).render(40);
	expect(line.length).toBe(1);
	expect(tuiStub.visibleWidth(line[0])).toBeLessThanOrEqual(40);
	expect(proofReminder()).toContain("a.ts");
	h.run("bun test");
	h.reply("Done.");
	expect(h.warnings().length).toBe(1);
	expect(proofReminder()).toBeUndefined();
});

test("the branch rebuilds proof and asks, so /tree and /resume are right", async () => {
	const first = await started();
	first.say("add the guard");
	first.tool("edit", { path: "a.ts" });
	const at = first.branch.length;
	first.run("bun test");
	const h = await started([...first.branch]);
	expect(board().proof.state).toBe("proven");
	h.branch.splice(at);
	await h.events.session_tree({}, h.ctx);
	expect(board().proof.state).toBe("unproven");
	expect(proofReminder()).toContain("add the guard");
});

test("the overlay fits any width and toggles an ask by key and by click", async () => {
	const h = await started();
	h.say("first ask that is long ".repeat(10));
	h.say("second ask");
	for (let i = 0; i < 9; i++) h.tool("write", { path: `src/a-rather-long-directory-name/file-number-${i}.ts` });
	h.run("bun test ./pi --timeout 20000 && tsc --noEmit -p tsconfig.json", 1);
	expect(h.shortcut).toBe("ctrl+alt+p");
	const done = h.commands.proof.handler("", h.ctx);
	await Bun.sleep(10);
	for (const width of [60, 100, 160]) {
		const lines = h.component.render(width);
		expect(lines.length).toBeLessThanOrEqual(22);
		for (const l of lines) expect(tuiStub.visibleWidth(l)).toBeLessThanOrEqual(width);
	}
	const lines = plain(h.component.render(100));
	if (process.env.ATLAS_SHOW) console.log(lines.join("\n"));
	expect(lines.join("\n")).toContain("failed");

	h.component.handleInput(" ");
	expect(board().asks.map((a) => a.done)).toEqual([false, true]);
	const row = lines.findIndex((l) => l.includes("[ ] first ask"));
	h.component.handleMouse({ type: "click", button: "left", x: 10, y: row });
	expect(board().asks[0]!.done).toBe(true);
	const foot = plain(h.component.render(100));
	const y = foot.findIndex((l) => l.includes("esc close"));
	h.component.handleMouse({ type: "click", button: "left", x: foot[y]!.indexOf("esc close"), y });
	await done;
	expect(h.closed).toBe(true);
});

test("workers and the knob register nothing", () => {
	for (const name of ["ATLAS_PI_WORKER", "ATLAS_PI_PROOF"]) {
		process.env[name] = name === "ATLAS_PI_PROOF" ? "off" : "1";
		try {
			expect(Object.keys(host().events)).toEqual([]);
		} finally {
			delete process.env[name];
		}
	}
});

test("a turn that proved the work gets one mark in the tree, and the owner's label stays", async () => {
	const h = await started();
	const turn = (id: string) => h.events.turn_end({ messageEntryId: id }, h.ctx);
	turn("e0");
	h.tool("edit", { path: join(home, "a.ts") });
	turn("e1");
	h.run("bun test", 1);
	turn("e2");
	h.run("bun test");
	h.events.turn_end({ messageEntryId: "tools", toolResultEntryIds: ["r"] }, h.ctx);
	turn("e3");
	turn("e4");
	expect(h.labels).toEqual({ e3: "checks passed: bun test" });
	h.labels.e5 = "mine";
	h.tool("edit", { path: join(home, "a.ts") });
	h.run("bun test");
	turn("e5");
	expect(h.labels.e5).toBe("mine");
	// a session opened again does not mark the same proof twice
	const again = await started(h.branch);
	again.events.turn_end({ messageEntryId: "e6" }, again.ctx);
	expect(again.labels).toEqual({});
});
