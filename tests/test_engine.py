"""Check complete engine answers on mixed cases against an exhaustive reference.

The reference follows the published matching rules by trying every possibility.
It shares the input records with the engine and no logic.
"""

import itertools
import random
import unittest
from collections import Counter
from dataclasses import replace
from datetime import timedelta
from math import prod
from unittest.mock import patch

from apps.api.neurodb import proof
from apps.api.neurodb.proof import analyze, world
from tests.test_proof import START, order, pay

DAY = START, START + timedelta(days=1)
CITIES = "ABC"


def reference(orders, payments, merchant=None):
    """Return every conflict, or every world, for the payments in one report."""
    by_id = {o.id: o for o in orders}

    def fits(p, o):
        minutes = (p.time - o.time).total_seconds() / 60
        return (p.merchant, p.amount) == (o.merchant, o.amount) and 0 <= minutes <= 30

    def touched(p):
        return {o.id for o in orders if fits(p, o)} | ({p.target} - {None})

    inside = {
        p.id
        for p in payments
        if DAY[0] <= p.time < DAY[1] and merchant in (None, p.merchant)
    }
    # Evidence matters when it shares a reference or an order with the report.
    near = [p for p in payments if p.id in inside]
    while True:
        more = [
            p
            for p in payments
            if p not in near
            and any(
                (p.merchant, p.ref) == (q.merchant, q.ref) or touched(p) & touched(q)
                for q in near
            )
        ]
        if not more:
            break
        near += more

    conflicts, retries = set(), set()
    for p in near:
        same = sorted(
            (q for q in near if (q.merchant, q.ref) == (p.merchant, p.ref)),
            key=lambda q: q.id,
        )
        records = {(q.time, q.amount, q.observed) for q in same}
        links = {q.target for q in same if q.target}
        if len(records) > 1 or len(links) > 1 or any(q.assigned for q in same[1:]):
            conflicts.add("reference_conflict")
        elif p is not same[0]:
            retries.add(p.id)
    kept = [p for p in near if p.id not in retries]
    linked = [p for p in kept if p.target]
    for p in linked:
        o = by_id.get(p.target)
        if o is None:
            conflicts.add("unknown_order")
            continue
        if p.merchant != o.merchant:
            conflicts.add("merchant_mismatch")
        if p.amount != o.amount:
            conflicts.add("amount_mismatch")
        if not 0 <= (p.time - o.time).total_seconds() <= 1800:
            conflicts.add("outside_window")
    claimed = [p.target for p in linked]
    if len(set(claimed)) < len(claimed):
        conflicts.add("duplicate_assignment")
    missing = [p for p in kept if not p.target]
    options = [[o.id for o in orders if fits(p, o) and o.id not in claimed] for p in missing]
    if not all(options):
        conflicts.add("no_candidate")
    result = dict(conflicts=conflicts, retries=retries, inside=inside, kept=kept)
    if conflicts:
        return result

    fixed = {p.id: p.target for p in linked}
    fills = [
        dict(zip((p.id for p in missing), picks))
        for picks in itertools.product(*options)
        if len(set(picks)) == len(picks)
    ]
    # Reviewed links stay. Other linked payments may have been recorded the wrong way round.
    open_links = [p for p in linked if not p.assigned]
    relinks = [
        fixed | dict(zip((p.id for p in open_links), picks))
        for picks in itertools.permutations([p.target for p in open_links])
        if all(fits(p, by_id[o]) for p, o in zip(open_links, picks))
    ]
    group = {p.id: {p.id} for p in open_links}
    holder = {p.target: p.id for p in open_links}
    for links in relinks:
        for p in open_links:
            joined = group[p.id] | group[holder[links[p.id]]]
            for member in joined:
                group[member] = joined
    unsettled = set()
    for members in group.values():
        names = {by_id[fixed[m]].city for m in members}
        if len(names) > 1 and members & inside and members - inside:
            unsettled |= names
    return result | dict(
        fixed=fixed, fills=fills, relinks=relinks, unsettled=unsettled,
        swaps=len(relinks) > 1, combinations=prod(map(len, options)),
    )  # fmt: skip


def mixed_case(rng):
    """Payments and orders around a report edge, usually valid, sometimes broken."""
    edge = rng.choice((0, 1440))
    crowded = rng.random() < 0.6
    reach = (-4, 2) if crowded else (-9, 5)
    orders = [
        order(
            f"o{i}",
            edge + 5 * rng.randint(*reach),
            100 if crowded else rng.choice((100, 100, 70)),
            "M" if crowded else rng.choice("MMMN"),
            rng.choice(CITIES),
        )
        for i in range(rng.randint(1, 9))
    ]
    sources = rng.sample(orders, rng.randint(1, min(7, len(orders))))
    payments = []
    for i, o in enumerate(sources):
        minute = (o.time - START) // timedelta(minutes=1) + 5 * rng.randint(0, 6)
        link = rng.choice(("observed", "observed", "reviewed", None, None))
        payments.append(
            pay(
                f"p{i}",
                minute,
                o.amount,
                target=o.id if link == "observed" else None,
                merchant=o.merchant,
                assigned=o.id if link == "reviewed" else None,
            )
        )
    if rng.random() < 0.3:
        # One more payment than the order it is near can hold.
        p = rng.choice(payments)
        payments.append(replace(p, id="x", ref="x", observed=None, assigned=None))
    for p in rng.sample(payments, min(len(payments), rng.choice((0, 0, 1, 2)))):
        # A provider retry repeats the original record under a new payment ID.
        payments.append(replace(p, id=rng.choice("ar") + p.id, assigned=None))
    if rng.random() < 0.35:
        i = rng.randrange(len(payments))
        p = payments[i]
        payments[i] = rng.choice(
            (
                replace(p, observed="gone"),
                replace(p, amount=p.amount + 1),
                replace(p, time=p.time + timedelta(minutes=rng.choice((-31, 31)))),
                replace(p, merchant="N" if p.merchant == "M" else "M"),
                replace(p, ref=rng.choice(payments).ref),
                replace(p, observed=rng.choice(orders).id),
                replace(p, assigned=rng.choice(orders).id),
            )
        )
    rng.shuffle(payments)
    return orders, payments


def solve(orders, payments, merchant=None, city=None, **options):
    return analyze(
        {o.id: o for o in orders},
        {p.id: p for p in payments},
        *DAY,
        city,
        ledger=True,
        seconds=60,
        merchant=merchant,
        **options,
    )


class MixedEvidence(unittest.TestCase):
    def check(self, orders, payments, merchant, seen):
        truth = reference(orders, payments, merchant)
        case = solve(orders, payments, merchant)
        kept, inside = truth["kept"], truth["inside"]
        amount = {p.id: p.amount for p in kept if p.id in inside}
        self.assertEqual(set(case["duplicate_preview"]), truth["retries"])
        self.assertEqual(
            case["coverage"],
            dict(
                captures=len(inside),
                joined=sum(
                    p.id in inside and p.target in {o.id for o in orders} for p in payments
                ),
                raw_paise=sum(p.amount for p in payments if p.id in inside),
                preview_paise=sum(amount.values()),
            ),
        )
        seen["retry"] += bool(truth["retries"])
        seen.update(truth["conflicts"])
        if truth["conflicts"] or not truth["fills"]:
            self.assertEqual(case["state"], "unresolved")
            self.assertEqual(
                case["conflicts"], sorted(truth["conflicts"] or {"no_matching"})
            )
            self.assertNotIn("conditional", case)
            self.assertEqual(case["groups"], [])
            seen["no_matching"] += not truth["conflicts"]
            return None

        self.assertEqual((case["state"], case["conflicts"]), ("complete", []))
        city_of = {o.id: o.city for o in orders}

        def totals(links):
            sums = Counter()
            for pid, paise in amount.items():
                sums[city_of[links[pid]]] += paise
            return sums

        def bounds(worlds, city):
            values = [totals(w)[city] for w in worlds]
            return [min(values), max(values)]

        fills = [truth["fixed"] | f for f in truth["fills"]]
        every = [links | f for links in truth["relinks"] for f in truth["fills"]]
        summary = case["conditional"]
        withheld = truth["unsettled"]
        self.assertEqual(set(summary.get("withheld_cities", ())), withheld)
        for city in CITIES:
            one = solve(orders, payments, merchant, city)
            if city in withheld:
                self.assertEqual(one["conflicts"], ["possible_swap"])
                self.assertNotIn("conditional", one)
                self.assertNotIn(city, summary["ranges"])
                continue
            # Trading recorded links cannot move a total that is shown.
            expected = bounds(every, city)
            self.assertEqual(expected, bounds(fills, city))
            self.assertEqual(summary["ranges"].get(city, [0, 0]), expected)
            shown = one["conditional"]
            self.assertEqual([shown["min_paise"], shown["max_paise"]], expected)
            for side, links in enumerate(shown["witnesses"]):
                self.assertIn(links, truth["fills"])
                self.assertEqual(totals(truth["fixed"] | links)[city], expected[side])

        listed = []
        self.assertEqual(case["listed"], "scenario_count" in summary)
        if case["listed"]:
            self.assertEqual(int(summary["scenario_count"]), len(truth["fills"]))
            listed = [world(case, i) for i in range(len(truth["fills"]))]
            self.assertEqual(
                {tuple(sorted(w["links"].items())) for w in listed},
                {tuple(sorted(f.items())) for f in truth["fills"]},
            )
        else:
            self.assertGreater(truth["combinations"], 256)
            seen["range without a list"] += 1
        for w in listed:
            sums = totals(truth["fixed"] | w["links"])
            self.assertEqual(w["cities"], {k: v for k, v in sums.items() if k not in withheld})
            self.assertEqual(w["total_paise"], sum(amount.values()))
        for row in summary["ledger"]:
            names = sorted({city_of[w[row["payment_id"]]] for w in every})
            self.assertEqual((row["cities"], row["definite"]), (names, len(names) == 1))
        self.assertEqual({row["payment_id"] for row in summary["ledger"]}, set(amount))
        for f in case["findings"]:
            for c in f["candidates"]:
                used = {w[f["payment_id"]] for w in truth["fills"]}
                self.assertEqual(c["feasible"], c["order_id"] in used)

        if not inside:
            seen["empty report"] += 1
            return None
        seen["complete"] += 1
        seen["withheld"] += bool(withheld)
        seen["swap"] += truth["swaps"]
        seen["reviewed"] += any(p.assigned for p in kept)
        seen["linked and missing"] += bool(truth["fixed"] and truth["fills"][0])
        seen["crosses edge"] += any(p.id not in inside for p in kept)
        seen["several worlds"] += len(truth["fills"]) > 1
        seen[f"{len(payments)} payments"] += 1
        return case, truth, totals, bounds

    def run_cases(self, count, seed, inspect):
        rng, seen = random.Random(seed), Counter()
        for n in range(count):
            orders, payments = mixed_case(rng)
            merchant = rng.choice((None, None, "M"))
            with self.subTest(seed=seed, case=n):
                answer = self.check(orders, payments, merchant, seen)
                inspect(rng, orders, payments, merchant, answer, seen)
        return seen

    def test_answers_match_an_exhaustive_reference(self):
        def same_when_solved(rng, orders, payments, merchant, answer, seen):
            # Large groups use another method. Force it and expect the same answer.
            case = answer[0] if answer else solve(orders, payments, merchant)
            with patch.object(proof, "LIMIT", 0):
                solved = solve(orders, payments, merchant)
            for key in ("state", "conflicts", "findings", "coverage"):
                self.assertEqual(solved[key], case[key])
            if answer:
                for key in ("ranges", "ledger", "withheld_cities"):
                    self.assertEqual(
                        solved["conditional"].get(key), case["conditional"].get(key)
                    )

        seen = self.run_cases(4000, 20270103, same_when_solved)
        for kind in (
            "complete", "withheld", "swap", "reviewed", "retry", "crosses edge",
            "linked and missing", "several worlds", "range without a list", "no_candidate", "no_matching",
            "reference_conflict", "unknown_order", "amount_mismatch", "outside_window",
            "merchant_mismatch", "duplicate_assignment",
            *(f"{n} payments" for n in range(1, 10)),
        ):  # fmt: skip
            self.assertGreaterEqual(seen[kind], 30, (kind, seen))

    def test_receipts_keep_exactly_the_agreeing_worlds(self):
        def reveal(rng, orders, payments, merchant, answer, seen):
            if not answer or not answer[1]["fills"][0]:
                return
            _, truth, _, bounds = answer
            fact = rng.choice(truth["fills"])
            shown = dict(rng.sample(sorted(fact.items()), rng.randint(1, min(2, len(fact)))))
            left = [f for f in truth["fills"] if shown.items() <= f.items()]
            worlds = [truth["fixed"] | f for f in left]
            for limit in (proof.LIMIT, 0):
                with patch.object(proof, "LIMIT", limit):
                    case = solve(orders, payments, merchant, receipts=shown)
                self.assertEqual(case["state"], "complete")
                for city in set(CITIES) - truth["unsettled"]:
                    self.assertEqual(
                        case["conditional"]["ranges"].get(city, [0, 0]), bounds(worlds, city)
                    )
                with patch.object(proof, "LIMIT", limit):
                    wrong = solve(
                        orders, payments, merchant, receipts={next(iter(shown)): "gone"}
                    )
                self.assertEqual(wrong["conflicts"], ["contradictory_receipt"])
            seen["receipts"] += 1
            seen["narrowed"] += len(left) < len(truth["fills"])

        seen = self.run_cases(700, 20270104, reveal)
        self.assertGreater(min(seen["receipts"], seen["narrowed"]), 50, seen)

    def test_unrelated_rows_and_input_order_change_nothing(self):
        def disturb(rng, orders, payments, merchant, answer, seen):
            case = solve(orders, payments, merchant)
            # Another amount on the same day, and a broken case a week later.
            extra_orders = [order("z1", 5, 999, "Z"), order("z2", 10080, 100, "M")]
            extra = [pay("z2", 10080 + 40, 100, target="z2"), pay("z3", 20160, 70)]
            a, b = orders + extra_orders, payments + extra
            rng.shuffle(a), rng.shuffle(b)
            self.assertEqual(solve(a, b, merchant), case)

        self.run_cases(500, 20270105, disturb)


if __name__ == "__main__":
    unittest.main()
