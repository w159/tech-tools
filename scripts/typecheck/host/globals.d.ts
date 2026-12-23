// Web globals the mod and its tests read. The host and bun both supply them; lib.dom would add thousands the host lacks.
declare class TextEncoder { encode(text: string): Uint8Array }
declare class URL { constructor(url: string, base?: string); readonly href: string; readonly pathname: string }
declare const performance: { now(): number };
interface ImportMeta { readonly url: string }
