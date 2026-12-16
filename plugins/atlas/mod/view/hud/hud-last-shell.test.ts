// R048: a shell call in LAST names a script or the tool, never a prefix (`cd`, `FOO=1`), a heredoc marker, an inline snippet or a one letter stub (`run a`).
import { describe, expect, test } from 'claude-code/testing';
import { lastAction } from './hud';

const sh = (target: string): string => lastAction({ tool: 'Bash', target, detail: null, lastTool: null, lastLine: '' });

describe('R048: lastAction reads a useful verb and target for a shell call', () => {
  test('a leading `cd dir &&` and `VAR=val` are skipped to the real command', () => {
    expect(sh('cd /repo && python3 scripts/x.py --fast')).toBe('run x.py');
    expect(sh('FOO=1 BAR=2 python3 scripts/y.py')).toBe('run y.py');
  });
  test('a heredoc, an inline -c snippet or a one letter word falls back to the interpreter', () => {
    expect(sh("python3 - <<'EOF'")).toBe('run python3');
    expect(sh('python3 -c "print(1)"')).toBe('run python3');
    expect(sh('bash a')).toBe('run bash');
  });
  test('the pinned forms still hold', () => {
    expect(sh('ls -la /tmp/x')).toBe('run ls');
    expect(sh('python3 scripts/atlas_todo.py set')).toBe('run atlas_todo.py');
  });
});
