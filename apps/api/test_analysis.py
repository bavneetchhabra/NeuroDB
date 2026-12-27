"""Compare real PostgreSQL results to the independent miniature's frozen output."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

from sqlalchemy import text


def check_analysis(test, client, reader, key, other):
    golden = json.loads(Path("/contracts/golden.json").read_text())
    base = dict(
        dataset_id=str(key),
        version_no=0,
        template="Q1",
        city="Pune",
        start_utc="2026-11-12T00:00:00Z",
        end_utc="2026-11-13T00:00:00Z",
    )

    def create(**opts):
        body = {k: v for k, v in {**base, **opts}.items() if v is not None}
        response = client.post("/api/v1/runs", json=body)
        test.assertEqual(response.status_code, 201)
        return "/api/v1/runs/" + response.json()["id"]

    path = create()
    url = path + "/scenarios"
    raw = client.get(path + "/evidence").json()
    test.assertEqual(raw["run"]["state"], "observed_only")
    test.assertEqual(raw["findings"], [])
    test.assertEqual(
        client.get("/api/v1/runs/" + str(uuid4()) + "/evidence").status_code, 404
    )
    test.assertEqual(client.get(url).status_code, 409)
    test.assertEqual(
        client.get("/api/v1/runs/" + str(uuid4()) + "/findings").status_code, 404
    )
    with ThreadPoolExecutor(2) as pool:
        a, b = list(pool.map(lambda _: client.post(url).json(), range(2)))
    test.assertEqual(a, b)
    test.assertEqual(client.get(url).json(), a)
    test.assertEqual(a["state"], "complete")
    test.assertEqual(
        a["coverage"],
        dict(
            captures=5,
            joined=3,
            raw_paise=golden["observed_captures"],
            preview_paise=golden["preview_captures"],
        ),
    )
    test.assertEqual(a["duplicate_preview"], golden["duplicate_preview"])
    test.assertEqual(a["conditional"]["ranges"], golden["conditional_ranges"])
    test.assertEqual(a["conditional"]["scenario_count"], "4")
    test.assertEqual(len(a["components"]), 2)
    test.assertEqual(
        a["scenarios"], [dict(s, total_paise=1200000) for s in golden["scenarios"]]
    )
    test.assertEqual(
        client.get(url + "?offset=1&limit=2").json()["scenarios"], a["scenarios"][1:3]
    )
    test.assertEqual(client.get(url + "?limit=101").status_code, 422)
    test.assertEqual(client.get(path).json()["conditional"], a["conditional"])
    example = client.get(path + "/example").json()
    test.assertIn(example["payment"], ["P2", "P3"])
    test.assertEqual(example["first"], "2026-11-12")
    graph = path + "/relationships"
    test.assertEqual(len(client.get(graph).json()["rows"]), 5)
    test.assertEqual(
        client.get(graph + "?search=O5").json()["rows"][0]["payment_id"], "P3"
    )
    for oid, expected in [("O4", 1160000), ("O5", 1100000)]:
        preview = client.get(graph + "?search=P3&order=" + oid).json()["preview"]
        test.assertEqual(
            (preview["min_paise"], preview["max_paise"]), (expected, expected)
        )
    test.assertEqual(client.get(graph + "?search=P2&order=O5").status_code, 422)
    test.assertEqual(client.get(url).json(), a)
    findings = client.get(path + "/findings").json()
    explanation = path + "/explanation?payment=P3&order=O4"
    if any(c.get("rank_score") is not None for f in findings for c in f["candidates"]):
        with patch("neurodb.explanations.COVERS", Path("/missing-covers")):
            test.assertEqual(client.get(explanation).status_code, 409)
        if Path("/app/neurodb/covers.local.json").exists():
            local = client.get(explanation).json()
            test.assertAlmostEqual(
                local["base"] + sum(local["effects"]), local["output"]
            )
    else:
        test.assertEqual(client.get(explanation).status_code, 404)
    test.assertEqual(
        client.get(path + "/explanation?payment=P3&order=O1").status_code, 404
    )
    response = client.get(path + "/evidence")
    test.assertIn("attachment", response.headers["content-disposition"])
    bundle = response.json()
    test.assertEqual(bundle["run"], client.get(path).json())
    test.assertEqual(bundle["engine_revision"], a["rules_version"])
    test.assertEqual(bundle["findings"], findings)
    test.assertEqual(bundle["jobs"], [])
    test.assertEqual(bundle["assumptions"], a["conditional"]["assumptions"])
    test.assertNotIn("answers", response.text)
    print("T26 pinned run, amounts, assumptions, versions and findings exported")
    test.assertEqual(
        [(f["payment_id"], f["kind"]) for f in findings],
        [("P2", "missing_link"), ("P3", "missing_link"), ("P5", "exact_retry")],
    )
    test.assertEqual(findings[-1]["evidence"]["retained_id"], "P4")
    test.assertEqual(
        {
            f["payment_id"]: [c["order_id"] for c in f["candidates"]]
            for f in findings
            if f["candidates"]
        },
        golden["choices"],
    )
    test.assertEqual(
        client.get(path + "/findings?limit=1&offset=1").json(), findings[1:2]
    )
    for c in findings[1]["candidates"]:
        test.assertEqual(len(c["reasons"]), 4)
    # T22. With the optional bundle missing, exact rules and every candidate still work.
    with patch("neurodb.reports.load_ranker", return_value=None):
        plain = create()
    test.assertEqual(client.get(plain).json()["model_versions"], {})
    fallback = client.post(plain + "/scenarios").json()
    test.assertEqual(fallback["conditional"], a["conditional"])
    visible = client.get(plain + "/findings").json()
    test.assertEqual(
        [[c["order_id"] for c in item["candidates"]] for item in visible],
        [[c["order_id"] for c in item["candidates"]] for item in findings],
    )
    test.assertTrue(
        all("rank_score" not in c for item in visible for c in item["candidates"])
    )
    if client.get(path).json()["model_versions"].get("pair_ranker"):
        test.assertTrue(
            all("rank_score" in c for item in findings for c in item["candidates"])
        )
    cities = client.post(create(template="Q2", city=None) + "/scenarios").json()
    test.assertEqual(cities["conditional"]["ranges"], golden["conditional_ranges"])
    ledger = client.post(
        create(template="Q3", city=None, merchant="M1") + "/scenarios"
    ).json()
    test.assertEqual(
        [x["payment_id"] for x in ledger["conditional"]["ledger"] if not x["definite"]],
        ["P3"],
    )
    empty = client.post(create(end_utc="2026-11-12T01:00:00Z") + "/scenarios").json()
    test.assertEqual(empty["coverage"]["captures"], 0)
    test.assertEqual(empty["conditional"]["max_paise"], 0)
    # The other dataset contains broken links and a huge payment from another merchant.
    broken = client.post(
        create(dataset_id=str(other), end_utc="2026-11-12T11:00:00Z") + "/scenarios"
    ).json()
    test.assertEqual(broken["state"], "unresolved")
    test.assertNotIn("conditional", broken)
    test.assertEqual(broken["scenarios"], [])
    with reader.connect() as db:
        test.assertEqual(
            db.scalar(
                text("SELECT count(*) FROM capture WHERE dataset_id=:id"), dict(id=key)
            ),
            5,
        )
        test.assertEqual(
            db.scalar(
                text("SELECT count(*) FROM resolution WHERE dataset_id=:id"),
                dict(id=key),
            ),
            0,
        )
    print("T08: PostgreSQL agrees with starter. Four mappings, each 1200000 paise.")

    from test_challenge import check_challenge

    check_challenge(test, client, reader, path, create, other, golden)
