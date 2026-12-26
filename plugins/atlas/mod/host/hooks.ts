// What Claude Code tells the mod, and what the mod draws: the card above the prompt, the board behind it, three commands.
// Every hook registers once per event and matcher: the host drops the whole mod at a second unmatched hook of one event.
import { atom, type EngineInterface, type On, type PluginOptions, read, update } from 'claude-code';
import { board, type Tab, TABS } from '../ui/board';
import { card, FOLD } from '../ui/card';
import { hasCore } from '../ui/core';
import { coreReport } from '../ui/core-report';
import { coreOf } from '../ui/core-source';
import { LOOP, LOOP_HELP } from '../ui/loop-driver';
import { goalOfBrief, scopeOfBrief } from '../ui/sources';
import { afterAnswer, noteRole, registerDiscipline, submitPrompt } from './discipline';
import { drawLines, rowsOf } from './draw';
import { boot, feed, gatesNow, here, keep, redraw, refresh, stop } from './feed';
import { closeLoop, loopCommand, loopSettled, loopTurn, openLoop } from './loop';
import { notify, resetNotices } from './notify';
import { registerTranscript } from './transcript';
import { noteUsage, type UsageKey } from './usage';

const frameState = atom({ plugin: 'atlas', key: 'frame' } as const, 0);
const interactiveState = atom({ plugin: 'atlas', key: 'interactive' } as const, false);

const PANE = 'atlas';
/** Beside the transcript where the terminal is wide enough for both, else above the prompt. The person asked for it, so it takes the keys: wheel and Esc work at once. */
const PANE_OPEN = { id: PANE, title: 'Atlas', columns: 64, rows: 22, focus: true, closeOnEscape: true } as const;
/** How the person left the card and the board: kept through /clear, gone with the process. */
const panel: { hidden: boolean; folded: boolean; tab: Tab; scroll: number; others: number } = { hidden: false, folded: false, tab: 'overview', scroll: 0, others: 0 };
let commandsOn = false;
let failure: string | undefined; // the provider's words for the error that ended the turn
let over = false; // the session ended in this window; the next one starts in it
let asked: string | undefined; // what the person typed, until its turn starts

const told = new Set<string>();
/** One line for a failure of the mod itself, once per message. */
function report($: EngineInterface, message: string, key: UsageKey): void {
  void noteUsage($, key);
  $.ui.log(message, { to: 'debug' });
  if (told.has(message)) return;
  told.add(message);
  $.ui.toast(message.slice(0, 200), { timeoutMs: 6000 });
}

/** Start (or start over) the session, unless ATLAS_MOD=off. */
async function begin($: EngineInterface, cwd: string, interactive: boolean, session?: string): Promise<void> {
  over = false;
  try {
    if ((await $.env.get('ATLAS_MOD').catch(() => undefined)) === 'off') return stop();
    told.clear();
    resetNotices();
    asked = undefined;
    await update($, interactiveState, () => interactive);
    await boot($, cwd, interactive, session);
    await openLoop($);
    if ((await $.env.get('ATLAS_CARD').catch(() => undefined)) === 'off') panel.hidden = true;
    if (!interactive || commandsOn) return;
    commandsOn = true;
    await $.command.register({ name: 'atlas', description: 'Open the Atlas board: overview, plan, agents, checks, activity; hide or show the card', argumentHint: '[tab|hide|show]' });
    await $.command.register({ name: LOOP, description: LOOP_HELP, argumentHint: "[every 5m] [--until '<check>'] <task> | pause | resume | stop" });
    await $.command.register({ name: 'atlas-core', description: 'Show the Atlas core: contract, verdicts, offload, routes' });
    await $.command.register({ name: 'atlas-todo', description: 'Add a todo to the board', argumentHint: '<text>' });
    await $.command.register({ name: 'atlas-msg', description: 'Message a team member directly', argumentHint: '<member> <text>' });
  } catch (err) {
    report($, `atlas: boot failed: ${String(err)}`, 'mod.error.boot');
  }
}

async function openBoard($: EngineInterface, tab: Tab): Promise<void> {
  Object.assign(panel, { tab, scroll: 0 });
  feed.boardOpen = true;
  const opened = $.ui.open(PANE_OPEN); // before any await: only then is the person's press behind it
  void noteUsage($, 'mod.open.ondemand');
  const at = await opened;
  if (!at.isPlaced) $.ui.toast(`atlas: ${at.reason}`, { timeoutMs: 6000 });
  await refresh($);
}
async function press($: EngineInterface, action: string): Promise<void> {
  const tab = /^(?:open|tab):(.+)$/.exec(action)?.[1] as Tab | undefined;
  if (tab && TABS.includes(tab)) {
    if (action.startsWith('open:')) return openBoard($, tab);
    Object.assign(panel, { tab, scroll: 0 });
  } else if (action === FOLD) panel.folded = !panel.folded;
  else if (action.startsWith('loop:')) $.ui.toast(await loopCommand($, action.slice(5)), { timeoutMs: 4000 });
  else if (action === 'scroll:down') panel.scroll += 8;
  else if (action === 'close') {
    feed.boardOpen = false;
    await $.ui.close({ id: PANE });
  }
  await refresh($);
}
function pressed($: EngineInterface, action: string): Promise<void> {
  return press($, action).catch((err: unknown) => report($, `atlas: ${String(err)}`, 'mod.error.other'));
}

/** Run one of the todo script's commands on this project; its first error line, or `ok`. */
async function todoScript($: EngineInterface, args: string[], ok: string): Promise<{ text: string }> {
  const session = await here($);
  if (!session) return { text: 'atlas: no session' };
  const [command = '', ...rest] = args;
  const out = await $.process.run(['python3', `${$.plugin.root}/scripts/atlas_todo.py`, command, '--root', session.root, ...rest]);
  await refresh($);
  return { text: out.exitCode === 0 ? ok : `atlas: ${out.stderr.trim().split('\n').at(-1) || `exit ${out.exitCode}`}` };
}

export async function register(on: On, options: PluginOptions): Promise<void> {
  commandsOn = false; // a reload drops the old copy's commands and timers
  registerTranscript(on);
  registerDiscipline(on);
  const sound = (): boolean => options.atlas_mod_sound === true;

  // ---- the session ---------------------------------------------------------------------------------------------------------
  on('session.start', async ($, e, next) => {
    await begin($, e.cwd, e.isInteractive);
    return next(e);
  });
  // A /clear or a /resume ends the session (`session.end`) and starts the next with no `session.start` of its own. It also
  // wipes the session's state, so whether someone is watching comes from the feed, and `$.session.id()` still names the last one.
  on('classic.SessionStart', async ($, e, next) => {
    if (over) await begin($, e.cwd, feed.interactive, e.session_id);
    return next(e);
  });
  on('session.end', async (_$, e, next) => {
    await closeLoop();
    stop();
    over = true;
    return next(e);
  });

  // ---- a turn --------------------------------------------------------------------------------------------------------------
  on('prompt.submit', async ($, e, next) => {
    try {
      if (!(await here($)) && (await read($, interactiveState))) await begin($, await $.session.cwd(), true); // a hot reload dropped it
      if (e.origin?.kind !== 'task-notification' && !e.isMeta) asked = e.text;
    } catch {
      // the panels never hold up a prompt
    }
    return submitPrompt($, e, next);
  });
  on('turn.start', async ($, e, next) => {
    const session = await here($);
    if (session && e.agentId === undefined) {
      loopTurn(e.turnId, e.text);
      failure = undefined;
      if (asked !== undefined) session.prompt(asked);
      asked = undefined;
      session.start();
      keep($, session);
      void refresh($);
    }
    return next(e);
  });
  on('turn.complete', async ($, e, next) => {
    const session = await here($);
    if (!session) return next(e);
    if (e.agentId !== undefined) session.agent(e.agentId, { state: e.reason === 'answer' ? 'done' : 'failed', endedAt: feed.now });
    else if (e.reason === 'answer') {
      session.reply(e.answer ?? '');
      afterAnswer($, e.usage);
    }
    else {
      const how = e.reason === 'aborted' ? { aborted: true } : { error: failure || e.answer || (e.reason === 'refusal' ? 'The model refused to answer' : 'The turn ended with an error') };
      session.end(how);
      loopSettled(how);
    }
    if (e.agentId !== undefined) feed.names.delete(e.agentId);
    void refresh($).then(() => notify($, sound()));
    return next(e);
  });
  // The error itself comes here, before or after the turn's own end.
  on('classic.StopFailure', async ($, e, next) => {
    failure = e.error_details || e.last_assistant_message || undefined;
    const session = await here($);
    if (session && failure) {
      session.reason(failure);
      void refresh($);
    }
    return next(e);
  });
  // The Stop gate reads the work: the card says `checking` until it answers, then the turn is over or goes on.
  on('classic.Stop', async ($, e, next) => {
    const session = await here($);
    if (!session) return next(e);
    session.check();
    await redraw($);
    const answer = await next(e);
    feed.now = await $.clock.now();
    gatesNow();
    if (typeof answer?.block === 'string') session.start();
    else if (session.agentsRunning) session.wait();
    else {
      session.end();
      loopSettled({ reply: e.last_assistant_message ?? '' });
    }
    await refresh($);
    notify($, sound());
    return answer;
  });
  on('session.measure', async ($, e, next) => {
    feed.context = { percent: e.context.percent ?? feed.context?.percent, tokens: e.context.tokens ?? feed.context?.tokens, window: e.context.window ?? feed.context?.window };
    const session = await here($);
    // Off a subscription there are no limits to show, and the cost is what the key is charged.
    session?.limits(e.rateLimits.map((l: { kind: string; percentUsed: number }) => ({ label: l.kind === 'five_hour' ? '5h' : '7d', percent: l.percentUsed })));
    session?.cost(e.rateLimits.length || !e.cost?.usd ? undefined : e.cost.usd);
    await redraw($);
    return next(e);
  });

  // ---- workers the lead starts with the Agent tool ---------------------------------------------------------------------------
  on('agent.spawn', async ($, e, next) => {
    const result = await next(e);
    const session = await here($);
    if (session && !e.fork && typeof result.agentId === 'string') {
      const role = e.subagentType.replace(/^atlas:/, '');
      const name = e.name || /^\s*name:\s*([\w.-]+)/i.exec(e.prompt ?? '')?.[1] || role;
      feed.names.set(result.agentId, name);
      if (role !== e.subagentType) noteRole(result.agentId, role);
      const [goal, scope, model] = [goalOfBrief(e.prompt) ?? e.description, scopeOfBrief(e.prompt), e.model && e.model !== 'inherit' ? e.model : undefined];
      session.agent(result.agentId, { name, role, state: 'running', ...(goal ? { goal } : {}), ...(scope ? { scope } : {}), ...(model ? { model } : {}) });
      keep($, session);
    }
    return result;
  });

  // ---- what is drawn ---------------------------------------------------------------------------------------------------------
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    await read($, frameState); // first of all: a band that passed is asked again only when what it read moves
    if (!feed.session || !feed.interactive || e.props.hasSurvey || e.props.isCollapsed || panel.hidden) return next(e);
    feed.now = await $.clock.now();
    const tall = e.viewport?.rows ?? 40;
    const rows = Math.max(1, Math.min(12, Math.floor(tall * 0.32), e.props.maxRows - panel.others));
    const ui = { ...feed.look, tick: feed.tick };
    const lines = card(feed.session.view(), { cols: e.props.bodyColumns, rows, folded: panel.folded }, ui);
    return lines.length ? drawLines($.ui.resolve(e), lines, { ui, desktop: e.surface !== 'terminal', press: (action) => pressed($, action) }) : next(e);
  });
  // Rows other plugins draw in the band are theirs: the card gives way until both fit.
  on('ui.render', { component: 'AbovePromptList' }, ($, e, next) => {
    const others = e.props.rows.filter((r: { plugin: string }) => r.plugin !== 'atlas').reduce((n: number, r: unknown) => n + rowsOf((r as { tree?: unknown }).tree ?? r), 0);
    if (others !== panel.others) {
      panel.others = others;
      $.clock.after(1, () => void redraw($));
    }
    return next(e);
  });
  on('ui.render', { component: 'Pane' }, async ($, e, next) => {
    if (e.requestId !== PANE) return next(e);
    await read($, frameState);
    if (!feed.session) return next(e);
    feed.now = await $.clock.now();
    feed.boardOpen = true;
    const ui = { ...feed.look, tick: feed.tick };
    const drawn = board(feed.session.view(true), { cols: e.props.bodyColumns, rows: e.props.scroll.bodyRows, tab: panel.tab, scroll: panel.scroll, close: true, ...(e.props.placement === 'inline' ? {} : { fill: true }) }, ui);
    panel.scroll = drawn.scroll;
    return drawLines($.ui.resolve(e), drawn.lines, { ui, desktop: e.surface !== 'terminal', press: (action) => pressed($, action) });
  });
  // The board scrolls its own rows, under a tab bar that stays.
  on('ui.scroll', { requestId: PANE }, async ($, e) => {
    panel.scroll = Math.max(0, panel.scroll + e.by);
    await redraw($);
    return {};
  });
  on('ui.close', ($, e, next) => {
    if (e.id === PANE) feed.boardOpen = false;
    return next(e);
  });
  on('ui.fault', ($, e, next) => {
    report($, `atlas: ${e.component} ${e.module} ${e.phase}: ${e.reason}`, 'mod.error.fault');
    return next(e);
  });

  // ---- commands -------------------------------------------------------------------------------------------------------------
  on('command.run', { command: 'atlas' }, async ($, e) => {
    const word = e.args.trim().toLowerCase();
    if (word === 'hide' || word === 'show') {
      panel.hidden = word === 'hide';
      await redraw($);
      return { text: panel.hidden ? 'The Atlas card is hidden. /atlas show brings it back.' : 'The Atlas card is back.' };
    }
    if (word && !TABS.includes(word as Tab)) return { text: `usage: /atlas [${TABS.join('|')}|hide|show]` };
    await openBoard($, (word || 'overview') as Tab);
    return { text: 'The board is open. Esc closes it.' };
  });
  on('command.run', { command: LOOP }, async ($, e) => ({ text: await loopCommand($, e.args) }));
  on('command.run', { command: 'atlas-core' }, async ($) => {
    void noteUsage($, 'mod.command.atlas-core');
    const session = await here($);
    if (!session) return { text: coreReport(null) };
    feed.boardOpen = true;
    await refresh($);
    const model = coreOf(feed.files, session.root, $.plugin.root);
    return { text: coreReport(hasCore(model) ? model : null) };
  });
  on('command.run', { command: 'atlas-todo' }, async ($, e) => {
    void noteUsage($, 'mod.command.atlas-todo');
    const text = e.args.trim();
    if (!text) return { text: 'usage: /atlas-todo <text>' };
    return todoScript($, ['add', text, '--phase', feed.session?.view().phase ?? 'research'], 'added');
  });
  on('command.run', { command: 'atlas-msg' }, async ($, e) => {
    const [, to, text] = /^\s*([\w.-]+)\s+(\S[\s\S]*?)\s*$/.exec(e.args) ?? [];
    if (!to || !text) return { text: 'usage: /atlas-msg <member> <text>' };
    const channel = feed.session?.channel;
    if (!channel) return { text: 'atlas: this session has no channel yet' };
    return todoScript($, ['note', '--channel', channel, '--owner', 'human', '--to', to, text], `Sent to ${to}`);
  });
}
