// Armada's vendor MCP servers, registered from plugins/armada/.mcp.json plus the department .mcp.json files.
// Only connectors with credentials are started. ATLAS_PI_CONNECTORS overrides: "all", "none" or "ninjaone,vanta".
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readdirSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const ARMADA = join(import.meta.dirname, "..", "plugins", "armada");
const USER_CONFIG = /^\$\{user_config\.([^}]+)\}$/;

interface Server {
	command?: string;
	args?: string[];
	env?: Record<string, string>;
	url?: string;
	headers?: Record<string, string>;
	/** Department entry that only points at an armada server. */
	providedBy?: string;
}

// Pi lists deferred servers in the system prompt by this line (docs/mcp.md, "Control tool exposure").
const DESCRIPTIONS: Record<string, string> = {
	auvik: "Auvik network monitoring: devices, networks, interfaces and alerts",
	cipp: "CIPP Microsoft 365 multi-tenant administration",
	connectwise: "ConnectWise Manage PSA: tickets, companies, projects and time entries",
	falcon: "CrowdStrike Falcon detections, hosts and indicators",
	knowbe4: "KnowBe4 security awareness users, phishing and training",
	ninjaone: "NinjaOne RMM devices, organizations, alerts and patching",
	panos: "Palo Alto PAN-OS firewall and Panorama management",
	paylocity: "Paylocity payroll and HR records",
	sonicwall: "SonicWall firewall management",
	spanning: "Spanning backup and restore for Microsoft 365, Google and Salesforce",
	threatlocker: "ThreatLocker application control computers, approvals and audit log",
	vanta: "Vanta compliance controls, tests, documents and vendors",
	asana: "Asana tasks and projects",
	clickup: "ClickUp tasks and docs",
	fireflies: "Fireflies meeting transcripts",
	pax8: "Pax8 cloud marketplace subscriptions and billing",
	pandadoc: "PandaDoc documents and templates",
	pdf: "Read and fill PDF documents",
};
type Values = Record<string, unknown>;

// Pi reads env values and headers as templates: "$NAME" expands, "$$" is "$", and a leading "!" runs a shell command.
const literal = (value: string) => value.replaceAll("$", "$$$$").replace(/^!/, "$!");

function read(path: string): string {
	try {
		return readFileSync(path, "utf8");
	} catch {
		return "";
	}
}

/** Options saved by Claude Code, which armada's env loader also falls back to. */
function savedOptions(home: string): Values {
	try {
		const configs = JSON.parse(read(join(home, ".claude", "settings.json"))).pluginConfigs;
		return { ...configs?.["atlas@tech-tools"]?.options, ...configs?.["armada@tech-tools"]?.options };
	} catch {
		return {};
	}
}

function mcpServers(path: string): [string, Server][] {
	try {
		return Object.entries(JSON.parse(read(path)).mcpServers ?? {});
	} catch {
		// Missing or malformed file: that department contributes nothing.
		return [];
	}
}

/** Department-only servers (their own command or url) that armada's .mcp.json does not already provide. */
function departmentServers(taken: Set<string>): [string, Server][] {
	const departments = join(ARMADA, "skills", "armada", "departments");
	return readdirSync(departments)
		.sort()
		.flatMap((department) => mcpServers(join(departments, department, ".mcp.json")))
		.filter(([name, server]) => {
			if (server.providedBy || taken.has(name)) return false;
			taken.add(name);
			return true;
		});
}

export function connectorConfigs(env: NodeJS.ProcessEnv = process.env, home = homedir()) {
	const servers = mcpServers(join(ARMADA, ".mcp.json"));
	const fileValues = new Map(
		read(env.ATLAS_ENV_FILE || join(home, ".config", "atlas", "atlas.env"))
			.split("\n")
			.flatMap((line) => {
				const match = /^\s*([A-Z0-9_]+)\s*=\s*["']?([^"'\s][^"'\r]*)/.exec(line);
				return match ? [[match[1]!, match[2]!.trim()] as const] : [];
			}),
	);
	const saved = savedOptions(home);
	const only = env.ATLAS_PI_CONNECTORS?.trim();
	const root = (value: string) => value.replaceAll("${CLAUDE_PLUGIN_ROOT}", ARMADA);

	const wanted = (name: string, configured: boolean) => (only ? only === "all" || only.split(",").includes(name) : configured);
	const settings = (name: string) => ({ exposure: "deferred" as const, description: DESCRIPTIONS[name] ?? `${name} MCP server` });

	const armada = servers.flatMap(([name, server]) => {
		// The first user_config entry of each server is the one it cannot work without.
		const [key, placeholder] = Object.entries(server.env ?? {}).find(([, v]) => USER_CONFIG.test(v)) ?? [];
		const option = placeholder ? USER_CONFIG.exec(placeholder)![1] : "";
		const variable = key === "ARMADA_CIPP_URL_CONFIG" ? "CIPP_MCP_URL" : (key ?? "").replace(/^CFG_/, "");
		const configured = Boolean(env[variable] || fileValues.has(variable) || saved[option]);
		if (!wanted(name, configured)) return [];

		const serverEnv = Object.fromEntries(
			Object.entries(server.env ?? {}).map(([k, v]) => {
				const match = USER_CONFIG.exec(v);
				if (!match) return [k, literal(root(v))];
				// armada's loader resolves CFG_ placeholders itself; "$$" stops Pi expanding them.
				if (k.startsWith("CFG_")) return [k, `$${v}`];
				return [k, literal(String(saved[match[1]!] ?? ""))];
			}),
		);
		const config: Server = { command: server.command, args: (server.args ?? []).map(root), env: serverEnv };
		return [{ name, config: { ...config, ...settings(name) } }];
	});

	// Department servers name their secrets as ${user_config.x} inside args or headers, which only Claude expands.
	// Args stay as they are: Pi passes them through, so an escape would reach the server.
	const departments = departmentServers(new Set(servers.map(([name]) => name))).flatMap(([name, server]) => {
		let configured = true;
		const fill = (value: string) =>
			root(value).replace(/\$\{user_config\.([^}]+)\}/g, (_match, option: string) => {
				const variable = option.toUpperCase();
				const secret = String(env[variable] || fileValues.get(variable) || saved[option] || "");
				if (!secret) configured = false;
				return secret;
			});
		const filled = (record: Record<string, string>) => Object.fromEntries(Object.entries(record).map(([k, v]) => [k, literal(fill(v))]));
		const config: Server = server.url
			? { url: server.url, ...(server.headers && { headers: filled(server.headers) }) }
			: { command: server.command, args: (server.args ?? []).map(fill), ...(server.env && { env: filled(server.env) }) };
		return wanted(name, configured) ? [{ name, config: { ...config, ...settings(name) } }] : [];
	});

	return [...armada, ...departments];
}

export function registerConnectors(pi: ExtensionAPI) {
	for (const { name, config } of connectorConfigs()) pi.registerMcpServer(name, config as Parameters<ExtensionAPI["registerMcpServer"]>[1]);
}
