// SnapshotBuilder: composes the mod data-plane readers into one AtlasSnapshot.
// Pure over FsLike (see contract.ts); register.ts feeds it $.fs + hook state.
// Never throws: init and build fall back to a valid idle snapshot whenever the
// underlying data is missing, unreadable or corrupt. Plan §2.
import type {
  AtlasSnapshot, ChannelMember, ChannelNote, Contract, FsLike, Persona, PhaseId, SquadAgent,
} from '../contract';
import { boardRoot, leadChannelName } from './root';
import { readCrew } from './crew';
import { computeCounts, currentPhase, dispatchOpen, endedOf, groupTodos, readTodos, settleDispatch, type TodosCache, type TodosError } from './todos';
import { NoteReader, readRoster } from './channels';
import { loadContract, loadPersonas } from './personas';
import { deriveOrchestration, EMPTY_ORCH, type Orch, type WtRow } from './orchestration';
import type { LiveSnapshot } from '../orchestra-types';
import { mergeSquad } from './squad';
import { readLedger } from './ledger';

/** Contract stand-in when <pluginRoot>/contracts/operating-contract.json is missing/corrupt. */
const EMPTY_CONTRACT: Contract = {
  phases: [],
  headerFirstLinePattern: '',
  itemPhasePrefix: '[<phase>] ',
  todoPhases: [],
};

/**
 * Incremental AtlasSnapshot builder for one session. init() resolves the data
 * root and loads the plugin-level assets once; every build() re-reads what
 * changed (todos via an instance-held mtime cache, board notes via the
 * NoteReader byte cursors) and merges the live hook state on top.
 */
export class SnapshotBuilder {
  private root: string | null = null;
  private sessionId = '';
  private candidates: string[] = [];
  private personas: Persona[] = [];
  private contract: Contract = EMPTY_CONTRACT;
  private channel: string | null = null;
  private members: ChannelMember[] = [];
  private notes: NoteReader | null = null;
  private todoCache: TodosCache | undefined; // mtime cache kept on the instance across builds
  /** Set by build() when todos.json exists but could not be used (last good items stay); register.ts toasts it. */
  todoError: TodosError | undefined;
  private mergedAt: Record<string, number> = {}; // first time an agent was seen merged (stable comms ts)
  private finishedAt: Record<string, number> = {}; // first time a worker was seen finished (frozen elapsed)

  constructor(private readonly fs: FsLike, private readonly pluginRoot: string) {}

  /**
   * Resolve the Atlas root for `cwd` (ATLAS_PROJECT_ROOT override, else nearest
   * ancestor with `.atlas`), load personas + operating contract, and find the
   * lead channel from the session roster. Safe to call with no Atlas tree.
   */
  async init(
    cwd: string,
    env: { ATLAS_PROJECT_ROOT?: string },
    sessionId: string,
    folder: string,
    branch: string,
  ): Promise<void> {
    this.sessionId = sessionId;
    this.candidates = leadChannelName(sessionId, folder, branch);
    this.root = await boardRoot(this.fs, cwd, env).catch(() => null);
    try {
      this.personas = await loadPersonas(this.fs, this.pluginRoot);
    } catch {
      this.personas = [];
    }
    try {
      this.contract = await loadContract(this.fs, this.pluginRoot);
    } catch {
      this.contract = EMPTY_CONTRACT;
    }
    if (this.root !== null) {
      const fs: FsLike = this.fs;
      // NoteReader joins entries onto the board dir, so feed it bare names;
      // memFs/real list() may return full paths (basename of a name is the name).
      this.notes = new NoteReader(
        { ...fs, list: async (dir) => (await fs.list(dir)).map((p) => p.slice(p.lastIndexOf('/') + 1)) },
        this.root,
      );
      const roster = await readRoster(this.fs, this.root, this.candidates).catch(() => ({
        channel: null as string | null,
        members: [] as ChannelMember[],
      }));
      this.channel = roster.channel;
      this.members = roster.members;
    }
  }

  /** Rebuild every AtlasSnapshot field from disk state + live hook state. Never throws. */
  async build(live: {
    headerPhase: PhaseId | null;
    taskAgents: SquadAgent[];
    mux?: SquadAgent[];                // parseMuxStatus(atlas_mux.py status stdout)
    usage: { contextPct: number | null };
    now: number;
    orch?: Orch;                       // event-fed activity/comms/stages (register.ts reads the orch atom)
    names?: Record<string, string>;    // raw agent id -> squad display name
    listed?: { id: string; status: string }[]; // $.agent.list
    wt?: WtRow[];                      // parseWt(atlas_wt.py status stdout)
  }): Promise<LiveSnapshot> {
    const orchestrate = (notes: ChannelNote[], squad: SquadAgent[]) =>
      deriveOrchestration({
        orch: live.orch ?? EMPTY_ORCH, names: live.names ?? {}, listed: live.listed ?? [], squad, notes,
        members: this.members, leadNames: this.candidates, wt: live.wt ?? [],
        now: live.now, mergedAt: this.mergedAt, finishedAt: this.finishedAt,
      });
    const passthrough = {
      root: this.root,
      sessionId: this.sessionId,
      contract: this.contract,
      personas: this.personas,
      contextPct: live.usage.contextPct ?? 0,
      now: live.now,
    };
    // No usable root (init never found one, or failed): idle snapshot.
    if (this.root === null) {
      return {
        ...passthrough,
        channel: null,
        todos: [],
        counts: computeCounts([], this.contract),
        phase: 'research',
        phaseSource: 'default',
        notes: [],
        members: [],
        squad: [],
        todoGroups: [],
        ...orchestrate([], []),
      };
    }
    // Re-read the roster so joins/leaves appear; keep the last good one on error.
    const roster = await readRoster(this.fs, this.root, this.candidates).catch(() => undefined);
    if (roster !== undefined) {
      this.channel = roster.channel;
      this.members = roster.members;
    }
    const memberNames = this.members.map((m) => m.name);
    const read = await readTodos(this.fs, this.root, this.sessionId, memberNames, this.contract, this.todoCache);
    this.todoCache = read.cache;
    this.todoError = read.error;
    const crew = await readCrew(this.fs, this.root, live.now).catch(() => ({ agents: [] as SquadAgent[], notes: [] as ChannelNote[] }));
    const notes: ChannelNote[] = [
      ...(this.channel !== null && this.notes !== null ? await this.notes.read(this.channel) : []),
      ...crew.notes,
    ];
    const squad = mergeSquad(this.members, notes, [...crew.agents, ...live.taskAgents, ...(live.mux ?? [])], live.now);
    // S1: a dispatch row follows its worker, so the band count, the board and the side panel agree once the worker ends.
    const todos = settleDispatch(read.items, endedOf(squad, live.orch));
    const todoPhase = currentPhase(todos, live.headerPhase, this.sessionId, dispatchOpen(todos, this.sessionId) || squad.some((a) => a.state === 'running' || a.state === 'spawning')); // nothing reads `done` while a dispatch row is open or a worker runs
    // The ledger is read on its own, so the phase shows with zero todos; it beats the header and the todos.
    const ledger = await readLedger(this.fs, this.root, this.sessionId);
    const phase = ledger.display ? { phase: ledger.display as PhaseId, source: 'ledger' as const } : todoPhase;
    return {
      ...orchestrate(notes, squad),
      ...passthrough,
      channel: this.channel,
      todos,
      counts: computeCounts(todos, this.contract, this.sessionId),
      phase: phase.phase,
      phaseSource: phase.source,
      notes,
      members: this.members,
      squad,
      todoGroups: groupTodos(todos, this.contract, this.sessionId),
    };
  }
}