#!/usr/bin/env python3
"""Report the effective discount on every row of a pricing CSV.

Formula: (compare-at price - sale price) / compare-at price × 100.
Example: ($100.00 - $95.00) / $100.00 × 100 = 5%.
Compare-at must be greater than zero. A sale price above compare-at is
flagged, since that row isn't on sale. Neither input price is rounded or changed;
only the reported percentage is rounded to four decimal places (half-up).

With --percent X, each row is also checked against a target: the sale price
must equal compare-at × (100 - X) / 100, rounded to the cent (half-up).

With --min-percent and/or --max-percent, each row must instead fall inside a
discount range, e.g. --max-percent 5 for MAP-style "no more than 5% off".

With --margin X, the same math checks profit instead: cost takes the sale column
and price the compare-at column, so the "discount" is the margin, (price - cost) / price.
The report then speaks in cost, price and margin.
"""

import argparse
import csv
import re
import sys
import time
from collections import Counter
from decimal import Decimal, DecimalException, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

CENT = Decimal('0.01')
PERCENT_PLACES = Decimal('0.0001')
GROUPED_PRICE = re.compile(r'[+-]?[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]*)?')
ABOVE_COMPARE = 'Sale price is above compare-at'


def parse_price(text):
    """Parse a plain decimal price or US-formatted currency such as $1,234.56."""
    number = text.strip().removeprefix('$')
    if ',' in number:
        if not GROUPED_PRICE.fullmatch(number):
            raise InvalidOperation
        number = number.replace(',', '')
    value = Decimal(number)
    if not value.is_finite() or value < 0:
        raise ValueError('Prices must be finite and nonnegative')
    return value


def sale_percent(sale_price, compare_price):
    """Calculate the discount for validated prices; compare_price must be positive."""
    percent = (compare_price - sale_price) / compare_price * 100
    return str(percent.quantize(PERCENT_PLACES, rounding=ROUND_HALF_UP))


def validated_prices(sale_text, compare_text):
    """Parse both prices once, checking blanks and export zero placeholders first."""
    if not sale_text.strip():
        raise ValueError('Missing sale price')
    if not compare_text.strip():
        raise ValueError('Missing compare-at price')
    compare_price = parse_price(compare_text)
    if compare_price == 0:
        raise ValueError('Compare-at price is 0.00 (treated as missing)')
    sale_price = parse_price(sale_text)
    if sale_price == 0:
        raise ValueError('Sale price is 0.00')
    return sale_price, compare_price


def target_sale_price(compare_price, percent):
    """Sale price that is exactly `percent` off compare-at, rounded to the cent."""
    return (compare_price * (100 - percent) / 100).quantize(CENT, rounding=ROUND_HALF_UP)


def discount_limit_checks(sale_price, compare_price, min_percent, max_percent):
    """Check a valid row against --min-percent and --max-percent (either may be None).

    Returns the report cells for each limit given, and the failure reason or None.
    A minimum discount caps the price; a maximum discount sets its floor. Limit prices
    round like --percent, so a row exactly X% off passes both limits at X.
    """
    cells, failure = [], None
    if min_percent is not None:
        maximum_price = target_sale_price(compare_price, min_percent)
        within = sale_price <= maximum_price
        cells.extend([str(maximum_price), yes_no(within)])
        if not within:
            failure = f'Less than {min_percent.normalize():f}% off'
    if max_percent is not None:
        minimum_price = target_sale_price(compare_price, max_percent)
        within = sale_price >= minimum_price
        cells.extend([str(minimum_price), yes_no(within)])
        if not within:
            failure = f'More than {max_percent.normalize():f}% off'
    return cells, failure


def limit_columns(min_percent, max_percent):
    columns = []
    if min_percent is not None:
        columns += ['Maximum Price', 'Within Min']
    if max_percent is not None:
        columns += ['Minimum Price', 'Within Max']
    return columns


MARGIN_WORDING = {
    'Sale Price': 'Cost',
    'Compare At Price': 'Price',
    'Sale Percentage (%)': 'Margin (%)',
    'Maximum Price': 'Maximum Cost',
    'Within Min': 'Meets Margin',
    'Missing sale price': 'Missing cost',
    'Missing compare-at price': 'Missing price',
    'Compare-at price is 0.00 (treated as missing)': 'Price is 0.00 (treated as missing)',
    'Sale price is 0.00': 'Cost is 0.00',
    ABOVE_COMPARE: 'Price below cost',
}


def in_margin_terms(text):
    """Reword a report header or status for --margin, where sale is cost and compare-at is price."""
    if text.startswith('Less than ') and text.endswith('% off'):
        return f"Margin below {text.removeprefix('Less than ').removesuffix(' off')}"
    return MARGIN_WORDING.get(text, text)


def yes_no(flag):
    return 'Yes' if flag else 'No'


def percent_argument(text):
    message = 'must be a number greater than 0 and less than 100'
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(message) from None
    if not value.is_finite() or not 0 < value < 100:
        raise argparse.ArgumentTypeError(message)
    return value


def run_demo_bar(seconds=5, width=30, stream=sys.stderr):
    """Draw a fixed progress bar over `seconds`. Demo only; does no real work."""
    ticks = max(1, int(seconds * 10))
    for tick in range(ticks + 1):
        filled = width * tick // ticks
        bar = '#' * filled + '-' * (width - filled)
        stream.write(f'\r  [{bar}] {100 * tick // ticks:3d}%')
        stream.flush()
        if tick < ticks:
            time.sleep(seconds / ticks)
    stream.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--file', type=Path, required=True, help='Input CSV path')
    parser.add_argument('--output', type=Path, default=Path('sale-percent-report.csv'),
                        help='Output CSV path (default: sale-percent-report.csv)')
    parser.add_argument('--sale-column',
                        help='Sale price column header (default: Variant Price; '
                             'with --margin: Variant Cost)')
    parser.add_argument('--compare-column',
                        help='Compare-at price column header (default: Variant Compare At Price; '
                             'with --margin: Variant Price)')
    parser.add_argument('--percent', type=percent_argument,
                        help='Target discount. Flags any row whose sale price is not '
                             'exactly this percent below compare-at (rounded to the cent).')
    parser.add_argument('--min-percent', type=percent_argument,
                        help='Smallest allowed discount. Flags rows discounted less than this.')
    parser.add_argument('--max-percent', type=percent_argument,
                        help='Largest allowed discount (MAP-style). Flags rows discounted more than this.')
    parser.add_argument('--margin', type=percent_argument,
                        help='Smallest allowed margin, comparing Variant Cost to Variant Price. '
                             'Flags rows whose margin is below this.')
    parser.add_argument('--verbose', action='store_true',
                        help='Print run details and the exit code meaning to stderr')
    parser.add_argument('--demo', action='store_true',
                        help='Show a fixed 5-second progress bar before the run (demo only)')
    args = parser.parse_args()
    has_limits = args.min_percent is not None or args.max_percent is not None
    if args.margin is not None and (args.percent is not None or has_limits):
        parser.error('--margin cannot be combined with --percent, --min-percent or --max-percent')
    if args.margin:
        args.min_percent = args.margin
    args.sale_column = args.sale_column or ('Variant Cost' if args.margin else 'Variant Price')
    args.compare_column = args.compare_column or (
        'Variant Price' if args.margin else 'Variant Compare At Price')
    if args.sale_column == args.compare_column:
        parser.error('Sale and compare-at columns must be different')
    if args.percent is not None and has_limits:
        parser.error('--percent cannot be combined with --min-percent or --max-percent')
    if (args.min_percent is not None and args.max_percent is not None
            and args.min_percent > args.max_percent):
        parser.error('--min-percent cannot be greater than --max-percent')
    if args.demo:
        run_demo_bar()

    try:
        counts = check_file(args)
    except (OSError, csv.Error, ValueError) as error:
        parser.error(str(error))
    return summarize(args, counts)


def evaluate_row(sale_text, compare_text, args, rule_column_count):
    """Return the percentage, rule cells, and status for a CSV row."""
    blank_rules = [''] * rule_column_count
    try:
        sale_price, compare_price = validated_prices(sale_text, compare_text)
        percent = sale_percent(sale_price, compare_price)
        if sale_price > compare_price:
            return percent, blank_rules, ABOVE_COMPARE
        if args.percent is not None:
            target = target_sale_price(compare_price, args.percent)
            matches = sale_price == target
            status = 'OK' if matches else f'Not {args.percent.normalize():f}% off'
            return percent, [str(target), yes_no(matches)], status
        if rule_column_count:
            rule_values, failure = discount_limit_checks(
                sale_price, compare_price, args.min_percent, args.max_percent)
            return percent, rule_values, failure or 'OK'
        return percent, blank_rules, 'OK'
    except DecimalException:
        return '', blank_rules, 'Invalid price'
    except ValueError as error:
        return '', blank_rules, str(error)


def check_file(args):
    try:
        same_file = args.file.samefile(args.output)
    except FileNotFoundError:
        same_file = False
    if same_file:
        raise ValueError('Input and output must be different files')

    counts = Counter()
    reword = in_margin_terms if args.margin else str
    with args.file.open(encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source, strict=True)
        headers = reader.fieldnames or []
        for label in (args.sale_column, args.compare_column):
            if headers.count(label) != 1:
                raise ValueError(f'Expected exactly one column with header {label!r}')
        identifiers = [label for label in ('ID', 'Title', 'Variant ID', 'Variant SKU')
                       if label in headers]
        if args.percent:
            rule_columns = ['Target Sale Price', 'Matches Target']
        else:
            rule_columns = limit_columns(args.min_percent, args.max_percent)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('w', encoding='utf-8', newline='') as report:
            writer = csv.writer(report)
            writer.writerow(['CSV Row', *identifiers, *map(reword, [
                'Sale Price', 'Compare At Price', 'Sale Percentage (%)', *rule_columns, 'Status'])])
            for row_number, row in enumerate(reader, start=2):
                if None in row:
                    raise ValueError(f'CSV row {row_number} has more fields than the header')
                sale_text = row[args.sale_column] or ''
                compare_text = row[args.compare_column] or ''
                percent, rule_values, status = evaluate_row(
                    sale_text, compare_text, args, len(rule_columns))
                status = reword(status)
                counts[status] += 1
                writer.writerow([row_number, *(row[label] for label in identifiers),
                                 sale_text, compare_text, percent, *rule_values, status])
    return counts


def summarize(args, counts):
    total = sum(counts.values())
    flagged = total - counts['OK']
    print(f'{args.output}: {total} rows, {counts["OK"]} OK, {flagged} flagged')

    code = int(flagged > 0)
    if args.verbose:
        if args.margin:
            mode = f'margin check (--margin {args.margin.normalize():f})'
        elif args.percent:
            mode = f'rule check (--percent {args.percent.normalize():f})'
        elif args.min_percent is not None or args.max_percent is not None:
            limits = [f'{flag} {value.normalize():f}' for flag, value in
                      (('--min-percent', args.min_percent), ('--max-percent', args.max_percent))
                      if value is not None]
            mode = f'discount limits ({", ".join(limits)})'
        else:
            mode = 'review'
        print('\nRun details', file=sys.stderr)
        print(f'  Input:    {args.file}', file=sys.stderr)
        print(f'  Output:   {args.output}', file=sys.stderr)
        print(f'  Mode:     {mode}', file=sys.stderr)
        print(f'  Rows:     {total}  ({counts["OK"]} OK, {flagged} flagged)', file=sys.stderr)
        for status, count in counts.items():
            if status != 'OK':
                print(f'    {count} x {status}', file=sys.stderr)
        meaning = ('one or more rows are flagged (the report is still written)'
                   if flagged else 'every row is OK')
        print(f'  Exit code {code}: {meaning}', file=sys.stderr)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
