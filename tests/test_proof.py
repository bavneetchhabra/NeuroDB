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


def solve(orders, payments, city="A", **kw):
    return analyze(
        {o.id: o for o in orders},
        {p.id: p for p in payments},
        START,
        START + timedelta(days=1),
        city=city,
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

    def test_swap_inside_report_keeps_exact_totals(self):
        case = solve(
            [order("o"), order("p", city="B"), order("q"), order("r", city="B")],
            [pay("a", target="o"), pay("b", target="p"), pay("c")],
        )
        self.assertEqual(case["state"], "complete")
        self.assertEqual(case["conditional"]["ranges"], {"A": [100, 200], "B": [100, 200]})
        self.assertNotIn("withheld_cities", case["conditional"])
        swaps = [f for f in case["findings"] if f["kind"] == "possible_swap"]
        self.assertEqual([f["payment_id"] for f in swaps], ["a", "b"])
        self.assertFalse(any(f["evidence"]["affects_total"] for f in swaps))

    def test_boundary_swap_withholds_only_its_cities(self):
        orders = [
            order("o", -5),
            order("p", -5, city="B"),
            order("q", 5, amount=70, city="C"),
        ]
        payments = [
            pay("before", -2, target="o"),
            pay("after", 2, target="p"),
            pay("other", 6, amount=70, target="q"),
        ]
        for city, state in [("A", "unresolved"), ("B", "unresolved"), ("C", "complete")]:
            with self.subTest(city=city):
                case = solve(orders, payments, city=city)
                self.assertEqual(case["state"], state)
                self.assertEqual(case["unsettled_cities"], ["A", "B"])
                if state == "unresolved":
                    self.assertEqual(case["conflicts"], ["possible_swap"])
                    self.assertNotIn("conditional", case)
        self.assertEqual(case["conditional"]["ranges"], {"C": [70, 70]})
        self.assertEqual(case["conditional"]["withheld_cities"], ["A", "B"])
        self.assertEqual(world(case, 0), dict(links={}, cities={"C": 70}, total_paise=170))
        grouped = solve(orders, payments, city=None)
        self.assertEqual(grouped["conditional"]["ranges"], {"C": [70, 70]})
        # Same city on both sides of the boundary leaves the total unchanged.
        orders[1] = order("p", -5)
        case = solve(orders, payments)
        self.assertEqual(case["conditional"]["ranges"]["A"], [100, 100])

    def test_reviewed_links_cannot_be_swapped(self):
        orders = [order("o", -5), order("p", -5, city="B")]
        case = solve(
            orders, [pay("before", -2, target="o"), pay("after", 2, assigned="p")]
        )
        self.assertEqual(case["state"], "complete")
        self.assertEqual(case["unsettled_cities"], [])

    def test_swaps_against_independent_relinking_search(self):
        """Relink every observed payment by brute force and compare every city."""
        rng = random.Random(611)
        seen = dict.fromkeys(("exact", "withheld", "moved", "longer", "ledger"), 0)
        for _ in range(4000):
            size = rng.randint(2, 5)
            orders = [
                order(str(i), rng.randrange(-35, 20), city=rng.choice("ABC"))
                for i in range(size + rng.randint(0, 2))
            ]
            linked = [
                pay(
                    f"p{i}",
                    int((o.time - START).total_seconds() // 60) + rng.randrange(31),
                    target=o.id,
                )
                for i, o in enumerate(orders[:size])
            ]
            free = [pay("m", rng.randrange(25))] if len(orders) > size else []
            payments = linked + free

            def fits(p, o):
                return 0 <= (p.time - o.time).total_seconds() <= 1800

            relinks = [
                dict(zip((p.id for p in linked), perm))
                for perm in itertools.permutations(orders[:size])
                if all(fits(p, o) for p, o in zip(linked, perm))
            ]
            extra = [{"m": o} for o in orders[size:] if free and fits(free[0], o)]
            if free and not extra:
                continue
            inside = [p for p in payments if START <= p.time < START + timedelta(days=1)]
            worlds = [{**a, **b} for a in relinks for b in extra or [{}]]
            truth = {
                c: {sum(w[p.id].city == c for p in inside) * 100 for w in worlds}
                for c in "ABC"
            }
            original = {p.id: o for p, o in zip(linked, orders)}
            kept = {
                c: {
                    sum({**original, **b}[p.id].city == c for p in inside) * 100
                    for b in extra or [{}]
                }
                for c in "ABC"
            }
            case = solve(orders, payments, city=None, ledger=True)
            self.assertEqual(case["state"], "complete")
            summary = case["conditional"]
            withheld = summary.get("withheld_cities", [])
            for c in "ABC":
                if c in withheld:
                    seen["withheld"] += 1
                    seen["moved"] += truth[c] != kept[c]
                    self.assertNotIn(c, summary["ranges"])
                    self.assertEqual(
                        solve(orders, payments, city=c)["conflicts"], ["possible_swap"]
                    )
                else:
                    seen["exact"] += 1
                    self.assertEqual(
                        summary["ranges"].get(c, [0, 0]), [min(truth[c]), max(truth[c])]
                    )
            seen["longer"] += len(case["swap_cities"]) > 2
            for row in summary["ledger"]:
                cities = {w[row["payment_id"]].city for w in worlds}
                seen["ledger"] += len(cities) > 1
                self.assertEqual(row["cities"], sorted(cities))
        self.assertTrue(all(n > 100 for n in seen.values()), seen)
        # Withholding is conservative. Most withheld totals really can move.
        self.assertGreater(seen["moved"] / seen["withheld"], 0.8, seen)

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
                "no_matching",
                "unresolved",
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

    def test_many_small_groups_keep_bounds_without_a_list(self):
        for count, listed in [(20, True), (21, False)]:
            with self.subTest(count=count):
                case = solve(
                    [
                        order(f"{i}-{c}", amount=i + 1, city=c)
                        for i in range(count)
                        for c in "AB"
                    ],
                    [pay(str(i), amount=i + 1) for i in range(count)],
                )
                self.assertEqual(case["state"], "complete")
                self.assertEqual(case["listed"], listed)
                self.assertEqual("scenario_count" in case["conditional"], listed)
                total = count * (count + 1) // 2
                self.assertEqual(case["conditional"]["ranges"]["A"], [0, total])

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
