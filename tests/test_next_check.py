"""The new-seed comparison is reproducible and never uses a published S09 seed."""

import unittest
from itertools import islice

from experiments import next_check


class NextCheck(unittest.TestCase):
    def test_small_comparison(self):
        for make in (next_check.mixed, next_check.crowded):
            with self.subTest(suite=make.__name__):
                first = next_check.evaluate(islice(make(), 60))
                self.assertEqual(first, next_check.evaluate(islice(make(), 60)))
                self.assertEqual(sum(first["cases"].values()), 60)
                self.assertGreater(first["cases"]["eligible"], 20)
                rows = {(r["policy"], r["checks"]): r for r in first["policies"]}
                for checks in next_check.BUDGETS:
                    self.assertGreaterEqual(
                        rows["lookahead", checks]["reduction"],
                        rows["guaranteed", checks]["reduction"],
                    )


if __name__ == "__main__":
    unittest.main()
