"""No publisher data required. Exercise the importer on tiny, explicitly synthetic Parquet files."""

from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import unittest
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq
from . import salt


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.raw = self.folder / "raw"
        self.start = date(2018, 1, 1)
        self.docs = dict(
            SALESDOCUMENT=list(range(500)),
            CREATIONTIMESTAMP=[self.start + timedelta(days=i) for i in range(500)],
            CUSTOMER=["sensitive"] * 500,
        )
        self.items = dict(SALESDOCUMENT=list(range(500)), SALESDOCUMENTITEM=[1] * 500)
        self.patch = patch.object(salt, "raw", return_value=self.raw)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def fixture(self):
        pq.write_table(pa.table(self.docs), self.folder / salt.DOC)
        pq.write_table(pa.table(self.items), self.folder / salt.ITEM)
        return patch.dict(
            salt.INFO,
            files={k: salt.digest(self.folder / k) for k in [salt.ITEM, salt.DOC]},
        )

    def test_without_login(self):
        with patch("huggingface_hub.get_token", return_value=None), patch(
            "huggingface_hub.hf_hub_download"
        ) as call:
            with self.assertRaises(PermissionError):
                salt.fetch_authorized()
            call.assert_not_called()

    def test_authorized_download_uses_pinned_training_files(self):
        self.docs["CreationDate"] = self.docs.pop("CREATIONTIMESTAMP")

        def download(
            repo_id, *, filename, local_dir, revision, token, repo_type, cache_dir
        ):
            self.assertEqual((repo_id, repo_type), ("SAP/SALT", "dataset"))
            self.assertEqual(revision, salt.INFO["version"])
            self.assertIs(token, True)
            shutil.copyfile(self.folder / filename, local_dir / filename)

        with self.fixture(), patch(
            "huggingface_hub.get_token", return_value="mock"
        ), patch("huggingface_hub.hf_hub_download", side_effect=download) as call:
            report = salt.prepare()
            self.assertEqual(call.call_count, 2)
            self.assertEqual(report["columns"][0][-1], "CreationDate")
            self.assertEqual(salt.prepare(), report)
            self.assertEqual(call.call_count, 2)

    def test_validated_projection_and_replay(self):
        with self.fixture():
            result = salt.prepare(self.folder)
            self.assertEqual(salt.prepare(self.folder), result)
            self.assertEqual(
                salt.public_summary(), dict(train=400, validation=100, items=500)
            )
            train = self.folder / salt.VERSION / "train.csv"
            self.assertEqual(train.read_text().splitlines()[0], "day_offset,items")
            self.assertNotIn("sensitive", train.read_text())
            train.write_text("changed")
            with self.assertRaises(ValueError):
                salt.verified()

    def test_split_integrity_and_model_provenance(self):
        with self.fixture():
            manifest = salt.prepare(self.folder)
            report = dict(
                records=[dict(source="salt")],
                inputs={salt.VERSION: salt.manifest_digest()},
            )
            salt.check_run(report)
            path = self.folder / salt.VERSION / "manifest.json"
            manifest["items"] += 1
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "totals"):
                salt.public_summary()
            with self.assertRaisesRegex(ValueError, "manifest changed"):
                salt.check_run(report)
            manifest["items"] -= 1
            manifest["days"] -= 1
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "chronology"):
                salt.verified()

    def test_duplicate_or_orphan(self):
        for key in [501, 1]:
            self.items["SALESDOCUMENT"][0] = key
            with self.fixture():
                with self.assertRaisesRegex(ValueError, "Orphan"):
                    salt.project(self.folder, self.folder)

    def test_schema_change(self):
        del self.docs["CREATIONTIMESTAMP"]
        with self.fixture(), self.assertRaisesRegex(
            ValueError, "Unsupported normalized"
        ):
            salt.prepare(self.folder)
