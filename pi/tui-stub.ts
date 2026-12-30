// Pi ships pi-tui; this repo has no node_modules. A bun mock is shared by every test file and only the first
// one decides which exports exist, so every test that mocks pi-tui must spread all of these.
// The tests expect one ordinary terminal, whatever runs them: look.ts draws icons in Ghostty, kitty and WezTerm, plain
// ASCII on a bare console and no color with NO_COLOR. A test of another look passes that terminal to can().
for (const name of Object.keys(process.env))
	if (/^(TERM|GHOSTTY_|KITTY_|WEZTERM_|TMUX)|^(COLORTERM|NO_COLOR|LANG|LC_ALL|LC_CTYPE|ATLAS_GLYPHS|ATLAS_ASCII|ATLAS_THEME|ATLAS_REDUCED_MOTION)$/.test(name)) delete process.env[name];
process.env.TERM = "xterm-256color";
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
