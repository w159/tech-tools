// Agents: the one operate surface. Lenses: Roster (colony members with Send/Stop/Pause/Resume/Cancel), Supervise, Board (mounts the
// work page). #/colony, #/board and #/supervise are aliases that land here (app.js).

import { h, replace } from "../dom.js";
import { State } from "../components.js";
import { agentsStore } from "../agents-store.js";
import { mountRoster } from "./colony.js";
import { mountSupervisionLens } from "./supervision-lens.js";
import work from "./work.js";
const LENS = [["roster", "Roster"], ["supervise", "Supervise"], ["board", "Board"]];
// Lens ids saved by older links.
export const LENS_COMPAT = { fleet: "roster", colony: "roster", supervision: "supervise" };
export const lensOf = (id) => { const l = LENS_COMPAT[id] || id; return LENS.some(([x]) => x === l) ? l : "roster"; };

const S = { colonyWorking: 0, ctx: null, lens: "roster", unsub: null, body: null, legacy: null, sup: null, roster: null, mount: null };

function lensBar(ctx) {
  return h("div", { class: "seg", role: "radiogroup", "aria-label": "Agents lens" }, LENS.map(([id, label]) => h("button", { class: "seg-btn", type: "button", role: "radio", "aria-checked": id === S.lens ? "true" : "false", onClick: () => ctx.navigate("agents", { lens: id }) }, label)));
}

// Header subtitle: colony members in working state.
export function headerSub(colonyWorking) {
  return colonyWorking ? colonyWorking + " colony member" + (colonyWorking === 1 ? "" : "s") + " working" : "No agents running";
}

function header(ctx) {
  return h("div", { class: "page-head" }, h("div", null, h("h1", null, "Agents"), h("p", { class: "sub" }, headerSub(S.colonyWorking))), h("div", { class: "page-actions" }, lensBar(ctx)));
}

// ---- legacy lens host (Board still mounts the work page) -------------------------------------------------------------------

async function mountLegacy(id) {
  replace(S.body, State({ variant: "loading", label: "board", shape: "rows" }));
  const mod = { work };
  const page = mod[id];
  if (!page) return replace(S.body, State({ variant: "error", title: "This lens didn't load", error: { error: id + "_module_missing" }, onRetry: () => draw() }));
  S.legacy = page;
  try {
    const data = await page.load(S.ctx);
    const node = page.render(S.ctx, data);
    // one h1 per page: the legacy page's own title becomes a section heading
    const t = node.querySelector("h1");
    if (t) { const h2 = h("h2", { class: t.className }, ...t.childNodes); t.replaceWith(h2); }
    replace(S.body, node);
  } catch (e) {
    replace(S.body, State({ variant: "error", error: e, onRetry: () => draw() }));
  }
}

// ---- page ---------------------------------------------------------------------------------------------------------------

function drawRoster() {
  S.roster = mountRoster(S.ctx, S.body, { onMembers: (ms) => { const n = ms.filter((m) => m.state === "running").length; if (n !== S.colonyWorking) { S.colonyWorking = n; if (S.paintHead) S.paintHead(); } } });
}

function draw() {
  if (S.roster) { S.roster.destroy(); S.roster = null; }
  if (S.sup) { S.sup.destroy(); S.sup = null; }
  if (S.lens === "roster") drawRoster();
  else if (S.lens === "board") mountLegacy("work");
  else S.sup = mountSupervisionLens(S.ctx, S.body);
}

export default {
  id: "agents",
  title: "Agents",
  icon: "agents",
  group: "Operate",
  async load(ctx) {
    this.destroy();
    S.ctx = ctx;
    S.lens = lensOf(ctx.params.lens);
    return null;
  },
  render(ctx) {
    const mount = h("div", { class: ["page", "agents-page", S.lens === "roster" ? "is-wide" : ""] });
    S.mount = mount;
    S.body = h("div", { class: "agents-body" });
    const head = h("div", { class: "agents-head" });
    replace(mount, head, S.body);
    const paintHead = () => replace(head, header(ctx));
    S.paintHead = paintHead;
    paintHead();
    let last = -1;
    S.unsub = agentsStore.subscribe((st) => {
      if (st.generation === last) return;
      last = st.generation;
      paintHead();
      if (S.sup) S.sup.repaint();
    });
    draw();
    return mount;
  },
  // Live updates: SSE irc/todos refresh the roster and the supervise lens. When SSE is down the stream "tick" is the
  // poll fallback and drives both. No timer of its own.
  onEvent(name, ctx, data) {
    if (S.legacy && S.legacy.onEvent) return S.legacy.onEvent(name, ctx, data);
    const poll = name === "tick" && ctx.api.mode === "poll";
    if (S.roster && (["irc", "todos"].includes(name) || poll)) S.roster.refresh();
    if (S.sup && (["irc", "todos"].includes(name) || poll)) S.sup.refresh();
  },
  destroy() {
    if (S.unsub) S.unsub();
    S.unsub = null;
    if (S.roster) S.roster.destroy();
    if (S.sup) S.sup.destroy();
    S.roster = null;
    S.sup = null;
    if (S.legacy && S.legacy.destroy) {
      try { S.legacy.destroy(); } catch (_e) { /* cleanup must not block navigation */ }
    }
    S.legacy = null;
  },
};

