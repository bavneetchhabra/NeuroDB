"""Recompute public S09 aggregates from the private evaluation ledger."""

from collections import Counter, defaultdict
from statistics import mean, stdev

from . import blind
from .download import digest
from .freeze import SEEDS
from .graph_inputs import WEB, load, published
from .heldout import save
from .validation import at_budget, ranking, regression


def verified(root, name):
    entries = load(root / name)
    for file, checksum in entries.items():
        if (root / file).parent != root or digest(root / file) != checksum:
            raise ValueError("S09 log changed: " + file)


def finish(root):
    verified(root, "opened.json")
    if (root / "complete.json").exists():
        verified(root, "complete.json")
        return
    cases = load(root / "sealed-log.json")["cases"]
    records = [blind.evaluate_case(**item) for item in cases]
    save(root / "cases.json", records)
    save(
        root / "excluded.json",
        [
            {k: c[k] for k in ("case", "seed", "kind", "reason")}
            for c in records
            if c["status"] == "excluded"
        ],
    )
    save(
        root / "complete.json",
        {n: digest(root / n) for n in ("opened.json", "cases.json", "excluded.json")},
    )


def detection(job):
    import numpy as np

    labels = job["kinds"]
    upper = np.quantile(
        [x for x, k in zip(job["amounts"], labels, strict=True) if not k], 0.95
    )
    scores = {}
    for model, values in job["scores"].items():
        stats, weights = at_budget(labels, values)
        hits = stats["budget"] - stats["false_positives"]
        positives = sum(bool(k) for k in labels)
        stats.update(
            tp=hits,
            fp=stats["false_positives"],
            fn=positives - hits,
            tn=len(labels) - positives - stats["false_positives"],
            extra_hits=sum(
                w
                for w, k, v in zip(weights, labels, job["scores"]["rules"], strict=True)
                if k and not v
            ),
            ordinary_high_value_review_rate=mean(
                w
                for w, k, x in zip(weights, labels, job["amounts"], strict=True)
                if not k and x >= upper
            ),
        )
        scores[model] = stats
    return len(labels), scores


def score(job, fixed):
    task, src = job["task"], job["source"]
    extra = {}
    if task == "ranking":
        n = len(job["pool"])
        stats = {
            m: ranking(job["pool"], values, job["answers"])
            for m, values in job["scores"].items()
        }
        if len({s["coverage"] for s in stats.values()}) != 1:
            raise ValueError("Inconsistent coverage")
        extra["selected"] = fixed["selection"][src]["default"]
        if job["prefix"]:
            task = job["prefix"].rstrip("-")
    elif task == "runtime":
        rows = job["rows"]
        n = len(rows)
        stats = {
            m: regression(
                [r["median_ms"] for r in rows], [r["predictions"][m] for r in rows]
            )
            for m in ("median", "cost", "xgboost")
        }
        extra["fallback_rows"] = sum(r["unseen_template"] for r in rows)
        extra["trials"] = [
            {k: v for k, v in r.items() if k not in ("values", "evidence")}
            for r in rows
        ]
    else:
        n, stats = detection(job)
    return dict(
        source=src,
        task=task,
        seed=job["seed"],
        n=n,
        scores=stats,
        seconds=job["seconds"],
        **extra
    )


def compare(records):
    groups = defaultdict(list)
    for record in records:
        for model, scores in record["scores"].items():
            groups[record["task"], record["source"], model].append((record, scores))
    rows = []
    for (task, src, model), items in groups.items():
        if sorted(r["seed"] for r, _ in items) != sorted(SEEDS):
            raise ValueError("Missing paired seed")
        values = {
            k: [s[k] for _, s in items]
            for k, v in items[0][1].items()
            if type(v) in (int, float) and k != "n"
        }
        rows.append(
            dict(
                task=task,
                source=src,
                model=model,
                n=sum(r["n"] for r, _ in items),
                selected=items[0][0].get("selected") == model,
                means={k: mean(v) for k, v in values.items()},
                sd={k: stdev(v) for k, v in values.items()},
            )
        )
    return sorted(rows, key=lambda r: (r["task"], r["source"], r["model"]))


def audit_runtime(jobs):
    from . import runtime, real_runtime

    seen = set()
    for job in jobs:
        if job["task"] != "runtime":
            continue
        src = job["source"]
        base = runtime.ROOT if src == "synthetic" else real_runtime.ROOT / src
        grid = runtime.grid() if src == "synthetic" else real_runtime.grid(src)
        expected = {k for k, v in grid.items() if v[0] == "reserved"}
        if Counter(r["group"] for r in job["rows"]) != {k: 2 for k in expected}:
            raise ValueError("Missing reserved pair")
        for row in job["rows"]:
            key = row["group"]
            side = "a" if row["variant"] == "baseline" else "b"
            path = base / str(job["seed"]) / (key + ".json")
            if (
                (path, side) in seen
                or row["evidence"] != digest(path)
                or row["median_ms"] != load(path)["reads"][side]["median_ms"]
            ):
                raise ValueError("Reserved trial differs from the PostgreSQL log")
            seen.add((path, side))


def aggregate(root):
    from .evaluate import protocol

    verified(root, "complete.json")
    verified(root, "opened.json")
    manifest = load(root / "manifest.json")
    # The local file manifest stays private. Publish the verified source revisions.
    manifest.pop("inputs")
    fixed, sha = protocol()
    if (
        manifest["id"] != root.name
        or fixed != load(root / "selection.json")
        or sha != manifest["selection_sha256"]
    ):
        raise ValueError("Stale evidence")
    ledger = load(root / "sealed-log.json")
    audit_runtime(ledger["jobs"])
    cases = load(root / "cases.json")
    # Replay all decisions without regenerating answers or measuring new latencies.
    for item, logged in zip(ledger["cases"], cases, strict=True):
        replay = blind.evaluate_case(**item)
        replay["solve_ms"] = logged["solve_ms"]
        for check, prior in zip(
            replay.get("results", []), logged.get("results", []), strict=True
        ):
            check["elapsed_ms"] = prior["elapsed_ms"]
        if replay != logged:
            raise ValueError("Policy replay mismatch")
    counts = Counter(c["status"] for c in cases)
    counts["initial_misses"] = sum(
        not c["contains"] for c in cases if c["status"] == "initially_resolved"
    )
    reasons = Counter(c["reason"] for c in cases if c["status"] == "excluded")
    records = [score(j, fixed) for j in ledger["jobs"]]
    # A separate, unscored illustration prevents a public witness disclosing a test receipt.
    from .controls import blind_case

    illustration, _ = blind_case(870002, "two_pairs")
    evidence = blind.worlds(blind.solve(illustration), illustration["city"])
    graph = load(WEB / "graph.local.json")
    fitted = published()
    missing = [
        {"source": s, "task": "runtime", "reason": "No complete measured S07 model"}
        for s in ("synthetic", "olist", "rel-f1", "salt")
        if not any(r["task"] == "runtime" and r["source"] == s for r in records)
    ]
    cards = [
        {
            k: r[k]
            for k in (
                "task",
                "source",
                "seed",
                "train",
                "validation",
                "state",
                "steps",
                "seconds",
                "scores",
                "history",
            )
            if k in r
        }
        for r in fitted["records"]
    ]
    return dict(
        **manifest,
        selection=fixed,
        units=dict(
            currency="INR", money="paise", latency="ms", duration="s", rates="fraction"
        ),
        cases=dict(counts),
        exclusions=dict(reasons),
        policies=blind.summarize(cases),
        cohorts={
            name: blind.summarize(sample)
            for name, sample in [
                ("frozen", cases[: manifest["frozen"]]),
                ("fresh", cases[manifest["frozen"] :]),
            ]
        },
        random_repeats=blind.REPEATS,
        ablation="Identical guaranteed choices and intervals with model scores removed.",
        evidence=evidence,
        unavailable=missing,
        records=records,
        comparison=compare(records),
        training=dict(
            graph=graph["records"],
            baselines=cards,
            versions={k: fitted[k] for k in ("python", "numpy", "sklearn", "xgboost")},
        )
    )
