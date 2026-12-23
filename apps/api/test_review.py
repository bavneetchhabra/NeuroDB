"""Real requests and independent transactions on the disposable PostgreSQL server."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from neurodb.db import database
from neurodb.seed import seed


def check_review(test, client, owner, writer, key):
    api = "/api/v1"
    path = api + "/datasets/" + str(key)
    authorized = {"Authorization": "Bearer " + os.environ["REVIEWER_TOKEN"]}
    operator = {"Authorization": "Bearer " + os.environ["OPERATOR_TOKEN"]}
    reviewer = database("review")
    test.addCleanup(reviewer.dispose)

    def get_version(version=0, dataset=key, grouped=False):
        params = dict(
            dataset_id=str(dataset),
            version_no=version,
            template="Q2" if grouped else "Q1",
            start_utc="2026-11-12T00:00:00Z",
            end_utc="2026-11-13T00:00:00Z",
        )
        if not grouped:
            params["city"] = "Pune"
        result = client.post(api + "/runs", json=params)
        test.assertEqual(result.status_code, 201, result.text)
        url = api + "/runs/" + result.json()["id"]
        test.assertEqual(client.post(url + "/scenarios").status_code, 200)
        findings = {
            f["payment_id"]: f["id"] for f in client.get(url + "/findings").json()
        }
        return url, findings, client.get(url).json()

    def body(fid, v=0, action="approve", **kwargs):
        payload = dict(
            finding_id=fid,
            expected_version=v,
            action=action,
            request_id=str(uuid4()),
            reason="Reviewed teaching fixture",
        )
        if action == "approve":
            payload["evidence_ref"] = "demo-slip"
        return {**payload, **kwargs}

    def submit(url, payload, status=200, headers=authorized):
        response = client.post(url, json=payload, headers=headers)
        test.assertEqual(response.status_code, status, response.text)
        result = response.json()
        test.assertNotIn(os.environ["REVIEWER_TOKEN"], response.text)
        if status == 200:
            test.assertEqual(result["actor"], "local-reviewer")
        else:
            test.assertEqual(set(result), {"request_id", "code", "message"})
        return result

    def data(table):
        with owner.connect() as db:
            return db.execute(
                text(f"SELECT * FROM {table} WHERE dataset_id=:id ORDER BY 1,2,3"),
                dict(id=key),
            ).all()

    def state():
        return [data(t) for t in ("resolution", "data_version", "review_event")] + [
            client.get(path + "/history").headers["x-head-version"]
        ]

    spec = json.loads(Path("/contracts/openapi.json").read_text())
    live = client.get("/openapi.json").json()
    for route in (
        "/runs/{run_id}/review",
        "/datasets/{dataset_id}/history",
        "/datasets/{dataset_id}/restore",
    ):
        for method, op in spec["paths"][route].items():
            actual = live["paths"][api + route][method]
            for k in ("operationId", "security", "requestBody"):
                test.assertEqual(actual.get(k), op.get(k))
            test.assertEqual(
                actual["responses"]["200"]["content"], op["responses"]["200"]["content"]
            )
    for name in ("Review", "Restore", "Event"):
        expected = spec["components"]["schemas"][name]
        actual = live["components"]["schemas"][name]
        test.assertEqual(set(actual["required"]), set(expected["required"]))
        test.assertEqual(set(actual["properties"]), set(expected["properties"]))

    for table in (
        "capture",
        "store_order",
        "resolution",
        "data_version",
        "review_event",
        "report_run",
        "finding",
        "candidate",
    ):
        for command in ("DELETE", "UPDATE", "TRUNCATE"):
            with reviewer.connect() as db:
                test.assertFalse(
                    db.scalar(
                        text("SELECT has_table_privilege(:name,:command)"),
                        dict(name=table, command=command),
                    )
                )
    with test.assertRaises(ProgrammingError), reviewer.begin() as db:
        db.execute(text("INSERT INTO capture DEFAULT VALUES"))
    raw = [data(t) for t in ("capture", "store_order")]
    url, findings, original = get_version()
    review = url + "/review"
    before = state()
    other = seed(writer, fresh=True)
    other_url, other_findings, _ = get_version(dataset=other)
    request = body(findings["P3"], order_id="O4")
    restore = dict(
        expected_version=0,
        target_version=0,
        reason="Replay original",
        request_id=str(uuid4()),
    )
    for route, payload in [(review, request), (path + "/restore", restore)]:
        for credentials, status in [
            ({}, 401),
            ({"Authorization": "Bearer invalid"}, 401),
            (operator, 403),
        ]:
            submit(route, payload, status, credentials)
    for fields in (
        dict(actor="admin"),
        dict(role="reviewer"),
        dict(reason=" "),
        dict(evidence_ref=""),
        dict(order_id="O1"),
        dict(order_id="O2"),
        dict(expected_version=False),
        dict(action="defer"),
        dict(action="reject"),
    ):
        submit(review, {**request, **fields}, 422)
    submit(review, body(findings["P5"], order_id="O6"), 422)
    submit(review, body(other_findings["P3"], order_id="O4"), 404)
    submit(other_url + "/review", request, 404)
    submit(path + "/restore", restore, 422)
    test.assertEqual(state(), before)
    print("T17 passed. Missing/invalid token 401, operator 403. No changes.")

    # Introduce a raw competitor after analysis on the disposable secondary fixture.
    with owner.begin() as db:
        db.execute(
            text(
                """
            INSERT INTO capture SELECT dataset_id,'competitor',merchant,'new-ref',
            captured_at,amount_paise,'O4' FROM capture WHERE dataset_id=:id AND payment_id='P3'
        """
            ),
            dict(id=other),
        )
    submit(other_url + "/review", body(other_findings["P3"], order_id="O4"), 409)
    test.assertEqual(
        client.get(api + "/datasets/" + str(other) + "/history").json(), []
    )

    # T15. Raise from PostgreSQL after a new resolution exists, before audit insert.
    with owner.begin() as db:
        db.execute(
            text(
                """
            CREATE FUNCTION fail_audit() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
              IF EXISTS (SELECT 1 FROM resolution WHERE dataset_id=NEW.dataset_id AND version_no=NEW.new_version)
              THEN RAISE EXCEPTION 'injected failure after override'; END IF;
              RETURN NEW;
            END $$"""
            )
        )
        db.execute(
            text(
                "CREATE TRIGGER audit_fault BEFORE INSERT ON review_event FOR EACH ROW EXECUTE FUNCTION fail_audit()"
            )
        )
    try:
        submit(review, request, 503)
        test.assertEqual(state(), before)
    finally:
        with owner.begin() as db:
            db.execute(text("DROP TRIGGER audit_fault ON review_event"))
            db.execute(text("DROP FUNCTION fail_audit()"))
    print(
        "T15 passed. Audit insert failed after override. No orphaned version, resolution, event or head change."
    )

    # T13. Hold head until both review connections are waiting for PostgreSQL locks.
    requests = [request, body(findings["P3"], order_id="O4")]
    with ThreadPoolExecutor(2) as pool:
        with owner.begin() as db:
            db.execute(
                text("SELECT version_no FROM head WHERE dataset_id=:id FOR UPDATE"),
                dict(id=key),
            )
            calls = [
                pool.submit(client.post, review, json=r, headers=authorized)
                for r in requests
            ]
            deadline = monotonic() + 8
            while True:
                with reviewer.connect() as monitor:
                    waiting = monitor.scalar(
                        text(
                            """
                        SELECT count(*) FROM pg_stat_activity WHERE usename=current_user
                          AND wait_event_type='Lock' AND query ILIKE '%FOR UPDATE%'
                    """
                        )
                    )
                if waiting >= 2 or monotonic() > deadline:
                    break
                sleep(0.02)
        test.assertGreaterEqual(waiting, 2)
        results = [c.result(timeout=10) for c in calls]
    test.assertEqual(sorted(r.status_code for r in results), [200, 409])
    i = next(i for i, r in enumerate(results) if r.status_code == 200)
    winner = results[i].json()
    test.assertEqual(winner["head_version"], 1)
    test.assertEqual(len(data("review_event")), 1)
    test.assertEqual(len(data("resolution")), 1)
    test.assertEqual(len(data("data_version")), 2)
    test.assertEqual(results[1 - i].json()["code"], "stale_head")
    print("T13 passed. Both sessions waiting, one commit to v1 and one stale 409.")

    request = requests[i]
    test.assertEqual(submit(review, request), winner)
    test.assertEqual(
        submit(review, {**request, "reason": "Different"}, 409)["code"],
        "request_reused",
    )
    submit(review, body(findings["P2"], 1, order_id="O2"), 409)
    url1, f1, version1 = get_version(1)
    test.assertEqual(version1["observed_rows"], [dict(total_paise=1060000)])
    test.assertEqual(version1["omitted_paise"], 100000)
    test.assertEqual(client.get(url).json(), original)
    test.assertEqual(len(data("review_event")), 1)
    submit(url1 + "/review", request, 409)
    test.assertNotIn("P3", f1)
    print(
        "T14, T30 passed. Exact replay returned original event. Pinned v0 1000000, new v1 1060000 paise."
    )

    route = url1 + "/review"
    for decision in ("defer", "reject"):
        event = submit(route, body(f1["P2"], 1, decision))
        test.assertEqual(event["head_version"], 1)
    submit(route, body(f1["P2"], 1, order_id="O2"), 409)
    submit(route, body(f1["P2"], 1, "defer"), 409)
    submit(route, body(f1["P5"], 1, "defer"))
    submit(route, body(f1["P5"], 1))
    url2, f2, _ = get_version(2)
    submit(url2 + "/review", body(f2["P2"], 2, order_id="O2"))
    _, _, third = get_version(3, grouped=True)
    test.assertEqual(
        [r["total_paise"] for r in third["observed_rows"]], [40000, 1160000]
    )
    test.assertEqual(third["omitted_count"], 0)
    old = data("resolution")
    test.assertEqual(len(old), 6)
    history = client.get(path + "/history").json()
    test.assertEqual(
        [e["action"] for e in history],
        ["approve", "approve", "defer", "reject", "defer", "approve"],
    )
    restore["expected_version"] = 3
    restored = submit(path + "/restore", restore)
    test.assertEqual(restored["head_version"], 4)
    test.assertEqual(restored["details"]["target_version"], 0)
    test.assertEqual(submit(path + "/restore", restore), restored)
    submit(path + "/restore", {**restore, "target_version": 1}, 409)
    submit(path + "/restore", {**restore, "request_id": str(uuid4())}, 409)
    test.assertEqual(client.get(path + "/history?offset=1").json(), history)
    test.assertEqual(client.get(path + "/history?limit=1").json(), [restored])
    test.assertEqual(client.get(path + "/history?limit=101").status_code, 422)
    test.assertEqual(client.get(url).json(), original)
    test.assertEqual(client.get(url1).json(), version1)
    test.assertEqual(submit(review, request), winner)
    test.assertEqual(data("resolution"), old)
    _, _, fourth = get_version(4)
    for k in ("observed_rows", "omitted_count", "omitted_paise", "conditional"):
        test.assertEqual(fourth[k], original[k])
    submit(
        path + "/restore",
        dict(restore, request_id=str(uuid4()), expected_version=4, target_version=3),
    )
    _, _, fifth = get_version(5, grouped=True)
    test.assertEqual(fifth["observed_rows"], third["observed_rows"])
    test.assertEqual([data(t) for t in ("capture", "store_order")], raw)
    test.assertEqual(client.get(path + "/history").headers["x-head-version"], "5")
    test.assertEqual(len(data("review_event")), 8)
    print(
        "T16 passed. v3 has all 3 overrides. v4 restores v0, v5 restores v3. Raw rows and earlier events unchanged."
    )
