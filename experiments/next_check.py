"""Compare next-receipt policies on new seeds. Run python3 -m experiments.next_check.

The S09 cases showed that the one-check guarantee can abstain, so they cannot
judge its replacement. These seeds were first used after the new policy was
written. They are synthetic and follow the same matching rules. No model is used.
"""

import json
import sys
from collections import Counter
from random import Random
from statistics import mean, stdev

from apps.api.neurodb import decision, proof
from apps.api.neurodb.synthetic import CITIES
from . import blind
from .controls import KINDS, blind_case

POLICIES = ("random", "largest", "guaranteed", "lookahead")
BUDGETS = (1, 2, 3)


def mixed(count=600, start=950000):
    """The S09 case mix, with order times varied inside the legal window."""
    for i in range(count):
        kind = KINDS[i % len(KINDS)]
        data, truth = blind_case(start + i, kind)
        rng = Random(start + 500000 + i)
        for order in data["orders"] if kind != "impossible" else ():
            times = [
                p["minute"]
                for p in data["captures"]
                if p["merchant"] == order["merchant"]
            ]
            order["minute"] = rng.randint(max(0, max(times) - 30), min(times))
        yield data, truth["answers"]


def crowded(count=600, start=960000):
    """Two to four payments compete for the same or up to two extra orders."""
    for i in range(count):
        rng = Random(start + i)
        city, *others = rng.sample(CITIES, 3)
        orders, captures, answers = [], [], {}
        for g in range(rng.randint(1, 3)):
            merchant, amount = f"m{g}", rng.randint(10, 999) * 100
            base, size = rng.randrange(1300), rng.randint(2, 4)
            pool = []
            for k in range(size + rng.randint(0, 2)):
                pool.append(
                    dict(
                        order_id=f"{rng.getrandbits(64):016x}",
                        city=rng.choice([city, *others]),
                        merchant=merchant,
                        minute=base + rng.randrange(20),
                        amount=amount,
                    )
                )
            for order in rng.sample(pool, size):
                key = f"{rng.getrandbits(64):016x}"
                answers[key] = order["order_id"]
                captures.append(
                    dict(
                        payment_id=key,
                        merchant=merchant,
                        reference=key,
                        amount=amount,
                        minute=order["minute"] + rng.randrange(31),
                        observed_order_id=None,
                    )
                )
            orders += pool
        yield dict(city=city, orders=orders, captures=captures), answers


def choose(case, city, policy, rng):
    if policy == "lookahead":
        advice = decision.recommend(case, city)[1]
        return advice and advice["payment_id"]
    return blind.choose(case, city, policy, {}, rng)


def play(case, city, policy, rng, budget, answers):
    """Interval after each check. The policy never sees an unasked answer."""
    ends = []
    for _ in range(budget):
        low, high = blind.interval(case)
        pid = choose(case, city, policy, rng) if low < high else None
        if pid is not None:
            groups = proof.restrict(case["groups"], {pid: answers[pid]})
            case = dict(case, groups=groups)
            case["conditional"] = proof.summarize(case, city, False, lambda: None)
        ends.append(blind.interval(case))
    return ends


def evaluate(cases):
    rows = {(p, b): [] for p in POLICIES for b in BUDGETS}
    status = Counter()
    for i, (data, answers) in enumerate(cases):
        case = blind.solve(data)
        city = data["city"]
        if case["state"] != "complete":
            status["excluded"] += 1
            continue
        start = blind.interval(case)
        if start[0] == start[1]:
            status["already_exact"] += 1
            continue
        status["eligible"] += 1
        cities = {o["order_id"]: o["city"] for o in data["orders"]}
        target = sum(
            p["amount"]
            for p in data["captures"]
            if cities.get(answers[p["payment_id"]]) == city
        )
        for policy in POLICIES:
            runs = [
                play(case, city, policy, Random(f"next/{i}/{r}"), max(BUDGETS), answers)
                for r in range(10 if policy == "random" else 1)
            ]
            for n, budget in enumerate(BUDGETS):
                results = [blind.measures(start, ends[n], target, budget) for ends in runs]
                if not all(r["contains"] for r in results):
                    raise ValueError("Interval lost the true total")
                rows[policy, budget].append(
                    (
                        mean(r["reduction"] for r in results),
                        mean(r["unresolved"] for r in results),
                    )
                )
    table = []
    for (policy, budget), values in rows.items():
        gain = [
            a[0] - b[0]
            for a, b in zip(rows["lookahead", budget], values, strict=True)
        ]
        table.append(
            dict(
                policy=policy,
                checks=budget,
                reduction=mean(v[0] for v in values),
                unresolved=mean(v[1] for v in values),
                lookahead_gain=mean(gain),
                gain_se=stdev(gain) / len(gain) ** 0.5,
            )
        )
    return dict(cases=dict(status), policies=table)


def main():
    report = {name: evaluate(make()) for name, make in (("mixed", mixed), ("crowded", crowded))}
    if "--json" in sys.argv:
        print(json.dumps(report, indent=2, sort_keys=True))
        return
    for name, result in report.items():
        print(name, result["cases"])
        for r in result["policies"]:
            print(
                f"  {r['policy']:<11} {r['checks']} checks  removed {r['reduction']:6.2%}"
                f"  unresolved {r['unresolved']:6.2%}"
                f"  lookahead gain {r['lookahead_gain']:+7.2%} (SE {r['gain_se']:.2%})"
            )


if __name__ == "__main__":
    main()
