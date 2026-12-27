"""Serve explanations only for a pinned, scored candidate with the matching local model."""

import json
from datetime import datetime
from functools import lru_cache
from math import isclose
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import text

from .analysis import saved
from .attribution import explain
from .ranking import load_ranker, pair_inputs
from .reports import ReportError

COVERS = Path(__file__).with_name("covers.local.json")


@lru_cache(maxsize=256)
def cached(version, raw, x):
    model = load_ranker()
    payload = json.loads(raw)
    if not model or version != model[0] or version != payload["version"]:
        raise ValueError("Version changed")
    return explain(model[1], payload["covers"], x)


def explanation_routes(engine):
    router = APIRouter()

    @router.get("/api/v1/runs/{run_id}/explanation", operation_id="explainCandidate")
    def candidate(
        run_id: UUID,
        payment: str = Query(min_length=1, max_length=100),
        order: str = Query(min_length=1, max_length=100),
    ) -> dict:
        if "\0" in payment + order:
            raise ReportError("Invalid identifier.")
        with engine.connect() as db:
            run, _ = saved(db, run_id)
            row = db.execute(
                text("""
                SELECT f.evidence,c.rank_score FROM finding f JOIN candidate c ON c.finding_id=f.id
                WHERE f.run_id=:run AND f.payment_id=:p AND f.kind='missing_link' AND c.order_id=:o
            """),
                dict(run=run_id, p=payment, o=order),
            ).one_or_none()
        if not row or row.rank_score is None:
            raise ReportError("No ranked candidate for this payment.", 404, "no_score")
        e = row.evidence
        options = e["order_details"]
        values = pair_inputs(
            datetime.fromisoformat(e["captured_at"]),
            e["amount_paise"],
            [c["lag_seconds"] / 60 for c in options.values()],
        )[list(options).index(order)]
        version = run.model_versions.get("pair_ranker")
        try:
            if (load_ranker() or (None,))[0] != version:
                raise ValueError("Ranker unavailable")
            local = cached(version, COVERS.read_bytes(), tuple(values))
            if not isclose(local["output"], row.rank_score, abs_tol=1e-6):
                raise ValueError("Score mismatch")
        except (
            OSError,
            TypeError,
            KeyError,
            IndexError,
            ValueError,
            ArithmeticError,
            RecursionError,
        ):
            raise ReportError(
                "Matching explanation artifacts unavailable. Run make explain for this model.",
                409,
                "unavailable",
            )
        return dict(local, version=version)

    @router.get("/api/v1/runs/{run_id}/anomaly/{index}", operation_id="explainAnomaly")
    def anomaly(run_id: UUID, index: int) -> dict:
        from .csv_models import load_models
        from .forest import why

        with engine.connect() as db:
            run, _ = saved(db, run_id, required=False)
        rows = (run.compatibility or {}).get("anomalies", {}).get("top", [])
        if not 0 <= index < len(rows):
            raise ReportError("No matching anomaly score.", 404, "no_score")
        version = run.model_versions.get("isolation_forest")
        meta, models, _ = load_models()
        bundle = models.get("anomaly")
        if (
            bundle
            and version == bundle["version"]
            and meta["run"] == run.compatibility["training_run"]
        ):
            result = why(bundle, rows[index]["values"])
            if isclose(result["anomaly"], rows[index]["score"], abs_tol=1e-9):
                return dict(result, version=version)
        raise ReportError(
            "Matching forest unavailable. Restore the original numeric export.",
            409,
            "unavailable",
        )

    return router
