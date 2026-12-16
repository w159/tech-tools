// Parse the args of /atlas-msg: first word is the colony member, the rest is the note text.
export function parseMsgArgs(args: string): { to: string; text: string } | { error: string } {
	const m = /^\s*(\S+)\s+(\S[\s\S]*?)\s*$/.exec(args);
	return m ? { to: m[1], text: m[2] } : { error: 'usage: /atlas-msg <member> <text>' };
}
