"""Compare one-step guarantees with complete partitions of small worlds."""

import unittest
from copy import deepcopy
from apps.api.neurodb.decision import after_receipt, endpoints, questions, scores
from apps.api.neurodb.practice import practice, demo_evidence
from apps.api.neurodb.proof import Incomplete, summarize, world


def example(matches, cities):
    case = dict(
        state="complete",
        fixed={},
        cities=cities,
        amounts={p: 100 for p in matches[0]},
        groups=[dict(payments=list(matches[0]), matches=matches)],
    )
    case["conditional"] = summarize(case, "X", False, lambda: None)
    return case


class DecisionTests(unittest.TestCase):
    def test_tie_break_by_id(self):
        case = example([dict(Z="a"), dict(Z="b")], dict(a="X", b="Y", c="X", d="Y"))
        case["groups"].append(dict(payments=["A"], matches=[dict(A="c"), dict(A="d")]))
        case["amounts"]["A"] = 100
        case["conditional"] = summarize(case, "X", False, lambda: None)
        self.assertEqual(scores(case, "X"), ({"Z": 100, "A": 100}, "A"))

    def test_zero_and_forced(self):
        case = example(
            [dict(P="a", Q="b"), dict(P="c", Q="b")], dict(a="X", b="Y", c="X")
        )
        self.assertEqual(scores(case, "X"), ({"P": 0}, None))
        self.assertEqual(questions(case), {"P": ["a", "c"]})
        with self.assertRaises(Incomplete):
            after_receipt(case, "X", "P", "b")

    def test_worst_answer_not_luckiest(self):
        # A and B compete for b. A=b forces B=c but A=a leaves both totals.
        case = example(
            [dict(A="a", B="b"), dict(A="a", B="c"), dict(A="b", B="c")],
            dict(a="X", b="X", c="Y"),
        )
        self.assertEqual(scores(case, "X"), ({"A": 0, "B": 100}, "B"))
        for oid, width in [("b", 0), ("a", 100)]:
            result = after_receipt(case, "X", "A", oid)
            self.assertEqual(result["max_paise"] - result["min_paise"], width)

    def test_no_question(self):
        for state in ("complete", "too_large", "unresolved"):
            self.assertEqual(scores(dict(state=state, groups=[]), "X"), ({}, None))

    def test_blind_partitions(self):
        for seed in range(64):
            city, case = practice(seed)
            original = deepcopy(case)
            self.assertEqual(case["conditional"]["scenario_count"], "16")
            worlds = [world(case, i) for i in range(16)]

            def width(rows):
                values = [w["cities"].get(city, 0) for w in rows]
                return max(values) - min(values)

            impact, best = scores(case, city)
            self.assertEqual(len(impact), 4)
            self.assertEqual(sum(v > 0 for v in impact.values()), 2)
            self.assertEqual(impact[best], max(impact.values()))
            for p, opts in questions(case).items():
                partitions = [[w for w in worlds if w["links"][p] == o] for o in opts]
                self.assertEqual(impact[p], width(worlds) - max(map(width, partitions)))
                for oid, rows in zip(opts, partitions):
                    result = after_receipt(case, city, p, oid)
                    self.assertEqual(
                        result["max_paise"] - result["min_paise"], width(rows)
                    )
            for witness, extreme in zip(endpoints(case, city), (min, max)):
                self.assertEqual(
                    witness["total_paise"], extreme(w["cities"][city] for w in worlds)
                )
                self.assertTrue(
                    any(
                        w["links"] == witness["links"]
                        and w["cities"][city] == witness["total_paise"]
                        for w in worlds
                    )
                )
            self.assertIn(demo_evidence(case, None, seed), [w["links"] for w in worlds])
            self.assertEqual(original, case)
