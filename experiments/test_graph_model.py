"""Optional CPU integration tests with PyG tensors. No research downloads needed."""

import math
import unittest

import torch
from torch_geometric.nn import SAGEConv

from .graph_model import LinkSAGE, grouped_loss, initialize, pack, predict, supervision
from .graph_slices import Neighborhoods


def sample():
    base = dict(day="2026-10-14", merchant="vendor", amount="100")
    orders = [
        dict(base, minute=t, link=k, customer="buyer" + k)
        for t, k in [(1, "a"), (7, "b"), (9, "c")]
    ]
    events = [
        dict(base, event="p", minute=15, link="", reference="p"),
        dict(base, event="old", minute=11, link="a", reference="old"),
    ]
    row = dict(event="p", candidates=["b", "c"])
    return Neighborhoods("synthetic", events, orders).build(row), [
        [8, 2, 2, 2, 0, 4.62],
        [6, 2, 0, 2, 0, 4.62],
    ]


class ModelTests(unittest.TestCase):
    def setUp(self):
        initialize(42)

    def test_grouped_softmax_and_misses(self):
        raw = torch.tensor([0.0, 0.0, 1.0, 1.0, 1.0], requires_grad=True)
        loss = grouped_loss(raw, [2, 3], [0, 1])
        self.assertAlmostEqual(loss.item(), (math.log(2) + math.log(3)) / 2, places=6)
        loss.backward()
        self.assertAlmostEqual(float(raw.grad[:2].sum()), 0, places=6)
        self.assertAlmostEqual(float(raw.grad[2:].sum()), 0, places=6)
        rows = [dict(event="x", candidates=["a"]), dict(event="y", candidates=[])]
        self.assertEqual(supervision(rows, {"x": "a", "y": "b"}), [(0, 0)])
        with self.assertRaises(ValueError):
            grouped_loss(raw, [2, 3], [2, 0])

    def test_two_layers_get_gradients_and_no_cross_graph_edges(self):
        graph, pairs = sample()
        model = LinkSAGE("synthetic")
        batch = pack("synthetic", [(graph, pairs), (graph, pairs)])
        i, j = batch.edges
        self.assertTrue(torch.equal(i < len(graph.features), j < len(graph.features)))
        self.assertEqual(batch.lengths, [2, 2])
        for src, dst in zip(i.tolist(), j.tolist()):
            self.assertNotIn(
                (src, dst), list(zip(batch.queries.tolist(), batch.candidates.tolist()))
            )
            self.assertNotIn(
                (dst, src), list(zip(batch.queries.tolist(), batch.candidates.tolist()))
            )
        self.assertEqual(len(model.layers), 2)
        grouped_loss(model(batch), batch.lengths, [1, 1]).backward()
        for layer in model.layers:
            self.assertIsInstance(layer, SAGEConv)
            self.assertGreater(float(layer.lin_l.weight.grad.abs().sum()), 0)

    def test_candidate_permutation_and_empty_pool(self):
        g, features = sample()
        model = LinkSAGE("synthetic")
        output = predict(model, [pack("synthetic", [(g, features)])])[0]
        g.candidates.reverse()
        permuted = predict(model, [pack("synthetic", [(g, features[::-1])])])[0]
        torch.testing.assert_close(torch.tensor(output), torch.tensor(permuted[::-1]))
        g.candidates.clear()
        self.assertEqual(predict(model, [pack("synthetic", [(g, [])])]), [[]])
