import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const launcher = fileURLToPath(new URL('../toolbox.mjs', import.meta.url));
const fixtures = new URL('../scripts/commerce-data/sale-percent-check/fixtures/', import.meta.url);
const packageVersion = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')).version;

function run(args, cwd) {
  const result = spawnSync(process.execPath, [launcher, ...args], { cwd, encoding: 'utf8' });
  assert.ifError(result.error);
  return result;
}

test('top-level help lists percent-checker only', () => {
  const result = run(['--help']);
  assert.equal(result.status, 0);
  assert.match(result.stdout, /percent-checker/);
  assert.doesNotMatch(result.stdout, /sale-percent-check/);
});

test('top-level help follows the sectioned layout', () => {
  const { stdout } = run(['--help']);
  for (const title of ['USAGE', 'COMMERCE DATA COMMANDS', 'FLAGS', 'EXAMPLES', 'LEARN MORE']) {
    assert.match(stdout, new RegExp(`^${title}$`, 'm'), title);
  }
  assert.match(stdout, /^  percent-checker:\s+\S/m);
  assert.match(stdout, /^  -h, --help$/m);
  assert.match(stdout, /^  -V, --version$/m);
  assert.match(stdout, /^  \$ toolbox percent-checker map sheet\.csv 5$/m);
  assert.match(stdout, /Use `toolbox <command> --help`/);
  assert.doesNotMatch(stdout, /\x1b\[/);
});

test('--version and -V print the package version and exit 0', () => {
  for (const flag of ['--version', '-V']) {
    const result = run([flag]);
    assert.equal(result.status, 0, flag);
    assert.equal(result.stdout.trim(), `toolbox ${packageVersion}`, flag);
  }
});

test('unknown commands exit 2, including the retired sale-percent-check', () => {
  for (const command of ['not-a-command', 'sale-percent-check']) {
    const result = run([command]);
    assert.equal(result.status, 2, command);
    assert.match(result.stderr, /unknown command/, command);
  }
});

test('forwards exit codes and keeps CSV paths (with spaces) relative to the caller', (t) => {
  const cwd = mkdtempSync(join(tmpdir(), 'toolbox-test-'));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const readCsv = (path) => readFileSync(path, 'utf8').replaceAll('\r\n', '\n');

  for (const [fixture, expectedStatus] of [['all-pass', 0], ['mixed', 1]]) {
    copyFileSync(new URL(`${fixture}.input.csv`, fixtures), join(cwd, 'sale input.csv'));
    const result = run(['percent-checker', 'sale', 'sale input.csv', '5', '--output', 'sale report.csv'], cwd);
    assert.equal(result.status, expectedStatus, result.stderr);
    assert.equal(readCsv(join(cwd, 'sale report.csv')), readCsv(new URL(`${fixture}-percent-5.expected.csv`, fixtures)));
  }
});
