"""Portable S07 guards, independent of optional training packages."""

import json
import tempfile
import unittest

from datetime import datetime
from pathlib import Path

from apps.api.neurodb.ranking import (
    load_ranker,
    PAIR_FIELDS,
    candidate_scores,
    pair_inputs,
)
from apps.api.neurodb.workloads import grid, parameters
from experiments.features import receipt_examples, race_examples
from experiments.projections import history
from experiments.runtime import pre_execution
from experiments.training_data import read
from experiments.publish import redact
from experiments.validation import rank_credit, regression


class Baselines(unittest.TestCase):
    def test_t22_invalid_bundles_fall_back(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rank.json"
            self.assertIsNone(load_ranker(path))
            for data in (
                "invalid",
                "{}",
                json.dumps(
                    dict(
                        fields=PAIR_FIELDS,
                        format="pair-trees-v1",
                        trees=[[[0, 0, 0, 0]]],
                    )
                ),
            ):
                path.write_text(data)
                self.assertIsNone(load_ranker(path))
        self.assertEqual(candidate_scores({}, "old", ("new", [])), {})
        self.assertEqual(candidate_scores({}, None, None), {})

    def test_t23_visible_history(self):
        rows = [
            dict(event=str(i), day=f"2004-02-0{i}", race=str(i), driver="d", link=team)
            for i, team in enumerate(("A", "", "B"), 1)
        ]
        self.assertEqual(
            history(rows, "2004-02-03"),
            {(("event", "1"), ("target", "A")), (("target", "A"), ("event", "1"))},
        )
        original = race_examples(rows)[0]
        self.assertEqual(original["candidates"], ["A"])
        rows[-1]["link"] = "future"
        rows[-1]["day"] = "2004-02-02"
        self.assertEqual(race_examples(rows)[0], original)
        with self.assertRaises(ValueError):
            race_examples([{**rows[0], "points": 100}])

    def test_t23_candidate_features_ignore_ids_positions_and_future(self):
        def build(ids, reverse):
            common = dict(day="2026-10-01", amount="10000", merchant=ids[0])
            orders = [
                dict(common, city="Pune", link=key, customer=ids[1], minute=m)
                for key, m in zip(ids[2:5], (40, 50, 61))
            ]
            payment = dict(common, event=ids[5], reference=ids[6], minute=60, link="")
            later = dict(
                payment, event=ids[7], minute=62, link=ids[2], reference=ids[8]
            )
            events = [later, payment] if reverse else [payment]
            return receipt_examples(orders[::-1] if reverse else orders, events)[0]

        a = build("abcdefghi", False)
        b = build("987654321", True)
        self.assertEqual(len(a["pairs"]), 2)
        self.assertEqual(a["values"], b["values"])
        self.assertEqual(a["pairs"], b["pairs"])
        self.assertEqual(
            a["pairs"], pair_inputs(datetime(2026, 10, 1, 1), 10000, [20, 10])
        )
        self.assertNotEqual(a["candidates"], b["candidates"])

    def test_t23_time_inputs_and_heldout_guard(self):
        with self.assertRaises(ValueError):
            read(Path("."), "test")
        estimate = {
            "Node Type": "Seq Scan",
            "Plan Rows": 3,
            "Total Cost": 4,
            "Plan Width": 8,
        }
        record = {"estimate": estimate, "instrumented": {"Execution Time": 100}}
        counts = {"capture": 10, "store_order": 12}
        before = pre_execution(record, counts)
        estimate["Actual Rows"] = 100000
        record["instrumented"]["Execution Time"] = 200
        self.assertEqual(before, pre_execution(record, counts))
        self.assertNotIn(100000, before)

    def test_t24_repeat_groups(self):
        seen = {}
        for key, (split, template, _, _) in grid().items():
            for seed in (42, 73, 101):
                params = parameters(key, seed)
                params.pop("dataset_id")
                signature = json.dumps(params, sort_keys=True)
                self.assertEqual(seen.setdefault(signature, split), split)
            if template == "Q3" or key.endswith("wide"):
                self.assertEqual(split, "reserved")
        self.assertEqual(len(seen), len(grid()))

    def test_credit_keeps_missed_targets_and_ties(self):
        self.assertEqual(rank_credit([], [], "x"), (0, 0, 0, 0))
        self.assertEqual(rank_credit(["a", "b"], [1, 1], "b"), (1, 0.5, 1, 0.75))
        self.assertEqual(rank_credit(["a", "b"], [1, 1], "x"), (0, 0, 0, 0))
        self.assertEqual(regression([0.05], [0.01])["q_error"], 1)
        with self.assertRaises(ValueError):
            regression([0], [1])

    def test_export_rejects_unaudited_fields(self):
        base = dict(
            task="ranking",
            source="synthetic",
            seed=42,
            state="pending",
            private_truth="x",
        )
        self.assertNotIn("private_truth", redact(base))
        with self.assertRaises(ValueError):
            redact(dict(base, source="salt"))


class InvalidEvaluation(unittest.TestCase):
    def test_empty_ranking(self):
        from experiments.validation import ranking
        with self.assertRaises(ValueError):
            ranking([], [], {})
