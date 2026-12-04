"""R16 "Sets para txt": one test per step of the approved flow and per approved example."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "set_transform"))

from transform import transform  # noqa: E402

A, B, C = {1, 5, 12}, {5, 20, 30}, {5, 12, 20, 99}


class SetTransformTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "out.txt"

    def tearDown(self):
        self.tmp.cleanup()

    def test_flow_1_union_holds_everything_from_a_and_b(self):
        union, _, _ = transform(A, B, C, self.out)
        self.assertEqual(union, {1, 5, 12, 20, 30})

    def test_flow_2_third_set_is_the_union_intersected_with_c(self):
        _, third, _ = transform(A, B, C, self.out)
        self.assertEqual(third, {5, 12, 20})

    def test_flow_3_fourth_set_keeps_values_above_10(self):
        _, _, fourth = transform(A, B, C, self.out)
        self.assertEqual(fourth, {12, 20})

    def test_flow_4_txt_has_one_value_per_line_ascending(self):
        transform(A, B, C, self.out)
        self.assertEqual(self.out.read_text(), "12\n20\n")

    def test_example_1_a_value_in_a_and_b_appears_once_in_the_union(self):
        union, _, _ = transform([5, 5, 7], [5, 7, 7], C, self.out)
        self.assertEqual(sorted(union), [5, 7])

    def test_example_2_union_values_missing_from_c_stay_out_of_the_third_set(self):
        _, third, _ = transform(A, B, C, self.out)
        self.assertNotIn(1, third)
        self.assertNotIn(30, third)

    def test_example_3_a_value_only_in_c_stays_out_of_the_third_set(self):
        _, third, _ = transform(A, B, C, self.out)
        self.assertNotIn(99, third)

    def test_example_4_the_value_10_stays_out_of_the_fourth_set(self):
        _, third, fourth = transform({10, 11}, {3}, {10, 11}, self.out)
        self.assertIn(10, third)
        self.assertEqual(fourth, {11})

    def test_example_5_nothing_above_10_gives_an_empty_file(self):
        _, _, fourth = transform({1, 5}, {10}, {5, 10, 30}, self.out)
        self.assertEqual(fourth, set())
        self.assertTrue(self.out.exists())
        self.assertEqual(self.out.read_text(), "")


if __name__ == "__main__":
    unittest.main()
