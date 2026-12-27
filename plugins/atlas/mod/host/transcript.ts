// Atlas's rows in Claude Code's transcript: the lead's header line in its phase colour, and one quiet row for a worker
// the lead sent off. Everything else is the host's own drawing, and so is any row this file can not make sense of.
import type { On } from 'claude-code';
import { agentLine } from '../ui/card';
import { headerLine, headerOf, shownHeader } from '../ui/header';
import { goalOfBrief } from '../ui/sources';
import { drawLines } from './draw';
import { feed } from './feed';

const quiet = (): void => undefined;

export function registerTranscript(on: On): void {
  // While a reply streams the host prints each piece itself, and only the finished message is asked for below. So the
  // header leaves here in plain words already: no frame shows the raw `ATLAS | ... |`.
  on('classic.MessageDisplay', async (_$, e, next) => {
    const base = await next(e);
    if (!feed.session || e.index !== 0) return base;
    const shown = shownHeader(base?.displayContent ?? e.delta ?? '', feed.look.ascii);
    return shown === undefined ? base : { ...base, displayContent: shown };
  });
  on('ui.render', { component: 'AssistantMessage' }, ($, e, next) => {
    const h = feed.session && !e.props.isSummary ? headerOf(e.props.text ?? '') : undefined;
    if (!h) return next(e);
    const els = $.ui.resolve(e);
    const line = els.Box({ flexDirection: 'row', flexShrink: 0, children: headerLine(h, feed.look.p.dark, feed.look.ascii).map((r) => els.Text({ ...(feed.look.color ? { color: r.hex } : {}), ...(r.b ? { bold: true } : {}), children: r.t })) });
    return h.rest.trim() ? els.Box({ flexDirection: 'column', children: [line, els.Markdown({ text: h.rest })] }) : line;
  });
  on('ui.render', { component: 'ToolUse' }, ($, e, next) => {
    const { props } = e;
    const input = (props.input ?? {}) as { subagent_type?: string; name?: string; prompt?: string; description?: string };
    if (!feed.session || props.tool !== 'Agent' || props.isExpanded || !input.subagent_type?.startsWith('atlas:')) return next(e);
    const name = input.name || input.subagent_type.slice('atlas:'.length);
    const seen = feed.session.raw().agents.find((a) => a.name === name);
    const state = props.isErrored || props.isInterrupted ? 'failed' : seen?.state ?? (props.isRunning ? 'running' : 'done');
    const goal = goalOfBrief(input.prompt) ?? input.description;
    const ui = { ...feed.look, motion: false, tick: 0 };
    const cols = Math.max(20, (e.viewport?.columns ?? 80) - 4);
    return drawLines($.ui.resolve(e), [agentLine({ ...seen, name, state, ...(goal ? { goal, doing: goal } : {}), calls: undefined, secs: undefined }, cols, ui)], { ui, press: quiet, desktop: e.surface !== 'terminal' });
  });
}
