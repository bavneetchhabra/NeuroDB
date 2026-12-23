import itertools
import random
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from apps.api.neurodb.proof import analyze, world
from apps.api.neurodb.quality import Order, Payment

START = datetime(2026, 1, 1, tzinfo=UTC)


def order(i, minute=0, amount=100, merchant="M", city="A"):
    return Order(i, merchant, city, amount, START + timedelta(minutes=minute))


def pay(i, minute=1, amount=100, target=None, ref=None, merchant="M", assigned=None):
    return Payment(
        i,
        merchant,
        ref or i,
        amount,
        START + timedelta(minutes=minute),
        target,
        assigned,
    )


def solve(orders, payments, **kw):
    return analyze(
        {o.id: o for o in orders},
        {p.id: p for p in payments},
        START,
        START + timedelta(days=1),
        city="A",
        **kw,
    )


class Reconstruction(unittest.TestCase):
    def test_analysis_migration(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(
            (root / "contracts/analysis.sql").read_bytes(),
            (root / "apps/api/migrations/versions/0003.sql").read_bytes(),
        )

    def test_t06_reference_scope_and_stable_retry(self):
        case = solve(
            [order("a"), order("b")],
            [pay("z", ref="x"), pay("q", ref="y"), pay("a", ref="x")],
        )
        self.assertEqual(case["duplicate_preview"], ["z"])
        self.assertEqual(case["conditional"]["scenario_count"], "2")
        self.assertEqual(case["coverage"]["preview_paise"], 200)
        case = solve(
            [order("a"), order("b", merchant="other")],
            [pay("a", ref="same"), pay("b", ref="same", merchant="other")],
        )
        self.assertFalse(case["duplicate_preview"])

    def test_t07_t29_manual_review(self):
        for reason, rows in [
            ("reference_conflict", [pay("a"), pay("b", minute=2, ref="a")]),
            ("reference_conflict", [pay("a"), pay("b", target="o", ref="a")]),
            ("amount_mismatch", [pay("a", amount=50, target="o")]),
            ("outside_window", [pay("a", minute=31, target="o")]),
            ("merchant_mismatch", [pay("a", merchant="x", target="o")]),
            ("unknown_order", [pay("a", target="bad")]),
            ("duplicate_assignment", [pay("a", target="o"), pay("b", target="o")]),
            ("possible_swap", [pay("a", target="o"), pay("b", target="p")]),
            (
                "reference_conflict",
                [pay("a", assigned="o"), pay("b", ref="a", assigned="p")],
            ),
        ]:
            with self.subTest(reason=reason):
                case = solve([order("o"), order("p")], rows)
                self.assertEqual(case["state"], "unresolved")
                self.assertIn(reason, case["conflicts"])
                self.assertNotIn("conditional", case)
                self.assertEqual(case["groups"], [])

    def test_t09_boundaries_collision_and_fixed_order(self):
        case = solve(
            [
                order("early", -30),
                order("used", -1),
                order("new"),
                order("late", 1),
                order("other", merchant="X"),
                order("wrong", amount=77),
                order("old", -31),
            ],
            [pay("p", 0), pay("q", 0), pay("fixed", -1, target="used")],
        )
        self.assertEqual(case["choices"]["p"], ["early", "new"])
        self.assertEqual(len(case["groups"]), 1)
        self.assertEqual(case["conditional"]["scenario_count"], "2")
        for i in range(2):
            self.assertEqual(set(world(case, i)["links"].values()), {"early", "new"})
        impossible = solve([order("only")], [pay("p"), pay("q")])
        self.assertEqual(impossible["conflicts"], ["no_matching"])
        self.assertNotIn("conditional", impossible)

    def test_t10_limits(self):
        for reason, state, orders, payments, options in [
            ("no_candidate", "unresolved", [], [pay("a")], {}),
            ("deadline", "unresolved", [], [], dict(seconds=0)),
            ("truncated_input", "unresolved", [], [], dict(complete=False)),
            (
                "combination_limit",
                "too_large",
                [order(str(i)) for i in range(5)],
                [pay(str(i)) for i in range(4)],
                {},
            ),
            (
                "payment_limit",
                "too_large",
                [order("a"), order("b")],
                [pay(str(i)) for i in range(21)],
                {},
            ),
        ]:
            with self.subTest(reason=reason):
                case = solve(orders, payments, **options)
                self.assertEqual(case["state"], state)
                self.assertIn(reason, case["conflicts"])
                self.assertNotIn("conditional", case)
                self.assertEqual(case["groups"], [])
        case = solve([order(str(i)) for i in range(4)], [pay(str(i)) for i in range(4)])
        self.assertEqual(case["conditional"]["scenario_count"], "24")

    def test_factorized_product(self):
        case = solve(
            [order(f"{i}-{j}", amount=i + 1) for i in range(20) for j in range(8)],
            [pay(str(i), amount=i + 1) for i in range(20)],
        )
        self.assertEqual(case["conditional"]["scenario_count"], str(8**20))
        self.assertEqual(len(case["groups"]), 20)
        self.assertEqual(world(case, 8**20 - 1)["links"]["0"], "0-7")

    def test_t28_projection_and_cross_boundary_competition(self):
        case = solve([order("a", -5), order("b", -1, city="B")], [pay("p", 0)])
        self.assertEqual(case["choices"]["p"], ["a", "b"])
        self.assertEqual(case["conditional"]["ranges"], {"A": [0, 100], "B": [0, 100]})
        case = solve(
            [order("a", -5), order("b", 0, city="B")], [pay("p", 0), pay("before", -2)]
        )
        self.assertEqual(case["conditional"]["scenario_count"], "1")
        self.assertEqual(world(case, 0)["cities"], {"B": 100})
        self.assertEqual(case["coverage"]["captures"], 1)

    def test_t29_contradictory_receipts_never_publish_bounds(self):
        for receipts in [{"p": "bad"}, {"p": "a", "q": "a"}, {"unknown": "a"}]:
            case = solve(
                [order("a"), order("b")], [pay("p"), pay("q")], receipts=receipts
            )
            self.assertEqual(case["conflicts"], ["contradictory_receipt"])
            self.assertNotIn("conditional", case)

    def test_local_option_not_part_of_global_solution(self):
        case = solve([order("a"), order("b", 2, city="B")], [pay("p", 1), pay("q", 2)])
        self.assertEqual(case["choices"]["q"], ["a", "b"])
        self.assertEqual(
            [c["feasible"] for c in case["findings"][1]["candidates"]], [False, True]
        )
        self.assertEqual(case["conditional"]["ranges"]["A"], [100, 100])

    def test_external_merchant_cannot_claim_a_reserved_target(self):
        case = solve(
            [order("o")], [pay("p"), pay("q", target="o", merchant="X")], merchant="M"
        )
        self.assertIn("merchant_mismatch", case["conflicts"])
        self.assertNotIn("conditional", case)
        self.assertEqual(case["coverage"]["captures"], 1)

    def test_unrepresentable_total_is_not_exported(self):
        case = solve([order("o", amount=2**53)], [pay("a", amount=2**53)])
        self.assertEqual(case["conflicts"], ["unsafe_amount"])
        self.assertNotIn("coverage", case)

    def test_random_matchings_against_independent_cartesian_search(self):
        rng = random.Random(102)
        for _ in range(100):
            orders = [
                order(str(i), rng.randrange(-20, 15), city=rng.choice("AB"))
                for i in range(4)
            ]
            payments = [pay(str(i), rng.randrange(25)) for i in range(3)]
            expected = set()
            for perm in itertools.permutations(orders, 3):
                if all(
                    0 <= (p.time - o.time).total_seconds() <= 1800
                    for p, o in zip(payments, perm)
                ):
                    expected.add(tuple(o.id for o in perm))
            case = solve(orders, payments)
            if not expected:
                self.assertEqual(case["state"], "unresolved")
                continue
            self.assertEqual(int(case["conditional"]["scenario_count"]), len(expected))
            actual = {
                tuple(world(case, n)["links"][p.id] for p in payments)
                for n in range(len(expected))
            }
            self.assertEqual(actual, expected)
            values = [
                sum(orders[int(i)].city == "A" for i in ids) * 100 for ids in expected
            ]
            self.assertEqual(
                [case["conditional"][k] for k in ("min_paise", "max_paise")],
                [min(values), max(values)],
            )
