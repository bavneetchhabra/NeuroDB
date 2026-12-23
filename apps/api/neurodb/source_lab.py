"""Offline only. Accept a projected training CSV on stdin, never a file path or SQL."""

from contextlib import contextmanager
import argparse
import csv
import json
import sys
from datetime import date
from random import Random
from time import perf_counter_ns

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .db import database
from .real_workloads import grid, EXTRA_SQL, VERSION
from .lab import (
    BATCH,
    LIMITS,
    PAIRS,
    WARMUPS,
    LabError,
    analyze,
    copies,
    decide,
    evidence,
    isolated,
    machine,
    measured,
    timed_read,
)

WORKLOADS = {
    "salt": (
        "day_offset integer NOT NULL CHECK(day_offset>=0), items integer NOT NULL CHECK(items>=0)",
        "CREATE INDEX document_day ON observations(day_offset)",
        "document_day",
        """SELECT day_offset,count(*),sum(items) FROM observations
           WHERE day_offset>=:low AND day_offset<:high GROUP BY day_offset ORDER BY day_offset""",
        dict(low=30, high=60),
    ),
    "olist": (
        "brl_cents bigint NOT NULL CHECK(brl_cents>0), method text NOT NULL",
        "CREATE INDEX amount_band ON observations(brl_cents)",
        "amount_band",
        """SELECT method,count(*),sum(brl_cents) FROM observations
           WHERE brl_cents>=:low AND brl_cents<:high GROUP BY method ORDER BY method""",
        dict(low=10000, high=10500),
    ),
    "rel-f1": (
        "race_day date NOT NULL",
        "CREATE INDEX race_date ON observations(race_day)",
        "race_date",
        """SELECT race_day,count(*) FROM observations
           WHERE race_day>=:low AND race_day<:high GROUP BY race_day ORDER BY race_day""",
        dict(low=date(2003, 1, 1), high=date(2004, 1, 1)),
    ),
}


def read_projection(source, stream):
    if source not in WORKLOADS:
        raise ValueError("Unsupported source")
    rows = []
    for row in csv.reader(stream, strict=True):
        if source == "olist":
            value, method = row
            if not 0 < int(value) < 2**63 or method not in {
                "credit_card",
                "boleto",
                "voucher",
                "debit_card",
                "not_defined",
            }:
                raise ValueError("Invalid payment projection")
            rows.append((int(value), method))
        elif source == "salt":
            offset, item_count = map(int, row)
            if not 0 <= offset < 2**31 or not 0 <= item_count < 2**31:
                raise ValueError("Invalid document projection")
            rows.append((offset, item_count))
        else:
            (day,) = row
            stamp = date.fromisoformat(day)
            if stamp >= date(2005, 1, 1):
                raise ValueError("Expected training dates")
            rows.append((stamp,))
        if len(rows) > (2000000 if source == "salt" else 200000):
            raise ValueError("Unexpected projection size")
    if not rows:
        raise ValueError("Empty projection")
    return rows


def insert(ddl, rows):
    with ddl.connection.driver_connection.cursor() as cursor:
        with cursor.copy("COPY observations FROM STDIN") as stream:
            for row in rows:
                stream.write_row(row)
    ddl.commit()


@contextmanager
def source_connection():
    engine = database("worker")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            yield connection
    finally:
        engine.dispose()


def trial(source, seed, rows, m, *, key=None):
    definition, index, name, sql, params = WORKLOADS[source]
    m.update(
        protocol="source-lab-v1",
        source=source,
        seed=seed,
        variant=name,
        parameters=params,
        rows=len(rows),
        write_batch=BATCH,
        warmups=WARMUPS,
        limits=LIMITS,
        split="train",
    )

    if key is not None:
        partition, template, params = grid(source)[key]
        if template != "grouped":
            sql = EXTRA_SQL[source][template]
        m.update(
            grid=VERSION,
            group=key,
            template=template,
            partition=partition,
            parameters=params,
        )

    def tick(phase, count):
        m.update(phase=phase, completed=count)

    with source_connection() as main, isolated(main) as (ddl, readers), copies(
        ddl, readers
    ) as schemas:
        m.update(machine(ddl))
        for schema in schemas:
            ddl.exec_driver_sql(f"SET search_path TO {schema}")
            ddl.exec_driver_sql(f"CREATE TABLE observations ({definition})")
            ddl.exec_driver_sql("GRANT SELECT ON observations TO lab_read")
            insert(ddl, rows)
            if ddl.scalar(text("SELECT count(*) FROM observations")) != len(rows):
                raise LabError("copy_mismatch")
            analyze(ddl, schema, ["observations"])
        read = timed_read(readers, sql, params)
        measured("placebo", read, tick, m)
        for reader in readers:
            reader.commit()
        ddl.exec_driver_sql(f"SET search_path TO {schemas[1]}")
        start = perf_counter_ns()
        ddl.exec_driver_sql(index)
        ddl.commit()
        m["build_ms"] = (perf_counter_ns() - start) / 1e6
        m["index_bytes"] = ddl.scalar(
            text("SELECT pg_relation_size(CAST(:name AS regclass))"), dict(name=name)
        )
        for schema in schemas:
            analyze(ddl, schema, ["observations"])
        m["plans"] = {
            side: evidence(reader, sql, params) for side, reader in zip("ab", readers)
        }
        measured("reads", read, tick, m)
        m["equal"] = True
        for reader in readers:
            reader.commit()
        rng = Random(seed)
        batches = [rng.choices(rows, k=BATCH) for _ in range(PAIRS)]

        def write(side, i):
            ddl.exec_driver_sql(f'SET search_path TO {schemas[side=="B"]}')
            ddl.commit()
            start = perf_counter_ns()
            insert(ddl, batches[i])
            return None, (perf_counter_ns() - start) / 1e6

        measured("writes", write, tick, m)
        m.update(decide(m))
        m.update(phase="done", completed=PAIRS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=WORKLOADS)
    parser.add_argument("seed", type=int)
    args = parser.parse_args()
    result = {}
    try:
        trial(args.source, args.seed, read_projection(args.source, sys.stdin), result)
        result["state"] = "complete"
    except Exception as exc:
        error = str(exc) if isinstance(exc, LabError) else type(exc).__name__
        if isinstance(exc, SQLAlchemyError) and getattr(exc.orig, "sqlstate", None) in (
            "57014",
            "55P03",
        ):
            error = "timeout"
        result.update(
            state="failed",
            error=error,
            decision="invalid" if result.get("equal") is False else "inconclusive",
        )
    print(json.dumps(result, default=str))
    sys.exit(0 if result["state"] == "complete" else 1)
