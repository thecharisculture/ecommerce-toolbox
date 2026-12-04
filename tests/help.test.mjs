import assert from 'node:assert/strict';
import test from 'node:test';

import { nameRows, printTo } from '../src/cli/help.mjs';

const BOLD_USAGE = '\x1b[1mUSAGE\x1b[0m';

function fakeStream(isTTY) {
  const stream = { isTTY, written: '' };
  stream.write = (text) => { stream.written += text; };
  return stream;
}

test('section titles are bold on a terminal', () => {
  const terminal = fakeStream(true);
  printTo(terminal, 'USAGE\n  toolbox <command>\n\npercent-checker: a mistake');
  assert.equal(terminal.written, `${BOLD_USAGE}\n  toolbox <command>\n\npercent-checker: a mistake\n`);
});

test('output that is not a terminal stays plain', () => {
  const file = fakeStream(false);
  printTo(file, 'USAGE\n  toolbox <command>');
  assert.equal(file.written, 'USAGE\n  toolbox <command>\n');
});

test('NO_COLOR turns bold off even on a terminal', (t) => {
  process.env.NO_COLOR = '1';
  t.after(() => { delete process.env.NO_COLOR; });
  const terminal = fakeStream(true);
  printTo(terminal, 'USAGE');
  assert.equal(terminal.written, 'USAGE\n');
});

test('name rows line up after the longest name', () => {
  assert.deepEqual(nameRows([['map', 'A'], ['margin', 'B']]), ['  map:     A', '  margin:  B']);
});
