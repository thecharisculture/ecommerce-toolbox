import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { planPercentCheck } from '../src/cli/percent-checker.mjs';

const launcher = fileURLToPath(new URL('../bin/toolbox.mjs', import.meta.url));
const fixtures = new URL('../src/commerce-data/sale-percent-check/fixtures/', import.meta.url);

function toolbox(args, cwd) {
  const result = spawnSync(process.execPath, [launcher, ...args], { cwd, encoding: 'utf8' });
  assert.ifError(result.error);
  return result;
}

function tempFolder(t) {
  const folder = mkdtempSync(join(tmpdir(), 'percent-checker-'));
  t.after(() => rmSync(folder, { recursive: true, force: true }));
  return folder;
}

const readCsv = (path) => readFileSync(path, 'utf8').replaceAll('\r\n', '\n');
const csvRows = (path) => readCsv(path).trim().split('\n').map((line) => line.split(','));

// ---- Translating a mode into checker flags ----

test('each mode builds the matching checker flags and a default report path', () => {
  const cases = [
    [['review', 'data/sheet.csv'], ['--output', 'data/sheet.review.report.csv']],
    [['sale', 'data/sheet.csv', '5'], ['--output', 'data/sheet.sale-5.report.csv', '--percent', '5']],
    [['map', 'data/sheet.csv', '5'], ['--output', 'data/sheet.map-5.report.csv', '--max-percent', '5']],
    [['min', 'data/sheet.csv', '20'], ['--output', 'data/sheet.min-20.report.csv', '--min-percent', '20']],
    [['range', 'data/sheet.csv', '20', '30'],
      ['--output', 'data/sheet.range-20-30.report.csv', '--min-percent', '20', '--max-percent', '30']],
    [['margin', 'data/sheet.csv', '40'],
      ['--output', 'data/sheet.margin-40.report.csv', '--margin', '40']],
  ];
  for (const [argv, rest] of cases) {
    assert.deepEqual(planPercentCheck(argv), { run: ['--file', 'data/sheet.csv', ...rest] }, argv.join(' '));
  }
});

test('decimal percents are kept as typed', () => {
  assert.deepEqual(planPercentCheck(['map', 'sheet.csv', '12.5']).run,
    ['--file', 'sheet.csv', '--output', 'sheet.map-12.5.report.csv', '--max-percent', '12.5']);
});

test('--output replaces the default report path, in either form', () => {
  assert.deepEqual(planPercentCheck(['map', 'sheet.csv', '5', '--output', 'out/r.csv']).run,
    ['--file', 'sheet.csv', '--max-percent', '5', '--output', 'out/r.csv']);
  assert.deepEqual(planPercentCheck(['map', 'sheet.csv', '5', '--output=out/r.csv']).run,
    ['--file', 'sheet.csv', '--max-percent', '5', '--output=out/r.csv']);
});

test('other flags pass through after the rule', () => {
  assert.deepEqual(planPercentCheck(['sale', 'sheet.csv', '5', '--verbose', '--sale-column', 'Price']).run,
    ['--file', 'sheet.csv', '--output', 'sheet.sale-5.report.csv', '--percent', '5',
      '--verbose', '--sale-column', 'Price']);
});

// ---- Help ----

test('--help lists every mode and exits 0', () => {
  const plan = planPercentCheck(['--help']);
  assert.equal(plan.code, 0);
  for (const mode of ['review', 'sale', 'map', 'min', 'range', 'margin']) {
    assert.match(plan.print, new RegExp(`toolbox percent-checker ${mode} `), mode);
  }
});

test('no arguments prints the same help but exits 2', () => {
  const plan = planPercentCheck([]);
  assert.equal(plan.code, 2);
  assert.equal(plan.print, planPercentCheck(['--help']).print);
});

test('help for one mode shows its example', () => {
  const plan = planPercentCheck(['range', '--help']);
  assert.equal(plan.code, 0);
  assert.match(plan.print, /toolbox percent-checker range sheet\.csv 20 30/);
});

test('percent-checker help follows the sectioned layout', () => {
  const help = planPercentCheck(['--help']).print;
  const sections = ['USAGE', 'MODES', 'FLAGS', 'EXIT CODES', 'EXAMPLES', 'LEARN MORE'];
  const positions = sections.map((title) => help.search(new RegExp(`^${title}$`, 'm')));
  positions.forEach((at, i) => assert.ok(at >= 0, `missing ${sections[i]}`));
  assert.deepEqual([...positions].sort((a, b) => a - b), positions, 'sections out of order');
  for (const mode of ['review', 'sale', 'map', 'min', 'range', 'margin']) {
    assert.match(help, new RegExp(`\\n  ${mode}:\\s+\\S`), `mode row ${mode}`);
  }
  for (const flag of ['--output <PATH>', '--verbose', '--sale-column <HEADER>', '--compare-column <HEADER>', '-h, --help']) {
    assert.ok(help.includes(`\n  ${flag}\n`), `flag ${flag}`);
  }
  assert.match(help, /\n  \$ toolbox percent-checker map sheet\.csv 5\n/);
  assert.doesNotMatch(help, /\x1b\[/, 'no colour codes when not printing to a terminal');
});

test('one mode\'s help shows its usage, rule and example', () => {
  const help = planPercentCheck(['range', '--help']).print;
  assert.match(help, /USAGE\n  toolbox percent-checker range <sheet\.csv> <min> <max>\n/);
  assert.match(help, /--min-percent <min> --max-percent <max>/);
  assert.match(help, /EXAMPLES\n  \$ toolbox percent-checker range sheet\.csv 20 30/);
});

// ---- Mistakes exit 2 with a plain message ----

test('mistakes exit 2 and say what is wrong', () => {
  const cases = [
    [['bogus', 'sheet.csv'], /unknown mode "bogus"/],
    [['map'], /map needs a sheet to check/],
    [['map', '--verbose'], /map needs a sheet to check/],
    [['map', 'sheet.csv'], /map needs one percent/],
    [['map', 'sheet.csv', '5', '6'], /map needs one percent/],
    [['range', 'sheet.csv', '20'], /range needs two percents/],
    [['review', 'sheet.csv', '5'], /review takes no percent/],
    [['map', 'sheet.csv', 'abc'], /"abc" is not a percent between 0 and 100/],
    [['map', 'sheet.csv', '0'], /"0" is not a percent between 0 and 100/],
    [['map', 'sheet.csv', '100'], /"100" is not a percent between 0 and 100/],
    [['range', 'sheet.csv', '30', '20'], /first percent \(30\) can't be more than the second \(20\)/],
    [['map', 'sheet.csv', '5', '--percent', '5'], /map sets the rule itself; drop --percent/],
    [['sale', 'sheet.csv', '5', '--max-percent=5'], /sale sets the rule itself; drop --max-percent/],
  ];
  for (const [argv, message] of cases) {
    const plan = planPercentCheck(argv);
    assert.equal(plan.code, 2, argv.join(' '));
    assert.match(plan.print, message, argv.join(' '));
  }
});

test('mistakes never point at the retired sale-percent-check command', () => {
  assert.doesNotMatch(planPercentCheck(['map', 'sheet.csv', '5', '--percent', '5']).print, /sale-percent-check/);
});

test('--file gets a clear message: the sheet goes in directly', () => {
  for (const argv of [['review', '--file', 'sheet.csv'], ['map', 'sheet.csv', '5', '--file', 'other.csv'],
    ['map', '--file=sheet.csv', '5']]) {
    const plan = planPercentCheck(argv);
    assert.equal(plan.code, 2, argv.join(' '));
    assert.match(plan.print, /give the sheet directly, without --file/, argv.join(' '));
    assert.match(plan.print, /Example: toolbox percent-checker \w+ /, argv.join(' '));
  }
});

test('the modes list shows each mode\'s argument pattern', () => {
  const help = planPercentCheck(['--help']).print;
  const patterns = {
    review: '<sheet.csv>', sale: '<sheet.csv> <percent>', map: '<sheet.csv> <percent>',
    min: '<sheet.csv> <percent>', range: '<sheet.csv> <min> <max>', margin: '<sheet.csv> <percent>',
  };
  for (const [mode, pattern] of Object.entries(patterns)) {
    assert.match(help, new RegExp(`\\n  ${mode}:\\s+${pattern}\\s{2,}\\S`), mode);
  }
  assert.match(help, /range:\s+<sheet\.csv> <min> <max>\s+Every row between min% and max% off/);
});

test('a mode mistake shows that mode\'s example', () => {
  assert.match(planPercentCheck(['map', 'sheet.csv']).print,
    /Example: toolbox percent-checker map sheet\.csv 5/);
});

// ---- Whole command, run the way you would ----

test('top-level help lists percent-checker', () => {
  const result = toolbox(['--help']);
  assert.equal(result.status, 0);
  assert.match(result.stdout, /percent-checker/);
});

test('sale, map and range write the expected reports next to the sheet', (t) => {
  const cwd = tempFolder(t);
  const cases = [
    ['mixed', ['sale', 'sheet.csv', '5'], 'sheet.sale-5.report.csv', 'mixed-percent-5'],
    ['discount-limits', ['map', 'sheet.csv', '5'], 'sheet.map-5.report.csv', 'discount-limits-max-percent-5'],
    ['discount-limits', ['range', 'sheet.csv', '3', '5'], 'sheet.range-3-5.report.csv', 'discount-limits-range-3-5'],
  ];
  for (const [input, argv, report, expected] of cases) {
    copyFileSync(new URL(`${input}.input.csv`, fixtures), join(cwd, 'sheet.csv'));
    const result = toolbox(['percent-checker', ...argv], cwd);
    assert.equal(result.status, 1, result.stderr);
    assert.match(result.stdout, new RegExp(report.replaceAll('.', '\\.')));
    assert.equal(readCsv(join(cwd, report)), readCsv(new URL(`${expected}.expected.csv`, fixtures)));
  }
});

test('min flags rows discounted too little', (t) => {
  const cwd = tempFolder(t);
  copyFileSync(new URL('discount-limits.input.csv', fixtures), join(cwd, 'sheet.csv'));
  const result = toolbox(['percent-checker', 'min', 'sheet.csv', '3'], cwd);
  assert.equal(result.status, 1, result.stderr);
  const [header, ...rows] = csvRows(join(cwd, 'sheet.min-3.report.csv'));
  assert.ok(header.includes('Maximum Price'));
  const blueCap = rows.find((row) => row[1] === 'Blue Cap');
  assert.equal(blueCap.at(-1), 'Less than 3% off');
});

test('margin compares Variant Cost to Variant Price', (t) => {
  const cwd = tempFolder(t);
  writeFileSync(join(cwd, 'products.csv'),
    'Title,Variant Cost,Variant Price\nHigh Margin,50.00,100.00\nLow Margin,70.00,100.00\n');
  const result = toolbox(['percent-checker', 'margin', 'products.csv', '40'], cwd);
  assert.equal(result.status, 1, result.stderr);
  const [, high, low] = csvRows(join(cwd, 'products.margin-40.report.csv'));
  assert.equal(high.at(-1), 'OK');                // 50% margin
  assert.equal(low.at(-1), 'Margin below 40%');   // 30% margin
});

test('review on a clean sheet exits 0', (t) => {
  const cwd = tempFolder(t);
  copyFileSync(new URL('all-pass.input.csv', fixtures), join(cwd, 'sheet.csv'));
  const result = toolbox(['percent-checker', 'review', 'sheet.csv'], cwd);
  assert.equal(result.status, 0, result.stderr);
  assert.equal(readCsv(join(cwd, 'sheet.review.report.csv')),
    readCsv(new URL('all-pass-review.expected.csv', fixtures)));
});

test('inherited property names are not modes', (t) => {
  const cwd = tempFolder(t);
  for (const mode of ['toString', 'constructor', '__proto__']) {
    const result = toolbox(['percent-checker', mode, 'sheet.csv'], cwd);
    assert.equal(result.status, 2, result.stderr);
    assert.ok(result.stderr.includes(`unknown mode "${mode}"`));
    assert.doesNotMatch(result.stderr, /TypeError/);
    const help = toolbox(['percent-checker', mode, '--help'], cwd);
    assert.equal(help.status, 0, help.stderr);
    assert.match(help.stdout, /^MODES$/m);
  }
});

test('missing input exits 2 with a clear filename and no traceback', (t) => {
  const result = toolbox(['percent-checker', 'review', 'missing.csv'], tempFolder(t));
  assert.equal(result.status, 2, result.stderr);
  assert.match(result.stderr, /error: .*missing\.csv/);
  assert.doesNotMatch(result.stderr, /Traceback/);
});

test('mistakes exit 2 from the command line without running Python', (t) => {
  const cwd = tempFolder(t);
  const result = toolbox(['percent-checker', 'map', 'sheet.csv'], cwd);
  assert.equal(result.status, 2);
  assert.match(result.stderr, /map needs one percent/);
});
