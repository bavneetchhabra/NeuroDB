"""Recompute public S09 aggregates from the private evaluation ledger."""

from collections import Counter, defaultdict
from statistics import mean, stdev

from . import blind
from .download import digest
from .freeze import SEEDS
from .graph_inputs import WEB, load, published
from .heldout import save
from .validation import at_budget, ranking, regression


REQUIRED_LOGS = {
    "opened.json": {"manifest.json", "selection.json", "sealed-log.json"},
    "complete.json": {"opened.json", "cases.json", "excluded.json"},
}
PUBLIC_MANIFEST = (
    "schema",
    "id",
    "recorded_utc",
    "commit",
    "hardware",
    "selection_sha256",
    "sources",
    "controls",
    "code",
    "frozen",
    "fresh",
)
TRIAL_FIELDS = (
    "group",
    "template",
    "seed",
    "median_ms",
    "variant",
    "gain_pct",
    "write_loss_pct",
    "index_bytes",
    "unseen_template",
)
PREDICTORS = ("median", "cost", "xgboost")


def verified(root, name):
    index = root / name
    if index.is_symlink():
        raise ValueError("Unexpected link to S09 checksums")
    entries = load(index)
    if not isinstance(entries, dict) or not REQUIRED_LOGS[name] <= entries.keys():
        raise ValueError("Incomplete S09 checksums")
    for file, checksum in entries.items():
        path = root / file
        if (
            path.name != file
            or path.is_symlink()
            or not path.is_file()
            or digest(path) != checksum
        ):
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
            for m in PREDICTORS
        }
        extra["fallback_rows"] = sum(r["unseen_template"] for r in rows)
        extra["trials"] = [
            {
                **{k: r[k] for k in TRIAL_FIELDS},
                "predictions": {m: r["predictions"][m] for m in PREDICTORS},
            }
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
        **extra,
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


def audit_runtime(jobs, *, required_sources=None):
    """Recheck each held-out pair against its original workload and timings."""
    from . import runtime, real_runtime

    seen = set()
    for job in jobs:
        if job["task"] != "runtime":
            continue
        src = job["source"]
        synthetic = src == "synthetic"
        if not synthetic and src not in real_runtime.REAL:
            raise ValueError("Unknown runtime source")
        base = runtime.ROOT if synthetic else real_runtime.ROOT / src
        grid = runtime.grid() if synthetic else real_runtime.grid(src)
        expected = {k: v[1] for k, v in grid.items() if v[0] == "reserved"}
        grouped = defaultdict(list)
        for row in job["rows"]:
            grouped[row["group"]].append(row)
        if grouped.keys() != expected.keys() or any(
            len(g) != 2 for g in grouped.values()
        ):
            raise ValueError("Missing reserved pair")
        seed = job["seed"]
        if seed not in SEEDS or (src, seed) in seen:
            raise ValueError("Invalid or repeated runtime seed")
        seen.add((src, seed))
        _, info = (
            runtime.inputs(seed) if synthetic else real_runtime.source_info(src, seed)
        )
        for key, pair in grouped.items():
            path = base / str(seed) / (key + ".json")
            record = load(path)
            if synthetic:
                runtime.check(record, seed, key, info)
            else:
                real_runtime.check(record, src, seed, key, info)
            sides = {"baseline": "a", record["variant"]: "b"}
            if {r["variant"] for r in pair} != sides.keys():
                raise ValueError("Missing or unapproved runtime layout")
            shared = dict(
                template=expected[key],
                seed=seed,
                evidence=digest(path),
                gain_pct=record["gain_pct"],
                write_loss_pct=record["write_loss_pct"],
                index_bytes=record["index_bytes"],
            )
            for row in pair:
                side = sides[row["variant"]]
                if any(row.get(k) != v for k, v in shared.items()) or (
                    row["median_ms"] != record["reads"][side]["median_ms"]
                ):
                    raise ValueError("Reserved trial differs from the PostgreSQL log")
    if required_sources is not None and seen != {
        (source, seed) for source in required_sources for seed in SEEDS
    }:
        raise ValueError(
            "Held-out runtime coverage differs from the completed S07 models"
        )


def aggregate(root):
    from .evaluate import protocol

    verified(root, "complete.json")
    verified(root, "opened.json")
    private = load(root / "manifest.json")
    manifest = {key: private[key] for key in PUBLIC_MANIFEST}
    fixed, sha = protocol()
    if (
        manifest["id"] != root.name
        or fixed != load(root / "selection.json")
        or sha != manifest["selection_sha256"]
    ):
        raise ValueError("Stale evidence")
    ledger = load(root / "sealed-log.json")
    fitted = published()
    supported = {
        r["source"]
        for r in fitted["records"]
        if r["task"] == "runtime" and r["state"] == "complete"
    }
    audit_runtime(ledger["jobs"], required_sources=supported)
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
    missing = [
        {"source": s, "task": "runtime", "reason": "No complete measured S07 model"}
        for s in ("synthetic", "olist", "rel-f1", "salt")
        if s not in supported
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
        ),
    )
