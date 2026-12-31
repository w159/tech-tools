// What the session cost. Three rules: no dollar figure while the model in use comes from a plan, only usage that was
// billed is added up, and a price or a billing type nobody can tell is called unknown.
import type { ExtensionContext } from "@earendil-works/pi-coding-agent";

export type Billing = "plan" | "billed" | "unknown";
/** The session entry that says how a provider bills from here on; `plan: null` is unknown. */
export const BILLING = "atlas-billing";
export interface BillingRecord {
	provider: string;
	plan: boolean | null;
	/** A plan past its limit, now billed per token. */
	extra?: true;
	/** When every limit it is past has started over, and the plan pays again. */
	until?: number;
}
type Known = Pick<BillingRecord, "plan" | "extra" | "until">;
export type Tally = { provider: string; cost: number; unknown: boolean; tokens: number; model: string; plan: boolean; label: string };

export const fmtCost = (c: number) => (c >= 0.005 ? `$${c.toFixed(2)}` : c > 0 ? "<$0.01" : "$0.00");

/** Plans that are paid for with an API key, by Pi's provider ids and the addresses they answer on. */
const PLAN_PROVIDER = /token-plan|coding|codex|copilot|opencode-go|google-ai-ultra/;
const PLAN_ADDRESS = /token-plan|\/coding\b/;
/** Their login only fetches an ordinary API key. */
const KEY_LOGINS = ["openrouter"];

/** What the key in use for Claude is: a plan token given as a key bills nothing. Never the key itself. */
const claudeKeys = new WeakMap<object, Billing>();
/** Looks at the Claude key once, so that `loginBilling` can answer at once. */
export async function learnKey(registry: any, model: any): Promise<void> {
	if (model?.provider !== "anthropic" || typeof registry?.getApiKeyForProvider !== "function") return;
	const key = await registry.getApiKeyForProvider("anthropic").catch(() => undefined);
	claudeKeys.set(registry, typeof key !== "string" ? "unknown" : key.includes("sk-ant-oat") ? "plan" : "billed");
}
function claudeKey(registry: any): Billing {
	const from = registry.getProviderAuthStatus?.("anthropic")?.label;
	if (from === "ANTHROPIC_OAUTH_TOKEN") return "plan";
	if (from === "ANTHROPIC_AUTH_TOKEN") return "unknown"; // a gateway's token: who pays is its business
	return typeof registry.getApiKeyForProvider === "function" ? (claudeKeys.get(registry) ?? "unknown") : "billed";
}

/** How the account a model is used with bills, by its login alone. */
export function loginBilling(registry: any, model: any): Billing {
	try {
		if (PLAN_PROVIDER.test(model.provider) || PLAN_ADDRESS.test(model.baseUrl ?? "")) return "plan";
		if (KEY_LOGINS.includes(model.provider)) return "billed";
		if (!registry.isUsingOAuth(model)) return model.provider === "anthropic" ? claudeKey(registry) : "billed";
		return registry.getProvider(model.provider)?.auth?.oauth?.isSubscription === true ? "plan" : "unknown";
	} catch {
		return "unknown";
	}
}
/** The same for usage nobody recorded the billing of: today's login says nothing about then, unless the provider has one way to pay. */
function onlyBilling(registry: any, model: any): Billing {
	const now = loginBilling(registry, model);
	if (now === "plan" && (PLAN_PROVIDER.test(model.provider) || PLAN_ADDRESS.test(model.baseUrl ?? ""))) return now;
	if (KEY_LOGINS.includes(model.provider)) return now;
	const auth = registry?.getProvider?.(model.provider)?.auth;
	return auth && !auth.oauth ? now : "unknown";
}
const known = ({ plan }: Known): Billing => (plan === true ? "plan" : plan === false ? "billed" : "unknown");
export const pastPlan = (record: Known | undefined): boolean => !!record?.extra && (record.until ?? Infinity) > Date.now();
/** How the model in use bills now: its login, unless its plan is past the limit. */
export function billingOf(registry: any, model: any, record?: Known): Billing {
	const login = loginBilling(registry, model);
	return login === "plan" && pastPlan(record) ? "billed" : login;
}
export const recordOf = (provider: string, billing: Billing, extra = false): BillingRecord => ({ provider, plan: billing === "unknown" ? null : billing === "plan", ...(extra ? { extra: true as const } : {}) });

/** Zero rates mean a local model or a price Pi does not have. */
const priced = (model: any) => Object.values(model?.cost ?? {}).some((rate) => typeof rate === "number" && rate > 0);
const billingEntry = (e: any): BillingRecord | undefined => (e?.type === "custom" && e.customType === BILLING && e.data?.provider ? e.data : undefined);
/** The newest record of each provider. */
export function lastRecords(entries: any[]): Map<string, BillingRecord> {
	const last = new Map<string, BillingRecord>();
	for (const e of entries) {
		const record = billingEntry(e);
		if (record) last.set(record.provider, record);
	}
	return last;
}

export function tallies(ctx: Pick<ExtensionContext, "modelRegistry" | "model" | "sessionManager">) {
	const entries = ctx.sessionManager.getEntries() as any[];
	const registry: any = ctx.modelRegistry;
	const current: any = ctx.model;
	const find = (provider: string, id: string) => registry?.find?.(provider, id) ?? (current?.provider === provider && current.id === id ? current : undefined);

	// Each answer keeps the billing it was given under. What came before a provider's first record goes with that record,
	// except in a session from before Atlas kept records.
	const at = new Map<string, BillingRecord>();
	for (const e of entries) {
		const record = billingEntry(e);
		if (record && !at.has(record.provider)) at.set(record.provider, record);
	}
	let followed = false;
	const by = new Map<string, Tally>();
	const fresh = (provider: string, model: string, plan: boolean): Tally => ({ provider, model, plan, cost: 0, unknown: false, tokens: 0, label: "" });
	let input = 0, cacheRead = 0, cacheWrite = 0, tokens = 0;
	let last = { provider: String(current?.provider ?? "unknown"), model: String(current?.id ?? "") };
	for (const e of entries) {
		const record = billingEntry(e);
		if (record) {
			at.set(record.provider, record);
			followed = true;
		}
		if (e?.type === "model_change") last = { provider: String(e.provider), model: String(e.modelId) };
		const m = e?.type === "message" ? e.message : e;
		const u = m?.usage; // compaction, subagents and tool results spend too
		if (!u) continue;
		const from = m.provider ? { provider: String(m.provider), model: String(m.model ?? "") } : last;
		if (m.role === "assistant") last = from;
		const t = u.totalTokens ?? (u.input ?? 0) + (u.output ?? 0) + (u.cacheRead ?? 0) + (u.cacheWrite ?? 0);
		tokens += t;
		input += u.input ?? 0;
		cacheRead += u.cacheRead ?? 0;
		cacheWrite += u.cacheWrite ?? 0;
		const model = find(from.provider, from.model);
		const recorded = at.get(from.provider);
		const account = model ?? { provider: from.provider };
		const billing = !followed ? onlyBilling(registry, account) : recorded ? known(recorded) : loginBilling(registry, account);
		const total = u.cost?.total;
		const r = by.get(from.provider) ?? fresh(from.provider, from.model, true);
		r.tokens += t;
		r.plan &&= billing === "plan";
		if (billing === "billed" && Number.isFinite(total) && (total > 0 || u.cost.totalFromProvider === true || priced(model))) r.cost += total;
		else if (billing !== "plan" && (t || total)) r.unknown = true;
		if (m.role === "assistant") r.model = from.model;
		by.set(from.provider, r);
	}

	const active = current ? billingOf(registry, current, at.get(current.provider)) : undefined;
	if (current) {
		const r = by.get(current.provider) ?? fresh(current.provider, current.id, active === "plan");
		r.model = current.id;
		if (!r.tokens && (active === "unknown" || (active === "billed" && !priced(current)))) r.unknown = true;
		by.set(current.provider, r);
	}
	const rows = [...by.values()].sort((a, b) => Number(b.provider === current?.provider) - Number(a.provider === current?.provider) || b.tokens - a.tokens);
	const say = (cost: number, unknown: boolean) => (unknown ? (cost > 0 ? `${fmtCost(cost)} + unknown` : "unknown") : fmtCost(cost));
	const hidden = active === "plan";
	for (const r of rows) r.label = r.plan || (hidden && r.provider === current.provider) ? "plan" : hidden ? "" : say(r.cost, r.unknown);
	const cost = hidden ? 0 : rows.reduce((sum, r) => sum + r.cost, 0);
	const billed = rows.filter((r) => !r.plan);
	const label = hidden || (rows.length && !billed.length) ? "plan" : say(cost, !rows.length || billed.some((r) => r.unknown));
	const prompt = input + cacheRead + cacheWrite;
	return { rows, tokens, cost, label, active, cachePct: prompt > 0 ? Math.round((cacheRead / prompt) * 100) : 0 };
}
export type Spend = ReturnType<typeof tallies>;

/** Records still owed for providers only subagents use: their answers bring no headers here. */
export function recordsFor(ctx: Pick<ExtensionContext, "modelRegistry" | "model" | "sessionManager">, have: ReadonlyMap<string, Known>): BillingRecord[] {
	const owed: BillingRecord[] = [];
	for (const { provider, model, tokens } of tallies(ctx).rows) {
		if (!tokens || provider === ctx.model?.provider) continue;
		const now = recordOf(provider, loginBilling(ctx.modelRegistry, (ctx.modelRegistry as any)?.find?.(provider, model) ?? { provider }));
		const before = have.get(provider);
		if (!before || before.plan !== now.plan) owed.push(now);
	}
	return owed;
}
