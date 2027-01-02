"""Read-only challenges. The pre-choice response deliberately has a narrow schema."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text

from .analysis import DEADLINE, compute, saved
from .decision import after_receipt, endpoints, questions, recommend
from .practice import demo_evidence, practice
from .matching import assign
from .proof import Incomplete, restrict, timer, totals
from .reports import ReportError, SafeInt

State = Literal["complete", "unresolved", "too_large"]
Seed = Annotated[int | None, Query(ge=0, le=2**31 - 1)]


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["demo", "hypothetical"]
    payment_id: str = Field(min_length=1)
    order_id: str | None = None

    @model_validator(mode="after")
    def validate_mode(self):
        if self.mode == "demo" and "order_id" in self.model_fields_set:
            raise ValueError("Demo receipts come from the server.")
        return self


class Receipt(BaseModel):
    payment_id: str
    amount_paise: SafeInt


class Round(BaseModel):
    state: State
    city: str
    seed: int | None
    observed_paise: SafeInt
    choices: list[Receipt]
    reason: str | None = None


class Bounds(BaseModel):
    min_paise: SafeInt
    max_paise: SafeInt
    # Absent when a case has too many mappings to list.
    scenario_count: str | None = None


class Comparison(Bounds):
    payment_id: str
    order_id: str
    remaining_paise: SafeInt
    reduction_paise: SafeInt
    guaranteed_paise: SafeInt


class Witness(BaseModel):
    links: dict[str, str]
    cities: dict[str, str]
    total_paise: SafeInt


class Challenge(BaseModel):
    state: State
    hypothetical: bool
    reason: str | None = None
    before: Bounds | None = None
    witnesses: list[Witness] | None = None
    visitor: Comparison | None = None
    suggested: Comparison | None = None
    # Why this receipt. Only the first two bases promise a narrower range.
    basis: Literal["one_check", "two_checks", "average"] | None = None
    two_check_paise: SafeInt | None = None
    reduction_paise: SafeInt | None = None
    conditional: dict | None = None
    options: dict[str, dict[str, str]] | None = None


def load_round(db, run_id, seed):
    run, case = saved(db, run_id, required=False)
    if run.request.template != "Q1":
        raise ReportError("Choose a city total to play.", 409, "unsupported_report")
    if seed is not None:
        city, case = practice(seed)
        observed = totals(case, case.get("fixed", {}))[city]
        return city, case, observed, None
    if case is None:
        case = compute(db, run.request)
    generator = db.scalar(
        text("SELECT generator_version FROM dataset WHERE id=:id"),
        {"id": run.request.dataset_id},
    )
    return run.request.city, case, run.observed_rows[0]["total_paise"], generator


def agreeing(group, answers, tick):
    """One local matching that keeps as many of the given answers as possible."""
    if "options" in group:
        return assign(
            group["options"],
            lambda pid, oid: int(answers.get(pid, oid) != oid),
            tick,
        )
    return max(
        group["matches"],
        key=lambda m: sum(answers.get(k) == v for k, v in m.items()),
    )


def compare(case, city, selection, answers, seconds=DEADLINE):
    tick = timer(seconds)
    hypothetical = selection.mode == "hypothetical"
    if case["state"] != "complete":
        return Challenge(
            state=case["state"], hypothetical=hypothetical, reason=case["conflicts"][0]
        )
    options = questions(case)
    pid = selection.payment_id
    if pid not in options:
        raise ReportError("Choose an available payment.")
    if hypothetical and not selection.order_id:
        return Challenge(
            state="unresolved", hypothetical=True, reason="unreadable_receipt"
        )

    initial = case["conditional"]
    width = initial["max_paise"] - initial["min_paise"]
    try:
        impact, advice = recommend(case, city, tick)
        # Condition a possible world once. Never apply the visitor's information
        # to the competing policy's initial interval.
        if hypothetical:
            groups = restrict(case["groups"], {pid: selection.order_id}, tick)
            # Keep the demo answer for other groups where compatible.
            answers = {
                p: o for g in groups for p, o in agreeing(g, answers, tick).items()
            }
        else:
            if any(k not in answers for k in options):
                return Challenge(
                    state="unresolved", hypothetical=False, reason="unreadable_receipt"
                )
            restrict(case["groups"], {p: answers[p] for p in options}, tick)

        def check(payment):
            oid = answers[payment]
            result = after_receipt(case, city, payment, oid, tick)
            remaining = result["max_paise"] - result["min_paise"]
            return (
                Comparison(
                    **result,
                    payment_id=payment,
                    order_id=oid,
                    remaining_paise=remaining,
                    reduction_paise=width - remaining,
                    guaranteed_paise=impact[payment],
                ),
                result,
            )

        visitor, conditional = check(pid)
        suggested = check(advice["payment_id"])[0] if advice else None
    except Incomplete as exc:
        late = str(exc) == "deadline"
        return Challenge(
            state="unresolved",
            hypothetical=hypothetical,
            reason="deadline" if late else "contradictory_receipt",
        )
    return Challenge(
        state="complete",
        hypothetical=hypothetical,
        before=Bounds(**initial),
        witnesses=endpoints(case, city),
        visitor=visitor,
        suggested=suggested,
        basis=advice and advice["basis"],
        two_check_paise=advice and advice.get("two_check_paise"),
        reduction_paise=visitor.reduction_paise,
        options={
            p: {o: case["cities"][o] for o in orders} for p, orders in options.items()
        },
        conditional=dict(conditional, impact_paise=impact, next_check=advice and advice["payment_id"]),
    )


def challenge_routes(engine):
    router = APIRouter(prefix="/api/v1/runs/{run_id}")

    @router.get("/challenge", operation_id="startChallenge")
    def start(run_id: UUID, seed: Seed = None) -> Round:
        with engine.connect() as db:
            city, case, observed, _ = load_round(db, run_id, seed)
        choices = [
            Receipt(payment_id=p, amount_paise=case["amounts"][p])
            for p in questions(case)
        ]
        return Round(
            state=case["state"],
            city=city,
            seed=seed,
            observed_paise=observed,
            choices=choices,
            reason=case["conflicts"][0] if case["conflicts"] else None,
        )

    @router.post(
        "/challenge", operation_id="checkReceipt", response_model_exclude_unset=True
    )
    def reveal(run_id: UUID, selection: Check, seed: Seed = None) -> Challenge:
        with engine.connect() as db:
            city, case, _, generator = load_round(db, run_id, seed)
        if case["state"] == "complete" and selection.payment_id not in questions(case):
            raise ReportError("Choose an available payment.")
        if generator=="csv-v1" and selection.mode=="demo" and case["state"]=="complete":
            selection=Check(mode="hypothetical",payment_id=selection.payment_id,order_id=questions(case)[selection.payment_id][0])
        return compare(case, city, selection, demo_evidence(case, generator, seed))

    return router
