// Pi's footer in the Atlas style. setFooter replaces the built-in footer, so this draws all of it again
// (dist/modes/interactive/components/footer.js in Pi 1.11.0) and gives the Atlas status entry (statusline.ts) its own line.
// Reusing that entry keeps one source for the phase, run time, limits, gates and fallow figure.
import { isAbsolute, relative, resolve, sep } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import type { ContractState } from "./contract.ts";

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Tui = Pick<typeof import("@earendil-works/pi-tui"), "truncateToWidth" | "visibleWidth" | "wrapTextWithAnsi">;
type Colors = { fg(color: any, text: string): string };
type Data = { getGitBranch(): string | null; getExtensionStatuses(): ReadonlyMap<string, string>; getAvailableProviderCount(): number };

const KEY = "atlas";

function tokens(n: number): string {
	if (n < 1000) return `${n}`;
	const [unit, suffix] = n < 1_000_000 ? [1000, "k"] : [1_000_000, "M"];
	return `${n < unit * 10 ? (n / unit).toFixed(1) : Math.round(n / unit)}${suffix}`;
}

const oneLine = (text: string) => text.replace(/[\r\n\t]/g, " ").replace(/ +/g, " ").trim();

const homeDir = () => process.env.HOME || process.env.USERPROFILE;

const outsideHome = (rel: string) => rel === ".." || rel.startsWith(`..${sep}`) || isAbsolute(rel);

function folder(cwd: string, home = homeDir()): string {
	if (!home) return cwd;
	const rel = relative(resolve(home), resolve(cwd));
	if (outsideHome(rel)) return cwd;
	return rel ? `~${sep}${rel}` : "~";
}

const emptyTotals = () => ({ input: 0, output: 0, cacheRead: 0, cacheWrite: 0, cost: 0, hit: undefined as number | undefined });
type Totals = ReturnType<typeof emptyTotals>;

const COUNTED = ["input", "output", "cacheRead", "cacheWrite"] as const;
const costOf = (usage: any): number => usage.cost?.total ?? 0;

function addUsage(sum: Totals, usage: any) {
	for (const key of COUNTED) sum[key] += usage[key] ?? 0;
	sum.cost += costOf(usage);
}

/** Share of the last prompt that came from cache. */
function hitRate(usage: any): number | undefined {
	const prompt = usage.input + usage.cacheRead + usage.cacheWrite;
	return prompt > 0 ? (usage.cacheRead / prompt) * 100 : undefined;
}

const messageOf = (entry: any) => (entry.type === "message" ? entry.message : undefined);
// Only assistant and tool result messages carry usage.
const usageOf = (entry: any, message: any) => (message ? message.usage : entry.usage);

function addEntry(sum: Totals, entry: any) {
	const message = messageOf(entry);
	const usage = usageOf(entry, message);
	if (!usage) return;
	addUsage(sum, usage);
	if (message?.role === "assistant") sum.hit = hitRate(usage);
}

/** Token and cost totals over every session entry, as the built-in footer counts them. */
export function totalsOf(entries: readonly any[]) {
	const sum = emptyTotals();
	for (const entry of entries) addEntry(sum, entry);
	return sum;
}

// shortcut: Radius "(payg)" and plan-pool labels are internal to Pi, so only subscriptions are labelled; use a public billing label if Pi adds one.
const subscriptionPlan = (provider: any): boolean => provider?.auth?.oauth?.isSubscription === true;

const oauthSubscription = (registry: ExtensionContext["modelRegistry"], model: NonNullable<ExtensionContext["model"]>) =>
	registry.isUsingOAuth(model) && subscriptionPlan(registry.getProvider(model.provider));

function subscription(ctx: ExtensionContext): boolean {
	const model = ctx.model;
	if (!model) return false;
	if (model.provider === "kimi-coding") return true;
	return oauthSubscription(ctx.modelRegistry, model);
}

/** Under a virtual model, the physical model that answered last. */
function routed(ctx: ExtensionContext): string {
	if ((ctx.model?.api as string | undefined) !== "pi-virtual") return "";
	const last = ctx.sessionManager
		.getBranch()
		.findLast((e: any) => e.type === "message" && e.message.role === "assistant" && !["error", "aborted"].includes(e.message.stopReason)) as any;
	return last ? ` → ${last.message.model}` : "";
}

const SGR = "(?:\\x1b\\[[\\d;]*m)*";
const SEGMENT_PHASE = new RegExp(`(atlas  ${SGR})[a-z][\\w-]*(?: (\\d+/\\d+)|${SGR} · )`);

/** The status entry can open with the gates' phase, and its run-state segment names the todo phase too: keep that one's task count only. */
export function phaseOnce(status: string): string {
	if (!/^[a-z-]+(?= \||$)/.test(status)) return status;
	return status.replace(SEGMENT_PHASE, (_, head, count) => (count ? `${head}tasks ${count}` : head));
}

function pwdLine(session: ExtensionContext["sessionManager"], branch: string | null): string {
	const name = session.getSessionName();
	return `${folder(session.getCwd())}${branch ? ` (${branch})` : ""}${name ? ` • ${name}` : ""}`;
}

const TOKEN_MARKS = [["↑", "input"], ["↓", "output"], ["R", "cacheRead"], ["W", "cacheWrite"]] as const;

const tokenStats = (t: Totals) => TOKEN_MARKS.flatMap(([mark, key]) => (t[key] ? [`${mark}${tokens(t[key])}`] : []));

const cacheHitStats = (t: Totals) => ((t.cacheRead || t.cacheWrite) && t.hit !== undefined ? [`CH${t.hit.toFixed(1)}%`] : []);

function costStats(cost: number, sub: boolean): string[] {
	const stats: string[] = [];
	if (cost || sub) stats.push(`$${cost.toFixed(3)}`);
	if (sub) stats.push("(sub)");
	return stats;
}

type Usage = ReturnType<ExtensionContext["getContextUsage"]>;

const filledPercent = (usage: Usage) => usage?.percent ?? 0;

function percentLabel(usage: Usage): string {
	if (usage?.percent === null) return "?";
	return `${filledPercent(usage).toFixed(1)}%`;
}

const modelWindow = (ctx: ExtensionContext) => ctx.model?.contextWindow ?? 0;
const contextWindow = (usage: Usage, ctx: ExtensionContext) => usage?.contextWindow ?? modelWindow(ctx);

function contextTone(full: number): string {
	if (full > 90) return "error";
	return full > 70 ? "warning" : "dim";
}

function leftSide({ truncateToWidth }: Tui, theme: Colors, ctx: ExtensionContext, totals: Totals, auto: boolean, width: number): string {
	const stats = [...tokenStats(totals), ...cacheHitStats(totals), ...costStats(totals.cost, subscription(ctx))];
	const usage = ctx.getContextUsage();
	const context = `${percentLabel(usage)}/${tokens(contextWindow(usage, ctx))}${auto ? " (auto)" : ""}`;
	// Dimmed in separate runs: a colour reset inside an outer dim would cancel it for the rest of the line.
	const tone = contextTone(filledPercent(usage));
	let left = [stats.length ? theme.fg("dim", stats.join(" ")) : "", theme.fg(tone, context)].filter(Boolean).join(" ");
	if (process.env.PI_EXPERIMENTAL === "1") left += ` ${theme.fg("dim", "•")} ${theme.fg("warning", "xp")}`;
	return truncateToWidth(left, width);
}

function reasoningLabel(model: ExtensionContext["model"], thinking: string): string {
	if (!model?.reasoning) return "";
	return thinking === "off" ? " • thinking off" : ` • ${thinking}`;
}

const modelLabel = (ctx: ExtensionContext, thinking: string) => `${ctx.model?.id || "no-model"}${reasoningLabel(ctx.model, thinking)}${routed(ctx)}`;

/** The provider goes in front only when there is a choice of providers and it fits. */
function withProvider({ visibleWidth }: Tui, right: string, model: ExtensionContext["model"], data: Data, room: number): string {
	if (data.getAvailableProviderCount() > 1 && model && visibleWidth(`(${model.provider}) ${right}`) <= room) return `(${model.provider}) ${right}`;
	return right;
}

function statLine(tui: Tui, theme: Colors, left: string, ctx: ExtensionContext, data: Data, thinking: string, width: number): string {
	const { truncateToWidth, visibleWidth } = tui;
	const label = modelLabel(ctx, thinking);
	const room = width - visibleWidth(left) - 2;
	const named = withProvider(tui, label, ctx.model, data, room);
	const right = room > 0 ? truncateToWidth(named, room, "") : "";
	return right ? left + " ".repeat(Math.max(0, width - visibleWidth(left) - visibleWidth(right))) + theme.fg("dim", right) : left;
}

/** Other extensions' status entries, on one line. */
function otherStatusLines({ truncateToWidth }: Tui, theme: Colors, statuses: ReadonlyMap<string, string>, width: number): string[] {
	const others = [...statuses]
		.filter(([key]) => key !== KEY)
		.sort(([a], [b]) => a.localeCompare(b))
		.map(([, text]) => oneLine(text));
	return others.length ? [truncateToWidth(others.join(" "), width, theme.fg("dim", "..."))] : [];
}

let onScreen = false;
/** True while this footer is the one drawn: another setFooter disposes it without a word. */
export const footerOnScreen = () => onScreen;

// Only a broken header is worth a cell: "ok" and "unknown" say nothing the owner can act on.
export function headerAlert(contract: ContractState | undefined): string {
	const { header, phase } = contract ?? { header: "unknown", phase: "" };
	if (header === "missing") return "header missing";
	if (header === "mismatch") return `header mismatch (ledger: ${phase})`;
	return "";
}

// Wrapped, not cut: the gate state and fallow figure sit at the end of the line.
function atlasLines({ truncateToWidth, wrapTextWithAnsi }: Tui, theme: Colors, status: string | undefined, contract: ContractState | undefined, width: number): string[] {
	const atlas = phaseOnce(status ?? "").replace("atlas  ", "");
	const alert = headerAlert(contract);
	const parts = [alert && theme.fg("warning", alert), oneLine(atlas)].filter(Boolean).join(" | ");
	return parts ? wrapTextWithAnsi(`${theme.fg("accent", "▌ ATLAS")} ${parts}`, Math.max(1, width)).map((l: string) => truncateToWidth(l, width, "")) : [];
}

export function footerLines(
	tui: Tui,
	width: number,
	ctx: ExtensionContext,
	data: Data,
	theme: Colors,
	extra: { totals: ReturnType<typeof totalsOf>; thinking: string; auto: boolean; contract?: ContractState },
): string[] {
	const pwd = pwdLine(ctx.sessionManager, data.getGitBranch());
	const left = leftSide(tui, theme, ctx, extra.totals, extra.auto, width);
	const stat = statLine(tui, theme, left, ctx, data, extra.thinking, width);
	const statuses = data.getExtensionStatuses();
	return [
		tui.truncateToWidth(theme.fg("dim", pwd), width, theme.fg("dim", "...")),
		stat,
		...otherStatusLines(tui, theme, statuses, width),
		...atlasLines(tui, theme, statuses.get(KEY), extra.contract, width),
	];
}

export function registerFooter(view: View, pi: ExtensionAPI) {
	view.on("session_start", async (_event, ctx) => {
		// Imports live here: only Pi itself is sure to resolve these packages, and the adapter must load without them.
		const helpers = await import("@earendil-works/pi-tui");
		// shortcut: auto-compaction is read once per session, so a /settings toggle shows on the next one.
		let auto = true;
		try {
			const { SettingsManager } = await import("@earendil-works/pi-coding-agent");
			auto = SettingsManager.create(ctx.cwd).getCompactionEnabled();
		} catch {
			// unreadable settings: Pi's default is on
		}
		// Loaded apart from the footer: a contract module that fails to load must not take the footer down with it.
		const contract = await import("./contract.ts").catch(() => undefined);
		ctx.ui.setFooter((tui, theme, data) => {
			const off = data.onBranchChange(() => tui.requestRender());
			// The footer renders on every frame; entries are append-only, so the totals change only when the leaf does.
			let key = "";
			let totals = totalsOf([]);
			onScreen = false;
			return {
				dispose() {
					onScreen = false;
					off();
				},
				invalidate() {},
				render(width: number) {
					try {
						const next = `${ctx.sessionManager.getSessionId()}:${ctx.sessionManager.getLeafId()}`;
						if (next !== key) {
							totals = totalsOf(ctx.sessionManager.getEntries());
							key = next;
						}
						const lines = footerLines(helpers, width, ctx, data, theme, { totals, thinking: pi.getThinkingLevel() || "off", auto, contract: contract?.contractState() });
						onScreen = true;
						return lines;
					} catch {
						onScreen = false; // the header warning is not being shown
						return ["atlas footer: render failed".slice(0, Math.max(0, width))]; // a throwing footer would take the whole TUI down
					}
				},
			};
		});
	});
	view.on("session_shutdown", (_event, ctx) => ctx.ui.setFooter(undefined));
}
