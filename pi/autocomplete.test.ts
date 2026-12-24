import { afterAll, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { autocompleteProvider, registerAutocomplete } from "./autocomplete.ts";
import { createRun, saveRun } from "./runs.ts";

const tmp = mkdtempSync(join(tmpdir(), "atlas-complete-"));
const saved = { ...process.env };
process.env.ATLAS_HOME = join(tmp, "home");
delete process.env.ATLAS_PROJECT_ROOT;
delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_AUTOCOMPLETE;
afterAll(() => {
	process.env = saved;
	rmSync(tmp, { recursive: true, force: true });
});

function project(name: string): string {
	const cwd = join(tmp, name);
	mkdirSync(join(cwd, ".atlas", ".run", "teams", "archive"), { recursive: true });
	mkdirSync(join(cwd, ".atlas", "findings"), { recursive: true });
	return cwd;
}

const inner = { items: [{ value: "inner", label: "inner" }], prefix: "x" };
const wrapped = {
	getSuggestions: async () => inner,
	applyCompletion: () => ({ lines: ["wrapped"], cursorLine: 0, cursorCol: 0 }),
	shouldTriggerFileCompletion: () => false,
};
const ask = (cwd: string, text: string, signal = new AbortController().signal) =>
	autocompleteProvider(wrapped, cwd).getSuggestions([text], 0, text.length, { signal });
const values = async (cwd: string, text: string) => (await ask(cwd, text))!.items.map((i) => i.value);

test("completes agents with their descriptions", async () => {
	const found = (await ask(project("agents"), "use %impl"))!;
	expect(found.prefix).toBe("%impl");
	const item = found.items.find((i) => i.value === "implementer")!;
	expect(item.description).toContain("agent: Makes ONE bounded");
});

test("completes department agents too", async () => {
	const all = (await ask(project("departments"), "%"))!.items.filter((i) => i.description?.startsWith("agent:"));
	expect(all.length).toBeGreaterThan(5);
	expect(all.every((i) => /^agent: \w.{20}/.test(i.description!))).toBe(true); // a folded `description: >` too
});

test("completes unfinished runs, not finished ones", async () => {
	const cwd = project("runs");
	createRun(cwd, "explorer", "run-open", "GOAL: map it", "");
	saveRun({ ...createRun(cwd, "explorer", "run-done", "GOAL: map it", ""), done: true });
	expect(await values(cwd, "%run-")).toEqual(["run-open"]);
});

test("completes live team ids, not archived ones", async () => {
	const cwd = project("teams");
	const teams = join(cwd, ".atlas", ".run", "teams");
	writeFileSync(join(teams, "zteam-live.json"), "{}");
	writeFileSync(join(teams, "archive", "zteam-old.json"), "{}");
	expect(await values(cwd, "(%zteam")).toEqual(["zteam-live"]);
});

test("completes open findings: the latest row per id, rejected and gate proofs left out", async () => {
	const cwd = project("findings");
	const row = (id: string, status: string, extra = {}) => ({ id, status, title: `title ${id}`, ...extra });
	const rows = [row("zz-open", "open"), row("zz-gone", "verified"), row("zz-gone", "rejected"), row("zz-proof", "verified", { verified_by: "completion-gate" })];
	writeFileSync(join(cwd, ".atlas", ".run", "findings.json"), JSON.stringify(rows));
	writeFileSync(join(cwd, ".atlas", "findings", "2026-01-01_zz-kept.md"), "# zz-kept: kept title\n\n- id: zz-kept\n- status: verified\n");
	writeFileSync(join(cwd, ".atlas", "findings", "2026-01-01_zz-gone.md"), "# zz-gone: old\n\n- id: zz-gone\n- status: verified\n");
	expect((await values(cwd, "%zz-")).sort()).toEqual(["zz-kept", "zz-open"]);
});

test("delegates everything that is not its own trigger or has no match", async () => {
	const cwd = project("delegate");
	for (const text of ["@src", "/model", "#12", "100%", "a %nosuchthingqq", "%impl done"]) expect(await ask(cwd, text)).toBe(inner);
});

test("broken state files never throw", async () => {
	const cwd = project("broken");
	writeFileSync(join(cwd, ".atlas", ".run", "findings.json"), "{not json");
	mkdirSync(join(cwd, ".atlas", "findings", "dir.md"));
	expect(await values(cwd, "%impl")).toContain("implementer");
});

test("an aborted request returns nothing", async () => {
	const stop = new AbortController();
	stop.abort();
	expect(await ask(project("abort"), "%impl", stop.signal)).toBeNull();
});

test("applying replaces its own token and leaves other prefixes to the wrapped provider", () => {
	const provider = autocompleteProvider(wrapped, project("apply"));
	expect(provider.triggerCharacters).toEqual(["%"]);
	expect(provider.applyCompletion(["ask %impl now"], 0, 9, { value: "implementer", label: "implementer" }, "%impl")).toEqual({ lines: ["ask implementer  now"], cursorLine: 0, cursorCol: 16 });
	expect(provider.applyCompletion(["@s"], 0, 2, { value: "@src", label: "src" }, "@s").lines).toEqual(["wrapped"]);
	expect(provider.shouldTriggerFileCompletion!(["x"], 0, 1)).toBe(false);
});

test("registers in the TUI only, never in workers or with the knob off", () => {
	const added = (mode: string) => {
		let count = 0;
		registerAutocomplete({ on: (_: string, h: (e: unknown, ctx: unknown) => void) => h({}, { mode, cwd: tmp, ui: { addAutocompleteProvider: () => count++ } }) } as never);
		return count;
	};
	expect(added("tui")).toBe(1);
	expect(added("rpc")).toBe(0);
	for (const [key, value] of [["ATLAS_PI_WORKER", "1"], ["ATLAS_PI_AUTOCOMPLETE", "off"]] as const) {
		process.env[key] = value;
		expect(added("tui")).toBe(0);
		delete process.env[key];
	}
});
