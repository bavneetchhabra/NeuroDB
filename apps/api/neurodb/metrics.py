"""Pure QueryMind measurements and decision policy."""

from collections import Counter
from math import ceil, isfinite
from statistics import median

PAIRS = 30
WARMUPS = 2
LIMITS = dict(
    min_gain_pct=10, max_p95_loss_pct=5, max_write_loss_pct=15, max_bytes=50 * 1024**2
)
VARIANTS = {
    "Q1": "idx_capture_time",
    "Q2": "idx_capture_time",
    "Q3": "idx_merchant_time",
}


def identical(left, right, ordered):
    return left == right if ordered else Counter(left) == Counter(right)


def features(plan):
    counts = Counter()

    def visit(node):
        counts[node["Node Type"]] += 1
        return 1 + max((visit(child) for child in node.get("Plans", [])), default=0)

    depth = visit(plan)
    return dict(
        total_cost=plan["Total Cost"],
        estimated_rows=plan["Plan Rows"],
        width=plan["Plan Width"],
        depth=depth,
        nodes=sum(counts.values()),
        types=dict(counts),
        joins=sum(n for k, n in counts.items() if "Join" in k or k == "Nested Loop"),
        scans=sum(n for k, n in counts.items() if "Scan" in k),
        sorts=sum(n for k, n in counts.items() if "Sort" in k),
    )


def summarize(pairs):
    def stats(side):
        values = sorted(pair[side] for pair in pairs)
        return dict(
            n=len(values),
            median_ms=median(values),
            p95_ms=values[ceil(0.95 * len(values)) - 1],
        )

    return dict(a=stats("a"), b=stats("b"), pairs=pairs)


def decide(metrics, limits=LIMITS):
    if not isinstance(metrics, dict):
        return dict(decision="inconclusive")
    if metrics.get("equal") is False:
        return dict(decision="invalid")
    try:
        times = []
        for phase in ("reads", "writes", "placebo"):
            record = metrics[phase]
            if len(record["pairs"]) != PAIRS:
                return dict(decision="inconclusive")
            for i, pair in enumerate(record["pairs"]):
                if pair["order"] != ("AB" if i % 2 == 0 else "BA"):
                    return dict(decision="inconclusive")
                times.extend((pair["a"], pair["b"]))
        if (
            type(metrics["index_bytes"]) is not int
            or metrics["equal"] is not True
            or any(
                type(t) not in (float, int) or not isfinite(t) or t <= 0
                for t in times + [metrics["build_ms"], metrics["index_bytes"]]
            )
        ):
            return dict(decision="inconclusive")

        def gain(phase, key):
            data = summarize(metrics[phase]["pairs"])
            return 100 * (1 - data["b"][key] / data["a"][key])

        read = gain("reads", "median_ms")
        tail = -gain("reads", "p95_ms")
        writes = -gain("writes", "median_ms")
        passes = (
            read >= limits["min_gain_pct"] - 1e-10
            and tail <= limits["max_p95_loss_pct"] + 1e-10
            and writes <= limits["max_write_loss_pct"] + 1e-10
            and metrics["index_bytes"] <= limits["max_bytes"]
        )
        return dict(
            decision="consider" if passes else "keep baseline",
            gain_pct=read,
            p95_loss_pct=tail,
            write_loss_pct=writes,
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        return dict(decision="inconclusive")
