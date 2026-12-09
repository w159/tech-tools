// mod/view/hud/chomp-demo.ts: the preview frames are a pure function of (cols, color, now).
import { describe, expect, test } from 'claude-code/testing';
import type { DemoIo } from '../../motion/motion-demo';
import { chompDemoFrame, chompDemoMain, demoFiles, sampleAgents } from './chomp-demo';

// biome-ignore lint/suspicious/noControlCharactersInRegex: strips SGR
const plain = (s: string): string => s.replace(/\x1b\[[0-9;]*m/g, '');

describe('chomp-demo frames', () => {
  test('two runs are byte identical', () => {
    expect(demoFiles(100, 8)).toEqual(demoFiles(100, 8));
    expect(chompDemoFrame(100, 700)).toEqual(chompDemoFrame(100, 700));
  });
  test('the frames move with the clock', () => {
    expect(chompDemoFrame(100, 0).join('\n')).not.toEqual(chompDemoFrame(100, 500).join('\n'));
  });
  test('no line is wider than cols', () => {
    for (const l of chompDemoFrame(60, 1300)) expect([...plain(l)].length).toBeLessThanOrEqual(60);
  });
  test('the sample finishes one agent and fails another mid-demo', () => {
    expect(sampleAgents(0).map((a) => a.state)).toEqual(['running', 'running', 'running']);
    expect(sampleAgents(3000).map((a) => a.state)).toEqual(['running', 'done', 'failed']);
  });
  test('the lead lane and three agents at the start, the finished ones leave 3 s after they stop', () => {
    expect(chompDemoFrame(100, 0)).toHaveLength(4);
    expect(chompDemoFrame(100, 3000)).toHaveLength(4); // done and failed lanes still show their end
    expect(chompDemoFrame(100, 5300)).toHaveLength(3); // the explorer left (2.2 s + 3 s)
    expect(chompDemoFrame(100, 5900)).toHaveLength(2); // the verifier left (2.8 s + 3 s)
  });
  test('--out writes an ansi file per frame and an svg sheet per six frames', () => {
    const names = Object.keys(demoFiles(80, 12));
    expect(names.filter((n) => n.endsWith('.ans'))).toHaveLength(12);
    expect(names.filter((n) => n.endsWith('.svg'))).toEqual(['sheet-00.svg', 'sheet-01.svg']);
  });
  test('chompDemoMain exits 2 without --play or --out, and writes the files with --out', async () => {
    const wrote: string[] = [];
    const io: DemoIo = { mkdir: () => {}, write: (_d, n) => void wrote.push(n) };
    let code = -1;
    const host = { argv: ['bun', 'x', '--out', '/tmp/x', '--frames', '6'], stdout: { write: () => {} }, stderr: { write: () => {} }, exit: (c: number) => void (code = c) };
    await chompDemoMain(host, io);
    expect(wrote).toHaveLength(7);
    await chompDemoMain({ ...host, argv: ['bun', 'x'] }, io);
    expect(code).toBe(2);
  });

  test('the default --out run holds a whole eat: the label leaves the mouth letter by letter', () => {
    const files = demoFiles(100, 60);
    const mid = Array.from({ length: 60 }, (_, i) => [...plain(files[`frame-${String(i).padStart(2, '0')}.ans`]!).split('\n')[1]!].slice(29).join('')); // lane 0 is the lead, lane 1 the implementer; the track starts at cell 29
    expect(mid.some((l) => /^Read hud\.ts|^Bash bun test mod|^Edit slot\.ts|^Grep agentRow|^Read chomp-art\.ts|^wire the gate|^add lane tests/.test(l))).toBe(true);
    expect(Object.keys(files).filter((n) => n.endsWith('.svg'))).toHaveLength(10);
  });
  test('no line is wider than cols at 60, 100 and 160 for any frame', () => {
    for (const cols of [60, 100, 160]) for (let f = 0; f < 60; f += 7) for (const l of chompDemoFrame(cols, f * 100)) expect([...plain(l)].length).toBeLessThanOrEqual(cols);
  });
});
