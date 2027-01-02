"""Assess an import at one reviewed version. The client cannot supply features or eligibility.

An approved link replaces the blank one and an excluded retry disappears, so a corrected
version is checked and scored as if the file had been right from the start.
"""

from datetime import datetime, UTC, timedelta
from . import csv_models, drift, forest
from .quality import Order, Payment, inspect_case
from .receipt_features import receipt_examples

OK = "COMPATIBLE"
CAUTION = "COMPATIBLE WITH WARNINGS"
NO = "INCOMPATIBLE"
LACK = "INSUFFICIENT EVIDENCE"
ABSENT = "MODEL UNAVAILABLE"


def from_csv(clean):
    def when(x):
        return datetime.fromisoformat(x["stamp"])

    return (
        {
            o["id"]: Order(o["id"], o["merchant"], o["city"], o["amount"], when(o))
            for o in clean["orders"]
        },
        {
            p["id"]: Payment(
                p["id"], p["merchant"], p["ref"], p["amount"], when(p), p["order_id"]
            )
            for p in clean["payments"]
        },
    )


def project(orders, payments):
    def attrs(x):
        t = x.time.astimezone(UTC)
        return dict(
            day=t.date().isoformat(),
            minute=t.hour * 60 + t.minute,
            merchant=x.merchant,
            amount=x.amount,
        )

    observed = [dict(link=o.id, city=o.city, **attrs(o)) for o in orders.values()]
    events = [
        dict(event=p.id, reference=p.ref, link=p.target or "", **attrs(p))
        for p in payments.values()
    ]
    rows = receipt_examples(observed, events, projection=True)
    return rows, events


def in_range(ref, x):
    return ref["low"] <= x <= ref["high"]


def eligible_pairs(rows, case, reference):
    # Require the complete as-of training set to equal the deterministic candidate set.
    allowed = {}
    for r in rows:
        pid = r["event"]
        if not r["pairs"] or sorted(r["candidates"]) != case["choices"].get(pid):
            continue
        if all(
            in_range(reference["pair." + f], x)
            for pair in r["pairs"]
            for f, x in zip(csv_models.FIELDS["ranking"], pair, strict=True)
        ):
            allowed[pid] = sorted(r["candidates"])
    return allowed


def assess(profile, orders, payments, *, errors=(), version=0, infer=False):
    meta, models, unavailable = csv_models.load_models()
    descriptors = meta.get("models", {})
    reports = {}
    schema = profile.get("schema", {})
    missing = [
        file + "." + f
        for file, s in schema.items()
        for f in s["fields"]
        if not s["mapping"].get(f) or s["mapping"][f] not in s["columns"]
    ]

    def entry(task, title, status, reason, action, needs=(), warnings=()):
        info = descriptors.get(task, {})
        reports[task] = dict(
            title=title,
            status=status,
            reason=reason,
            action=action,
            missing=list(needs),
            fields=info.get("fields", list(csv_models.FIELDS.get(task, ()))),
            version=info.get("version"),
            warnings=list(warnings),
        )

    block = None
    if errors:
        block = (
            NO,
            errors[0],
            "Fix validation errors and validate the mappings again.",
            missing or ["valid typed rows"],
        )
    elif not schema:
        block = (
            LACK,
            "Only profiled CSV imports have verified inputs.",
            "Import the original files again to record their profile.",
            ["original import profile"],
        )
    elif profile["domain"] != "receipts":
        block = (
            NO,
            "The single-order capture domain is unconfirmed.",
            "Confirm only if each capture pays one order in full.",
            ["receipt domain"],
        )
    elif missing:
        block = (
            LACK,
            "The payment link column is absent.",
            "Map payment order ID. Individual blank links are allowed.",
            missing,
        )
    elif any(
        x.time.second or x.time.microsecond
        for table in (payments, orders)
        for x in table.values()
    ):
        block = (
            NO,
            "Sub-minute timestamps differ from the training grain.",
            "Use source events recorded on exact UTC minutes. Keep precise events for rules.",
            ["minute-grain events"],
        )
    elif len(payments) < drift.MINIMUM:
        block = (
            LACK,
            "Fewer than 30 captures cannot establish a distribution.",
            "Provide at least 30 captures from the same store.",
            ["30 captures"],
        )
    rows = []
    comparisons = []
    eligible = {}
    risk = []
    if not block and meta:
        rows, events = project(orders, payments)
        times = [p.time for p in payments.values()]
        case = inspect_case(
            orders,
            payments,
            min(times),
            max(times) + timedelta(seconds=1),
            lambda: None,
        )
        ref = meta["reference"]
        features = ref["features"]
        eligible = eligible_pairs(rows, case, features)
        comparisons = drift.compare(
            [r if r["event"] in eligible else dict(r, pairs=[]) for r in rows],
            events,
            ref,
        )
        outside = sum(
            not in_range(features["log_amount"], r["values"][0]) for r in rows
        )
        unlinked = sum(r["missing"] for r in rows)
        bad_links = sum(
            bool(
                p.target
                and (
                    p.target not in orders
                    or orders[p.target].merchant != p.merchant
                    or not timedelta()
                    <= p.time - orders[p.target].time
                    <= timedelta(minutes=30)
                )
            )
            for p in payments.values()
        )
        if outside * 2 > len(rows):
            block = (
                NO,
                "Most payment amounts fall outside the training range.",
                "Verify rupees, currency and store pricing. Do not rescale to fit.",
            )
        elif (unlinked + bad_links) * 2 > len(rows):
            block = (
                LACK,
                "Most captures lack a verifiable merchant and time link.",
                "Check order IDs, merchant keys and UTC coverage.",
            )
        if outside:
            risk.append(f"{outside} amounts outside training support.")
        issues = set(case["conflicts"])
        if any(f["kind"] == "possible_swap" for f in case["findings"]):
            issues.add("possible_swap")
        if issues:
            risk.append("DataDNA conflicts · " + ", ".join(sorted(issues)))
        if bad_links:
            risk.append(f"{bad_links} unverified order references or times.")
    for task, title in (
        ("anomaly", "Isolation Forest · receipts"),
        ("ranking", "XGBoost · candidate order"),
    ):
        if block:
            entry(task, title, *block)
        elif task in unavailable:
            entry(
                task,
                title,
                ABSENT,
                unavailable[task],
                "Restore matching local exports and recheck.",
                ["verified artifact"],
            )
        elif task == "ranking" and not eligible:
            entry(
                task,
                title,
                LACK,
                "No matching as-of group with 2–4 candidates inside all six training ranges.",
                "Check blank links, same-merchant prices, occupied orders and the 30-minute window.",
                ["eligible comparison group"],
            )
        else:
            warnings = risk.copy()
            for c in comparisons:
                if c["feature"].startswith("pair.") and task != "ranking":
                    continue
                if c["warning"]:
                    warnings.append("Distribution shift · " + c["feature"])
            if task == "ranking":
                if sum(map(len, eligible.values())) < drift.MINIMUM:
                    warnings.append("Pair drift unverified below 30 candidate rows.")
                skipped = len(case["choices"]) - len(eligible)
                if skipped:
                    warnings.append(
                        f"{skipped} groups outside the ranking contract retain rules only."
                    )
                reason = f"{len(eligible)} groups match both candidate sets and the trained feature ranges."
            else:
                reason = (
                    f"All nine observed features available for {len(rows)} captures."
                )
            entry(
                task,
                title,
                CAUTION if warnings else OK,
                reason,
                "Review shifts and check original receipts."
                if warnings
                else "Verify predictions against independent evidence.",
                warnings=warnings,
            )

    runtime = descriptors.get("runtime")
    limits = runtime and runtime["ranges"]
    entry(
        "runtime",
        "XGBoost · SQL runtime",
        NO if runtime else ABSENT,
        (
            f"Q1/Q2 training used {limits[0][0]}–{limits[0][1]} captures and {limits[1][0]}–{limits[1][1]} orders. Each file allows 5,000."
            if limits
            else "Training ranges unavailable."
        )
        + " CSV has no verified pre-execution plan.",
        "Use measured QueryMind trials in the isolated lab.",
        ["matched PostgreSQL plan and scale"],
    )
    for item in meta.get("offline", []):
        source, task, seed = item["source"], item["task"], item["seed"]
        key = f"{task}-{source}-{seed}"
        algorithm = "Isolation Forest" if task in ("anomaly", "amount") else "XGBoost"
        if task == "amount":
            need = (
                "controlled tenfold amount stress with "
                + ("Olist BRL" if source == "olist" else "synthetic INR")
                + " amounts"
            )
        elif task == "runtime":
            need = source + " projection, workload and matching PostgreSQL plan"
        elif source == "rel-f1":
            need = "driver and constructor start history"
        else:
            need = "a verified live export for this replication seed. Only seed 42 is deployed locally"
        entry(
            key,
            f"{algorithm} · {source} {task} · seed {seed}",
            ABSENT if source == "synthetic" and task in ("ranking", "anomaly") else NO,
            "Offline experiment requires " + need + ".",
            "Keep replication results separate in Research.",
            [need],
        )
        reports[key].update(fields=item["fields"], version=item["version"])
    for key, title, need in (
        (
            "graph",
            "GraphSAGE · receipts",
            "customer identities and a validated masked temporal graph",
        ),
        ("race_graph", "GraphSAGE · rel-f1", "masked race participation graph"),
    ):
        entry(
            key,
            title,
            NO,
            "Offline research requires " + need + ".",
            "See Research for graph seeds 42, 73 and 101.",
            [need],
        )
        reports[key].update(
            fields=[
                "log1p(amount)/12",
                "log1p(age_minutes)/15",
                "minute_of_day/1440",
                "log1p(degree)/5",
            ],
            version=meta.get("graph_run"),
        )
    available = [k for k, r in reports.items() if r["status"] in (OK, CAUTION)]
    mode = profile.get("mode", "rules")
    active = available if mode != "rules" else []
    result = dict(
        name=profile.get("name", "Imported snapshot"),
        schema=schema,
        domain=profile.get("domain", "unknown"),
        records=sum(s["count"] for s in schema.values())
        if schema
        else len(orders) + len(payments),
        requested=mode,
        active=active,
        mode="hybrid" if active else "rules",
        eligible=available,
        models=reports,
        preprocessing=meta.get("preprocessing"),
        training_run=meta.get("run"),
        drift=comparisons,
    )
    if version and schema:
        result["reviewed"] = dict(
            version=version,
            links=sum(p.assigned is not None for p in payments.values()),
            excluded=schema["payments"]["count"] - len(payments),
        )
    if infer and "ranking" in active:
        result["groups"] = eligible
    if infer and "anomaly" in active:
        threshold = descriptors["anomaly"]["threshold"]
        scored = sorted(
            [
                dict(
                    payment_id=r["event"],
                    score=forest.score(models["anomaly"], r["values"]),
                    values=r["values"],
                )
                for r in rows
            ],
            key=lambda r: (-r["score"], r["payment_id"]),
        )
        flagged = sum(s["score"] >= threshold for s in scored)
        result["anomalies"] = dict(
            n=len(rows),
            flagged=flagged,
            threshold=threshold,
            top=scored[: max(8, flagged)],
        )
    return result


def for_run(db, request):
    from sqlalchemy import text
    from .analysis import snapshot

    profile = (
        db.scalar(
            text("SELECT profile FROM import_profile WHERE dataset_id=:key"),
            dict(key=request.dataset_id),
        )
        or {}
    )
    result = assess(
        profile, *snapshot(db, request), version=request.version_no, infer=True
    )
    keys = {"ranking": "pair_ranker", "anomaly": "isolation_forest"}
    return result, {keys[k]: result["models"][k]["version"] for k in result["active"]}
