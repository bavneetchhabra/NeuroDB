import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from experiments.evaluate import source_revision
from infra import release
from infra.release import check, local_secrets


class Release(unittest.TestCase):
    def test_source_zip_revision_without_git(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "REVISION").write_text("a" * 40)
            self.assertEqual(source_revision(root), "a" * 40)
            (root / "REVISION").write_text("wrong")
            with self.assertRaises(ValueError):
                source_revision(root)

    def test_incomplete_evaluation_cannot_be_packaged(self):
        archive = BytesIO()
        # Simulate an archive that lost the scoring step during packaging.
        with ZipFile(archive, "w") as z:
            sources = {
                p.relative_to(release.ROOT).as_posix()
                for p in (release.ROOT / "experiments").glob("*.py")
            }
            sources.update(release.SCREENSHOTS)
            for name in sorted(release.ALLOW_JSON | release.SPECIAL | sources):
                if name != "experiments/results.py":
                    z.writestr("NeuroDB/" + name, (release.ROOT / name).read_bytes())
        with TemporaryDirectory() as tmp, patch.object(release, "ROOT", Path(tmp)):
            with patch.object(
                release.subprocess,
                "check_output",
                side_effect=[b"", b"a" * 40, archive.getvalue()],
            ):
                with self.assertRaisesRegex(ValueError, r"experiments/results\.py"):
                    release.build()
            self.assertFalse((Path(tmp) / "artifacts").exists())

    def test_only_reviewed_fixture_screenshots_ship(self):
        for name in release.SCREENSHOTS:
            image = (release.ROOT / name).read_bytes()
            check(name, image)
            with self.assertRaisesRegex(ValueError, "Unreviewed screenshot"):
                check(name, image + b"unreviewed")
            with self.assertRaisesRegex(ValueError, "Unreviewed file"):
                check("docs/images/other.jpg", image)

    def test_excludes_local_and_generated_files(self):
        for name in [
            ".env",
            "config/.env.dev",
            "private_truth/readme.md",
            "runs/all.json",
            "docs/scratch.md",
            "notes.md",
            "source.parquet",
            "weights.pt",
            "apps/web/src/evidence.local.json",
            "../new.txt",
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                check(name, b"{}")

    def test_unapproved_locations_and_disguised_data(self):
        for path, payload in [
            ("apps/web/public/observations.txt", b"rows"),
            ("scratch/labels.py", b"labels=[]"),
            ("contracts/export.sql", b"select 1"),
            ("docs/guide.md", b"event,kind,link,amount\n"),
            ("docs/datasets.md", b"order_id,payment_sequential,payment_type\n"),
            ("apps/api/migrations/versions/0999.sql", b"COPY captures FROM stdin;\n"),
            ("experiments/outputs.py", b"binary\x00"),
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                check(path, payload)

    def test_local_values_checked_even_without_variable_names(self):
        with TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            self.assertEqual(local_secrets(env), ())
            env.write_text('REVIEWER_TOKEN="example-value"\nANALYSIS_SECONDS=2\n')
            values = local_secrets(env)
            self.assertEqual(values, (b"example-value",))
            check("README.md", b"2 seconds", values)
            with self.assertRaises(ValueError) as ex:
                check("README.md", b"Copied example-value into a note", values)
            self.assertNotIn("example-value", str(ex.exception))

    def test_credentials_and_copied_result_rows(self):
        check(".env.example", b"REVIEWER_TOKEN=")
        check("contracts/experiments.csv", b"header")
        for path, value in [
            (".env.example", b"REVIEWER_TOKEN=abc"),
            ("tests/x.py", b"OPERATOR_TOKEN=" + b"a" * 64),
            ("contracts/experiments.csv", b"header\nresult"),
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                check(path, value)
