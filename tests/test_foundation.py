import json
import unittest
from pathlib import Path

from apps.api.neurodb.fixture import parameters

ROOT = Path(__file__).resolve().parents[1]


class FoundationContracts(unittest.TestCase):
    def test_campus_mapping(self):
        fixture = json.loads((ROOT / "starter/fixture.json").read_text())
        orders = [parameters(row, "demo") for row in fixture["orders"]]
        self.assertEqual(len({row["customer"] for row in orders}), 6)
        self.assertEqual(orders[0]["time"].isoformat(), "2026-11-12T08:00:00+00:00")
        self.assertEqual(orders[0]["total"], 1000000)
        payments = [parameters(row, "demo") for row in fixture["payments"]]
        self.assertEqual([row["order_id"] for row in payments], ["O1", None, None, "O6", "O6"])
        self.assertEqual(payments[2]["amount"], 60000)
        self.assertEqual(payments[2]["time"].isoformat(), "2026-11-12T08:42:00+00:00")

    def test_initial_schema(self):
        snapshot = ROOT / "apps/api/migrations/versions/0001.sql"
        self.assertEqual(snapshot.read_bytes(), (ROOT / "contracts/schema.sql").read_bytes())
