import os
import unittest
from datetime import UTC, datetime

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from neurodb.api import app, engine, review_engine
from neurodb.db import database
from neurodb.seed import seed


class Foundation(unittest.TestCase):
    def test_empty_to_snapshot(self):
        self.assertEqual(os.environ["DB_HOST"], "testdb")
        owner = database("migrate")
        for pool in (owner,engine,review_engine):
            self.addCleanup(pool.dispose)
        self.assertEqual(inspect(owner).get_table_names(schema="public"), [])
        client = TestClient(app)
        for route in ("health", "datasets"):
            error = client.get("/api/v1/" + route)
            self.assertEqual(error.status_code, 503)
            self.assertEqual(set(error.json()), {"request_id", "code", "message"})

        command.upgrade(Config("alembic.ini"), "head")
        self.assertEqual(client.get("/api/v1/health").json(),
                         {"ready": True, "migration": "0007"})
        path = "/api/v1/datasets"
        self.assertEqual(client.get(path).json(), [])
        writer = database("seed")
        self.addCleanup(writer.dispose)
        key = seed(writer)
        self.assertEqual(seed(writer), key)
        self.assertEqual(client.get(path).json(), [
            dict(id=str(key), name="Campus Store • 2026-11-12 • INR", version_no=0)
        ])
        with engine.connect() as db:
            self.assertEqual(db.dialect.server_version_info[0], 17)
            for table, count in [("dataset", 1), ("customer", 6), ("store_order", 6),
                                 ("capture", 5), ("head", 1), ("data_version", 1)]:
                self.assertEqual(db.scalar(text(f"SELECT count(*) FROM {table}")), count)
                print(table, count)
            self.assertEqual(db.execute(text("""
                SELECT total_paise, ordered_at FROM store_order WHERE order_id='O1'
            """)).one(), (1000000, datetime(2026, 11, 12, 8, tzinfo=UTC)))
            self.assertEqual(db.execute(text("""
                SELECT count(*) FILTER (WHERE observed_order_id IS NULL),
                       count(*) FILTER (WHERE provider_ref='A4') FROM capture
            """)).one(), (2, 2))

        for table in ("dataset", "customer", "store_order", "capture", "data_version", "head"):
            for sql in (f"INSERT INTO {table} DEFAULT VALUES", f"DELETE FROM {table} WHERE false",
                        f"TRUNCATE {table}", f"UPDATE {table} SET " +
                        ("id=id" if table == "dataset" else "dataset_id=dataset_id") + " WHERE false"):
                with self.subTest(sql=sql), self.assertRaises(ProgrammingError) as denied:
                    with engine.begin() as db:
                        db.execute(text(sql))
                self.assertEqual(denied.exception.orig.sqlstate, "42501")

        other = seed(writer, fresh=True)
        self.assertEqual([item["id"] for item in client.get(path).json()], [str(key), str(other)])
        with self.assertRaises(IntegrityError) as mismatch:
            with owner.begin() as db:
                db.execute(text("""
                    INSERT INTO store_order SELECT dataset_id, 'only-here', customer_id,
                        merchant, city, ordered_at, total_paise FROM store_order
                    WHERE dataset_id=:key LIMIT 1
                """), dict(key=key))
                db.execute(text("""
                    INSERT INTO resolution VALUES (:other, 0, 'P1', 'only-here', false)
                """), dict(other=other))
        self.assertEqual(mismatch.exception.orig.sqlstate, "23503")

        from test_reports import check_reports
        check_reports(self, client, owner, engine, key, other)
        from test_analysis import check_analysis
        check_analysis(self, client, engine, key, other)
        from test_review import check_review
        check_review(self, client, owner, writer, key)
        from test_imports import check_imports
        check_imports(self,client,key)
        from test_csv_ml import check_csv_ml
        check_csv_ml(self,client)
        from test_scope import check_scope
        check_scope(self, owner, engine)
