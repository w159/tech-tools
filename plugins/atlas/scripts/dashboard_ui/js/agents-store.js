// Live data hub for the Command Center: the todo board, the channel messages and the project list of the selected project,
// plus the honest health of the Atlas daemon (MASTER 9.14).
//
// Pages and the shell never fetch todos/irc themselves for the shared view: they subscribe here.
//   const off = agentsStore.subscribe((state) => ...);   // called now and after every real change
//   agentsStore.start({ project, pollMs }); agentsStore.stop();
// The store owns the single SSE stream (api.stream) and forwards every topic to onEvent().

import { api, ApiError, stableJson } from "./api.js";

// ---- layers (MASTER 9.14): the daemon is the only layer left to name ----

function layersFrom(daemonUp, daemonError) {
  return { daemon: { state: daemonUp ? "up" : "down", reason: daemonError || "" } };
}

// ---- the store ---------------------------------------------------------------

const SOURCES = {
  todos: (project) => api.get("todos", { project }),
  irc: (project) => api.get("irc", { project, limit: 200 }),
  projects: () => api.get("projects"),
};

function createAgentsStore() {
  const subs = new Set();
  const eventSubs = new Set();
  const src = { todos: null, irc: null, projects: null };
  const status = {}; // source -> { ok, error, at }
  let project = "all";
  let pollMs = 8000;
  let stream = null;
  let conn = "idle";
  let daemonUp = true;
  let daemonError = "";
  let lastJson = "";
  let generation = 0;
  let state = buildState();
  let projectsTimer = null;
  let started = false;

  function buildState() {
    const layers = layersFrom(daemonUp, daemonError);
    return {
      layers,
      down: layers.daemon.state === "down" ? "daemon" : null,
      conn,
      project,
      sources: { ...status },
      loaded: Boolean(src.todos) || Boolean(status.todos),
      todos: src.todos,
      irc: src.irc,
      projects: (src.projects && src.projects.projects) || [],
      lastEventId: api.lastEventId,
      generation,
    };
  }

  function emit(force) {
    const next = buildState();
    const json = stableJson({ l: next.layers, c: next.conn, t: next.todos, i: next.irc, s: Object.values(next.sources).map((s) => s.ok + ":" + (s.error || "")) });
    if (!force && json === lastJson) return;
    lastJson = json;
    generation += 1;
    next.generation = generation;
    state = next;
    for (const fn of subs) {
      try {
        fn(state);
      } catch (err) {
        console.error("agents-store subscriber failed", err);
      }
    }
  }

  function note(name, err) {
    status[name] = { ok: !err, error: err ? (err.error || err.message || String(err)) : "", why: err && err.why ? err.why : "", at: Date.now(), code: err && err.status !== undefined ? err.status : 0 };
  }

  async function checkDaemon(err) {
    // Only a network failure (status 0) can mean the daemon is down; HTTP errors mean it answered.
    if (err instanceof ApiError && err.status === 0) {
      const p = await api.probe();
      daemonUp = p.up;
      daemonError = p.up ? "" : err.error;
    }
  }

  async function load(name) {
    try {
      const body = await SOURCES[name](project);
      src[name] = body;
      note(name, null);
      daemonUp = true;
      daemonError = "";
    } catch (err) {
      note(name, err);
      await checkDaemon(err);
    }
  }

  async function refresh(names) {
    const list = names || ["todos", "irc"];
    await Promise.all(list.map(load));
    emit();
  }

  function onEvent(name, data) {
    if (name === "todos" && data && data.phases) {
      src.todos = data;
      note("todos", null);
      daemonUp = true;
      emit();
    } else if (name === "irc" && data && (data.messages || data.items)) {
      src.irc = data;
      note("irc", null);
      emit();
    } else if (name === "route_error" && data && data.topic) {
      if (status[data.topic] || SOURCES[data.topic]) {
        note(data.topic, { error: data.error });
        emit();
      }
    }
    for (const fn of eventSubs) {
      try {
        fn(name, data);
      } catch (err) {
        console.error("agents-store event subscriber failed", err);
      }
    }
  }

  function setConn(mode) {
    conn = mode === "live" ? "live" : mode === "poll" ? "poll" : mode === "idle" ? "idle" : mode;
    emit(true);
  }

  function openStream() {
    if (stream) stream.close();
    stream = api.stream({
      project,
      pollMs,
      onMode: (mode) => {
        // The first poll tick after a stream failure also flags reconnecting until SSE opens again.
        setConn(mode);
        if (mode === "live") refresh();
      },
      poll: () => refresh(),
      onEvent,
    });
  }

  return {
    // Begin (or retarget) the live model. Safe to call again with a new project.
    async start(opts) {
      const o = opts || {};
      project = o.project || "all";
      pollMs = o.pollMs || 8000;
      started = true;
      src.todos = src.irc = null;
      openStream();
      clearInterval(projectsTimer);
      // ponytail: skips while hidden; the next refresh after the tab returns picks the list up.
      projectsTimer = setInterval(() => { if (document.hidden) return; load("projects").then(() => emit()); }, 60000);
      await Promise.all([refresh(), load("projects")]);
      emit(true);
    },
    stop() {
      started = false;
      if (stream) stream.close();
      stream = null;
      clearInterval(projectsTimer);
      projectsTimer = null;
    },
    // The user changed the refresh interval.
    setPollMs(ms) {
      if (ms && ms !== pollMs && started) {
        pollMs = ms;
        openStream();
      }
    },
    refresh,
    // Subscribe to state changes. Invoked once immediately with the current state. Returns unsubscribe.
    subscribe(fn) {
      subs.add(fn);
      try {
        fn(state);
      } catch (err) {
        console.error("agents-store subscriber failed", err);
      }
      return () => subs.delete(fn);
    },
    // Raw SSE/poll events for pages (health, improve, tick). Returns unsubscribe.
    onEvent(fn) {
      eventSubs.add(fn);
      return () => eventSubs.delete(fn);
    },
    getState: () => state,
  };
}

export const agentsStore = createAgentsStore();
