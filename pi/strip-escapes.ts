// Board text, worker names and reports are written by other agents: an escape sequence in them would reach the
// terminal (clear screen, clipboard write). Strip before colouring, so the atlas colours survive.

// CSI, OSC and the other string sequences (7-bit and C1 forms), any other ESC sequence, then stray C0/C1 bytes.
// Tab and newline stay: the callers lay them out. The marks that turn the reading direction go too: they can show words in
// another order than they are.
const ESCAPES = /(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]|(?:\x1b[\]P_^X]|[\x90\x98\x9d-\x9f])[^\x07\x1b\x9c]*(?:\x07|\x1b\\|\x9c)|\x1b[ -/]*[0-~]|[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/g;

export const stripEscapes = (text: string): string => text.replace(ESCAPES, "");

const isPlainObject = (value: unknown): boolean => Boolean(value) && Object.getPrototypeOf(value) === Object.prototype;

/** Every string in plain data (objects and arrays) stripped and on one line; anything else is passed through. */
export function stripDeep<T>(value: T): T {
	if (typeof value === "string") return stripEscapes(value).replace(/[\t\n]+/g, " ") as T;
	if (Array.isArray(value)) return value.map(stripDeep) as T;
	if (!isPlainObject(value)) return value;
	return Object.fromEntries(Object.entries(value as object).map(([k, v]) => [k, stripDeep(v)])) as T;
}
