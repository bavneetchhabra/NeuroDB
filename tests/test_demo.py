import copy
import unittest
from starter.demo import analyze, read_data


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.data = read_data()

    def test_unchanged_source(self):
        start = copy.deepcopy(self.data)
        analyze(self.data)
        self.assertEqual(start, self.data)

    def test_observed(self):
        r = analyze(self.data)
        self.assertEqual(r["observed"], {"Pune": 1000000, "Bengaluru": 80000})
        self.assertEqual(r["observed_captures"], 1240000)
        self.assertEqual(r["duplicate_preview"], ["P5"])

    def test_bounds(self):
        r = analyze(self.data)
        self.assertEqual(r["conditional_ranges"], {"Pune": [1100000,1160000], "Bengaluru": [40000,100000]})
        self.assertEqual(len(r["scenarios"]), 4)
        self.assertTrue(all(sum(s["cities"].values()) == 1200000 for s in r["scenarios"]))

    def test_question(self):
        r = analyze(self.data)
        self.assertEqual(r["impact"], {"P2": 0, "P3": 60000})
        self.assertEqual(r["next_check"], "P3")

    def test_pune_receipt(self):
        r = analyze(self.data, {"P3":"O4"})
        self.assertEqual(len(r["scenarios"]), 2)
        self.assertEqual(r["conditional_ranges"]["Pune"], [1160000,1160000])
        self.assertIsNone(r["next_check"])

    def test_other_receipt(self):
        r = analyze(self.data, {"P3":"O5","P2":"O2"})
        self.assertEqual(r["conditional_ranges"]["Pune"], [1100000,1100000])
        self.assertEqual(len(r["scenarios"]), 1)

    def test_infeasible(self):
        self.data["payments"][2]["amount"] = 123
        self.assertEqual(analyze(self.data)["state"], "unresolved")

    def test_ambiguous_reference(self):
        self.data["payments"][4]["amount"] += 100
        with self.assertRaises(ValueError):
            analyze(self.data)

    def test_bound_search(self):
        r = analyze(self.data, cap=3)
        self.assertEqual(r["state"], "too_large")
        self.assertNotIn("conditional_ranges", r)

    def test_no_double_use(self):
        self.data["payments"].append(dict(self.data["payments"][1], id="P6", ref="A6"))
        r = analyze(self.data)
        self.assertEqual(len(r["scenarios"]), 4)
        for s in r["scenarios"]:
            self.assertNotEqual(s["links"]["P2"], s["links"]["P6"])

    def test_bad_confirmation(self):
        with self.assertRaises(ValueError):
            analyze(self.data, {"P2":"O5"})

    def test_equal_amounts_do_not_mean_duplicates(self):
        self.data["payments"].append(dict(self.data["payments"][1], id="P6", ref="A6"))
        self.assertEqual(analyze(self.data)["duplicate_preview"], ["P5"])


if __name__ == "__main__":
    unittest.main()
