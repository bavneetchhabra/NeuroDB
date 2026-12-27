"""Exercise HTTP against the two original snapshots in disposable testdb."""
import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError


def check_reports(test, client, owner, reader, key, other):
    path = "/api/v1/runs"
    spec = json.loads(Path("/contracts/openapi.json").read_text())
    actual = client.get("/openapi.json").json()

    def params(op):
        return {
            (p["name"], p["in"], p.get("required", False))
            for p in op.get("parameters", [])
        }

    operations = {
        (route, method)
        for route, methods in spec["paths"].items()
        for method in methods
    }
    live_routes = {
        (route.removeprefix("/api/v1"), method)
        for route, methods in actual["paths"].items()
        for method in methods
    }
    test.assertEqual(operations, live_routes)
    for route, method in operations:
        expected = spec["paths"][route][method]
        live = actual["paths"]["/api/v1" + route][method]
        for field in ("operationId", "requestBody", "security"):
            test.assertEqual(
                expected.get(field), live.get(field), (route, method, field)
            )
        test.assertEqual(params(expected), params(live))
        for status, response in expected["responses"].items():
            schema = response["content"]["application/json"]["schema"]
            observed = live["responses"][status]["content"]["application/json"][
                "schema"
            ]
            test.assertEqual({k: observed.get(k) for k in schema}, schema)
    for name, expected in spec["components"]["schemas"].items():
        observed = actual["components"]["schemas"][name]
        test.assertEqual(
            set(expected.get("required", [])), set(observed.get("required", [])), name
        )
    print("Verified", len(operations), "OpenAPI operations and required fields")
    for name in ("NewRun", "Run", "Catalog", "Evidence"):
        expected = spec["components"]["schemas"][name]
        live = actual["components"]["schemas"][name]
        test.assertEqual(set(expected["required"]), set(live["required"]))
        for field in expected["required"]:
            test.assertEqual(expected["properties"][field].get("type"), live["properties"][field].get("type"))
    options = client.get(path, params={"dataset_id": str(key)}).json()
    test.assertEqual(options["cities"], ["Pune", "Bengaluru"])
    test.assertEqual(options["merchants"], ["M1"])
    test.assertEqual(set(options["sql"]), {"Q1", "Q2", "Q3"})
    test.assertEqual(client.get("/api/v1/datasets?limit=1&offset=1").json()[0]["id"], str(other))

    base = dict(dataset_id=str(key), version_no=0, template="Q2",
                start_utc="2026-11-12T00:00:00Z", end_utc="2026-11-13T00:00:00Z")

    def run(status=201, **changes):
        response = client.post(path, json={**base, **changes})
        test.assertEqual(response.status_code, status, response.text)
        body = response.json()
        if status == 201:
            test.assertEqual(body["state"], "observed_only")
            test.assertEqual(client.get(path + "/" + body["id"]).json(), body)
        else:
            test.assertEqual(set(body), {"code", "message", "request_id"})
        return body

    first = run(template="Q1", city="Pune")
    test.assertEqual(first["observed_rows"], [{"total_paise": 1000000}])
    by_city = run()
    test.assertEqual(by_city["observed_rows"], [
        dict(city="Bengaluru", total_paise=80000, captures=2),
        dict(city="Pune", total_paise=1000000, captures=1)])
    ledger = run(template="Q3", merchant="M1")
    test.assertEqual([r["payment_id"] for r in ledger["observed_rows"]], ["P1", "P4", "P5"])
    test.assertEqual(ledger["observed_rows"][0]["captured_at"], "2026-11-12T08:02:00Z")
    for body in (first, by_city, ledger):
        test.assertEqual((body["omitted_count"], body["omitted_paise"]), (2, 160000))

    # T03: reused IDs, a non-head version and an unrelated merchant.
    with owner.begin() as db:
        db.execute(text("""
            INSERT INTO data_version VALUES (:key, 1, 0, 'test', 'version pin')
        """), dict(key=other))
        db.execute(text("INSERT INTO resolution VALUES (:key, 1, 'P3', 'O4', false)"), dict(key=other))
        db.execute(text("""
            INSERT INTO capture VALUES
                (:key,'extra','M2','ref','2026-11-12 00:00Z',123,'unknown'),
                (:key,'late','M2','late','2026-11-13 00:00Z',321,'unknown')
        """), dict(key=other))
    request = dict(template="Q1", city="Pune", dataset_id=str(other))
    changed = run(**request, version_no=1)
    test.assertEqual(changed["observed_rows"][0]["total_paise"], 1060000)
    test.assertEqual(changed["original_total_paise"],1000000)
    test.assertEqual(changed["omitted_paise"], 100123)
    test.assertEqual(run(**request)["observed_rows"], first["observed_rows"])
    test.assertEqual(run()["observed_rows"], by_city["observed_rows"])
    test.assertEqual(run(dataset_id=str(other), template="Q3", merchant="M1")["omitted_paise"], 160000)
    # T04: both midnight boundaries and a non-midnight filter.
    test.assertEqual(run(dataset_id=str(other), template="Q3", merchant="M2")["omitted_paise"], 123)
    test.assertEqual(run(end_utc="2026-11-12T08:02:00Z")["observed_rows"], [])
    test.assertEqual(run(start_utc="2026-11-12T08:02:00Z")["observed_rows"], by_city["observed_rows"])
    test.assertEqual(run(end_utc="2026-12-13T00:00:00Z")["observed_rows"], by_city["observed_rows"])

    # T05: invalid inputs create no history. Persisted runs cannot be edited.
    with reader.connect() as db:
        before = db.scalar(text("SELECT count(*) FROM report_run"))
        test.assertEqual(db.scalar(text("SELECT engine_version FROM report_run LIMIT 1")), "s02.1")
    for invalid in [dict(template="Q4"), dict(sql="SELECT 1"), dict(city=None), dict(city="Pune"),
                    dict(template="Q3"), dict(template="Q1"), dict(template="Q1", city="missing"),
                    dict(template="Q1", city="Pune' OR true --"), dict(template="Q3", merchant="missing"),
                    dict(template="Q1", city="Pune", merchant="M1"), dict(version_no=True),
                    dict(start_utc=0), dict(start_utc="2026-11-12T00:00:00"),
                    dict(start_utc="2026-11-12T00:00:00+05:30"), dict(end_utc=base["start_utc"]),
                    dict(end_utc="2026-11-11T00:00:00Z"), dict(end_utc="2026-12-13T00:00:01Z")]:
        run(422, **invalid)
    run(404, dataset_id=str(uuid4()))
    run(404, version_no=1)
    test.assertEqual(client.get(path + "/" + str(uuid4())).status_code, 404)
    with reader.connect() as db:
        test.assertEqual(db.scalar(text("SELECT count(*) FROM report_run")), before)
    for sql in ("DELETE FROM report_run WHERE false", "UPDATE report_run SET template='Q2' WHERE false"):
        with test.assertRaises(ProgrammingError) as denied:
            with reader.begin() as db:
                db.execute(text(sql))
        test.assertEqual(denied.exception.orig.sqlstate, "42501")
    with owner.begin() as db:
        db.execute(text("""
            INSERT INTO capture VALUES
                (:other,'huge','M2','unsafe','2026-11-12 12:00Z',9007199254740992,'unknown')
        """), dict(other=other))
    test.assertEqual(run(422, dataset_id=str(other))["code"], "unsupported")
    test.assertEqual(client.get(path + "/" + changed["id"]).json(), changed)
    print("T03–T05, API contract, version pinning, append-only history and Q1–Q3 passed")
