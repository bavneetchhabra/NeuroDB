"""Map the campus fixture's minutes and identifiers to database parameters."""
from datetime import UTC, datetime, timedelta

MIDNIGHT = datetime(2026, 11, 12, tzinfo=UTC)


def parameters(row, key):
    values = dict(row, key=key, time=MIDNIGHT + timedelta(minutes=row["minute"]))
    if "total" in row:
        values["customer"] = "customer-" + row["id"]
    return values
