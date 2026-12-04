"""One test per example the user approved for R16."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "set_transform"))

from transform import transform  # noqa: E402


class SetTransformTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "out.txt"

    def tearDown(self):
        self.tmp.cleanup()

    def test_1_third_set_holds_only_what_is_in_both(self):
        third, _ = transform({1, 5, 12, 20}, {5, 12, 20, 30}, self.out)
        self.assertEqual(third, {5, 12, 20})

    def test_2_values_in_only_one_set_stay_out(self):
        third, _ = transform({1, 5, 12, 20}, {5, 12, 20, 30}, self.out)
        self.assertNotIn(1, third)
        self.assertNotIn(30, third)

    def test_3_fourth_set_keeps_values_above_10(self):
        _, fourth = transform({5, 12, 20}, {5, 12, 20}, self.out)
        self.assertEqual(fourth, {12, 20})

    def test_4_the_value_10_stays_out(self):
        third, fourth = transform({10, 11}, {10, 11}, self.out)
        self.assertIn(10, third)
        self.assertEqual(fourth, {11})

    def test_5_nothing_above_10_gives_an_empty_file(self):
        _, fourth = transform({1, 5, 10}, {5, 10, 30}, self.out)
        self.assertEqual(fourth, set())
        self.assertTrue(self.out.exists())
        self.assertEqual(self.out.read_text(), "")

    def test_6_txt_has_one_value_per_line_in_ascending_order(self):
        transform({20, 12, 5}, {5, 20, 12}, self.out)
        self.assertEqual(self.out.read_text(), "12\n20\n")


if __name__ == "__main__":
    unittest.main()
