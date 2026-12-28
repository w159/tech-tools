import { beforeEach, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { checkHeader, contractState, registerContract, restoreSections } from "./contract.ts";

// an atlas worker runs this suite with the variable set, which unregisters the header check
beforeEach(() => void delete process.env.ATLAS_PI_WORKER);

function fake() {
	const handlers: Record<string, (event: any, ctx?: any) => any> = {};
	registerContract({ on: (event: string, handler: any) => (handlers[event] = handler) } as any);
	return handlers;
}
const reply = (text: string, stopReason = "stop") => ({ message: { role: "assistant", stopReason, content: [{ type: "text", text }] } });

test("header against the ledger", () => {
	expect(checkHeader("**ATLAS** | 🔧 implement | writing\nbody", "implement")).toEqual({ header: "ok", phase: "implement" });
	expect(checkHeader("**ATLAS** | 🏁 done | shipped", "implement").header).toBe("mismatch");
	expect(checkHeader("**ATLAS** | ⛔ blocked | need a key", "implement").header).toBe("ok");
	expect(checkHeader("**ATLAS** | 🔧 implement | docs", "docs").header).toBe("ok");
	expect(checkHeader("**ATLAS** | 🔍 research | reading", "")).toEqual({ header: "ok", phase: "research" });
	expect(checkHeader("Done.\n**ATLAS** | 🏁 done | x", "done").header).toBe("missing");
});

test("only the lead's final reply is judged, and one without a header gets it", () => {
	const cwd = mkdtempSync(join(tmpdir(), "contract-"));
	mkdirSync(join(cwd, ".atlas", ".run", "phase"), { recursive: true });
	writeFileSync(join(cwd, ".atlas", ".run", "phase", "s1.json"), JSON.stringify({ phase: "verify" }));
	const ctx = { cwd, sessionManager: { getSessionId: () => "s1" } };
	const on = fake();
	on.session_start({});
	expect(on.message_end(reply("no header", "toolUse"), ctx)).toBeUndefined();
	expect(contractState().header).toBe("unknown");
	expect(on.message_end(reply("no header"), ctx).message.content[0].text).toBe("**ATLAS** | ✅ verify | header added by Atlas, the reply had none\n\nno header");
	expect(contractState()).toEqual({ header: "ok", phase: "verify" });
	process.env.ATLAS_GATE_HEADER = "off";
	expect(on.message_end(reply("no header"), ctx)).toBeUndefined();
	delete process.env.ATLAS_GATE_HEADER;
	expect(contractState()).toEqual({ header: "missing", phase: "verify" });
	expect(on.message_end(reply("**ATLAS** | ✅ verify | checking"), ctx)).toBeUndefined();
	expect(contractState().header).toBe("ok");
	on.session_start({});
	expect(contractState().header).toBe("unknown");
	rmSync(cwd, { recursive: true, force: true });
});

test("missing sections are restored, present ones leave the request alone", () => {
	const on = fake();
	const sections: Record<string, string> = {};
	on.before_agent_start({ systemPromptOptions: { sections } });
	Object.assign(sections, { atlas_style: "STYLE", tech_tools: "TOOLS" }); // handlers that run after this one
	const user = { role: "user", content: "hi" };
	const full = { role: "system", content: "", sections: { atlas_style: "a", tech_tools: "b" } };
	expect(on.context_with_system({ messages: [full, user] })).toBeUndefined();

	const removed = { role: "system", content: "", sections: { tech_tools: null } };
	const { messages } = on.context_with_system({ messages: [full, user, removed] });
	expect(messages[0].sections).toEqual({ atlas_style: "a", tech_tools: "<tech_tools>\nTOOLS\n</tech_tools>" });
	expect(messages[2].sections).toEqual({});
	expect(restoreSections(messages, sections)).toBeUndefined();

	const bare = restoreSections([user], sections)!;
	expect(bare[0].role).toBe("system");
	expect(Object.keys(bare[0].sections)).toEqual(["atlas_style", "tech_tools"]);
	expect(bare[1]).toBe(user);

	on.session_start({});
	expect(on.context_with_system({ messages: [user] })).toBeUndefined();
});

test("a worker restores sections but judges no header", () => {
	process.env.ATLAS_PI_WORKER = "1";
	try {
		const on = fake();
		expect(on.context_with_system).toBeDefined();
		expect(on.message_end).toBeUndefined();
	} finally {
		delete process.env.ATLAS_PI_WORKER;
	}
});
