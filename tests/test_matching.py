"""Compare the assignment solver with brute force and with listed matchings."""

import itertools
import random
import unittest
from unittest.mock import patch

from apps.api.neurodb import decision, proof
from apps.api.neurodb.matching import assign, supported
from tests.test_proof import order, pay, solve


def free():
    pass


def every(options):
    """All assignments by exhaustive search, independent of the solver."""
    return [
        dict(zip(options, picks))
        for picks in itertools.product(*options.values())
        if len(set(picks)) == len(picks)
    ]


class Assignment(unittest.TestCase):
    def test_cost_and_supported_links_against_every_assignment(self):
        rng = random.Random(7)
        solved = blocked = pruned = 0
        for _ in range(3000):
            n, m = rng.randint(1, 5), rng.randint(1, 6)
            options = {
                f"p{i}": sorted(rng.sample(range(m), rng.randint(1, min(3, m))))
                for i in range(n)
            }
            weights = {(p, o): rng.randrange(4) for p in options for o in range(m)}
            worlds = every(options)
            links = assign(options, lambda p, o: weights[p, o], free)
            if not worlds:
                blocked += 1
                self.assertIsNone(links)
                continue
            solved += 1
            self.assertIn(links, worlds)
            self.assertEqual(
                sum(weights[x] for x in links.items()),
                min(sum(weights[x] for x in w.items()) for w in worlds),
            )
            expected = {p: sorted({w[p] for w in worlds}) for p in options}
            self.assertEqual(supported(options, links, free), expected)
            pruned += expected != options
        self.assertGreater(min(solved, blocked, pruned), 200)

    def cases(self, count):
        """Two amounts, several cities and payments on both sides of the boundary."""
        rng = random.Random(2402)
        for _ in range(count):
            orders, payments = [], []
            for amount in (100, 70):
                size = rng.randint(1, 4)
                orders += [
                    order(f"o{amount}-{i}", rng.randrange(-12, 6), amount, city=c)
                    for i, c in enumerate(rng.choices("ABC", k=size + rng.randint(0, 2)))
                ]
                payments += [
                    pay(f"p{amount}-{i}", rng.randrange(-4, 14), amount)
                    for i in range(size)
                ]
            yield rng, orders, payments

    def test_solver_matches_listed_results(self):
        compared = checked = 0
        for rng, orders, payments in self.cases(700):
            with patch.object(proof, "LIMIT", 10**6):
                listed = solve(orders, payments, ledger=True)
            with patch.object(proof, "LIMIT", 0):
                solved = solve(orders, payments, ledger=True)
            self.assertEqual(solved["state"], listed["state"])
            self.assertEqual(solved["conflicts"], listed["conflicts"])
            self.assertEqual(solved["findings"], listed["findings"])
            if listed["state"] != "complete":
                continue
            compared += 1
            a, b = dict(listed["conditional"]), dict(solved["conditional"])
            self.assertTrue(a.pop("scenario_count"))
            # Only a case with no open group still has a listed mapping.
            self.assertEqual(b.pop("scenario_count", None), None if solved["groups"] else "1")
            a.pop("witnesses"), b.pop("witnesses")
            self.assertEqual(a, b)
            ends = decision.endpoints(solved, "A")
            self.assertEqual(
                [w["total_paise"] for w in ends], [b["min_paise"], b["max_paise"]]
            )
            groups = {tuple(g["payments"]): g for g in listed["groups"]}
            for g in solved["groups"]:
                for w in ends:
                    pick = {p: w["links"][p] for p in g["payments"]}
                    self.assertIn(pick, groups[tuple(g["payments"])]["matches"])
            self.assertEqual(decision.questions(solved), decision.questions(listed))
            self.assertEqual(
                decision.scores(solved, "A"), decision.scores(listed, "A")
            )
            for pid, options in decision.questions(listed).items():
                oid = rng.choice(options)
                checked += 1
                left = decision.after_receipt(listed, "A", pid, oid)
                right = decision.after_receipt(solved, "A", pid, oid)
                for key in ("ranges", "min_paise", "max_paise"):
                    self.assertEqual(left[key], right[key])
        self.assertGreater(min(compared, checked), 300)

    def test_contradictory_receipts_on_a_solved_group(self):
        orders = [order("a"), order("b"), order("c", city="B")]
        with patch.object(proof, "LIMIT", 0):
            case = solve(orders, [pay("p"), pay("q")])
        for receipts in ({"p": "x"}, {"p": "a", "q": "a"}, {"z": "a"}):
            with self.subTest(receipts=receipts):
                with self.assertRaisesRegex(proof.Incomplete, "contradictory_receipt"):
                    proof.restrict(case["groups"], receipts)
        rest = proof.restrict(case["groups"], {"p": "a"})
        self.assertEqual(rest[0]["options"], {"p": ["a"], "q": ["b", "c"]})
        # The saved case is never edited.
        self.assertEqual(case["groups"][0]["options"]["p"], ["a", "b", "c"])

    def test_large_group_has_exact_bounds_without_a_list(self):
        # 12 payments and 16 orders give over 10**14 raw combinations.
        orders = [order(f"o{i:02}", city="A" if i < 7 else "B") for i in range(16)]
        case = solve(orders, [pay(f"p{i:02}") for i in range(12)])
        self.assertEqual(case["state"], "complete")
        self.assertFalse(case["listed"])
        # Nine orders are outside A, so at least three payments must use A.
        self.assertEqual(case["conditional"]["ranges"], {"A": [300, 700], "B": [500, 900]})
        self.assertNotIn("scenario_count", case["conditional"])

    def test_deadline_stops_the_solver(self):
        orders = [order(f"o{i:03}", city="AB"[i % 2]) for i in range(300)]
        case = solve(orders, [pay(f"p{i:03}") for i in range(290)], seconds=0.2)
        self.assertEqual((case["state"], case["conflicts"]), ("unresolved", ["deadline"]))
        self.assertNotIn("conditional", case)


if __name__ == "__main__":
    unittest.main()
