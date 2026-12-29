// The owner's click, said so that a script can tell it from the agent's shell. The scripts that keep what Atlas learned
// (scripts/atlas_learn.py, atlas_moves.py) take the owner's orders from a terminal with no agent above it, or with this
// proof: the words of the order, for this project and this minute, signed with the key of the learning store.
import { createHash, createHmac } from "node:crypto";
import { readFileSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

/** The environment for `python3 <script> --root <root> <...args>`, with `input` on its stdin when there is one. */
export function ownerEnv(root: string, args: string[], input?: string): NodeJS.ProcessEnv {
	try {
		const key = readFileSync(join(process.env.ATLAS_HOME || join(homedir(), ".atlas"), "learn/key"));
		const at = String(Math.floor(Date.now() / 1000));
		const words = ["owner", at, realpathSync(root), ...args, ...(input ? [createHash("sha256").update(input).digest("hex")] : [])];
		return { ...process.env, ATLAS_OWNER_PROOF: `${at}:${createHmac("sha256", key).update(JSON.stringify(words)).digest("hex")}` };
	} catch {
		return process.env; // no store yet: there is nothing to order about
	}
}
