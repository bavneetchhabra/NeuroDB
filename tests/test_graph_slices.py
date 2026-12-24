"""Portable S08 regression tests. No torch, data downloads or private artifacts required."""

from copy import deepcopy
import unittest

from experiments.graph_slices import Neighborhoods, TYPES
from experiments.graph_inputs import align, JOBS, METRICS
from experiments.graph_report import MODELS, select
from experiments.training_data import read
from experiments.validation import ranking


def receipt_fixture():
    base = dict(day="2026-10-02", merchant="m", amount="100")
    orders = [
        dict(base, minute=i, link=k, customer="customer" + k, city="hidden")
        for i, k in [(10, "past"), (16, "a"), (18, "b"), (21, "future")]
    ]
    events = [
        dict(base, minute=i, event=e, link=k, reference=ref)
        for i, e, k, ref in [
            (13, "known", "past", "before"),
            (17, "sibling", "a", "same"),
            (19, "other-hidden", "", "other"),
            (20, "query", "", "same"),
            (22, "later", "a", "later"),
        ]
    ]
    row = dict(event="query", candidates=["b", "a"])
    return events, orders, row


class Slices(unittest.TestCase):
    def test_bidirectional_and_no_target_sibling_or_future(self):
        events, orders, row = receipt_fixture()
        graph = Neighborhoods("synthetic", events, orders).build(row)
        self.assertEqual(set(k for k, _ in graph.features), set(TYPES["synthetic"]))
        self.assertEqual(graph.candidates, [("order", "b"), ("order", "a")])
        self.assertEqual(
            [n for n in graph.features if n[0] == "payment"],
            [graph.query, ("payment", "known")],
        )
        self.assertNotIn(("order", "future"), graph.features)
        self.assertIn((("payment", "known"), ("order", "past")), graph.edges)
        self.assertIn((("order", "past"), ("payment", "known")), graph.edges)
        for a, b in graph.edges:
            self.assertIn((b, a), graph.edges)
            if graph.query in (a, b):
                self.assertIn(("merchant", "m"), (a, b))
        for both in [False, True]:
            broken = deepcopy(graph)
            broken.edges.append((graph.candidates[0], graph.query))
            if both:
                broken.edges.append((graph.query, graph.candidates[0]))
            with self.assertRaises(ValueError):
                broken.checked()
        # Future and sibling records cannot influence messages even via degree features.
        clean = Neighborhoods("synthetic", [events[0], events[3]], orders[:-1]).build(
            row
        )
        self.assertEqual(graph, clean)

    def test_visible_query_and_future_candidate_rejected(self):
        events, orders, row = receipt_fixture()
        context = Neighborhoods("synthetic", events, orders)
        with self.assertRaises(ValueError):
            context.build(dict(row, event="known"))
        with self.assertRaises(ValueError):
            context.build(dict(row, candidates=["future"]))
        with self.assertRaises(ValueError):
            Neighborhoods("olist", events, orders)

    def test_constructor_history_strictly_before_day(self):
        events = [
            dict(
                driver="d",
                day=f"2001-01-{day:02}",
                race=str(day),
                event=key,
                link=target,
            )
            for day, key, target in [
                (1, "old", "prior"),
                (2, "masked", ""),
                (2, "sibling", "same"),
                (3, "after", "future"),
            ]
        ]
        row = dict(event="masked", candidates=["prior"])
        context = Neighborhoods("rel-f1", events)
        g = context.build(row)
        self.assertEqual(g, Neighborhoods("rel-f1", events[:2]).build(row))
        self.assertIn((("driver", "d"), g.query), g.edges)
        self.assertIn((("constructor", "prior"), ("entry", "old")), g.edges)
        self.assertNotIn((("constructor", "prior"), g.query), g.edges)
        for bad in ["same", "future"]:
            with self.assertRaises(ValueError):
                context.build(dict(row, candidates=[bad]))

    def test_mask_order_and_uncovered_queries(self):
        saved = [dict(event="p", candidates=["b", "a"])]
        rows = [dict(saved[0], missing=True, pairs=[[1], [2]], baseline=[1, 2])]
        aligned = align(saved, rows, {"p": "absent"})
        self.assertEqual(ranking(aligned, [[2, 1]], {"p": "absent"})["mrr"], 0)
        for keys in [["a", "b"], ["b"], ["b", "a", "absent"]]:
            with self.assertRaises(ValueError):
                align([dict(event="p", candidates=keys)], rows, {"p": "absent"})
        with self.assertRaises(ValueError):
            align(saved, rows, {"other": "a"})
        with self.assertRaisesRegex(ValueError, "sealed"):
            read(None, "test")

    def test_validation_selection_is_per_source_with_stable_ties(self):
        records = []
        for src, seed in JOBS:
            metrics = {name: dict.fromkeys(METRICS, 0.5) for name in MODELS}
            metrics["graph" if src == "synthetic" else "xgboost"]["mrr"] = 0.7
            records.append(dict(source=src, seed=seed, scores=metrics))
        choice = select(records)
        self.assertEqual(choice["synthetic"]["default"], "graph")
        self.assertEqual(choice["rel-f1"]["default"], "xgboost")
        for row in records:
            row["scores"]["baseline"]["mrr"] = 0.7
        self.assertTrue(
            all(c["default"] == "baseline" for c in select(records).values())
        )
        with self.assertRaises(ValueError):
            select(records[:-1])
