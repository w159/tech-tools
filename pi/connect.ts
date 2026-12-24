// /armada-config: what `/plugin config` on armada is in Claude Code. Credentials are typed into Pi's own dialog, never
// into the chat, saved in the per-user file every armada connector already reads (~/.config/atlas/atlas.env, owner-only),
// and the connectors start again with them. It is also the way to sign in again after a key was rotated, and to sign out.
import type { ExtensionAPI, ExtensionCommandContext } from "@earendil-works/pi-coding-agent";
import { chmodSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { connectorConfigs, connectorFields, envFile, type Field, switchedOn } from "./connectors.ts";

const CODE_MODE = "codemode";
const GATEWAY = "gateway";
const CODE_MODES: Record<string, string> = {
	"only - five Code Mode tools instead of every connector's own": "only",
	"add - Code Mode next to the connectors' own tools": "add",
	"off - the connectors' own tools (default)": "off",
};

/** Sets, and with an empty string removes, `NAME=value` lines; every other line of the file stays as it is. */
export function saveValues(values: Record<string, string>, path = envFile()) {
	const lines = existsSync(path) ? readFileSync(path, "utf8").split("\n") : [];
	const kept = lines.filter((line) => !((/^\s*([A-Z0-9_]+)\s*=/.exec(line)?.[1] ?? "") in values));
	while (kept.at(-1) === "") kept.pop();
	const added = Object.entries(values).flatMap(([name, value]) => (value ? [`${name}=${value}`] : []));
	mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
	writeFileSync(`${path}.tmp`, [...kept, ...added, ""].join("\n"), { mode: 0o600 });
	renameSync(`${path}.tmp`, path);
	chmodSync(path, 0o600);
}

/** Adds the organization's gateway to Pi's own MCP config; signing in is Pi's `/mcp` (OAuth in the browser). */
export function saveGateway(url: string, agentDir = process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent")) {
	const path = join(agentDir, "mcp.json");
	const config = existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : {}; // a broken file throws: never overwrite it
	config.mcpServers = { ...config.mcpServers, "company-gateway": { url, exposure: "deferred", description: "The organization's vendor connectors (tickets, devices, security, identity) behind one sign-in" } };
	mkdirSync(agentDir, { recursive: true });
	writeFileSync(`${path}.tmp`, `${JSON.stringify(config, null, 2)}\n`, { mode: 0o600 });
	renameSync(`${path}.tmp`, path);
}

/** A one-line prompt; a secret shows as dots in the terminal. Undefined when the owner backs out. */
async function ask(ctx: ExtensionCommandContext, title: string, secret: boolean): Promise<string | undefined> {
	if (!secret) return ctx.ui.input(title);
	const { Input } = await import("@earendil-works/pi-tui"); // Pi provides it to extensions; the unit tests run without it
	return ctx.ui.custom<string | undefined>((tui, _theme, _keys, done) => {
		const input = new Input();
		input.focused = true;
		input.onSubmit = (value) => done(value);
		input.onEscape = () => done(undefined);
		return {
			render: (width: number) => [title.slice(0, width), `> ${"•".repeat(Math.min(input.getValue().length, Math.max(0, width - 2)))}`, "enter saves, esc cancels".slice(0, width)],
			handleInput: (data: string) => {
				input.handleInput(data);
				tui.requestRender();
			},
			invalidate() {},
		};
	});
}

const oneLine = (value: string) => value.replace(/[\r\n]/g, "").trim();

/** Asks for each field. Undefined when the owner backed out: nothing is saved then. */
async function fill(ctx: ExtensionCommandContext, fields: Field[]): Promise<Record<string, string> | undefined> {
	const values: Record<string, string> = {};
	for (const field of fields) {
		const answer = await ask(ctx, `${[field.title, field.description].filter(Boolean).join(": ")} (empty: ${field.set ? "keep the saved value" : "leave unset"})`, field.sensitive);
		if (answer === undefined) return;
		if (oneLine(answer)) values[field.variable] = oneLine(answer);
	}
	return values;
}

// A reload redraws the screen and loads this file again, so the outcome waits on globalThis and is shown after it.
const outcome = globalThis as { atlasConfigOutcome?: [string, "info" | "warning"] };

export function registerConnect(pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER) return;
	pi.on("session_start", (_event, ctx) => {
		if (outcome.atlasConfigOutcome) ctx.ui.notify(...outcome.atlasConfigOutcome);
		outcome.atlasConfigOutcome = undefined;
	});
	const finish = (ctx: ExtensionCommandContext, message: string, level: "info" | "warning" = "info") => {
		outcome.atlasConfigOutcome = [message, level];
		return ctx.reload();
	};
	const fields = () => connectorFields();

	pi.registerCommand("armada-config", {
		description: "Sign in to, change or sign out of an armada connector; set Code Mode; add the organization's gateway",
		getArgumentCompletions: (prefix) => [...Object.keys(fields()), CODE_MODE, GATEWAY].filter((name) => name.startsWith(prefix)).map((name) => ({ value: name, label: name })),
		handler: async (args, ctx) => {
			if (!ctx.hasUI) return;
			const all = fields();
			const running = new Set(connectorConfigs().map((c) => c.name));
			const label = (name: string) => `${name} - ${running.has(name) ? "configured" : !all[name]!.length ? "off" : `needs ${all[name]!.map((f) => f.title).slice(0, 3).join(", ")}`}`;
			const [typed, value] = args.trim().split(/\s+/);
			const chosen = typed || (await ctx.ui.select("Which connector?", [...Object.keys(all).map(label), `${CODE_MODE} - one small tool set for every connector`, `${GATEWAY} - your organization's shared gateway`]))?.split(" ")[0];
			if (!chosen) return;

			if (chosen === GATEWAY) {
				const url = value || (await ctx.ui.input("Gateway address, ending in /mcp"));
				if (!url) return;
				if (!/^https:\/\/\S+\/mcp$/.test(url.trim())) return ctx.ui.notify("The gateway address starts with https:// and ends in /mcp, for example https://gateway.example.com/mcp", "error");
				saveGateway(url.trim());
				return finish(ctx, "Gateway saved as company-gateway. Open /mcp, pick it and sign in.");
			}
			if (chosen === CODE_MODE) {
				const mode = value || CODE_MODES[(await ctx.ui.select("Code Mode", Object.keys(CODE_MODES))) ?? ""];
				if (!mode) return;
				if (!Object.values(CODE_MODES).includes(mode)) return ctx.ui.notify(`No Code Mode ${mode}. It is one of: ${Object.values(CODE_MODES).join(", ")}`, "error");
				saveValues({ ARMADA_CODEMODE: mode === "off" ? "" : mode });
				return finish(ctx, `Code Mode is ${mode}.`);
			}
			if (!all[chosen]) return ctx.ui.notify(`No connector ${chosen}. There are: ${Object.keys(all).join(", ")}`, "error");
			if (!all[chosen].length) {
				const others = switchedOn().filter((name) => name !== chosen);
				const on = others.length === switchedOn().length;
				saveValues({ ARMADA_PI_SERVERS: (on ? [...others, chosen] : others).join(",") });
				return finish(ctx, on ? `${chosen} is on.${chosen === "pdf" ? "" : " Open /mcp, pick it and sign in."}` : `${chosen} is off.`);
			}
			const out = "Sign out (remove its saved values)";
			if (running.has(chosen) && (await ctx.ui.select(chosen, ["Change its sign-in", out])) === out) {
				saveValues(Object.fromEntries(all[chosen].map((f) => [f.variable, ""])));
				const left = connectorFields()[chosen]?.some((f) => f.set);
				return finish(ctx, `${chosen}: saved values removed.${left ? " It is still configured from your shell or from Claude Code's saved options." : ""}`, left ? "warning" : "info");
			}
			// Only the terminal UI can mask what is typed, so elsewhere a secret is never asked for.
			if (ctx.mode !== "tui" && all[chosen].some((f) => f.sensitive)) {
				return ctx.ui.notify(`${chosen}: a secret is only typed in the terminal UI. Run /armada-config ${chosen} there, or set ${all[chosen].map((f) => f.variable).join(", ")} in ${envFile()}.`, "error");
			}
			const values = await fill(ctx, all[chosen]);
			if (!values || !Object.keys(values).length) return ctx.ui.notify(`${chosen}: nothing changed.`, "info");
			saveValues(values);
			const shadowed = Object.keys(values).filter((name) => process.env[name] && process.env[name] !== values[name]);
			return finish(
				ctx,
				shadowed.length ? `${chosen}: saved, but ${shadowed.join(", ")} set in your shell wins over it. Unset it there.` : `${chosen}: saved. Ask for its status to check the sign-in.`,
				shadowed.length ? "warning" : "info",
			);
		},
	});
}
