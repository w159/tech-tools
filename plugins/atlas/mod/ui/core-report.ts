// The /atlas-core report: the core model (core.ts) as plain text, the same in Claude Code, Pi and omp. Pure.
import { type CoreModel, hasCore, tok, type Verdict } from './core';

const ratioText = (r: number | null): string => (r === null ? "" : `${r >= 10 ? Math.round(r) : r.toFixed(1)}x`);
const tally = (ok: number, total: number): string => (total ? `${ok} of ${total}` : "none");

const VERDICT_WORD: Record<Verdict["status"], string> = {
  verified: "verified",
  rejected: "REFUTED",
  "needs-evidence": "needs evidence",
};

/** Row caps keep the report on one terminal screen; the ledger file holds the rest. */
const MAX_VERDICT_ROWS = 12;
const MAX_UNCHECKED_ROWS = 3;
const MAX_WORKER_ROWS = 8;

/** The /atlas-core text: the four sections as plain lines. One line when there is nothing to report. */
export function coreReport(m: CoreModel | null): string {
  if (!hasCore(m)) return "atlas core: no verdicts, workers or teams recorded yet";
  const { header: h, evidence: e, verifiedDone: v, openGates } = m.contract;
  const l = m.ledger;
  const findings = l.verified + l.refuted + l.pending;
  const unlabeled = m.verdicts.filter((x) => !x.id && !x.title).length;
  const out: string[] = [
    "CONTRACT",
    `  header    ${tally(h.ok, h.total)} replies opened with the ATLAS header`,
    `  evidence  ${tally(e.ok, e.total)} done items carry evidence`,
    `  verified  ${tally(v.ok, v.total)} done items have a verified finding`,
    `  gates     ${openGates ? `${openGates} open` : "all clear"}`,
    "",
    `VERDICTS  ${!m.verdicts.length && findings === 0 ? "no verdicts yet" : `${findings} finding${findings === 1 ? "" : "s"}: ${l.verified} verified, ${l.refuted} refuted, ${l.pending} open`}${unlabeled ? ` (${unlabeled} unlabeled)` : ""}  |  ${l.claimed} claim${l.claimed === 1 ? "" : "s"} this run, ${l.unchecked} unchecked`,
  ];
  // attention first (refuted, open), then verified; newest first within each (file order is append order)
  const newest = m.verdicts.filter((x) => x.id || x.title).reverse();
  const shown = [...newest.filter((x) => x.status !== "verified"), ...newest.filter((x) => x.status === "verified")];
  for (const x of shown.slice(0, MAX_VERDICT_ROWS)) out.push(`  ${[VERDICT_WORD[x.status], x.id, x.title].filter(Boolean).join("  ")}`);
  if (shown.length > MAX_VERDICT_ROWS) out.push(`  ... ${shown.length - MAX_VERDICT_ROWS} more (full ledger: .atlas/.run/findings.json)`);
  const lonely = m.claims.filter((c) => c.status === "DONE" && c.matched === null);
  for (const c of lonely.slice(0, MAX_UNCHECKED_ROWS)) out.push(`  unchecked  ${c.owner} claims DONE, no verdict yet`);
  if (lonely.length > MAX_UNCHECKED_ROWS) out.push(`  ... ${lonely.length - MAX_UNCHECKED_ROWS} more unchecked`);
  if (!m.verdicts.length && !l.unchecked) out.push("  no verdict recorded yet");
  const ratio = ratioText(m.offload.ratio);
  const nw = m.offload.workers.length;
  out.push("", `OFFLOAD  ${tok(m.offload.kept)} kept in tmux, ${tok(m.offload.returned)} returned${ratio ? ` (${ratio})` : ""}, all ${nw} recorded worker${nw === 1 ? "" : "s"}`);
  // workers have no timestamp: the list is name-sorted, so the tail is the newest by spawn order
  const live = [...m.offload.workers].reverse().filter((w) => w.peak > 0 || w.kept > 0 || w.returned > 0);
  for (const w of live.slice(0, MAX_WORKER_ROWS))
    out.push(`  ${w.name}  ${w.model ?? "?"}  peak ${tok(w.peak)}  kept ${tok(w.kept)}  returned ${tok(w.returned)}${w.costUsd === null && w.billing === "plan" ? "" : `  cost ${w.costUsd === null ? "?" : `$${w.costUsd.toFixed(2)}`}`}`); // a plan worker has no bill: no cost cell
  const hidden = live.length - MAX_WORKER_ROWS;
  const empty = nw - live.length;
  if (hidden > 0 || empty > 0)
    out.push(`  ... ${[hidden > 0 ? `${hidden} more` : "", empty > 0 ? `${empty} with no data` : ""].filter(Boolean).join(", ")}`);
  if (!nw) out.push("  no workers yet");
  out.push("", "ROUTE");
  for (const r of m.routes) {
    out.push(`  ${r.cls}/${r.effort}  ${r.name || r.teamId}  ${r.isolation}, max ${r.maxParallel}`);
    for (const s of r.seats) {
      const ran = [...new Set(s.ran)];
      const ranText = !s.ran.length ? "not run yet" : s.ran.length > s.count ? `ran ${s.ran.length} / planned ${s.count} (${ran.join(", ")})` : `ran ${ran.join(", ")}`;
      out.push(`    ${s.count}x ${s.role} ${s.model}/${s.effort}  ${ranText}`);
    }
    for (const d of r.drift) out.push(`    DRIFT ${d}`);
  }
  if (!m.routes.length) out.push("  no team yet");
  return out.join("\n");
}
