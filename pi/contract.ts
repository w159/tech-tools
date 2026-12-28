// Operating contract adherence between the hooks. Nothing here blocks or adds a turn: the Stop gate (completion_gate.py)
// stays the only thing that sends a reply back. A final reply without the contract header gets one with the ledger's phase,
// and the contract's prompt sections are put back if a request is about to leave without them.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { join } from "node:path";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { PLUGINS, readJson } from "./claude-shape.ts";
import { phaseOf } from "./statusline.ts";

export interface ContractState {
	header: "ok" | "missing" | "mismatch" | "unknown";
	/** The ledger's phase; without a ledger, the one the header names. */
	phase: string;
}

const SECTIONS = ["atlas_style", "atlas_hooks", "tech_tools"];
const contract = readJson(join(PLUGINS, "atlas", "contracts", "operating-contract.json"));
// The gate's own pattern, so the footer and the gate cannot disagree on what counts as a header.
const HEADER = new RegExp(contract.headerFirstLinePattern, "u");
/** Ledger phases a header can name. `docs` is not one, so it is never a mismatch. */
const NAMEABLE = new Set<string>(contract.phases.map((phase: { id: string }) => phase.id));

let state: ContractState = { header: "unknown", phase: "" };

export function contractState(): ContractState {
	return state;
}

const headerPhase = (reply: string) => HEADER.exec(reply.trimStart().split("\n")[0])?.[1];

// `blocked` is a way of stopping in any phase, not a phase of the ledger.
const contradicts = (named: string, ledger: string) => named !== "blocked" && NAMEABLE.has(ledger) && named !== ledger;

export function checkHeader(reply: string, ledger: string): ContractState {
	const named = headerPhase(reply);
	if (!named) return { header: "missing", phase: ledger };
	const off = contradicts(named, ledger);
	return { header: off ? "mismatch" : "ok", phase: ledger || named };
}

/** A later system message adds a section, or removes it with null. */
function applyPatch(present: Set<string>, sections: Record<string, unknown> | undefined) {
	for (const [name, value] of Object.entries(sections ?? {})) value === null ? present.delete(name) : present.add(name);
}

function presentSections(messages: any[]): Set<string> {
	const present = new Set<string>();
	for (const message of messages) if (message.role === "system") applyPatch(present, message.sections);
	return present;
}

/** The request's messages with the missing sections back in the head, or undefined when none is missing. */
export function restoreSections(messages: any[], wanted: Record<string, string | null | undefined>) {
	const present = presentSections(messages);
	const missing = SECTIONS.filter((name) => wanted[name] && !present.has(name));
	if (!missing.length) return;
	// Pi's own rendering of a section (dist/core/system-prompt.js).
	const patch = Object.fromEntries(missing.map((name) => [name, `<${name}>\n${wanted[name]}\n</${name}>`]));
	const [head, ...rest] = messages[0]?.role === "system" ? messages : [{ role: "system", content: "", timestamp: Date.now() }, ...messages];
	return [
		{ ...head, sections: { ...head.sections, ...patch } },
		// a later patch that removed one would undo the head
		...rest.map((message: any) =>
			message.role === "system" && message.sections
				? { ...message, sections: Object.fromEntries(Object.entries(message.sections).filter(([name]) => !missing.includes(name))) }
				: message,
		),
	];
}

/** The text of a final reply; empty for one that calls a tool (mid-turn) or was aborted or failed. */
function finalReplyText(message: any): string {
	if (message.role !== "assistant" || message.stopReason !== "stop" || !Array.isArray(message.content)) return "";
	return message.content.map((part: any) => (part.type === "text" ? part.text : "")).join("\n").trim();
}

/** The message with a header line on top. It names the ledger's phase and says who wrote it, so it claims nothing. */
function withHeader(message: any, ledger: string) {
	const { id, glyph } = contract.phases.find((p: { id: string }) => p.id === (ledger === "docs" ? "verify" : ledger)) ?? contract.phases[0];
	const at = message.content.findIndex((part: any) => part.type === "text" && part.text.trim());
	const header = `**ATLAS** | ${glyph} ${id} | header added by Atlas, the reply had none`;
	return { ...message, content: message.content.map((part: any, i: number) => (i === at ? { ...part, text: `${header}\n\n${part.text.trimStart()}` } : part)) };
}

export function registerContract(pi: ExtensionAPI) {
	// The object every before_agent_start handler writes into, read at request time, so registration order does not matter.
	let wanted: Record<string, string> = {};

	pi.on("session_start", () => {
		wanted = {};
		state = { header: "unknown", phase: "" };
	});
	pi.on("before_agent_start", (event) => {
		wanted = event.systemPromptOptions.sections as Record<string, string>;
	});
	// Fires before every LLM call, so it covers compaction, a model switch and a resume alike.
	pi.on("context_with_system", (event) => {
		const messages = restoreSections(event.messages, wanted);
		if (messages) return { messages };
	});

	if (process.env.ATLAS_PI_WORKER) return; // a worker's reply is its report, which has its own gate
	pi.on("message_end", (event, ctx: ExtensionContext) => {
		const text = finalReplyText(event.message);
		if (!text) return;
		try {
			const ledger = phaseOf(ctx.cwd, ctx.sessionManager.getSessionId());
			state = checkHeader(text, ledger);
			if (state.header !== "missing" || knobOff("ATLAS_GATE_HEADER")) return;
			const message = withHeader(event.message, ledger);
			state = checkHeader(finalReplyText(message), ledger);
			return { message };
		} catch {
			state = { header: "unknown", phase: "" };
		}
	});
}
