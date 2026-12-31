// What the statusline items need besides the usage: the run, git, the language, and the owner's own shell outputs.
// Nothing is read for an item that is not in the layout.
import { execFile } from "node:child_process";
import { readdirSync } from "node:fs";
import { hostname } from "node:os";
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { LineFacts } from "./line.ts";
import type { LineConfig } from "./line-config.ts";
import { readRepo, type Repo } from "./repo.ts";
import { stripEscapes } from "./strip-escapes.ts";

const RUNTIMES: readonly [RegExp, string][] = [
	[/^bun\.lockb?$/, "Bun"],
	[/^deno\.jsonc?$/, "Deno"],
	[/^package\.json$/, "Node"],
	[/^(pyproject\.toml|requirements\.txt|uv\.lock)$/, "Python"],
	[/^Cargo\.toml$/, "Rust"],
	[/^go\.mod$/, "Go"],
	[/^(Package\.swift|.*\.xcodeproj)$/, "Swift"],
	[/\.(sln|slnx|csproj)$/, ".NET"],
	[/^(pom\.xml|build\.gradle(\.kts)?)$/, "Java"],
	[/^Gemfile$/, "Ruby"],
	[/^composer\.json$/, "PHP"],
	[/\.ps(m|d)1$/, "PowerShell"],
];
export function runtimeOf(cwd: string): string {
	try {
		const names = readdirSync(cwd);
		return RUNTIMES.find(([pattern]) => names.some((n) => pattern.test(n)))?.[1] ?? "";
	} catch {
		return "";
	}
}

/** The Atlas facts back out of the one status entry statusline.ts writes. */
export function atlasOf(status: string): { phase: string; tasks: string } {
	const text = stripEscapes(status);
	const phase = /^(research|theory|test|validate|implement|verify|docs|done|blocked)\b/.exec(text)?.[1] ?? "";
	return { phase, tasks: /\btasks (\d+\/\d+)/.exec(text)?.[1]?.replace(/$/, " tasks") ?? "" };
}

const oneLine = (text: string) => stripEscapes(text).replace(/\s+/g, " ").trim();

type Work = Pick<LineFacts, "runMs" | "tools" | "speed" | "changed" | "ahead" | "behind" | "commit" | "host" | "session" | "runtime" | "outputs">;
const GIT_ITEMS = ["changes", "sync", "commit"];
const GIT_MS = 15_000;

/** Follows one session. `redraw` runs when something new came in. */
export function follow(view: { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void }) {
	let started = 0;
	let tools = 0;
	let speed = 0;
	let answering = 0;
	let repo: Repo | undefined;
	let asked = 0;
	let runtime: string | undefined;
	let life = 0;
	const outputs = new Map<string, string>();
	const ran = new Map<string, { at: number; busy: boolean; run: string }>();

	view.on("before_agent_start", () => {
		if (started) return;
		started = Date.now();
		tools = 0;
	});
	view.on("agent_start", () => void (started ||= Date.now()));
	view.on("tool_result", () => void tools++);
	view.on("message_start", (event) => void (event.message?.role === "assistant" && (answering = Date.now())));
	view.on("message_end", (event) => {
		if (event.message?.role !== "assistant" || !answering) return;
		const seconds = (Date.now() - answering) / 1000;
		answering = 0;
		const out = event.message.usage?.output ?? 0;
		// a cut or cached answer lasts no time and would read as thousands a second
		if (out > 0 && seconds >= 0.5) speed = Math.round(out / seconds);
	});
	view.on("agent_settled", () => {
		started = 0;
		asked = 0; // the files just changed
	});

	return {
		get busy() {
			return started > 0;
		},
		reset() {
			started = tools = speed = answering = asked = 0;
			repo = runtime = undefined;
			outputs.clear();
			ran.clear();
			life++;
		},
		now(ctx: ExtensionContext, config: LineConfig, redraw: () => void, clock = Date.now()): Work {
			const used = new Set(config.rows.flatMap((r) => r.items.filter((i) => !i.hide).map((i) => i.id)));
			const mine = life;
			if (GIT_ITEMS.some((id) => used.has(id)) && clock - asked >= GIT_MS) {
				asked = clock;
				void readRepo(ctx.cwd).then((next) => {
					if (mine !== life) return;
					repo = next;
					redraw();
				});
			}
			if (used.has("runtime")) runtime ??= runtimeOf(ctx.cwd);
			for (const own of config.custom) {
				if (own.kind !== "output" || !used.has(own.id)) continue;
				if (!config.trusted.includes(own.run)) {
					outputs.set(own.id, `${own.label}: not allowed yet`);
					continue;
				}
				const last = ran.get(own.id);
				if (last?.run === own.run && (last.busy || clock - last.at < (own.every ?? 30) * 1000)) continue;
				if (last?.run !== own.run) outputs.delete(own.id);
				const turn = { at: clock, busy: true, run: own.run };
				ran.set(own.id, turn);
				execFile("/bin/sh", ["-c", own.run], { cwd: ctx.cwd, timeout: 5000, maxBuffer: 64 * 1024 }, (error, stdout) => {
					turn.busy = false;
					if (mine !== life || ran.get(own.id) !== turn) return;
					const first = stripEscapes(stdout).split("\n").find((l) => l.trim()) ?? "";
					outputs.set(own.id, error && !first ? `${own.label} failed` : first.slice(0, 200));
					redraw();
				}).stdin?.end();
			}
			return {
				runMs: started ? Math.max(1, clock - started) : 0,
				tools,
				speed,
				changed: repo?.files?.length,
				ahead: repo?.ahead,
				behind: repo?.behind,
				commit: oneLine(repo?.last?.subject ?? ""),
				host: hostname().replace(/\.local$/, ""),
				session: oneLine((ctx.sessionManager as any).getSessionName?.() ?? ""),
				runtime: runtime ?? "",
				outputs,
			};
		},
	};
}
