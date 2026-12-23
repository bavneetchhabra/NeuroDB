"""Fixed source-specific SQL ranges. Only opaque configuration keys cross the worker boundary."""

from datetime import date, timedelta

VERSION = "real-grid-v1"
PUBLIC = ("olist", "rel-f1")
REAL = (*PUBLIC, "salt")
EXTRA_SQL = {
    "salt": {
        "summary": """SELECT count(*),sum(items),max(items) FROM observations
            WHERE day_offset>=:low AND day_offset<:high""",
        "histogram": """SELECT items,count(*) FROM observations
            WHERE day_offset>=:low AND day_offset<:high GROUP BY items ORDER BY items""",
    },
    "olist": {
        "summary": """SELECT count(*),sum(brl_cents),min(brl_cents),max(brl_cents)
        FROM observations WHERE brl_cents>=:low AND brl_cents<:high""",
        "histogram": """SELECT brl_cents,count(*) FROM observations
        WHERE brl_cents>=:low AND brl_cents<:high GROUP BY brl_cents ORDER BY brl_cents""",
    },
    "rel-f1": {
        "summary": """SELECT count(*),min(race_day),max(race_day)
        FROM observations WHERE race_day>=:low AND race_day<:high""",
        "histogram": """SELECT extract(year FROM race_day),count(*) FROM observations
        WHERE race_day>=:low AND race_day<:high GROUP BY 1 ORDER BY 1""",
    },
}


def grid(source):
    if source not in REAL:
        raise ValueError("Unknown benchmark source")
    result = {}
    # Different starting values and widths. The same range never straddles a split.
    for i in range(24):
        if source == "olist":
            low = (1200, 3300, 5800, 7900, 10900, 16400, 21500, 27700)[i // 3] + (
                i % 3
            ) * 340
            high = low + (50, 250, 850, 2400, 6900, 21000)[i % 6]
            split = "validation" if i in (6, 7, 8, 15, 16, 17) else "train"
        elif source == "salt":
            low = 12 * i
            high = low + (1, 3, 7, 14, 21, 30)[i % 6]
            split = "train" if i < 18 else "validation"
        else:
            low = date(1951 + i * 2, 1 + (i % 3) * 2, 1)
            high = low + timedelta(days=(90, 180, 270, 365, 540, 700)[i % 6])
            split = "train" if i < 18 else "validation"
        for template in ("grouped", "summary"):
            result[f"{template}-{i:02}"] = (split, template, dict(low=low, high=high))
    # Reserve a new template and wider ranges for S09.
    for i in range(4):
        if source == "olist":
            low, high = 500 + i * 1250, 50000 + i * 15000
        elif source == "salt":
            low, high = i * 30, i * 30 + 180
        else:
            low, high = date(1950 + i * 10, 1, 1), date(1960 + i * 10, 1, 1)
        result[f"histogram-{i}"] = ("reserved", "histogram", dict(low=low, high=high))
    return result
