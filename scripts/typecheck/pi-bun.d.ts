// Stand-in for the Bun types pi/ uses (bun-types is not installed with Pi). Matchers and Bun stay loose.
declare const Bun: any;

interface ImportMeta {
	dir: string;
}

declare module "bun:test" {
	type Body = () => unknown;
	export function test(name: string, body: Body, timeoutMs?: number): void;
	export namespace test {
		function each(rows: readonly any[]): (name: string, body: (...args: any[]) => unknown, timeoutMs?: number) => void;
	}
	export function describe(name: string, body: () => void): void;
	export function beforeAll(body: Body, timeoutMs?: number): void;
	export function beforeEach(body: Body, timeoutMs?: number): void;
	export function afterAll(body: Body, timeoutMs?: number): void;
	export function afterEach(body: Body, timeoutMs?: number): void;
	export const expect: {
		(actual: unknown, message?: string): any;
		any(type: unknown): any;
		arrayContaining(items: readonly unknown[]): any;
		stringContaining(text: string): any;
		stringMatching(pattern: string | RegExp): any;
	};
	export function spyOn(target: any, method: string): any;
	export const mock: {
		<T extends (...args: any[]) => any>(fn: T): T & { mock: any };
		(): ((...args: any[]) => any) & { mock: any };
		module(id: string, factory: Body): void;
		restore(): void;
	};
}
