import argparse
import json
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import text

from neurodb.db import database
from neurodb.fixture import parameters


def seed(engine, fresh=False):
    fixture = json.loads(Path("/fixture.json").read_text())
    canonical = json.dumps(fixture, sort_keys=True).encode()
    fingerprint = sha256(canonical).hexdigest()
    key = uuid4() if fresh else uuid5(NAMESPACE_URL, "neurodb:v1:" + fingerprint)
    with engine.begin() as db:
        inserted = db.scalar(text("""
            INSERT INTO dataset(id, name, seed, generator_version)
            VALUES (:key, :name, :seed, 'campus-v1')
            ON CONFLICT (id) DO NOTHING RETURNING id
        """), dict(key=key, name=fixture["name"], seed=int(fingerprint[:15], 16)))
        if inserted is None:
            return key

        for order in fixture["orders"]:
            params = parameters(order, key)
            db.execute(text("""
                INSERT INTO customer(dataset_id, customer_id, home_city)
                VALUES (:key, :customer, :city)
            """), params)
            db.execute(text("""
                INSERT INTO store_order(dataset_id, order_id, customer_id, merchant,
                                        city, ordered_at, total_paise)
                VALUES (:key, :id, :customer, :merchant, :city, :time, :total)
            """), params)

        for payment in fixture["payments"]:
            db.execute(text("""
                INSERT INTO capture(dataset_id, payment_id, merchant, provider_ref,
                                    captured_at, amount_paise, observed_order_id)
                VALUES (:key, :id, :merchant, :ref, :time, :amount, :order_id)
            """), parameters(payment, key))

        db.execute(text("""
            INSERT INTO data_version(dataset_id, version_no, actor, reason)
            VALUES (:key, 0, 'seed', 'Original fixture')
        """), dict(key=key))
        db.execute(text("INSERT INTO head(dataset_id, version_no) VALUES (:key, 0)"),
                   dict(key=key))
    return key


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true")
    print(seed(database("seed"), parser.parse_args().fresh))
