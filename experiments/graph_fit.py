"""One isolated CPU fit per source and seed. Invoke through experiments.graph_run."""

import json
import os
from random import Random
from statistics import median
import sys
from time import perf_counter

import torch
import torch_geometric

from .download import digest
from .graph_model import (
    BATCH,
    DROP,
    EPOCHS,
    LR,
    PATIENCE,
    WIDTH,
    LinkSAGE,
    initialize,
    pack,
    predict,
    step,
    supervision,
    tiny_check,
)
from .graph_inputs import GRAPH_RUNS, checked_id, cohort, published
from .validation import ranking


def save(path, obj):
    path.write_text(json.dumps(obj, allow_nan=False, indent=2, sort_keys=True) + "\n")


def peak_mib():
    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset / 2**20
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (2**20 if sys.platform == "darwin" else 1024)


def fit(data, folder):
    src, seed = data.source, data.seed
    initialize(seed)
    started = perf_counter()
    train, valid = (data.rows[part] for part in ("train", "validation"))

    def slices(rows):
        return [(data.context.build(r), r["pairs"]) for r in rows]

    training = slices(train)
    evaluation = slices(valid)
    prep = perf_counter() - started
    # Never insert a missing positive into the pool. Validation counts all misses.
    labels = supervision(train, data.answers["train"])
    check = tiny_check(src, training, labels)
    initialize(seed)
    rng = Random(seed)
    model = LinkSAGE(src)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    validation = [
        pack(src, evaluation[i : i + BATCH]) for i in range(0, len(valid), BATCH)
    ]
    best = -1.0
    epoch_log = []
    predictions = []
    started = perf_counter()
    for epoch in range(1, EPOCHS + 1):
        start = perf_counter()
        rng.shuffle(labels)
        total = 0.0
        for i in range(0, len(labels), BATCH):
            group = labels[i : i + BATCH]
            batch = pack(src, [training[j] for j, _ in group])
            total += len(group) * step(model, optimizer, batch, [t for _, t in group])
        scores = predict(model, validation)
        stats = ranking(valid, scores, data.answers["validation"])
        elapsed = perf_counter() - start
        epoch_log.append(
            dict(
                epoch=epoch, loss=total / len(labels), seconds=elapsed, validation=stats
            )
        )
        predictions.append(scores)
        if stats["mrr"] > best:
            best = stats["mrr"]
            selected = epoch
            torch.save(model.state_dict(), folder / "weights.pt")
        print(
            src,
            seed,
            epoch,
            "loss",
            round(total / len(labels), 6),
            "MRR",
            round(stats["mrr"], 6),
            flush=True,
        )
        if epoch - selected >= PATIENCE:
            break
    training_s = perf_counter() - started
    model.load_state_dict(
        torch.load(folder / "weights.pt", weights_only=True, map_location="cpu")
    )
    if predict(model, validation) != predictions[selected - 1]:
        raise ValueError("Checkpoint predictions changed")
    # Seven timed, warm CPU passes over identical pre-packed validation batches.
    timings = []
    for _ in range(7):
        start = perf_counter()
        predict(model, validation)
        timings.append((perf_counter() - start) * 1000)
    save(folder / "validation-logits.json", predictions)
    save(folder / "epochs.json", epoch_log)
    save(folder / "inference-ms.json", timings)
    result = dict(
        source=src,
        seed=seed,
        inputs=data.inputs,
        train=len(train),
        supervised=len(labels),
        validation=len(valid),
        check=check,
        epochs=len(epoch_log),
        best_epoch=selected,
        graph=epoch_log[selected - 1]["validation"],
        controls=data.control,
        training_s=training_s,
        build_s=prep,
        inference_ms=median(timings) / len(valid),
        peak_mib=peak_mib(),
        settings=dict(
            layers=2,
            width=WIDTH,
            lr=LR,
            dropout=DROP,
            batch=BATCH,
            patience=PATIENCE,
            epochs=EPOCHS,
            device="cpu",
            threads=torch.get_num_threads(),
            torch=str(torch.__version__),
            pyg=torch_geometric.__version__,
            python=sys.version.split()[0],
        ),
        artifacts={p.name: digest(p) for p in folder.iterdir()},
    )
    save(folder / "result.json", result)
    print(
        "Selected",
        src,
        seed,
        selected,
        "MRR",
        best,
        "peak MiB",
        result["peak_mib"],
        flush=True,
    )


def main():
    run, s07, src, seed = sys.argv[1:]
    report = published()
    if report["id"] != s07:
        raise ValueError("Published S07 run changed")
    root = GRAPH_RUNS / checked_id(run)
    audit = json.loads((root / "preflight.json").read_text())
    data = cohort(report, src, int(seed))
    if audit["s07"] != s07 or audit["inputs"][src + "-" + seed] != data.inputs:
        raise ValueError("Inputs changed after preflight")
    folder = root / (src + "-" + seed)
    folder.mkdir()
    fit(data, folder)


if __name__ == "__main__":
    os.umask(0o077)
    main()
