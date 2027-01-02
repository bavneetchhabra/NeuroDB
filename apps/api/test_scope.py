"""Loading only connected rows must give the same analysis as loading them all."""

import random
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import text

from neurodb.proof import analyze, timer
from neurodb.quality import WINDOW
from neurodb.scope import load
from neurodb.snapshot import Snapshot


def check_queries(test, rng, source, orders, payments, start):
    """Each SQL query must return exactly the rows a plain filter would."""

    def pick(rows, keep):
        return {k: row for k, row in rows.items() if keep(row)}

    for _ in range(40):
        low = start + timedelta(minutes=rng.randint(0, 60 * 24 * 5))
        high = low + timedelta(minutes=rng.randint(0, 600))
        merchant = rng.choice((None, "M"))
        test.assertEqual(
            source.window(low, high, merchant),
            tuple(
                pick(rows, lambda r: low - early <= r.time <= high and merchant in (None, r.merchant))
                for rows, early in ((orders, WINDOW), (payments, timedelta()))
            ),
        )
        ranges = [("M", 100, low, high), ("N", 200, low + WINDOW, high + WINDOW)]
        test.assertEqual(
            source.spans(ranges),
            tuple(
                pick(
                    rows,
                    lambda r: any(
                        (r.merchant, r.amount) == (m, n) and a - early <= r.time <= b
                        for m, n, a, b in ranges
                    ),
                )
                for rows, early in ((orders, WINDOW), (payments, timedelta()))
            ),
        )
        refs = {(p.merchant, p.ref) for p in rng.sample(list(payments.values()), 5)}
        links = {*rng.sample(list(orders), 8), "gone"}
        found_orders, found = source.related(refs, links, links)
        test.assertEqual(found_orders, pick(orders, lambda o: o.id in links))
        # An overridden link may return too. The search ignores it.
        test.assertEqual(
            found,
            pick(
                payments,
                lambda p: (p.merchant, p.ref) in refs or p.observed in links or p.assigned in links,
            ),
        )


def check_scope(test, owner, reader):
    rng, key, start = random.Random(8), uuid4(), datetime(2026, 3, 1, tzinfo=UTC)

    def moment(near=None, limit=30):
        minutes = rng.randint(0, limit) if near else rng.randint(0, 60 * 24 * 6)
        return (near or start) + timedelta(minutes=minutes)

    orders = [
        dict(
            key=key,
            id=f"o{i}",
            merchant=rng.choice("MN"),
            city=rng.choice(("Pune", "Delhi")),
            time=moment(),
            amount=rng.choice((100, 200, 300)),
        )
        for i in range(400)
    ]
    payments = []
    for i in range(360):
        o = rng.choice(orders)
        payments.append(
            dict(
                key=key,
                id=f"p{i}",
                merchant=o["merchant"],
                ref=f"r{rng.randint(0, 900)}",
                time=moment(o["time"], 30 if rng.random() < 0.97 else 9000),
                amount=o["amount"],
                target=rng.choice((None, o["id"], o["id"], o["id"], "gone" if i % 9 == 0 else None)),
            )
        )
    reviewed = rng.sample(payments, 40)
    claimed = iter(rng.sample(orders, 40))
    with owner.begin() as db:
        db.execute(
            text("INSERT INTO dataset(id,name,seed,generator_version) VALUES (:key,'Scope',8,'scope')"),
            dict(key=key),
        )
        db.execute(text("INSERT INTO customer VALUES (:key,'c','Pune')"), dict(key=key))
        db.execute(
            text(
                """INSERT INTO store_order(dataset_id,order_id,customer_id,merchant,city,ordered_at,total_paise)
                   VALUES (:key,:id,'c',:merchant,:city,:time,:amount)"""
            ),
            orders,
        )
        db.execute(
            text(
                """INSERT INTO capture(dataset_id,payment_id,merchant,provider_ref,captured_at,amount_paise,observed_order_id)
                   VALUES (:key,:id,:merchant,:ref,:time,:amount,:target)"""
            ),
            payments,
        )
        for version, parent in ((0, None), (1, 0)):
            db.execute(
                text("INSERT INTO data_version(dataset_id,version_no,parent_no,actor,reason) VALUES (:key,:v,:p,'test','scope')"),
                dict(key=key, v=version, p=parent),
            )
        db.execute(
            text("INSERT INTO resolution VALUES (:key,1,:id,:target,:excluded)"),
            [
                dict(key=key, id=p["id"], target=None if i % 4 == 0 else next(claimed)["id"], excluded=i % 4 == 0)
                for i, p in enumerate(reviewed)
            ],
        )

    states, smaller = set(), 0
    with reader.connect() as db:
        for version in (0, 1):
            source = Snapshot(db, key, version)
            every = source.everything()
            test.assertEqual(len(every[1]), 360 if version == 0 else 350)
            check_queries(test, rng, source, *every, start)
            for hours in range(0, 24 * 6, 3):
                merchant = rng.choice((None, "M"))
                span = start + timedelta(hours=hours), start + timedelta(hours=hours + rng.choice((1, 24)))
                near = load(source, *span, merchant, timer(30))
                part, whole = (
                    analyze(*rows, *span, "Pune", merchant is not None, 30, merchant=merchant)
                    for rows in (near, every)
                )
                test.assertEqual(part, whole)
                states.add(whole["state"])
                smaller += len(near[1]) < len(every[1])
    test.assertEqual(states, {"complete", "unresolved"})
    test.assertGreater(smaller, 60)
    print("Connected rows gave the same analysis as the full dataset", smaller)
