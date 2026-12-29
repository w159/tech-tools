// Pi ships pi-tui; this repo has no node_modules. A bun mock is shared by every test file and only the first
// one decides which exports exist, so every test that mocks pi-tui must spread all of these.
// The tests expect an ordinary terminal, whatever runs them: on a bare console Atlas draws plain ASCII (look.ts).
if (!process.env.TERM || /^(linux|dumb)$/.test(process.env.TERM)) process.env.TERM = "xterm-256color";
// Nor may the shell's own settings, or Ghostty's round buttons, change what is drawn.
delete process.env.NO_COLOR;
process.env.ATLAS_GLYPHS = "off";
export const visibleWidth = (text: string) => Bun.stringWidth(text);
export const truncateToWidth = (text: string, width: number, ellipsis = "...") =>
	{
	if (visibleWidth(text) <= width) return text;
	let end = Math.max(0, width - ellipsis.length);
	// sliceAnsi keeps a wide character that straddles the cut, one cell too long; Pi drops it
	while (end > 0 && visibleWidth(Bun.sliceAnsi(text, 0, end)) > width - ellipsis.length) end--;
	return Bun.sliceAnsi(text, 0, end) + ellipsis.slice(0, width);
};
export const wrapTextWithAnsi = (text: string, width: number) => Bun.wrapAnsi(text, width, { hard: true }).split("\n");
