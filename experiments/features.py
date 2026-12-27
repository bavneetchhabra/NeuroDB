"""RelBench features and the shared receipt projection."""

from collections import Counter
from datetime import datetime
from itertools import groupby
from apps.api.neurodb.receipt_features import (
    ANOMALY_FIELDS as ANOMALY_FIELDS,
    receipt_examples as receipt_examples,
    stamp as stamp,
    validate_fields,
)

F1_FIELDS = (
    "driver_starts",
    "team_starts",
    "driver_team_starts",
    "last_known_team",
    "driver_team_recency",
    "team_recency",
)


def race_examples(events):
    """Only earlier visible race participation. Candidate constructors must have started within 365 days."""
    teams = Counter()
    starts = Counter()
    pairs = Counter()
    last = {}
    team_day = {}
    pair_day = {}
    result = []
    for stamp_day, batch in groupby(
        sorted(events, key=lambda r: r["day"]), key=lambda r: r["day"]
    ):
        today = datetime.fromisoformat(stamp_day)
        rows = list(batch)
        candidates = [k for k, day in team_day.items() if (today - day).days <= 365]
        for r in rows:
            validate_fields(r, ["event", "day", "race", "driver", "link"])
            if r["link"]:
                continue
            driver = r["driver"]
            inputs = []
            baseline = []
            for team in candidates:
                pair = driver, team
                recency = (today - pair_day[pair]).days if pair in pair_day else 99999
                baseline.append(-recency)
                inputs.append(
                    [
                        starts[driver],
                        teams[team],
                        pairs[pair],
                        int(last.get(driver) == team),
                        recency,
                        (today - team_day[team]).days,
                    ]
                )
            result.append(
                dict(
                    event=r["event"],
                    candidates=candidates,
                    pairs=inputs,
                    baseline=baseline,
                    missing=True,
                )
            )
        # All participants on a day are predicted before any visible outcome is added.
        for r in rows:
            driver, team = r["driver"], r["link"]
            if team:
                teams[team] += 1
                starts[driver] += 1
                pairs[driver, team] += 1
                last[driver] = team
                team_day[team] = today
                pair_day[driver, team] = today
    return result
