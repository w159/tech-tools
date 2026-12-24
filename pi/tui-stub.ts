// Pi ships pi-tui; this repo has no node_modules. A bun mock is shared by every test file and only the first
// one decides which exports exist, so every test that mocks pi-tui must spread all of these.
export const visibleWidth = (text: string) => Bun.stringWidth(text);
export const truncateToWidth = (text: string, width: number, ellipsis = "...") =>
	visibleWidth(text) <= width ? text : Bun.sliceAnsi(text, 0, Math.max(0, width - ellipsis.length)) + ellipsis.slice(0, width);
export const wrapTextWithAnsi = (text: string, width: number) => Bun.wrapAnsi(text, width, { hard: true }).split("\n");
