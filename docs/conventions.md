# Conventions

## Layout

```
bin/toolbox.mjs                   the `toolbox` command (package "bin")
src/cli/                          Node modules behind each toolbox command
src/<domain>/<script-slug>/       one folder per Python script
tests/                            Node tests for the toolbox command
dashboard/                        static guide for people (see below)
templates/script/                 scaffold used by tools/new_script.py
tools/                            repo-level helpers
docs/                             this file and other reference notes
```

- **Domains** group scripts by what they work on: `commerce-data` (product and price CSVs), with room for other domains as the toolbox grows. Add a domain folder when a second script needs one.
- **Script folders** are kebab-case and describe the job in verb or noun form: `sale-percent-check`.

## Files every script folder has

| File | Purpose |
|---|---|
| `<module>.py` | The script. Named with snake_case so Python can import it. |
| `test_<module>.py` | Tests for the calculations. Standard library `unittest`. |
| `README.md` | For agents: exact usage, arguments, output columns, statuses, exit codes, and tests. Precise over friendly. |
| `TESTS.md` | For anyone: what each test proves, in one plain sentence per test, plus the fixtures and what's not covered yet. |

Each script also has a human-readable page in the dashboard (see below).

Keep the script README, TESTS.md, and the dashboard page in sync when behavior changes. Adding, renaming, or removing a test means updating its row in TESTS.md.

## Terminology

Every script's README has a **Terms** table defining its domain words (for example, "sale percentage" or "flagged row"). Use the same words across scripts, and define each term in the script where it first matters. Common test terms:

- **Unit test:** tests one function alone.
- **Integration test:** runs the whole script as a process and checks the result.
- **Golden-file (snapshot) test:** compares output to a saved expected file.
- **Fixture:** small synthetic input kept with the tests.
- **Regression test:** guards a behavior that was already fixed.
- **Exit code:** `0` pass, `1` data problems found, `2` bad arguments.

## Code

- Python 3.10+ and the standard library only. Add a third-party dependency only with a reason written in that script's README.
- Put parsing and calculation in plain functions, and keep `main()` for argument handling and file I/O. That split is what makes the tests possible.
- Parse money with `decimal.Decimal`, never `float`.
- Exit `0` on success, `1` when the data has problems (the report is still written), `2` for bad arguments.
- Scripts never modify their input file. They write a new report.

## CSV files

- Use exact header text from the source export, not spreadsheet column letters.
- Read with `encoding='utf-8-sig'` so BOMs from Excel and Shopify exports don't break the first header.
- **Each fixture comes with its expected output.** `fixtures/<scenario>.input.csv` is the input, and `fixtures/<scenario>-<mode>.expected.csv` is the report the script should produce for that mode (for example `mixed-review` or `all-pass-percent-5`). Name scenarios by what the data contains, such as `mixed` or `all-pass`. Tests compare the real output to the expected file, so a changed report fails loudly.
- **Scripts with more than one input or output group fixtures by scenario folder.** Name inputs by their source and expected files after the output they match: `fixtures/mixed/catalog.input.csv`, `fixtures/mixed/prices.input.csv`, `fixtures/mixed/report.expected.csv`.
- **Store and client CSVs are not committed.** `.gitignore` excludes `*.csv` and `output/`. Keep sample inputs small and synthetic if a test needs one.

## Running tests

Run every script's tests from the repository root:

```bash
python3 tools/run_tests.py
```

Or run one script's tests on their own:

```bash
python3 -m unittest discover -s src/<domain>/<script-slug> -p 'test_*.py'
```

## Dashboard

`dashboard/` is a static documentation site for people, not agents. Open `dashboard/index.html` in a browser. There is no build step.

```
dashboard/index.html                          home page, lists every script
dashboard/registry.js                         categories and scripts; drives the sidebar
dashboard/pages/<domain>/<script-slug>.html   one human-readable page per script
dashboard/assets/                             shared style.css and app.js
```

- The sidebar groups scripts by their domain folder under `src/`.
- Pages are written for a non-developer: what it's for, when to use it, how to run it, how to read the output. Leave implementation details to the README.
- To add a page, copy an existing one, update `data-root` and `data-page` on `<body>`, and add an entry to `registry.js`.

## Adding a script

```bash
python3 tools/new_script.py commerce-data/<slug> "One-line purpose"
```

This creates the folder with the four standard files, filled from `templates/script/`. Then add the script to the index in the root `README.md` and give it a dashboard page.
