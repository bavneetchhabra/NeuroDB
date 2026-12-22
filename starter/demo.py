"""Run: python3 starter/demo.py [--p3 O4] [--p2 O2] [--json].
This bounded, deterministic example uses synthetic data and SQLite in memory.
All monetary values in JSON are integer paise. No database is modified on disk.
"""
import argparse
import itertools
import json
import math
import sqlite3
from pathlib import Path

FIXTURE = Path(__file__).with_name("fixture.json")
REPORT = """SELECT o.city, SUM(p.amount) FROM pay p
            JOIN ord o ON o.id = p.order_id GROUP BY o.city ORDER BY o.city"""


def read_data():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def city_totals(orders, payments):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE ord (id TEXT PRIMARY KEY, city TEXT NOT NULL)")
        db.execute("CREATE TABLE pay (id TEXT PRIMARY KEY, order_id TEXT, amount INTEGER NOT NULL)")
        db.executemany("INSERT INTO ord VALUES (:id,:city)", orders)
        db.executemany("INSERT INTO pay VALUES (:id,:order_id,:amount)", payments)
        return dict(db.execute(REPORT))
    finally:
        db.close()


def analyze(data, confirmed=None, cap=256):
    confirmed = confirmed or {}
    orders, payments = data["orders"], data["payments"]
    observed = city_totals(orders, payments)
    known = {o["id"] for o in orders}
    seen, retained, duplicates = {}, [], []
    for p in sorted(payments, key=lambda row: row["id"]):
        key = p["merchant"], p["ref"]
        if key in seen:
            if any(p[f] != seen[key][f] for f in ("amount", "order_id", "minute")):
                raise ValueError("Conflicting capture reference. Review the evidence first.")
            duplicates.append(p["id"])
        else:
            seen[key] = p
            retained.append(p)
    assigned = [p["order_id"] for p in retained if p["order_id"] is not None]
    if len(set(assigned)) != len(assigned) or not set(assigned) <= known:
        raise ValueError("Invalid fixed links. Review the input.")
    choices = {}
    for p in retained:
        if p["order_id"] is not None:
            continue
        candidates = sorted(o["id"] for o in orders
                            if o["id"] not in assigned
                            and p["merchant"] == o["merchant"]
                            and p["amount"] == o["total"]
                            and 0 <= p["minute"] - o["minute"] <= 30)
        pid = p["id"]
        if pid in confirmed:
            if confirmed[pid] not in candidates:
                raise ValueError(f"Unsupported evidence for {pid}")
            candidates = [confirmed[pid]]
        choices[pid] = candidates
    if set(confirmed) - set(choices):
        raise ValueError("Only missing links may be confirmed.")
    base = dict(observed=observed, duplicate_preview=duplicates, choices=choices,
                verified_links=confirmed, observed_captures=sum(p["amount"] for p in payments),
                preview_captures=sum(p["amount"] for p in retained))
    if math.prod(map(len, choices.values())) > cap:
        return dict(base, state="too_large")
    scenarios = []
    for picks in itertools.product(*choices.values()):
        if len(set(picks)) != len(picks):
            continue
        links = dict(zip(choices, picks))
        patched = [dict(p, order_id=links.get(p["id"], p["order_id"])) for p in retained]
        totals = city_totals(orders, patched)
        if sum(totals.values()) != base["preview_captures"]:
            raise ValueError("Totals failed reconciliation.")
        scenarios.append(dict(links=links, cities=totals))
    if not scenarios:
        return dict(base, state="unresolved")
    cities = sorted({o["city"] for o in orders})
    bounds = {}
    for city in cities:
        vals = [s["cities"].get(city, 0) for s in scenarios]
        bounds[city] = [min(vals), max(vals)]
    def span(group):
        amounts = [s["cities"].get("Pune", 0) for s in group]
        return max(amounts) - min(amounts)
    # Guaranteed reduction of the Pune interval after checking one receipt.
    scores = {}
    for pid, opts in choices.items():
        if len(opts) < 2:
            continue
        groups = [[s for s in scenarios if s["links"][pid] == opt] for opt in opts]
        scores[pid] = span(scenarios) - max(span(group) for group in groups if group)
    best = min(scores, key=lambda k: (-scores[k], k)) if scores else None
    if best and scores[best] == 0:
        best = None
    return dict(base, state="complete", scenarios=scenarios, conditional_ranges=bounds,
                impact=scores, next_check=best)


def money(paise):
    return f"INR {paise//100:,}.{paise%100:02d}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--p2", choices=["O2", "O3"])
    parser.add_argument("--p3", choices=["O4", "O5"])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    answer = {p: o for p, o in [("P2", args.p2), ("P3", args.p3)] if o}
    result = analyze(read_data(), answer)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return
    print("NeuroDB   |   Synthetic preview   |   No persistent writes")
    print("Original Pune join:", money(result["observed"].get("Pune", 0)))
    print("Repeated rows excluded in preview:", result["duplicate_preview"])
    print("Missing links and remaining options:", result["choices"])
    if result["state"] != "complete":
        print("Manual review:", result["state"])
        return
    print("Feasible scenarios:", len(result["scenarios"]))
    for city, (lo, hi) in result["conditional_ranges"].items():
        print(f"  {city}: {money(lo)} to {money(hi)}")
    print("Next receipt to check for Pune:", result["next_check"] or "No single check narrows the range")
    print("These bounds assume the modeled choices are exhaustive. They are not approved totals.")


if __name__ == "__main__":
    main()
