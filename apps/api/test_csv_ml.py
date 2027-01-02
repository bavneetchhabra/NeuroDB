"""Exercise both real scorers through the PostgreSQL-backed HTTP workflow."""

import os
from unittest.mock import patch
from uuid import uuid4
from neurodb import analysis, csv_models, forest
from neurodb.csv_samples import sample


def check_csv_ml(test, client):
    headers = {"Authorization": "Bearer " + os.environ["OPERATOR_TOKEN"]}
    url = "/api/v1/"

    def send(body, commit=True):
        return client.post(
            url + "imports", params=dict(commit=commit), headers=headers, json=body
        )

    body = dict(name="CSV inference", domain="receipts", **sample("compatible"))
    test.assertEqual(send(body | dict(unit="paise")).status_code, 422)
    test.assertEqual(send(body | dict(artifact="x")).status_code, 422)
    test.assertEqual(
        send(body | sample("incompatible") | dict(mode="hybrid")).status_code, 422
    )
    test.assertEqual(client.get(url + "samples/unknown").status_code, 404)
    test.assertEqual(
        client.get(url + "samples/compatible").json(), sample("compatible")
    )
    real = csv_models.REFERENCE.exists()

    def exercise(data, expected):
        with (
            patch.object(
                analysis, "candidate_scores", wraps=analysis.candidate_scores
            ) as rank,
            patch.object(forest, "score", wraps=forest.score) as score,
        ):
            preview = send(data, False).json()["compatibility"]
            key = send(data).json()["id"]
            test.assertFalse(rank.called or score.called)
            resp = client.post(
                url + "runs",
                json=dict(
                    dataset_id=key,
                    template="Q2",
                    version_no=0,
                    start_utc="2026-09-30T00:00:00Z",
                    end_utc="2026-10-31T00:00:00Z",
                ),
            )
            test.assertEqual(resp.status_code, 201)
            run = resp.json()
            features = run["compatibility"]
            test.assertEqual(preview["active"], expected)
            test.assertEqual(features["active"], expected)
            path = url + "runs/" + run["id"]
            response = client.post(path + "/scenarios")
            test.assertEqual(response.status_code, 200)
            proof = response.json()
            findings = client.get(path + "/findings", params={"limit": 100}).json()
            test.assertEqual(
                score.call_count,
                features["schema"]["payments"]["count"] if "anomaly" in expected else 0,
            )
            test.assertEqual(rank.call_count, len(features.get("groups", {})))
            test.assertEqual(rank.called, "ranking" in expected)
            print(
                "CSV",
                data.get("mode", "auto"),
                expected,
                "forest calls",
                score.call_count,
                "ranking calls",
                rank.call_count,
                "state",
                proof["state"],
            )
            if "ranking" in expected:
                f = next(
                    f
                    for f in findings
                    if any(c["rank_score"] is not None for c in f["candidates"])
                )
                for c in f["candidates"]:
                    x = client.get(
                        path + "/explanation",
                        params={"payment": f["payment_id"], "order": c["order_id"]},
                    ).json()
                    test.assertAlmostEqual(x["output"], c["rank_score"], places=5)
                    test.assertAlmostEqual(x["base"] + sum(x["effects"]), x["output"])
            else:
                test.assertTrue(
                    all(
                        c.get("rank_score") is None
                        for f in findings
                        for c in f["candidates"]
                    )
                )
            if "anomaly" in expected:
                test.assertGreaterEqual(
                    len(features["anomalies"]["top"]), features["anomalies"]["flagged"]
                )
                test.assertEqual(client.get(path + "/anomaly/-1").status_code, 404)
                row = client.get(path + "/anomaly/0").json()
                test.assertAlmostEqual(
                    row["anomaly"], features["anomalies"]["top"][0]["score"]
                )
                test.assertAlmostEqual(row["output"], row["base"] + sum(row["effects"]))
            else:
                test.assertEqual(client.get(path + "/anomaly/0").status_code, 404)
            return (
                key,
                path,
                proof.get("conditional"),
                [
                    (f["payment_id"], [c["order_id"] for c in f["candidates"]])
                    for f in findings
                ],
            )

    reviewer = {"Authorization": "Bearer " + os.environ["REVIEWER_TOKEN"]}

    def rerun(key, version):
        run = client.post(
            url + "runs",
            json=dict(
                dataset_id=key,
                template="Q2",
                version_no=version,
                start_utc="2026-09-30T00:00:00Z",
                end_utc="2026-10-31T00:00:00Z",
            ),
        ).json()
        path = url + "runs/" + run["id"]
        proof = client.post(path + "/scenarios").json()
        findings = client.get(path + "/findings", params={"limit": 100}).json()
        return path, run["compatibility"], proof, findings

    def correct(key, path, kind, version=0, **order):
        """Approve one finding and return the report on the new version."""
        f = next(
            f
            for f in client.get(path + "/findings", params={"limit": 100}).json()
            if f["kind"] == kind and order.get("payment") in (None, f["payment_id"])
        )
        choice = {k: v for k, v in order.items() if k == "order_id"}
        response = client.post(
            path + "/review",
            headers=reviewer,
            json=dict(
                finding_id=f["id"],
                expected_version=version,
                action="approve",
                request_id=str(uuid4()),
                reason="Checked receipt",
                evidence_ref="slip",
                **choice,
            ),
        )
        test.assertEqual(response.status_code, 200, response.text)
        test.assertEqual(response.json()["head_version"], version + 1)
        return rerun(key, version + 1)

    def check_corrections(rules, hybrid):
        _, before, _, findings = rerun(hybrid[0], 0)
        saved = client.get(hybrid[1]).json()
        f = next(
            f
            for f in findings
            if any(c.get("rank_score") is not None and c["feasible"] for c in f["candidates"])
        )
        pick = dict(
            payment=f["payment_id"],
            order_id=next(c["order_id"] for c in f["candidates"] if c["feasible"]),
        )
        path, now, proof, left = correct(hybrid[0], hybrid[1], "missing_link", **pick)
        test.assertEqual(now["active"], ["anomaly", "ranking"])
        test.assertEqual(now["reviewed"], dict(version=1, links=1, excluded=0))
        test.assertEqual(
            now["groups"],
            {k: v for k, v in before["groups"].items() if k != f["payment_id"]},
        )
        scored = [
            (g, c) for g in left for c in g["candidates"] if c.get("rank_score") is not None
        ]
        test.assertEqual({g["payment_id"] for g, _ in scored}, set(now["groups"]))
        g, c = scored[0]
        why = client.get(
            path + "/explanation",
            params=dict(payment=g["payment_id"], order=c["order_id"]),
        ).json()
        test.assertAlmostEqual(why["output"], c["rank_score"], places=5)
        row = client.get(path + "/anomaly/0").json()
        test.assertAlmostEqual(row["anomaly"], now["anomalies"]["top"][0]["score"])
        # The same correction without models gives the same bounds.
        plain = correct(rules[0], rules[1], "missing_link", **pick)
        test.assertEqual(plain[1]["active"], [])
        test.assertEqual(plain[2]["conditional"], proof["conditional"])
        # Earlier reports stay as they were, and restoring brings the old groups back.
        test.assertEqual(client.get(hybrid[1]).json(), saved)
        restored = client.post(
            url + "datasets/" + hybrid[0] + "/restore",
            headers=reviewer,
            json=dict(
                expected_version=1,
                target_version=0,
                request_id=str(uuid4()),
                reason="Undo",
            ),
        )
        test.assertEqual(restored.status_code, 200, restored.text)
        again = rerun(hybrid[0], 2)[1]
        test.assertEqual(again.pop("reviewed"), dict(version=2, links=0, excluded=0))
        test.assertEqual(again, before)

        key = send(body | sample("retries") | dict(name="Retries")).json()["id"]
        first = rerun(key, 0)
        now = correct(key, first[0], "exact_retry")[1]
        test.assertEqual(now["reviewed"], dict(version=1, links=0, excluded=1))
        test.assertEqual(now["active"], ["anomaly", "ranking"])
        test.assertEqual(now["anomalies"]["n"], first[1]["anomalies"]["n"] - 1)
        rate = next(d for d in now["drift"] if d["feature"] == "exact_retry_rate")
        test.assertEqual(rate["uploaded"], 0)
        print("CSV models rechecked after approval, restore and retry exclusion")

    rules = exercise(body | dict(mode="rules"), [])
    exercise(body | sample("incompatible"), [])
    if real:
        hybrid = exercise(body | dict(mode="hybrid"), ["anomaly", "ranking"])
        test.assertTrue(rules[2])
        test.assertEqual(rules[2:], hybrid[2:])
        exercise(body, ["anomaly", "ranking"])
        check_corrections(rules, hybrid)
        with patch.object(
            csv_models, "REFERENCE", csv_models.HERE / "absent.local.json"
        ):
            exercise(body, [])
            test.assertEqual(client.get(hybrid[1] + "/anomaly/0").status_code, 409)
        test.assertNotEqual(rules[0], hybrid[0])
        exercise(body | sample("partial"), ["anomaly"])
        test.assertEqual(
            client.post(
                url + "datasets/" + hybrid[0] + "/archive",
                headers=headers,
                json=dict(confirm=hybrid[0], version_no=2),
            ).status_code,
            200,
        )
        test.assertEqual(client.get(hybrid[1] + "/anomaly/0").status_code, 404)
        test.assertEqual(client.get(rules[1] + "/findings").status_code, 200)
    else:
        exercise(body, [])
        print("CSV numeric exports absent, tested clean fallback only")
