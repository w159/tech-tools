// Atlas Command Center boot: one shell (rail with the live tmux colony tree, top bar, canvas), router with
// route aliases, prefs, command palette, keyboard map, honest degraded states, framed fallback.

import { h, icon, clear, replace, debounce } from "./dom.js";
import { api, ApiError, setHiddenRoots } from "./api.js";
import { toast, toastError, Modal, openModal, closeModal, hasOpenModal, closeDrawer, hasOpenDrawer, openPopover, closePopover, hasOpenPopover, openPalette, closePalette, isPaletteOpen, State, DegradedState, Button, Select, HexGlyph, Keycap } from "./components.js";
import { MachineColonies } from "./machine-colonies.js";
import { watchVersion } from "./version-banner.js";
import { reportFetchFail } from "./fetch-fail.js";
import { agentsStore } from "./agents-store.js";
import overview from "./pages/overview.js";
import { normalizeNav, orderGroups, MOBILE_TABS, LENS_ROUTES, bootHash } from "./nav-order.js";

// ---- store ----------------------------------------------------------------

function createStore(initial) {
  const data = new Map(Object.entries(initial || {}));
  const subs = new Map();
  return {
    get: (k) => data.get(k),
    set(k, v) {
      data.set(k, v);
      for (const fn of subs.get(k) || []) fn(v);
    },
    subscribe(k, fn) {
      if (!subs.has(k)) subs.set(k, new Set());
      subs.get(k).add(fn);
      return () => subs.get(k).delete(fn);
    },
  };
}

const store = createStore({ project: "all", prefs: {}, projects: [], attention: [], version: "" });
const FRAMED = document.documentElement.getAttribute("data-shell") === "framed";
const LOCAL_KEY = "atlas.dashboard.prefs";
const RAIL_KEY = "atlas.rail";
const RECENT_KEY = "atlas.recent";

// ---- navigation model (MASTER 8) -------------------------------------------------

const GROUPS = [
  { id: "observe", label: "Monitor", desc: "See what Atlas and your agents are doing", items: [{ page: "overview" }, { page: "activity" }, { page: "health" }] },
  { id: "operate", label: "Operate", desc: "Work with running agents and their channel", items: [{ page: "agents", label: "Agents" }, { page: "colony", label: "Colony", icon: "colony" }, { page: "terminal", label: "Terminal", icon: "terminal" }, { page: "channels", label: "Channels", icon: "irc" }], tree: true },
  { id: "improve", label: "Improve", desc: "Atlas's self-improvement loop", items: [{ page: "improve" }] },
  { id: "configure", label: "Configure", desc: "Choose projects and change behavior", items: [{ page: "projects" }, { page: "settings" }] },
];
// One line per page: nav tooltip and the subtitle next to the page title.
const DESC = {
  overview: "Is Atlas healthy, what is running now, and what needs you.",
  activity: "Everything Atlas recorded: runs, dispatches, findings, tool errors, hook denials.",
  health: "Subsystem checks and silent failures: what is broken and how to fix it.",
  agents: "The lead and workers dispatched into the selected project, with send and kill, plus the task board.",
  colony: "The lead and workers dispatched into the selected project, with send and kill.",
  channels: "The message channel between lead and workers: read it and message members.",
  improve: "Atlas's self-improvement loop: observe, mine, propose, apply, remeasure.",
  projects: "Pin, mute or hide the projects Atlas has seen.",
  settings: "Behavior switches, dashboard preferences and navigation order.",
  terminal: "Atlas Command Center and live tmux panes for every colony worker.",
};
// Rebuild a chrome region only when what it shows changed, so the 8s refresh never replaces a node under the operator's pointer or focus.
const sigs = {};
const changed = (key, value) => {
  const v = JSON.stringify(value);
  if (sigs[key] === v) return false;
  sigs[key] = v;
  return true;
};
const LABELS = { overview: "Overview", agents: "Agents", activity: "Activity", health: "Health", improve: "Improve", projects: "Projects", settings: "Settings", colony: "Colony", channels: "Channels", terminal: "Terminal" };
const ICON_FOR = { overview: "overview", agents: "agents", activity: "activity", health: "heart-pulse", improve: "sparkles", projects: "folder", settings: "settings", colony: "colony", channels: "irc", terminal: "terminal" };
const CHORDS = { o: "overview", a: "agents", l: "activity", h: "health", i: "improve", p: "projects", ",": "settings", d: "agents", s: "improve", w: "agents?lens=board", c: "agents?lens=roster", n: "channels", u: "agents?lens=supervise" };
// Old ids keep working: redirect to the canonical page with a lens, keeping the query.
const ALIASES = { herd: "terminal", work: "agents?lens=board", board: "agents?lens=board", supervise: "agents?lens=supervise", colony: "agents?lens=roster", irc: "channels", channel: "channels", console: "terminal" };

const pages = new Map();
for (const p of [overview]) pages.set(p.id, p);

async function loadExternalPage(id) {
  try {
    const mod = await import("./pages/" + id + ".js");
    if (mod && mod.default) pages.set(id, mod.default);
    return null;
  } catch (err) {
    return err;
  }
}

const importErrors = new Map();
async function loadExternalPages() {
  const ids = ["agents", "activity", "health", "channels", "terminal", "improve", "projects", "settings"];
  const errs = await Promise.all(ids.map((id) => loadExternalPage(id)));
  ids.forEach((id, i) => errs[i] && importErrors.set(id, errs[i]));
}

// A route with no module: helpful state, never "not available in this build".
function missingPage(id, known) {
  const label = LABELS[id] || id;
  const err = importErrors.get(id);
  return {
    id,
    title: label,
    async load() {
      return null;
    },
    render(ctx) {
      const body = known
        ? State({ variant: "error", title: label + " didn't load", error: { error: err ? String(err.message || err) : "module_missing", why: "The page script could not be loaded.", do: "Reload the page. If it keeps failing, reinstall the atlas plugin." }, onRetry: () => location.reload() })
        : State({ variant: "empty", title: "No page called " + id, body: "That address doesn't match anything in the Command Center.", action: Button({ label: "Go to Overview", variant: "primary", onClick: () => ctx.navigate("overview") }), secondary: Button({ label: "Open the palette", onClick: () => openAppPalette() }) });
      return h("div", { class: "page" }, h("h1", null, label), body);
    },
  };
}

// ---- routing --------------------------------------------------------------

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [pathPart, queryPart] = raw.split("?");
  const [pageId, anchor] = (pathPart || "").split("#");
  const params = Object.create(null); // null prototype: a `__proto__` key from the hash is plain data
  new URLSearchParams(queryPart || "").forEach((v, k) => {
    params[k] = v;
  });
  return { id: pageId || "overview", anchor: anchor || "", params };
}

function hashFor(id, params, anchor) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  const text = qs.toString();
  return "#/" + id + (anchor ? "#" + anchor : "") + (text ? "?" + text : "");
}

function navigate(target, params) {
  let id = String(target);
  let anchor = "";
  let inline = Object.create(null);
  if (id.includes("?")) {
    const [a, q] = id.split("?");
    id = a;
    new URLSearchParams(q).forEach((v, k) => (inline[k] = v));
  }
  if (id.includes("#")) [id, anchor] = id.split("#");
  location.hash = hashFor(id, { ...inline, ...(params || {}) }, anchor);
}

// Change hash params without re-rendering the page (inspector open/tab/close).
function setParams(patch) {
  const { id, anchor, params } = parseHash();
  const next = { ...params, ...patch };
  for (const k of Object.keys(next)) if (next[k] === null || next[k] === undefined || next[k] === "") delete next[k];
  history.replaceState(null, "", hashFor(id, next, anchor));
  if (current) current.ctx.params = next;
}

let current = null; // { page, ctx, key }
let navToken = 0;
const PAGE_KEY_IGNORE = new Set(["agent", "tab"]);

function pageKey(id, params) {
  return id + "?" + Object.keys(params).filter((k) => !PAGE_KEY_IGNORE.has(k)).sort().map((k) => k + "=" + params[k]).join("&");
}

function makeCtx(params) {
  return {
    api,
    store,
    agents: agentsStore,
    navigate,
    toast,
    openDrawer: (node) => import("./components.js").then((m) => m.openDrawer(node)),
    closeDrawer,
    setParams,
    project: store.get("project"),
    prefs: store.get("prefs"),
    setProject,
    savePrefs,
    params: params || {},
  };
}

async function route() {
  let { id, anchor, params } = parseHash();
  const lensRoute = id === "agents" && LENS_ROUTES[params.lens];
  if (lensRoute) { // old Agents lenses became their own routes
    const { lens: _l, view: _v, ...rest } = params;
    history.replaceState(null, "", hashFor(lensRoute, rest, anchor));
    ({ id, anchor, params } = parseHash());
  }
  if (ALIASES[id]) {
    const [pid, q] = ALIASES[id].split("?");
    const merged = { ...Object.fromEntries(new URLSearchParams(q)), ...params };
    history.replaceState(null, "", hashFor(pid, merged, anchor));
    ({ id, anchor, params } = parseHash());
  }
  const key = pageKey(id, params);
  if (current && current.key === key && current.rendered) {
    current.ctx.params = params;
    return;
  }
  const page = pages.get(id) || missingPage(id, Boolean(LABELS[id]));
  const token = ++navToken;
  if (current && current.page.destroy) {
    try {
      current.page.destroy();
    } catch (_err) {
      // page cleanup must never block navigation
    }
  }
  closeDrawer();
  closePopover();
  const rootEl = document.getElementById("page-root");
  const ctx = makeCtx(params);
  current = { page, ctx, key, rendered: false };
  markNav(id, params.lens);
  setTitle(page.title || LABELS[id] || id);
  replace(rootEl, State({ variant: "loading", label: (page.title || id).toLowerCase(), shape: id === "overview" ? "kpi" : "rows", onTimeout: () => {}, onRetry: route }));
  let data = null;
  try {
    data = await page.load(ctx);
  } catch (err) {
    if (token !== navToken) return;
    replace(rootEl, errorView(page, err));
    return;
  }
  if (token !== navToken) return;
  try {
    const node = page.render(ctx, data);
    replace(rootEl, node);
    current.rendered = true;
    if (anchor) {
      const target = document.getElementById(anchor);
      if (target) target.scrollIntoView({ block: "start" });
    }
  } catch (err) {
    replace(rootEl, errorView(page, err));
    return;
  }
  const main = document.getElementById("main");
  if (main && !anchor) main.scrollTop = 0;
}

function errorView(page, err) {
  if (err instanceof ApiError && err.status === 0) return DegradedState({ layer: "daemon", reason: err.error, onRecheck: () => recheckDaemon() });
  const e = err instanceof ApiError ? err : { error: (err && err.message) || "Something went wrong", why: "", do: "Reload the page." };
  return h("div", { class: "page" }, h("h1", null, page.title || page.id), State({ variant: "error", error: e, onRetry: () => { current = null; route(); } }));
}

async function recheckDaemon() {
  const p = await api.probe();
  if (p.up) {
    current = null;
    await agentsStore.refresh();
    route();
  } else toast("Atlas still isn't responding", { kind: "warn" });
}

// ---- chrome: nav -------------------------------------------------------------------------

function markNav(activeId, lens) {
  document.querySelectorAll("#nav .nav-link, #tabbar a").forEach((a) => {
    const on = a.dataset.page === activeId && (!a.dataset.lens || a.dataset.lens === (lens || "roster"));
    if (on) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
}

function navHref(it) {
  return "#/" + it.page + (it.lens ? "?lens=" + it.lens : "");
}

function buildNav() {
  if (!changed("nav", [normalizeNav((store.get("prefs") || {}).nav_order)])) return;
  const nav = clear(document.getElementById("nav"));
  for (const group of orderGroups(GROUPS, (store.get("prefs") || {}).nav_order)) {
    nav.appendChild(
      h("div", { class: "nav-group", role: "group", "aria-labelledby": "nav-" + group.id }, h("div", { class: "nav-title", id: "nav-" + group.id, title: group.desc }, group.label), group.items.map((it) => {
        const label = it.label || LABELS[it.page];
        const a = h("a", { class: "nav-link", href: navHref(it), "data-page": it.page, title: label + ": " + (DESC[it.page] || "") }, icon(it.icon || ICON_FOR[it.page]), h("span", null, label));
        if (it.page === "agents") a.addEventListener("click", flyoutIfCollapsed);
        return a;
      }))
    );
  }
  const p = parseHash();
  markNav(ALIASES[p.id] ? ALIASES[p.id].split("?")[0] : p.id, p.params.lens);
}

const isMobile = () => window.matchMedia("(max-width: 767px)").matches;
const railCollapsed = () => {
  const a = document.documentElement.getAttribute("data-rail");
  return a === "collapsed" || (innerWidth < 1280 && a !== "expanded");
};

function setRail(collapsed) {
  const v = collapsed ? "collapsed" : "expanded";
  document.documentElement.setAttribute("data-rail", v);
  try {
    localStorage.setItem(RAIL_KEY, v);
  } catch (_err) {
    // private mode
  }
  buildRailToggle();
}
const toggleRail = () => setRail(!railCollapsed());

function buildRailToggle() {
  const host = clear(document.getElementById("rail-toggle-host"));
  host.appendChild(h("button", { class: "btn btn-ghost btn-icon", type: "button", id: "rail-toggle", "aria-label": railCollapsed() ? "Expand navigation" : "Collapse navigation", "aria-expanded": railCollapsed() ? "false" : "true", title: "Collapse or expand (\u005b \u005d)", onClick: toggleRail }, icon("panel-left")));
}

// At 768 the rail is icons only; the Agents icon opens the live tree as a flyout.
function flyoutIfCollapsed(e) {
  if (isMobile() || !railCollapsed()) return;
  e.preventDefault();
  const a = e.currentTarget;
  const tree = MachineColonies({ getProject: () => store.get("project"), poll: false });
  tree.addEventListener("click", () => closePopover());
  openPopover(a, h("div", { class: "flyout" }, h("a", { href: "#/agents?lens=roster", class: "menu-item", onClick: () => closePopover() }, icon("agents"), "Open Agents"), tree), { label: "Agents", placement: "start" });
}

// ---- project switcher ---------------------------------------------------------------------

function buildSwitcher() {
  const prefs = store.get("prefs") || {};
  const hidden = new Set(prefs.hidden_projects || []);
  const pinned = new Set(prefs.pinned_projects || []);
  const selected = store.get("project");
  const projects = (store.get("projects") || []).filter((p) => !hidden.has(p.root) || p.root === selected).sort((a, b) => pinned.has(b.root) - pinned.has(a.root));
  const make = (id) => {
    const select = h("select", { class: "select", id, "aria-label": "Project", style: { width: "100%" }, onChange: (e) => setProject(e.target.value, true) }, h("option", { value: "all" }, "All projects"), projects.map((p) => h("option", { value: p.root }, (pinned.has(p.root) ? "\u2605 " : "") + (p.name || p.root))));
    select.value = selected;
    if (select.value !== selected) select.value = "all";
    return select;
  };
  clear(document.getElementById("project-switcher")).appendChild(h("div", { class: "field" }, h("label", { for: "project-select" }, "Project"), make("project-select")));
  clear(document.getElementById("mobile-project")).appendChild(make("project-select-m"));
}

let appliedKey = "";
let navKey = "";
let themeKey = "";
function applyPrefs() {
  const prefs = store.get("prefs") || {};
  const tk = JSON.stringify([prefs.theme, prefs.density, prefs.default_project]);
  if (tk !== themeKey) { // a save from any page (Settings) restyles the dashboard at once and survives reload without a flash
    themeKey = tk;
    persistLocal(prefs);
    applyTheme();
  }
  const nk = JSON.stringify(normalizeNav(prefs.nav_order));
  if (nk !== navKey) {
    navKey = nk;
    if (document.getElementById("nav")) { buildNav(); buildNavTabbar(); }
  }
  setHiddenRoots(prefs.hidden_projects);
  const key = JSON.stringify([prefs.hidden_projects, prefs.pinned_projects, store.get("projects").length, store.get("project")]);
  if (key !== appliedKey) {
    appliedKey = key;
    buildSwitcher();
  }
  agentsStore.setPollMs(refreshMs());
}
const refreshMs = () => ((store.get("prefs") || {}).refresh_seconds || 8) * 1000;

function setProject(project, persist) {
  store.set("project", project || "all");
  if (persist) savePrefs({ default_project: store.get("project") });
  appliedKey = "";
  applyPrefs();
  agentsStore.start({ project: store.get("project"), pollMs: refreshMs() });
  current = null;
  route();
  refreshAttention();
}

// ---- top bar: palette, version, live pill, attention, toggles -----------------------------

function buildTopbar() {
  const host = clear(document.getElementById("palette-host"));
  host.appendChild(h("button", { class: "btn palette-btn", id: "open-palette", type: "button", "aria-keyshortcuts": "Control+K Meta+K /", "aria-label": "Search or jump to", onClick: () => openAppPalette() }, icon("search"), h("span", null, "Search or jump to"), Keycap("/")));
  const mb = document.querySelector(".mobile-brand");
  if (mb) mb.removeAttribute("style");
  placeChrome();
  window.matchMedia("(max-width: 767px)").addEventListener("change", placeChrome);
}

function placeChrome() {
  buildNavTabbar();
  buildRailToggle();
}

function buildLive(st) {
  const host = document.getElementById("live");
  let mode = st.conn;
  let text = "";
  if (st.layers.daemon.state === "down") { mode = "offline"; text = "Offline"; }
  else if (mode === "live") text = "Live";
  else if (mode === "poll") text = "Polling " + refreshMs() / 1000 + "s";
  else if (mode === "reconnecting") text = "Reconnecting";
  else { changed("live", null); host.textContent = ""; return; }
  if (!changed("live", [mode, text])) return;
  clear(host).appendChild(
    h("span", { class: "live-pill", "data-mode": mode }, h("span", { class: "live-dot", "aria-hidden": "true" }), h("span", { class: "live-text" }, text), mode === "offline" ? h("button", { class: "btn btn-ghost btn-sm", type: "button", onClick: () => recheckDaemon() }, "Retry") : null)
  );
}

function attentionData() {
  const items = (store.get("attention") || []).filter((i) => i.severity === "fail" || i.severity === "warn");
  return { items, count: items.length, itemsFail: items.some((i) => i.severity === "fail") };
}

// Doctor findings that need a person: one pill, colored by the worst severity.
function buildAttention() {
  const host = document.getElementById("attention");
  const d = attentionData();
  const pill = (level, count, word, onClick, extra) => h("button", { class: "attn", type: "button", "data-level": level, ...(extra || {}), "aria-label": count + " " + word, "aria-haspopup": "dialog", onClick: (e) => onClick(e.currentTarget) }, icon("alert"), h("span", null, h("span", { class: "num" }, String(count)), h("span", { class: "attn-text" }, " " + word)));
  const pills = [];
  if (d.items.length) pills.push(pill("findings", d.items.length, d.items.length === 1 ? "item needs you" : "items need you", (b) => openAttention(b), { "data-sev": d.itemsFail ? "fail" : "warn" }));
  if (!pills.length) pills.push(h("button", { class: "attn", type: "button", "data-level": "ok", "aria-label": "All clear", onClick: (e) => openAttention(e.currentTarget) }, icon("check"), h("span", { class: "attn-text" }, "All clear")));
  if (changed("attn", [d.items.map((i) => [i.title, i.severity])])) clear(host).appendChild(h("div", { class: "pg-inline" }, pills));
  if (FRAMED) postUp("atlas:attention", { count: d.count, needInput: 0, level: d.itemsFail ? "fail" : "ok" });
}

function openAttention(anchor) {
  const d = attentionData();
  const itemRow = (i) => h("button", { class: "attn-pop-row", type: "button", onClick: () => { closePopover(); if (i.action && i.action.target) navigate(i.action.target); else navigate("overview#attention"); } }, HexGlyph(i.severity === "fail" ? "fail" : "unknown", { size: "mini" }), h("span", { class: "grow truncate" }, i.title || i.detail || "Attention item"), h("span", { class: "sub" }, i.action && i.action.label ? i.action.label : ""));
  const rows = [h("h4", null, "Needs attention"), ...d.items.map(itemRow), h("button", { class: "attn-pop-row", type: "button", onClick: () => { closePopover(); navigate("overview#attention"); } }, h("span", { class: "grow" }, "Open Needs attention on Overview"))];
  openPopover(anchor, h("div", { class: "attn-pop" }, rows), { label: "Needs attention", placement: "end" });
}

async function refreshAttention() {
  try {
    const data = await api.get("overview", { project: store.get("project"), window: "7d" });
    store.set("attention", Array.isArray(data.attention) ? data.attention : []);
  } catch (_err) {
    // the overview page shows the error; the pill keeps its last value
  }
}
const refreshAttentionSoon = debounce(refreshAttention, 1500);

function effectiveTheme() {
  const t = (store.get("prefs") || {}).theme || "dark";
  if (t === "system") return matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  return t;
}

function buildToggles() {
  const host = document.getElementById("toggles");
  const theme = effectiveTheme();
  const density = (store.get("prefs") || {}).density || "comfortable";
  if (!changed("toggles", [theme, density])) return;
  const focusId = host.contains(document.activeElement) ? document.activeElement.id : "";
  clear(host);
  host.append(
    h("button", { class: "btn btn-ghost btn-icon btn-theme", type: "button", id: "toggle-theme", "aria-label": "Switch to " + (theme === "dark" ? "light" : "dark") + " theme", title: "Theme (Shift+D)", onClick: toggleTheme }, icon(theme === "dark" ? "sun" : "moon")),
    h("button", { class: "btn btn-ghost btn-icon btn-density", type: "button", id: "toggle-density", "aria-label": "Use " + (density === "compact" ? "comfortable" : "compact") + " density", "aria-pressed": density === "compact" ? "true" : "false", title: "Density (D)", onClick: toggleDensity }, icon("rows"))
  );
  if (focusId) document.getElementById(focusId).focus({ preventScroll: true });
}

function applyTheme() {
  const prefs = store.get("prefs") || {};
  const q = new URLSearchParams(location.search);
  const root = document.documentElement;
  root.setAttribute("data-theme", q.get("theme") || prefs.theme || "dark");
  root.setAttribute("data-density", q.get("density") || prefs.density || "comfortable");
  buildToggles();
}
const toggleTheme = () => savePrefs({ theme: effectiveTheme() === "dark" ? "light" : "dark" });
const toggleDensity = () => savePrefs({ density: (store.get("prefs") || {}).density === "compact" ? "comfortable" : "compact" });

function loadLocalPrefs() {
  try {
    return JSON.parse(localStorage.getItem(LOCAL_KEY) || "{}") || {};
  } catch (_err) {
    return {};
  }
}

function persistLocal(next) {
  try {
    localStorage.setItem(LOCAL_KEY, JSON.stringify({ theme: next.theme, density: next.density, default_project: next.default_project }));
  } catch (_err) {
    // private mode: server prefs still apply
  }
}

async function savePrefs(patch) {
  const next = Object.assign({}, store.get("prefs"), patch);
  store.set("prefs", next); // the prefs subscription applies theme/density and persists them locally
  persistLocal(next);
  applyTheme();
  try {
    const saved = await api.put("prefs", patch);
    if (saved && saved.prefs) store.set("prefs", Object.assign({}, next, saved.prefs));
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 404) toastError(err, "Could not save preferences");
  }
}

// ---- document title and framed messaging --------------------------------------------------------------

let pageTitle = "Overview";
function setTitle(title) {
  if (title) pageTitle = title;
  document.title = pageTitle + " | Atlas Command Center";
  const ctxTitle = document.getElementById("ctx-title");
  if (ctxTitle && ctxTitle.textContent !== pageTitle) ctxTitle.textContent = pageTitle;
  if (FRAMED && title) postUp("atlas:title", { title: document.title });
}

function parentOrigin() {
  try {
    if (location.ancestorOrigins && location.ancestorOrigins.length) return location.ancestorOrigins[0];
    if (document.referrer) return new URL(document.referrer).origin;
  } catch (_err) {
    // fall through
  }
  return "*";
}
function postUp(type, payload) {
  if (window.parent === window) return;
  try {
    window.parent.postMessage({ type, ...payload }, parentOrigin());
  } catch (_err) {
    // a host that dislikes the message must not break the page
  }
}
window.addEventListener("message", (e) => {
  if (e.source !== window.parent || !e.data || typeof e.data !== "object") return;
  if (e.data.type === "atlas:theme") {
    const root = document.documentElement;
    if (["dark", "light", "system"].includes(e.data.theme)) root.setAttribute("data-theme", e.data.theme);
    if (["compact", "comfortable"].includes(e.data.density)) root.setAttribute("data-density", e.data.density);
    buildToggles();
  }
});
// ---- mobile bottom tab bar ----------------------------------------------------------------------------------

const TABS = MOBILE_TABS;
function buildNavTabbar() {
  const bar = clear(document.getElementById("tabbar"));
  const ordered = normalizeNav((store.get("prefs") || {}).nav_order).map((id) => TABS.find((t) => t[0] === id)).filter(Boolean);
  for (const [id, label, href] of ordered.slice(0, 4)) bar.appendChild(h("a", { href: href || "#/" + id, "data-page": id }, icon(ICON_FOR[id]), h("span", null, label)));
  const more = h("button", { type: "button", "aria-haspopup": "menu", onClick: () => {
    const list = h("div", { class: "menu" }, ordered.slice(4).map(([id, label, href]) => h("a", { class: "menu-item", href: href || "#/" + id, onClick: () => closePopover() }, icon(ICON_FOR[id]), label)), h("div", { class: "field", style: { padding: "var(--s-2) var(--s-3)" } }, h("label", { for: "project-select-sheet" }, "Project"), Select({ options: [{ value: "all", label: "All projects" }, ...(store.get("projects") || []).map((p) => ({ value: p.root, label: p.name || p.root }))], value: store.get("project"), id: "project-select-sheet", onChange: (v) => { closePopover(); setProject(v, true); } })));
    openPopover(more, list, { label: "More", placement: "end" });
  } }, icon("menu"), h("span", null, "More"));
  bar.appendChild(more);
  const p = parseHash();
  markNav(ALIASES[p.id] ? ALIASES[p.id].split("?")[0] : p.id, p.params.lens);
}

// ---- command palette ------------------------------------------------------------------------------------------

function recent() {
  try {
    return JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
  } catch (_err) {
    return [];
  }
}
function remember(id) {
  if (!id) return;
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify([id, ...recent().filter((x) => x !== id)].slice(0, 8)));
  } catch (_err) {
    // private mode
  }
}

function paletteEntries() {
  const entries = [];
  const go = (id, label, target, keys, ic) => entries.push({ id: "go:" + id, group: "Go to", label, icon: ic, keys, run: () => { remember("go:" + id); navigate(target); } });
  go("overview", "Overview", "overview", "g o", "overview");
  go("agents", "Agents: Roster", "agents?lens=roster", "g a", "agents");
  go("board", "Agents: Board", "agents?lens=board", "g w", "work");
  go("channel", "Channels", "channels", "g n", "irc");
  go("supervise", "Go to Supervise", "agents?lens=supervise", "g u", "agents");
  go("colony", "Colony", "agents?lens=roster", "g c", "colony");
  go("activity", "Activity", "activity", "g l", "activity");
  go("health", "Health", "health", "g h", "heart-pulse");
  go("improve", "Improve", "improve", "g i", "sparkles");
  go("projects", "Projects", "projects", "g p", "folder");
  go("settings", "Settings", "settings", "g ,", "settings");
  go("integrations", "Integrations", "settings#integrations", "", "settings");
  const act = (id, label, run, keys, ic) => entries.push({ id: "act:" + id, group: "Actions", label, keys, icon: ic, run: () => { remember("act:" + id); run(); } });
  act("post", "Post to channel", () => navigate("channels"), "", "message");
  act("todo", "Add todo", () => navigate("agents?lens=board"), "", "work");
  act("refresh", "Refresh", refreshPage, "r", "refresh");
  act("theme", "Toggle theme", toggleTheme, "\u21E7 d", "sun");
  act("density", "Toggle density", toggleDensity, "d", "rows");
  act("shortcuts", "Keyboard shortcuts", showShortcuts, "?", "help");
  entries.push({ id: "proj:all", group: "Projects", label: "All projects", icon: "folder", run: () => setProject("all", true) });
  for (const p of store.get("projects") || []) entries.push({ id: "proj:" + p.root, group: "Projects", label: p.name || p.root, icon: "folder", run: () => setProject(p.root, true) });
  return entries;
}

function openAppPalette(initial) {
  openPalette({ entries: paletteEntries, recent, initial });
}

function refreshPage() {
  agentsStore.refresh();
  refreshAttention();
  const main = document.getElementById("main");
  const top = main ? main.scrollTop : 0;
  current = null;
  route().then(() => { if (main) main.scrollTop = top; });
}

function stampAsOf() {
  const el = document.getElementById("asof");
  if (el) el.textContent = "as of " + new Date().toLocaleTimeString([], { hour12: false });
}

function showShortcuts() {
  const rows = [
    ["/ or Ctrl/Cmd K", "Command palette"],
    ["g then o a l h i p ,", "Overview, Agents, Activity, Health, Improve, Projects, Settings"],
    ["g then w c n u", "Agents: Board, Colony, Channel, Supervision"],
    ["p", "Focus project switcher"],
    ["[ and ]", "Collapse or expand the rail"],
    ["j and k", "Next or previous row in a list"],
    ["Enter / Shift+Enter", "Open inspector / its Terminal tab"],
    ["t", "Terminal tab of the open agent"],
    ["m", "Message the open agent"],
    ["r", "Refresh page"],
    ["d / Shift+D", "Toggle density / theme"],
    ["Esc", "Close the top layer, then clear selection"],
    ["?", "This list"],
  ];
  openModal(Modal({ title: "Keyboard shortcuts", children: [h("dl", { class: "kbd-list" }, rows.map(([k, d]) => [h("dt", null, Keycap(k)), h("dd", null, d)]))], actions: [Button({ label: "Close", variant: "primary", onClick: () => closeModal() })] }));
}

// ---- keyboard -----------------------------------------------------------------------------------------------------

function isTyping(el) {
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tag === "IFRAME" || el.isContentEditable;
}

let chordTimer = null;
let chordArmed = false;

function onKey(e) {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "k") { // Mod+Shift+K is left to the browser
    e.preventDefault();
    isPaletteOpen() ? closePalette() : openAppPalette();
    return;
  }
  if (e.key === "Escape") {
    if (hasOpenPopover()) closePopover();
    else if (isPaletteOpen()) closePalette();
    else if (hasOpenModal()) closeModal();
    else if (hasOpenDrawer()) closeDrawer();
    else return;
    e.preventDefault();
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return;
  if (chordArmed) {
    chordArmed = false;
    clearTimeout(chordTimer);
    const dest = CHORDS[e.key.toLowerCase()];
    if (dest) {
      e.preventDefault();
      navigate(dest);
    }
    return;
  }
  const k = e.key;
  if (k === "g") {
    chordArmed = true;
    clearTimeout(chordTimer);
    chordTimer = setTimeout(() => { chordArmed = false; }, 1500);
  } else if (k === "/") {
    e.preventDefault();
    const field = document.querySelector("#page-root input[type=search], #page-root .search");
    if (field && !isPaletteOpen()) field.focus();
    else openAppPalette();
  } else if (k === "?") { e.preventDefault(); showShortcuts(); }
  else if (k === "p") { e.preventDefault(); const sel = document.querySelector(isMobile() ? "#project-select-m" : "#project-select"); if (sel) sel.focus(); }
  else if (k === "[") toggleRail();
  else if (k === "]") toggleRail();
  else if (k === "D") toggleTheme();
  else if (k === "d") toggleDensity();
  else if (k === "r") refreshPage();
}

// ---- boot --------------------------------------------------------------------------------------------------------------

async function boot() {
  // Seed the default route before any await so the end of boot never writes "#/overview" over a deep link; replaceState fires no hashchange.
  const seed = bootHash(location.hash);
  if (seed) history.replaceState(null, "", seed);
  // First thing: the terminal's xterm assets must beat the API burst to the browser's 6-connection pool.
  if (location.hash.startsWith("#/terminal")) import("./pages/terminal.js").then((m) => m.loadXterm()).catch((e) => reportFetchFail("app", "xterm assets", e));
  const local = loadLocalPrefs();
  store.set("prefs", Object.assign({ theme: "dark", density: "comfortable" }, local));
  store.set("project", local.default_project || "all");
  applyTheme();
  buildNav();
  buildTopbar();
  const tree = MachineColonies({ getProject: () => store.get("project") });
  document.getElementById("rail-tree-host").appendChild(tree);
  store.subscribe("project", () => tree.refresh());

  let lastStamp = -1;
  agentsStore.subscribe((st) => {
    if (st.generation === lastStamp) return;
    lastStamp = st.generation;
    buildLive(st);
    buildAttention();
    buildNav();
    const root = document.getElementById("page-root");
    if (st.down === "daemon" && !root.querySelector('[data-layer="daemon"]')) replace(root, DegradedState({ layer: "daemon", reason: st.layers.daemon.reason, onRecheck: () => recheckDaemon() }));
  });
  store.subscribe("attention", buildAttention);
  document.addEventListener("keydown", onKey);
  document.addEventListener("atlas:fetched", stampAsOf);

  const probe = api.probe();
  const projectsReq = api.get("projects").catch(() => null);
  const [prefs] = await Promise.all([api.get("prefs").catch(() => null), loadExternalPages()]);
  if (prefs) {
    store.set("prefs", Object.assign({}, store.get("prefs"), prefs));
    if (prefs.default_project) store.set("project", prefs.default_project);
    applyTheme();
  }
  applyPrefs();
  store.subscribe("prefs", applyPrefs);
  // The project list is slow on a big install: it fills the switcher when it lands and never gates the first paint.
  projectsReq.then((projects) => {
    store.set("projects", projects && Array.isArray(projects.projects) ? projects.projects : []);
    if (store.get("project") !== "all" && !store.get("projects").some((p) => p.root === store.get("project"))) setProject("all", false);
    else applyPrefs();
  });
  probe.then((p) => {
    if (p.up && p.data && p.data.version) {
      store.set("version", p.data.version);
      const db = String(p.data.db_path || "");
      const temp = /^\/(tmp|private\/var|var\/folders)\//.test(db);
      replace(document.getElementById("version-chip"), h("span", { title: "Atlas plugin and dashboard version" }, "Atlas " + p.data.version), db ? h("span", { class: "chip-src" + (temp ? " is-temp" : ""), title: "Data source: " + db + (temp ? " (a temporary test database, not your real Atlas data)" : "") }, temp ? "test data" : db.split("/").pop()) : null, h("span", { class: "chip-asof", id: "asof", title: "When the data on screen was last fetched" }));
      stampAsOf();
    }
  });

  watchVersion({ probe: () => api.probe(), mount: (n) => document.body.prepend(n) });

  window.addEventListener("hashchange", route);
  window.addEventListener("unhandledrejection", (e) => {
    if (e.reason instanceof ApiError) {
      e.preventDefault();
      toastError(e.reason);
    }
  });
  agentsStore.onEvent((name, data) => {
    if (name === "health") refreshAttentionSoon();
    if (current && current.page.onEvent) {
      try {
        current.page.onEvent(name, current.ctx, data);
      } catch (_err) {
        // a page's live update must not break the stream
      }
    }
  });
  agentsStore.start({ project: store.get("project"), pollMs: refreshMs() });
  route();
  refreshAttention();
}

boot();
