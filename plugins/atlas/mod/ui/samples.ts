// The states a person meets, as Raw input: tests, the preview tool and the critics' pictures all draw these.
import type { Raw } from './model';

export const NOW = 1_798_310_549_000;
const s = 1000;
const run = (minsAgo: number, secs: number, score: number, ok = true) => ({ at: NOW - minsAgo * 60 * s, secs, score, ok, tests: 'green' as const, files: 2 });
const base: Raw = {
  now: NOW, working: false, todos: [], agents: [], tools: [], toolCount: 0, files: 0, runs: [], project: 'shop-api', branch: 'main', version: '18.13.0',
  gates: [{ id: 'completion', title: 'Completion gate', lines: [{ id: 'a', label: 'Evidence captured', ok: true }, { id: 'f', label: 'Docs updated for code changes', ok: true }] }, { id: 'tripwire', title: 'Dispatch tripwire', lines: [{ id: 'armed', label: 'Team mode', ok: true, detail: 'on' }] }],
  context: { percent: 0, tokens: 0, window: 200_000 },
};
const history = [run(300, 95, 60, false), run(250, 210, 75), run(180, 64, 85), run(120, 188, 80), run(60, 132, 95), run(12, 252, 100)];
const plan = (done: number, nowAt = done) => [
  '[research] read the cart code and its failing test', '[test] write a test that shows the rounding error', '[implement] round once, on the order total', '[implement] keep the old totals in the invoice export', '[verify] independent check of the fix', '[docs] add the change to docs/CHANGELOG.md',
].map((content, i) => ({ content, status: i < done ? 'completed' : i === nowAt ? 'in_progress' : 'pending', origin: 'session', claimed_at: (NOW - (i < done ? 200 : 42) * s) / 1000, completed_at: i < done ? (NOW - (160 - i * 30) * s) / 1000 : null }));
const tools = (...xs: [string, string, number, boolean?][]) => xs.map(([tool, target, ago, open]) => ({ tool, target, at: NOW - ago * s, ...(open ? {} : { endedAt: NOW - ago * s + 900 }) }));
const failing = { ...base, gates: [{ id: 'completion', title: 'Completion gate', lines: [{ id: 'f', label: 'Docs updated for code changes', ok: false, fix: "docs drift; add this run's change to docs/CHANGELOG.md" }, { id: 'i', label: 'Todos drained', ok: false, detail: '2 open' }, { id: 'a', label: 'Evidence captured', ok: true }] }, base.gates![1]!] };

const goal = 'order totals are off by a cent when a cart has a percentage voucher, fix it';
export const SAMPLES: Record<string, Raw> = {
  fresh: base,
  idle: { ...base, runs: history, limits: [{ label: '5h', percent: 42 }, { label: '7d', percent: 7 }] },
  starting: { ...base, runs: history, working: true, startedAt: NOW - 3 * s, goal, context: { percent: 6, window: 200_000 } },
  working: { ...failing, runs: history, working: true, goal, startedAt: NOW - 102 * s, phase: 'implement', phaseHeld: true, todos: plan(2), tools: tools(['read', 'cart.py', 60], ['bash', 'pytest -q tests/test_cart.py', 40], ['edit', 'cart.py', 2, true]), toolCount: 14, files: 2, proof: { state: 'red', label: 'pytest -q tests/test_cart.py' }, context: { percent: 38, window: 200_000 }, limits: [{ label: '5h', percent: 42 }, { label: '7d', percent: 7 }] },
  long: { ...failing, runs: history, working: true, goal, startedAt: NOW - 5025 * s, phase: 'verify', phaseHeld: true, todos: [...plan(6).map((t) => ({ ...t, status: 'completed' })), ...Array.from({ length: 9 }, (_, i) => ({ content: `[implement] move the ${['tax', 'refund', 'voucher', 'shipping', 'gift card', 'deposit', 'loyalty', 'invoice', 'audit log'][i]} rules to the new rounding helper`, status: i < 5 ? 'completed' : i === 5 ? 'in_progress' : 'pending', origin: 'session', claimed_at: (NOW - 312 * s) / 1000 }))], tools: tools(['bash', 'pytest -q', 12, true]), toolCount: 187, files: 23, proof: { state: 'green' }, context: { percent: 81, window: 200_000 }, limits: [{ label: '5h', percent: 91 }, { label: '7d', percent: 34 }] },
  team: { ...failing, runs: history, working: true, goal, startedAt: NOW - 412 * s, phase: 'implement', phaseHeld: true, todos: plan(2), tools: tools(['atlas_team', 'wait', 30, true]), toolCount: 21, files: 5, proof: { state: 'red' }, context: { percent: 24, window: 200_000 },
    agents: [{ name: 'implementer-1', role: 'implementer', state: 'running', doing: 'Editing cart.py', startedAt: NOW - 182 * s, calls: 12 }, { name: 'implementer-2', role: 'implementer', state: 'running', doing: 'Running pytest -q tests/test_export.py', startedAt: NOW - 180 * s, calls: 9 }, { name: 'verifier', role: 'verifier', state: 'queued' }, { name: 'explorer', role: 'explorer', state: 'done', goal: 'find every place that rounds', startedAt: NOW - 380 * s, endedAt: NOW - 300 * s, calls: 17 }] },
  heldback: { ...failing, runs: history, working: true, goal, startedAt: NOW - 21 * s, phase: 'research', todos: plan(0), tools: [...tools(['read', 'cart.py', 9]), { tool: 'edit', target: 'cart.py', at: NOW - 2 * s, endedAt: NOW - 1.8 * s, error: true, denied: 'phase gate: name the check that will prove this fix first, then run it once so it fails' }], toolCount: 3, files: 0, context: { percent: 9, window: 200_000 } },
  blocked: { ...failing, runs: history, goal, startedAt: NOW - 260 * s, endedAt: NOW - 8 * s, phase: 'verify', phaseHeld: true, todos: plan(4), toolCount: 31, files: 3, proof: { state: 'green' }, sentBack: ["(f) docs drift; add this run's change to docs/CHANGELOG.md", '(i) todos still open; finish them or explicitly drop them'], context: { percent: 41, window: 200_000 } },
  waiting: { ...failing, runs: history, goal, startedAt: NOW - 75 * s, endedAt: NOW - 20 * s, phase: 'validate', phaseHeld: true, todos: plan(2), toolCount: 9, files: 0, question: 'Should refunds round the same way as orders?', context: { percent: 18, window: 200_000 } },
  failed: { ...failing, runs: history, goal, startedAt: NOW - 95 * s, endedAt: NOW - 4 * s, phase: 'implement', phaseHeld: true, todos: plan(2), toolCount: 12, files: 1, proof: { state: 'red' }, error: 'The provider refused the request: 529 overloaded. Send the message again to go on', context: { percent: 33, window: 200_000 } },
  done: { ...base, runs: [...history, run(0, 252, 100)], goal, startedAt: NOW - 260 * s, endedAt: NOW - 8 * s, phase: 'done', phaseHeld: true, todos: plan(6), toolCount: 44, files: 4, proof: { state: 'green' }, context: { percent: 46, window: 200_000 }, limits: [{ label: '5h', percent: 44 }, { label: '7d', percent: 8 }] },
  answered: { ...base, runs: history, goal: 'what does cart.py do?', startedAt: NOW - 14 * s, endedAt: NOW - 3 * s, toolCount: 2, context: { percent: 7, window: 200_000 } },
};
