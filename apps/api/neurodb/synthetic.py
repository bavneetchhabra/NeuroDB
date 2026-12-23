"""Reproducible synthetic workload. No evaluation labels in the demo database."""

from datetime import UTC, datetime, timedelta
from random import Random
from uuid import NAMESPACE_URL, uuid5

VERSION = "scale-v1"
OFFLINE_VERSION = "research-v1"
CITIES = ("Pune", "Mumbai", "Delhi", "Bengaluru", "Chennai", "Jaipur")


def generate(seed, count, *, offline=False):
    if not 100 <= count <= 1_000_000 or not 0 <= seed < 2**63:
        raise ValueError("Choose 100–1,000,000 orders and a nonnegative bigint seed")
    rng = Random(f"{OFFLINE_VERSION}/{seed}/{count}" if offline else seed)

    def identifier():
        return f"{rng.getrandbits(96):024x}"

    customers = [(identifier(), rng.choice(CITIES)) for _ in range(count // 4)]
    orders, payments = [], []
    paid = count * 85 // 100
    merchants = [f"M{i}" for i in range(1, 21)]
    prices = [19900, 29900, 39900, 49900, 99900, 129900]
    # The last unpaid orders deliberately compete with a subset of paid orders.
    for i in range(count):
        customer, home = rng.choice(customers)
        city = home if rng.random() < 0.6 else rng.choice(CITIES)
        if i >= count - count // 10:
            _, _, merchant, _, at, price = orders[count - 1 - i]
        else:
            merchant = rng.choice(merchants + ["M1"] * 9 + ["M2"] * 4)
            minute = (
                rng.randrange(1080, 1260)
                if rng.random() < 0.45
                else rng.randrange(1410)
            )
            at = datetime(2026, 10, 1, tzinfo=UTC) + timedelta(
                days=rng.randrange(90), minutes=minute
            )
            price = rng.choice(prices)
        order_id = identifier()
        orders.append((order_id, customer, merchant, city, at, price))
        if i < paid:
            payments.append(
                (
                    identifier(),
                    merchant,
                    identifier(),
                    at + timedelta(minutes=rng.randrange(31)),
                    price,
                    order_id,
                )
            )
    for rows in (customers, orders, payments):
        rng.shuffle(rows)
    return customers, orders, payments


def install(engine, seed, count):
    from sqlalchemy import text

    key = uuid5(NAMESPACE_URL, f"neurodb:{VERSION}:{seed}:{count}")
    with engine.begin() as db:
        if (
            db.scalar(
                text(
                    """INSERT INTO dataset(id,name,seed,generator_version) VALUES (:id,:name,:seed,:version)
                ON CONFLICT DO NOTHING RETURNING id"""
                ),
                dict(
                    id=key,
                    name=f"Synthetic · {count:,} orders · seed {seed}",
                    seed=seed,
                    version=VERSION,
                ),
            )
            is None
        ):
            return key
        with db.connection.driver_connection.cursor() as cursor:
            for table, rows in zip(
                ("customer", "store_order", "capture"), generate(seed, count)
            ):
                with cursor.copy(f"COPY {table} FROM STDIN") as stream:
                    for row in rows:
                        stream.write_row((key, *row))
        db.execute(
            text(
                "INSERT INTO data_version(dataset_id,version_no,actor,reason) VALUES (:id,0,'seed','Synthetic workload')"
            ),
            dict(id=key),
        )
        db.execute(text("INSERT INTO head VALUES (:id,0)"), dict(id=key))
    return key


if __name__ == "__main__":
    import argparse
    from neurodb.db import database

    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--orders", type=int, default=10000)
    args = parser.parse_args()
    print(install(database("seed"), args.seed, args.orders))
