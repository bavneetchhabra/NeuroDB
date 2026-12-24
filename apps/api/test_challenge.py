"""Exercise teaching and blind cases through the real HTTP and database layers."""

import json
from pathlib import Path
from sqlalchemy import text


def check_challenge(test, client, reader, path, create, other, golden):
    fresh = create()
    second = create(city="Bengaluru")
    zero = create(end_utc="2026-11-12T08:30:00Z")
    empty = create(end_utc="2026-11-12T01:00:00Z")
    unsupported = create(template="Q2", city=None)
    broken = create(dataset_id=str(other), end_utc="2026-11-12T11:00:00Z")

    def snapshot():
        with reader.connect() as db:
            return [
                db.execute(text(f"SELECT * FROM {name} ORDER BY 1,2")).all()
                for name in (
                    "capture",
                    "store_order",
                    "report_run",
                    "run_analysis",
                    "head",
                    "data_version",
                    "resolution",
                    "review_event",
                )
            ]

    original = snapshot()
    url = path + "/challenge"
    before = client.get(url).json()
    test.assertEqual(
        before,
        dict(
            state="complete",
            city="Pune",
            seed=None,
            observed_paise=1000000,
            choices=[
                dict(payment_id="P2", amount_paise=100000),
                dict(payment_id="P3", amount_paise=60000),
            ],
            reason=None,
        ),
    )
    test.assertEqual(client.get(fresh + "/challenge").json(), before)
    test.assertEqual(client.get(unsupported + "/challenge").status_code, 409)
    test.assertEqual(client.get(empty + "/challenge").json()["choices"], [])
    test.assertEqual(client.get(broken + "/challenge").json()["state"], "unresolved")
    test.assertEqual(client.get(url + "?seed=-1").status_code, 422)

    def reveal(pid, route=url, **body):
        response = client.post(
            route, json=dict(payment_id=pid, mode=body.pop("mode", "demo"), **body)
        )
        test.assertEqual(response.status_code, 200, response.text)
        return response.json()

    only_p2 = reveal("P2", zero + "/challenge")
    test.assertIsNone(only_p2["suggested"])
    test.assertIsNone(only_p2["conditional"]["next_check"])
    test.assertEqual(only_p2["conditional"]["impact_paise"], {"P2": 0})
    test.assertEqual(only_p2["visitor"]["remaining_paise"], 0)
    blocked = reveal("P2", broken + "/challenge")
    test.assertEqual(blocked["state"], "unresolved")
    test.assertNotIn("conditional", blocked)
    p2 = reveal("P2")
    test.assertEqual(p2["options"]["P2"], {"O2": "Pune", "O3": "Pune"})
    test.assertEqual(p2["options"]["P3"], {"O4": "Pune", "O5": "Bengaluru"})
    test.assertEqual(p2["conditional"]["impact_paise"], golden["impact"])
    test.assertEqual(p2["conditional"]["next_check"], golden["next_check"])
    test.assertEqual(p2["visitor"]["remaining_paise"], 60000)
    test.assertEqual(p2["visitor"]["order_id"], "O2")
    test.assertEqual(p2["reduction_paise"], 0)
    test.assertEqual(p2["suggested"]["remaining_paise"], 0)
    test.assertEqual(p2["suggested"]["guaranteed_paise"], 60000)
    test.assertEqual(
        [w["links"] for w in p2["witnesses"]],
        [dict(P2="O2", P3="O5"), dict(P2="O2", P3="O4")],
    )
    test.assertEqual([w["total_paise"] for w in p2["witnesses"]], [1100000, 1160000])
    o4 = reveal("P3")
    o5 = reveal("P3", fresh + "/challenge", mode="hypothetical", order_id="O5")
    test.assertEqual(o4["visitor"], p2["suggested"])
    for result, oid, total in [(o4, "O4", 1160000), (o5, "O5", 1100000)]:
        test.assertEqual(result["hypothetical"], oid == "O5")
        test.assertEqual(result["visitor"], result["suggested"])
        test.assertEqual(result["visitor"]["order_id"], oid)
        test.assertEqual(result["conditional"]["min_paise"], total)
        test.assertEqual(result["conditional"]["max_paise"], total)
        test.assertEqual(result["conditional"]["scenario_count"], "2")
        test.assertEqual(result["reduction_paise"], 60000)
    test.assertEqual(reveal("P3", second + "/challenge")["visitor"]["max_paise"], 40000)
    for answer, reason in [
        ("O2", "contradictory_receipt"),
        (None, "unreadable_receipt"),
    ]:
        test.assertEqual(
            reveal("P3", mode="hypothetical", order_id=answer),
            dict(state="unresolved", hypothetical=True, reason=reason),
        )
    for body in [
        dict(payment_id="P1"),
        dict(payment_id="P2", order_id="O2"),
        dict(payment_id="P3", score=1),
    ]:
        test.assertEqual(
            client.post(url, json=dict(mode="demo", **body)).status_code, 422
        )
    blind = url + "?seed=81"
    packet = client.get(blind).json()
    test.assertEqual(set(packet), set(before))
    test.assertNotIn("answers", client.get(path + "/evidence").text)
    items = packet["choices"]
    test.assertEqual(len(items), 4)
    test.assertTrue(all(set(p) == {"payment_id", "amount_paise"} for p in items))
    test.assertNotEqual(items, client.get(url + "?seed=82").json()["choices"])
    attempts = [reveal(p["payment_id"], blind) for p in items]
    test.assertTrue(all(a["suggested"] == attempts[0]["suggested"] for a in attempts))
    test.assertEqual(client.get(url).json(), before)
    test.assertEqual(client.get(fresh).json()["state"], "observed_only")
    test.assertEqual(snapshot(), original)
    print(
        "T25 blind choice, export and reveal leave approval and source tables unchanged"
    )
    spec = json.loads(Path("/contracts/openapi.json").read_text())
    actual = client.get("/openapi.json").json()
    endpoint = "/runs/{run_id}/challenge"
    for method in ("get", "post"):
        expected = spec["paths"][endpoint][method]
        live = actual["paths"]["/api/v1" + endpoint][method]
        for k in ("operationId", "parameters", "requestBody"):
            test.assertEqual(expected.get(k), live.get(k))
        test.assertEqual(
            expected["responses"]["200"]["content"], live["responses"]["200"]["content"]
        )
    for name in (
        "Round",
        "Receipt",
        "Check",
        "Challenge",
        "Bounds",
        "Comparison",
        "Witness",
    ):
        expected = spec["components"]["schemas"][name]
        live = actual["components"]["schemas"][name]
        test.assertEqual(expected["properties"], live["properties"])
        test.assertEqual(set(expected["required"]), set(live["required"]))
    print(
        "T11, T12, T25 passed. Both receipts, both endpoints, blind replay and unchanged database."
    )
