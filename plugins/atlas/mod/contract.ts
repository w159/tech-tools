// Shared contract for the Atlas Claude Code mod. EVERY mod file imports types from here.
// Do not change signatures without telling the lead. Reference API types:
// plugins/atlas/.claude-plugin/types/claude-code/index.d.ts (generated, gitignored).
// Plan: docs/plans/2026-10-09_atlas-mod.md

// ---- BEGIN shared snapshot types (verbatim copy in types/index.d.ts; hooks/test_atlas_contract.py keeps them identical) ----
export type PhaseId = 'research' | 'theory' | 'test' | 'validate' | 'implement' | 'verify' | 'done' | 'blocked';

export interface Phase { id: PhaseId; glyph: string }

export interface Contract {
  phases: Phase[];
  todoPhases: PhaseId[];
  headerFirstLinePattern: string;
  headerTemplate?: string; // human form of the status header (operating-contract headerTemplate)
  itemPhasePrefix: string; // e.g. "[<phase>] "
}

export interface TodoItem {
  id: string;
  content: string;
  status: 'pending' | 'in_progress' | 'completed' | 'blocked' | string;
  owner?: string;
  session_id?: string;
  phase?: PhaseId;
  archived?: boolean;
  evidence?: string;
  claimed_at?: number | null;   // epoch seconds
  estimate_s?: number | null;   // the item's own estimate in seconds, when the board records one (the Board draws `of mm:ss` and the gauge only from it)
  origin?: 'session' | 'carried' | 'manual' | 'advisor' | string;
  channel?: string;
  role?: string;
  carries?: number;
  carried_at?: number;          // epoch seconds
  completed_at?: number | null; // epoch seconds
  updated_at?: number;          // epoch seconds
}

export interface ChannelNote {
  ts: string; // ISO string (mod/data/channels.ts converts the channel file's epoch seconds with isoTs)
  seq: number;
  owner: string;
  to?: string;
  item?: string;
  text: string;
  channel: string;
  kind?: string; // omitted = plain note; 'exit' | 'claim' | 'release' | 'conflict' | 'report' | 'handoff' | 'blocked' | ...
  paths?: string[];
  delivery?: 'delivered' | 'refused';
}

export interface ChannelMember {
  name: string;
  role?: string;
  pane_id?: string;
  agent_id?: string;     // host agent id of an in-process subagent (PostToolUse:Agent stamps it)
  pid?: number;
  ended_at?: string | null;
  exit_code?: number | null;
}

export type AgentState =
  | 'spawning' | 'running' | 'idle' | 'input' | 'stuck' | 'parked' | 'finished' | 'failed' | 'dead';

export interface Persona {
  name: string;          // 'implementer' (no atlas: prefix)
  model: string;         // frontmatter pin: haiku|sonnet|opus|inherit
  effort: string;        // low|medium|high|...
  color: string;         // frontmatter colour name, e.g. 'green'
  description: string;
}

export interface SquadAgent {
  name: string;          // dispatch name, e.g. 'impl-auth'
  persona: string;       // persona name or 'armada-<dept>' or 'unknown'
  state: AgentState;
  source: 'task' | 'colony';
  id?: string;           // host agent id (task rows): joins the channel member stamped with the same agent_id
  transport?: string;    // atlas_mux.py transport (tmux|claude-bg) for mux-launched workers
  task?: string;         // todo item content
  item?: string;         // todo item id
  lastNoteTs?: string;
  paneId?: string;
  tokens?: number;
  model?: string;
  effort?: string;
}

export interface PhaseCount { done: number; total: number }

/** Everything the UI needs, rebuilt by the hooks module on file change and passed as Client props. */
export interface AtlasSnapshot {
  /** Monotonic build number stamped by register.ts rebuild(); a consumer ignores a snapshot with a lower one than it last applied. */
  seq?: number;
  root: string | null;
  sessionId: string;
  channel: string | null;
  contract: Contract;
  personas: Persona[];
  todos: TodoItem[];                       // session slice, non-archived
  counts: { done: number; total: number; byPhase: Record<string, PhaseCount> };
  phase: PhaseId;                          // current phase (header > in_progress item > research)
  phaseSource: 'ledger' | 'header' | 'todo' | 'default';
  notes: ChannelNote[];                    // sorted by seq,ts; last 500
  members: ChannelMember[];
  squad: SquadAgent[];
  contextPct: number;
  now: number;                             // epoch ms at build
}
// ---- END shared snapshot types ----

// ---- injectable IO (data readers are pure over this; register.ts adapts $.fs) ----
export interface FsLike {
  read(path: string): Promise<string | undefined>;
  stat(path: string): Promise<{ size: number; mtimeMs: number } | undefined>;
  exists(path: string): Promise<boolean>;
  list(path: string): Promise<string[]>;
}

// ---- brand tokens (mirror scripts/dashboard_ui/css/tokens.css) ----
export const BRAND = {
  accent: '#2fbd9f', focus: '#7fe0cb', bg: '#0c1215', surface: '#121a1e', text: '#e6edf0', dim: '#9fb0b8',
  ok: '#52c872', working: '#62b8e6', input: '#f2aa40', fail: '#ff7570', idle: '#93a4ac', subagent: '#b5a3fa',
} as const;
