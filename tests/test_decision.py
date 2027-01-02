"""Compare receipt guarantees with complete partitions of small worlds."""

import random
import unittest
from copy import deepcopy
from apps.api.neurodb.decision import (
    after_receipt,
    endpoints,
    questions,
    recommend,
    scores,
)
from apps.api.neurodb.practice import practice, demo_evidence
from apps.api.neurodb.proof import Incomplete, summarize, world
from tests.test_proof import order, pay, solve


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

    def test_two_checks_when_one_cannot_guarantee(self):
        # Two payments and three orders in different cities, as in a collision.
        case = solve(
            [order("a"), order("b", city="B"), order("c", city="C")],
            [pay("p"), pay("q")],
        )
        self.assertEqual(scores(case, "A"), ({"p": 0, "q": 0}, None))
        impact, advice = recommend(case, "A")
        self.assertEqual(impact, {"p": 0, "q": 0})
        self.assertEqual(
            advice, dict(payment_id="p", basis="two_checks", two_check_paise=100)
        )

    def test_average_when_two_checks_cannot_guarantee(self):
        case = solve(
            [order("a")] + [order(f"b{i}", city="B") for i in range(3)],
            [pay("p"), pay("q"), pay("r")],
        )
        advice = recommend(case, "A")[1]
        self.assertEqual(advice, dict(payment_id="p", basis="average"))
        # The same choice basis applies to a group solved without a list.
        orders = [order(f"o{i}", city="ABBBBB"[i]) for i in range(6)]
        case = solve(orders, [pay(f"p{i}") for i in range(4)])
        self.assertFalse(case["listed"])
        self.assertEqual(recommend(case, "A")[1]["basis"], "average")

    def test_recommendation_against_every_two_check_plan(self):
        """Rebuild the plan from whole worlds, without the grouped shortcut."""
        rng = random.Random(3103)
        bases = dict(one_check=0, two_checks=0, average=0)
        for _ in range(900):
            orders, payments = [], []
            for amount in rng.sample((100, 70, 30), rng.randint(1, 2)):
                size = rng.randint(1, 3)
                orders += [
                    order(f"o{amount}-{i}", rng.randrange(-12, 1), amount, city=c)
                    for i, c in enumerate(rng.choices("ABC", k=size + rng.randint(0, 2)))
                ]
                payments += [
                    pay(f"p{amount}-{i}", rng.randrange(0, 20), amount)
                    for i in range(size)
                ]
            case = solve(orders, payments)
            if case["state"] != "complete" or "scenario_count" not in case["conditional"]:
                continue
            worlds = [
                world(case, i)
                for i in range(int(case["conditional"]["scenario_count"]))
            ]
            asked = questions(case)

            def width(rows):
                values = [w["cities"].get("A", 0) for w in rows]
                return max(values) - min(values)

            def split(rows, pid):
                return [
                    part
                    for o in asked[pid]
                    if (part := [w for w in rows if w["links"][pid] == o])
                ]

            def promise(rows, pid, checks):
                """Reduction certain after this receipt and the best later ones."""
                after = max(
                    width(part) - max([0, *(promise(part, q, 1) for q in asked)])
                    if checks == 2
                    else width(part)
                    for part in split(rows, pid)
                )
                return width(rows) - after

            advice = recommend(case, "A")[1]
            if not width(worlds):
                self.assertIsNone(advice)
                continue
            bases[advice["basis"]] += 1
            pid = advice["payment_id"]
            one = {p: promise(worlds, p, 1) for p in asked}
            if advice["basis"] == "one_check":
                self.assertEqual(one[pid], max(one.values()))
                self.assertEqual(scores(case, "A"), (one, pid))
                continue
            self.assertEqual(max(one.values()), 0)
            two = {p: promise(worlds, p, 2) for p in asked}
            self.assertEqual(two[pid], max(two.values()))
            self.assertEqual(advice.get("two_check_paise", 0), two[pid])
        self.assertGreater(min(bases.values()), 20, bases)

    def test_no_question(self):
        for state in ("complete", "too_large", "unresolved"):
            self.assertEqual(scores(dict(state=state, groups=[]), "X"), ({}, None))
            self.assertEqual(recommend(dict(state=state, groups=[]), "X"), ({}, None))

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
