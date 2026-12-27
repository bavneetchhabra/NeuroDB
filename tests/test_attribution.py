import unittest
from apps.api.neurodb.attribution import explain


class Shapley(unittest.TestCase):
    def test_negative_and_positive(self):
        trees = [[[0, 4, 1, 2], [0, -2, -1, -1], [0, 2, -1, -1]]]
        for x, expected in [(3, -3), (4, 1)]:
            out = explain(trees, [[4, 1, 3]], [x] * 6)
            self.assertAlmostEqual(out["effects"][0], expected)
            self.assertEqual(out["base"], 1)
            self.assertEqual(out["effects"][1:], [0] * 5)
        with self.assertRaises(ValueError):
            explain(trees, [[4, 1, 0]], [4] * 6)
