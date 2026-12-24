import { afterAll, beforeEach, expect, mock, test } from "bun:test";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { registerConnect } from "./connect";
import { connectorFields } from "./connectors";

// Pi provides pi-tui at run time; the masked dialog itself is faked through ui.custom below.
mock.module("@earendil-works/pi-tui", () => ({ Input: class {} }));

const dir = mkdtempSync(join(tmpdir(), "atlas-pi-connect-"));
const file = join(dir, "atlas.env");
const mcp = join(dir, "mcp.json");
const saved = { ...process.env };
// The command reads and writes these: every one points into the temp folder or is unset.
const unset = ["ATLAS_PI_WORKER", "ATLAS_PI_CONNECTORS", "ARMADA_CODEMODE", "ARMADA_PI_SERVERS"];
for (const name of [...unset, ...Object.values(connectorFields({}, dir)).flat().map((f) => f.variable)]) delete process.env[name];
process.env.ATLAS_ENV_FILE = file;
process.env.PI_CODING_AGENT_DIR = dir;
afterAll(() => {
	process.env = saved;
});
beforeEach(() => {
	for (const path of [file, mcp]) rmSync(path, { force: true });
});

let command: (args: string, ctx: any) => Promise<unknown>;
registerConnect({ on() {}, registerCommand: (_name: string, spec: any) => (command = spec.handler) } as any);

/** Runs the command; `answers` are handed out to select, input and the masked dialog, in the order they open. */
async function run(args: string, answers: (string | undefined)[] = [], mode = "tui") {
	const notes: [string, string][] = [];
	const asked: string[] = [];
	const next = async (title: string) => (asked.push(title), answers.shift());
	const ui = { select: next, input: next, custom: () => next("masked"), notify: (message: string, level: string) => notes.push([message, level]) };
	let reloads = 0;
	await command(args, { hasUI: true, mode, ui, reload: async () => void reloads++ });
	return { notes, asked, reloads };
}
const text = () => (existsSync(file) ? readFileSync(file, "utf8") : "");

test("a value typed for a connector is saved and the session reloads", async () => {
	const fields = connectorFields().vanta!;
	const { reloads } = await run("vanta", fields.map((_, i) => `value${i}`));
	for (const [i, field] of fields.entries()) expect(text()).toContain(`${field.variable}=value${i}\n`);
	expect(reloads).toBe(1);
});

test("sign out removes the connector's saved values and keeps the rest", async () => {
	const fields = connectorFields().vanta!;
	writeFileSync(file, ["OTHER=1", ...fields.map((f) => `${f.variable}=x`), ""].join("\n"));
	const { reloads } = await run("vanta", ["Sign out (remove its saved values)"]);
	expect(text()).toBe("OTHER=1\n");
	expect(reloads).toBe(1);
});

test("a gateway address is added to Pi's MCP config", async () => {
	const { reloads } = await run("gateway https://gw.test/mcp");
	expect(JSON.parse(readFileSync(mcp, "utf8")).mcpServers["company-gateway"].url).toBe("https://gw.test/mcp");
	expect(reloads).toBe(1);
});

test("a bad gateway address shows an example and saves nothing", async () => {
	const { notes } = await run("gateway gw.test");
	expect(notes).toEqual([[expect.stringMatching(/for example https:\/\/\S+\/mcp/), "error"]]);
	expect(existsSync(mcp)).toBe(false);
});

test("codemode saves a mode, and off removes it", async () => {
	await run("codemode only");
	expect(text()).toBe("ARMADA_CODEMODE=only\n");
	await run("codemode off");
	expect(text()).toBe("");
});

test("a bad codemode value names the valid ones", async () => {
	const { notes, reloads } = await run("codemode sometimes");
	expect(notes).toEqual([[expect.stringContaining("only, add, off"), "error"]]);
	expect([text(), reloads]).toEqual(["", 0]);
});

test("backing out of a picker is silent", async () => {
	for (const args of ["", "codemode", "gateway"]) expect((await run(args)).notes).toEqual([]);
});

test("outside the terminal UI no secret is asked for", async () => {
	const { notes, asked, reloads } = await run("vanta", ["a", "b"], "rpc");
	expect(asked).toEqual([]);
	expect(notes).toEqual([[expect.stringContaining(file), "error"]]);
	expect([text(), reloads]).toEqual(["", 0]);
});
