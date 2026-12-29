import { afterEach, expect, test } from "bun:test";
import { resetBoard } from "./kit.ts";
import { cleaned, optimizer, requestFor } from "./optimize.ts";

afterEach(() => {
	delete process.env.ATLAS_PI_OPTIMIZE;
	resetBoard();
});

const DRAFT = "make the login thing better it is slow and also src/auth.ts throws sometimes";
function mount(options: { reply?: any; fail?: boolean; entries?: any[] } = {}) {
	let text = DRAFT;
	const asked: any[] = [];
	const told: string[] = [];
	const usage: any[] = [];
	let answer: (reply: any) => void = () => {};
	const ctx: any = {
		cwd: "/x/shop",
		model: { id: "m", provider: "p" },
		modelRegistry: {
			streamSimple: (model: any, context: any, opts: any) => {
				asked.push({ model, context, opts });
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
		answer: async (reply: string, stopReason = "stop") => {
			answer({ stopReason, provider: "p", model: "m", usage: {}, errorMessage: "overloaded", content: [{ type: "text", text: reply }] });
			await Bun.sleep(0);
		},
	};
}

test("there from 50 characters on, not for a command, a shell line or without a model", () => {
	const m = mount();
	expect(m.optimize.button()?.label).toBe("Optimize");
	for (const none of ["", "x".repeat(49), `   ${"x".repeat(49)}   `, `/deck ${"x".repeat(60)}`, `!ls ${"x".repeat(60)}`]) {
		m.type(none);
		expect(m.optimize.button()).toBeUndefined();
	}
	// a path at the start is part of a request, not a command
	m.type("/Users/me/shot.png shows the sidebar on top of the text, fix it");
	expect(m.optimize.button()).toBeDefined();
	m.type("x".repeat(50));
	expect(m.optimize.button()).toBeDefined();
	process.env.ATLAS_PI_OPTIMIZE = "off";
	expect(m.optimize.button()).toBeUndefined();
	delete process.env.ATLAS_PI_OPTIMIZE;
	m.ctx.model = undefined;
	expect(m.optimize.button()).toBeUndefined();
});

test("a click puts the reworked prompt in the box and sends nothing", async () => {
	const m = mount({ entries: [{ type: "message", message: { role: "user", content: "the checkout is next" } }] });
	m.optimize.button()!.act();
	expect(m.optimize.button()?.label).toBe("Stop optimizing");
	expect(m.asked[0].opts.reasoning).toBe("low"); // without a level Pi turns thinking off, which some models refuse
	const request = m.asked[0].context.messages[0].content[0].text;
	for (const part of [DRAFT, "shop", "the checkout is next"]) expect(request).toContain(part);
	await m.answer("Make login faster and fix the error in src/auth.ts.");
	expect(m.text()).toBe("Make login faster and fix the error in src/auth.ts.");
	expect(m.told[0]).toContain("ctrl+-");
	expect(m.usage).toHaveLength(1);
	expect(m.optimize.button()?.label).toBe("Optimize");
	expect(m.draws()).toBeGreaterThanOrEqual(2);
});

test("what was typed is never lost: a change meanwhile, a stop, an error or half an answer leave it alone", async () => {
	const changed = mount();
	changed.optimize.button()!.act();
	changed.type(`${DRAFT} and more`);
	await changed.answer("better");
	expect(changed.text()).toBe(`${DRAFT} and more`);

	const stopped = mount();
	stopped.optimize.button()!.act();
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
	await Bun.sleep(0);
	expect([offline.text(), offline.told[0]]).toEqual([DRAFT, expect.stringContaining("offline")]);
});

test("the wrapping a model adds goes, the owner's own code block stays", () => {
	expect(cleaned("<prompt>\nDo it\n</prompt>", "do it")).toBe("Do it");
	expect(cleaned("```text\nDo it\n```", "do it")).toBe("Do it");
	expect(cleaned("```ts\na\n```", "```ts\na\n```")).toBe("```ts\na\n```");
	expect(cleaned("a\x1b[2Jb", "x")).toBe("ab");
});

test("the request holds the talk so far, cut short, and says not to answer", () => {
	const long = { role: "assistant", content: [{ type: "text", text: "y".repeat(9000) }] };
	const request = requestFor("DRAFT", { project: "shop", files: ["a.ts"], talk: [long, { role: "toolResult", content: "secret output" }] });
	expect(request.length).toBeLessThan(6000);
	expect(request).toContain("a.ts");
	expect(request).toContain("Do not answer it");
	expect(request).not.toContain("secret output");
});
