// Routing enforcement for the Atlas mod: record agentId→persona so turn.step
// can pin the persona's effort (persona model pins live in the agent
// definitions' own frontmatter, honored natively — never rewritten here)
// and feed turn completions into the orchestration state.
//
// Event shapes mirror plugins/atlas/.claude-plugin/types/claude-code/index.d.ts
// (AgentSpawnInput, TurnStepInput, TurnCompleteInput, PromptSubmitInput).
import { atom, read, update } from 'claude-code';
import type { EngineInterface, On } from 'claude-code';
import { descriptionName, EMPTY_ORCH, LEAD, onComplete, onSpawn, onStep } from '../data/orchestration';
import type { AtlasSnapshot, Persona, SquadAgent } from '../contract';

const ATLAS_PREFIX = 'atlas:';
const EFFORTS = ['low', 'medium', 'high'] as const;
type RoutableEffort = (typeof EFFORTS)[number];

const isRoutableEffort = (effort: string): effort is RoutableEffort =>
  (EFFORTS as readonly string[]).includes(effort);

// Session state this file reads/writes ($.state, contract in types/index.d.ts).
// The `$.state` key scan needs each atom declared in the file that reads it, so
// these re-declare refs register.ts owns.
const snapshotState = atom({ plugin: 'atlas', key: 'snapshot' } as const, null);
const taskAgentsState = atom({ plugin: 'atlas', key: 'taskAgents' } as const, []);
const orchState = atom({ plugin: 'atlas', key: 'orch' } as const, EMPTY_ORCH);

/** Drop a provisional row (a denied Agent call): its task agent and its spawn-time stamp. Never touches a real agent id. Top-level: the host loader follows `$` only into top-level functions. */
async function dropProvisional($: EngineInterface, name: string): Promise<void> {
  await update($, taskAgentsState, (agents) => agents.filter((a) => a.name !== name));
  await update($, orchState, (o) => (o.meta[name] === undefined ? o : { ...o, meta: Object.fromEntries(Object.entries(o.meta).filter(([k]) => k !== name)) }));
}

/** A tool.call result that is a refusal: `{ deny }`, or an error result whose text starts with the `PreToolUse:<Tool> hook error:` prefix the host adds to any hook's refusal. */
function isHookRefusal(result: unknown): boolean {
  const r = (result ?? {}) as { deny?: unknown; isError?: unknown; text?: unknown };
  return typeof r.deny === 'string' || (r.isError === true && typeof r.text === 'string' && /^PreToolUse:\S+ hook error:/.test(r.text));
}

export interface RoutingDeps {
  /** Personas of the snapshot read from $.state (null before the first build). */
  getPersonas: (snapshot: AtlasSnapshot | null) => Persona[];
  logDrift: (msg: string) => void;
}

/** The spawn's model for the HUD: an alias (`sonnet`) resolves to the parent's full id only when that id is of the same family; otherwise the alias stays (never an invented version). */
export function fullModel(model: string | undefined, parentModel: string | undefined): string | undefined {
  if (!model || !parentModel || model.includes('-') || model.includes('/')) return model;
  return parentModel.toLowerCase().includes(model.toLowerCase()) ? parentModel : model;
}

/** Track a spawned agent as a live task agent (capped at 64). */
function withAgent(agents: SquadAgent[], agentId: string, persona: string, task?: string, model?: string): SquadAgent[] {
  const extra = { ...(task ? { task } : {}), ...(model ? { model } : {}) };
  return agents.some((a) => a.name === agentId)
    ? agents.map((a) => (a.name === agentId ? { ...a, persona, ...extra } : a))
    : [...agents, { name: agentId, persona, state: 'running' as const, source: 'task' as const, ...extra }].slice(-64);
}

/** The worker name an atlas dispatch puts on its prompt's first line (`name: probe-slow`): the Agent tool has no `name` parameter for a plain subagent. */
export const promptName = (prompt: string): string | undefined => /^\s*name:\s*([\w.-]+)/i.exec(prompt)?.[1];

const CALL_TTL_MS = 5000;
interface AgentCall { id: string; name: string; description: string; type: string; at: number }

/** The Agent call `name` that matches this spawn: by tool_use_id (the engine's shared id), else the newest call with the same description + subagent type inside CALL_TTL_MS. */
const matchCall = (calls: readonly AgentCall[], spawn: { tool_use_id?: string; description: string; subagentType: string }, now: number): string | undefined =>
  (calls.find((c) => spawn.tool_use_id && c.id === spawn.tool_use_id)
    ?? [...calls].reverse().find((c) => now - c.at <= CALL_TTL_MS && c.description === spawn.description && c.type === spawn.subagentType))?.name;

/**
 * Wires persona routing: `agent.spawn` records agentId→persona for matched
 * atlas roles (models pass through untouched — the agent definition's own
 * frontmatter pin decides); `turn.step` pins the recorded persona's effort
 * onto that agent's model requests. Unknown roles, armada dispatches and
 * forks pass through untouched. Every hook fails open: on any error the
 * event moves on unchanged.
 */
export function registerRouting(on: On, deps: RoutingDeps): void {
  // agentId -> persona name, recorded on spawn, read on turn.step.
  const byAgent = new Map<string, string>();
  // Agent/Task tool calls carrying a `name`, awaiting their agent.spawn (the Agent tool's own name, which agent.spawn may lack).
  let calls: AgentCall[] = [];

  // tool_use_id -> the display name of the provisional row the Agent call drew before its agent.spawn (the mod learns the agentId only after the host returns it).
  const provisional = new Map<string, string>();

  on('tool.call', { tool: /^(Agent|Task)$/ }, async ($, e, next) => {
    const str = (v: unknown): string => (typeof v === 'string' ? v : '');
    const a = e as unknown as Record<string, unknown>; // SAFETY: a RegExp matcher cannot narrow e; Agent/Task args are an open string-keyed bag, every read goes through str()
    const toolUseId = str(a.tool_use_id);
    try {
      const name = str(a.name);
      const at = await $.clock.now();
      if (name) calls = [...calls.filter((c) => at - c.at <= CALL_TTL_MS), { id: toolUseId, name, description: str(a.description), type: str(a.subagent_type), at }].slice(-16);
      // The row exists from the first sight of the tool_use: running, named as agent.spawn will name it, replaced (not joined) at the spawn.
      if (toolUseId) {
        const type = str(a.subagent_type);
        const role = type.replace(ATLAS_PREFIX, '').toLowerCase();
        const label = name || promptName(str(a.prompt)) || descriptionName(str(a.description)) || role || 'agent';
        provisional.set(toolUseId, label);
        await update($, taskAgentsState, (agents) => withAgent(agents, label, role || 'unknown', str(a.description) || undefined));
        await update($, orchState, (o) => ({ ...o, meta: { ...o.meta, [label]: { name: label, type, at } } }));
      }
    } catch {
      // name capture and the provisional row never block a dispatch
    }
    const dropHeld = async (): Promise<void> => {
      try {
        const held = provisional.get(toolUseId);
        provisional.delete(toolUseId);
        if (held !== undefined) await dropProvisional($, held);
      } catch {
        // cleanup never masks the denial
      }
    };
    try {
      const result = await next(e);
      // A PreToolUse hook refusal comes back as a result, not a throw: no agent will spawn, so the provisional row would sit running and later read `done`. One rule on the host's prefix, whatever the hook's wording.
      if (isHookRefusal(result)) await dropHeld();
      return result;
    } catch (err) {
      await dropHeld();
      throw err;
    }
  });

  on('agent.spawn', async ($, e, next) => {
    let persona: Persona | undefined;
    try {
      if (e.subagentType.startsWith(ATLAS_PREFIX)) {
        persona = deps.getPersonas(await read($, snapshotState)).find((p) => p.name === e.subagentType.slice(ATLAS_PREFIX.length));
      }
    } catch {
      persona = undefined;
    }
    if (persona && !e.fork && e.model !== undefined && e.model !== 'inherit') {
      // An explicit non-inherit model on a known role should have been denied
      // by the dispatch tripwire; never deny here, just note the drift.
      try {
        deps.logDrift(`agent.spawn: atlas:${e.subagentType.slice(ATLAS_PREFIX.length)} asked for model ${e.model}, pinned ${persona.model}`);
      } catch {
        // logging never blocks a spawn
      }
    }
    // Models pass through untouched: the agent definition's frontmatter pin
    // is honored natively, so the event is never rewritten.
    const result = await next(e);
    if (!e.fork && typeof result.agentId === 'string') {
      // Record every spawned subagent (generic `task` included) so the band's
      // conveyor shows it; non-atlas types carry persona 'unknown', which
      // mergeSquad resolves through personaOf.
      if (persona) byAgent.set(result.agentId, persona.name);
      try {
        const agentId = result.agentId;
        const label = e.subagentType.replace(ATLAS_PREFIX, '').toLowerCase();
        // explicit model, else the role's frontmatter pin, else the parent's (what `inherit` resolves to)
        const pinned = persona && persona.model !== 'inherit' ? persona.model : undefined;
        const model = (e.model && e.model !== 'inherit' ? e.model : undefined) ?? pinned ?? (e.parentModel || undefined);
        const heldBy = provisional.get(e.tool_use_id); // the row the tool_use drew; this spawn replaces it
        const drawn = new Set(provisional.values());
        provisional.delete(e.tool_use_id);
        const replaced = heldBy !== undefined && heldBy !== agentId ? heldBy : undefined;
        await update($, taskAgentsState, (agents) => withAgent(replaced === undefined ? agents : agents.filter((a) => a.name !== replaced), agentId, persona?.name ?? (label || 'unknown'), e.description, fullModel(model, e.parentModel || undefined)));
        const now = await $.clock.now();
        const name = e.name || matchCall(calls, e, now) || promptName(e.prompt);
        // A tool_use whose id did not reach the spawn: its row is the one that carries the spawn's name.
        const orphan = replaced === undefined && name !== undefined && name !== agentId && drawn.has(name) ? name : undefined;
        if (orphan !== undefined) {
          for (const [id, held] of provisional) if (held === orphan) provisional.delete(id);
          await update($, taskAgentsState, (agents) => agents.filter((a) => a.name !== orphan));
        }
        const gone = replaced ?? orphan;
        const scope = /^\s*SCOPE:\s*(\S+)/m.exec(e.prompt ?? '')?.[1];
        await update($, orchState, (o) => {
          const spawned = onSpawn(o, agentId, e.description || e.prompt, now, { ...(name ? { name } : {}), ...(scope ? { scope } : {}), ...(model ? { model } : {}), type: e.subagentType });
          return gone === undefined || spawned.meta[gone] === undefined ? spawned : { ...spawned, meta: Object.fromEntries(Object.entries(spawned.meta).filter(([k]) => k !== gone)) };
        });
      } catch {
        // recording never blocks a spawn
      }
    }
    else {
      // A fork, or a spawn that answered no agentId, has no host row to replace the provisional one: left alone it reads as a finished worker forever.
      try {
        const held = provisional.get(e.tool_use_id);
        provisional.delete(e.tool_use_id);
        if (held !== undefined) await dropProvisional($, held);
      } catch {
        // cleanup never blocks a spawn
      }
    }
    return result;
  });

  on('turn.step', async function* ($, e, next) {
    let effort: RoutableEffort | undefined;
    try {
      const now = await $.clock.now();
      await update($, orchState, (o) => onStep(o, e.agentId ?? LEAD, now));
    } catch {
      // the activity feed never blocks a step
    }
    try {
      if (e.agentId !== undefined) {
        const name = byAgent.get(e.agentId);
        const persona = name === undefined ? undefined : deps.getPersonas(await read($, snapshotState)).find((p) => p.name === name);
        if (persona && isRoutableEffort(persona.effort)) effort = persona.effort;
      }
    } catch {
      effort = undefined;
    }
    yield* effort !== undefined ? next({ ...e, effort }) : next(e);
  });
}

/** Feeds each completed turn (main loop or subagent) into the orchestration state. Never throws; the answer always moves on. */
export function registerCompletion(on: On): void {
  on('turn.complete', async ($, e, next) => {
    try {
      const now = await $.clock.now();
      const tokens = (e.usage?.input_tokens ?? 0) + (e.usage?.output_tokens ?? 0);
      await update($, orchState, (o) => onComplete(o, e.agentId ?? LEAD, { reason: e.reason, answer: e.answer, tokens }, now));
    } catch {
      // the activity feed never blocks an answer
    }
    return next(e);
  });
}
