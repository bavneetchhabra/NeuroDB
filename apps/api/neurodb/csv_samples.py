"""Seeded demonstrations. No production or evaluation records."""

from functools import lru_cache
from datetime import timedelta
from .synthetic import generate
from .csv_data import FIELDS

NAMES = ("compatible", "partial", "incompatible", "missing", "retries", "unusual")


@lru_cache(maxsize=len(NAMES))
def sample(name):
    if name not in NAMES:
        raise ValueError("Unknown sample")
    _, orders, payments = generate(16042, 10000, offline=True)
    orders = sorted(o for o in orders if o[4].day <= 30 and o[4].month == 10)
    by_id = {o[0]: o for o in orders}
    payments = sorted(p for p in payments if p[-1] in by_id)
    # Leave a competing order unpaid when two observed links could be swapped.
    # This keeps the sample suitable for an exact ProofDB demonstration.
    retained = []
    latest = {}
    for p in sorted(payments, key=lambda p: (by_id[p[-1]][4], p[0])):
        key = p[1], p[4]
        start = by_id[p[-1]][4]
        if any(
            start <= at and p[3] <= prior + timedelta(minutes=30)
            for prior, at in latest.get(key, ())
        ):
            continue
        latest[key] = [
            (prior, at) for prior, at in latest.get(key, ()) if start <= at
        ] + [(start, p[3])]
        retained.append(p)
    payments = sorted(retained)
    paid = {p[-1] for p in payments}
    spare = {(m, price, t): oid for oid, _, m, _, t, price in orders if oid not in paid}
    shifts = {}
    limit = {"partial": 0, "missing": 1}.get(name, 16)
    files = {k: [",".join(fields)] for k, fields in FIELDS.items()}

    def money(n):
        return f"{n // 100}.{n % 100:02d}"

    def utc(t):
        return t.isoformat().replace("+00:00", "Z")

    for i, (pid, m, ref, t, price, link) in enumerate(payments):
        stamp = by_id[link][4]
        alt = spare.get((m, price, stamp))
        if alt and alt not in shifts and len(shifts) < limit:
            # Vary the time of an unpaid alternative within the same receipt window.
            shifts[alt] = t - timedelta(
                minutes=(7 * len(shifts) + 3) % 25
                if len(shifts) % 5 == 0
                else (t - stamp).seconds // 60
            )
            link = ""
        if name == "incompatible":
            t += timedelta(seconds=15)
        if name == "unusual" and i == 0:
            price *= 10
        row = f"{pid},{m},{money(price)},INR,{ref},{utc(t)},{link}"
        files["payments"].append(row)
        if i == 0 and name == "retries":
            files["payments"].append("retry-" + row)
    for oid, _, m, city, t, price in orders:
        files["orders"].append(
            f"{oid},{m},{money(price)},INR,{city},{utc(shifts.get(oid, t))}"
        )
    return {k: "\n".join(v) + "\n" for k, v in files.items()}


if __name__ == "__main__":
    from pathlib import Path

    out = Path("artifacts/s16/samples")
    out.mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        for k, v in sample(name).items():
            (out / f"{name}-{k}.csv").write_text(v, encoding="utf-8")
