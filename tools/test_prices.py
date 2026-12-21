"""Offline checks for the service price importer. Run with python3 -I tools/test_prices.py."""
import csv
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from price_table import parse_prices

_ROOT = Path(__file__).resolve().parents[1]
_URL = "https://screen-factory-florida.com/rescreening/"
_MARKUP = f"""
<html><head><link rel="canonical" href="{_URL}"></head><body>
<table class="table-project">
<thead><tr><td>Repair Type</td><td>Price range</td><td>Includes</td></tr></thead>
<tbody>
<tr><td>Partial Rescreening</td><td><p>$121 – $700 / panel</p></td><td>Panels</td></tr>
<tr><td>PREMIUM mesh rescreening</td><td>$4 – $5.00 / sq ft</td><td>Premium</td></tr>
<tr><td>Standard&nbsp;Mesh Rescreening</td><td>$2.50 &#8211; $3 / sq ft</td><td>Basic</td></tr>
<tr><td>Full Pool Cage Rescreening</td><td>$1,000 - $5,220+</td><td>Complete</td></tr>
</tbody></table></body></html>
"""


class PriceTableTests(unittest.TestCase):
    def setUp(self):
        with (_ROOT / "data/prices.csv").open(encoding="utf-8-sig", newline="") as stream:
            self.rows = [r for r in csv.DictReader(stream) if r["url"] == _URL]

    def test_match_labels_and_copy_only_ranges(self):
        before = [dict(r) for r in self.rows]
        expected = {"Full pool cage": ("1000", "5220", "range-plus"),
                    "Selected panels": ("121", "700", "range"),
                    "Premium mesh": ("4", "5", "range"),
                    "Standard mesh": ("2.5", "3", "range")}
        output = parse_prices(_MARKUP, self.rows)
        self.assertEqual(self.rows, before)
        self.assertEqual(len(output), 4)
        for row, new in zip(self.rows, output):
            self.assertIsNot(row, new)
            low, high, qualifier = expected[row["option"]]
            self.assertEqual(new, dict(row, low_usd=low, high_usd=high, qualifier=qualifier))

    def test_reject_ambiguous_web_data(self):
        for old, new in [
                ("Partial Rescreening", "Additional option"),
                ("Partial Rescreening", "Standard Mesh Rescreening"),
                ("/ panel", "/ sq ft"),
                ("/ panel", ""),
                ("$121", "$12,1"),
                ("$121", "$800"),
                ("$121", "$0"),
                ("$121", "$121 or $122"),
                ("$5,220+", "$5,220+ / panel"),
                ("</table>", ""),
                ("</tbody>", "<tr><td>Extra</td><td>$1 - $2</td><td>Test</td></tr></tbody>"),
                ("Price range", "Price per hour"),
                (_URL, _URL.replace("rescreening", "screen-repair"))]:
            with self.subTest(change=(old, new)), self.assertRaises(ValueError):
                parse_prices(_MARKUP.replace(old, new), self.rows)
        for page in ["", "<html></html>", _MARKUP + _MARKUP]:
            with self.assertRaises(ValueError):
                parse_prices(page, self.rows)

    def test_reject_mixed_or_unapproved_csv(self):
        for rows in [[], self.rows[1:], self.rows[:1] * 4,
                     [dict(r, service="Screen repair") for r in self.rows],
                     [dict(r, unit="panel") for r in self.rows],
                     [dict(self.rows[0], city="Naples"), *self.rows[1:]]]:
            with self.assertRaises(ValueError):
                parse_prices(_MARKUP, rows)


if __name__ == "__main__":
    unittest.main()
