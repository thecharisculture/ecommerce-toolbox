<div align="center">
<img alt="The Charis cultre mascot" width="200" src="https://pub-51b2c0351eb14e9d9270ebe4504f930b.r2.dev/homepage/turbo-penguin-D_xFrj3b.D_xFrj3b.png"/>
</div>

# Commerce Toolbox

Local CLI tools for checking prices and working with commerce CSVs, put together by the **The Charis Culture**.

We assembed our first tool, `percent-checker`, to catch pricing mistakes before a sale goes live. It checks Shopify product exports for discounts and margins and writes a separate report you can review before importing anything. It runs on your machine: no API credentials, no changes to your source CSV, and no connection to your live store.

## Quick start

You’ll need **Node.js 20+** and **Python 3.10+** (`python3` on your PATH). From the checkout, try an included sample without installing anything:

```bash
node bin/toolbox.mjs percent-checker sale src/commerce-data/sale-percent-check/fixtures/all-pass.input.csv 5
```

To run `toolbox` from any folder, run `npm link` once from the checkout. Then open the folder with your CSV and run:

```bash
toolbox percent-checker map sheet.csv 5
```

`npm link` points the command at your local checkout; nothing is published to npm. To remove the link, run `npm unlink -g commerce-toolbox`.

## Prepare your CSV

Our team uses Matrixify to export a focused set of Shopify variants and pricing columns. **Matrixify is recommended, not required.** The checker needs a CSV with one row per variant you intend to check: `Variant Price` and `Variant Compare At Price` for discounts, or `Variant Cost` and `Variant Price` for margin.

Don't feed it the full Shopify product export as-is. Filter to the variants you're checking, remove rows that only carry images or other non-pricing data, and map the headers if needed. You can also build the same CSV from a read-only store query using a tool you already have access to. See the [input format](src/commerce-data/sale-percent-check/README.md#input) for details.

## What `percent-checker` can check

| Example                                          | What it checks                                                        |
| ------------------------------------------------ | --------------------------------------------------------------------- |
| `toolbox percent-checker review sheet.csv`       | Reports discounts without enforcing a target and flags bad prices.    |
| `toolbox percent-checker sale sheet.csv 5`       | Each row is exactly 5% off, rounded to the cent.                      |
| `toolbox percent-checker map sheet.csv 5`        | No row is more than 5% off.                                           |
| `toolbox percent-checker min sheet.csv 20`       | Each row is at least 20% off.                                         |
| `toolbox percent-checker range sheet.csv 20 30`  | Each row is between 20% and 30% off.                                  |
| `toolbox percent-checker margin products.csv 40` | Each row has at least 40% gross margin, using variant cost and price. |

By default, the report is written next to your CSV. For example, the `map` command above writes `sheet.map-5.report.csv`. Use `--output <path>` to choose a different location. The command exits `0` if all rows pass, `1` if any are flagged (it still writes the report), and `2` for invalid arguments or file errors.

Run `toolbox percent-checker --help` for options, or see the [script reference](src/commerce-data/sale-percent-check/README.md) for CSV headers, report columns, and how to run the Python script directly. For a browser guide, open [`dashboard/index.html`](dashboard/index.html) locally.

## Develop locally

```bash
npm test
python3 tools/run_tests.py
```

See [repo conventions](docs/conventions.md) for where commands, scripts, tests, and fixtures live and how to scaffold a new tool. Use synthetic CSV fixtures; keep real store exports and reports out of Git.

GitHub Actions runs both test suites and scans the tracked snapshot with TruffleHog on pull requests and pushes to `main`. The CI scan doesn’t check earlier commits. To scan what you’ve staged **before pushing**, install TruffleHog and run this from the repo root:

```bash
(
  set -e
  snapshot=$(mktemp -d)
  trap 'rm -rf "$snapshot"' EXIT
  git checkout-index --all --prefix="$snapshot/"
  trufflehog filesystem "$snapshot" --no-update --no-verification --fail --fail-on-scan-errors
)
```

Local scan output may contain sensitive values. Don’t paste it into issues or pull requests.
