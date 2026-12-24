import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.evaluate import source_revision
from infra.release import check


class Release(unittest.TestCase):
    def test_source_zip_revision_without_git(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "REVISION").write_text("a" * 40)
            self.assertEqual(source_revision(root), "a" * 40)
            (root / "REVISION").write_text("wrong")
            with self.assertRaises(ValueError):
                source_revision(root)

    def test_excludes_local_and_generated_files(self):
        for name in [
            ".env",
            "config/.env.dev",
            "private_truth/readme.md",
            "runs/all.json",
            "source.parquet",
            "weights.pt",
            "apps/web/src/evidence.local.json",
            "../new.txt",
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                check(name, b"{}")

    def test_credentials_and_copied_result_rows(self):
        check(".env.example", b"REVIEWER_TOKEN=")
        check("contracts/experiments.csv", b"header")
        for path, value in [
            (".env.example", b"REVIEWER_TOKEN=abc"),
            ("x.py", b"OPERATOR_TOKEN=" + b"a" * 64),
            ("contracts/experiments.csv", b"header\nresult"),
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                check(path, value)
