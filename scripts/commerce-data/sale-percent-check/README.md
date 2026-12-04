# Sale percent check

Validates a sale file before it is pushed to the store. Reads a pricing CSV one row at a time and writes a report CSV showing, for each row, the sale price, the compare-at price, the calculated discount, and a status. It never modifies the input file.

With `--margin`, it checks profit instead of discount: cost against price, in cost-and-price wording.

With `--percent`, it also checks each row against an exact target discount. With `--min-percent` and/or `--max-percent`, it checks each row against a discount range instead. `--max-percent` alone is a MAP-style check: no row may be discounted deeper than X%.

## Input

Use a comma-separated CSV with a header row and one data row per variant you want to check. Include the variants you intend to put on sale, even if a price is missing and you want the checker to flag it.

| Check | Required headers | Meaning |
|---|---|---|
| Discount | `Variant Price`, `Variant Compare At Price` | The selling price you want to check and its compare-at price. |
| Margin | `Variant Cost`, `Variant Price` | The unit cost and selling price. |

`ID`, `Title`, `Variant ID`, and `Variant SKU` are optional and copied into the report when present. Each required header must appear exactly once. If your CSV uses different names, pass the exact headers with `--sale-column` and `--compare-column`. In margin mode those flags refer to cost and selling price, respectively.

- **Matrixify (our workflow):** Export the relevant Shopify variants with the pricing columns above. If you're checking an upcoming sale, make sure the CSV contains the prices you plan to use, not just the prices that are live today.
- **Native Shopify export:** Don't use a full catalog export as-is. Keep only the variants you're checking, remove image-only and other non-pricing rows, and rename or map the price headers as needed. The checker evaluates every row you give it; it does not identify sale variants or skip extra rows for you.
- **Your own CSV:** You can build the same file from a spreadsheet or a read-only store query using an authorized tool, such as a Shopify-connected MCP tool. Flatten the results to one row per variant and use the headers above. The checker itself never queries Shopify.

## Shortcut

`toolbox percent-checker <mode> <sheet> [percent...]` runs this script with plain-language modes: `review`, `sale`, `map`, `min`, `range`, `margin`. It builds the flags below and names the report after the mode. Full table: [root README](../../../README.md#what-percent-checker-can-check).

## Requirements

Python 3.10+, standard library only. No install step.

## Usage

Run from the repository root:

```bash
python3 scripts/commerce-data/sale-percent-check/check_sale_percent.py \
  --file path/to/prices.csv \
  --output path/to/report.csv \
  --percent 5
```

| Flag | Required | Meaning |
|---|---|---|
| `--file` | yes | Input CSV path |
| `--output` | no | Report path. Default: `sale-percent-report.csv` in the current directory. The folder is created if missing. |
| `--sale-column` | no | Sale price column header. Default: `Variant Price` |
| `--compare-column` | no | Compare-at price column header. Default: `Variant Compare At Price` |
| `--percent` | no | Target discount, greater than 0 and less than 100. Each row must sell at exactly this percent below compare-at, rounded to the cent. Adds two columns and flags mismatches. |
| `--min-percent` | no | Smallest allowed discount, greater than 0 and less than 100. A row is flagged if its sale price is above compare-at × (100 − X) ÷ 100, rounded half-up to the cent. Adds `Maximum Price` and `Within Min`. |
| `--max-percent` | no | Largest allowed discount (MAP-style), greater than 0 and less than 100. A row is flagged if its sale price is below compare-at × (100 − X) ÷ 100, rounded half-up to the cent. Adds `Minimum Price` and `Within Max`. |
| `--margin` | no | Smallest allowed margin, greater than 0 and less than 100. Compares `Variant Cost` (as the sale column) to `Variant Price` (as the compare-at column) and flags rows whose margin is below X. Rewords the report (see Margin mode). Cannot be combined with `--percent`, `--min-percent` or `--max-percent` (exit 2). |
| `--verbose` | no | Prints run details to stderr: input, output, mode, row counts, a count per status, and what the exit code means. |
| `--demo` | no | Shows a fixed 5-second progress bar before the run. For demos only; it does no real work. |

Stdout always carries just the one summary line. Verbose details and the progress bar go to stderr, so scripts that read stdout aren't affected.

`--percent` cannot be combined with `--min-percent` or `--max-percent` (exit 2). `--min-percent` and `--max-percent` can be used together; `--min-percent` greater than `--max-percent` is exit 2.

## Output

One row per input row, with these columns:

- `CSV Row`: row number in the source file (header is row 1)
- `ID`, `Title`, `Variant ID`, `Variant SKU`: copied only when those headers exist
- `Sale Price`, `Compare At Price`: the raw input text
- `Sale Percentage (%)`: calculated discount, rounded to four decimals; blank if invalid
- `Target Sale Price`, `Matches Target`: only with `--percent`. The sale price the target implies (compare-at × (100 − X) ÷ 100, rounded half-up to the cent), and `Yes` or `No` depending on whether the row's sale price equals it.
- `Maximum Price`, `Within Min`: only with `--min-percent`. The highest sale price that is still at least X% off, and `Yes` or `No`.
- `Minimum Price`, `Within Max`: only with `--max-percent`. The lowest sale price that is at most X% off (the MAP floor), and `Yes` or `No`. With both limits, the min columns come first.
- `Status`: `OK`, or the reason the row is flagged. Flagged reasons are: `Missing sale price` or `Missing compare-at price` (a blank cell), `Compare-at price is 0.00 (treated as missing)`, `Sale price is 0.00`, `Invalid price` (text that isn't a number), `Sale price is above compare-at`, `Not X% off` when a row misses the target, or `Less than X% off` / `More than X% off` when a row is outside the limits.

Flagged rows stay in the report with an explanation.

## Row statuses

Every row gets exactly one status. `OK` means the row passed. Any other value means the row is flagged and the run exits with code 1.

| Status | When it shows |
|---|---|
| `OK` | Both prices are present, numeric, and above zero, and the sale price is not above compare-at. With `--percent`, the sale price also matches the target. |
| `Missing sale price` | The sale cell is blank or only whitespace. |
| `Missing compare-at price` | The compare-at cell is blank or only whitespace. |
| `Compare-at price is 0.00 (treated as missing)` | The compare-at price is zero. Some exports write 0.00 for "no compare-at price." |
| `Sale price is 0.00` | The sale price is zero. Usually a data error. |
| `Invalid price` | A price cell holds text that isn't a number, such as `abc`. |
| `Prices must be finite and nonnegative` | A price is negative, `NaN`, or infinite. |
| `Sale price is above compare-at` | The sale price is higher than the compare-at price, so the row isn't on sale. The percentage is still shown (negative). Checked in both modes, before the target check. |
| `Not X% off` | Both prices are valid, but the sale price doesn't equal the target. Only appears with `--percent X`, and X is your value (for example `Not 10% off`). |
| `Less than X% off` | Only with `--min-percent X`. The sale price is above the maximum price. |
| `More than X% off` | Only with `--max-percent X`. The sale price is below the minimum price (a MAP violation when X is the MAP percent). |
| `Compare-at price must be greater than zero` | Not reachable from the CLI. It's a guard inside `sale_percent()`, and the zero compare-at check above catches the case first. |

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Every row is OK |
| `1` | At least one row flagged. The report is still written. |
| `2` | Bad arguments or an input/output file error |

## Formula

**Sale percentage = (compare-at price − sale price) ÷ compare-at price × 100**

Example: ($893.00 − $848.35) ÷ $893.00 × 100 = 5.0000%

- A negative result means the sale price is above compare-at. That row is flagged.
- A compare-at price of zero is a flagged row.
- Prices are parsed as decimals and never rounded. Only the reported percentage is rounded.
- Prices may include a leading `$` and thousands commas (`$1,234.56`).

**Target check (`--percent X`):** target = compare-at × (100 − X) ÷ 100, rounded half-up to the cent. A row matches only if its sale price equals the target exactly. Example: $4.42 at 5% off gives $4.199, which rounds to a target of $4.20.

**Limit checks (`--min-percent`, `--max-percent`):** each limit price uses the same formula and rounding as the target. `--max-percent X` requires sale ≥ that price; `--min-percent X` requires sale ≤ it. So a row that passes `--percent X` always passes both limits at X. Example with `--max-percent 5`: $4.20 on $4.42 is 4.9774% off and passes; $4.19 is 5.2036% off and is flagged `More than 5% off`.

**Margin mode (`--margin X`):** the same formula with cost in place of sale price and price in place of compare-at: margin = (price − cost) ÷ price × 100. It runs as `--min-percent X`, so the highest allowed cost is price × (100 − X) ÷ 100, rounded half-up to the cent. Example: 40% on $4.42 gives a maximum cost of $2.652 → $2.65. Column defaults become `Variant Cost` and `Variant Price`; `--sale-column` / `--compare-column` still override them.

The report is reworded so it reads as cost and price:

| Discount wording | Margin wording |
|---|---|
| `Sale Price`, `Compare At Price`, `Sale Percentage (%)` | `Cost`, `Price`, `Margin (%)` |
| `Maximum Price`, `Within Min` | `Maximum Cost`, `Meets Margin` |
| `Less than X% off` | `Margin below X%` |
| `Sale price is above compare-at` | `Price below cost` |
| `Missing sale price` / `Missing compare-at price` | `Missing cost` / `Missing price` |
| `Sale price is 0.00` | `Cost is 0.00` |
| `Compare-at price is 0.00 (treated as missing)` | `Price is 0.00 (treated as missing)` |

## Sample runs

Against the synthetic mixed fixture (`fixtures/mixed.input.csv`). Output folders are created as needed and git-ignored.

**Without `--percent`:**

```bash
python3 scripts/commerce-data/sale-percent-check/check_sale_percent.py \
  --file scripts/commerce-data/sale-percent-check/fixtures/mixed.input.csv \
  --output output/fixture-report.csv
```

```
output/fixture-report.csv: 6 rows, 2 OK, 4 flagged
```

Exit code: `1` (four rows are flagged on purpose). Report:

```
CSV Row,Title,Variant SKU,Sale Price,Compare At Price,Sale Percentage (%),Status
2,Gold Ring,RNG-S,95.00,100.00,5.0000,OK
3,Black Tee,TEE-BK-M,848.35,893.00,5.0000,OK
4,Grey Hoodie,HOD-GR-L,105.00,100.00,-5.0000,Sale price is above compare-at
5,Blank Mug,MUG-01,25.00,,,Missing compare-at price
6,Canvas Bag,BAG-01,20.00,0.00,,Compare-at price is 0.00 (treated as missing)
7,Natural Tote,TOTE-01,,30.00,,Missing sale price
```

**With `--percent 5`:**

```bash
python3 scripts/commerce-data/sale-percent-check/check_sale_percent.py \
  --file scripts/commerce-data/sale-percent-check/fixtures/mixed.input.csv \
  --output output/fixture-report-5.csv \
  --percent 5
```

```
output/fixture-report-5.csv: 6 rows, 2 OK, 4 flagged
```

Exit code: `1`. The hoodie is priced above compare-at, so it is flagged before the target check runs. Report:

```
CSV Row,Title,Variant SKU,Sale Price,Compare At Price,Sale Percentage (%),Target Sale Price,Matches Target,Status
2,Gold Ring,RNG-S,95.00,100.00,5.0000,95.00,Yes,OK
3,Black Tee,TEE-BK-M,848.35,893.00,5.0000,848.35,Yes,OK
4,Grey Hoodie,HOD-GR-L,105.00,100.00,-5.0000,,,Sale price is above compare-at
5,Blank Mug,MUG-01,25.00,,,,,Missing compare-at price
6,Canvas Bag,BAG-01,20.00,0.00,,,,Compare-at price is 0.00 (treated as missing)
7,Natural Tote,TOTE-01,,30.00,,,,Missing sale price
```

## Terms

| Term | Meaning in this script |
|---|---|
| Sale price | The price the customer pays (Shopify `Variant Price`). |
| Compare-at price | The original or "was" price shown struck through (Shopify `Variant Compare At Price`). |
| Sale percentage | The discount: (compare-at − sale) ÷ compare-at × 100. A negative value means the sale price is above compare-at, which is flagged. |
| Report | The output CSV: one row per input row, with the calculated values and a status. |
| Validation | The checks each row must pass before its percentage counts as OK, such as both prices being present and numeric. |
| Flagged row | Any row whose status is not OK. Flagged rows stay in the report with the reason. |
| Review report | The default mode (no `--percent`). It calculates and validates, but does not judge whether a discount is correct. |
| Rule check | The `--percent` mode. Each row must match a target rule (sale price exactly X% below compare-at, rounded to the cent). |
| Limit check | The `--min-percent` / `--max-percent` mode. Each row's discount must fall inside the range given. |
| Margin | Share of the price you keep: (price − cost) ÷ price. Checked with `--margin`. Not markup, which divides by cost. |
| MAP | Minimum advertised price. For this store, a flat percent off retail per vendor, checked with `--max-percent`. Products with no MAP or a custom MAP are left out of the input. |
| Target sale price | The sale price the rule implies: compare-at × (100 − X) ÷ 100, rounded half-up to the cent. |
| Exit code | `0` when every row is OK, `1` when any row is flagged, `2` for bad arguments or a file error. Pipelines read this as pass or fail. |
| Fixture | Small, synthetic input CSV kept with the tests. |
| Expected file | The report a fixture should produce, used by the golden-file test. |

## Tests

```bash
python3 -m unittest discover -s scripts/commerce-data/sale-percent-check -p 'test_*.py'
```

What each test proves: [TESTS.md](TESTS.md).

Golden-file tests compare each run to an expected report. Each pair is named by input and mode:

| Input | Mode | Expected file | Exit code |
|---|---|---|---|
| `fixtures/mixed.input.csv` | review | `fixtures/mixed-review.expected.csv` | 1 (flagged rows) |
| `fixtures/mixed.input.csv` | `--percent 5` | `fixtures/mixed-percent-5.expected.csv` | 1 (flagged rows) |
| `fixtures/all-pass.input.csv` | review | `fixtures/all-pass-review.expected.csv` | 0 (all OK) |
| `fixtures/all-pass.input.csv` | `--percent 5` | `fixtures/all-pass-percent-5.expected.csv` | 0 (all OK) |
| `fixtures/discount-limits.input.csv` | `--max-percent 5` | `fixtures/discount-limits-max-percent-5.expected.csv` | 1 (flagged rows) |
| `fixtures/margin.input.csv` | `--margin 40` | `fixtures/margin-40.expected.csv` | 1 (flagged rows) |
| `fixtures/discount-limits.input.csv` | `--min-percent 3 --max-percent 5` | `fixtures/discount-limits-range-3-5.expected.csv` | 1 (flagged rows) |

Exit code 2 (bad arguments or file errors) is checked by the command-line tests, not by a golden file.

## Notes

An earlier run on a hotfix export produced 1,114 calculated rows with zero invalid prices, with discounts between 4.9774% and 5.0699%. That input and report are not in this repository. The result checks the arithmetic in a file. It does not check live Shopify prices.
