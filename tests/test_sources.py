import csv
from zipfile import ZipFile
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments import dashboard, download, prepare


class SourceTests(unittest.TestCase):
    def test_access_and_cache_fail_closed(self):
        with patch.object(download.subprocess, "run") as run:
            with self.assertRaises(SystemExit):
                download.fetch("salt")
            with tempfile.TemporaryDirectory() as tmp, patch.object(
                download, "BASE", Path(tmp)
            ):
                folder = download.raw("olist")
                folder.mkdir(parents=True)
                (folder / "olist.zip").write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    download.fetch("olist")
            run.assert_not_called()

    def test_bad_source_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for payment in (
                "absent,1,10,cash",
                "a,1,1.001,cash",
                "a,1,2,cash\na,1,2,cash",
            ):
                with self.subTest(payment=payment):
                    with ZipFile(folder / "olist.zip", "w") as z:
                        z.writestr(
                            "olist_orders_dataset.csv",
                            "order_id,order_purchase_timestamp\na,2020-01-01\n",
                        )
                        z.writestr(
                            "olist_order_payments_dataset.csv",
                            "order_id,payment_sequential,payment_value,payment_type\n"
                            + payment
                            + "\n",
                        )
                    with self.assertRaises(ValueError):
                        prepare.olist(folder)

    def test_grouped_chronology(self):
        with self.assertRaises(ValueError):
            prepare.split([("2001", "a"), ("2008", "b"), ("2011", "a")], "rel-f1")

    def test_seeded_mask_and_label_isolation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            download, "BASE", Path(tmp)
        ):
            folder = download.raw("olist")
            folder.mkdir(parents=True)
            records = [
                (f"2020-01-{i:02}", i, i, 100, "cash")
                for i in range(1, 26)
                for _ in range(2)
            ]
            with patch.object(prepare, "olist", return_value=(records, {})), patch.dict(
                download.SOURCES["olist"], files={}
            ):
                prepare.prepare("olist", 11)
                result = dashboard.audit("olist", 11)
                self.assertEqual(sum(result["splits"].values()), 50)
                self.assertEqual(sum(result["masked"].values()), 6)
                self.assertNotIn("order_id", json.dumps(result))
                with self.assertRaises(FileExistsError):
                    prepare.prepare("olist", 11)
                path = folder.parent / "prepared-v1-11"
                with tempfile.TemporaryDirectory() as repeat, patch.object(
                    download, "BASE", Path(repeat)
                ):
                    download.raw("olist").mkdir(parents=True)
                    prepare.prepare("olist", 11)
                    replica = download.raw("olist").parent / path.name
                    for f in path.rglob("*.csv"):
                        self.assertEqual(
                            f.read_bytes(), (replica / f.relative_to(path)).read_bytes()
                        )
                observed = path / "observed/train.csv"
                with observed.open() as f:
                    rows = list(csv.reader(f))
                target = next(i for i, r in enumerate(rows) if not r[-1])
                rows[target][-1] = dashboard.read(path / "clean/train.csv")[target - 1][
                    -1
                ]
                with observed.open("w") as f:
                    csv.writer(f).writerows(rows)
                with self.assertRaisesRegex(ValueError, "sibling leakage"):
                    dashboard.audit("olist", 11)
