import { randomUUID } from "node:crypto";
import type { Tool } from "@modelcontextprotocol/sdk/types.js";
import type { Identity } from "../auth.js";
import type { Actor, AuditLogger } from "../audit.js";
import type { Decision } from "../policy.js";
import { PiiVaults, type PiiVault } from "./pii.js";
import { runSandboxed, type SandboxLimits } from "./sandbox.js";
import { ScriptError, type ScriptStore } from "./scripts.js";
import { search } from "./search.js";
import { guestPrelude, namespaceOf, type Detail, type SdkFunction } from "./sdk.js";

// ---------------------------------------------------------------------------
// Code Mode: two tools (search, execute) in place of every connector's tool
// list. The model searches the typed SDK for what it needs, then writes a
// short program that calls those functions inside a QuickJS sandbox. The
// sandbox has no file system and no network; its only way out is __gw_call,
// which comes back here and goes through the same policy decision and audit
// line as a direct tool call. Reads run; writes are recorded as a plan that
// only apply_writes (marked destructive, so the client asks the user) runs.
// ---------------------------------------------------------------------------

export type CodeModeSetting = "off" | "add" | "only";
export const CODEMODE_SETTINGS: readonly CodeModeSetting[] = ["off", "add", "only"];

export const SEARCH = "search";
export const EXECUTE = "execute";
export const APPLY_WRITES = "apply_writes";
export const SAVE_SCRIPT = "save_script";
export const APPROVE_SCRIPT = "approve_script";
export const CODEMODE_TOOL_NAMES: readonly string[] = [SEARCH, EXECUTE, APPLY_WRITES, SAVE_SCRIPT, APPROVE_SCRIPT];

export type Via = "codemode" | "codemode_apply";

export interface ToolResult {
  isError?: boolean;
  [key: string]: unknown;
}

// What Code Mode needs from the gateway. Gateway implements it; tests can too.
export interface CodeModeHost {
  // Connector functions this identity may call (policy already applied).
  functionsFor(identity: Identity): SdkFunction[];
  // Connector and definition of a tool name, or undefined if unknown.
  lookup(name: string): { connector: string; tool: Tool } | undefined;
  decide(identity: Identity, connector: string, tool: Tool): Decision;
  // A tool call through the gateway's normal path: policy, backend, audit.
  call(identity: Identity, name: string, args: Record<string, unknown>, requestId: string, via: Via): Promise<ToolResult>;
  // Whether this identity holds any grant on a vendor connector.
  hasConnectorGrant(identity: Identity): boolean;
}

export interface CodeModeOptions {
  host: CodeModeHost;
  audit: AuditLogger;
  scripts: ScriptStore;
  pii: boolean;
  limits?: Partial<SandboxLimits>;
  planTtlMs?: number;
}

interface PlanStep {
  step: number;
  connector: string;
  tool: string;
  args: Record<string, unknown>;
}

interface Plan {
  userKey: string;
  clientId?: string;
  steps: PlanStep[];
  expiresAt: number;
}

const PLAN_TTL_MS = 15 * 60 * 1000;
const MAX_PLANS = 1000;
const MAX_STEPS = 50;

// approve_script is checked as a write on the "gateway" connector: only a role
// granted write there (an approver) may approve.
const APPROVE_TOOL: Tool = {
  name: APPROVE_SCRIPT,
  title: "Approve a saved script",
  description:
    "Approve a saved draft script so it can be run by name with execute({ script }). Give the sha256 save_script returned, so you approve exactly what was reviewed.",
  inputSchema: {
    type: "object",
    properties: {
      name: { type: "string" },
      sha256: { type: "string", description: "sha256 of the draft as save_script returned it" },
    },
    required: ["name", "sha256"],
  },
  annotations: { title: "Approve a saved script", readOnlyHint: false, destructiveHint: false },
};

function text(t: string, isError = false): ToolResult {
  return { ...(isError ? { isError: true } : {}), content: [{ type: "text", text: t }] };
}

function actorOf(identity: Identity): Actor {
  return { sub: identity.sub, email: identity.email, idp: identity.idp, tenant: identity.tenant };
}

// Backend result -> value the guest code sees. An error result becomes a
// thrown Error in the guest, so try/catch works the way the model expects.
export function resultValue(result: ToolResult): unknown {
  const content = Array.isArray(result.content) ? (result.content as Array<Record<string, unknown>>) : [];
  const texts = content.map((c) => (c.type === "text" && typeof c.text === "string" ? c.text : `[${String(c.type)} content]`));
  if (result.isError === true) throw new Error(texts.join("\n") || "tool returned an error");
  if (result.structuredContent !== undefined) return result.structuredContent;
  if (texts.length === 1) {
    const t = texts[0]!;
    try {
      return JSON.parse(t) as unknown;
    } catch {
      return t;
    }
  }
  return texts;
}

function str(args: Record<string, unknown>, key: string): string | undefined {
  const v = args[key];
  return typeof v === "string" && v !== "" ? v : undefined;
}

export class CodeMode {
  private readonly host: CodeModeHost;
  private readonly audit: AuditLogger;
  private readonly scripts: ScriptStore;
  private readonly pii: boolean;
  private readonly limits: Partial<SandboxLimits>;
  private readonly planTtlMs: number;
  private readonly vaults = new PiiVaults();
  private readonly plans = new Map<string, Plan>();

  constructor(opts: CodeModeOptions) {
    this.host = opts.host;
    this.audit = opts.audit;
    this.scripts = opts.scripts;
    this.pii = opts.pii;
    this.limits = opts.limits ?? {};
    this.planTtlMs = opts.planTtlMs ?? PLAN_TTL_MS;
  }

  canApprove(identity: Identity): boolean {
    return this.host.decide(identity, "gateway", APPROVE_TOOL).allow;
  }

  // The Code Mode tools this identity sees. execute's description is a short
  // primer built for the identity: which namespaces it may use and how.
  toolsFor(identity: Identity): Tool[] {
    if (!this.host.hasConnectorGrant(identity)) return this.canApprove(identity) ? [APPROVE_TOOL] : [];
    const fns = this.host.functionsFor(identity);
    const byNs = new Map<string, { read: number; write: number }>();
    for (const f of fns) {
      const ns = namespaceOf(f.connector);
      const c = byNs.get(ns) ?? { read: 0, write: 0 };
      if (f.effect === "read") c.read += 1;
      else c.write += 1;
      byNs.set(ns, c);
    }
    const nsList = [...byNs].map(([ns, c]) => `${ns} (${c.read} read${c.write ? `, ${c.write} write` : ""})`).join(", ");
    const tools: Tool[] = [
      {
        name: SEARCH,
        title: "Search connector functions",
        description:
          "Find connector functions for execute. With no query: an overview of every connector you can use. With a query (\"stale devices\", \"phish prone users\"): matching functions as TypeScript signatures. detail=names for one line each, full for every parameter documented. Also finds approved scripts.",
        inputSchema: {
          type: "object",
          properties: {
            query: { type: "string" },
            connector: { type: "string", description: "Only this connector (id or namespace)" },
            detail: { type: "string", enum: ["names", "signatures", "full"] },
            limit: { type: "integer", minimum: 1, maximum: 50 },
          },
        },
        annotations: { title: "Search connector functions", readOnlyHint: true, destructiveHint: false },
      },
      {
        name: EXECUTE,
        title: "Run a connector script",
        description: [
          "Run JavaScript or TypeScript that calls connector functions, and get back only what it returns.",
          `Namespaces you can use: ${nsList || "none"}.`,
          "Call them with await, e.g. `const d = await ns.fn({ ... }); return d.filter(x => ...).length;`. Use search first to get exact function names and arguments. Promise.all works for parallel calls.",
          "Filter, join and count inside the code and return only what is needed: the returned value is capped at about 50 KB. console.log output comes back too.",
          "No file system, network, require or timers. Write functions do not run here: they are recorded as a plan and return { planned: true }; apply_writes runs the plan after the user agrees.",
          this.pii
            ? "Names, emails and phone numbers come back as placeholders such as [EMAIL_1]; use a placeholder in later code (as a string) and the real value is sent to the connector."
            : "",
          "Or run an approved script: { script: \"name\", params: { ... } }.",
        ]
          .filter(Boolean)
          .join(" "),
        inputSchema: {
          type: "object",
          properties: {
            code: { type: "string", description: "Body of an async function; use return for the result" },
            script: { type: "string", description: "Name of an approved script to run instead of code" },
            params: { type: "object", description: "Params for the script, available as the global `params`" },
          },
        },
        annotations: { title: "Run a connector script", readOnlyHint: true, destructiveHint: false },
      },
      {
        name: APPLY_WRITES,
        title: "Apply planned writes",
        description:
          "Run the write steps an execute call planned. Each step is checked against your role again and audited. Show the user the plan and get their agreement before calling this. A plan runs once and expires after 15 minutes.",
        inputSchema: { type: "object", properties: { plan_id: { type: "string" } }, required: ["plan_id"] },
        annotations: { title: "Apply planned writes", readOnlyHint: false, destructiveHint: true },
      },
      {
        name: SAVE_SCRIPT,
        title: "Save a script draft",
        description:
          "Save execute code that worked as a draft script, so it can be run again by name with new params once an approver approves it. Read params from the global `params`.",
        inputSchema: {
          type: "object",
          properties: {
            name: { type: "string", description: "lowercase-with-dashes" },
            description: { type: "string" },
            code: { type: "string" },
            params: { type: "object", description: "JSON Schema of the params" },
          },
          required: ["name", "description", "code"],
        },
        annotations: { title: "Save a script draft", readOnlyHint: false, destructiveHint: false },
      },
    ];
    if (this.canApprove(identity)) tools.push(APPROVE_TOOL);
    return tools;
  }

  async handle(identity: Identity, name: string, args: Record<string, unknown> | undefined, requestId: string): Promise<ToolResult> {
    const a = args ?? {};
    if (name === APPROVE_SCRIPT) return this.approveScript(identity, a, requestId);
    if (!this.host.hasConnectorGrant(identity)) {
      this.audit.emit({
        request_id: requestId,
        event: "tool_call",
        actor: actorOf(identity),
        client_id: identity.clientId,
        roles: [...identity.roles],
        tool: name,
        connector: "gateway",
        decision: "deny",
        reason: "no_grant",
      });
      return text(`Access denied: ${name} (no_grant)`, true);
    }
    if (name === SEARCH) return this.search(identity, a);
    if (name === EXECUTE) return this.execute(identity, a, requestId);
    if (name === APPLY_WRITES) return this.applyWrites(identity, a, requestId);
    if (name === SAVE_SCRIPT) return this.saveScript(identity, a, requestId);
    return text(`Unknown tool: ${name}`, true);
  }

  private vault(identity: Identity): PiiVault | undefined {
    return this.pii ? this.vaults.for(identity.userKey) : undefined;
  }

  private search(identity: Identity, a: Record<string, unknown>): ToolResult {
    const detail = str(a, "detail");
    if (detail !== undefined && !["names", "signatures", "full"].includes(detail)) {
      return text("detail must be names, signatures or full", true);
    }
    const limit = a.limit;
    if (limit !== undefined && (typeof limit !== "number" || !Number.isInteger(limit) || limit < 1 || limit > 50)) {
      return text("limit must be an integer between 1 and 50", true);
    }
    return text(
      search(this.host.functionsFor(identity), this.scripts.runnable(), {
        query: str(a, "query"),
        connector: str(a, "connector"),
        detail: detail as Detail | undefined,
        limit: limit as number | undefined,
      }),
    );
  }

  private purgePlans(now = Date.now()): void {
    for (const [id, p] of this.plans) if (p.expiresAt <= now) this.plans.delete(id);
    while (this.plans.size > MAX_PLANS) this.plans.delete(this.plans.keys().next().value as string);
  }

  private async execute(identity: Identity, a: Record<string, unknown>, requestId: string): Promise<ToolResult> {
    const code = typeof a.code === "string" ? a.code : undefined;
    const scriptName = str(a, "script");
    if ((code === undefined) === (scriptName === undefined)) return text("give exactly one of code or script", true);
    if (a.params !== undefined && (a.params === null || typeof a.params !== "object" || Array.isArray(a.params))) {
      return text("params must be an object", true);
    }
    const vault = this.vault(identity);
    let source: string;
    if (scriptName !== undefined) {
      const script = this.scripts.get(scriptName);
      if (!script) return text(`No approved script named ${scriptName} (drafts do not run until approved)`, true);
      source = script.code;
    } else {
      source = vault ? vault.detokenizeCode(code!) : code!;
    }
    const params = vault ? vault.detokenize(a.params ?? {}) : (a.params ?? {});

    const fns = this.host.functionsFor(identity);
    const steps: PlanStep[] = [];
    const bridge = async (toolName: string, toolArgs: Record<string, unknown>): Promise<unknown> => {
      const realArgs = (vault ? vault.detokenize(toolArgs) : toolArgs) as Record<string, unknown>;
      const entry = this.host.lookup(toolName);
      if (entry && entry.connector !== "gateway") {
        const decision = this.host.decide(identity, entry.connector, entry.tool);
        if (decision.effect !== "read") {
          const base = {
            request_id: requestId,
            event: "tool_call" as const,
            actor: actorOf(identity),
            client_id: identity.clientId,
            roles: [...identity.roles],
            tool: toolName,
            connector: entry.connector,
            effect: decision.effect,
            reason: decision.reason,
            args_hmac: this.audit.argsHmac(realArgs),
            via: "codemode" as const,
          };
          if (!decision.allow) {
            this.audit.emit({ ...base, decision: "deny", duration_ms: 0 });
            throw new Error(`Access denied: ${toolName} (${decision.reason})`);
          }
          if (steps.length >= MAX_STEPS) throw new Error(`a plan holds at most ${MAX_STEPS} write steps`);
          const step = steps.length + 1;
          steps.push({ step, connector: entry.connector, tool: toolName, args: realArgs });
          this.audit.emit({ ...base, decision: "allow", outcome: "planned", duration_ms: 0 });
          return { planned: true, step, tool: toolName };
        }
      }
      return resultValue(await this.host.call(identity, toolName, realArgs, requestId, "codemode"));
    };

    const run = await runSandboxed({
      code: source,
      prelude: guestPrelude(fns),
      bridge,
      limits: this.limits,
      globals: { params },
    });

    let plan: { plan_id: string; expires_at: string; steps: Array<{ step: number; tool: string; args: unknown }> } | undefined;
    if (run.ok && steps.length > 0) {
      this.purgePlans();
      const planId = randomUUID();
      const expiresAt = Date.now() + this.planTtlMs;
      this.plans.set(planId, { userKey: identity.userKey, clientId: identity.clientId, steps, expiresAt });
      plan = {
        plan_id: planId,
        expires_at: new Date(expiresAt).toISOString(),
        steps: steps.map((s) => ({ step: s.step, tool: s.tool, args: vault ? vault.tokenize(s.args) : s.args })),
      };
    }

    this.audit.emit({
      request_id: requestId,
      event: "codemode_execute",
      actor: actorOf(identity),
      client_id: identity.clientId,
      roles: [...identity.roles],
      tool: EXECUTE,
      code_hmac: this.audit.argsHmac(scriptName !== undefined ? { script: scriptName } : { code }),
      ...(scriptName !== undefined ? { script: scriptName } : {}),
      calls: run.calls,
      planned: plan ? steps.length : 0,
      outcome: run.ok ? "ok" : "error",
      duration_ms: run.durationMs,
    });

    const logs = vault ? run.logs.map((l) => vault.tokenizeText(l)) : run.logs;
    if (!run.ok) {
      const err = vault ? vault.tokenizeText(run.error ?? "error") : (run.error ?? "error");
      return text(JSON.stringify({ error: err, ...(logs.length ? { logs } : {}), calls: run.calls }, null, 2), true);
    }
    const out = {
      result: vault ? vault.tokenize(run.value) : run.value,
      ...(logs.length ? { logs } : {}),
      calls: run.calls,
      ...(plan ? { plan } : {}),
      duration_ms: run.durationMs,
    };
    return text(JSON.stringify(out, null, 2));
  }

  private async applyWrites(identity: Identity, a: Record<string, unknown>, requestId: string): Promise<ToolResult> {
    const planId = str(a, "plan_id");
    this.purgePlans();
    const plan = planId ? this.plans.get(planId) : undefined;
    // A plan belongs to the user and client that made it; anyone else gets the
    // same answer as for a plan that does not exist.
    if (!plan || plan.userKey !== identity.userKey || plan.clientId !== identity.clientId) {
      this.audit.emit({
        request_id: requestId,
        event: "codemode_apply",
        actor: actorOf(identity),
        client_id: identity.clientId,
        roles: [...identity.roles],
        tool: APPLY_WRITES,
        decision: "deny",
        reason: "unknown_or_expired_plan",
      });
      return text("No such plan (unknown, already applied, expired, or made by someone else). Run execute again.", true);
    }
    this.plans.delete(planId!); // single use, even if a step fails
    const vault = this.vault(identity);
    const started = Date.now();
    const results: Array<{ step: number; tool: string; ok: boolean; result?: unknown; error?: string }> = [];
    let failed = false;
    for (const s of plan.steps) {
      try {
        const r = await this.host.call(identity, s.tool, s.args, requestId, "codemode_apply");
        const value = resultValue(r);
        results.push({ step: s.step, tool: s.tool, ok: true, result: vault ? vault.tokenize(value) : value });
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        results.push({ step: s.step, tool: s.tool, ok: false, error: vault ? vault.tokenizeText(msg) : msg });
        failed = true;
        break;
      }
    }
    this.audit.emit({
      request_id: requestId,
      event: "codemode_apply",
      actor: actorOf(identity),
      client_id: identity.clientId,
      roles: [...identity.roles],
      tool: APPLY_WRITES,
      decision: "allow",
      calls: results.length,
      planned: plan.steps.length,
      outcome: failed ? "error" : "ok",
      duration_ms: Date.now() - started,
    });
    const skipped = plan.steps.length - results.length;
    return text(JSON.stringify({ steps: results, ...(skipped ? { skipped } : {}) }, null, 2), failed);
  }

  private scriptAudit(identity: Identity, requestId: string, tool: string, script: string | undefined, decision: "allow" | "deny", extra: { reason?: string; outcome?: "ok" | "error" }): void {
    this.audit.emit({
      request_id: requestId,
      event: "codemode_script",
      actor: actorOf(identity),
      client_id: identity.clientId,
      roles: [...identity.roles],
      tool,
      ...(script ? { script } : {}),
      decision,
      ...extra,
    });
  }

  private saveScript(identity: Identity, a: Record<string, unknown>, requestId: string): ToolResult {
    const name = str(a, "name");
    const description = str(a, "description");
    const code = str(a, "code");
    if (!name || !description || !code) return text("name, description and code are required", true);
    if (a.params !== undefined && (a.params === null || typeof a.params !== "object" || Array.isArray(a.params))) {
      return text("params must be a JSON Schema object", true);
    }
    // A saved script must not carry a user's real data, so placeholders stay as written.
    try {
      const draft = this.scripts.saveDraft({
        name,
        description,
        code,
        params: a.params as Record<string, unknown> | undefined,
        savedBy: identity.email ?? identity.sub,
      });
      this.scriptAudit(identity, requestId, SAVE_SCRIPT, name, "allow", { outcome: "ok" });
      return text(
        JSON.stringify({ saved: draft.name, status: draft.status, sha256: draft.sha256, next: "An approver runs approve_script with this name and sha256." }, null, 2),
      );
    } catch (err) {
      const msg = err instanceof ScriptError ? err.message : String(err);
      this.scriptAudit(identity, requestId, SAVE_SCRIPT, name, "allow", { outcome: "error" });
      return text(msg, true);
    }
  }

  private approveScript(identity: Identity, a: Record<string, unknown>, requestId: string): ToolResult {
    const name = str(a, "name");
    const sha = str(a, "sha256");
    const decision = this.host.decide(identity, "gateway", APPROVE_TOOL);
    if (!decision.allow) {
      this.scriptAudit(identity, requestId, APPROVE_SCRIPT, name, "deny", { reason: decision.reason });
      return text(`Access denied: ${APPROVE_SCRIPT} (${decision.reason})`, true);
    }
    if (!name || !sha) return text("name and sha256 are required", true);
    try {
      const s = this.scripts.approve(name, identity.email ?? identity.sub, sha);
      this.scriptAudit(identity, requestId, APPROVE_SCRIPT, name, "allow", { reason: decision.reason, outcome: "ok" });
      return text(
        JSON.stringify(
          {
            approved: s.name,
            sha256: s.sha256,
            ship: `To ship it with a department skill, copy the approved file to plugins/armada/skills/<skill>/codemode/${s.name}.js`,
          },
          null,
          2,
        ),
      );
    } catch (err) {
      const msg = err instanceof ScriptError ? err.message : String(err);
      this.scriptAudit(identity, requestId, APPROVE_SCRIPT, name, "allow", { reason: decision.reason, outcome: "error" });
      return text(msg, true);
    }
  }
}
