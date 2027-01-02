"""Read pinned rows, derive evidence and save the proof in a single transaction."""

import json
import os
from time import monotonic
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel
from sqlalchemy import text

from .benchmarks import Job, lookup
from .proof import analyze, world, RULES
from .ranking import candidate_scores, load_ranker
from .quality import Order, Payment
from .reports import ReportError, Run

VERSION = "proof-2"
DEADLINE = float(os.getenv("ANALYSIS_SECONDS", "2"))
if not 0 < DEADLINE <= 2:
    raise RuntimeError("ANALYSIS_SECONDS must be greater than zero and at most two")


class Candidate(BaseModel):
    order_id: str
    city: str
    lag_seconds: float
    reasons: list[str]
    feasible: bool | None = None
    rank_score: float | None = None


class Finding(BaseModel):
    id: UUID
    payment_id: str
    kind: str
    evidence: dict
    candidates: list[Candidate]


class Scenarios(BaseModel):
    run_id: UUID
    rules_version: str
    state: str
    coverage: dict | None = None
    conflicts: list[str]
    duplicate_preview: list[str]
    components: list[dict]
    conditional: dict | None = None
    scenarios: list[dict]


def snapshot(db, request):
    args = request.model_dump(exclude_none=True)
    rows = db.execute(
        text(
            """
        SELECT c.payment_id, c.merchant, c.provider_ref, c.amount_paise, c.captured_at,
               c.observed_order_id, r.assigned_order_id
        FROM capture c LEFT JOIN resolution r ON c.dataset_id=r.dataset_id
             AND c.payment_id=r.payment_id AND r.version_no=:version_no
        WHERE c.dataset_id=:dataset_id AND NOT coalesce(r.excluded,false)
    """
        ),
        args,
    )
    payments = {r[0]: Payment(*r) for r in rows}
    rows = db.execute(
        text(
            """
        SELECT order_id, merchant, city, total_paise, ordered_at
        FROM store_order WHERE dataset_id=:dataset_id
    """
        ),
        args,
    )
    orders = {r[0]: Order(*r) for r in rows}
    return orders, payments


def saved(db, run_id, required=True):
    row = db.execute(
        text(
            """
        SELECT r.result, a.proof FROM report_run r
        LEFT JOIN run_analysis a ON a.run_id=r.id WHERE r.id=:id AND NOT EXISTS(SELECT FROM import_archive a WHERE a.dataset_id=r.dataset_id)
    """
        ),
        dict(id=run_id),
    ).one_or_none()
    if row is None:
        raise ReportError("Report run not found.", 404, "not_found")
    if required and row.proof is None:
        raise ReportError("Analyze this report first.", 409, "not_analyzed")
    result = Run.model_validate(row.result)
    if row.proof is not None:
        result.state = row.proof["state"]
        result.conditional = row.proof.get("conditional")
    return result, row.proof


def compute(db, request):
    start = monotonic()
    orders, payments = snapshot(db, request)
    return analyze(
        orders,
        payments,
        request.start_utc,
        request.end_utc,
        request.city,
        request.template == "Q3",
        DEADLINE - (monotonic() - start),
        merchant=request.merchant,
    )


def record(db, run_id):
    run, proof = saved(db, run_id, required=False)
    if proof is not None:
        return proof
    request = run.request
    proof = compute(db, request)
    findings = proof.pop("findings")
    proof["rules_version"] = VERSION
    inserted = db.scalar(
        text(
            """
        INSERT INTO run_analysis(run_id, rules_version, proof)
        VALUES (:id, :version, CAST(:data AS jsonb))
        ON CONFLICT DO NOTHING RETURNING run_id
    """
        ),
        dict(id=run_id, version=VERSION, data=json.dumps(proof)),
    )
    if inserted is None:
        return saved(db, run_id)[1]

    ranker = None
    if run.model_versions.get("pair_ranker"):
        if run.compatibility is None:
            ranker = load_ranker()
        else:
            from .csv_models import load_models
            meta, models, _ = load_models()
            if meta.get("run") == run.compatibility.get("training_run"):
                ranker = models.get("ranking")
    groups = (run.compatibility or {}).get("groups", {})
    for item in findings:
        fid = uuid4()
        options = item["candidates"]
        details = {
            c["order_id"]: dict(
                city=c["city"], lag_seconds=c["lag_seconds"], feasible=c.get("feasible")
            )
            for c in options
        }
        db.execute(
            text(
                """
            INSERT INTO finding(id, run_id, payment_id, kind, evidence)
            VALUES (:fid, :run, :payment, :kind, CAST(:data AS jsonb))
        """
            ),
            dict(
                fid=fid,
                run=run_id,
                payment=item["payment_id"],
                kind=item["kind"],
                data=json.dumps(dict(item["evidence"], order_details=details)),
            ),
        )
        if options:
            scores = {}
            if ranker and (run.compatibility is None or
                groups.get(item["payment_id"]) == sorted(c["order_id"] for c in options)):
                scores = candidate_scores(item, run.model_versions["pair_ranker"], ranker)
            db.execute(
                text(
                    """
                INSERT INTO candidate(finding_id, order_id, reasons, rank_score)
                VALUES (:fid, :oid, CAST(:reasons AS jsonb), :score)
            """
                ),
                [
                    dict(
                        fid=fid,
                        oid=c["order_id"],
                        reasons=json.dumps(c["reasons"]),
                        score=scores.get(c["order_id"]),
                    )
                    for c in options
                ],
            )
    return proof


def page(run_id, proof, limit, offset):
    summary = proof.get("conditional")
    # Large cases keep exact bounds without a count or a list of mappings.
    count = int((summary or {}).get("scenario_count", 0))
    groups = [
        dict(
            payments=g["payments"],
            **(
                dict(combinations=g["combinations"], feasible=len(g["matches"]))
                if "matches" in g
                else {}
            ),
        )
        for g in proof["groups"]
    ]
    return Scenarios(
        run_id=run_id,
        rules_version=proof["rules_version"],
        state=proof["state"],
        conflicts=proof["conflicts"],
        coverage=proof.get("coverage"),
        duplicate_preview=proof.get("duplicate_preview", []),
        components=groups,
        conditional=summary,
        scenarios=[world(proof, i) for i in range(offset, min(count, offset + limit))],
    )


class Evidence(BaseModel):
    model_config = {"extra": "forbid"}
    run: Run
    findings: list[Finding]
    jobs: list[Job]
    engine_revision: str
    assumptions: list[str]


def read_findings(db, run_id, limit, offset):
    rows = db.execute(
        text(
            """
        SELECT f.id, f.payment_id, f.kind, f.evidence, c.order_id, c.rank_score, c.reasons, o.city AS source_city
        FROM (SELECT * FROM finding WHERE run_id=:id
              ORDER BY payment_id, kind LIMIT :limit OFFSET :offset) f
        JOIN report_run u ON u.id=f.run_id
        LEFT JOIN store_order o ON o.dataset_id=u.dataset_id
          AND o.order_id=f.evidence->>'effective_order_id'
        LEFT JOIN candidate c ON c.finding_id=f.id
        ORDER BY f.payment_id,f.kind,c.order_id
    """
        ),
        dict(id=run_id, limit=limit, offset=offset),
    )
    results = {}
    for row in rows:
        if row.id not in results:
            results[row.id] = Finding(
                id=row.id,
                payment_id=row.payment_id,
                kind=row.kind,
                evidence={
                    k: v for k, v in row.evidence.items() if k != "order_details"
                },
                candidates=[],
            )
            if row.source_city is not None:
                results[row.id].evidence["source_city"] = row.source_city
        if row.order_id is not None:
            results[row.id].candidates.append(
                Candidate(
                    order_id=row.order_id,
                    reasons=row.reasons,
                    rank_score=row.rank_score,
                    **row.evidence["order_details"][row.order_id],
                )
            )
    return list(results.values())


def routes(engine):
    router = APIRouter(prefix="/api/v1/runs/{run_id}")

    @router.post(
        "/scenarios", operation_id="analyzeRun", response_model_exclude_none=True
    )
    def analyze_run(
        run_id: UUID, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)
    ) -> Scenarios:
        with engine.begin() as db:
            # Serialize identical requests without granting UPDATE on run history.
            db.execute(
                text("SELECT pg_advisory_xact_lock(:key)"),
                dict(key=run_id.int % (2**63)),
            )
            proof = record(db, run_id)
        return page(run_id, proof, limit, offset)

    @router.get(
        "/scenarios", operation_id="listScenarios", response_model_exclude_none=True
    )
    def scenarios(
        run_id: UUID, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)
    ) -> Scenarios:
        with engine.connect() as db:
            return page(run_id, saved(db, run_id)[1], limit, offset)

    @router.get(
        "/findings", operation_id="listFindings", response_model_exclude_none=True
    )
    def findings(
        run_id: UUID, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)
    ) -> list[Finding]:
        with engine.connect() as db:
            saved(db, run_id)
            return read_findings(db, run_id, limit, offset)

    @router.get(
        "/evidence", operation_id="exportEvidence", response_model_exclude_none=True
    )
    def export(run_id: UUID, response: Response) -> Evidence:
        with engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            run, proof = saved(db, run_id, required=False)
            findings = read_findings(db, run_id, None, 0)
            keys = db.scalars(
                text("SELECT id FROM bench_job WHERE run_id=:id ORDER BY id"),
                dict(id=run_id),
            ).all()
            jobs = [lookup(db, key) for key in keys]
        response.headers["Content-Disposition"] = (
            f'attachment; filename="neurodb-{run_id}.json"'
        )
        return Evidence(
            run=run,
            findings=findings,
            jobs=jobs,
            engine_revision=proof["rules_version"] if proof else VERSION,
            assumptions=(run.conditional or {}).get(
                "assumptions", RULES if proof else []
            ),
        )

    return router
