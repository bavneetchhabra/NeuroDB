"""Portable tests for evidence integrity. All inputs here are synthetic."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from apps.api.neurodb.metrics import decide, features, summarize
from experiments import runtime
from experiments.download import digest
from experiments.results import audit_runtime, score, verified


def samples(a, b):
    return summarize(
        [{"order": "AB" if i % 2 == 0 else "BA", "a": a, "b": b} for i in range(30)]
    )


def trial():
    estimate = {
        "Node Type": "Seq Scan",
        "Total Cost": 2,
        "Plan Rows": 4,
        "Plan Width": 8,
    }
    plan = dict(
        estimate=estimate,
        features=features(estimate),
        instrumented={"Execution Time": 1},
    )
    record = dict(
        group="Q1-wide",
        grid=runtime.PROTOCOL,
        generator="research-v1",
        input_hashes=["fixture"],
        parameters=json.loads(
            json.dumps(runtime.parameters("Q1-wide", 42)).replace("+00:00", "Z")
        ),
        variant="idx_capture_time",
        seed=42,
        state="complete",
        equal=True,
        plans={"a": plan, "b": plan},
        reads=samples(10, 8),
        writes=samples(10, 11),
        placebo=samples(10, 10),
        build_ms=2,
        index_bytes=4096,
    )
    record.update(decide(record))
    return record


class EvidenceIntegrity(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.record = trial()
        self.log = self.folder / "42/Q1-wide.json"
        self.log.parent.mkdir()
        self.log.write_text(json.dumps(self.record))
        pair = [
            dict(
                group="Q1-wide",
                template="Q1",
                variant=variant,
                seed=42,
                median_ms=median,
                evidence=digest(self.log),
                gain_pct=self.record["gain_pct"],
                write_loss_pct=self.record["write_loss_pct"],
                index_bytes=4096,
                unseen_template=False,
                predictions=dict(median=9, cost=8, xgboost=9),
                values=[0.5],
            )
            for variant, median in [("baseline", 10), ("idx_capture_time", 8)]
        ]
        self.job = dict(
            task="runtime", source="synthetic", seed=42, rows=pair, seconds=1
        )
        self.enterContext(patch.object(runtime, "ROOT", self.folder))
        grid = {"Q1-wide": runtime.grid()["Q1-wide"]}
        self.enterContext(patch.object(runtime, "grid", return_value=grid))
        self.enterContext(
            patch.object(runtime, "inputs", return_value=([], ["fixture"]))
        )

    def test_reserved_pair_matches_both_layouts_and_costs(self):
        audit_runtime([self.job])
        left, right = self.job["rows"]
        for change in (
            dict(variant="unknown"),
            dict(variant="baseline"),
            dict(seed=73),
            dict(template="Q3"),
            dict(gain_pct=100),
            dict(write_loss_pct=0),
            dict(index_bytes=1),
            dict(median_ms=42),
        ):
            altered = dict(self.job, rows=[left, dict(right, **change)])
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit_runtime([altered])

    def test_completed_runtime_source_cannot_silently_disappear(self):
        with self.assertRaisesRegex(ValueError, "runtime coverage"):
            audit_runtime([], required_sources={"synthetic"})
        with self.assertRaisesRegex(ValueError, "runtime coverage"):
            audit_runtime([self.job], required_sources={"synthetic"})
        audit_runtime([], required_sources=set())

    def test_modified_decision_cannot_override_paired_timings(self):
        runtime.check(self.record, 42, "Q1-wide", ["fixture"])
        self.record["gain_pct"] = 100
        with self.assertRaises(ValueError):
            runtime.check(self.record, 42, "Q1-wide", ["fixture"])

    def test_nonequal_results_invalid_even_with_matching_medians(self):
        self.log.write_text(json.dumps(dict(self.record, equal=False)))
        for row in self.job["rows"]:
            row["evidence"] = digest(self.log)
        with self.assertRaises(ValueError):
            audit_runtime([self.job])

    def test_runtime_export_omits_unreviewed_fields(self):
        row = self.job["rows"][0]
        row["internal_note"] = "private-marker"
        row["predictions"]["debug"] = "private-marker"
        result = score(self.job, {})
        self.assertNotIn("private-marker", json.dumps(result))
        self.assertEqual(result["trials"][0]["predictions"]["median"], 9)

    def test_checksum_list_must_cover_the_evaluation(self):
        for name in ("opened.json", "complete.json"):
            (self.folder / name).write_text("{}")
            with self.subTest(name=name), self.assertRaises(ValueError):
                verified(self.folder, name)
