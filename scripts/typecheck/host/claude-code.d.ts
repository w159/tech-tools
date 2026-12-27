// Stand-in for the 'claude-code' types, so the atlas mod can be type-checked on a clone where Claude Code has not
// written plugins/atlas/.claude-plugin/types (it writes them only from an interactive `claude --plugin-dir` session).
// Hand-written from the calls the mod makes: it is NOT the host's API, and event and element shapes stay loose (`any`).
// The mod calling a `$` method that is not listed here is an error. Check the name against Claude Code's own types,
// then add it. The authoritative check stays `claude plugin test` (scripts/gate.sh, step mod-gate-live).

type Loose = any;

/** The mod's own state slots; plugins/atlas/types/index.d.ts fills this in. */
export interface PluginState {}

export interface AgentInfo {
	id: string;
	status: string;
	type?: Loose;
	name?: Loose;
	[field: string]: Loose;
}
export interface ProcessResult { exitCode: number; stdout: string; stderr: string; [field: string]: Loose }
export interface FileStat { size: number; mtimeMs: number; [field: string]: Loose }
export interface PaneInfo { id: string; isShown: boolean; isPlaced: boolean; [field: string]: Loose }
type Timer = Loose;
interface Drawn { type?: Loose; props?: Loose; text?: string; [field: string]: Loose }
interface Mounted { drawn: Loose; findAll(query: object): Promise<Drawn[]>; unmount(): Promise<void>; [method: string]: Loose }

export interface EngineInterface {
	agent: { list(): Promise<AgentInfo[]> };
	audio: { play(...args: Loose[]): Promise<Loose> };
	clock: {
		now(): Promise<number>;
		sleep(ms: number): Promise<void>;
		after(ms: number, run: () => unknown): Timer;
		every(ms: number, run: () => unknown): Timer;
	};
	command: { register(command: { name: string; description: string; argumentHint?: string }): Promise<Loose> };
	env: { get(name: string): Promise<string | undefined>; set(name: string, value: string): Promise<Loose> };
	fs: {
		exists(path: string): Promise<boolean>;
		list(path: string): Promise<{ name: string; [field: string]: Loose }[]>;
		read(path: string, options?: { offset?: number; length?: number }): Promise<string>;
		stat(path: string): Promise<FileStat>;
		write(path: string, text: string): Promise<Loose>;
	};
	plugin: { root: string };
	process: { run(command: string[], options?: Loose): Promise<ProcessResult> };
	prompt: { suggest(...args: Loose[]): Promise<Loose>; submit(...args: Loose[]): Promise<Loose> };
	turn: { abort(...args: Loose[]): Promise<Loose> };
	session: {
		cwd(): Promise<string>;
		id(): Promise<string>;
		measure(...args: Loose[]): Promise<Loose>;
		messages(options?: { agentId?: string }): Promise<Loose[]>;
		start(...args: Loose[]): Promise<Loose>;
	};
	state: {
		get(ref: Loose): Promise<{ value: Loose; version: number }>;
		set(ref: Loose, value: Loose, options?: { ifVersion?: number }): Promise<{ isSet: boolean; version: number }>;
	};
	ui: {
		ask(...args: Loose[]): Promise<Loose>;
		close(...args: Loose[]): Promise<Loose>;
		copy(...args: Loose[]): Promise<Loose>;
		focus(...args: Loose[]): Promise<Loose>;
		invalidate(event: string): void;
		log(message: string, options?: Loose): Loose;
		mount(target: Loose): Promise<Mounted>; // test kit only
		open(pane: Loose): Promise<{ isPlaced: boolean; reason?: string }>;
		panes(): Promise<PaneInfo[]>;
		resolve(event: Loose): ClientElements;
		toast(message: string, options?: Loose): Loose;
	};
}

type Next = (e: Loose) => Promise<Loose> & AsyncIterable<Loose>;
type Hook = ($: EngineInterface, e: Loose, next: Next) => unknown;
export interface On {
	(event: string, hook: Hook): void;
	(event: string, matcher: object, hook: Hook): void;
}

export type PluginOptions = Readonly<Record<string, Loose>>;
export type RenderNode = Loose;
export type RenderElement = Loose;
export type ClientElements = Loose;

/** One state slot: `atom({ plugin, key }, initial)` takes its value type from PluginState[plugin][key]. */
export interface Atom<T> { readonly ref: { readonly plugin: string; readonly key: PropertyKey }; readonly initial: T }
export function atom<P extends keyof PluginState, K extends keyof PluginState[P]>(
	ref: { readonly plugin: P; readonly key: K },
	initial: PluginState[P][K],
	options?: { shape: string },
): Atom<PluginState[P][K]>;
export function read<T>($: EngineInterface, source: Atom<T>): Promise<T>;
// A string slot keeps the literal `change` returns, so a value outside the slot's union is an error.
export function update<T extends string, R extends string>($: EngineInterface, target: Atom<T>, change: (value: T) => R & T): Promise<T>;
export function update<T, R extends T>($: EngineInterface, target: Atom<T>, change: (value: T) => R): Promise<T>;
