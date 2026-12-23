"""Load audited observed rows into temporary tables in the disposable PostgreSQL test service."""

import argparse
import subprocess

from .dashboard import SPLITS, audit
from .download import HERE, raw


def check(seed):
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
    check(parser.parse_args().seed)
