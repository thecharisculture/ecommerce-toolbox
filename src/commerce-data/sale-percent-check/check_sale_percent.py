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
import sys
import time
from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

CENT = Decimal('0.01')
PERCENT_PLACES = Decimal('0.0001')


def price(text):
    """Parse a plain decimal price or US-formatted currency such as $1,234.56."""
    value = Decimal(text.strip().removeprefix('$').replace(',', ''))
    if not value.is_finite() or value < 0:
        raise ValueError('Prices must be finite and nonnegative')
    return value


def sale_percent(sale_text, compare_text):
    sale = price(sale_text)
    compare = price(compare_text)
    if compare == 0:
        raise ValueError('Compare-at price must be greater than zero')
    percent = (compare - sale) / compare * 100
    return str(percent.quantize(PERCENT_PLACES, rounding=ROUND_HALF_UP))


def missing_price_status(sale_text, compare_text):
    """Return a failure reason for a blank, zero, or zero-sale price, otherwise None.

    A compare-at price of 0.00 is treated as missing, since some exports
    write 0.00 where a product has no compare-at price.
    """
    if not sale_text.strip():
        return 'Missing sale price'
    if not compare_text.strip():
        return 'Missing compare-at price'
    if price(compare_text) == 0:
        return 'Compare-at price is 0.00 (treated as missing)'
    if price(sale_text) == 0:
        return 'Sale price is 0.00'
    return None


def target_sale_price(compare_text, percent):
    """Sale price that is exactly `percent` off compare-at, rounded to the cent."""
    compare = price(compare_text)
    return (compare * (100 - percent) / 100).quantize(CENT, rounding=ROUND_HALF_UP)


def discount_limit_checks(sale_text, compare_text, min_percent, max_percent):
    """Check a valid row against --min-percent and --max-percent (either may be None).

    Returns the report cells for each limit given, and the failure reason or None.
    A minimum discount caps the price; a maximum discount sets its floor. Limit prices
    round like --percent, so a row exactly X% off passes both limits at X.
    """
    sale = price(sale_text)
    cells, failure = [], None
    if min_percent is not None:
        highest = target_sale_price(compare_text, min_percent)
        within = sale <= highest
        cells += [str(highest), yes_no(within)]
        if not within:
            failure = f'Less than {min_percent.normalize():f}% off'
    if max_percent is not None:
        lowest = target_sale_price(compare_text, max_percent)
        within = sale >= lowest
        cells += [str(lowest), yes_no(within)]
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
    'Sale price is above compare-at': 'Price below cost',
}


def in_margin_terms(text):
    """Reword a report header or status for --margin, where sale is cost and compare-at is price."""
    if text.startswith('Less than ') and text.endswith('% off'):
        return f"Margin below {text.removeprefix('Less than ').removesuffix(' off')}"
    return MARGIN_WORDING.get(text, text)


def yes_no(flag):
    return 'Yes' if flag else 'No'


def percent_argument(text):
    value = Decimal(text)
    if not value.is_finite() or not 0 < value < 100:
        raise argparse.ArgumentTypeError('--percent must be greater than 0 and less than 100')
    return value


ABOVE_COMPARE = 'Sale price is above compare-at'

EXIT_MEANINGS = {
    0: 'every row is OK',
    1: 'one or more rows are flagged (the report is still written)',
    2: 'bad arguments',
}


def run_demo_bar(seconds=5, width=30, stream=sys.stderr):
    """Draw a fixed progress bar over `seconds`. Demo only; does no real work."""
    ticks = int(seconds * 10)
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
    if args.margin and (args.percent or args.min_percent is not None or args.max_percent is not None):
        parser.error('--margin cannot be combined with --percent, --min-percent or --max-percent')
    if args.margin:
        args.min_percent = args.margin
    args.sale_column = args.sale_column or ('Variant Cost' if args.margin else 'Variant Price')
    args.compare_column = args.compare_column or (
        'Variant Price' if args.margin else 'Variant Compare At Price')
    reword = in_margin_terms if args.margin else (lambda text: text)
    if args.file.resolve() == args.output.resolve():
        parser.error('Input and output must be different files')
    if args.sale_column == args.compare_column:
        parser.error('Sale and compare-at columns must be different')
    has_limits = args.min_percent is not None or args.max_percent is not None
    if args.percent and has_limits:
        parser.error('--percent cannot be combined with --min-percent or --max-percent')
    if has_limits and None not in (args.min_percent, args.max_percent) \
            and args.min_percent > args.max_percent:
        parser.error('--min-percent cannot be greater than --max-percent')
    if args.demo:
        run_demo_bar()

    try:
        return check_file(args, parser, reword, has_limits)
    except OSError as error:
        parser.error(str(error))


def check_file(args, parser, reword, has_limits):
    counts = Counter()
    with args.file.open(encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        headers = reader.fieldnames or []
        for label in (args.sale_column, args.compare_column):
            if headers.count(label) != 1:
                parser.error(f'Expected exactly one column with header {label!r}')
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
                sale = row[args.sale_column] or ''
                compare = row[args.compare_column] or ''
                rule_values = [''] * len(rule_columns)
                try:
                    missing = missing_price_status(sale, compare)
                    if missing:
                        percent, status = '', missing
                    else:
                        percent = sale_percent(sale, compare)
                        status = 'OK' if price(sale) <= price(compare) else ABOVE_COMPARE
                except InvalidOperation:
                    percent, status = '', 'Invalid price'
                except ValueError as error:
                    percent, status = '', str(error)

                if args.percent and status == 'OK':
                    expected = target_sale_price(compare, args.percent)
                    matches = price(sale) == expected
                    rule_values = [str(expected), yes_no(matches)]
                    if not matches:
                        status = f'Not {args.percent.normalize():f}% off'
                elif has_limits and status == 'OK':
                    rule_values, failure = discount_limit_checks(
                        sale, compare, args.min_percent, args.max_percent)
                    status = failure or status

                status = reword(status)
                counts[status] += 1
                writer.writerow([row_number, *(row[label] for label in identifiers),
                                 sale, compare, percent, *rule_values, status])

    total = sum(counts.values())
    flagged = total - counts['OK']
    print(f'{args.output}: {total} rows, {counts["OK"]} OK, {flagged} flagged')

    code = int(flagged > 0)
    if args.verbose:
        if args.margin:
            mode = f'margin check (--margin {args.margin.normalize():f})'
        elif args.percent:
            mode = f'rule check (--percent {args.percent.normalize():f})'
        elif has_limits:
            limits = [f'{flag} {value.normalize():f}' for flag, value in
                      (('--min-percent', args.min_percent), ('--max-percent', args.max_percent))
                      if value is not None]
            mode = f'discount limits ({", ".join(limits)})'
        else:
            mode = 'review'
        print(f'\nRun details', file=sys.stderr)
        print(f'  Input:    {args.file}', file=sys.stderr)
        print(f'  Output:   {args.output}', file=sys.stderr)
        print(f'  Mode:     {mode}', file=sys.stderr)
        print(f'  Rows:     {total}  ({counts["OK"]} OK, {flagged} flagged)', file=sys.stderr)
        for status, count in counts.items():
            if status != 'OK':
                print(f'    {count} x {status}', file=sys.stderr)
        print(f'  Exit code {code}: {EXIT_MEANINGS[code]}', file=sys.stderr)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
