from uuid import UUID, uuid4

from fastapi import FastAPI, Query
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel, NonNegativeInt
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from neurodb.imports import import_routes
from neurodb.explanations import explanation_routes
from neurodb.relationships import relationship_routes
from neurodb.benchmarks import benchmark_routes
from neurodb.db import database
from neurodb.review import review_routes
from neurodb.analysis import routes, saved
from neurodb.challenge import challenge_routes
from neurodb.reports import Catalog, NewRun, ReportError, Run, catalog, execute


class Error(BaseModel):
    code: str
    message: str
    request_id: UUID


app = FastAPI(title="NeuroDB", responses={"default": {"model": Error}})
engine = database("app")
review_engine = database("review")


class Dataset(BaseModel):
    id: UUID
    name: str
    version_no: NonNegativeInt


class Health(BaseModel):
    ready: bool
    migration: str


@app.exception_handler(SQLAlchemyError)
def unavailable(request, exc):
    return JSONResponse(status_code=503, content={
        "code": "storage_unavailable", "message": "Database is not ready.",
        "request_id": str(uuid4()),
    })


@app.get("/api/v1/health", operation_id="health")
def health() -> Health:
    with engine.connect() as db:
        revision = db.scalar(text("SELECT version_num FROM alembic_version"))
        if revision != "0007":
            raise SQLAlchemyError("Unexpected schema")
        return Health(ready=True, migration=revision)


@app.get("/api/v1/datasets", operation_id="listDatasets")
def datasets(limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0)) -> list[Dataset]:
    with engine.connect() as db:
        rows = db.execute(text("""
            SELECT d.id, d.name, h.version_no
            FROM dataset d JOIN head h ON h.dataset_id = d.id
            WHERE NOT EXISTS(SELECT FROM import_archive a WHERE a.dataset_id=d.id)
            ORDER BY d.created_at, d.id LIMIT :limit OFFSET :offset
        """), dict(limit=limit, offset=offset))
        return [Dataset(**row) for row in rows.mappings()]


@app.exception_handler(ReportError)
def invalid(request, exc):
    return JSONResponse(status_code=exc.status, content={
        "code": exc.code, "message": exc.message, "request_id": str(uuid4())
    })


@app.exception_handler(RequestValidationError)
def validation(request, exc):
    if request.url.path.endswith(("/imports","/archive","/relationships")):
        return invalid(request,ReportError("Check the upload, confirmation or search parameters."))
    if "/benchmarks" in request.url.path:
        return invalid(request, ReportError("Check the benchmark ID and fixed index.",422,"invalid_job"))
    if request.url.path.endswith(("/review","/restore","/history")):
        return invalid(request,ReportError("Check the version, reason, evidence and decision fields.",422,"invalid_review"))
    if request.url.path.endswith("/challenge"):
        return invalid(request, ReportError("Check the payment, receipt mode and case seed."))
    return invalid(request, ReportError("Check filters, version and UTC interval (1–31 days or part of a day)."))


@app.get("/api/v1/runs", operation_id="reportCatalog")
def options(dataset_id: UUID) -> Catalog:
    with engine.connect() as db:
        return catalog(db, dataset_id)


@app.post("/api/v1/runs", status_code=201, operation_id="createRun", response_model_exclude_none=True)
def create_run(request: NewRun) -> Run:
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as db:
        with db.begin():
            db.execute(text("SET LOCAL TIME ZONE 'UTC'"))
            return execute(db, request)


@app.get("/api/v1/runs/{run_id}", operation_id="getRun", response_model_exclude_none=True)
def get_run(run_id: UUID) -> Run:
    with engine.connect() as db:
        return saved(db, run_id, required=False)[0]


@app.get("/api/v1/samples/{name}", operation_id="csvSample")
def csv_sample(name: str) -> dict[str, str]:
    from .csv_samples import sample, NAMES
    if name not in NAMES:
        raise ReportError("Unknown synthetic sample.", 404, "not_found")
    return sample(name)


app.include_router(benchmark_routes(engine))
app.include_router(review_routes(engine, review_engine))
app.include_router(routes(engine))
app.include_router(challenge_routes(engine))
app.include_router(relationship_routes(engine))
app.include_router(import_routes(review_engine))
app.include_router(explanation_routes(engine))
app.mount("/", StaticFiles(directory="/web", html=True), name="dashboard")
