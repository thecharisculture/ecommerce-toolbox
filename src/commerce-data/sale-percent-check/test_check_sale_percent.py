import csv
import io
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal, InvalidOperation
from pathlib import Path

from check_sale_percent import (discount_limit_checks, in_margin_terms, missing_price_status,
                                percent_argument, price, run_demo_bar, sale_percent,
                                target_sale_price)

SCRIPT = Path(__file__).with_name('check_sale_percent.py')
FIXTURES = Path(__file__).with_name('fixtures')
FIXTURE = FIXTURES / 'mixed.input.csv'          # OK rows and flagged rows
ALL_PASS = FIXTURES / 'all-pass.input.csv'      # every row OK in both modes
LIMITS = FIXTURES / 'discount-limits.input.csv' # rows on both sides of 3% and 5% off
MARGIN = FIXTURES / 'margin.input.csv'          # cost vs price rows around a 40% margin


class PriceTests(unittest.TestCase):
    def test_plain_decimal(self):
        self.assertEqual(price('12.50'), Decimal('12.50'))

    def test_currency_with_commas_and_whitespace(self):
        self.assertEqual(price(' $1,234.56 '), Decimal('1234.56'))

    def test_negative_is_rejected(self):
        with self.assertRaises(ValueError):
            price('-1.00')

    def test_non_finite_is_rejected(self):
        with self.assertRaises(ValueError):
            price('NaN')

    def test_text_is_invalid_operation(self):
        with self.assertRaises(InvalidOperation):
            price('abc')


class SalePercentTests(unittest.TestCase):
    def test_documented_example(self):
        self.assertEqual(sale_percent('848.35', '893.00'), '5.0000')

    def test_sale_above_compare_is_negative(self):
        self.assertEqual(sale_percent('105.00', '100.00'), '-5.0000')

    def test_equal_prices_are_zero(self):
        self.assertEqual(sale_percent('100.00', '100.00'), '0.0000')

    def test_zero_compare_at_is_rejected(self):
        with self.assertRaises(ValueError):
            sale_percent('95.00', '0.00')


class MissingPriceTests(unittest.TestCase):
    def test_blank_compare_is_missing_compare(self):
        self.assertEqual(missing_price_status('25.00', ''), 'Missing compare-at price')

    def test_blank_sale_is_missing_sale(self):
        self.assertEqual(missing_price_status('', '30.00'), 'Missing sale price')

    def test_zero_compare_is_treated_as_missing(self):
        self.assertEqual(missing_price_status('20.00', '0.00'), 'Compare-at price is 0.00 (treated as missing)')

    def test_zero_sale_is_flagged(self):
        self.assertEqual(missing_price_status('0.00', '30.00'), 'Sale price is 0.00')

    def test_whitespace_counts_as_blank(self):
        self.assertEqual(missing_price_status('  ', '30.00'), 'Missing sale price')

    def test_both_present_is_not_missing(self):
        self.assertIsNone(missing_price_status('25.00', '30.00'))


class TargetTests(unittest.TestCase):
    def test_exact_target(self):
        self.assertEqual(target_sale_price('100.00', Decimal('5')), Decimal('95.00'))

    def test_rounds_half_up_to_cent(self):
        # 4.42 × 0.95 = 4.199, which rounds to 4.20
        self.assertEqual(target_sale_price('4.42', Decimal('5')), Decimal('4.20'))

    def test_percent_must_be_between_zero_and_hundred(self):
        for value in ('0', '100', '-5', 'NaN', 'abc'):
            with self.subTest(value=value), self.assertRaises(Exception):
                percent_argument(value)
        self.assertEqual(percent_argument('12.5'), Decimal('12.5'))


class DiscountLimitTests(unittest.TestCase):
    def test_max_percent_allows_a_smaller_discount(self):
        cells, failure = discount_limit_checks('97.00', '100.00', None, Decimal('5'))
        self.assertEqual(cells, ['95.00', 'Yes'])
        self.assertIsNone(failure)

    def test_max_percent_flags_one_cent_too_deep(self):
        cells, failure = discount_limit_checks('94.99', '100.00', None, Decimal('5'))
        self.assertEqual(cells, ['95.00', 'No'])
        self.assertEqual(failure, 'More than 5% off')

    def test_min_percent_flags_too_small_a_discount(self):
        cells, failure = discount_limit_checks('100.00', '100.00', Decimal('3'), None)
        self.assertEqual(cells, ['97.00', 'No'])
        self.assertEqual(failure, 'Less than 3% off')

    def test_limit_prices_round_like_percent(self):
        # 5% off 4.42 is 4.199, rounded to 4.20: the same price --percent 5 expects
        self.assertEqual(discount_limit_checks('4.20', '4.42', Decimal('5'), Decimal('5')),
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
            capture_output=True, text=True)

    def read_report(self, path):
        with path.open(encoding='utf-8', newline='') as report:
            return list(csv.DictReader(report))

    def test_fixture_report_uses_default_shopify_headers(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'report.csv'
            result = self.run_script(FIXTURE, output)
            self.assertEqual(result.returncode, 1, result.stderr)  # invalid rows present
            rows = {row['CSV Row']: row for row in self.read_report(output)}

        self.assertEqual(rows['2']['Sale Percentage (%)'], '5.0000')   # ring
        self.assertEqual(rows['3']['Sale Percentage (%)'], '5.0000')   # tee
        self.assertEqual(rows['4']['Sale Percentage (%)'], '-5.0000')  # hoodie, sale above compare
        self.assertEqual(rows['4']['Status'], 'Sale price is above compare-at')
        self.assertEqual(rows['5']['Status'], 'Missing compare-at price')
        self.assertEqual(rows['6']['Status'], 'Compare-at price is 0.00 (treated as missing)')
        self.assertEqual(rows['7']['Status'], 'Missing sale price')
        self.assertEqual(rows['2']['Variant SKU'], 'RNG-S')

    def assert_matches_golden(self, source, extra_args, expected_name, exit_code):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'report.csv'
            result = self.run_script(source, output, *extra_args)
            self.assertEqual(result.returncode, exit_code, result.stderr)
            expected = FIXTURES / f'{expected_name}.expected.csv'
            with output.open(encoding='utf-8', newline='') as actual, \
                    expected.open(encoding='utf-8', newline='') as reference:
                self.assertEqual(list(csv.reader(actual)), list(csv.reader(reference)))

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

    def test_clean_file_exits_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'clean.csv'
            source.write_text('Variant Price,Variant Compare At Price\n95.00,100.00\n',
                              encoding='utf-8')
            result = self.run_script(source, Path(folder) / 'report.csv')
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_percent_status_reads_plainly(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'in.csv'
            source.write_text('Variant Price,Variant Compare At Price\n8.00,10.00\n', encoding='utf-8')
            output = Path(folder) / 'report.csv'
            self.run_script(source, output, '--percent', '10')
            self.assertEqual(self.read_report(output)[0]['Status'], 'Not 10% off')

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
            self.run_script(FIXTURE, output)
            self.assertTrue(output.exists())

    def test_verbose_keeps_stdout_to_one_line(self):
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_script(FIXTURE, Path(folder) / 'report.csv', '--verbose')
        self.assertEqual(len(result.stdout.strip().splitlines()), 1)
        self.assertIn('Exit code 1: one or more rows are flagged', result.stderr)
        self.assertIn('1 x Missing compare-at price', result.stderr)

    def test_demo_bar_finishes_at_100_percent(self):
        stream = io.StringIO()
        run_demo_bar(seconds=0.2, stream=stream)
        self.assertIn('100%', stream.getvalue())
        self.assertTrue(stream.getvalue().endswith('\n'))

    def test_input_and_output_must_differ(self):
        result = self.run_script(FIXTURE, FIXTURE)
        self.assertEqual(result.returncode, 2)


if __name__ == '__main__':
    unittest.main()
