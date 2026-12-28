import { beforeEach, expect, mock, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { registerContract } from "./contract.ts";
import { registerFooter } from "./footer.ts";
import * as helpers from "./tui-stub.ts";

const plain = (text: string) => Bun.stripANSI(text);
// spread: see tui-stub.ts
mock.module("@earendil-works/pi-tui", () => ({ ...helpers }));

const theme = { fg: (_: string, text: string) => text };
const session = { getCwd: () => "/x", getSessionName: () => undefined, getSessionId: () => "s1", getLeafId: () => "l1", getEntries: () => [], getBranch: () => [] };
const ctx: any = { model: undefined, getContextUsage: () => undefined, sessionManager: session };
const data = (status?: string) => ({
	getGitBranch: () => null,
	getAvailableProviderCount: () => 1,
	getExtensionStatuses: () => new Map(status ? [["atlas", status]] : []),
	onBranchChange: () => () => {},
});
// Through registerFooter, so the wiring to contract.ts is tested and not only the formatting.
async function render(width = 120, status?: string) {
	const handlers: Record<string, any> = {};
	let factory: any;
	registerFooter({ on: (name, fn) => void (handlers[name] = fn) }, { getThinkingLevel: () => "off" } as any);
	// the last mock wins and session_start imports pi-tui, so claim it again here
	mock.module("@earendil-works/pi-tui", () => ({ ...helpers }));
	await handlers.session_start({}, { ...ctx, cwd: "/x", ui: { setFooter: (f: unknown) => (factory = f) } });
	return plain(factory({ requestRender() {} }, theme, data(status)).render(width).join("\n"));
}

const on: Record<string, (event: any, ctx?: any) => any> = {};
beforeEach(() => {
	delete process.env.ATLAS_PI_WORKER;
	registerContract({ on: (event: string, handler: any) => (on[event] = handler) } as any);
	on.session_start({});
});
const reply = (cwd: string, text: string) =>
	on.message_end({ message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text }] } }, { cwd, sessionManager: session });

test("the footer names a missing or mismatched header, and nothing else", async () => {
	const cwd = mkdtempSync(join(tmpdir(), "footer-contract-"));
	mkdirSync(join(cwd, ".atlas", ".run", "phase"), { recursive: true });
	writeFileSync(join(cwd, ".atlas", ".run", "phase", "s1.json"), JSON.stringify({ phase: "verify" }));
	try {
		expect(await render()).not.toContain("header"); // unknown
		process.env.ATLAS_GATE_HEADER = "off"; // otherwise Atlas adds the header itself and nothing is missing
		reply(cwd, "no header");
		delete process.env.ATLAS_GATE_HEADER;
		expect(await render()).toContain("ATLAS header missing");
		const full = await render(120, "verify | 1 live");
		for (const part of ["ATLAS header missing", "verify", "1 live"]) expect(full).toContain(part);
		reply(cwd, "**ATLAS** | 🏁 done | shipped");
		expect(await render()).toContain("header mismatch (ledger: verify)");
		for (const line of (await render(20)).split("\n")) expect(Bun.stringWidth(line)).toBeLessThanOrEqual(20);
		reply(cwd, "**ATLAS** | ✅ verify | checking");
		expect(await render()).not.toContain("header");
	} finally {
		on.session_start({});
		rmSync(cwd, { recursive: true, force: true });
	}
});
