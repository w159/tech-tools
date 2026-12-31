// The quick buttons: which ones there are now, in what order, and what each one sends. moves.ts draws them.
// The interface for a screen: docs/architecture/pi-screen-data.md.
import { execFile } from "node:child_process";
import { existsSync, readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { boardRoot } from "../plugins/atlas/omp/board-root.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { pluginRoot } from "../plugins/atlas/omp/plugin-path.ts";
import { ownerEnv } from "./owner-proof.ts";
import { stripEscapes } from "./strip-escapes.ts";
import { ownPlan } from "../plugins/atlas/mod/ui/plan.ts";
import { board, hexOf, type Ink, onBoard, submitLine } from "./kit.ts";

const PROTECTED = /^(main|master|production|development|develop|dev|release\/.*)$/;

export interface Custom {
	label: string;
	text: string;
	ink: string;
}
export interface Git {
	changed: number;
	/** Their paths, as `git status --porcelain` prints them. */
	files?: string[];
	/** Empty on a detached HEAD. */
	branch: string;
	/** Local branches already merged into the default branch, protected ones and the current one left out. */
	merged: string[];
	/** Extra worktrees that sit on one of those branches. */
	trees: string[];
	github: boolean;
	/** Commits the upstream branch lacks. */
	ahead: number;
	/** Files with conflict marks from a merge, a rebase or a cherry-pick that stopped. */
	conflicts: string[];
	/** There when something came after the last tag, committed or not. `logs`: its changelogs. */
	release?: { tag: string; commits: number; files: string[]; logs: string[] };
	/** What is being worked on: the changed files, or those of the last commit when nothing is changed. */
	work?: {
		/** Its code files, longest first, tests left out. */
		files: { path: string; lines: number }[];
		/** A test is part of it. */
		tested: boolean;
		/** The subject of the last commit, "" in a repository without one. */
		last: string;
	};
}
export interface Facts {
	git?: Git;
	todos: string[];
	notes: string[];
	/** Open todos of earlier sessions. */
	left?: string[];
	custom: Custom[];
	/** The text proof.ts gives for "prove it", when that module is there. */
	reminder?: () => unknown;
	/** The changed files at session start, and whether an edit tool has succeeded since. */
	before?: string[];
	edited?: boolean;
	habits?: Habits;
}
/** What scripts/atlas_moves.py learned about this project and its owner. */
export interface Habits {
	/** For each moment (momentOf) and button: how often it was in the row and how often it, or its words, were used. */
	rates: Record<string, Record<string, [used: number, shown: number]>>;
	/** Requests the owner keeps typing here, or in several projects. `moments`: when they typed them. */
	asks: { id: string; label: string; text: string; moments: Record<string, number>; times: number; everywhere: boolean }[];
	/** What the owner keeps adding to a button's words. */
	words: Record<string, string>;
	project: {
		/** The checks that run green here. `secs` is the median; `whole` checks everything. */
		checks: { cmd: string; kind: string; secs: number; whole: boolean }[];
		/** `also` changed in `n` of the `of` commits that changed something under `when`. */
		along: { when: string; also: string; n: number; of: number }[];
		/** The branch work goes to before the default one, and an example of how commits are worded here. */
		branch: string;
		commit: string;
	};
}
export interface Move {
	/** The same in every session and under any label: "commit", "own:Ship it", "learned:3fa9c1". */
	id: string;
	label: string;
	ink: string;
	/** Why it is there now, in a few words. */
	about: string;
	/** What it sends. Nothing is ever sent without a click or a key press. */
	text: string;
	/** urgent: something is wrong. ready: there is something to do. standing: always possible. resting: can be sent, left out of
	 * the row. off: nothing to send. */
	state: "urgent" | "ready" | "standing" | "resting" | "off";
	/** Higher comes first; moves() is already in this order. */
	priority: number;
	/** Who put it there. learned: from what the owner does in this project. everywhere: from what they do in several. */
	source: "atlas" | "yours" | "learned" | "everywhere";
	/** What Atlas learned about this button here, in one plain sentence. */
	learned?: string;
	/** Why it cannot be sent now. */
	off?: string;
	/** Always there to send, so it only fills what the others leave of the row. */
	standing?: boolean;
	/** Sendable from /moves, but nothing of this session to offer, so the row leaves it out. */
	quiet?: boolean;
}

/** One line, no control characters, short enough to list. */
const oneLine = (text: unknown, max = 200) => {
	const flat = stripEscapes(String(text ?? "")).replace(/[\x00-\x1f\x7f\s]+/g, " ").trim();
	return flat.length > max ? `${flat.slice(0, max - 3)}...` : flat;
};
const bullets = (items: string[]) => items.slice(0, 20).map((i) => `- ${oneLine(i)}`).join("\n") + (items.length > 20 ? `\n- and ${items.length - 20} more` : "");

function proofText(reminder: Facts["reminder"]): string {
	try {
		const own = reminder?.();
		if (typeof own === "string" && own.trim()) return own;
	} catch {
		// the fallback below
	}
	const { state, files, check } = board().proof;
	if (state === "failed") return `The last check failed${check ? ` (${oneLine(check)})` : ""}. Fix the cause, run the check again and show me the command and its result lines.`;
	return `Prove this work. These files changed with no passing check since:\n${bullets(files)}\nRun the repository's own checks and show me each command and its result lines. Say what you could not check.`;
}

const code = (text: string) => `\`${text.replaceAll("`", "")}\``;
const spell = (secs: number) => (secs < 90 ? `${Math.max(1, Math.round(secs))}s` : `${Math.round(secs / 60)}m`);

/** What the session is waiting for. The buttons are learned for each of these on its own. */
export type Moment = "push-failed" | "conflict" | "check-failed" | "unproven" | "to-commit" | "to-push" | "open-work" | "quiet";
export function momentOf(facts: Facts): Moment {
	const { proof, asks, push } = board();
	if (push) return "push-failed";
	if (facts.git?.conflicts?.length) return "conflict";
	if (proof.state === "failed") return "check-failed";
	if (proof.state === "unproven") return "unproven";
	if (facts.git?.changed && !untouched(facts)) return "to-commit";
	if (facts.git?.ahead) return "to-push";
	return asks.some((a) => !a.done) || facts.todos.length ? "open-work" : "quiet";
}

/** Changes that were all there before the session, with nothing edited since, are not this session's to commit. */
function untouched({ git, before, edited }: Facts): boolean {
	return !edited && board().proof.state === "clean" && !!before && !!git?.files && [...git.files].sort().join("\n") === [...before].sort().join("\n");
}

/** Files that nearly always change together with what changed now, and did not. */
export function missingAlong(facts: Facts) {
	const files = facts.git?.files ?? [];
	return (facts.habits?.project.along ?? []).filter((p) => !files.includes(p.also) && files.some((f) => f.startsWith(p.when) && f !== p.also));
}

const LONG = 150; // lines from which a file is worth a refactor

/** Every button there could be, in Atlas's own order. `state`, `priority` and what was learned are added by movesOf. */
type Draft = Omit<Move, "state" | "priority" | "source"> & { source?: Move["source"]; urgent?: boolean; /** First of the ready ones, whatever the owner does with it. */ stays?: boolean };
function drafts(facts: Facts): Draft[] {
	const { proof, asks, push } = board();
	const git = facts.git;
	const here = facts.habits?.project;
	const noGit = "not a git repository";
	const open = asks.filter((a) => !a.done).map((a) => a.text);
	const unproven = proof.state === "unproven" || proof.state === "failed";
	const branch = git?.branch ?? "";
	const rest = [open.length && `These requests are still open:\n${bullets(open)}`, facts.todos.length && `These todos are still open:\n${bullets(facts.todos)}`].filter(Boolean);
	const release = git?.release;
	const old = untouched(facts);
	const stale = git ? [...git.trees.map((t) => `worktree ${t}`), ...git.merged.map((b) => `branch ${b}`)] : [];
	const checks = here?.checks ?? [];
	const whole = checks.find((c) => c.whole);
	const along = old ? [] : missingAlong(facts);
	const alongText = along.map((p) => `${code(p.also)} changed in ${p.n} of the last ${p.of} commits that touched ${p.when ? code(p.when) : "this repository"}`);
	const first = checks.length ? `Run these first and stop if one fails: ${checks.map((c) => code(c.cmd)).join(", ")}.` : "Run the repository's own checks first and stop if they fail.";
	const left = facts.todos.length || open.length ? [] : (facts.left ?? []);
	const work = git?.work;
	const broken = push || git?.conflicts?.length || proof.state === "failed" ? "something is broken, that comes first" : undefined;
	const [largest] = work?.files ?? [];
	const name = oneLine(largest?.path.split("/").at(-1), 15);
	const about = git?.changed ? "the uncommitted changes" : `the last commit, ${code(oneLine(work?.last, 100))}`;
	const verify = checks.length ? `Check with ${checks.map((c) => code(c.cmd)).join(", ")}` : "Run the repository's own checks";
	const unreleased = !!release && (release.commits > 0 || (!!git?.changed && !old));
	const since = release ? [release.commits && `${release.commits} commit${release.commits === 1 ? "" : "s"} since ${release.tag}`, git?.changed && !old && `${git.changed} uncommitted change${git.changed === 1 ? "" : "s"}`].filter(Boolean).join(" and ") : "";
	const pushable = !!git && git.ahead > 0 && !!branch && !PROTECTED.test(branch);
	return [
		{
			id: "fix-push",
			label: "Fix push",
			ink: "red",
			about: "the last push failed",
			urgent: true,
			text: push ? `The last git push failed: ${oneLine(push.cause)}. Suggested fix: ${oneLine(push.fix)}. Fix the cause and push again, without --force and without skipping hooks, then report the remote result.` : "",
			off: push ? undefined : "no failed push",
		},
		{
			id: "conflicts",
			label: "Resolve conflicts",
			ink: "red",
			about: `files with conflicts: ${git?.conflicts?.length ?? 0}`,
			urgent: true,
			text: git?.conflicts?.length ? `Resolve the conflicts in these files:\n${bullets(git.conflicts)}\nKeep what both sides meant, say for each file what you kept, run the checks, and show me the result before you finish the merge.` : "",
			off: !git ? noGit : git.conflicts?.length ? undefined : "no conflicts",
		},
		{
			id: "prove",
			label: "Prove it",
			ink: "yellow",
			about: proof.state === "failed" ? "the last check failed" : "edits with no check since",
			urgent: proof.state === "failed",
			stays: true,
			text: unproven ? `${proofText(facts.reminder)}${checks.length && proof.state !== "failed" ? `\nThe checks that run here: ${checks.map((c) => `${code(c.cmd)} (${spell(c.secs)})`).join(", ")}.` : ""}` : "",
			off: unproven ? undefined : proof.state === "proven" ? "already proven" : "nothing edited",
		},
		{
			id: "along",
			label: along.length === 1 ? `Update ${oneLine(along[0]!.also.split("/").at(-1), 24)}` : `Update ${along.length} more files`,
			ink: "orange",
			about: along.length ? `${oneLine(along[0]!.also, 60)} usually changes too` : "files that change together",
			text: along.length ? `These files usually change together with what you changed, and have not changed yet:\n${bullets(alongText)}\nUpdate each one that this work affects, and say why for one it does not.` : "",
			off: !git ? noGit : along.length ? undefined : "nothing left behind",
		},
		{
			id: "finish",
			label: "Finish the rest",
			ink: "orange",
			about: `open asks: ${open.length}, open todos: ${facts.todos.length}`,
			text: rest.length ? `Finish the rest of the work.\n${rest.join("\n")}\nDo each one, or say why it cannot be done.` : "",
			off: rest.length ? undefined : "no open asks or todos",
		},
		{
			id: "resume",
			label: left.length === 1 ? "Pick up the open task" : `Pick up ${left.length} open tasks`,
			ink: "orange",
			about: "left open by an earlier session",
			text: left.length ? `An earlier session left these tasks open:\n${bullets(left)}\nCheck each one against the code first and close what is already done or no longer applies. Then finish the others, or say why one cannot be done.` : "",
			off: broken ?? (left.length ? undefined : "nothing left by an earlier session, or this one has its own"),
		},
		{
			id: "notes",
			label: "Advisor notes",
			ink: "purple",
			about: `notes not addressed: ${facts.notes.length}`,
			text: facts.notes.length ? `Address these advisor notes. Fix each one or say why it does not apply, then mark it done on the board:\n${bullets(facts.notes)}` : "",
			off: facts.notes.length ? undefined : "no open advisor notes in this session",
		},
		{
			id: "check",
			label: whole ? `Full check (${spell(whole.secs)})` : "Full check",
			ink: "yellow",
			about: whole ? `only ${oneLine(proof.check, 40)} ran since the edits` : "the check that covers everything",
			text: whole ? `Run the whole check, ${code(whole.cmd)}${whole.secs > 60 ? ", in the background, and go on when it is done" : ""}. Fix what it finds and show me its result lines.` : "",
			off: !whole ? "no whole check is known here yet" : proof.state !== "proven" ? "nothing proven yet" : proof.check.startsWith(whole.cmd) ? "it already ran" : undefined,
		},
		{
			id: "commit",
			label: "Commit and push",
			ink: "green",
			about: old ? "changed before this session, the agent edited nothing" : `${git?.changed ?? 0} changed files${branch ? ` on ${branch}` : ""}`,
			quiet: old,
			text: git
				? `Commit and push this work. ${branch ? `The current branch is "${branch}".` : "HEAD is detached."} Commit only the changes that belong to this work, nothing else in the tree. Never commit or push to main, master or production: create or use the development branch this repository already uses${here?.branch ? ` (${code(here.branch)})` : ""}. ${first}${along.length ? ` First look at what usually goes along: ${alongText.join("; ")}.` : ""}${here?.commit ? ` Word the message like the others here, for example ${code(here.commit)}.` : ""} No AI attribution. Push, then report the remote result.`
				: "",
			off: !git ? noGit : !git.changed ? "nothing changed" : git.conflicts?.length ? "there are conflicts" : proof.state === "failed" ? "the last check failed" : undefined,
		},
		{
			id: "push",
			label: git && git.ahead > 1 ? `Push ${git.ahead} commits` : "Push the commit",
			ink: "green",
			about: `${git?.ahead ?? 0} not on the remote${branch ? `, branch ${branch}` : ""}`,
			text: pushable ? `Push the ${git.ahead === 1 ? "commit" : `${git.ahead} commits`} on "${branch}" that the remote does not have, without --force and without skipping hooks. Then report the remote result.` : "",
			off: !git ? noGit : git.changed ? "there are changes to commit first" : pushable ? undefined : git.ahead ? "this branch is yours to push" : "nothing to push",
		},
		{
			id: "release",
			label: "Bump and release",
			ink: "pink",
			about: unreleased ? since : "bump, changelog, commit, push",
			quiet: !!release && !unreleased,
			text: release
				? `Prepare the next release: ${since || "changes from before this session"}. Look at how ${code(release.tag)} was released and do it the same way. Pick the version from what changed (major, minor or patch) and say why. Bump it in ${release.files.join(", ")} and in every other file that holds the same version, and write the entry in ${release.logs.join(", ")} from what really changed. ${first} Commit only what belongs to the release, no AI attribution. Then ask me before you push to a protected branch, create a tag or publish anything.`
				: "",
			off: !git ? noGit : broken ?? (release ? undefined : "needs a version file, a changelog and something new since a tag"),
		},
		...facts.custom.map((c) => ({ id: `own:${c.label}`, label: c.label, ink: c.ink, about: "your own move", text: c.text, source: "yours" as const })),
		...(facts.habits?.asks ?? []).map((a) => ({
			id: a.id,
			label: oneLine(a.label, 24),
			ink: "cyan",
			about: `you asked this ${a.times} times${a.everywhere ? " in several projects" : " here"}`,
			text: a.text,
			// only at a moment they asked it before; the list has it always
			quiet: !a.moments[momentOf(facts)] && !a.moments.any,
			source: a.everywhere ? ("everywhere" as const) : ("learned" as const),
		})),
		{
			id: "clean",
			label: "Clean up branches",
			ink: "blue",
			about: `worktrees: ${git?.trees.length ?? 0}, merged branches: ${git?.merged.length ?? 0}`,
			text: stale.length
				? `Clean up merged worktrees and branches. Candidates:\n${bullets(stale)}\nFirst list what you would remove and check each for unmerged commits and uncommitted changes, then wait for my go-ahead. Never delete unmerged work and never use --force.`
				: "",
			off: !git ? noGit : stale.length ? undefined : "nothing merged to remove",
		},
		{
			id: "review",
			label: git?.changed ? `Review ${git.changed} change${git.changed === 1 ? "" : "s"}` : "Review last commit",
			ink: "blue",
			about: "a second look, changes nothing",
			text: git ? `Review ${about} as a strict reviewer, not as its author. Read the diff and the code around it. Look for wrong behavior, missed callers, unhandled errors, security problems and missing tests. For each finding give the file and line, what goes wrong and when, and the fix, worst first. Leave out matters of taste, say so if there is nothing, and change no file.` : "",
			off: !git ? noGit : broken ?? (git.changed || work?.last ? undefined : "nothing to review yet"),
			standing: true,
		},
		{
			id: "tests",
			label: `Test ${name}`,
			ink: "blue",
			about: "code of this work, no test in it",
			text: largest ? `Add the missing tests for ${about}. The code: ${work!.files.slice(0, 5).map((f) => code(f.path)).join(", ")}. First read the tests that are there and follow their style. Cover the behavior that changed and the edge cases that could really break, not the lines. Show that each new test fails when the behavior is broken. ${verify} and show me the result.` : "",
			off: !git ? noGit : broken ?? (!largest ? "no code in this work" : work!.tested ? "this work has tests" : undefined),
			standing: true,
		},
		{
			id: "refactor",
			label: `Refactor ${name}`,
			ink: "purple",
			about: largest ? `${largest.lines} lines, the longest file of this work` : "the longest file of this work",
			text: largest ? `Refactor ${code(largest.path)} (${largest.lines} lines) without changing what it does. Read it and its callers first. Remove dead code and repetition, and split only what does more than one job. Keep public names, the style of the code around it and other work in the tree. No new dependency and no abstraction for later. ${verify} before you start and after each step. Tell me what got simpler, and leave the file alone if nothing is worth it.` : "",
			off: !git ? noGit : broken ?? (!largest ? "no code in this work" : largest.lines < LONG ? "its files are short" : undefined),
			standing: true,
		},
		{
			id: "alerts",
			label: "Security alerts",
			ink: "cyan",
			about: "GitHub alerts for this repository",
			text: "Check the open security alerts of this GitHub repository (Dependabot, code scanning, secret scanning) with gh. List them by severity and fix what can be fixed safely. Do not dismiss any without asking me.",
			off: git?.github ? undefined : "no GitHub remote",
			standing: true,
		},
	];
}

const RESTS_AFTER = 12; // times in the row without one use before a button leaves it
const TRUST = 4; // how many times in the row Atlas's own order is worth before the owner's use outweighs it

/** Every button, first to last: what is wrong, then what the owner uses at this moment in this project, then the rest. */
export function movesOf(facts: Facts): Move[] {
	const now = facts.habits?.rates[momentOf(facts)] ?? {};
	const all = drafts(facts);
	const moves = all.map((d, i): Move => {
		const { urgent, stays, source = "atlas", ...m } = d;
		const [used, shown] = now[m.id] ?? [0, 0];
		const mine = !m.off && facts.habits?.words[m.id];
		if (mine) m.text += `\nWhat I usually add to this: ${mine}`;
		const rests = !stays && !urgent && source !== "yours" && shown >= RESTS_AFTER && !used;
		const state = m.off ? "off" : urgent ? "urgent" : m.standing ? "standing" : m.quiet || rests ? "resting" : "ready";
		const usual = 0.9 - (0.8 * i) / all.length;
		const rate = (used + TRUST * usual) / (Math.max(used, shown) + TRUST);
		const priority = { urgent: 4, ready: 3, standing: 2, resting: 1, off: 0 }[state] + (stays && !urgent ? 0.995 : Math.min(0.99, rate));
		const learned = rests && !m.off ? `Not used in the last ${shown} times it was here, so it left the row.` : mine ? `It also says what you keep adding: ${oneLine(mine, 80)}` : used > 2 ? `Used ${used} of the ${Math.max(used, shown)} times it was here at this moment.` : undefined;
		return { ...m, source, state, priority, ...(learned ? { learned } : {}) };
	});
	return moves.sort((a, b) => b.priority - a.priority);
}
export const BAR_MOVES = 5;
/** The ones for the row above the prompt. Standing ones fill what the others leave. */
export const barOf = (moves: readonly Move[], most = BAR_MOVES): Move[] => moves.filter((m) => m.state === "urgent" || m.state === "ready" || m.state === "standing").slice(0, most);

// ---------- facts from disk ----------
const git = (cwd: string, ...args: string[]) =>
	new Promise<string | undefined>((resolve) => {
		try {
			execFile("git", args, { cwd, timeout: 2000, maxBuffer: 4 << 20, env: { ...process.env, GIT_OPTIONAL_LOCKS: "0" } }, (error, out) => resolve(error ? undefined : out.trimEnd()));
		} catch {
			resolve(undefined);
		}
	});
const lines = (text: string | undefined) => (text ? text.split("\n") : []);
const VERSION_FILES = ["package.json", "pyproject.toml", "Cargo.toml", "VERSION", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"];
const CODE = /\.(?:[cm]?[jt]sx?|py|go|rs|rb|java|kt|swift|cs|cc?|cpp|hh?|hpp|php|scala|sh|ps1|sql|vue|svelte)$/i;
const TEST = /(?:^|[/_.-])(?:tests?|specs?|__tests__|fixtures?|testdata)(?=[/_.-])/i;
const MADE = /(?:^|\/)(?:node_modules|dist|build|vendor|generated)\/|\.min\./;

/** The code files among these paths, longest first. */
function codeOf(root: string, paths: string[]) {
	return paths
		.filter((p) => CODE.test(p) && !TEST.test(p) && !MADE.test(p))
		.flatMap((path) => {
			const size = statSync(join(root, path), { throwIfNoEntry: false })?.size ?? 0; // 0: deleted, or moved since
			return size && size <= 2 << 20 ? [{ path, size }] : [];
		})
		.sort((a, b) => b.size - a.size)
		.slice(0, 40) // only the largest are read
		.flatMap(({ path }) => {
			try {
				return [{ path, lines: readFileSync(join(root, path), "utf8").trimEnd().split("\n").length }];
			} catch {
				return []; // gone, or not readable
			}
		})
		.sort((a, b) => b.lines - a.lines);
}

const STATUS = ["-c", "core.quotePath=false", "status", "--porcelain", "--branch"];
export async function readGit(cwd: string): Promise<Git | undefined> {
	const [root, status, head, remotes, origin, trees, tag] = await Promise.all([
		git(cwd, "rev-parse", "--show-toplevel"),
		// file by file inside new folders; the short form when there are too many of them
		git(cwd, ...STATUS, "-uall").then((all) => all ?? git(cwd, ...STATUS)),
		git(cwd, "symbolic-ref", "--short", "-q", "HEAD"),
		git(cwd, "remote", "-v"),
		git(cwd, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD"),
		git(cwd, "worktree", "list", "--porcelain"),
		git(cwd, "describe", "--tags", "--abbrev=0"),
	]);
	if (root === undefined) return undefined;
	const branch = head ?? "";
	const bases = origin ? [origin] : ["main", "master"];
	let merged: string[] = [];
	for (const base of bases) {
		const found = await git(cwd, "for-each-ref", "--format=%(refname:short)", `--merged=${base}`, "refs/heads");
		if (found === undefined) continue;
		merged = lines(found).filter((b) => b !== branch && b !== base && !PROTECTED.test(b));
		break;
	}
	// The first entry is the main checkout, which is never removed.
	const extra = (trees ?? "").split("\n\n").slice(1).flatMap((block) => {
		const path = /^worktree (.+)$/m.exec(block)?.[1];
		const on = /^branch refs\/heads\/(.+)$/m.exec(block)?.[1];
		return path && on && path !== root && merged.includes(on) ? [`${path} (${on})`] : [];
	});
	let release: Git["release"];
	const files = VERSION_FILES.filter((f) => existsSync(join(root, f)));
	const [first = "", ...rows] = lines(status);
	const paths = rows.map((line) => line.slice(3));
	const [count, found, tagged, last] = await Promise.all([
		tag && files.length ? git(cwd, "rev-list", "--count", `${tag}..HEAD`) : undefined,
		tag && files.length ? git(root, "ls-files", "--", ":(icase,glob)**/changelog.md") : undefined,
		tag && files.length ? git(root, "show", "-m", "--first-parent", "--format=", "--name-only", tag) : undefined,
		git(cwd, "-c", "core.quotePath=false", "log", "-1", "-m", "--first-parent", "--format=%s", "--name-only"),
	]);
	// packages can have their own: the ones the last release wrote in, else those nearest the top
	const all = lines(found).filter((p) => !TEST.test(p) && !MADE.test(p));
	const wrote = all.filter((p) => lines(tagged).includes(p));
	const depth = (p: string) => p.split("/").length;
	const logs = wrote.length ? wrote : all.filter((p) => depth(p) === Math.min(...all.map(depth)));
	const commits = Number(count ?? 0);
	if (tag && logs.length && (commits > 0 || paths.length)) release = { tag, commits, files, logs: logs.slice(0, 5) };
	const [subject = "", ...committed] = lines(last);
	// a renamed file is printed as "old -> new", and one with a space in its name in quotes
	const touched = (paths.length ? paths.map((p) => p.split(" -> ").at(-1)!.replace(/^"|"$/g, "")) : committed).filter(Boolean);
	return {
		changed: paths.length, files: paths, branch, merged, trees: extra, github: /github\.com[:/]/.test(remotes ?? ""),
		ahead: Number(/\[ahead (\d+)/.exec(first)?.[1] ?? 0), conflicts: rows.filter((line) => /^(DD|AU|UD|UA|DU|AA|UU) /.test(line)).map((line) => line.slice(3)), release,
		work: { files: codeOf(root, touched), tested: touched.some((p) => TEST.test(p) && existsSync(join(root, p))), last: subject },
	};
}

/** Open todos and advisor notes of this session, and the todos earlier ones left open, from the Atlas board. */
export function readBoard(cwd: string, sessionId: string | undefined): { todos: string[]; notes: string[]; left: string[] } {
	try {
		const all: any[] = JSON.parse(readFileSync(join(boardRoot(cwd, process.env), ".atlas", ".run", "todos.json"), "utf8")).items ?? [];
		const live = all.filter((i) => i && !i.archived && i.status !== "completed");
		const advisor = (i: any) => i.origin === "advisor" || String(i.content ?? "").startsWith("advisor[");
		return {
			todos: ownPlan(live.filter((i) => !advisor(i)), sessionId || undefined).map((i: any) => String(i.content ?? "")),
			// the start of a session marks what earlier ones left open
			left: live.filter((i) => !advisor(i) && i.origin === "carried").map((i) => String(i.content ?? "")),
			notes: live.filter((i) => advisor(i) && !!sessionId && i.session_id === sessionId).map((i) => String(i.content ?? "")),
		};
	} catch {
		return { todos: [], notes: [], left: [] };
	}
}

/** The owner's own moves from <agent dir>/atlas-moves.json; `bad` says what was left out. */
export function readCustom(dir = process.env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent")): { custom: Custom[]; bad?: string } {
	let data: unknown;
	try {
		data = JSON.parse(readFileSync(join(dir, "atlas-moves.json"), "utf8"));
	} catch (error) {
		if ((error as NodeJS.ErrnoException).code === "ENOENT") return { custom: [] };
		return { custom: [], bad: "atlas-moves.json is not readable JSON; ignored" };
	}
	if (!Array.isArray(data)) return { custom: [], bad: "atlas-moves.json must be a list of {label, text, ink?}; ignored" };
	const custom: Custom[] = [];
	for (const entry of data) {
		const { label, text, ink = "cyan" } = (entry ?? {}) as Record<string, unknown>;
		if (typeof label !== "string" || typeof text !== "string" || typeof ink !== "string") continue;
		if (!/^#[0-9a-f]{6}$/i.test(ink) && typeof hexOf(ink as Ink) !== "string") continue;
		const name = oneLine(label, 24);
		const body = stripEscapes(text).replace(/[\x00-\x08\x0b-\x1f\x7f]/g, "").trim();
		if (name && body) custom.push({ label: name, text: body, ink });
	}
	const skipped = data.length - custom.length;
	return { custom, bad: skipped ? `atlas-moves.json: ignored ${skipped} bad entr${skipped === 1 ? "y" : "ies"} (each needs label, text, optional ink)` : undefined };
}


// ---------- live ----------
type View = { on(event: string, handler: (event: any, ctx: any) => unknown): void };
/** What the learning script is told. */
type Note =
	| { k: "shown"; moment: Moment; ids: string[] }
	| { k: "used"; moment: Moment; id: string }
	| { k: "typed"; moment: Moment; text: string; /** The buttons that could be sent then. */ can: string[]; /** The button whose words were put in the editor just before, and those words. */ from?: string; base?: string };
/** Runs scripts/atlas_moves.py for a project: hands it the notes and gets the habits back. Replaced in tests. */
export type Learn = (root: string, notes: Note[], session: string) => Promise<Habits | undefined>;

const runLearn: Learn = (root, notes, session) =>
	new Promise((resolve) => {
		const input = JSON.stringify(notes);
		const args = ["sync", "--session", session];
		const child = execFile("python3", [join(pluginRoot(), "scripts/atlas_moves.py"), "--root", root, ...args], { timeout: 10_000, maxBuffer: 4 << 20, env: ownerEnv(root, args, input) }, (error, out) => {
			try {
				resolve(error ? undefined : JSON.parse(out));
			} catch {
				resolve(undefined);
			}
		});
		child.stdin?.on("error", () => {}); // it may be gone before it read
		child.stdin?.end(input);
	});

export interface Moves {
	/** Every button now, first to last. */
	list(): Move[];
	/** At most five for the row, or none while the agent works. */
	bar(): Move[];
	/** Sends a button's text, or puts it in the editor. */
	use(move: Move, edit?: boolean): void;
	/** Called after anything here may have changed; returns the function that stops it. */
	onChange(listener: () => void): () => void;
}

/** Keeps the buttons up to date and tells the learning script what was shown and used. */
export function startMoves(view: View, pi: ExtensionAPI, learn: Learn = knobOff("ATLAS_LEARN") ? async () => undefined : runLearn): Moves {
	const facts: Facts = { todos: [], notes: [], custom: [] };
	const listeners = new Set<() => void>();
	let ctx: ExtensionContext | undefined;
	let busy = false;
	let warned = false;
	let asked = 0; // the newest read wins
	let stop: (() => void) | undefined;
	let editing: Move | undefined; // the button whose words are in the editor
	let notes: Note[] = [];

	const changed = () => {
		for (const listener of listeners) {
			try {
				listener();
			} catch {
				// a screen that is gone must not stop the others
			}
		}
	};
	const bar = () => {
		if (!ctx || busy || board().busy) return [];
		return barOf(movesOf(facts));
	};

	async function sync(at: ExtensionContext) {
		const told = notes;
		notes = [];
		const habits = await learn(boardRoot(at.cwd, process.env), told, at.sessionManager.getSessionId() ?? "").catch(() => undefined);
		if (habits) facts.habits = habits;
	}

	async function refresh(at: ExtensionContext, first = false) {
		const mine = ++asked;
		// written by another part of the adapter; without it the text is built here
		const proof: any = await import("./proof.ts" as string).catch(() => undefined);
		const [read] = await Promise.all([readGit(at.cwd), sync(at)]);
		// kept even when a run has already started and this read is otherwise stale
		if (first) facts.before = read?.files;
		if (mine !== asked) return;
		const own = readCustom();
		if (own.bad && !warned) {
			warned = true;
			at.ui.notify(own.bad, "warning");
		}
		Object.assign(facts, readBoard(at.cwd, at.sessionManager.getSessionId()), { git: read, custom: own.custom, reminder: proof?.proofReminder });
		const ids = bar().filter((m) => m.state !== "standing").map((m) => m.id);
		if (ids.length && at.mode === "tui") notes.push({ k: "shown", moment: momentOf(facts), ids });
		changed();
	}

	view.on("session_start", async (_event, at) => {
		ctx = at;
		busy = false;
		editing = undefined;
		stop?.();
		stop = onBoard(changed);
		facts.before = undefined;
		facts.edited = false;
		await refresh(at, true);
	});
	view.on("input", (event: any) => {
		const text = String(event?.text ?? "").trim();
		if (event?.source !== "interactive" || !text || /^[/!]/.test(text)) return;
		notes.push({ k: "typed", moment: momentOf(facts), text, can: movesOf(facts).filter((m) => m.state !== "off").map((m) => m.id), ...(editing ? { from: editing.id, base: editing.text } : {}) });
		editing = undefined;
	});
	view.on("tool_result", (event: any) => {
		if (!event?.isError && /(^|__)(edit|write|ctx_patch)$/.test(event?.toolName ?? "")) facts.edited = true;
	});
	view.on("agent_start", () => {
		busy = true;
		asked++; // a read still under way belongs to the run before
		changed();
	});
	view.on("agent_settled", async (_event, at) => {
		ctx = at;
		busy = false;
		await refresh(at);
	});
	view.on("session_shutdown", async () => {
		asked++;
		stop?.();
		const at = ctx;
		ctx = undefined;
		changed();
		if (at && notes.length) await sync(at);
	});

	return {
		list: () => movesOf(facts),
		bar,
		use(move, edit = false) {
			const at = ctx;
			if (!at || move.off) return;
			if (edit) {
				const draft = at.ui.getEditorText();
				at.ui.setEditorText(draft.trim() ? `${draft}\n${move.text}` : move.text);
				editing = move;
				return;
			}
			notes.push({ k: "used", moment: momentOf(facts), id: move.id });
			if (move.text.startsWith("/") && submitLine(move.text)) return;
			// through the prompt, so the click counts as the owner's own words
			if (at.isIdle()) {
				if (!submitLine(move.text)) pi.sendUserMessage(move.text);
			} else pi.sendUserMessage(move.text, { deliverAs: "followUp" });
		},
		onChange(listener) {
			listeners.add(listener);
			return () => void listeners.delete(listener);
		},
	};
}
