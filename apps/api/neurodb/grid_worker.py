"""Read one frozen training projection from stdin. No SQL, paths, connections or flags from a user."""

import json
import sys
from datetime import datetime, timedelta, UTC
from uuid import UUID

from .db import database
from .lab import LabError, benchmark
from .metrics import VARIANTS
from .reports import NewRun
from .workloads import parameters, grid, PROTOCOL


def convert(rows, seed):
    key = UUID(parameters(next(iter(grid())), seed)["dataset_id"])

    def stamp(row):
        minute = int(row["minute"])
        if not ("2026-10-01" <= row["day"] < "2026-11-24" and 0 <= minute < 1440):
            raise ValueError("Nontraining date")
        return datetime.fromisoformat(row["day"]).replace(tzinfo=UTC) + timedelta(
            minutes=minute
        )

    return dict(
        store_order=[
            (
                key,
                r["link"],
                r["customer"],
                r["merchant"],
                r["city"],
                stamp(r),
                int(r["amount"]),
            )
            for r in rows["orders"]
        ],
        capture=[
            (
                key,
                r["event"],
                r["merchant"],
                r["reference"],
                stamp(r),
                int(r["amount"]),
                r["link"] or None,
            )
            for r in rows["captures"]
        ],
        resolution=[],
    )


def main():
    payload = json.load(sys.stdin)
    seed = payload["seed"]
    rows = convert(payload, seed)
    source = database("worker")
    for key in payload["keys"]:
        request = NewRun.model_validate(parameters(key, seed))
        record = dict(
            group=key, grid=PROTOCOL, variant=VARIANTS[request.template], seed=seed
        )

        def tick(phase, n):
            record.update(phase=phase, completed=n)

        try:
            with source.connect() as conn:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                benchmark(
                    conn,
                    request,
                    record["variant"],
                    seed,
                    "research-v1",
                    tick,
                    record,
                    projection=rows,
                )
            record.update(state="complete", phase="done")
        except Exception as exc:
            code = str(exc) if isinstance(exc, LabError) else type(exc).__name__
            if getattr(getattr(exc, "orig", exc), "sqlstate", None) in (
                "57014",
                "55P03",
            ):
                code = "timeout"
            record.update(state="failed", error=code, decision="inconclusive")
        print(json.dumps(record), flush=True)
        if record["state"] == "failed":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
