"""Observed reports. SQL comes exclusively from the mounted query catalog."""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import text

from .ranking import load_ranker

MAX_SAFE = 2**53 - 1
SafeInt = Annotated[int, Field(strict=True, ge=0, le=MAX_SAFE)]
Template = Literal["Q1", "Q2", "Q3"]


class ReportError(Exception):
    def __init__(self, message, status=422, code="invalid_report"):
        self.message, self.status, self.code = message, status, code


class NewRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: UUID
    version_no: int = Field(strict=True, ge=0, le=2147483647)
    template: Template
    start_utc: datetime
    end_utc: datetime
    city: str | None = Field(default=None, min_length=1)
    merchant: str | None = Field(default=None, min_length=1)

    @field_validator("start_utc", "end_utc", mode="before")
    @classmethod
    def utc(cls, value):
        if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)", value
        ):
            raise ValueError("Use a UTC date and time.")
        return value

    @model_validator(mode="after")
    def check_request(self):
        filters = self.model_fields_set & {"city", "merchant"}
        expected = {"Q1": {"city"}, "Q2": set(), "Q3": {"merchant"}}
        if filters != expected[self.template] or any(
            not getattr(self, key) or "\0" in getattr(self, key) for key in filters
        ):
            raise ValueError("Incorrect report filters.")
        if not timedelta() < self.end_utc - self.start_utc <= timedelta(days=31):
            raise ValueError("Choose an increasing interval of at most 31 days.")
        return self


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    request: NewRun
    state: Literal["observed_only","complete","unresolved","too_large"]
    conditional: dict | None = None
    observed_rows: list[dict[str, int | str]]
    original_total_paise: SafeInt | None = None
    omitted_count: SafeInt
    omitted_paise: SafeInt
    model_versions: dict[str, str]
    compatibility: dict | None = None
    warnings: list[str]


class Catalog(BaseModel):
    cities: list[str]
    merchants: list[str]
    sql: dict[Template, str]
    imported: bool = False
    first_day: str | None = None
    until_day: str | None = None


def load_queries():
    source = Path("/contracts/queries.sql").read_text()
    base, one, two, three = re.split(r"^-- Q[123]\..*\n", source, flags=re.M)
    return {key: base[base.index("WITH base"):].strip() + "\n" + select.strip()
            for key, select in zip(("Q1", "Q2", "Q3"), (one, two, three))}


SQL = load_queries()
# Unjoined rows have no reliable city. Restrict only by time, version and
# (for the merchant ledger) merchant. Explicit exclusions are never omissions.
OMISSIONS = """
SELECT count(*), coalesce(sum(c.amount_paise), 0)
FROM capture c
LEFT JOIN resolution r ON r.dataset_id=c.dataset_id AND r.payment_id=c.payment_id
    AND r.version_no=:version_no
LEFT JOIN store_order o ON o.dataset_id=c.dataset_id
    AND o.order_id=coalesce(r.assigned_order_id,c.observed_order_id)
WHERE c.dataset_id=:dataset_id AND NOT coalesce(r.excluded,false)
    AND c.captured_at >= :start_utc AND c.captured_at < :end_utc
    AND o.order_id IS NULL
"""


def catalog(db, dataset_id):
    params = {"dataset_id": dataset_id}
    source = db.scalar(text("SELECT generator_version FROM dataset WHERE id=:dataset_id AND NOT EXISTS (SELECT FROM import_archive a WHERE a.dataset_id=:dataset_id)"), params)
    if not source:
        raise ReportError("Dataset not found.", 404, "not_found")
    cities = db.scalars(text("""
        SELECT city FROM store_order WHERE dataset_id=:dataset_id
        GROUP BY city ORDER BY min(ordered_at), city
    """), params).all()
    merchants = db.scalars(text("""
        SELECT DISTINCT merchant FROM capture WHERE dataset_id=:dataset_id ORDER BY merchant
    """), params).all()
    if source=="csv-v1":
        first,last=db.execute(text("SELECT min(captured_at AT TIME ZONE 'UTC')::date,max(captured_at AT TIME ZONE 'UTC')::date FROM capture WHERE dataset_id=:dataset_id"),params).one()
        return Catalog(cities=cities,merchants=merchants,sql=SQL,imported=True,first_day=str(first),until_day=str(min(first+timedelta(days=31),last+timedelta(days=1))))
    return Catalog(cities=cities, merchants=merchants, sql=SQL)


def integer(value):
    if not 0 <= value <= MAX_SAFE:
        raise ReportError("Result exceeds the supported integer range.", code="unsupported")
    return int(value)


def execute(db, request):
    params = request.model_dump(exclude_none=True)
    if not db.scalar(text("""
        SELECT 1 FROM data_version WHERE dataset_id=:dataset_id AND version_no=:version_no
    """), params):
        raise ReportError("Dataset or version not found.", 404, "not_found")

    options = catalog(db, request.dataset_id)
    if request.city and request.city not in options.cities:
        raise ReportError("Unknown city for this dataset.")
    if request.merchant and request.merchant not in options.merchants:
        raise ReportError("Unknown merchant for this dataset.")

    rows = []
    for row in db.execute(text(SQL[request.template]), params).mappings():
        rows.append({k: integer(v) if k in ("captures", "amount_paise", "total_paise")
                     else v.isoformat().replace("+00:00", "Z") if isinstance(v, datetime)
                     else v for k, v in row.items()})

    scope = " AND c.merchant=:merchant" if request.template == "Q3" else ""
    count, amount = db.execute(text(OMISSIONS + scope), params).one()
    warnings = []
    if count and request.template == "Q1":
        warnings.append("Omissions cover all cities. An unlinked capture has no confirmed city.")
    compatibility = None
    if options.imported:
        from .compatibility import for_run
        compatibility, versions = for_run(db, request)
    else:
        ranker = load_ranker()
        versions = {"pair_ranker": ranker[0]} if ranker else {}
    original = None
    if request.version_no and request.template=="Q1":
        original = integer(db.scalar(text(SQL["Q1"]), {**params,"version_no":0}))
    run = Run(original_total_paise=original,id=uuid4(), request=request, observed_rows=rows, state="observed_only",
              omitted_count=integer(count), omitted_paise=integer(amount),
              model_versions=versions, compatibility=compatibility, warnings=warnings)
    db.execute(text("""
        INSERT INTO report_run
            (id,dataset_id,version_no,template,params,engine_version,model_versions,result)
        VALUES (:id,:dataset_id,:version_no,:template,CAST(:params AS jsonb),
                's02.1',CAST(:versions AS jsonb),CAST(:result AS jsonb))
    """), dict(id=run.id, versions=json.dumps(versions), dataset_id=request.dataset_id, version_no=request.version_no,
               template=request.template, params=request.model_dump_json(exclude_none=True),
               result=run.model_dump_json(exclude_none=True)))
    return run
