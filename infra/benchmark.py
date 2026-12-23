"""Exercise the loopback API and save measured evidence, including failed jobs."""

import json
from pathlib import Path
from time import sleep
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def request(path, data=None, operator=False):
    headers = {"Content-Type": "application/json"}
    if operator:
        env = dict(
            line.split("=", 1)
            for line in Path(".env").read_text().splitlines()
            if "=" in line
        )
        headers["Authorization"] = "Bearer " + env["OPERATOR_TOKEN"]
    req = Request(
        "http://127.0.0.1:8000/api/v1/" + path,
        json.dumps(data).encode() if data is not None else None,
        headers,
    )
    try:
        with urlopen(req, timeout=30) as res:
            return json.load(res)
    except HTTPError as exc:
        raise SystemExit(exc.read().decode()) from None


def trial(dataset, template, days):
    report = dict(
        dataset_id=dataset["id"],
        version_no=dataset["version_no"],
        template=template,
        start_utc="2026-11-01T00:00:00Z",
        end_utc=f"2026-11-{days+1:02}T00:00:00Z",
    )
    if template == "Q1":
        report["city"] = "Pune"
    if template == "Q3":
        report["merchant"] = "M1"
    run = request("runs", report)
    job = request(
        f"runs/{run['id']}/benchmarks",
        dict(variant="idx_merchant_time" if template == "Q3" else "idx_capture_time"),
        True,
    )
    path = Path("artifacts/s06") / (job["id"] + ".json")
    path.parent.mkdir(exist_ok=True, parents=True)
    print(template, days, path, flush=True)
    for _ in range(600):
        sleep(0.25)
        job = request("benchmarks/" + job["id"])
        if job["state"] not in ("running", "queued"):
            break
    path.write_text(json.dumps(job, indent=2) + "\n")
    m = job["metrics"]
    if job["state"] != "complete":
        raise SystemExit(str((job["state"], m.get("phase"), m.get("error"))))
    assert m["equal"] and all(
        len(m[k]["pairs"]) == 30 for k in ("reads", "placebo", "writes")
    )
    print(
        m["decision"],
        m["reads"]["a"],
        m["reads"]["b"],
        m["gain_pct"],
        m["write_loss_pct"],
        m["index_bytes"],
    )


if __name__ == "__main__":
    snapshots = [d for d in request("datasets") if d["name"].startswith("Synthetic ·")]
    if not snapshots:
        raise SystemExit("Run make generate first")
    for template, days in [("Q1", 1), ("Q2", 29), ("Q3", 1)]:
        trial(snapshots[-1], template, days)
