import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";

// ---------------------------------------------------------------------------
// Saved scripts.
//
// A piece of execute code that answered a question well can be saved and run
// again by name with new params, instead of the model rewriting it each time.
// Anyone with Code Mode can save a draft; an approver (a role with write on
// the "gateway" connector) approves it; only approved scripts run by name.
// Approved scripts are plain .js files with a short header, so a vetted one
// can be copied into a department skill (plugins/armada/skills/<skill>/
// codemode/<name>.js) and shipped with the plugin. Shipped scripts load
// read-only from those folders.
//
// File format:
//   // codemode: stale-devices
//   // description: Devices not seen for N days, grouped by organization.
//   // params: {"type":"object","properties":{"days":{"type":"number"}}}
//   <code that uses the frozen global `params`>
// ---------------------------------------------------------------------------

export type ScriptSource = "store" | "shipped";
export type ScriptStatus = "draft" | "approved";

export interface Script {
  name: string;
  description: string;
  params?: Record<string, unknown>;
  code: string;
  status: ScriptStatus;
  source: ScriptSource;
  sha256: string;
  savedBy?: string;
  approvedBy?: string;
}

export const SCRIPT_NAME_RE = /^[a-z0-9][a-z0-9-]{1,62}$/;
const MAX_SCRIPT_BYTES = 64 * 1024;

export class ScriptError extends Error {}

function sha256(text: string): string {
  return createHash("sha256").update(text).digest("hex");
}

export function renderScriptFile(s: Pick<Script, "name" | "description" | "params" | "code">): string {
  const lines = [`// codemode: ${s.name}`, `// description: ${s.description.replace(/\s+/g, " ").trim()}`];
  if (s.params) lines.push(`// params: ${JSON.stringify(s.params)}`);
  return `${lines.join("\n")}\n${s.code.replace(/\s+$/, "")}\n`;
}

export function parseScriptFile(text: string, source: ScriptSource, status: ScriptStatus): Script {
  const header: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const m = /^\/\/\s*(codemode|description|params|saved-by|approved-by):\s?(.*)$/.exec(line);
    if (!m) break;
    header[m[1]!] = m[2]!.trim();
  }
  const name = header.codemode;
  if (!name || !SCRIPT_NAME_RE.test(name)) throw new ScriptError("script file needs a `// codemode: <name>` first line");
  let params: Record<string, unknown> | undefined;
  if (header.params) {
    try {
      params = JSON.parse(header.params) as Record<string, unknown>;
    } catch {
      throw new ScriptError(`script ${name}: params header is not JSON`);
    }
  }
  return {
    name,
    description: header.description ?? "",
    ...(params ? { params } : {}),
    code: text,
    status,
    source,
    sha256: sha256(text),
    ...(header["saved-by"] ? { savedBy: header["saved-by"] } : {}),
    ...(header["approved-by"] ? { approvedBy: header["approved-by"] } : {}),
  };
}

function readDir(dir: string, source: ScriptSource, status: ScriptStatus): Script[] {
  if (!existsSync(dir)) return [];
  const out: Script[] = [];
  for (const file of readdirSync(dir).sort()) {
    if (!file.endsWith(".js")) continue;
    try {
      out.push(parseScriptFile(readFileSync(join(dir, file), "utf8"), source, status));
    } catch (err) {
      console.error(`[codemode] skipping script ${join(dir, file)}: ${err instanceof Error ? err.message : err}`);
    }
  }
  return out;
}

export interface ScriptStoreOptions {
  // Writable store (drafts/ and approved/). Absent: saving is turned off.
  dir?: string;
  // Read-only folders of shipped, already-approved scripts.
  shippedDirs?: string[];
}

export class ScriptStore {
  private readonly dir?: string;
  private readonly shippedDirs: string[];

  constructor(opts: ScriptStoreOptions) {
    this.dir = opts.dir;
    this.shippedDirs = opts.shippedDirs ?? [];
  }

  get writable(): boolean {
    return this.dir !== undefined;
  }

  // Approved scripts that can run by name: store first, then shipped.
  runnable(): Script[] {
    const seen = new Set<string>();
    const out: Script[] = [];
    const add = (s: Script): void => {
      if (seen.has(s.name)) return;
      seen.add(s.name);
      out.push(s);
    };
    if (this.dir) readDir(join(this.dir, "approved"), "store", "approved").forEach(add);
    for (const d of this.shippedDirs) readDir(d, "shipped", "approved").forEach(add);
    return out;
  }

  drafts(): Script[] {
    return this.dir ? readDir(join(this.dir, "drafts"), "store", "draft") : [];
  }

  get(name: string): Script | undefined {
    return this.runnable().find((s) => s.name === name);
  }

  saveDraft(input: { name: string; description: string; params?: Record<string, unknown>; code: string; savedBy: string }): Script {
    if (!this.dir) throw new ScriptError("saving scripts is turned off (no CODEMODE_SCRIPTS_DIR)");
    if (!SCRIPT_NAME_RE.test(input.name)) throw new ScriptError("name must be 2-63 lowercase letters, digits or dashes");
    if (!input.description.trim()) throw new ScriptError("description is required");
    if (Buffer.byteLength(input.code) > MAX_SCRIPT_BYTES) throw new ScriptError(`code is over ${MAX_SCRIPT_BYTES} bytes`);
    const text = renderScriptFile(input).replace(
      /^(\/\/ codemode: .*\n)/,
      `$1// saved-by: ${input.savedBy.replace(/\s+/g, " ")}\n`,
    );
    const drafts = join(this.dir, "drafts");
    mkdirSync(drafts, { recursive: true, mode: 0o700 });
    writeFileSync(join(drafts, `${input.name}.js`), text, { mode: 0o600 });
    return parseScriptFile(text, "store", "draft");
  }

  // Moves a draft to approved/. The approver's identity is written into the
  // file header, so the approval travels with the script.
  approve(name: string, approvedBy: string, expectedSha256?: string): Script {
    if (!this.dir) throw new ScriptError("saving scripts is turned off (no CODEMODE_SCRIPTS_DIR)");
    if (!SCRIPT_NAME_RE.test(name)) throw new ScriptError("bad script name");
    const from = join(this.dir, "drafts", `${name}.js`);
    if (!existsSync(from)) throw new ScriptError(`no draft named ${name}`);
    const text = readFileSync(from, "utf8");
    // Approve exactly what was reviewed: a draft changed after review is refused.
    if (expectedSha256 && sha256(text) !== expectedSha256) {
      throw new ScriptError(`draft ${name} changed since it was reviewed (sha256 differs); review it again`);
    }
    const approved = join(this.dir, "approved");
    mkdirSync(approved, { recursive: true, mode: 0o700 });
    const stamped = text.replace(/^(\/\/ codemode: .*\n)/, `$1// approved-by: ${approvedBy.replace(/\s+/g, " ")}\n`);
    const to = join(approved, `${name}.js`);
    writeFileSync(`${to}.tmp`, stamped, { mode: 0o600 });
    renameSync(`${to}.tmp`, to);
    writeFileSync(from, "", { flag: "w" });
    // Remove the draft only after the approved copy exists.
    renameSync(from, `${from}.done`);
    return parseScriptFile(stamped, "store", "approved");
  }
}
