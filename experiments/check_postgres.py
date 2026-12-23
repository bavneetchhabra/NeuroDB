"""Load audited observed rows into temporary tables in the disposable PostgreSQL test service."""

import argparse
import subprocess

from .dashboard import SPLITS, audit
from .download import HERE, raw


def check(seed, include_synthetic=False):
    sql = ["BEGIN;", (HERE.parent / "contracts/research.sql").read_text()]
    for source, table, key in (
        ("olist", "olist_payment", "order_id"),
        ("rel-f1", "rel_f1_result", "constructor_id"),
    ):
        profile = audit(source, seed)
        for part in SPLITS:
            rows = (
                raw(source).parent
                / ("prepared-v1-" + str(seed))
                / "observed"
                / (part + ".csv")
            )
            payload = rows.read_text().rstrip("\n")
            if "\\" in payload:
                raise ValueError("Unexpected COPY control character")
            sql += [
                f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER MATCH);",
                payload,
                r"\.",
            ]
        total = sum(profile["splits"].values())
        missing = sum(profile["masked"].values())
        sql += [
            f"""DO $$ BEGIN
          IF (SELECT count(*) FROM {table}) <> {total} OR
             (SELECT count(*) FROM {table} WHERE {key} IS NULL) <> {missing}
          THEN RAISE EXCEPTION 'Count mismatch'; END IF;
          END $$;""",
            f"SELECT '{table}' AS source,count(*) AS rows,count(*)-count({key}) AS masked FROM {table};",
        ]
    if include_synthetic:
        from .freeze import location, verify_frozen

        expected = verify_frozen("synthetic", seed)
        folder = location("synthetic", seed) / "observed"
        for part in SPLITS:
            for table, prefix in (
                ("synthetic_order", "orders-"),
                ("synthetic_capture", ""),
            ):
                payload = (folder / (prefix + part + ".csv")).read_text().rstrip("\n")
                if "\\" in payload:
                    raise ValueError("Unexpected COPY control character")
                sql += [
                    f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER MATCH);",
                    payload,
                    r"\.",
                ]
            sql.append(
                f"""DO $$ BEGIN
                IF (SELECT count(*) FROM synthetic_capture)<>{expected['splits'][part]} OR
                   (SELECT count(*) FROM synthetic_capture WHERE link IS NULL)<>{expected['masked'][part]}
                THEN RAISE EXCEPTION 'Synthetic count mismatch'; END IF;
                END $$;
                SELECT 'synthetic {part}' AS source,count(*) AS rows,count(*)-count(link) AS masked FROM synthetic_capture;
                TRUNCATE synthetic_capture, synthetic_order;"""
            )
    sql.append("ROLLBACK;")
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "testdb",
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "neuro_app",
            "-d",
            "neurodb",
        ],
        input="\n".join(sql) + "\n",
        text=True,
        check=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--all-seeds", action="store_true")
    args = parser.parse_args()
    if args.all_seeds:
        from .freeze import SEEDS, verify_frozen

        for seed in SEEDS:
            for source in ("olist", "rel-f1"):
                verify_frozen(source, seed)
            print("Verified seed", seed, flush=True)
            check(seed, True)
    else:
        check(args.seed)
