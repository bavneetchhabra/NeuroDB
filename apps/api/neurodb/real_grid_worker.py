"""Run fixed trials over one observed, training-only projection. No per-row output."""

import argparse
import json
import sys
from .lab import LabError
from .real_workloads import REAL, grid
from .source_lab import read_projection, trial


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=REAL)
    parser.add_argument("seed", type=int, choices=(42, 73, 101))
    parser.add_argument("keys", nargs="+")
    args = parser.parse_args()
    if not set(args.keys) <= grid(args.source).keys() or len(set(args.keys)) != len(
        args.keys
    ):
        raise ValueError("Invalid configuration")
    data = read_projection(args.source, sys.stdin)
    for key in args.keys:
        record = {}
        try:
            trial(args.source, args.seed, data, record, key=key)
            record["state"] = "complete"
        except Exception as exc:
            error = str(exc) if isinstance(exc, LabError) else type(exc).__name__
            if getattr(getattr(exc, "orig", exc), "sqlstate", None) in (
                "57014",
                "55P03",
            ):
                error = "timeout"
            record.update(state="failed", error=error, decision="inconclusive")
        print(json.dumps(record, default=str, allow_nan=False), flush=True)
        if record["state"] == "failed":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
