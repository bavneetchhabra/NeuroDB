import os
from uuid import uuid4


def check_imports(test, client, campus):
    headers = {"Authorization": "Bearer " + os.environ["OPERATOR_TOKEN"]}
    body = {
        "orders": "id,merchant,amount,currency,city,ordered_at\nO1,M1,10.25,INR,Pune,2025-01-01T10:00:00Z\nO2,M1,10.25,INR,Delhi,2025-01-01T10:01:00Z",
        "payments": "payment_id,merchant,amount,currency,ref,captured_at\nP1,M1,10.25,INR,T1,2025-01-01T15:35:00+05:30",
        "name": "Store",
        "mapping": {
            "orders": {
                "order_id": "id",
                "merchant_id": "merchant",
                "amount": "amount",
                "currency": "currency",
                "city": "city",
                "ordered_at": "ordered_at",
            }
        },
    }
    path = "/api/v1/imports"

    def send(changes=None, commit=False):
        return client.post(
            path,
            params=dict(commit=commit),
            json={**body, **(changes or {})},
            headers=headers,
        )

    test.assertEqual(client.post(path, json=body).status_code, 401)
    test.assertEqual(
        client.post(
            path,
            json=body,
            headers={"Authorization": "Bearer " + os.environ["REVIEWER_TOKEN"]},
        ).status_code,
        403,
    )
    test.assertEqual(send().json()["invalid"], 0)
    for a, b in [
        ("10.25", "10.251"),
        ("INR", "USD"),
        ("00Z", "00"),
        ("O2", "O1"),
        ("O2", "=SUM(A1)"),
        ("O2", "O2,bad"),
    ]:
        test.assertEqual(
            send({"orders": body["orders"].replace(a, b)}, True).status_code, 422
        )
    key = send(commit=True).json()["id"]
    other = send(commit=True).json()["id"]
    test.assertNotEqual(key, other)

    def run(k, version=0):
        return client.post(
            "/api/v1/runs",
            json=dict(
                dataset_id=k,
                template="Q1",
                city="Pune",
                version_no=version,
                start_utc="2025-01-01T00:00:00Z",
                end_utc="2025-01-02T00:00:00Z",
            ),
        )

    data = run(key).json()
    test.assertEqual(data["model_versions"], {})
    url = "/api/v1/runs/" + data["id"]
    test.assertEqual(
        client.post(url + "/scenarios").json()["conditional"]["ranges"]["Pune"],
        [0, 1025],
    )
    test.assertTrue(
        client.post(
            url + "/challenge", json={"mode": "demo", "payment_id": "P1"}
        ).json()["hypothetical"]
    )

    def archive(k, v=0, confirm=None):
        return client.post(
            "/api/v1/datasets/" + k + "/archive",
            json=dict(confirm=confirm or k, version_no=v),
            headers=headers,
        )

    test.assertEqual(archive(str(campus)).status_code, 409)
    test.assertEqual(archive(key, 1).status_code, 409)
    test.assertEqual(archive(key, confirm=str(uuid4())).status_code, 422)
    reviewer = {"Authorization": "Bearer " + os.environ["REVIEWER_TOKEN"]}
    finding = client.get(url + "/findings").json()[0]
    payload = dict(
        finding_id=finding["id"],
        expected_version=0,
        action="approve",
        order_id="O1",
        evidence_ref="test slip",
        reason="Check isolated CSV approval",
        request_id=str(uuid4()),
    )
    reviewed = client.post(url + "/review", json=payload, headers=reviewer)
    test.assertEqual(reviewed.status_code, 200, reviewed.text)
    after = run(key, 1).json()
    test.assertEqual(after["original_total_paise"], 0)
    test.assertEqual(after["observed_rows"][0]["total_paise"], 1025)
    test.assertEqual(run(other).json()["observed_rows"][0]["total_paise"], 0)
    test.assertEqual(
        client.get("/api/v1/datasets/" + key + "/history").json()[0]["action"],
        "approve",
    )
    test.assertEqual(archive(key).status_code, 409)
    test.assertEqual(archive(key, 1).status_code, 200)
    test.assertEqual(
        client.post(url + "/review", json=payload, headers=reviewer).status_code, 404
    )
    test.assertEqual(client.get(url).status_code, 404)
    test.assertEqual(run(key).status_code, 404)
    test.assertEqual(run(other).status_code, 201)
    test.assertEqual(archive(other).status_code, 200)
    print(
        "CSV preview, unauthorized, invalid, duplicate, isolation, hypothetical challenge, model fallback and archive passed"
    )
