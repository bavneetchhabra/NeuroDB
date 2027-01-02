"""Bounded, version-pinned neighborhoods and read-only conditional previews."""

from uuid import UUID
from datetime import UTC, datetime, timedelta
from fastapi import APIRouter, Query
from sqlalchemy import text
from .analysis import saved, snapshot, DEADLINE
from .proof import analyze
from .proof import restrict, summarize, timer, Incomplete
from .reports import ReportError


def relationship_routes(engine):
    router = APIRouter()

    @router.get("/api/v1/runs/{run_id}/relationships", operation_id="relationships")
    def neighborhood(
        run_id: UUID,
        search: str = Query("", max_length=100),
        offset: int = Query(0, ge=0, le=2147483647),
        order: str | None = Query(None, max_length=100),
    ) -> dict:
        if "\0" in search or (order and "\0" in order):
            raise ReportError("Invalid identifier.")
        with engine.connect() as db:
            run, proof = saved(db, run_id)
            req = run.request
            args = dict(req.model_dump(), run=run_id, search=search, skip=offset)
            rows = (
                db.execute(
                    text("""
                WITH scope AS (
                    SELECT c.payment_id,c.amount_paise,c.captured_at,c.merchant,c.provider_ref,
                      c.observed_order_id, r.assigned_order_id, o.city,
                      coalesce(r.assigned_order_id,c.observed_order_id) AS target
                    FROM capture c
                    LEFT JOIN resolution r ON r.dataset_id=c.dataset_id AND r.payment_id=c.payment_id
                      AND r.version_no=:version_no
                    LEFT JOIN store_order o ON o.dataset_id=c.dataset_id
                      AND o.order_id=coalesce(r.assigned_order_id,c.observed_order_id)
                    WHERE c.dataset_id=:dataset_id AND NOT coalesce(r.excluded,false)
                      AND ((c.captured_at>=:start_utc AND c.captured_at<:end_utc
                        AND (CAST(:merchant AS text) IS NULL OR c.merchant=:merchant))
                        OR EXISTS (SELECT FROM finding f WHERE f.run_id=:run AND f.payment_id=c.payment_id))
                )
                SELECT * FROM scope s WHERE :search='' OR payment_id=:search OR target=:search
                  OR EXISTS (SELECT FROM finding f JOIN candidate k ON f.id=k.finding_id
                    WHERE f.run_id=:run AND f.payment_id=s.payment_id AND k.order_id=:search)
                ORDER BY (payment_id=:search) DESC,payment_id LIMIT 7 OFFSET :skip
            """),
                    args,
                )
                .mappings()
                .all()
            )
        result = dict(rows=[dict(r) for r in rows[:6]], more=len(rows) > 6)
        if order is not None:
            if proof["state"] != "complete" or not req.city or not rows:
                raise ReportError("Preview requires a complete city report.")
            check = timer(DEADLINE)
            try:
                groups = restrict(proof["groups"], {search: order}, check)
                summary = summarize(dict(proof, groups=groups), req.city, False, check)
            except Incomplete as exc:
                if str(exc) == "deadline":
                    raise ReportError("Preview time expired.", 503, "deadline")
                raise ReportError("This link is absent from every feasible mapping.")
            result["preview"] = {
                k: summary[k]
                for k in ("min_paise", "max_paise", "scenario_count")
                if k in summary
            }
        return result

    @router.get("/api/v1/runs/{run_id}/example", operation_id="findExample")
    def example(run_id: UUID) -> dict:
        with engine.connect() as db:
            run, _ = saved(db, run_id, required=False)
            req = run.request
            if req.template != "Q1":
                raise ReportError("Choose a city report first.")
            counts = db.execute(
                text("""SELECT
                (SELECT count(*) FROM store_order WHERE dataset_id=:d),
                (SELECT count(*) FROM capture WHERE dataset_id=:d)"""),
                dict(d=req.dataset_id),
            ).one()
            if max(counts) > 50000:
                raise ReportError(
                    "Use report filters above 50,000 rows per table.",
                    422,
                    "example_limit",
                )
            orders, payments = snapshot(db, req)
        if payments:
            times = [p.time for p in payments.values()]
            case = analyze(
                orders,
                payments,
                min(times),
                max(times) + timedelta(seconds=1),
                seconds=DEADLINE,
            )
            flags = sorted(
                case["findings"], key=lambda f: (-len(f["candidates"]), f["payment_id"])
            )
            if flags:
                payment = payments[flags[0]["payment_id"]]
                day = payment.time.astimezone(UTC).date()
                start = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
                end = start + timedelta(days=1)
                scoped = analyze(
                    orders, payments, start, end, city=req.city, seconds=DEADLINE
                )
                if any(f["payment_id"] == payment.id for f in scoped["findings"]):
                    return dict(
                        first=str(day),
                        until=str(end.date()),
                        payment=payment.id,
                        issue=flags[0]["kind"],
                    )
        raise ReportError(
            "No verified example found within the search limit.", 404, "no_example"
        )

    return router
