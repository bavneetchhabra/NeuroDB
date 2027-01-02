import json
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from apps.api.neurodb import csv_models, drift, forest
from apps.api.neurodb.csv_samples import sample, NAMES
from apps.api.neurodb.csv_data import inspect
from apps.api.neurodb.proof import analyze
from apps.api.neurodb.compatibility import assess, from_csv, project, NO, ABSENT, LACK
from experiments.features import receipt_examples


def assess_sample(name="compatible", *, source=None, mapping=None, **kwargs):
    report, clean = inspect(source or sample(name), mapping or {})
    return assess(
        dict(schema=report["files"], domain="receipts", mode="auto") | kwargs,
        *from_csv(clean),
        errors=report["errors"],
        infer=True,
    )


def corrected(name, links=3, retries=False, mode="auto"):
    """The same corrections as a reviewed version and as a file that was always right."""
    report, clean = inspect(sample(name), {})
    orders, payments = from_csv(clean)
    times = [p.time for p in payments.values()]
    case = analyze(orders, payments, min(times), max(times) + timedelta(seconds=1))
    taken, chosen = set(), {}
    for f in case["findings"]:
        free = [c["order_id"] for c in f["candidates"] if c["order_id"] not in taken]
        if f["kind"] == "missing_link" and free and len(chosen) < links:
            chosen[f["payment_id"]] = free[-1]
            taken.add(free[-1])
    gone = set(case["duplicate_preview"]) if retries else set()
    kept = {k: p for k, p in payments.items() if k not in gone}
    reviewed = {k: replace(p, assigned=chosen.get(k)) for k, p in kept.items()}
    right = {k: replace(p, observed=chosen.get(k, p.observed)) for k, p in kept.items()}
    profile = dict(schema=report["files"], domain="receipts", mode=mode)
    return profile, orders, payments, reviewed, right, chosen, gone


class CsvCompatibility(unittest.TestCase):
    def test_strict_validation(self):
        source = sample("compatible")
        for col, val in [
            ("currency", "EUR"),
            ("amount", "4.509"),
            ("amount", "abc"),
            ("captured_at", "2026-10-01T00:00:00"),
            ("merchant_id", ""),
        ]:
            lines = source["payments"].splitlines()
            fields = lines[1].split(",")
            fields[lines[0].split(",").index(col)] = val
            lines[1] = ",".join(fields)
            with self.subTest(col=col, val=val):
                a = assess_sample(source=source | dict(payments="\n".join(lines)))
                self.assertEqual(a["models"]["anomaly"]["status"], NO)
                self.assertFalse(a["active"])
        self.assertFalse(assess_sample(mapping={"orders": {}})["eligible"])
        report, _ = inspect(source, {})
        labels = report["files"]["payments"]["mapping"]
        self.assertFalse(
            assess_sample(mapping={"payments": labels | dict(order_id="")})["eligible"]
        )
        self.assertFalse(
            assess_sample(
                source=source
                | dict(payments=source["payments"].replace("amount", "amount_paise")),
                mapping={"payments": labels | dict(amount="amount_paise")},
            )["active"]
        )
        with self.assertRaises(ValueError):
            inspect(
                source | dict(orders=source["orders"].replace("INR", "=1+1", 1)), {}
            )

    def test_no_local_model(self):
        with patch.object(csv_models, "REFERENCE", Path("missing-artifact")):
            data = assess_sample()
            self.assertEqual(data["models"]["ranking"]["status"], ABSENT)
            self.assertFalse(data["active"] or data["drift"])

    def test_no_domain_or_seconds(self):
        with patch.object(forest, "score", side_effect=AssertionError):
            for data in (
                assess_sample(domain="other"),
                assess_sample("incompatible"),
                assess_sample(mode="rules"),
            ):
                self.assertEqual(data["mode"], "rules")

    def test_corrected_version_reads_reviewed_links(self):
        _, orders, payments, reviewed, right, chosen, gone = corrected(
            "retries", retries=True
        )
        self.assertEqual((len(chosen), len(gone)), (3, 1))
        self.assertEqual(project(orders, reviewed), project(orders, right))
        self.assertNotEqual(project(orders, reviewed), project(orders, payments))

    def test_event_projection(self):
        for name in NAMES:
            report, clean = inspect(sample(name), {})
            self.assertFalse(report["invalid"])
        orders, payments = from_csv(clean)
        rows, events = project(orders, payments)
        training = [
            dict(
                customer="unused",
                link=o.id,
                city=o.city,
                amount=o.amount,
                merchant=o.merchant,
                day=o.time.date().isoformat(),
                minute=o.time.hour * 60 + o.time.minute,
            )
            for o in orders.values()
        ]
        self.assertEqual(rows, receipt_examples(training, events))
        self.assertEqual(rows, project(orders, payments)[0])
        ref = drift.reference(rows, events)
        self.assertFalse(any(c["warning"] for c in drift.compare(rows, events, ref)))
        shifted = [dict(r, values=[20, *r["values"][1:]]) for r in rows]
        self.assertTrue(drift.compare(shifted, events, ref)[0]["warning"])
        self.assertIsNone(drift.compare(rows[:29], events[:29], ref)[0]["gap"])


@unittest.skipUnless(csv_models.REFERENCE.exists(), "local S07 exports absent")
class PublishedModels(unittest.TestCase):
    def test_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "reference.json"
            meta = json.loads(csv_models.REFERENCE.read_text())
            meta["models"]["ranking"]["fields"].reverse()
            path.write_text(json.dumps(meta))
            with patch.object(csv_models, "REFERENCE", path):
                result = assess_sample()
                self.assertEqual(result["active"], ["anomaly"])
                self.assertIn("order mismatch", result["models"]["ranking"]["reason"])
            with patch.object(csv_models, "FOREST", Path(d) / "absent"):
                self.assertEqual(assess_sample()["active"], ["ranking"])

    def test_hard_gates(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "reference.json"
            for key in ("preprocessing", "reference", "version"):
                meta = json.loads(csv_models.REFERENCE.read_bytes())
                if key == "version":
                    meta["models"]["ranking"]["version"] = "wrong"
                elif key == "reference":
                    del meta["reference"]["features"]["log_amount"]
                else:
                    meta[key] = "future"
                path.write_text(json.dumps(meta))
                with patch.object(csv_models, "REFERENCE", path):
                    a = assess_sample()
                    self.assertNotIn("ranking", a["active"])
                    if key != "version":
                        self.assertFalse(a["active"] or a["drift"])
        files = sample("compatible")

        def huge(csv):
            rows = csv.splitlines()
            for i in range(1, len(rows)):
                parts = rows[i].split(",")
                parts[2] = str(int(float(parts[2]) * 100))
                rows[i] = ",".join(parts)
            return "\n".join(rows)

        with patch.object(forest, "score", side_effect=AssertionError):
            self.assertFalse(
                assess_sample(source={k: huge(v) for k, v in files.items()})["eligible"]
            )

    def test_published(self):
        self.assertEqual(assess_sample("partial")["models"]["ranking"]["status"], LACK)
        self.assertEqual(assess_sample("partial")["active"], ["anomaly"])
        a = assess_sample()
        self.assertEqual(a, assess_sample())
        self.assertEqual(a["active"], ["anomaly", "ranking"])
        self.assertTrue(a["groups"])
        r = a["anomalies"]["top"][0]
        result = forest.why(csv_models.load_models()[1]["anomaly"], r["values"])
        self.assertAlmostEqual(result["anomaly"], r["score"])
        self.assertAlmostEqual(
            result["base"] + sum(result["effects"]), result["output"]
        )
        self.assertTrue(
            next(
                c
                for c in assess_sample("retries")["drift"]
                if c["feature"] == "exact_retry_rate"
            )["uploaded"]
            > 0
        )

    def test_corrected_version_scores_like_a_correct_file(self):
        for name, retries in (("compatible", False), ("retries", True)):
            profile, orders, payments, reviewed, right, chosen, gone = corrected(
                name, retries=retries
            )
            before = assess(profile, orders, payments, infer=True)
            after = assess(profile, orders, reviewed, version=2, infer=True)
            self.assertEqual(
                after.pop("reviewed"),
                dict(version=2, links=len(chosen), excluded=len(gone)),
            )
            self.assertEqual(after, assess(profile, orders, right, infer=True))
            self.assertEqual(after["active"], ["anomaly", "ranking"])
            self.assertFalse(chosen.keys() & after["groups"].keys())
            self.assertTrue(after["groups"].items() <= before["groups"].items())
            self.assertNotIn("reviewed", before)

    def test_corrected_version_is_checked_again(self):
        profile, orders, _, reviewed, *_ = corrected("compatible")
        few = dict(list(reviewed.items())[: drift.MINIMUM - 1])
        with patch.object(forest, "score", side_effect=AssertionError):
            for rows, options in (
                (few, {}),
                (reviewed, dict(schema={})),
                (reviewed, dict(domain="other")),
                (reviewed, dict(mode="rules")),
            ):
                result = assess(profile | options, orders, rows, version=1, infer=True)
                self.assertFalse(result["active"])
        # An assigned link must pass the same merchant and time checks as an imported one.
        pid, p = next((k, p) for k, p in reviewed.items() if p.assigned)
        late = next(o.id for o in orders.values() if o.time > p.time)
        odd = reviewed | {pid: replace(p, assigned=late)}
        warnings = assess(profile, orders, odd, version=1)["models"]["anomaly"]["warnings"]
        self.assertIn("1 unverified order references or times.", warnings)
        # A correction can also unlock models that the original links could not support.
        hidden = {k: replace(p, observed=None) for k, p in reviewed.items()}
        fixed = {k: replace(p, assigned=reviewed[k].target) for k, p in hidden.items()}
        self.assertFalse(assess(profile, orders, hidden)["eligible"])
        self.assertIn("anomaly", assess(profile, orders, fixed, version=1)["eligible"])
