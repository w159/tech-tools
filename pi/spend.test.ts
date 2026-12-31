// Run: bun test ./pi/spend.test.ts
import { expect, test } from "bun:test";
import { billingOf, learnKey, loginBilling, recordsFor, tallies } from "./spend.ts";

const PLAN = { provider: "anthropic", id: "opus", cost: { input: 5, output: 25 } };
const KEY = { provider: "openai", id: "gpt", cost: { input: 2, output: 8 } };
const LOCAL = { provider: "ollama", id: "llama", cost: { input: 0, output: 0 } };
const MODELS = [PLAN, KEY, LOCAL];

/** oauth: provider -> is it a subscription (undefined: Pi does not say). */
const registry = (oauth: Record<string, boolean | undefined> = { anthropic: true }) => ({
	find: (provider: string, id: string) => MODELS.find((m) => m.provider === provider && m.id === id),
	isUsingOAuth: (m: any) => m.provider in oauth,
	getProvider: (id: string) => ({ auth: { oauth: { isSubscription: oauth[id] } } }),
});
const used = (m: any, total: number | undefined, extra: object = {}) => ({ type: "message", message: { role: "assistant", provider: m.provider, model: m.id, usage: { input: 1000, output: 100, cacheRead: 0, cacheWrite: 0, cost: { total, ...extra } } } });
const record = (provider: string, plan: boolean | null, extra?: true) => ({ type: "custom", customType: "atlas-billing", data: { provider, plan, ...(extra ? { extra } : {}) } });
/** Atlas has followed the session from its start. */
const START = record("start", true);
const spend = (entries: unknown[], model: any, reg: any = registry()) => tallies({ modelRegistry: reg, model, sessionManager: { getEntries: () => [START, ...entries] } } as any);

test("no dollar figure anywhere while the model in use comes from a plan, whatever was billed before", () => {
	const t = spend([used(KEY, 0.5), used(PLAN, 9)], PLAN);
	expect(t.label).toBe("plan");
	expect(JSON.stringify(t.rows.map((r) => r.label))).not.toContain("$");
	expect(t.cost).toBe(0);
});

test("back on a billed model the session shows what was billed, and only that", () => {
	const list = [used(KEY, 0.5), used(PLAN, 9), used(KEY, 0.25)];
	expect(spend(list, KEY).label).toBe("$0.75");
	expect(spend(list, KEY).rows.map((r) => [r.provider, r.label])).toEqual([["openai", "$0.75"], ["anthropic", "plan"]]);
});

test("the account behind one provider changes: each answer keeps the billing it was given under", () => {
	const list = [record("anthropic", true), used(PLAN, 5), record("anthropic", false), used(PLAN, 2)];
	expect(spend(list, PLAN, registry({})).label).toBe("$2.00");
	// logged in to the plan again, before its first answer
	expect(spend(list, PLAN).label).toBe("plan");
	expect(spend([...list, record("anthropic", true), used(PLAN, 7)], PLAN).label).toBe("plan");
});

test("a plan past its limit that bills by token shows that cost", () => {
	expect(spend([record("anthropic", true), used(PLAN, 5), record("anthropic", false, true), used(PLAN, 2)], PLAN).label).toBe("$2.00");
});

test("usage from before the first record belongs to that record, not to today's login", () => {
	expect(spend([used(KEY, 3), record("openai", true), used(KEY, 1), record("openai", false), used(KEY, 0.5)], KEY).label).toBe("$0.50");
});

test("a price or a billing type nobody knows is said to be unknown, never a number", () => {
	expect(spend([used(LOCAL, 0)], LOCAL).label).toBe("unknown");
	expect(spend([used({ provider: "x", id: "gone" }, 0)], KEY).label).toBe("unknown");
	expect(spend([used(KEY, undefined)], KEY).label).toBe("unknown");
	// signed in, but Pi does not say whether that is a plan
	expect(spend([used(KEY, 4)], KEY, registry({ openai: undefined })).label).toBe("unknown");
	const broken = { ...registry(), isUsingOAuth: () => { throw new Error("no"); } };
	expect(spend([used(KEY, 4)], KEY, broken).label).toBe("unknown");
	expect(spend([record("openai", null), used(KEY, 4)], KEY).label).toBe("unknown");
});

test("a known part and an unknown part are both named", () => {
	expect(spend([used(KEY, 1.2), used(LOCAL, 0)], KEY).label).toBe("$1.20 + unknown");
});

test("a price the provider itself reports is known, also when it is nothing", () => {
	expect(spend([used(LOCAL, 0, { totalFromProvider: true })], LOCAL).label).toBe("$0.00");
	expect(spend([used(LOCAL, 0.03, { totalFromProvider: true })], LOCAL).label).toBe("$0.03");
});

test("before the first answer: zero on a billed model, plan on a plan, unknown without a price", () => {
	expect([KEY, PLAN, LOCAL].map((m) => spend([], m).label)).toEqual(["$0.00", "plan", "unknown"]);
});

test("large sums keep their cents", () => {
	expect(spend([used(KEY, 123.456)], KEY).label).toBe("$123.46");
	expect(spend([used(KEY, 0.001)], KEY).label).toBe("<$0.01");
});

test("plans that are paid with an API key are plans, a key bought through a login is not", () => {
	const key = (provider: string, baseUrl = "") => loginBilling(registry({}), { provider, baseUrl });
	for (const p of ["kimi-coding", "openai-codex", "github-copilot", "opencode-go", "qwen-token-plan-individual", "xiaomi-token-plan-sgp", "zai-coding-cn"]) expect([p, key(p)]).toEqual([p, "plan"]);
	expect(key("zai", "https://api.z.ai/api/coding/paas/v4")).toBe("plan");
	for (const p of ["openai", "opencode", "anthropic", "openrouter"]) expect([p, key(p)]).toEqual([p, "billed"]);
	expect(loginBilling(registry({ openrouter: undefined }), { provider: "openrouter" })).toBe("billed");
	expect(billingOf(registry(), PLAN, { plan: false, extra: true })).toBe("billed");
	expect(billingOf(registry(), PLAN, { plan: false })).toBe("plan");
});

test("providers only subagents use get their record too, once, and never the one in use", () => {
	const list = [used(PLAN, 1), { type: "usage", provider: "openai", model: "gpt", usage: { input: 1, cost: { total: 1 } } }];
	const ctx = { modelRegistry: registry(), model: PLAN, sessionManager: { getEntries: () => list } } as any;
	expect(recordsFor(ctx, new Map())).toEqual([{ provider: "openai", plan: false }]);
	expect(recordsFor(ctx, new Map([["openai", { plan: false }]]))).toEqual([]);
	expect(recordsFor({ ...ctx, modelRegistry: registry({ anthropic: true, openai: true }) }, new Map([["openai", { plan: false }]]))).toEqual([{ provider: "openai", plan: true }]);
});

test("usage from before Atlas followed the session is unknown where the account could have been either", () => {
	const old = (entries: unknown[], model: any, reg: any) => tallies({ modelRegistry: reg, model, sessionManager: { getEntries: () => entries } } as any);
	expect(old([used(PLAN, 9)], PLAN, registry({})).label).toBe("unknown");
	expect(old([used(PLAN, 9), record("anthropic", false), used(PLAN, 1)], PLAN, registry({})).label).toBe("$1.00 + unknown");
	// a provider without any login takes keys only, and a plan by its name is one
	const keys = { ...registry({}), getProvider: () => ({ auth: { apiKey: {} } }) };
	expect(old([used(KEY, 2)], KEY, keys).label).toBe("$2.00");
	expect(old([used({ provider: "openai-codex", id: "x" }, 2), used(KEY, 1)], KEY, keys).rows.map((r) => r.label)).toEqual(["$1.00", "plan"]);
});

test("a Claude plan token given as a key is a plan, wherever it was put", async () => {
	const by = (label: string | undefined, key?: string) => ({ ...registry({}), getProviderAuthStatus: () => ({ configured: true, label }), getApiKeyForProvider: async () => key });
	expect(loginBilling(by("ANTHROPIC_OAUTH_TOKEN"), PLAN)).toBe("plan");
	expect(loginBilling(by("ANTHROPIC_AUTH_TOKEN"), PLAN)).toBe("unknown");
	const stored = by(undefined, "sk-ant-oat01-x");
	expect(loginBilling(stored, PLAN)).toBe("unknown"); // not looked at yet
	await learnKey(stored, PLAN);
	expect(loginBilling(stored, PLAN)).toBe("plan");
	const plain = by("ANTHROPIC_API_KEY", "sk-ant-api03-x");
	await learnKey(plain, PLAN);
	expect(loginBilling(plain, PLAN)).toBe("billed");
	expect(loginBilling(by(undefined), KEY)).toBe("billed");
});

test("extra usage bills only until the full limits start over, with no new record needed", () => {
	const list = (until: number) => [{ type: "custom", customType: "atlas-billing", data: { provider: PLAN.provider, plan: false, extra: true, until } }, used(PLAN, 1.23)];
	expect(spend(list(Date.now() + 60_000), PLAN).label).toBe("$1.23");
	expect(spend(list(Date.now() - 1000), PLAN).label).toBe("plan");
});
