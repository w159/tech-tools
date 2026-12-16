import { createRequire } from "node:module";
import variant from "@jitl/quickjs-singlefile-mjs-release-sync";
import {
  newQuickJSWASMModuleFromVariant,
  newVariant,
  shouldInterruptAfterDeadline,
  type QuickJSContext,
  type QuickJSDeferredPromise,
  type QuickJSHandle,
  type QuickJSWASMModule,
} from "quickjs-emscripten-core";

// ---------------------------------------------------------------------------
// Sandbox for model-written code.
//
// The code runs in QuickJS compiled to WebAssembly: a separate interpreter
// with its own heap, no file system, no network, no timers, no require and no
// process. The only way out is __gw_call(tool, argsJson), which the host
// routes back into the gateway (policy check + audit per call). Each run gets
// a fresh runtime, so nothing leaks between runs or users.
// ---------------------------------------------------------------------------

export interface SandboxLimits {
  timeoutMs: number;
  memoryBytes: number;
  maxCalls: number;
  // Size cap on the JSON returned to the model: forces filtering in code.
  maxResultBytes: number;
  maxLogBytes: number;
}

export const DEFAULT_LIMITS: SandboxLimits = {
  timeoutMs: 60_000,
  memoryBytes: 64 * 1024 * 1024,
  maxCalls: 200,
  maxResultBytes: 50_000,
  maxLogBytes: 10_000,
};

export type Bridge = (tool: string, args: Record<string, unknown>) => Promise<unknown>;

export interface SandboxResult {
  ok: boolean;
  // Parsed JSON of what the code returned (undefined becomes null).
  value?: unknown;
  error?: string;
  logs: string[];
  calls: number;
  durationMs: number;
}

const WASM_PAGE = 64 * 1024;
// Emscripten's own stack and static data live in the first 16 MB.
const BASE_PAGES = 256;

// A fresh WebAssembly instance per run, with its own linear memory capped at
// memoryBytes plus the base. QuickJS's malloc limit alone is not enough in
// this build (it cannot see allocation sizes, so large strings and arrays slip
// past it and grow the shared memory to 2 GB, which WebAssembly never gives
// back). With a capped memory per run, a runaway allocation fails inside the
// sandbox as "out of memory" and the whole heap is garbage collected after.
// lib ES2022 carries no WebAssembly types; Node has the global at runtime.
declare const WebAssembly: { Memory: new (desc: { initial: number; maximum: number }) => object };

function quickjs(memoryBytes: number): Promise<QuickJSWASMModule> {
  const maximum = BASE_PAGES + Math.ceil(memoryBytes / WASM_PAGE);
  return newQuickJSWASMModuleFromVariant(
    newVariant(variant, { wasmMemory: new WebAssembly.Memory({ initial: BASE_PAGES, maximum }) }),
  );
}

// Type annotations are accepted: Node's built-in type stripper removes them
// (no TypeScript compiler in the image). Plain JavaScript passes through.
type Stripper = (code: string, opts: { mode: "strip" }) => string;
let stripper: Stripper | null | undefined;

export function stripTypes(code: string): string {
  if (stripper === undefined) {
    try {
      const req = createRequire(import.meta.url);
      const mod = req("node:module") as { stripTypeScriptTypes?: Stripper };
      stripper = typeof mod.stripTypeScriptTypes === "function" ? mod.stripTypeScriptTypes : null;
    } catch {
      stripper = null;
    }
  }
  if (!stripper) return code;
  const emit = process.emitWarning;
  // stripTypeScriptTypes warns once per process that it is experimental; that
  // warning would land in the gateway's stderr on every cold start.
  process.emitWarning = (() => undefined) as typeof process.emitWarning;
  try {
    return stripper(code, { mode: "strip" });
  } catch {
    // Not valid TypeScript either: let QuickJS report the syntax error.
    return code;
  } finally {
    process.emitWarning = emit;
  }
}

function errorText(ctx: QuickJSContext, handle: QuickJSHandle): string {
  const text = rawErrorText(ctx, handle);
  // The deadline interrupt surfaces as a bare "interrupted"; say what it means.
  return text === "InternalError: interrupted" ? "timed out (the execute time limit was reached)" : text;
}

function rawErrorText(ctx: QuickJSContext, handle: QuickJSHandle): string {
  const dumped = ctx.dump(handle) as unknown;
  if (dumped && typeof dumped === "object") {
    const e = dumped as { name?: string; message?: string };
    if (e.message !== undefined) return `${e.name ?? "Error"}: ${e.message}`;
  }
  const text = String(dumped ?? "");
  // When the heap is exhausted QuickJS cannot even build the error object.
  return text === "" ? "InternalError: out of memory" : text;
}

export async function runSandboxed(opts: {
  code: string;
  prelude: string;
  bridge: Bridge;
  limits?: Partial<SandboxLimits>;
  globals?: Record<string, unknown>;
}): Promise<SandboxResult> {
  const limits = { ...DEFAULT_LIMITS, ...opts.limits };
  const started = Date.now();
  const logs: string[] = [];
  let logBytes = 0;
  let calls = 0;
  let disposed = false;
  const pending = new Set<QuickJSDeferredPromise>();

  const QuickJS = await quickjs(limits.memoryBytes);
  const runtime = QuickJS.newRuntime();
  runtime.setMemoryLimit(limits.memoryBytes);
  runtime.setMaxStackSize(1024 * 1024);
  runtime.setInterruptHandler(shouldInterruptAfterDeadline(started + limits.timeoutMs));
  const ctx = runtime.newContext();

  const finish = (r: Omit<SandboxResult, "logs" | "calls" | "durationMs">): SandboxResult => ({
    ...r,
    logs,
    calls,
    durationMs: Date.now() - started,
  });

  let timer: NodeJS.Timeout | undefined;
  try {
    // console.* -> bounded log capture (returned to the model with the result).
    const consoleObj = ctx.newObject();
    for (const level of ["log", "info", "warn", "error", "debug"]) {
      const fn = ctx.newFunction(level, (...args) => {
        const line = args
          .map((a) => {
            const v = ctx.dump(a) as unknown;
            return typeof v === "string" ? v : JSON.stringify(v);
          })
          .join(" ");
        if (logBytes < limits.maxLogBytes) {
          const room = limits.maxLogBytes - logBytes;
          const kept = line.length > room ? `${line.slice(0, room)}...[log truncated]` : line;
          logs.push(level === "log" ? kept : `[${level}] ${kept}`);
          logBytes += kept.length;
        }
      });
      ctx.setProp(consoleObj, level, fn);
      fn.dispose();
    }
    ctx.setProp(ctx.global, "console", consoleObj);
    consoleObj.dispose();

    // The one door out of the sandbox.
    const call = ctx.newFunction("__gw_call", (toolHandle, argsHandle) => {
      const deferred = ctx.newPromise();
      pending.add(deferred);
      const settle = (ok: boolean, text: string): void => {
        if (disposed || !deferred.alive) return;
        const h = ok ? ctx.newString(text) : ctx.newError(text);
        if (ok) deferred.resolve(h);
        else deferred.reject(h);
        h.dispose();
        pending.delete(deferred);
        deferred.dispose();
        runtime.executePendingJobs();
      };
      calls += 1;
      if (calls > limits.maxCalls) {
        queueMicrotask(() => settle(false, `call limit reached (${limits.maxCalls} calls per execute)`));
        return deferred.handle;
      }
      let tool: string;
      let args: Record<string, unknown>;
      try {
        tool = ctx.getString(toolHandle);
        const parsed = JSON.parse(ctx.getString(argsHandle)) as unknown;
        args = parsed && typeof parsed === "object" && !Array.isArray(parsed) ? (parsed as Record<string, unknown>) : {};
      } catch {
        queueMicrotask(() => settle(false, "arguments must be a JSON object"));
        return deferred.handle;
      }
      opts.bridge(tool, args).then(
        (value) => settle(true, JSON.stringify(value === undefined ? null : value)),
        (err: unknown) => settle(false, err instanceof Error ? err.message : String(err)),
      );
      return deferred.handle;
    });
    ctx.setProp(ctx.global, "__gw_call", call);
    call.dispose();

    for (const [name, value] of Object.entries(opts.globals ?? {})) {
      const r = ctx.evalCode(`globalThis[${JSON.stringify(name)}] = Object.freeze(JSON.parse(${JSON.stringify(JSON.stringify(value ?? null))}));`);
      if (r.error) {
        const msg = errorText(ctx, r.error);
        r.error.dispose();
        return finish({ ok: false, error: `sandbox setup failed: ${msg}` });
      }
      r.value.dispose();
    }

    const pre = ctx.evalCode(opts.prelude, "sdk.js");
    if (pre.error) {
      const msg = errorText(ctx, pre.error);
      pre.error.dispose();
      return finish({ ok: false, error: `sandbox setup failed: ${msg}` });
    }
    pre.value.dispose();

    const wrapped = stripTypes(
      `(async () => {\nconst __r = await (async () => {\n${opts.code}\n})();\nreturn JSON.stringify(__r === undefined ? null : __r);\n})()`,
    );
    const evaluated = ctx.evalCode(wrapped, "agent.js");
    if (evaluated.error) {
      const msg = errorText(ctx, evaluated.error);
      evaluated.error.dispose();
      return finish({ ok: false, error: msg });
    }
    const promiseHandle = evaluated.value;
    runtime.executePendingJobs();

    const timeout = new Promise<"timeout">((resolve) => {
      timer = setTimeout(() => resolve("timeout"), Math.max(0, started + limits.timeoutMs - Date.now()));
    });
    // resolvePromise attaches a .then inside QuickJS; that job only runs when
    // the host pumps the job queue, so pump once now (code that never awaits a
    // bridge call would otherwise never settle). settle() pumps after each call.
    const resolved = ctx.resolvePromise(promiseHandle);
    runtime.executePendingJobs();
    const outcome = await Promise.race([resolved, timeout]);
    if (outcome === "timeout") {
      promiseHandle.dispose();
      return finish({ ok: false, error: `timed out after ${limits.timeoutMs} ms` });
    }
    promiseHandle.dispose();
    if (outcome.error) {
      const msg = errorText(ctx, outcome.error);
      outcome.error.dispose();
      return finish({ ok: false, error: msg });
    }
    const text = ctx.getString(outcome.value);
    outcome.value.dispose();
    if (text.length > limits.maxResultBytes) {
      return finish({
        ok: false,
        error: `result is ${text.length} bytes, over the ${limits.maxResultBytes}-byte limit: filter, aggregate or slice in code and return only what is needed`,
      });
    }
    return finish({ ok: true, value: JSON.parse(text) as unknown });
  } catch (err) {
    return finish({ ok: false, error: err instanceof Error ? err.message : String(err) });
  } finally {
    if (timer) clearTimeout(timer);
    disposed = true;
    // The instance is thrown away after this, so a dispose that fails (for
    // example after an out-of-memory) only loses memory the GC reclaims anyway.
    try {
      for (const d of pending) if (d.alive) d.dispose();
      pending.clear();
      ctx.dispose();
      runtime.dispose();
    } catch {
      // ignored on purpose, see above
    }
  }
}
