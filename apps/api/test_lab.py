"""Runs after test_database migrates testdb. testlab has no ports or durable storage."""

import os
from io import StringIO
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from neurodb import lab, worker
from neurodb.api import app, engine
from neurodb.db import database
from neurodb.synthetic import install
from neurodb.source_lab import read_projection, trial


class Laboratory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert os.environ["DB_HOST"] == "testdb" and os.environ["LAB_HOST"] == "testlab"
        cls.engine = database("worker")
        cls.queue = cls.engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        cls.client = TestClient(app)
        writer = database("seed")
        cls.addClassCleanup(writer.dispose)
        cls.addClassCleanup(engine.dispose)
        dataset = install(writer, 42, 1000)
        report = cls.client.post(
            "/api/v1/runs",
            json=dict(
                dataset_id=str(dataset),
                version_no=0,
                template="Q3",
                merchant="M1",
                start_utc="2026-11-01T00:00:00Z",
                end_utc="2026-11-30T00:00:00Z",
            ),
        )
        cls.path = "/api/v1/runs/" + report.json()["id"] + "/benchmarks"
        cls.auth = {"Authorization": "Bearer " + os.environ["OPERATOR_TOKEN"]}
        cls.data = {"variant": "idx_merchant_time"}
        assert (
            cls.client.post(cls.path, json=cls.data, headers=cls.auth).status_code
            == 503
        )
        assert worker.register(cls.queue)

    @classmethod
    def tearDownClass(cls):
        cls.queue.close()
        cls.engine.dispose()

    def enqueue(self):
        res = self.client.post(self.path, json=self.data, headers=self.auth)
        self.assertEqual(res.status_code, 202, res.text)
        return "/api/v1/benchmarks/" + res.json()["id"]

    def finish(self, path, state):
        self.assertTrue(worker.process(self.engine, self.queue))
        job = self.client.get(path).json()
        self.assertEqual(job["state"], state, job["metrics"].get("error"))
        return job["metrics"]

    def test_t34_worker_projection(self):
        self.assertEqual(
            read_projection("olist", StringIO("501,credit_card\n")),
            [(501, "credit_card")],
        )
        for source, value in [
            ("olist", "501,credit_card,private_id"),
            ("olist", "-1,boleto"),
            ("rel-f1", "2005-01-01"),
            ("rel-f1", "2003-01-01,hidden_id"),
        ]:
            with self.assertRaises(ValueError):
                read_projection(source, StringIO(value))

    def test_salt_sql_on_artificial_documents(self):
        # No publisher data or fitted metrics. Exercise only the lab SQL and copy types.
        rows = [(day, day % 8) for day in range(400)]
        result = {}
        trial("salt", 42, rows, result, key="grouped-01")
        self.assertEqual(result["variant"], "document_day")
        self.assertTrue(result["equal"])
        self.assertEqual(result["result_rows"], 3)
        with self.assertRaises(ValueError):
            read_projection("salt", StringIO("1,2,private_id"))

    def test_t18(self):
        seen = []

        def log(conn, cursor, statement, *args):
            seen.append(statement.split()[0].upper())

        event.listen(Engine, "before_cursor_execute", log)
        try:
            for env, code in [
                ({"LAB_HOST": "testdb"}, "same_endpoint"),
                ({"LAB_MARKER": "incorrect"}, "missing_marker"),
            ]:
                with patch.dict(os.environ, env):
                    self.assertEqual(
                        self.finish(self.enqueue(), "failed")["error"], code
                    )
            with patch.object(lab, "cluster", return_value=1):
                self.assertEqual(
                    self.finish(self.enqueue(), "failed")["error"], "same_cluster"
                )
            self.assertFalse({"CREATE", "DROP", "ALTER", "EXPLAIN"} & set(seen))
        finally:
            event.remove(Engine, "before_cursor_execute", log)
        with self.engine.connect() as main, lab.isolated(main) as (ddl, readers):
            with self.assertRaisesRegex(lab.LabError, "lab_busy"), lab.isolated(main):
                pass
            self.assertEqual(
                readers[0].scalar(text("SHOW transaction_read_only")), "on"
            )

    def test_t19(self):
        def mismatch(*args):
            return lambda side, index: (
                [(None, 3), (None, 3)] if side == "A" else [("x", 3), (None, 3)],
                1,
            )

        with patch.object(lab, "timed_read", mismatch):
            result = self.finish(self.enqueue(), "failed")
        self.assertEqual(result["decision"], "invalid")
        self.assertFalse(result["equal"])

    def test_t20(self):
        self.assertEqual(self.client.post(self.path, json=self.data).status_code, 401)
        self.assertEqual(
            self.client.post(
                self.path,
                json=self.data,
                headers={"Authorization": "Bearer " + os.environ["REVIEWER_TOKEN"]},
            ).status_code,
            403,
        )
        for bad in [
            dict(variant="idx_capture_time"),
            dict(variant="CREATE INDEX"),
            dict(**self.data, url="invalid"),
        ]:
            self.assertEqual(
                self.client.post(self.path, json=bad, headers=self.auth).status_code,
                422,
            )
        path = self.enqueue()
        result = self.finish(path, "complete")
        export = self.client.get(self.path.removesuffix("benchmarks") + "evidence")
        self.assertEqual(export.status_code, 200, export.text)
        data = export.json()
        self.assertTrue(all(j["run_id"] == data["run"]["id"] for j in data["jobs"]))
        self.assertIn(self.client.get(path).json(), data["jobs"])
        self.assertTrue(result["equal"])
        self.assertGreater(result["result_rows"], 1)
        self.assertGreater(result["index_bytes"], 0)
        self.assertIn("features", result["plans"]["b"])
        for key in ("reads", "writes", "placebo"):
            self.assertEqual(
                [p["order"] for p in result[key]["pairs"]], ["AB", "BA"] * 15
            )
        self.assertEqual(
            self.client.post(path + "/cancel", headers=self.auth).status_code, 409
        )

    def test_t21(self):
        def source():
            return self.queue.execute(
                text(
                    """SELECT (SELECT count(*) FROM capture),
              (SELECT count(*) FROM pg_indexes WHERE tablename='capture')"""
                )
            ).one()

        before = source()
        path = self.enqueue()
        self.assertEqual(
            self.client.post(path + "/cancel", headers=self.auth).status_code, 200
        )
        self.finish(path, "cancelled")
        path = self.enqueue()

        def stop(*args):
            self.client.post(path + "/cancel", headers=self.auth)
            return {}

        with patch.object(lab, "evidence", stop):
            self.assertEqual(self.finish(path, "cancelled")["decision"], "inconclusive")

        def expire(reader, *args):
            reader.exec_driver_sql("SET LOCAL statement_timeout='5ms'")
            reader.exec_driver_sql("SELECT pg_sleep(.2)")

        with patch.object(lab, "evidence", expire):
            failure = self.finish(self.enqueue(), "failed")
            self.assertEqual(failure["error"], "timeout")
            self.assertEqual(failure["decision"], "inconclusive")
        self.assertEqual(before, source())
        with lab.lab_engine("ddl").connect() as db:
            self.assertFalse(
                db.scalar(
                    text(
                        "SELECT EXISTS(SELECT FROM pg_namespace WHERE nspname LIKE 'trial_%')"
                    )
                )
            )
