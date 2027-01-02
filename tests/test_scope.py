import random
import unittest
from datetime import timedelta

from apps.api.neurodb.proof import Incomplete, analyze, timer
from apps.api.neurodb.quality import WINDOW
from apps.api.neurodb.scope import load
from tests.test_proof import START, order, pay

DAY = START, START + timedelta(days=1)


class Rows:
    """Answer the loader's questions from a list, as the database does."""

    def __init__(self, orders, payments):
        self.orders = {o.id: o for o in orders}
        self.payments = {p.id: p for p in payments}
        self.queries = 0

    def pick(self, order, payment):
        self.queries += 1
        return (
            {k: o for k, o in self.orders.items() if order(o)},
            {k: p for k, p in self.payments.items() if payment(p)},
        )

    def window(self, low, high, merchant):
        named = lambda row: merchant is None or row.merchant == merchant
        return self.pick(
            lambda o: low - WINDOW <= o.time <= high and named(o),
            lambda p: low <= p.time <= high and named(p),
        )

    def spans(self, ranges):
        def inside(row, early):
            return any(
                (row.merchant, row.amount) == (m, a) and low - early <= row.time <= high
                for m, a, low, high in ranges
            )

        return self.pick(lambda o: inside(o, WINDOW), lambda p: inside(p, timedelta()))

    def related(self, references, links, missing):
        return self.pick(
            lambda o: o.id in missing,
            lambda p: (p.merchant, p.ref) in references or p.target in links,
        )


def universe(rng):
    """Small cases around both report edges, with every kind of connection."""
    merchants, amounts = ("M", "N"), (100, 200)
    edges = (0, 1440) if rng.random() < 0.5 else (0,)
    spread = rng.choice((40, 150, 900))

    def minute():
        return rng.choice(edges) + rng.randint(-spread, spread)

    orders = [
        order(f"o{i}", minute(), rng.choice(amounts), rng.choice(merchants), rng.choice("AB"))
        for i in range(rng.randint(2, 14))
    ]
    ids = [o.id for o in orders]
    payments = []
    for i in range(rng.randint(1, 14)):
        source = rng.choice(orders)
        near = (source.time - START) // timedelta(minutes=1) + rng.randint(0, 30)
        valid = rng.random() < 0.8
        payments.append(
            pay(
                f"p{i}",
                near if valid else minute(),
                source.amount if valid else rng.choice(amounts),
                target=rng.choice((None, source.id, source.id, rng.choice(ids), "gone")),
                ref=rng.choice((None, None, "r1", "r2")),
                merchant=source.merchant if valid else rng.choice(merchants),
                assigned=rng.choice((None, None, None, rng.choice(ids))),
            )
        )
    return orders, payments


class Scope(unittest.TestCase):
    def compare(self, orders, payments, merchant=None):
        source = Rows(orders, payments)
        found = load(source, *DAY, merchant, timer(60))
        for city, ledger in ((None, False), ("A", False), (None, True)):
            whole, part = (
                analyze(*rows, *DAY, city, ledger, 60, merchant=merchant)
                for rows in ((source.orders, source.payments), found)
            )
            self.assertEqual(part, whole)
        return *found, source

    def test_same_answer_as_loading_everything(self):
        rng, states, smaller = random.Random(20270102), set(), 0
        for _ in range(1500):
            orders, payments = universe(rng)
            merchant = rng.choice((None, "M"))
            near_orders, near, _ = self.compare(orders, payments, merchant)
            smaller += len(near) < len(payments) or len(near_orders) < len(orders)
            case = analyze(near_orders, near, *DAY, seconds=60, merchant=merchant)
            states.add(case["state"])
        self.assertEqual(states, {"complete", "unresolved"})
        self.assertGreater(smaller, 500)

    def test_far_links_are_followed(self):
        far = 60 * 24 * 90
        orders = [
            order("inside", 5),
            order("other", 5, merchant="N"),
            order("far", far),
            order("stranger", far, 900),
        ]
        payments = [
            pay("a", 6, ref="same"),
            pay("retry", far + 1, ref="same"),
            pay("rival", far + 2, target="far"),
            pay("crossed", far * 2, 700, target="inside"),
            pay("unrelated", far, 900, target="stranger"),
        ]
        _, near, _ = self.compare(orders, payments)
        self.assertEqual(set(near), {"a", "retry", "rival", "crossed"})

    def test_long_chain_outside_the_report(self):
        # One order every 20 minutes keeps competition going for 40 days.
        steps = range(0, 60 * 24 * 40, 20)
        orders = [order(f"o{i:05}", i) for i in steps]
        payments = [pay(f"p{i:05}", i + 20, target=f"o{i:05}") for i in steps]
        near_orders, near, source = self.compare(orders, payments)
        self.assertEqual((len(near_orders), len(near)), (len(orders), len(payments)))
        self.assertLess(source.queries, 30)

    def test_deadline(self):
        with self.assertRaisesRegex(Incomplete, "deadline"):
            load(Rows([order("a")], [pay("p")]), *DAY, None, timer(0))


if __name__ == "__main__":
    unittest.main()
