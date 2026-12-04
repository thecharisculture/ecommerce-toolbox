// Help-screen layout shared by every toolbox command:
// UPPERCASE section titles, "name:" rows, indented flag descriptions, "$ " examples.

const INDENT = '  ';
const DESCRIPTION_INDENT = ' '.repeat(10);
export const COLUMN_GAP = 2;
// Section titles are the only unindented, all-caps lines a help screen contains.
const SECTION_TITLE = /^[A-Z][A-Z ]*$/gm;


export function renderHelp(sections) {
  return sections.map(({ title, lines }) => [title, ...lines].join('\n')).join('\n\n');
}

export function nameRows(rows) {
  const labelWidth = Math.max(...rows.map(([name]) => name.length)) + ':'.length + COLUMN_GAP;
  return rows.map(([name, description]) => `${INDENT}${`${name}:`.padEnd(labelWidth)}${description}`);
}

export function flagRows(flags) {
  return flags.flatMap(({ flag, lines }, index) => [
    ...(index > 0 ? [''] : []),
    `${INDENT}${flag}`,
    ...lines.map((line) => `${DESCRIPTION_INDENT}${line}`),
  ]);
}

export function exampleRows(commands) {
  return commands.map((command) => `${INDENT}$ ${command}`);
}

export function printTo(stream, text) {
  stream.write(`${isStyledTerminal(stream) ? boldSectionTitles(text) : text}\n`);
}


function isStyledTerminal(stream) {
  return Boolean(stream.isTTY) && !process.env.NO_COLOR;
}

function boldSectionTitles(text) {
  return text.replace(SECTION_TITLE, (title) => `\x1b[1m${title}\x1b[0m`);
}
