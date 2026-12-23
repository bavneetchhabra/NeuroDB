"""Synthetic classroom cases only. Offline evaluation labels are never loaded."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random

from .proof import analyze
from .quality import Order, Payment


def practice(seed):
    """Four ambiguous payments, two crossing cities, plus a fixed purchase."""
    rng = Random(seed)
    target, other, third = rng.sample(
        [
            "Pune",
            "Bengaluru",
            "Chennai",
            "Kochi",
            "Jaipur",
            "Mumbai",
            "Indore",
            "Surat",
        ],
        3,
    )
    pairs = [(target, other), (third, target), (target, target), (other, third)]
    rng.shuffle(pairs)
    ids = rng.sample(range(100, 1000), 14)
    prices = rng.sample(range(4, 81), 5)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    orders, payments = {}, {}
    for i, cities in enumerate([(target,), *pairs]):
        time = start + timedelta(hours=i + 1)
        amount = prices[i] * 2500
        for city in cities:
            oid = f"O{ids.pop()}"
            orders[oid] = Order(oid, "Practice", city, amount, time)
        pid = f"P{ids.pop()}"
        payments[pid] = Payment(
            pid,
            "Practice",
            str(i),
            amount,
            time + timedelta(minutes=5),
            oid if len(cities) == 1 else None,
        )
    case = analyze(orders, payments, start, start + timedelta(days=1), city=target)
    return target, case


def demo_evidence(case, generator, seed):
    """Called only after a choice. Draw a single feasible world for both policies."""
    if seed is None:
        return json.loads(
            Path(__file__).with_name("demo_receipts.json").read_text()
        ).get(generator, {})
    rng = Random(f"practice-receipts:{seed}")
    return {
        pid: oid
        for g in case["groups"]
        for pid, oid in rng.choice(g["matches"]).items()
    }
