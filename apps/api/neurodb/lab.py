"""Only this worker module can provision a benchmark. All SQL is server owned."""

import os
import platform
import secrets
from contextlib import ExitStack, contextmanager, nullcontext
from time import perf_counter_ns
from random import Random
from uuid import uuid4

from sqlalchemy import URL, create_engine, text
from sqlalchemy.pool import NullPool
from .metrics import (
    PAIRS,
    WARMUPS,
    LIMITS,
    VARIANTS,
    decide,
    features,
    identical,
    summarize,
)
from .reports import SQL

INDEXES = {
    "idx_capture_time": "CREATE INDEX idx_capture_time ON capture(dataset_id,captured_at)",
    "idx_merchant_time": "CREATE INDEX idx_merchant_time ON capture(dataset_id,merchant,captured_at)",
}
# No unrelated tables, audit rows or offline labels are shipped to the lab.
TABLES = {
    "store_order": "dataset_id uuid,order_id text,customer_id text NOT NULL,merchant text NOT NULL,city text NOT NULL,ordered_at timestamptz NOT NULL,total_paise bigint CHECK(total_paise>0) NOT NULL,PRIMARY KEY(dataset_id,order_id)",
    "capture": "dataset_id uuid,payment_id text,merchant text NOT NULL,provider_ref text NOT NULL,captured_at timestamptz NOT NULL,amount_paise bigint CHECK(amount_paise>0) NOT NULL,observed_order_id text,PRIMARY KEY(dataset_id,payment_id)",
    "resolution": "dataset_id uuid,version_no int,payment_id text,assigned_order_id text,excluded boolean NOT NULL,PRIMARY KEY(dataset_id,version_no,payment_id)",
}
BATCH = 128


class LabError(Exception):
    pass


def lab_engine(role):
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            username="lab_" + role,
            password=os.environ[f"LAB_{role.upper()}_PASSWORD"],
            host=os.getenv("LAB_HOST", "labdb"),
            database="neuro_lab",
        ),
        poolclass=NullPool,
        hide_parameters=True,
        connect_args=dict(
            connect_timeout=3,
            prepare_threshold=None,
            options="-c statement_timeout=15000 -c lock_timeout=3000 -c timezone=UTC -c jit=off",
        ),
    )


def cluster(connection):
    return connection.scalar(
        text("SELECT system_identifier FROM pg_catalog.pg_control_system()")
    )


@contextmanager
def isolated(main):
    ddl_engine = lab_engine("ddl")
    if (main.engine.url.host, main.engine.url.port or 5432) == (
        ddl_engine.url.host,
        ddl_engine.url.port or 5432,
    ):
        raise LabError("same_endpoint")
    marker = os.environ.get("LAB_MARKER", "")
    if not marker:
        raise LabError("missing_marker")
    source_id = cluster(main)
    with ExitStack() as stack:
        ddl = stack.enter_context(ddl_engine.connect())
        readers = [stack.enter_context(lab_engine("read").connect()) for _ in range(2)]
        lab_id = cluster(ddl)
        if not lab_id or not source_id or source_id == lab_id:
            raise LabError("same_cluster")
        # Keep these exact connections open through cleanup. No reconnect on failure.
        for conn in [ddl, *readers]:
            if (
                cluster(conn) != lab_id
                or conn.scalar(text("SELECT current_database()")) != "neuro_lab"
            ):
                raise LabError("incorrect_target")
            if not conn.scalar(
                text("SELECT to_regclass('public.lab_marker')")
            ) or not secrets.compare_digest(
                conn.scalar(text("SELECT value FROM public.lab_marker")) or "", marker
            ):
                raise LabError("missing_marker")
        if not ddl.scalar(text("SELECT pg_try_advisory_lock(620052)")):
            raise LabError("lab_busy")
        ddl.commit()
        yield ddl, readers


@contextmanager
def copies(ddl, readers):
    schemas = ["trial_" + uuid4().hex + "_" + s for s in "ab"]
    created = []
    try:
        for schema, reader in zip(schemas, readers):
            ddl.exec_driver_sql(f"CREATE SCHEMA {schema}")
            ddl.exec_driver_sql(f"GRANT USAGE ON SCHEMA {schema} TO lab_read")
            ddl.commit()
            created.append(schema)
            reader.exec_driver_sql(f"SET search_path TO {schema}")
            reader.exec_driver_sql("SET statement_timeout='5s'")
            reader.commit()
        yield schemas
    finally:
        for reader in readers:
            reader.rollback()
        if not ddl.invalidated:
            ddl.rollback()
            for schema in created:
                ddl.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
            ddl.commit()


def populate(main, ddl, schema, params, projection=None):
    ddl.exec_driver_sql(f"SET search_path TO {schema}")
    counts = {}
    for table, definition in TABLES.items():
        ddl.exec_driver_sql(f"CREATE TABLE {table} ({definition})")
        # Explicit projection avoids copying any fields added by future migrations.
        columns = definition.split(",PRIMARY KEY")[0].split(",")
        query = (
            "SELECT "
            + ",".join(c.split()[0] for c in columns)
            + f" FROM {table} WHERE dataset_id=:dataset_id"
        )
        if table == "resolution":
            query += " AND version_no=:version_no"
        query += " ORDER BY 2,3"
        rows = (
            main.execution_options(stream_results=True).execute(text(query), params)
            if projection is None
            else nullcontext(projection[table])
        )
        counts[table] = 0
        with rows as stream_rows, ddl.connection.driver_connection.cursor() as cursor:
            with cursor.copy(f"COPY {table} FROM STDIN") as stream:
                for row in stream_rows:
                    stream.write_row(tuple(row))
                    counts[table] += 1
    ddl.exec_driver_sql(
        "CREATE INDEX capture_scope ON capture(dataset_id,merchant,amount_paise,captured_at)"
    )
    ddl.exec_driver_sql(
        "CREATE INDEX order_lookup ON store_order(dataset_id,merchant,total_paise,ordered_at)"
    )
    ddl.exec_driver_sql(
        "CREATE UNIQUE INDEX one_override_per_order ON resolution(dataset_id,version_no,assigned_order_id) WHERE assigned_order_id IS NOT NULL"
    )
    ddl.exec_driver_sql(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO lab_read")
    analyze(ddl, schema)
    return counts


def analyze(ddl, schema, tables=TABLES):
    for table in tables:
        ddl.exec_driver_sql(f"ANALYZE {schema}.{table}")
    ddl.commit()


def evidence(reader, sql, params):
    estimate = reader.scalar(text("EXPLAIN (FORMAT JSON) " + sql), params)[0]["Plan"]
    actual = reader.scalar(
        text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql), params
    )[0]
    return dict(features=features(estimate), estimate=estimate, instrumented=actual)


def measured(phase, action, tick, metrics, ordered=True):
    pairs = []
    first = 0 if phase == "writes" else -WARMUPS
    for index in range(first, PAIRS):
        tick(phase, max(index, 0))
        order = "AB" if index % 2 == 0 else "BA"
        pair = {"order": order}
        results = {}
        for side in order:
            rows, duration = action(side, index)
            pair[side.lower()] = duration
            results[side] = rows
        if phase != "writes":
            if not identical(results["A"], results["B"], ordered):
                metrics.update(equal=False, decision="invalid")
                raise LabError("result_mismatch")
            metrics["result_rows"] = len(results["A"])
        if index >= 0:
            pairs.append(pair)
            metrics["partial"] = {"phase": phase, "pairs": pairs}
    metrics[phase] = summarize(pairs)
    metrics.pop("partial", None)


def timed_read(readers, sql, params):
    query = text(sql)

    def run(side, index):
        conn = readers[side == "B"]
        start = perf_counter_ns()
        rows = conn.execute(query, params).fetchall()
        elapsed = (perf_counter_ns() - start) / 1e6
        return rows, elapsed

    return run


def timed_insert(ddl, schemas, params, seed):
    rng = Random(seed)
    prices = [rng.choice((19900, 49900, 99900)) for _ in range(PAIRS)]
    insert = text(
        """INSERT INTO capture
        SELECT :dataset_id, '~lab-write-' || (:offset_id+i), :vendor, 'ref-' || (:offset_id+i),
                :start_utc + i * interval '1 second', :price, NULL
        FROM generate_series(1,:batch) i"""
    )

    def run(side, index):
        ddl.exec_driver_sql(f'SET search_path TO {schemas[side=="B"]}')
        ddl.commit()
        binds = dict(
            **params,
            offset_id=index * BATCH,
            vendor=f"M{index%5+1}",
            price=prices[index],
            batch=BATCH,
        )
        start = perf_counter_ns()
        count = ddl.execute(insert, binds).rowcount
        ddl.commit()
        elapsed = (perf_counter_ns() - start) / 1e6
        if count != BATCH:
            raise LabError("incomplete_write")
        return None, elapsed

    return run


def machine(ddl):
    return dict(
        machine=platform.machine(),
        cpus=os.cpu_count(),
        system=platform.platform(),
        postgres=ddl.scalar(text("SELECT version()")),
        settings=dict(
            ddl.execute(
                text(
                    """SELECT name,setting FROM pg_settings WHERE name IN
        ('shared_buffers','work_mem','effective_cache_size','random_page_cost','jit','max_parallel_workers_per_gather','synchronous_commit','default_statistics_target')"""
                )
            )
            .tuples()
            .all()
        ),
        read_timeout_ms=5000,
        ddl_timeout_ms=15000,
        lock_timeout_ms=3000,
    )


def benchmark(
    main, request, variant, seed, generator, tick, metrics, *, projection=None
):
    allowed = ("campus-v1", "scale-v1", "csv-v1") if projection is None else ("research-v1",)
    if VARIANTS[request.template] != variant or generator not in allowed:
        raise LabError("unsupported_snapshot")
    params = request.model_dump(exclude_none=True)
    sql = SQL[request.template]
    metrics.update(
        protocol="querymind-v1",
        query=sql,
        index_sql=INDEXES[variant],
        parameters=request.model_dump(mode="json", exclude_none=True),
        seed=seed,
        generator=generator,
        limits=LIMITS,
        warmups=WARMUPS,
        write_batch=BATCH,
    )
    with isolated(main) as (ddl, readers), copies(ddl, readers) as schemas:
        metrics.update(machine(ddl))
        for i, schema in enumerate(schemas):
            tick("copy", i)
            counts = populate(main, ddl, schema, params, projection)
            if i and metrics["counts"] != counts:
                raise LabError("copy_mismatch")
            metrics["counts"] = counts
        read = timed_read(readers, sql, params)
        ordered = request.template != "Q1"
        measured("placebo", read, tick, metrics, ordered)
        for reader in readers:
            reader.commit()
        tick("build", 0)
        ddl.exec_driver_sql(f"SET search_path TO {schemas[1]}")
        start = perf_counter_ns()
        ddl.exec_driver_sql(INDEXES[variant])
        ddl.commit()
        metrics["build_ms"] = (perf_counter_ns() - start) / 1e6
        metrics["index_bytes"] = ddl.scalar(
            text("SELECT pg_relation_size(CAST(:name AS regclass))"), dict(name=variant)
        )
        for schema in schemas:
            analyze(ddl, schema)
        metrics["plans"] = {
            side: evidence(reader, sql, params) for side, reader in zip("ab", readers)
        }
        measured("reads", read, tick, metrics, ordered)
        metrics["equal"] = True
        for reader in readers:
            reader.commit()
        measured("writes", timed_insert(ddl, schemas, params, seed), tick, metrics)
        metrics.update(decide(metrics))
        if generator == "campus-v1":
            metrics["decision"] = "teaching fixture only"
