"""Frozen parameter grid. Window, template and filter define one group across seeds and layouts."""

from datetime import UTC, datetime, timedelta
from uuid import uuid5, NAMESPACE_URL

PROTOCOL = "runtime-grid-v1"


def grid():
    result = {}
    for template in ("Q1", "Q2", "Q3"):
        for month, period, starts in (
            (10, "train", range(1, 19)),
            (11, "validation", range(1, 7)),
        ):
            for i, day in enumerate(starts):
                if template == "Q3" and i >= 3:
                    continue
                start = datetime(2026, month, day, tzinfo=UTC)
                span = (1, 6, 24, 48, 120, 240)[i % 6]
                split = "reserved" if template == "Q3" else period
                result[f"{template}-{month}-{day}"] = (split, template, start, span)
        if template != "Q3":
            result[template + "-wide"] = (
                "reserved",
                template,
                datetime(2026, 10, 1, tzinfo=UTC),
                504,
            )
    return result


def parameters(key, seed):
    _, template, start, span = grid()[key]
    filters = {}
    if template == "Q1":
        filters["city"] = ("Pune", "Chennai", "Mumbai", "Jaipur")[start.day % 4]
    elif template == "Q3":
        filters["merchant"] = "M1"
    return dict(
        template=template,
        version_no=0,
        dataset_id=str(uuid5(NAMESPACE_URL, f"research-v1/{seed}")),
        start_utc=start.isoformat(),
        end_utc=(start + timedelta(hours=span)).isoformat(),
        **filters,
    )
