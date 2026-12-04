#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { exampleRows, flagRows, nameRows, printTo, renderHelp } from '../src/cli/help.mjs';
import { percentChecker } from '../src/cli/percent-checker.mjs';

// Each command describes itself: name, group, description, script, examples, plan.
const COMMANDS = [percentChecker];
const VERSION = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')).version;


function topLevelHelp() {
  const commandsByGroup = new Map();
  for (const { group, name, description } of COMMANDS) {
    commandsByGroup.set(group, [...(commandsByGroup.get(group) ?? []), [name, description]]);
  }
  return renderHelp([
    { title: 'USAGE', lines: ['  toolbox <command> <subcommand> [flags]'] },
    ...[...commandsByGroup].map(([group, rows]) => ({ title: group, lines: nameRows(rows) })),
    {
      title: 'FLAGS',
      lines: flagRows([
        { flag: '-h, --help', lines: ['Print help'] },
        { flag: '-V, --version', lines: ['Print version'] },
      ]),
    },
    { title: 'EXAMPLES', lines: exampleRows(COMMANDS.flatMap(({ examples }) => examples)) },
    { title: 'LEARN MORE', lines: ['  Use `toolbox <command> --help` for more information about a command.'] },
  ]);
}

function runPython(command, scriptArgs) {
  // Resolve the bundled script here; leave the caller's CSV paths relative to their terminal.
  const script = fileURLToPath(new URL(`../${command.script}`, import.meta.url));
  const { status, signal, error } = spawnSync('python3', [script, ...scriptArgs], { stdio: 'inherit' });
  if (error) {
    printTo(process.stderr, `toolbox: could not start python3: ${error.message}`);
  } else if (signal) {
    printTo(process.stderr, `toolbox: ${command.name} terminated by ${signal}`);
  }
  return status ?? 1;
}

function main([commandName, ...args]) {
  if (commandName === undefined || commandName === '--help' || commandName === '-h') {
    printTo(process.stdout, topLevelHelp());
    return 0;
  }
  if (commandName === '--version' || commandName === '-V') {
    printTo(process.stdout, `toolbox ${VERSION}`);
    return 0;
  }

  const command = COMMANDS.find(({ name }) => name === commandName);
  if (!command) {
    printTo(process.stderr, `toolbox: unknown command "${commandName}". Run toolbox --help.`);
    return 2;
  }

  const plan = command.plan(args);
  if (plan.print !== undefined) {
    printTo(plan.code === 0 ? process.stdout : process.stderr, plan.print);
    return plan.code;
  }
  return runPython(command, plan.run);
}

process.exitCode = main(process.argv.slice(2));
