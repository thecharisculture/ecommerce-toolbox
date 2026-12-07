import argparse
import csv
import io
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal, InvalidOperation
from pathlib import Path

from check_sale_percent import (
    discount_limit_checks, in_margin_terms, parse_price, percent_argument,
    run_demo_bar, sale_percent, target_sale_price, validated_prices,
)

SCRIPT = Path(__file__).with_name('check_sale_percent.py')
FIXTURES = Path(__file__).with_name('fixtures')
FIXTURE = FIXTURES / 'mixed.input.csv'          # OK rows and flagged rows
ALL_PASS = FIXTURES / 'all-pass.input.csv'      # every row OK in both modes
LIMITS = FIXTURES / 'discount-limits.input.csv' # rows on both sides of 3% and 5% off
MARGIN = FIXTURES / 'margin.input.csv'          # cost vs price rows around a 40% margin


class PriceTests(unittest.TestCase):
    def test_plain_decimal(self):
        self.assertEqual(parse_price('12.50'), Decimal('12.50'))

    def test_currency_with_commas_and_whitespace(self):
        self.assertEqual(parse_price(' $1,234.56 '), Decimal('1234.56'))

    def test_invalid_comma_grouping_is_rejected(self):
        for value in ('12,50', '1,,234', '12.3,45'):
            with self.subTest(value=value), self.assertRaises(InvalidOperation):
                parse_price(value)

    def test_negative_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_price('-1.00')

    def test_non_finite_is_rejected(self):
        for value in ('NaN', 'Infinity', '-Infinity'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_price(value)

    def test_text_is_invalid_operation(self):
        with self.assertRaises(InvalidOperation):
            parse_price('abc')


class SalePercentTests(unittest.TestCase):
    def test_documented_example(self):
        self.assertEqual(sale_percent(Decimal('848.35'), Decimal('893.00')), '5.0000')

    def test_sale_above_compare_is_negative(self):
        self.assertEqual(sale_percent(Decimal('105.00'), Decimal('100.00')), '-5.0000')

    def test_equal_prices_are_zero(self):
        self.assertEqual(sale_percent(Decimal('100.00'), Decimal('100.00')), '0.0000')

    def test_rounds_fourth_decimal_half_up_at_a_tie(self):
        self.assertEqual(sale_percent(Decimal('99.99995'), Decimal('100')), '0.0001')


class PriceValidationTests(unittest.TestCase):
    def test_missing_and_zero_prices(self):
        cases = (
            ('25.00', '', 'Missing compare-at price'),
            ('', '30.00', 'Missing sale price'),
            ('20.00', '0.00', 'Compare-at price is 0.00 (treated as missing)'),
            ('0.00', '30.00', 'Sale price is 0.00'),
            ('  ', '30.00', 'Missing sale price'),
            ('', '', 'Missing sale price'),
            ('abc', '0.00', 'Compare-at price is 0.00 (treated as missing)'),
        )
        for sale, compare, message in cases:
            with self.subTest(sale=sale, compare=compare):
                with self.assertRaises(ValueError) as error:
                    validated_prices(sale, compare)
                self.assertEqual(str(error.exception), message)

    def test_prices_are_not_rounded(self):
        self.assertEqual(validated_prices('25.001', '30.001'), (Decimal('25.001'), Decimal('30.001')))


class TargetTests(unittest.TestCase):
    def test_exact_target(self):
        self.assertEqual(target_sale_price(Decimal('100.00'), Decimal('5')), Decimal('95.00'))

    def test_rounds_half_up_to_cent(self):
        # 4.30 × 0.95 = 4.085; half-even would round down to 4.08.
        self.assertEqual(target_sale_price(Decimal('4.30'), Decimal('5')), Decimal('4.09'))

    def test_percent_must_be_between_zero_and_hundred(self):
        for value in ('0', '100', '-5', 'NaN', 'abc'):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                percent_argument(value)
        self.assertEqual(percent_argument('12.5'), Decimal('12.5'))


class DiscountLimitTests(unittest.TestCase):
    def test_max_percent_allows_a_smaller_discount(self):
        cells, failure = discount_limit_checks(Decimal('97.00'), Decimal('100.00'), None, Decimal('5'))
        self.assertEqual(cells, ['95.00', 'Yes'])
        self.assertIsNone(failure)

    def test_max_percent_flags_one_cent_too_deep(self):
        cells, failure = discount_limit_checks(Decimal('94.99'), Decimal('100.00'), None, Decimal('5'))
        self.assertEqual(cells, ['95.00', 'No'])
        self.assertEqual(failure, 'More than 5% off')

    def test_min_percent_flags_too_small_a_discount(self):
        cells, failure = discount_limit_checks(Decimal('100.00'), Decimal('100.00'), Decimal('3'), None)
        self.assertEqual(cells, ['97.00', 'No'])
        self.assertEqual(failure, 'Less than 3% off')

    def test_limit_prices_round_like_percent(self):
        # 5% off 4.42 is 4.199, rounded to 4.20: the same price --percent 5 expects
        self.assertEqual(discount_limit_checks(Decimal('4.20'), Decimal('4.42'), Decimal('5'), Decimal('5')),
                         (['4.20', 'Yes', '4.20', 'Yes'], None))


class MarginWordingTests(unittest.TestCase):
    def test_statuses_read_as_cost_and_price(self):
        cases = {
            'Missing sale price': 'Missing cost',
            'Missing compare-at price': 'Missing price',
            'Compare-at price is 0.00 (treated as missing)': 'Price is 0.00 (treated as missing)',
            'Sale price is 0.00': 'Cost is 0.00',
            'Sale price is above compare-at': 'Price below cost',
            'Less than 40% off': 'Margin below 40%',
            'Less than 12.5% off': 'Margin below 12.5%',
            'OK': 'OK',
            'Invalid price': 'Invalid price',
        }
        for discount_words, margin_words in cases.items():
            with self.subTest(discount_words):
                self.assertEqual(in_margin_terms(discount_words), margin_words)

    def test_headers_read_as_cost_and_price(self):
        self.assertEqual(
            [in_margin_terms(header) for header in
             ('Sale Price', 'Compare At Price', 'Sale Percentage (%)', 'Maximum Price', 'Within Min', 'Title')],
            ['Cost', 'Price', 'Margin (%)', 'Maximum Cost', 'Meets Margin', 'Title'])


class CommandLineTests(unittest.TestCase):
    def run_script(self, input_path, output_path, *extra):
        return subprocess.run(
            [sys.executable, str(SCRIPT), '--file', str(input_path),
             '--output', str(output_path), *extra],
            capture_output=True, text=True, timeout=10)

    def read_report(self, path):
        with path.open(encoding='utf-8', newline='') as report:
            return list(csv.DictReader(report))

    def assert_matches_golden(self, source, extra_args, expected_name, exit_code):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'report.csv'
            original = source.read_bytes()
            result = self.run_script(source, output, *extra_args)
            self.assertEqual(result.returncode, exit_code, result.stderr)
            self.assertEqual(result.stderr, '')
            self.assertEqual(source.read_bytes(), original)
            expected = FIXTURES / f'{expected_name}.expected.csv'
            with (source.open(encoding='utf-8-sig', newline='') as input_csv,
                  output.open(encoding='utf-8', newline='') as actual,
                  expected.open(encoding='utf-8', newline='') as reference):
                input_count = sum(1 for _ in csv.DictReader(input_csv))
                rows = list(csv.reader(actual))
                self.assertEqual(rows, list(csv.reader(reference)))
            self.assertEqual(len(rows) - 1, input_count)
            ok = sum(row[-1] == 'OK' for row in rows[1:])
            self.assertEqual(result.stdout, f'{output}: {input_count} rows, {ok} OK, {input_count - ok} flagged\n')

    def test_mixed_review_matches_golden(self):
        self.assert_matches_golden(FIXTURE, [], 'mixed-review', exit_code=1)

    def test_all_pass_review_matches_golden(self):
        self.assert_matches_golden(ALL_PASS, [], 'all-pass-review', exit_code=0)

    def test_mixed_percent_5_matches_golden(self):
        self.assert_matches_golden(FIXTURE, ['--percent', '5'], 'mixed-percent-5', exit_code=1)

    def test_all_pass_percent_5_matches_golden(self):
        self.assert_matches_golden(ALL_PASS, ['--percent', '5'], 'all-pass-percent-5', exit_code=0)

    def test_limits_max_percent_5_matches_golden(self):
        self.assert_matches_golden(LIMITS, ['--max-percent', '5'],
                                   'discount-limits-max-percent-5', exit_code=1)

    def test_limits_range_3_to_5_matches_golden(self):
        self.assert_matches_golden(LIMITS, ['--min-percent', '3', '--max-percent', '5'],
                                   'discount-limits-range-3-5', exit_code=1)

    def test_margin_40_matches_golden(self):
        self.assert_matches_golden(MARGIN, ['--margin', '40'], 'margin-40', exit_code=1)

    def test_margin_cannot_combine_with_other_rules(self):
        for flag in ('--percent', '--min-percent', '--max-percent'):
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as folder:
                result = self.run_script(MARGIN, Path(folder) / 'report.csv', '--margin', '40', flag, '5')
                self.assertEqual(result.returncode, 2)

    def test_margin_columns_can_be_overridden(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'in.csv'
            source.write_text('Unit Cost,Retail\n30.00,100.00\n', encoding='utf-8')
            output = Path(folder) / 'report.csv'
            result = self.run_script(source, output, '--margin', '40',
                                     '--sale-column', 'Unit Cost', '--compare-column', 'Retail')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.read_report(output)[0]['Margin (%)'], '70.0000')

    def test_min_percent_status_reads_plainly(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'in.csv'
            source.write_text('Variant Price,Variant Compare At Price\n90.00,100.00\n', encoding='utf-8')
            output = Path(folder) / 'report.csv'
            result = self.run_script(source, output, '--min-percent', '20')
            self.assertEqual(result.returncode, 1, result.stderr)
            row = self.read_report(output)[0]
        self.assertEqual(row['Maximum Price'], '80.00')
        self.assertEqual(row['Status'], 'Less than 20% off')

    def test_percent_cannot_combine_with_limits(self):
        for flag in ('--min-percent', '--max-percent'):
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as folder:
                result = self.run_script(FIXTURE, Path(folder) / 'report.csv',
                                         '--percent', '5', flag, '5')
                self.assertEqual(result.returncode, 2)

    def test_min_percent_cannot_exceed_max_percent(self):
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_script(FIXTURE, Path(folder) / 'report.csv',
                                     '--min-percent', '10', '--max-percent', '5')
        self.assertEqual(result.returncode, 2)

    def test_percent_status_reads_plainly(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'in.csv'
            source.write_text('Variant Price,Variant Compare At Price\n8.00,10.00\n', encoding='utf-8')
            output = Path(folder) / 'report.csv'
            result = self.run_script(source, output, '--percent', '10')
            self.assertEqual(result.returncode, 1, result.stderr)
            row = self.read_report(output)[0]
            self.assertEqual(row['Status'], 'Not 10% off')
            self.assertEqual(row['Matches Target'], 'No')

    def test_output_path_is_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'report.csv'
            output.mkdir()
            result = self.run_script(ALL_PASS, output)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('error:', result.stderr)
            self.assertIn('report.csv', result.stderr)
            self.assertNotIn('Traceback', result.stderr)

    def test_creates_missing_output_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'reports' / 'nested' / 'report.csv'
            result = self.run_script(ALL_PASS, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output.is_file())

    def test_verbose_keeps_stdout_to_one_line(self):
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_script(FIXTURE, Path(folder) / 'report.csv', '--verbose')
        self.assertEqual(len(result.stdout.strip().splitlines()), 1)
        self.assertIn('Exit code 1: one or more rows are flagged', result.stderr)
        self.assertIn('1 x Missing compare-at price', result.stderr)

    def test_demo_bar_finishes_at_100_percent(self):
        stream = io.StringIO()
        run_demo_bar(seconds=0.05, stream=stream)
        self.assertIn('100%', stream.getvalue())
        self.assertTrue(stream.getvalue().endswith('\n'))

    def test_input_and_output_must_differ(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'input.csv'
            original = ALL_PASS.read_bytes()
            source.write_bytes(original)
            symlink = Path(folder) / 'symlink.csv'
            symlink.symlink_to(source)
            hardlink = Path(folder) / 'hardlink.csv'
            hardlink.hardlink_to(source)
            for output in (source, symlink, hardlink):
                with self.subTest(output=output):
                    result = self.run_script(source, output)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn('Input and output must be different files', result.stderr)
                    self.assertEqual(source.read_bytes(), original)

    def test_invalid_percentage_arguments_exit_two(self):
        cases = (('--percent', 'abc'), ('--min-percent', '0'),
                 ('--max-percent', '100'), ('--margin', 'NaN'))
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'report.csv'
            for flag, value in cases:
                with self.subTest(flag=flag, value=value):
                    result = self.run_script(ALL_PASS, output, flag, value)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(f'argument {flag}:', result.stderr)
                    self.assertNotIn('Traceback', result.stderr)
                    self.assertFalse(output.exists())

    def test_required_headers_must_be_present_once(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'input.csv'
            output = Path(folder) / 'report.csv'
            for header in ('Variant Price', 'Variant Price,Variant Compare At Price,Variant Compare At Price'):
                with self.subTest(header=header):
                    source.write_text(header + '\n', encoding='utf-8')
                    result = self.run_script(source, output)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("Expected exactly one column with header 'Variant Compare At Price'", result.stderr)
                    self.assertFalse(output.exists())

    def test_same_column_override_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_script(ALL_PASS, Path(folder) / 'report.csv',
                                     '--sale-column', 'Variant Price', '--compare-column', 'Variant Price')
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('columns must be different', result.stderr)

    def test_invalid_rows_are_flagged_without_stopping_the_report(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'input.csv'
            source.write_text(
                '\ufeffVariant Price,Variant Compare At Price,Title,ID,Variant ID,Variant SKU\n'
                'abc,100\n"12,50",100\n-1,100\n95,Infinity\n0,100\n1e999999,1e-999999\n'
                '9.5e29,1e30\n95\n'
                '"$1,172.83","$1,234.56","Quoted, title",1,2,SKU\n', encoding='utf-8')
            output = Path(folder) / 'report.csv'
            result = self.run_script(source, output, '--percent', '5')
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(result.stderr, '')
            rows = self.read_report(output)
            self.assertEqual([row['Status'] for row in rows], [
                'Invalid price', 'Invalid price', 'Prices must be finite and nonnegative',
                'Prices must be finite and nonnegative', 'Sale price is 0.00',
                'Invalid price', 'Invalid price', 'Missing compare-at price', 'OK',
            ])
            for row in rows[:-1]:
                self.assertEqual(row['Matches Target'], '')
            self.assertEqual(rows[-1], {
                'CSV Row': '10', 'Title': 'Quoted, title', 'ID': '1', 'Variant ID': '2', 'Variant SKU': 'SKU',
                'Sale Price': '$1,172.83', 'Compare At Price': '$1,234.56', 'Sale Percentage (%)': '5.0002',
                'Target Sale Price': '1172.83', 'Matches Target': 'Yes', 'Status': 'OK',
            })

    def test_bad_csv_exits_two_without_traceback(self):
        header = b'Variant Price,Variant Compare At Price\n'
        cases = ((b'"95,100\n', 'unexpected end of data'),
                 (b'95,100,extra\n', 'more fields than the header'),
                 (b'95,\xff\n', 'decode'))
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'input.csv'
            output = Path(folder) / 'report.csv'
            for data, message in cases:
                with self.subTest(data=data):
                    source.write_bytes(header + data)
                    result = self.run_script(source, output)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(message, result.stderr)
                    self.assertNotIn('Traceback', result.stderr)
                    self.assertEqual(result.stdout, '')


if __name__ == '__main__':
    unittest.main()
