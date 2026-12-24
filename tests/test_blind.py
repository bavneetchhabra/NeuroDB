"""T25 and T26. Portable checks use independent small examples, never held-out labels."""

from csv import DictReader
from io import StringIO
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from apps.api.neurodb.decision import questions
from experiments import blind
from experiments.controls import blind_case
from experiments.export import measurements, verify_files
from experiments.results import compare, score, audit_runtime


def example(kind, seed=814):
    data, truth = blind_case(seed, kind)
    case = blind.solve(data)
    ranks = {
        pid: {order: 0 for order in orders} for pid, orders in questions(case).items()
    }
    return data, truth, case, ranks


class Blind(unittest.TestCase):
    def test_unseen_and_reproducible(self):
        fresh = list(blind.fresh_cases())
        self.assertEqual(fresh, list(blind.fresh_cases()))
        self.assertGreaterEqual(len(fresh), 100)
        self.assertEqual(len({d["case"] for d, _ in fresh}), len(fresh))
        for data, truth in fresh:
            self.assertGreater(truth["seed"], 911109)
            self.assertFalse({"seed", "kind", "answers"} & data.keys())
            for p in data["captures"]:
                pid = p["payment_id"]
                if p["observed_order_id"] is None:
                    self.assertNotIn(truth["answers"][pid], p.values())

    def test_t25_choice_precedes_oracle_and_zero_budget_is_blind(self):
        data, truth, case, ranks = example("irrelevant_large")
        city = data["city"]
        seen = []

        def reveal(pid):
            seen.append(pid)
            return truth["answers"][pid]

        original = blind.interval(case)
        for method in blind.POLICIES:
            self.assertEqual(
                blind.play(case, city, method, ranks, Random(0), 0, reveal),
                ([], original),
            )
        self.assertFalse(seen)
        largest, end = blind.play(case, city, "largest", ranks, Random(0), 1, reveal)
        self.assertEqual(end, original)
        best, end = blind.play(case, city, "guaranteed", {}, Random(0), 1, reveal)
        self.assertEqual(seen, largest + best)
        self.assertNotEqual(largest, best)
        self.assertEqual(end[0], end[1])
        self.assertEqual(blind.interval(case), original)
        with self.assertRaises(ValueError):
            blind.play(
                case, city, "largest", ranks, Random(0), 1, lambda p: "unavailable"
            )

    def test_collision_carries_width_and_no_rank_dependency(self):
        data, truth, case, ranks = example("collision")
        for pid in ranks:
            ranks[pid] = dict(zip(ranks[pid], [1.0, 9.0, 4.0], strict=True))
        out = blind.evaluate_case(data, truth, ranks, 0)
        (row,) = [
            r
            for r in out["results"]
            if r["policy"] == "guaranteed" and r["budget"] == 3
        ]
        self.assertTrue(row["abstained"])
        self.assertEqual(row["end"], out["initial"])
        self.assertTrue(row["unresolved"])
        self.assertEqual(row["checks"], 0)

    def test_excluded_and_initial_do_not_change_denominator(self):
        cases = []
        for kind in ["impossible", "no_effect", "retry", "two_pairs"]:
            data, truth, _, ranks = example(kind)
            cases.append(blind.evaluate_case(data, truth, ranks, 0))
        self.assertEqual(
            [c["status"] for c in cases],
            ["excluded", "initially_resolved", "initially_resolved", "eligible"],
        )
        self.assertEqual(cases[0]["reason"], "no_candidate")
        self.assertTrue(cases[2]["contains"])
        rows = blind.summarize(cases)
        self.assertEqual(len(rows), 12)
        self.assertTrue(all(r["cases"] == 1 for r in rows))
        self.assertTrue(
            all(r["checks_to_zero"] is None for r in rows if not r["budget"])
        )
        self.assertTrue(all(r["checks_to_zero"] == 2 for r in rows if r["budget"] == 3))
        cases[-1]["results"].pop()
        with self.assertRaises(ValueError):
            blind.summarize(cases)

    def test_width_is_not_accuracy(self):
        wrong = blind.measures([0, 5], [3, 3], 2, 1)
        self.assertTrue(wrong["unresolved"])
        self.assertTrue(wrong["false_exact"])
        self.assertEqual(wrong["reduction"], 0)
        uncertain = blind.measures([0, 5], [1, 4], 2, 1)
        self.assertEqual(uncertain["reduction"], 0.4)
        self.assertTrue(uncertain["contains"] and uncertain["unresolved"])
        with self.assertRaises(ValueError):
            blind.measures([0, 5], [0, 6], 3, 1)

    def test_selected_ranker_stays_fixed_after_a_loss(self):
        job = dict(
            source="synthetic",
            seed=42,
            task="ranking",
            prefix="",
            seconds=1,
            pool=[
                dict(event="x", candidates=["a", "b"]),
                dict(event="y", candidates=[]),
            ],
            scores={"baseline": [[1, 0], []], "graph": [[0, 1], []]},
            answers={"x": "a", "y": "missing"},
        )
        row = score(job, {"selection": {"synthetic": {"default": "graph"}}})
        self.assertEqual(row["selected"], "graph")
        self.assertEqual(row["scores"]["graph"]["coverage"], 0.5)
        self.assertLess(row["scores"]["graph"]["mrr"], row["scores"]["baseline"]["mrr"])
        with self.assertRaises(ValueError):
            compare([row, row, row])

    def test_t26_worlds_match_money_and_no_answer_leaks(self):
        data, _, case, _ = example("two_pairs")
        view = blind.worlds(case, data["city"])
        self.assertTrue(view["assumptions"])
        self.assertEqual(
            [world["total_paise"] for world in view["worlds"]], blind.interval(case)
        )
        for world in view["worlds"]:
            self.assertEqual(
                world["total_paise"],
                view["fixed_paise"]
                + sum(
                    link["amount_paise"]
                    for link in world["links"]
                    if link["city"] == view["city"]
                ),
            )
        self.assertNotIn(data["case"], str(view))
        self.assertFalse(any(p["payment_id"] in str(view) for p in data["captures"]))
        report = dict(
            evidence=view,
            policies=[],
            records=[],
            cases={},
            id="run",
            commit="abc",
            hardware="cpu",
            recorded_utc="today",
        )
        rows = list(DictReader(StringIO(measurements(report).decode())))
        self.assertEqual([int(r["value"]) for r in rows], blind.interval(case))
        self.assertEqual({r["unit"] for r in rows}, {"INR paise"})

    def test_missing_reserved_groups_rejected(self):
        with self.assertRaisesRegex(ValueError, "Missing reserved pair"):
            audit_runtime([dict(task="runtime", source="synthetic", rows=[])])

    def test_t26_tamper_or_extra_files_are_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected = {"measurements.csv": b"aggregate"}
            path = root / "measurements.csv"
            path.write_bytes(b"aggregate")
            verify_files(root, expected)
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify_files(root, expected)
            path.write_bytes(b"aggregate")
            (root / "labels.json").write_text("[]")
            with self.assertRaises(ValueError):
                verify_files(root, expected)
