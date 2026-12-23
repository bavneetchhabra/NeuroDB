"""Portable evidence controls, including the separate permission boundary for SAP."""

from collections import Counter
import csv
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from apps.api.neurodb.real_workloads import grid, REAL
from experiments import real_runtime as real, salt
from experiments.download import fetch
from experiments.publish import redact


class RealRuntimeTests(unittest.TestCase):
    def test_distinct_groups(self):
        for source in REAL:
            configs = grid(source)
            self.assertEqual(
                Counter(split for split, _, _ in configs.values()),
                dict(train=36, validation=12, reserved=4),
            )
            signatures = set()
            ranges = {}
            for split, template, params in configs.values():
                low, high = params["low"], params["high"]
                self.assertLess(low, high)
                signatures.add((template, low, high))
                self.assertEqual(ranges.setdefault((low, high), split), split)
                self.assertEqual(split == "reserved", template == "histogram")
            self.assertEqual(len(configs), len(signatures))
        with self.assertRaises(ValueError):
            grid("rel-salt")

    def test_no_authorization_or_forged_file(self):
        with self.assertRaises(SystemExit):
            fetch("salt")
        with TemporaryDirectory() as tmp, patch.object(
            salt, "raw", return_value=Path(tmp) / "raw"
        ):
            self.assertIsNone(salt.verified())
            for name in (salt.DOC, salt.ITEM):
                (Path(tmp) / name).write_bytes(b"wrong bytes")
            with self.assertRaisesRegex(ValueError, "Unverified bytes"):
                salt.fetch_authorized(Path(tmp))
            self.assertFalse((Path(tmp) / "raw" / salt.DOC).exists())

    def test_minimal_projections(self):
        for src, data, expected in [
            ("olist", "event,amount,method\nsecret,100,boleto\n", ["100", "boleto"]),
            ("rel-f1", "event,day,link\nsecret,2000-01-01,x\n", ["2000-01-01"]),
            ("salt", "day_offset,items,customer\n34,5,secret\n", ["34", "5"]),
        ]:
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "data.csv"
                path.write_text(data)
                out = StringIO()
                real.projection(src, path, out)
                self.assertEqual(list(csv.reader(StringIO(out.getvalue()))), [expected])

    def test_reject_foreign_or_missing_evidence(self):
        with TemporaryDirectory() as tmp, patch.object(real, "ROOT", Path(tmp)):
            self.assertEqual(real.training_table("olist"), [])
            with self.assertRaises(ValueError):
                real.training_table("unknown")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            real.check({"group": "other"}, "olist", 42, "grouped-00", dict(rows=10))
        with self.assertRaises(ValueError):
            redact(dict(source="salt", seed=42, task="ranking", state="pending"))

    def test_excludes_mismatched_inputs(self):
        with patch.object(salt, "verified", return_value=None):
            with self.assertRaises(ValueError):
                real.source_info("salt", 42)
        self.assertEqual(str(salt.calendar_day("20200131080000")), "2020-01-31")
        with self.assertRaises(ValueError):
            salt.calendar_day("unknown")
