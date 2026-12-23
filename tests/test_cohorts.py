import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments import cohorts, controls, dashboard, freeze, measure, projections


class CohortChecks(unittest.TestCase):
    def test_t31_gated_aliases_and_unknown_tasks(self):
        for source in ("salt", "rel-salt", "campus-v1"):
            with self.assertRaises(ValueError):
                freeze.freeze(source, 42)
            self.assertFalse(projections.eligible(source, "sql"))
        self.assertFalse(projections.eligible("olist", "receipt_link"))
        self.assertFalse(projections.eligible("rel-f1", "shared_amount"))
        self.assertTrue(projections.eligible("olist", "shared_amount"))
        self.assertTrue(projections.eligible("synthetic", "shared_amount"))

    def test_t32_clean_foreign_keys_and_times(self):
        order = dict(link="a", merchant="m", day="2026-11-12", minute=10, amount=1)
        p = dict(order, event="p")
        for bad in (
            dict(link="x"),
            dict(minute=41),
            dict(amount=10),
            dict(merchant="z"),
        ):
            with self.assertRaises(ValueError):
                cohorts.corrupt([order], [{**p, **bad}], 42)

    def test_t33_edges_and_scrambling(self):
        rows = [
            dict(day=d, event=k, amount=10, link=v)
            for d, k, v in [
                ("01", "a", "x"),
                ("01", "b", ""),
                ("02", "c", "z"),
                ("03", "d", "y"),
            ]
        ]
        a = ("event", "a")
        b = ("target", "x")
        self.assertEqual(projections.history(rows, "02"), {(a, b), (b, a)})
        cohorts.check_edges(rows)
        changed = projections.scramble(rows, 42, ["event", "link"])
        self.assertEqual(
            projections.amount_inputs(changed), projections.amount_inputs(rows)
        )
        with patch.object(cohorts, "history", return_value={(b, ("event", "b"))}):
            with self.assertRaisesRegex(ValueError, "edge"):
                cohorts.check_edges(rows)

    def test_t33_copies_and_collision_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = cohorts.synthetic(root, 73, count=2000)
            seen = set()
            for part in dashboard.SPLITS:
                name = part + ".csv"

                def read(layer, file=name):
                    with (root / layer / file).open(newline="") as f:
                        return list(csv.DictReader(f))

                clean = {r["event"]: r for r in read("clean")}
                observed = read("observed")
                truth = read("private_truth")
                hidden = [r for r in observed if not r["link"]]
                self.assertEqual(len(hidden), result["masked"][part])
                self.assertTrue(all(clean[r["event"]]["link"] for r in hidden))
                self.assertEqual(len(truth), len({r["event"] for r in truth}))
                links = {r["link"] for r in read("observed", "orders-" + name)}
                self.assertFalse(links & seen)
                seen.update(links)
                self.assertTrue(
                    all(not r["link"] or r["link"] in links for r in observed)
                )
                self.assertEqual(set(read("shared_observed")[0]), {"event", "amount"})
                self.assertFalse(set(observed[0]) & {"kind", "answer", "clean"})

    def test_t34_fields(self):
        counts = dict(train=10, validation=4, test=5)
        item = dict(
            seed=42, splits=counts, masked=counts, private_truth="leak", accuracy=1
        )
        public = dashboard.public_counts(item)
        self.assertEqual(set(public), {"seed", "masked", "splits"})
        with self.assertRaises(ValueError):
            dashboard.public_counts(dict(item, masked={**counts, "test": 6}))
        with self.assertRaises(ValueError):
            dashboard.public_counts(dict(item, seed="hidden label"))

    def test_t35_refuse_invalid_measurements(self):
        for data in [
            {},
            dict(
                protocol="source-lab-v1",
                state="complete",
                seed=42,
                source="olist",
                split="train",
                rows=3,
                decision="consider",
                equal=True,
            ),
        ]:
            with self.assertRaises(ValueError):
                measure.validate(data, "olist", 42, 3)

    def test_t35_freeze_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            freeze, "BASE", Path(tmp)
        ):
            first = freeze.freeze("synthetic", 42)
            self.assertEqual(first, freeze.freeze("synthetic", 42))
            path = freeze.location("synthetic", 42)
            (path / "observed/unknown.csv").write_text("unexpected")
            with self.assertRaises(ValueError):
                freeze.verify_frozen("synthetic", 42)

    def test_blind_generation(self):
        seeds = set()
        for i, kind in enumerate(controls.KINDS):
            data, label = controls.blind_case(i, kind)
            self.assertEqual((data, label), controls.blind_case(i, kind))
            self.assertNotIn("answers", json.dumps(data))
            self.assertEqual(
                set(label["answers"]), {r["payment_id"] for r in data["captures"]}
            )
            self.assertNotIn(data["case"], seeds)
            seeds.add(data["case"])
