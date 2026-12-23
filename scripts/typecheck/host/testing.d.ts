// Stand-in for the 'claude-code/testing' types (see claude-code.d.ts). Matcher results stay loose.
import type { EngineInterface, On } from 'claude-code';

export type Engine = EngineInterface;
type Body = ($: Engine, on: On) => unknown;

export function describe(name: string, body: () => void): void;
export function test(name: string, body: Body): void;
export function test(name: string, options: { timeoutMs?: number; options?: object; plugins?: unknown[] }, body: Body): void;

export interface Expect {
	(actual: unknown, message?: string): any;
	any(type: unknown): any;
	arrayContaining(items: readonly unknown[]): any;
	stringContaining(text: string): any;
	stringMatching(pattern: RegExp | string): any;
}
export const expect: Expect;

export const mock: {
	clock(on: On, options?: { now?: number }): any;
	env(on: On, values: Record<string, string | undefined>): any;
	session(on: On, ...args: any[]): any;
};
