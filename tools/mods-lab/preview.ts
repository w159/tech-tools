// Draws the shared Atlas panels for every sample state without a host:
// `bun tools/mods-lab/preview.ts <out> [cols] [rows] [light|dark] [state,state]`. Turn the .ansi files into pictures with ansi2png.py.
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { paint } from "../../plugins/atlas/mod/ui/ansi";
import { board, TABS } from "../../plugins/atlas/mod/ui/board";
import { card } from "../../plugins/atlas/mod/ui/card";
import { LATTE, MOCHA, type Ui } from "../../plugins/atlas/mod/ui/line";
import { viewOf } from "../../plugins/atlas/mod/ui/model";
import { SAMPLES } from "../../plugins/atlas/mod/ui/samples";

const [out = "/tmp/preview", cols = "120", rows = "9", theme = "dark", only = ""] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const ui: Ui = { p: theme === "light" ? LATTE : MOCHA, color: true, motion: true, mouse: true, tick: 1900 };
const save = (name: string, rows: string[]) => writeFileSync(join(out, `${name}-${cols}-${theme}.ansi`), rows.join("\n"));

const states = Object.entries(SAMPLES).filter(([name]) => !only || only.split(",").includes(name));
save("card", states.flatMap(([name, raw]) => [`\x1b[2m${name}\x1b[0m`, ...card(viewOf(raw), { cols: Number(cols), rows: Number(rows) }, ui).map((l) => paint(l, ui)), ""]));
const view = viewOf(SAMPLES[only.split(",")[0] || "team"]!);
save("board", TABS.flatMap((tab) => ["", ...board(view, { cols: Number(cols), rows: 34, tab, scroll: 0, close: true }, ui).lines.map((l) => paint(l, ui))]));
