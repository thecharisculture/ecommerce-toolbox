// Plain-language modes for the sale percent checker.
// Each mode turns into check_sale_percent.py flags; the Python script does all the checking.
import { dirname, join, parse } from 'node:path';

import { COLUMN_GAP, exampleRows, flagRows, nameRows, renderHelp } from './help.mjs';

const MODES = {
  review: {
    percents: [],
    example: 'sheet.csv',
    summary: "Report each row's discount; flag only bad prices",
    rule: () => [],
  },
  sale: {
    percents: ['percent'],
    example: 'sheet.csv 5',
    summary: 'Every row exactly X% off',
    rule: ([percent]) => ['--percent', percent],
  },
  map: {
    percents: ['percent'],
    example: 'sheet.csv 5',
    summary: 'No row more than X% off (MAP)',
    rule: ([percent]) => ['--max-percent', percent],
  },
  min: {
    percents: ['percent'],
    example: 'sheet.csv 20',
    summary: 'Every row at least X% off',
    rule: ([percent]) => ['--min-percent', percent],
  },
  range: {
    percents: ['min', 'max'],
    example: 'sheet.csv 20 30',
    summary: 'Every row between min% and max% off',
    rule: ([min, max]) => ['--min-percent', min, '--max-percent', max],
  },
  margin: {
    percents: ['percent'],
    example: 'products.csv 40',
    summary: 'Margin of at least X% (Variant Cost vs Variant Price)',
    rule: ([percent]) => ['--margin', percent],
  },
};

// The mode chooses these, so typing them as well would contradict it.
const RULE_FLAGS = ['--percent', '--min-percent', '--max-percent', '--margin'];

const PERCENT_CHECKER_HELP = renderHelp([
  { title: 'USAGE', lines: ['  toolbox percent-checker <mode> <sheet.csv> [percent...] [flags]'] },
  { title: 'MODES', lines: nameRows(modeRows()) },
  {
    title: 'FLAGS',
    lines: flagRows([
      { flag: '--output <PATH>', lines: ['Where to save the report',
        '[default: next to the sheet, named after the mode, e.g. sheet.map-5.report.csv]'] },
      { flag: '--verbose', lines: ['Print run details and a count of each problem found'] },
      { flag: '--sale-column <HEADER>', lines: ['Sale price column header',
        '[default: Variant Price; margin: Variant Cost]'] },
      { flag: '--compare-column <HEADER>', lines: ['Compare-at price column header',
        '[default: Variant Compare At Price; margin: Variant Price]'] },
      { flag: '-h, --help', lines: ['Print help'] },
    ]),
  },
  {
    title: 'EXIT CODES',
    lines: nameRows([['0', 'Every row OK'], ['1', 'Rows flagged (report still written)'], ['2', 'Bad command or file error']]),
  },
  {
    title: 'EXAMPLES',
    lines: exampleRows(Object.entries(MODES).map(([mode, { example }]) => `toolbox percent-checker ${mode} ${example}`)),
  },
  { title: 'LEARN MORE', lines: ['  Use `toolbox percent-checker <mode> --help` for more information about a mode.'] },
]);

export const percentChecker = {
  name: 'percent-checker',
  group: 'COMMERCE DATA COMMANDS',
  description: "Check a sheet's discounts: review, sale, map, min, range, margin",
  script: 'scripts/commerce-data/sale-percent-check/check_sale_percent.py',
  examples: ['toolbox percent-checker map sheet.csv 5', 'toolbox percent-checker sale sheet.csv 5'],
  plan: planPercentCheck,
};


/**
 * Turn percent-checker arguments into a plan:
 *   { run: [...checkerFlags] }  run check_sale_percent.py with these flags
 *   { print: text, code }       print text and exit with code (help or a mistake)
 */
export function planPercentCheck(argv) {
  const [mode, sheet, ...rest] = argv;
  if (mode === undefined) return { print: PERCENT_CHECKER_HELP, code: 2 };
  if (argv.includes('--help') || argv.includes('-h')) return helpFor(mode);

  const { percents, passThrough } = splitArguments(rest);
  return findMistake(mode, sheet, percents, passThrough)
    ?? { run: buildCheckerFlags(mode, sheet, percents, passThrough) };
}

function modeRows() {
  const patterns = Object.values(MODES).map(({ percents }) => argumentPattern(percents));
  const patternWidth = Math.max(...patterns.map((pattern) => pattern.length)) + COLUMN_GAP;
  return Object.entries(MODES).map(([mode, { summary }], index) =>
    [mode, `${patterns[index].padEnd(patternWidth)}${summary}`]);
}

function argumentPattern(percents) {
  return ['<sheet.csv>', ...percents.map((name) => `<${name}>`)].join(' ');
}

function helpFor(mode) {
  return { print: Object.hasOwn(MODES, mode) ? modeHelp(mode) : PERCENT_CHECKER_HELP, code: 0 };
}

function splitArguments(rest) {
  const firstFlag = rest.findIndex((arg) => arg.startsWith('--'));
  if (firstFlag === -1) return { percents: rest, passThrough: [] };
  return { percents: rest.slice(0, firstFlag), passThrough: rest.slice(firstFlag) };
}

function findMistake(mode, sheet, percents, passThrough) {
  if (!Object.hasOwn(MODES, mode)) {
    return mistake(`unknown mode "${mode}". Modes: ${Object.keys(MODES).join(', ')}.`);
  }
  if ([sheet, ...passThrough].some((arg) => arg !== undefined && flagName(arg) === '--file')) {
    return mistake('give the sheet directly, without --file.', mode);
  }
  if (sheet === undefined || sheet.startsWith('--')) {
    return mistake(`${mode} needs a sheet to check.`, mode);
  }
  const expectedCount = MODES[mode].percents.length;
  if (percents.length !== expectedCount) {
    return mistake(`${mode} ${percentCountPhrase(expectedCount)}.`, mode);
  }
  const notAPercent = percents.find((text) => !isPercent(text));
  if (notAPercent !== undefined) {
    return mistake(`${mode}: "${notAPercent}" is not a percent between 0 and 100.`, mode);
  }
  if (!isLowToHigh(percents)) {
    return mistake(`${mode}: the first percent (${percents[0]}) can't be more than the second (${percents[1]}).`, mode);
  }
  const typedRuleFlag = passThrough.map(flagName).find((name) => RULE_FLAGS.includes(name));
  if (typedRuleFlag !== undefined) {
    return mistake(`${mode} sets the rule itself; drop ${typedRuleFlag}.`, mode);
  }
  return undefined;
}

function buildCheckerFlags(mode, sheet, percents, passThrough) {
  const hasOutput = passThrough.some((arg) => flagName(arg) === '--output');
  const output = hasOutput ? [] : ['--output', defaultReportPath(sheet, mode, percents)];
  return ['--file', sheet, ...output, ...MODES[mode].rule(percents), ...passThrough];
}

function defaultReportPath(sheet, mode, percents) {
  const label = [mode, ...percents].join('-');
  return join(dirname(sheet), `${parse(sheet).name}.${label}.report.csv`);
}

function flagName(arg) {
  return arg.split('=')[0];
}

function isPercent(text) {
  return /^\d+(\.\d+)?$/.test(text) && Number(text) > 0 && Number(text) < 100;
}

function isLowToHigh(percents) {
  return percents.every((percent, index) => index === 0 || Number(percents[index - 1]) <= Number(percent));
}

function percentCountPhrase(count) {
  if (count === 0) return 'takes no percent';
  if (count === 1) return 'needs one percent';
  return 'needs two percents (min, then max)';
}

function modeHelp(mode) {
  const { percents, example, summary, rule } = MODES[mode];
  const ruleFlags = rule(percents.map((name) => `<${name}>`)).join(' ');
  return renderHelp([
    { title: 'USAGE', lines: [`  toolbox percent-checker ${mode} ${argumentPattern(percents)}`] },
    { title: 'ABOUT', lines: [`  ${summary}.`, `  Runs the checker with ${ruleFlags || 'no rule flags'}.`] },
    { title: 'EXAMPLES', lines: exampleRows([`toolbox percent-checker ${mode} ${example}`]) },
  ]);
}

function mistake(message, mode) {
  const lines = [`percent-checker: ${message}`];
  if (mode) lines.push(`  Example: toolbox percent-checker ${mode} ${MODES[mode].example}`);
  lines.push('  Run toolbox percent-checker --help for every mode.');
  return { print: lines.join('\n'), code: 2 };
}
