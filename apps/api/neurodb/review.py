"""Serialize decisions by dataset. Only a committed receipt can advance the head."""

import json
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text

from .analysis import VERSION, compute, saved
from .auth import Identity, reviewer
from .reports import ReportError

Version = Annotated[int, Field(strict=True, ge=0, le=2147483647)]
Reason = Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    expected_version: Version
    reason: Reason

    @model_validator(mode="after")
    def clean(self):
        if any(isinstance(v, str) and "\0" in v for v in vars(self).values()):
            raise ValueError("Invalid character")
        return self


class Review(Decision):
    finding_id: UUID
    action: Literal["approve", "reject", "defer"]
    order_id: Reason | None = None
    evidence_ref: Reason | None = None

    @model_validator(mode="after")
    def proposal(self):
        if self.action == "approve":
            if not self.evidence_ref:
                raise ValueError("Evidence reference required")
        elif "order_id" in self.model_fields_set:
            raise ValueError("Only approval can assign an order")
        return self


class Restore(Decision):
    target_version: Version


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    actor: str
    action: Literal["approve", "reject", "defer", "restore"]
    head_version: Version
    created_at: datetime
    details: dict


def conflict(
    message="The dataset changed. Reload the latest report.", code="stale_head"
):
    raise ReportError(message, 409, code)


def head(db, dataset, *, lock=False):
    statement = "SELECT version_no FROM head WHERE dataset_id=:dataset"
    value = db.scalar(
        text(statement + (" FOR UPDATE" if lock else "")), dict(dataset=dataset)
    )
    if value is None or db.scalar(
        text("SELECT 1 FROM import_archive WHERE dataset_id=:id"), dict(id=dataset)
    ):
        raise ReportError("Dataset not found.", 404, "not_found")
    return value


def validate_finding(db, run_id, dataset, decision):
    params = dict(
        fid=decision.finding_id,
        run=run_id,
        dataset=dataset,
        version=decision.expected_version,
    )
    row = db.execute(
        text(
            """
        SELECT f.payment_id, f.kind, f.evidence, a.rules_version,
               c.observed_order_id, r.payment_id AS overridden
        FROM finding f JOIN report_run u ON u.id=f.run_id
        JOIN run_analysis a ON a.run_id=u.id
        JOIN capture c ON c.dataset_id=u.dataset_id AND c.payment_id=f.payment_id
        LEFT JOIN resolution r ON r.dataset_id=c.dataset_id AND r.payment_id=c.payment_id
            AND r.version_no=u.version_no
        WHERE f.id=:fid AND f.run_id=:run AND u.dataset_id=:dataset AND u.version_no=:version
    """
        ),
        params,
    ).one_or_none()
    if row is None:
        raise ReportError("Finding not found for this report.", 404, "not_found")
    if db.scalar(
        text(
            """
        SELECT 1 FROM review_event WHERE finding_id=:fid AND action IN ('approve','reject')
    """
        ),
        params,
    ):
        conflict("This finding already has a final decision.", "already_reviewed")

    run, proof = saved(db, run_id)
    if (
        run.request.dataset_id != dataset
        or run.request.version_no != decision.expected_version
    ):
        conflict()
    # Saved candidates document what was shown. Rebuild the live feasible set
    # with the current overrides, including competitors outside report dates.
    current = compute(db, run.request)
    item = next(
        (
            f
            for f in current["findings"]
            if (f["payment_id"], f["kind"]) == (row.payment_id, row.kind)
        ),
        None,
    )
    if (
        row.rules_version != VERSION
        or proof["rules_version"] != VERSION
        or item is None
        or item["evidence"]
        != {k: v for k, v in row.evidence.items() if k != "order_details"}
    ):
        conflict(
            "Evidence changed. Run and analyze the report again.", "stale_evidence"
        )
    if decision.action != "approve":
        return row
    if (
        row.overridden is not None
        or current["state"] != "complete"
        or proof["state"] != "complete"
    ):
        conflict("Resolve conflicting evidence before approval.", "unresolved")
    if row.kind == "exact_retry":
        if (
            "order_id" in decision.model_fields_set
            or row.payment_id not in current["duplicate_preview"]
        ):
            raise ReportError("An exact retry can only be excluded.")
    elif row.kind == "missing_link":
        order = decision.order_id
        candidate = next(
            (c for c in item["candidates"] if c["order_id"] == order), None
        )
        stored = row.evidence.get("order_details", {}).get(order)
        if (
            not order
            or row.observed_order_id is not None
            or not candidate
            or not candidate["feasible"]
            or not stored
            or not stored.get("feasible")
            or stored["city"] != candidate["city"]
            or stored["lag_seconds"] != candidate["lag_seconds"]
            or not db.scalar(
                text(
                    """
                SELECT 1 FROM candidate a JOIN store_order o ON o.dataset_id=:dataset
                    AND o.order_id=a.order_id
                WHERE a.finding_id=:fid AND a.order_id=:oid AND NOT EXISTS (
                    SELECT 1 FROM capture c LEFT JOIN resolution r
                      ON r.dataset_id=c.dataset_id AND r.payment_id=c.payment_id AND r.version_no=:version
                    WHERE c.dataset_id=:dataset AND NOT coalesce(r.excluded,false)
                      AND coalesce(r.assigned_order_id,c.observed_order_id)=a.order_id)
            """
                ),
                dict(params, oid=order),
            )
        ):
            raise ReportError(
                "Choose a free, feasible order from this finding.",
                422,
                "invalid_assignment",
            )
    else:
        raise ReportError("Only missing links and exact retries can be approved.")
    return row


def decide(db, identity, decision, *, run_id=None, dataset=None):
    if identity.role != "reviewer" or identity.actor != "local-reviewer":
        raise ReportError("Reviewer required.", 403, "forbidden")
    if run_id is not None:
        run = db.execute(
            text("SELECT dataset_id,version_no FROM report_run WHERE id=:run"),
            dict(run=run_id),
        ).one_or_none()
        if not run:
            raise ReportError("Report not found.", 404, "not_found")
        dataset = run.dataset_id
    old = head(db, dataset, lock=True)
    args = dict(dataset=dataset, request=decision.request_id)
    body = decision.model_dump(mode="json", exclude_unset=True)
    if run_id is not None:
        body["run_id"] = str(run_id)
    prior = db.execute(
        text(
            """
        SELECT actor, body, result FROM review_event WHERE dataset_id=:dataset AND request_id=:request
    """
        ),
        args,
    ).one_or_none()
    if prior:
        if prior.actor != identity.actor or prior.body != body:
            conflict("This request ID was used for another decision.", "request_reused")
        return Event.model_validate(prior.result)
    if old != decision.expected_version or (
        run_id is not None and run.version_no != old
    ):
        conflict()

    action = "restore" if isinstance(decision, Restore) else decision.action
    details = dict(body, dataset_id=str(dataset))
    args.update(
        old=old,
        actor=identity.actor,
        reason=decision.reason,
        action=action,
        source=old,
        fid=None,
        new=None,
    )
    if action == "restore":
        if decision.target_version >= old or not db.scalar(
            text(
                """
            SELECT 1 FROM data_version WHERE dataset_id=:dataset AND version_no=:target
        """
            ),
            dict(args, target=decision.target_version),
        ):
            raise ReportError("Choose an older version of this dataset.")
        args["source"] = decision.target_version
    else:
        finding = validate_finding(db, run_id, dataset, decision)
        args["fid"] = decision.finding_id
        details.update(
            payment_id=finding.payment_id,
            kind=finding.kind,
            previous_order_id=finding.observed_order_id,
            amount_paise=finding.evidence["amount_paise"],
        )
        if finding.kind == "exact_retry":
            details["retained_id"] = finding.evidence["retained_id"]
    if action in ("approve", "restore"):
        args["new"] = old + 1
        db.execute(
            text(
                """
            INSERT INTO data_version(dataset_id,version_no,parent_no,actor,reason,created_at)
            VALUES (:dataset,:new,:old,:actor,:reason,clock_timestamp())
        """
            ),
            args,
        )
        db.execute(
            text(
                """
            INSERT INTO resolution(dataset_id,version_no,payment_id,assigned_order_id,excluded)
            SELECT dataset_id,:new,payment_id,assigned_order_id,excluded FROM resolution
            WHERE dataset_id=:dataset AND version_no=:source
        """
            ),
            args,
        )
        if action == "approve":
            db.execute(
                text(
                    """
                INSERT INTO resolution(dataset_id,version_no,payment_id,assigned_order_id,excluded)
                VALUES (:dataset,:new,:pid,:oid,:excluded)
            """
                ),
                dict(
                    args,
                    pid=finding.payment_id,
                    oid=decision.order_id,
                    excluded=finding.kind == "exact_retry",
                ),
            )
    event = Event(
        id=uuid4(),
        actor=identity.actor,
        action=action,
        head_version=args["new"] or old,
        created_at=db.scalar(text("SELECT clock_timestamp()")),
        details=details,
    )
    db.execute(
        text(
            """
        INSERT INTO review_event(id,dataset_id,request_id,actor,action,finding_id,old_version,
                                 new_version,body,result,created_at)
        VALUES (:id,:dataset,:request,:actor,:action,:fid,:old,:new,
                CAST(:body AS jsonb),CAST(:result AS jsonb),:created)
    """
        ),
        dict(
            args,
            id=event.id,
            body=json.dumps(body),
            result=event.model_dump_json(),
            created=event.created_at,
        ),
    )
    if args["new"] is not None:
        db.execute(
            text("UPDATE head SET version_no=:new WHERE dataset_id=:dataset"), args
        )
    return event


def review_routes(reader, writer):
    router = APIRouter(prefix="/api/v1")

    @router.post("/runs/{run_id}/review", operation_id="review")
    def review(
        run_id: UUID, decision: Review, identity: Identity = Depends(reviewer)
    ) -> Event:
        with writer.begin() as db:
            return decide(db, identity, decision, run_id=run_id)

    @router.post("/datasets/{dataset_id}/restore", operation_id="restore")
    def restore(
        dataset_id: UUID, decision: Restore, identity: Identity = Depends(reviewer)
    ) -> Event:
        with writer.begin() as db:
            return decide(db, identity, decision, dataset=dataset_id)

    @router.get("/datasets/{dataset_id}/history", operation_id="listEvents")
    def history(
        dataset_id: UUID,
        response: Response,
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ) -> list[Event]:
        with reader.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as db:
            response.headers["X-Head-Version"] = str(head(db, dataset_id))
            rows = db.scalars(
                text(
                    """
                SELECT result FROM review_event WHERE dataset_id=:dataset
                ORDER BY created_at DESC,id DESC LIMIT :limit OFFSET :offset
            """
                ),
                dict(dataset=dataset_id, limit=limit, offset=offset),
            )
            return [Event.model_validate(row) for row in rows]

    return router
