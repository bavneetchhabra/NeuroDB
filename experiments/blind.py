"""S09 receipt policies. The policy interface never sees a receipt or a generator seed."""

from datetime import datetime, timedelta, timezone
from random import Random
from statistics import mean, stdev
from time import perf_counter

from apps.api.neurodb import decision, proof
from apps.api.neurodb.quality import Order, Payment
from .controls import KINDS, blind_case
from .features import receipt_examples
from .graph_slices import Neighborhoods

BUDGETS = (0, 1, 3)
POLICIES = ("random", "largest", "margin", "guaranteed")
REPEATS = 10
DAY = datetime(2026, 1, 1, tzinfo=timezone.utc)


def fresh_cases():
    """Twelve new blocks of ten, with varied order times inside the legal window."""
    for block in range(12):
        for i, kind in enumerate(KINDS):
            seed = 930000 + block * 100 + i
            data, truth = blind_case(seed, kind)
            rng = Random(seed + 50000)
            if kind != "impossible":
                for order in data["orders"]:
                    times = [
                        p["minute"]
                        for p in data["captures"]
                        if p["merchant"] == order["merchant"]
                    ]
                    order["minute"] = rng.randint(max(0, max(times) - 30), min(times))
            yield data, truth


def solve(data):
    orders = {
        o["order_id"]: Order(
            o["order_id"],
            o["merchant"],
            o["city"],
            o["amount"],
            DAY + timedelta(minutes=o["minute"]),
        )
        for o in data["orders"]
    }
    payments = {
        p["payment_id"]: Payment(
            p["payment_id"],
            p["merchant"],
            p["reference"],
            p["amount"],
            DAY + timedelta(minutes=p["minute"]),
            p["observed_order_id"],
        )
        for p in data["captures"]
    }
    return proof.analyze(
        orders, payments, DAY, DAY + timedelta(days=1), city=data["city"]
    )


def observed_scores(data, scorer):
    def fields(row):
        return dict(
            merchant=row["merchant"],
            amount=str(row["amount"]),
            day=DAY.date().isoformat(),
            minute=row["minute"],
        )

    orders = [
        dict(**fields(o), link=o["order_id"], customer=o["order_id"], city=o["city"])
        for o in data["orders"]
    ]
    events = [
        dict(
            **fields(p),
            event=p["payment_id"],
            reference=p["reference"],
            link=p["observed_order_id"] or "",
        )
        for p in data["captures"]
    ]
    rows = [
        r for r in receipt_examples(orders, events) if r["missing"] and r["candidates"]
    ]
    if not rows:
        return {}
    scores = scorer(Neighborhoods("synthetic", events, orders), rows)
    return {
        r["event"]: dict(zip(r["candidates"], values, strict=True))
        for r, values in zip(rows, scores, strict=True)
    }


def choose(case, city, method, ranks, rng):
    """Only currently feasible, informative receipts. Ties use a stable opaque key."""
    options = decision.questions(case)
    if not options:
        return None
    if method == "guaranteed":
        return decision.scores(case, city)[1]
    if method == "random":
        return rng.choice(sorted(options))
    if method == "largest":
        return min(options, key=lambda p: (-case["amounts"][p], p))
    if method != "margin":
        raise ValueError("Unknown policy")

    def margin(p):
        values = sorted((ranks[p][o] for o in options[p]), reverse=True)
        return values[0] - values[1], p

    return min(options, key=margin)


def interval(case):
    return [case["conditional"][k] for k in ("min_paise", "max_paise")]


def play(original, city, method, ranks, rng, budget, reveal):
    case = original
    trace = []
    while len(trace) < budget:
        lo, hi = interval(case)
        if hi == lo:
            break
        pid = choose(case, city, method, ranks, rng)
        if pid is None:
            break
        oid = reveal(pid)
        if oid not in decision.questions(case)[pid]:
            raise ValueError("Receipt outside feasible world")
        groups = proof.restrict(case["groups"], {pid: oid})
        case = dict(case, groups=groups)
        case["conditional"] = proof.summarize(case, city, False, lambda: None)
        trace.append(pid)
    return trace, interval(case)


def measures(start, end, target, checks):
    lo, hi = end
    width = start[1] - start[0]
    if width <= 0 or not start[0] <= lo <= hi <= start[1]:
        raise ValueError("Invalid interval comparison")
    contains = lo <= target <= hi
    exact = contains and lo == hi
    return dict(
        reduction=(width - (hi - lo)) / width if contains else 0.0,
        contains=contains,
        unresolved=not exact,
        checks=checks,
        false_exact=lo == hi and not contains,
    )


def worlds(case, city):
    """Alias all keys. Both assignments are possible from observations alone."""
    ends = decision.endpoints(case, city)
    ids = sorted(ends[0]["links"])
    orders = sorted(case["cities"])
    return dict(
        city=city,
        scenarios=case["conditional"]["scenario_count"],
        assumptions=proof.RULES,
        fixed_paise=proof.totals(case, case["fixed"])[city],
        worlds=[
            dict(
                total_paise=w["total_paise"],
                links=[
                    dict(
                        receipt=f"R{i+1}",
                        order=f"O{orders.index(w['links'][p])+1}",
                        city=w["cities"][p],
                        amount_paise=case["amounts"][p],
                    )
                    for i, p in enumerate(ids)
                ],
            )
            for w in ends
        ],
    )


def evaluate_case(data, truth, ranks, rank_ms):
    start = perf_counter()
    case = solve(data)
    solve_ms = (perf_counter() - start) * 1000
    city = data["city"]
    answers = truth["answers"]
    if data["case"] != truth["case"] or set(answers) != {
        p["payment_id"] for p in data["captures"]
    }:
        raise ValueError("Unpaired case")
    cities = {o["order_id"]: o["city"] for o in data["orders"]}
    target = sum(
        p["amount"]
        for p in data["captures"]
        if cities.get(answers[p["payment_id"]]) == city
    )
    result = dict(
        case=data["case"],
        seed=truth["seed"],
        kind=truth["kind"],
        solve_ms=solve_ms,
        target_paise=target,
    )
    if case["state"] != "complete":
        return dict(result, status="excluded", reason=case["conflicts"][0])
    initial = interval(case)
    result.update(initial=initial, contains=initial[0] <= target <= initial[1])
    if initial[0] == initial[1]:
        return dict(result, status="initially_resolved")
    results = []
    for method in POLICIES:
        for repeat in range(REPEATS if method == "random" else 1):
            for budget in BUDGETS:
                t = perf_counter()
                rng = Random(f"s09/{data['case']}/{repeat}")
                trace, end = play(
                    case, city, method, ranks, rng, budget, answers.__getitem__
                )
                elapsed = (
                    solve_ms
                    + (perf_counter() - t) * 1000
                    + (rank_ms if budget and method == "margin" else 0)
                )
                if method == "guaranteed" and (trace, end) != play(
                    case, city, method, {}, rng, budget, answers.__getitem__
                ):
                    raise ValueError("Ranking changed the exact decision")
                results.append(
                    dict(
                        policy=method,
                        budget=budget,
                        repeat=repeat,
                        trace=trace,
                        end=end,
                        elapsed_ms=elapsed,
                        abstained=len(trace) < budget and end[0] != end[1],
                        **measures(initial, end, target, len(trace)),
                    )
                )
    return dict(result, status="eligible", results=results)


def summarize(cases):
    """Weight each case once. Pair on the same case, with variability across blocks."""
    eligible = [c for c in cases if c["status"] == "eligible"]
    rows = []
    for budget in BUDGETS:
        by_method = {}
        for method in POLICIES:
            groups = [
                [
                    r
                    for r in c["results"]
                    if r["budget"] == budget and r["policy"] == method
                ]
                for c in eligible
            ]
            if any(len(g) != (REPEATS if method == "random" else 1) for g in groups):
                raise ValueError("Unmatched policy budget")
            by_method[method] = [
                mean(r["reduction"] for r in group) for group in groups
            ]
            flat = [r for group in groups for r in group]
            solved = [r["checks"] for r in flat if not r["unresolved"]]
            metrics = {
                k: mean(r[k] for r in flat)
                for k in (
                    "reduction",
                    "contains",
                    "unresolved",
                    "elapsed_ms",
                    "abstained",
                    "false_exact",
                    "checks",
                )
            }
            rows.append(
                dict(
                    policy=method,
                    budget=budget,
                    cases=len(groups),
                    checks_to_zero=mean(solved) if solved else None,
                    **metrics,
                )
            )
        for row in rows[-len(POLICIES) :]:
            values = by_method[row["policy"]]
            blocks = {}
            for c, v in zip(eligible, values, strict=True):
                blocks.setdefault(c["seed"] // 100, []).append(v)
            gain = [a - b for a, b in zip(by_method["guaranteed"], values, strict=True)]
            row.update(
                block_sd=stdev(map(mean, blocks.values())) if len(blocks) > 1 else None,
                paired_gain=mean(gain),
                paired_se=stdev(gain) / len(gain) ** 0.5 if len(gain) > 1 else None,
            )
    return rows
