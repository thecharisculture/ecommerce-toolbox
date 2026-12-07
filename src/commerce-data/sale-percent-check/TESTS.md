# Sale Percent Check tests

These tests show what the script promises. If a change breaks a promise, a test fails and names it.

**Run them** from the repository root:

```bash
python3 -m unittest discover -s src/commerce-data/sale-percent-check -p 'test_*.py'
```

Run all Python suites with `python3 tools/run_tests.py` and the Node CLI suite with `npm test`.

Test code: [test_check_sale_percent.py](test_check_sale_percent.py). Test terms (unit, golden file, fixture): [repo conventions](../../../docs/conventions.md#terminology).

## Test data (fixtures)

Golden tests compare every CSV cell, check that the report has one row per input record, verify summary counts and exit codes, and confirm the input is unchanged. Expected flagged rows are a passing test, not a failure.

| Input | Mode | Expected file | Exit code |
|---|---|---|---|
| `mixed.input.csv` | review | `mixed-review.expected.csv` | `1` (flagged rows) |
| `mixed.input.csv` | `--percent 5` | `mixed-percent-5.expected.csv` | `1` |
| `all-pass.input.csv` | review | `all-pass-review.expected.csv` | `0` |
| `all-pass.input.csv` | `--percent 5` | `all-pass-percent-5.expected.csv` | `0` |
| `discount-limits.input.csv` | `--max-percent 5` | `discount-limits-max-percent-5.expected.csv` | `1` |
| `discount-limits.input.csv` | `--min-percent 3 --max-percent 5` | `discount-limits-range-3-5.expected.csv` | `1` |
| `margin.input.csv` | `--margin 40` | `margin-40.expected.csv` | `1` |

What `mixed` contains:

| Row | Sale / Compare-at | What it exercises |
|---|---|---|
| Gold Ring | 95.00 / 100.00 | Exactly 5% off: OK |
| Black Tee | 848.35 / 893.00 | 5% off with real-world cents: OK |
| Grey Hoodie | 105.00 / 100.00 | Sale above compare-at: flagged, `-5.0000` |
| Blank Mug | 25.00 / blank | Missing compare-at price |
| Canvas Bag | 20.00 / 0.00 | Compare-at of 0.00 treated as missing |
| Natural Tote | blank / 30.00 | Missing sale price |

`all-pass` holds only the two OK rows.

What `discount-limits` contains:

| Row | Sale / Compare-at | Discount | `--max-percent 5` | `--min-percent 3 --max-percent 5` |
|---|---|---|---|---|
| Gold Ring | 95.00 / 100.00 | 5% | OK (exactly at the floor) | OK |
| Black Tee | 97.00 / 100.00 | 3% | OK (shallower is fine) | OK (exactly at the minimum) |
| Blue Cap | 100.00 / 100.00 | 0% | OK | `Less than 3% off` |
| Green Scarf | 94.99 / 100.00 | 5.01% | `More than 5% off` (one cent under) | `More than 5% off` |
| Small Pin | 4.20 / 4.42 | 4.9774% | OK (floor 4.199 rounds to 4.20) | OK |
| Tiny Pin | 4.19 / 4.42 | 5.2036% | `More than 5% off` | `More than 5% off` |
| Grey Hoodie | 105.00 / 100.00 | −5% | `Sale price is above compare-at` | same |

## Reading prices: `PriceTests`

| Test | What it proves |
|---|---|
| `test_plain_decimal` | `12.50` reads as 12.50. |
| `test_currency_with_commas_and_whitespace` | ` $1,234.56 ` reads as 1234.56. |
| `test_invalid_comma_grouping_is_rejected` | Malformed grouping like `12,50` isn't silently read as 1250. |
| `test_negative_is_rejected` | `-1.00` is rejected. |
| `test_non_finite_is_rejected` | `NaN` is rejected. |
| `test_text_is_invalid_operation` | `abc` is rejected. |

## The discount formula: `SalePercentTests`

| Test | What it proves |
|---|---|
| `test_documented_example` | 848.35 off 893.00 is `5.0000`%, the README example. |
| `test_sale_above_compare_is_negative` | 105.00 vs 100.00 gives `-5.0000`. |
| `test_equal_prices_are_zero` | Equal prices give `0.0000`. |
| `test_rounds_fourth_decimal_half_up_at_a_tie` | 0.00005% rounds to 0.0001%. |

## Blank and zero prices: `PriceValidationTests`

| Test | What it proves |
|---|---|
| `test_missing_and_zero_prices` | Blank, whitespace-only and zero prices get the expected missing or zero status, including precedence when both prices have problems. |
| `test_prices_are_not_rounded` | Input prices keep their original precision. |

## Target discount: `TargetTests`

| Test | What it proves |
|---|---|
| `test_exact_target` | 5% off 100.00 is 95.00. |
| `test_rounds_half_up_to_cent` | 5% off 4.30 gives 4.085, a tie that rounds up to 4.09. |
| `test_percent_must_be_between_zero_and_hundred` | `--percent` rejects 0, 100, negatives, `NaN` and text; accepts 12.5. |

What `margin` contains (cost / price, checked at 40%):

| Row | Cost / Price | Margin | Result |
|---|---|---|---|
| High Margin | 50.00 / 100.00 | 50% | OK |
| At Line | 60.00 / 100.00 | 40% | OK (exactly at the line) |
| Low Margin | 70.00 / 100.00 | 30% | `Margin below 40%` |
| Small Pin | 2.65 / 4.42 | 40.0452% | OK (max cost 2.652 rounds to 2.65) |
| Tiny Pin | 2.66 / 4.42 | 39.8190% | `Margin below 40%` |
| Below Cost | 105.00 / 100.00 | −5% | `Price below cost` |
| No Cost | blank / 100.00 | | `Missing cost` |
| Zero Price | 50.00 / 0.00 | | `Price is 0.00 (treated as missing)` |

## Discount limits: `DiscountLimitTests`

| Test | What it proves |
|---|---|
| `test_max_percent_allows_a_smaller_discount` | 3% off passes a 5% maximum. |
| `test_max_percent_flags_one_cent_too_deep` | 94.99 on 100.00 fails a 5% maximum as `More than 5% off`. |
| `test_min_percent_flags_too_small_a_discount` | 0% off fails a 3% minimum as `Less than 3% off`. |
| `test_limit_prices_round_like_percent` | Limit prices round to the cent like `--percent`, so exactly X% off passes both limits at X. |

## Margin wording: `MarginWordingTests`

| Test | What it proves |
|---|---|
| `test_statuses_read_as_cost_and_price` | Every discount status has its margin wording (`Price below cost`, `Margin below 40%`, ...); unrelated statuses are unchanged. |
| `test_headers_read_as_cost_and_price` | Report headers become `Cost`, `Price`, `Margin (%)`, `Maximum Cost`, `Meets Margin`. |

## Whole command: `CommandLineTests`

These run the script the way you do, as a command.

| Test | What it proves |
|---|---|
| `test_mixed_review_matches_golden` | Review report for `mixed` matches its expected file; exit `1`. |
| `test_all_pass_review_matches_golden` | Review report for `all-pass` matches; exit `0`. |
| `test_mixed_percent_5_matches_golden` | `--percent 5` report for `mixed` matches; exit `1`. |
| `test_all_pass_percent_5_matches_golden` | `--percent 5` report for `all-pass` matches; exit `0`. |
| `test_limits_max_percent_5_matches_golden` | `--max-percent 5` report for `discount-limits` matches; exit `1`. |
| `test_limits_range_3_to_5_matches_golden` | `--min-percent 3 --max-percent 5` report matches; exit `1`. |
| `test_margin_40_matches_golden` | `--margin 40` report for `margin` matches; exit `1`. |
| `test_margin_cannot_combine_with_other_rules` | `--margin` with `--percent`, `--min-percent` or `--max-percent` exits `2`. |
| `test_margin_columns_can_be_overridden` | *Inline.* `--sale-column` / `--compare-column` still pick the cost and price columns in margin mode. |
| `test_min_percent_status_reads_plainly` | *Inline.* `--min-percent 20` alone shows `Maximum Price` and `Less than 20% off`. |
| `test_percent_cannot_combine_with_limits` | `--percent` with either limit flag exits `2`. |
| `test_min_percent_cannot_exceed_max_percent` | `--min-percent 10 --max-percent 5` exits `2`. |
| `test_percent_status_reads_plainly` | *Inline.* A miss shows as `Not 10% off`. |
| `test_output_path_is_directory` | An output path that names a directory exits 2 without a traceback. |
| `test_creates_missing_output_folder` | The output folder is created if it doesn't exist. |
| `test_verbose_keeps_stdout_to_one_line` | `--verbose` details go to stderr; stdout stays one line. |
| `test_demo_bar_finishes_at_100_percent` | The `--demo` bar reaches 100%. |
| `test_input_and_output_must_differ` | The same path, a symlink, and a hard link all exit `2` without modifying the input. |
| `test_invalid_percentage_arguments_exit_two` | All four percentage flags reject malformed or out-of-range input without a traceback or report. |
| `test_required_headers_must_be_present_once` | Missing and duplicate required headers exit `2` without a report. |
| `test_same_column_override_is_rejected` | Both price flags cannot select the same header. |
| `test_invalid_rows_are_flagged_without_stopping_the_report` | Invalid, negative, nonfinite, zero, extreme, and missing prices are flagged; a later quoted currency row is checked correctly. |
| `test_bad_csv_exits_two_without_traceback` | Unclosed quotes, extra fields, and invalid UTF-8 exit `2` with an error and no summary. |

## When you change the script

If you change the report on purpose, update the matching `.expected.csv` in `fixtures/` and add or edit the row in this file. A golden test that fails without a deliberate output change means something broke.
