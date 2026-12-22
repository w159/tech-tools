import { expect, test } from "bun:test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { connectorConfigs, registerConnectors } from "./connectors";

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
	const asana = connectorConfigs({}, home).find((c) => c.name === "asana")!;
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
