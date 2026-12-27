import unittest
from apps.api.neurodb.metrics import decide, features, identical, summarize
from apps.api.neurodb.synthetic import generate


class MeasurementTests(unittest.TestCase):
    def test_t19(self):
        rows = [(None, 7), ("x", 7), (None, 7)]
        self.assertFalse(identical(rows, [("x", 7), ("x", 7), (None, 7)], False))
        self.assertFalse(identical(rows, [("x", 14), (None, 7)], False))
        other = rows[1:] + rows[:1]
        self.assertTrue(identical(rows, other, False))
        self.assertFalse(identical(rows, other, True))
        self.assertEqual(decide(dict(equal=False))["decision"], "invalid")

    def test_t20(self):
        def phase(a, b):
            return summarize(
                [dict(order="AB" if i % 2 == 0 else "BA", a=a, b=b) for i in range(30)]
            )

        m = dict(
            equal=True,
            reads=phase(10, 12),
            writes=phase(10, 10),
            placebo=phase(10, 10),
            index_bytes=32,
            build_ms=1,
        )
        self.assertLess(decide(m)["gain_pct"], 0)
        self.assertEqual(decide(m)["decision"], "keep baseline")
        m["reads"] = phase(10, 8)
        self.assertEqual(decide(m)["decision"], "consider")
        for changes in (dict(reads=phase(True,0.5)),dict(build_ms=True),dict(index_bytes=1.5),dict(index_bytes=10**500)):
            self.assertEqual(decide({**m, **changes})["decision"], "inconclusive")
        for missing in m:
            self.assertEqual(
                decide({k: v for k, v in m.items() if k != missing})["decision"],
                "inconclusive",
            )
        m["reads"] = phase(0, 1)
        self.assertEqual(decide(m)["decision"], "inconclusive")
        self.assertEqual(
            summarize([dict(a=i, b=i) for i in range(1, 31)])["a"]["p95_ms"], 29
        )

    def test_plain_tree(self):
        tree = features(
            {
                "Node Type": "Sort",
                "Plan Width": 8,
                "Total Cost": 42,
                "Plan Rows": 2,
                "Plans": [
                    {
                        "Node Type": "Nested Loop",
                        "Plans": [
                            {"Node Type": "Seq Scan"},
                            {"Node Type": "Index Scan"},
                        ],
                    }
                ],
            }
        )
        self.assertEqual(
            [tree[k] for k in ("depth", "joins", "scans", "sorts", "nodes")],
            [3, 1, 2, 1, 4],
        )

    def test_generation(self):
        data = generate(42, 1000)
        self.assertEqual(data, generate(42, 1000))
        self.assertNotEqual(data, generate(73, 1000))
        offline = generate(42, 1000, offline=True)
        for demo, research in zip(data, offline):
            self.assertFalse({r[0] for r in demo} & {r[0] for r in research})
        _, orders, captures = data
        self.assertEqual(len(set(p[-1] for p in captures)), 850)
        by_id = {row[0]: row for row in orders}
        for _, vendor, _, at, amount, order in captures:
            target = by_id[order]
            self.assertEqual((vendor, amount), (target[2], target[5]))
            self.assertTrue(0 <= (at - target[4]).total_seconds() <= 1800)
