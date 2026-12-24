"""CPU-only PyTorch Geometric ranking on disjoint, typed event neighborhoods."""

from dataclasses import dataclass
from math import log1p
import random

import torch
from torch import nn
from torch.nn import functional as F
from torch_geometric.nn import SAGEConv

from .graph_slices import TYPES

WIDTH = 64
DROP = 0.2
LR = 0.001
BATCH = 32
EPOCHS = 20
PATIENCE = 4


def initialize(seed):
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(seed)
    random.seed(seed)


def pair_values(source, vector):
    # Fixed units. No estimated distributions, ID encodings or future normalization.
    if source == "synthetic":
        return [
            v / scale for v, scale in zip(vector, (30, 5, 30, 30, 24, 12), strict=True)
        ]
    return [
        log1p(x) / scale for x, scale in zip(vector, (6, 8, 6, 1, 12, 6), strict=True)
    ]


@dataclass
class Batch:
    nodes: torch.Tensor
    types: torch.Tensor
    edges: torch.Tensor
    queries: torch.Tensor
    candidates: torch.Tensor
    pairs: torch.Tensor
    lengths: list


def pack(source, samples):
    """Build a block diagonal edge index. Each query has a private graph, even at equal times."""
    nodes, types, edges, queries, candidates, pairs, lengths = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    for graph, features in samples:
        if graph.source != source or len(graph.candidates) != len(features):
            raise ValueError("Misaligned graph sample")
        index = {}
        for key, values in graph.features.items():
            index[key] = len(nodes)
            nodes.append(values)
            types.append(TYPES[source].index(key[0]))
        edges.extend((index[a], index[b]) for a, b in graph.edges)
        queries.extend([index[graph.query]] * len(features))
        candidates.extend(index[n] for n in graph.candidates)
        pairs.extend(pair_values(source, v) for v in features)
        lengths.append(len(features))
    return Batch(
        torch.tensor(nodes, dtype=torch.float32),
        torch.tensor(types, dtype=torch.long),
        torch.tensor(edges, dtype=torch.long).T.contiguous(),
        torch.tensor(queries, dtype=torch.long),
        torch.tensor(candidates, dtype=torch.long),
        torch.tensor(pairs, dtype=torch.float32).reshape(-1, 6),
        lengths,
    )


class LinkSAGE(nn.Module):
    def __init__(self, source):
        super().__init__()
        self.project = nn.ModuleDict(
            {kind: nn.Linear(4, WIDTH) for kind in TYPES[source]}
        )
        self.layers = nn.ModuleList(
            [SAGEConv(WIDTH, WIDTH, aggr="mean") for _ in range(2)]
        )
        self.dropout = nn.Dropout(DROP)
        self.head = nn.Sequential(
            nn.Linear(3 * WIDTH + 6, WIDTH),
            nn.ReLU(),
            nn.Dropout(DROP),
            nn.Linear(WIDTH, 1),
        )

    def forward(self, batch):
        x = batch.nodes.new_zeros((len(batch.nodes), WIDTH))
        for i, linear in enumerate(self.project.values()):
            mask = batch.types == i
            x[mask] = linear(batch.nodes[mask])
        for layer in self.layers:
            x = self.dropout(F.relu(layer(x, batch.edges)))
        query, dest = x[batch.queries], x[batch.candidates]
        return self.head(
            torch.cat((query, dest, query * dest, batch.pairs), dim=1)
        ).flatten()


def grouped_loss(scores, lengths, target):
    if len(lengths) != len(target) or any(
        not 0 <= k < n for k, n in zip(target, lengths)
    ):
        raise ValueError("Each training group needs an eligible positive")
    padded = nn.utils.rnn.pad_sequence(
        scores.split(lengths), batch_first=True, padding_value=-torch.inf
    )
    return F.cross_entropy(padded, torch.tensor(target, dtype=torch.long))


def supervision(rows, answers):
    return [
        (i, r["candidates"].index(answers[r["event"]]))
        for i, r in enumerate(rows)
        if answers[r["event"]] in r["candidates"]
    ]


def step(model, optimizer, batch, labels):
    model.train()
    optimizer.zero_grad(set_to_none=True)
    loss = grouped_loss(model(batch), batch.lengths, labels)
    if not torch.isfinite(loss):
        raise ValueError("Divergent graph loss")
    loss.backward()
    optimizer.step()
    return loss.item()


@torch.inference_mode()
def predict(model, batches):
    model.eval()
    return [
        group.tolist()
        for batch in batches
        for group in model(batch).split(batch.lengths)
    ]


def tiny_check(source, samples, labels):
    """Optimize a fresh network on just four distinguishable training queries, then discard it."""
    subset = [
        (i, t)
        for i, t in labels
        if len(samples[i][1]) > 1 and samples[i][1].count(samples[i][1][t]) == 1
    ][:4]
    if len(subset) != 4:
        raise ValueError("Too few training examples for the pipeline check")
    batch = pack(source, [samples[i] for i, _ in subset])
    targets = [t for _, t in subset]
    probe = LinkSAGE(source)
    # The probe checks separability without stochastic regularization.
    for layer in probe.modules():
        if isinstance(layer, nn.Dropout):
            layer.p = 0.0
    optimizer = torch.optim.Adam(probe.parameters(), lr=0.002)
    probe.eval()
    with torch.no_grad():
        initial = grouped_loss(probe(batch), batch.lengths, targets).item()
    for iteration in range(1, 501):
        step(probe, optimizer, batch, targets)
        if iteration % 5 == 0:
            probe.eval()
            with torch.no_grad():
                logits = probe(batch)
                final = grouped_loss(logits, batch.lengths, targets).item()
                hits = sum(
                    s.argmax().item() == t
                    for s, t in zip(logits.split(batch.lengths), targets)
                )
            if hits == len(targets) and final < initial * 0.5:
                return dict(
                    queries=len(targets),
                    steps=iteration,
                    initial=initial,
                    final=final,
                    hits=hits,
                )
    raise ValueError(
        f"Tiny training-only overfit check failed: {hits}/4, loss {initial} to {final}"
    )
