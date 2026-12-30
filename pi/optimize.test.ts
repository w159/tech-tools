import { afterAll, afterEach, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { resetBoard } from "./kit.ts";
import { cleaned, optimizer, registerOptimize } from "./optimize.ts";
import { likely, projectAt } from "./optimize-files.ts";
import { RULES, requestFor } from "./optimize-rules.ts";

afterEach(() => {
	delete process.env.ATLAS_PI_OPTIMIZE;
	resetBoard();
});

const DRAFT = "make the login thing better it is slow and also src/auth.ts throws sometimes";
function mount(options: { fail?: boolean; entries?: any[]; cwd?: string } = {}) {
	let text = DRAFT;
	const asked: any[] = [];
	const told: string[] = [];
	const usage: any[] = [];
	let answer: ((reply: any) => void) | undefined;
	const waiting = async () => {
		for (let i = 0; !answer && i < 400; i++) await Bun.sleep(5);
		if (!answer) throw new Error("the model was not asked");
	};
	const heard = async () => {
		for (let i = 0; !told.length && i < 400; i++) await Bun.sleep(5);
	};
	const reply = async (message: any) => {
		await waiting();
		const send = answer!;
		answer = undefined;
		send({ provider: "p", model: "m", usage: {}, ...message });
		await Bun.sleep(0);
	};
	const ctx: any = {
		cwd: options.cwd ?? "/x/shop",
		model: { id: "m", provider: "p" },
		modelRegistry: {
			streamSimple: (model: any, context: any, opts: any) => {
				asked.push({ model, context: { ...context, messages: [...context.messages] }, opts });
				return { result: () => (options.fail ? Promise.reject(new Error("offline")) : new Promise((resolve) => (answer = resolve))) };
			},
		},
		sessionManager: { getBranch: () => options.entries ?? [] },
		ui: { getEditorText: () => text, setEditorText: (next: string) => (text = next), notify: (said: string) => told.push(said) },
	};
	let draws = 0;
	const optimize = optimizer(ctx, { appendUsage: (u: any) => usage.push(u) } as any, () => draws++);
	return {
		optimize, asked, told, usage, ctx,
		text: () => text,
		type: (next: string) => (text = next),
		draws: () => draws,
		answer: async (text: string, stopReason = "stop") => {
			await reply({ stopReason, errorMessage: "overloaded", content: [{ type: "text", text }] });
		},
		waiting,
		heard,
	};
}

test("always in the bar; loud once there is something to rewrite, and a click on nothing says what is missing", () => {
	const m = mount();
	expect(m.optimize.button()).toMatchObject({ label: "Optimize", state: "ready" });
	for (const [typed, said] of [["", "Type what you want first"], ["fix", "too short"], ["abcdefghijkl", "too short"], ["/deck and more words", "A command is run as it is"], ["!ls -la /tmp", "A command is run as it is"]] as const) {
		m.type(typed);
		expect(m.optimize.button()).toMatchObject({ label: "Optimize", state: "idle" });
		m.optimize.button()!.act();
		expect(m.told.at(-1)).toContain(said);
		expect(m.text()).toBe(typed);
	}
	expect(m.asked).toHaveLength(0);
	// a path at the start is part of a request, not a command
	m.type("/Users/me/shot.png shows the sidebar on top of the text, fix it");
	expect(m.optimize.button()?.state).toBe("ready");
	m.type("fix the login");
	expect(m.optimize.button()?.state).toBe("ready");
	m.ctx.model = undefined;
	m.optimize.button()!.act();
	expect(m.told.at(-1)).toContain("no model is selected");
	process.env.ATLAS_PI_OPTIMIZE = "off";
	expect(m.optimize.button()).toBeUndefined();
});

test("a click puts the reworked prompt in the box, sends nothing, and the same button brings the old words back", async () => {
	const m = mount({ entries: [{ type: "message", message: { role: "user", content: "the checkout is next" } }] });
	m.optimize.button()!.act();
	expect(m.optimize.button()).toMatchObject({ label: "Stop optimizing", state: "busy" });
	await m.waiting();
	expect(m.asked[0].opts.reasoning).toBe("low"); // without a level Pi turns thinking off, which some models refuse
	expect(m.asked[0].context.tools).toBeUndefined();
	const request = m.asked[0].context.messages[0].content[0].text;
	for (const part of [DRAFT, "shop", "the checkout is next"]) expect(request).toContain(part);
	await m.answer("Make login faster and fix the error in src/auth.ts.");
	expect(m.text()).toBe("Make login faster and fix the error in src/auth.ts.");
	expect(m.told).toEqual([]); // the new words are in front of the owner
	expect(m.usage).toHaveLength(1);
	expect(m.optimize.button()).toMatchObject({ label: "Undo optimize", state: "undo" });
	m.optimize.button()!.act();
	expect([m.text(), m.optimize.button()?.label]).toEqual([DRAFT, "Optimize"]);
	expect(m.draws()).toBeGreaterThanOrEqual(3);

	// once the new words are changed there is nothing to undo, and the button works on what stands there
	const edited = mount();
	edited.optimize.button()!.act();
	await edited.answer("Make login faster.");
	edited.type("Make login faster, today.");
	expect(edited.optimize.button()).toMatchObject({ label: "Optimize", state: "ready" });
});

test("the first words can be had back after more typing, and after a second round that came to nothing", async () => {
	const m = mount();
	m.optimize.button()!.act();
	await m.answer("Make login faster.");
	expect(m.optimize.original()).toBeUndefined(); // the button itself says Undo
	m.type("Make login faster, today.");
	expect(m.optimize.original()).toMatchObject({ label: "My first words" });
	m.optimize.original()!.act();
	expect([m.text(), m.optimize.original()]).toEqual([DRAFT, undefined]);

	const twice = mount();
	twice.optimize.button()!.act();
	await twice.answer("Make login faster.");
	twice.optimize.run();
	await twice.answer("x", "error");
	expect(twice.optimize.button()?.label).toBe("Undo optimize");
	twice.optimize.run();
	await twice.answer("Speed up login.");
	twice.optimize.button()!.act();
	expect(twice.text()).toBe(DRAFT);

	// once the prompt is sent there is nothing to go back to
	const sent = mount();
	sent.optimize.button()!.act();
	await sent.answer("Make login faster.");
	sent.type("");
	sent.optimize.button();
	sent.type("something new to do");
	expect([sent.optimize.button()?.label, sent.optimize.original()]).toEqual(["Optimize", undefined]);
});

test("a refusal, or a prompt that leaves out what was put in on purpose, does not take its place", async () => {
	for (const [draft, reply, said] of [
		["please make the login page faster", "I'm sorry, but I can't help with that request.", "would not rewrite"],
		["look at @src/auth.ts and fix the login", "Fix the login.", "left out @src/auth.ts"],
		["do what https://a.b/c/d says about the login", "Fix the login as described.", "left out https://a.b/c/d"],
		[`why does this fail?\n${"at line 12 in module x\n".repeat(200)}`, "Find out why this fails.", "left out part of what you pasted"],
	] as const) {
		const m = mount();
		m.type(draft);
		m.optimize.button()!.act();
		await m.answer(reply);
		expect([m.text(), m.told.length]).toEqual([draft, 1]);
		expect(m.told[0]).toContain(said);
	}
	expect(cleaned("Sure! Here is the improved prompt:\n\nMake login faster.", "x")).toBe("Make login faster.");
	expect(cleaned("Fix these:\n- login\n- refund", "x")).toBe("Fix these:\n- login\n- refund");
});

test("/optimize and the shortcut do what the button does", async () => {
	const commands: Record<string, any> = {};
	const shortcuts: Record<string, any> = {};
	registerOptimize({ registerCommand: (name: string, c: any) => (commands[name] = c), registerShortcut: (key: string, s: any) => (shortcuts[key] = s) } as any);
	const m = mount();
	await commands.optimize.handler("make the export faster pls");
	expect(m.text()).toBe("make the export faster pls");
	expect(m.optimize.button()?.state).toBe("busy");
	await m.answer("Make the export faster.");
	expect(m.text()).toBe("Make the export faster.");
	await shortcuts["ctrl+alt+o"].handler();
	expect(m.optimize.button()?.state).toBe("busy");
	await m.waiting();
	m.optimize.stop();
	await commands.optimize.handler("one more thing"); // the session is gone
	expect(m.asked).toHaveLength(2);

	// words given while it runs are the ones that count
	const busy = mount();
	busy.optimize.button()!.act();
	await busy.waiting();
	busy.optimize.run("explain the retry logic");
	expect([busy.text(), busy.optimize.button()?.state]).toEqual(["explain the retry logic", "busy"]);
});

test("the first words outlive a failed round on changed words", async () => {
	const m = mount();
	m.optimize.button()!.act();
	await m.answer("Make login faster.");
	m.type("Make login faster, today.");
	m.optimize.button()!.act();
	await m.answer("", "error");
	expect(m.optimize.original()).toMatchObject({ label: "My first words" });
	m.optimize.original()!.act();
	expect(m.text()).toBe(DRAFT);
});

test("what was typed is never lost: a change meanwhile, a stop, an error or half an answer leave it alone", async () => {
	const changed = mount();
	changed.optimize.button()!.act();
	changed.type(`${DRAFT} and more`);
	await changed.answer("better");
	expect(changed.text()).toBe(`${DRAFT} and more`);

	const stopped = mount();
	stopped.optimize.button()!.act();
	await stopped.waiting();
	stopped.optimize.button()!.act();
	expect(stopped.asked[0].opts.signal.aborted).toBe(true);
	await stopped.answer("better");
	expect([stopped.text(), stopped.told]).toEqual([DRAFT, []]);

	for (const [reply, reason] of [["half", "length"], ["", "stop"], ["x", "error"], ["!rm -rf .", "stop"], ["/quit", "stop"]] as const) {
		const m = mount();
		m.optimize.button()!.act();
		await m.answer(reply, reason);
		expect([m.text(), m.told.length, m.optimize.button()?.label]).toEqual([DRAFT, 1, "Optimize"]);
	}
	const offline = mount({ fail: true });
	offline.optimize.button()!.act();
	await offline.heard();
	expect([offline.text(), offline.told[0]]).toEqual([DRAFT, expect.stringContaining("offline")]);
});

test("the wrapping a model adds goes, the owner's own code block stays", () => {
	expect(cleaned("<prompt>\nDo it\n</prompt>", "do it")).toBe("Do it");
	expect(cleaned("```text\nDo it\n```", "do it")).toBe("Do it");
	expect(cleaned("```ts\na\n```", "```ts\na\n```")).toBe("```ts\na\n```");
	expect(cleaned("````\nRun:\n```\nls\n```\n````", "do it")).toBe("Run:\n```\nls\n```");
	expect(cleaned("a\x1b[2Jb", "x")).toBe("ab");
});

test("the request holds the talk so far, cut short, and says not to answer", () => {
	const long = { role: "assistant", content: [{ type: "text", text: "y".repeat(9000) }] };
	const request = requestFor("DRAFT", { project: "shop", files: ["a.ts"], talk: [long, { role: "toolResult", content: "secret output" }] });
	expect(request.length).toBeLessThan(6000);
	expect(request).toContain("a.ts");
	expect(RULES).toContain("Do not answer it");
	expect(request).not.toContain("secret output");
});

const shop = mkdtempSync(join(tmpdir(), "atlas-pi-optimize-"));
afterAll(() => rmSync(shop, { recursive: true, force: true }));
for (const [path, text] of [
	["web/src/routes/SignIn.tsx", "export function SignInForm() {\n\treturn createSession();\n}\n"],
	["api/session/create-session.ts", "export const createSession = () => fetch('/api/session');\n"],
	[".gitignore", "local/\n"],
	["local/notes.ts", "createSession in an ignored file\n"],
	[".env", "SESSION_SECRET=hunter2\n"],
	["api/.env.production", "SESSION_SECRET=hunter3\n"],
] as const) {
	mkdirSync(join(shop, path, ".."), { recursive: true });
	writeFileSync(join(shop, path), text);
}
execFileSync("git", ["init", "-q"], { cwd: shop });

test("one call a click, with the names of files that fit the draft and nothing that stands in them", async () => {
	const m = mount({ cwd: join(shop, "web/src") });
	m.type("the create session thing is slow, make it better");
	m.optimize.button()!.act();
	await m.waiting();
	expect(m.asked[0].context.tools).toBeUndefined();
	const request = m.asked[0].context.messages[0].content[0].text;
	expect(request).toContain("api/session/create-session.ts"); // next door to the folder Pi was started in
	expect(request).toContain("starts in its folder web/src/");
	for (const inside of ["fetch(", "hunter", "ignored file", "local/notes.ts", "SignIn.tsx"]) expect(request).not.toContain(inside);
	await m.answer("Make creating a session faster. Start with api/session/create-session.ts.");
	expect([m.text(), m.asked.length, m.usage.length, m.told]).toEqual(["Make creating a session faster. Start with api/session/create-session.ts.", 1, 1, []]);
	expect(await projectAt("/nowhere/at/all")).toEqual({ cwd: "/nowhere/at/all", from: "", files: [] });
});

test("files are matched by the words in their names, the telling words first", () => {
	const files = ["src/ui/button.ts", "src/ui/card.ts", "src/pay/invoiceExport.ts", "src/pay/invoice-export.test.ts", "docs/ui/notes.md"];
	expect(likely("fix the invoice exports in the ui please", files).slice(0, 2)).toEqual(["src/pay/invoiceExport.ts", "src/pay/invoice-export.test.ts"]);
	expect(likely("the statusbar repeats", ["a/status-bar.ts", "a/bar.ts"])).toEqual(["a/status-bar.ts"]);
	expect(likely("the status bar repeats", ["a/statusbar.ts"])).toEqual(["a/statusbar.ts"]);
	expect(likely("the invoice", [".atlas/invoice.md", "web/.atlas/invoice.md"])).toEqual([]);
	expect(likely("make it better please", files)).toEqual([]);
	expect(likely("why (.* fails [", files)).toEqual([]);
	expect(likely("ui", Array.from({ length: 90 }, (_, i) => `parts/widget${i}.ts`))).toEqual([]);
	expect(likely("parts", Array.from({ length: 90 }, (_, i) => `parts/w${i}.ts`))).toHaveLength(25);
});

test("a path that does not exist is named to the owner, words with a slash are not", async () => {
	const m = mount({ cwd: shop });
	m.optimize.button()!.act();
	await m.answer("Fix src/auth.ts, /src/routes/+nope.ts (see src/(app)/[id]/nope.ts).");
	expect([m.text(), m.asked.length, m.told]).toEqual(["Fix src/auth.ts, /src/routes/+nope.ts (see src/(app)/[id]/nope.ts).", 1, ["Check the new prompt: the project has no src/routes/+nope.ts, src/(app)/[id]/nope.ts"]]);
	expect(m.optimize.button()?.label).toBe("Undo optimize");

	const words = mount({ cwd: shop });
	words.optimize.button()!.act();
	await words.answer("Fix src/auth.ts, e.g./i.e. in ./web/src/routes/SignIn.tsx and routes/SignIn.tsx, as application/vnd.api (api/session/create-session.ts) or [web/src/routes/SignIn.tsx]. Node.js/Express.ts or example.com/index.ts. See https://a.b/c/d.ts.");
	expect(words.told).toEqual([]);
});
