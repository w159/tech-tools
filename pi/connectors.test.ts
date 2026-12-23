import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { saveGateway, saveValues } from "./connect";
import { connectorConfigs, connectorFields, registerConnectors } from "./connectors";

const home = mkdtempSync(join(tmpdir(), "atlas-pi-home-"));
const names = (env: NodeJS.ProcessEnv) => connectorConfigs(env, home).map((c) => c.name);

test("every connector is deferred and has a one-line description", () => {
	const all = connectorConfigs({ ATLAS_PI_CONNECTORS: "all" }, home);
	expect(all.length).toBeGreaterThan(12);
	for (const { name, config } of all) {
		expect([name, config.exposure]).toEqual([name, "deferred"]);
		expect(config.description).toBeTruthy();
		expect(config.description).not.toContain("\n");
	}
});

test("department servers are added once, pointer entries are not duplicated", () => {
	const all = names({ ATLAS_PI_CONNECTORS: "all" });
	expect(new Set(all).size).toBe(all.length);
	for (const name of ["ninjaone", "vanta", "asana", "clickup", "fireflies", "pdf", "pax8", "pandadoc"]) {
		expect(all).toContain(name);
	}
});

test("department servers keep credential detection and resolve user_config", () => {
	expect(names({})).not.toContain("pax8");
	const pax8 = connectorConfigs({ PAX8_MCP_TOKEN: "t0k" }, home).find((c) => c.name === "pax8")!;
	expect(pax8.config.args).toContain("x-pax8-mcp-token:t0k");
	const asana = connectorConfigs({ ARMADA_PI_SERVERS: "asana" }, home).find((c) => c.name === "asana")!;
	expect(asana.config.url).toBe("https://mcp.asana.com/v2/mcp");
	expect(names({ ATLAS_PI_CONNECTORS: "none" })).toEqual([]);
	expect(names({ ATLAS_PI_CONNECTORS: "pdf,vanta" }).sort()).toEqual(["pdf", "vanta"]);
});

test("registerConnectors hands each config to Pi", () => {
	const seen: string[] = [];
	const before = process.env.ATLAS_PI_CONNECTORS;
	process.env.ATLAS_PI_CONNECTORS = "vanta";
	try {
		registerConnectors({ registerMcpServer: (name: string) => seen.push(name) } as any);
	} finally {
		if (before === undefined) delete process.env.ATLAS_PI_CONNECTORS;
		else process.env.ATLAS_PI_CONNECTORS = before;
	}
	expect(seen).toEqual(["vanta"]);
});

// Pi resolves env values and headers (core/resolve-config-value.js): "$X" and "${X}" expand, "$$" is "$", a leading
// "!" runs a shell command and "$!" is "!". It passes args through untouched (extensions/mcp/runtime.js).
test("a saved secret in env is escaped so Pi hands the server the same text", () => {
	const dir = mkdtempSync(join(tmpdir(), "atlas-pi-saved-"));
	mkdirSync(join(dir, ".claude"));
	const options = { cipp_mcp_url: "a${HOME}b$c$$d$", cipp_client_id: "!touch x$" };
	writeFileSync(join(dir, ".claude", "settings.json"), JSON.stringify({ pluginConfigs: { "armada@tech-tools": { options } } }));
	const [cipp] = connectorConfigs({ ATLAS_PI_CONNECTORS: "cipp" }, dir);
	expect(cipp!.config.env!.ARMADA_CIPP_URL_CONFIG).toBe("a$${HOME}b$$c$$$$d$$");
	expect(cipp!.config.env!.ARMADA_CIPP_CLIENT_ID_CONFIG).toBe("$!touch x$$");
});

test("a secret in args stays as saved, since Pi does not expand args", () => {
	const pax8 = connectorConfigs({ PAX8_MCP_TOKEN: "a$b${HOME}" }, home).find((c) => c.name === "pax8")!;
	expect(pax8.config.args).toContain("x-pax8-mcp-token:a$b${HOME}");
});

test("a server that needs no key starts only once turned on or signed in to, so an unreachable one holds nobody up", () => {
	const dir = mkdtempSync(join(tmpdir(), "pi-connect-"));
	expect(names({ PI_CODING_AGENT_DIR: dir })).toEqual([]);
	expect(names({ PI_CODING_AGENT_DIR: dir, ARMADA_PI_SERVERS: "pdf" })).toEqual(["pdf"]);
	writeFileSync(join(dir, "mcp-auth.json"), JSON.stringify({ "clickup|https://mcp.clickup.com/mcp": { tokens: {} } }));
	expect(names({ PI_CODING_AGENT_DIR: dir })).toEqual(["clickup"]);
});

test("Code Mode is its own switch: `only` replaces the connectors' servers, `add` keeps them", () => {
	const key = { VANTA_CLIENT_ID: "x", VANTA_CLIENT_SECRET: "x" };
	expect(names(key)).toEqual(["vanta"]);
	expect(names({ ...key, ARMADA_CODEMODE: "only" })).toEqual(["codemode"]);
	expect(names({ ...key, ARMADA_CODEMODE: "add" }).sort()).toEqual(["codemode", "vanta"]);
	expect(names({ AUVIK_USERNAME: "x" })).toEqual(["auvik"]);
});

test("/armada-config knows every connector, its fields and which are secret", () => {
	const fields = connectorFields({ KNOWBE4_API_KEY: "x" }, home);
	expect(Object.keys(fields).length).toBe(17);
	expect(fields.codemode).toBeUndefined();
	expect(fields.asana).toEqual([]);
	expect(fields.knowbe4!.map((f) => [f.variable, f.sensitive, f.set])).toEqual([["KNOWBE4_API_KEY", true, true], ["KNOWBE4_REGION", false, false], ["KNOWBE4_BASE_URL", false, false]]);
	expect(Object.values(fields).flat().every((f) => f.title)).toBe(true);
});

test("saving a credential keeps the other lines, replaces the old value and locks the file", () => {
	const path = join(mkdtempSync(join(tmpdir(), "pi-connect-")), "atlas", "atlas.env");
	saveValues({ A_KEY: "one", B_KEY: "two" }, path);
	writeFileSync(path, `# mine\n${readFileSync(path, "utf8")}`);
	saveValues({ A_KEY: "three", B_KEY: "" }, path);
	expect(readFileSync(path, "utf8")).toBe("# mine\nA_KEY=three\n");
	expect(statSync(path).mode & 0o777).toBe(0o600);
});

test("the gateway is added to Pi's config beside what is there, and a broken config is left alone", () => {
	const dir = mkdtempSync(join(tmpdir(), "pi-connect-"));
	writeFileSync(join(dir, "mcp.json"), '{"mcpServers":{"mine":{"command":"x"}}}');
	saveGateway("https://gw.example/mcp", dir);
	expect(Object.keys(JSON.parse(readFileSync(join(dir, "mcp.json"), "utf8")).mcpServers)).toEqual(["mine", "company-gateway"]);
	writeFileSync(join(dir, "mcp.json"), "{broken");
	expect(() => saveGateway("https://gw.example/mcp", dir)).toThrow();
	expect(readFileSync(join(dir, "mcp.json"), "utf8")).toBe("{broken");
});
