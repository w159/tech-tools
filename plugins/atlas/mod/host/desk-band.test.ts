// D5 (round 6): the band on the desktop app, through the claude-code/testing kit (`claude plugin test`): the real hooks module boots, the AbovePrompt hook is
// mounted for surface 'desktop', and the tree is read and pressed as the desktop would. Under `bun test` the shim skips a test whose body takes the host engine;
// host/pulse-wiring.test.ts drives the same hook directly under bun.
import type { On } from 'claude-code';
import { expect, mock, test } from 'claude-code/testing';

const CONTRACT = JSON.stringify({
  phases: ['research', 'theory', 'test', 'validate', 'implement', 'verify', 'done', 'blocked'].map((id) => ({ id, glyph: '.' })),
  todoPhases: ['research', 'theory', 'test', 'validate', 'implement', 'verify'],
  headerFirstLinePattern: '^ATLAS',
  itemPhasePrefix: '[<phase>] ',
});

async function boot(on: On): Promise<void> {
  mock.clock(on);
  mock.env(on, { ATLAS_PROJECT_ROOT: '/repo' });
  on('session.id', async () => ({ value: 'desk00-0000' }) as never);
  on('ui.log', async () => ({ value: undefined }) as never);
  on('fs.exists', async (_$, e) => ({ value: String((e as { path: string }).path).endsWith('/.atlas') }) as never);
  on('fs.read', async (_$, e) => {
    if (String((e as { path: string }).path).endsWith('/contracts/operating-contract.json')) return { value: CONTRACT } as never;
    throw new Error('no such file');
  });
  on('fs.stat', async () => { throw new Error('no such file'); });
  on('fs.list', async () => ({ value: [] }) as never);
  on('agent.list', async () => ({ value: [] }) as never);
  on('command.register', async (_$, e) => ({ value: { command: (e as { name: string }).name } }) as never);
  on('process.run', async () => ({ value: { exitCode: 0, stdout: 'main', stderr: '' } }) as never);
  on('ui.toast', async () => ({ value: undefined }) as never);
}

const settle = async (): Promise<void> => { for (let i = 0; i < 200; i++) await Promise.resolve(); };
const BAND = { component: 'AbovePrompt', requestId: 'band', props: { bodyColumns: 120, hasSurvey: false, maxRows: 12, isWorking: false } } as const;

test('desktop: a collapsed row of Buttons and text, then expanded: view toggles (the active one primary), `Less`, and the columns as an Svg', async ($, on) => {
  await boot(on);
  await $.session.start({ cwd: '/repo', surface: 'desktop', isInteractive: true } as never);
  const band = await $.ui.mount({ plugin: 'atlas', surface: 'desktop', ...BAND } as never);
  expect(await band.find({ key: 'desk:more' })).toBeDefined();
  expect(await band.find({ key: 'board' })).toBeUndefined();
  await band.press({ key: 'desk:more' });
  await settle();
  const open = await $.ui.mount({ plugin: 'atlas', surface: 'desktop', ...BAND } as never);
  expect((await open.find({ key: 'desk:view:health' }))?.props.variant).toBe('primary');
  expect((await open.find({ key: 'desk:view:gates' }))?.props.variant).toBeUndefined();
  expect(await open.find({ key: 'desk:less' })).toBeDefined();
  expect(JSON.stringify(open.drawn)).toContain('phase');
});
