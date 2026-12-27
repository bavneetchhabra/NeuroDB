"""Strict UTF-8 CSV parsing shared by preview, validation and insertion."""

from collections import Counter, defaultdict
from bisect import bisect_left, bisect_right
from datetime import timedelta
import csv
import io
import re
from datetime import datetime, UTC
from decimal import Decimal

MAX_BYTES = 1_048_576
MAX_ROWS = 5000
COMMON = ["merchant_id", "amount", "currency"]
FIELDS = {
    "orders": ["order_id", *COMMON, "city", "ordered_at"],
    "payments": [
        "payment_id",
        *COMMON,
        "transaction_reference",
        "captured_at",
        "order_id",
    ],
}
ALIASES = {
    "merchant_id": ["merchant", "seller_id"],
    "transaction_reference": ["ref", "provider_ref", "transaction_id"],
    "amount": ["total", "price", "total_amount", "payment_amount"],
    "ordered_at": ["order_timestamp", "order_time"],
    "captured_at": ["payment_timestamp", "payment_time", "paid_at"],
    "city": ["order_city"],
}
ID = r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}"
TIME = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-](?:0\d|1[0-4]):[0-5]\d)"
MONEY = r"[0-9]{1,10}(?:\.[0-9]{1,2})?"


def normalized(s):
    return re.sub("[ _-]", "", s.casefold())


def kind(column):
    values = [s for s in column if s]
    for label, pattern in (("timestamp", TIME), ("decimal", MONEY), ("identifier", ID)):
        if values and all(re.fullmatch(pattern, x) for x in values):
            return label
    return "text" if values else "empty"


def read_csv(content):
    if len(content.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Each file must be 1 MiB or smaller.")
    reader = csv.reader(
        io.StringIO(content.removeprefix("\ufeff"), newline=""), strict=True
    )
    records = []
    for i, row in enumerate(reader):
        if i > MAX_ROWS:
            raise ValueError("Limit each file to 5,000 records.")
        if not 1 <= len(row) <= 32 or i and len(row) != len(records[0]):
            raise ValueError(
                f"Record {i + 1} has missing or extra fields. Use 1–32 columns."
            )
        for v in row:
            if (
                len(v) > 128
                or re.search(r"[\x00-\x1f\x7f]", v)
                or v.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
            ):
                raise ValueError(
                    f"Record {i + 1} contains a formula, control character or oversized cell."
                )
        records.append([v.strip() for v in row])
    if len(records) < 2:
        raise ValueError("Include a header and at least one data row.")
    header = records[0]
    if not all(header) or len(set(map(normalized, header))) != len(header):
        raise ValueError("Use unique, non-empty column names.")
    return header, records[1:]


def convert(field, value, optional):
    if not value:
        if optional:
            return None
        raise ValueError("required value missing")
    if field == "currency":
        if value != "INR":
            raise ValueError("use INR")
    elif field == "amount":
        if not re.fullmatch(MONEY, value) or Decimal(value) <= 0:
            raise ValueError("expected positive rupees with at most two decimal places")
        return int(Decimal(value) * 100)
    elif field.endswith("_at"):
        if not re.fullmatch(TIME, value) or value.endswith("-00:00"):
            raise ValueError("include seconds and timezone, e.g. 2026-11-12T08:00:00Z")
        try:
            dt = datetime.fromisoformat(value).astimezone(UTC)
            if not 2 <= dt.year <= 9998:
                raise ValueError()
            return dt.isoformat()
        except (ValueError, OverflowError):
            raise ValueError("invalid calendar date or time")
    elif field == "city":
        if not re.fullmatch(r"[^\W\d_][\w .'-]{0,63}", value):
            raise ValueError("invalid city")
    elif not re.fullmatch(ID, value) or value.casefold() in {
        "constructor",
        "prototype",
        "__proto__",
    }:
        raise ValueError(
            "use an alphanumeric ID up to 64 characters with . _ : or hyphen"
        )
    return value


def inspect(source, maps):
    report = dict(files={}, errors=[], invalid=0, warnings=[])
    clean = {}
    for name, fields in FIELDS.items():
        header, rows = read_csv(source[name])
        suggested = {
            f: next(
                (
                    h
                    for a in [f, *ALIASES.get(f, [])]
                    for h in header
                    if normalized(h) == normalized(a)
                ),
                "",
            )
            for f in fields
        }
        mapping = maps.get(name, suggested)
        info = report["files"][name] = dict(
            columns=header,
            types=[kind(col) for col in zip(*rows)],
            mapping=mapping,
            fields=fields,
            count=len(rows),
            sample=rows[:5],
            bad=[],
        )
        clean[name] = []

        def issue(message):
            report["invalid"] += 1
            if len(report["errors"]) < 25:
                report["errors"].append(f"{name} · {message}")

        optional = "order_id" if name == "payments" else None
        missing = [f for f in fields if f != optional and mapping.get(f) not in header]
        if missing:
            issue("Map " + ", ".join(missing))
            continue
        selected = [v for v in mapping.values() if v]
        if (
            len(selected) != len(set(selected))
            or set(selected) - set(header)
            or set(mapping) - set(fields)
        ):
            issue("Assign a different source column to each field.")
            continue
        if re.search(r"paise|paisa|cents?$|minorunits?", normalized(mapping["amount"])):
            issue("Convert minor units to INR rupees and map a rupee amount column.")
            continue
        used = set()
        for i, row in enumerate(rows):
            data = dict(zip(header, row))
            values = {}
            for field in fields:
                col = mapping.get(field, "")
                try:
                    v = convert(field, data.get(col, ""), field == optional)
                    if field == fields[0]:
                        if v in used:
                            raise ValueError("duplicate identifier")
                        used.add(v)
                    values[field] = v
                except ValueError as err:
                    issue(f"row {i + 2}, {field} · {err}")
                    if i < 5:
                        info["bad"].append([i, col])
            if len(values) == len(fields):
                clean[name].append(
                    dict(
                        id=values[fields[0]],
                        merchant=values["merchant_id"],
                        amount=values["amount"],
                        stamp=values.get("captured_at") or values.get("ordered_at"),
                        city=values.get("city"),
                        ref=values.get("transaction_reference"),
                        order_id=values.get("order_id"),
                    )
                )
        if sum(r["amount"] for r in clean[name]) > 2**53 - 1:
            issue("Combined amount exceeds the supported range.")
    orders = {o["id"] for o in clean["orders"]}
    unknown = sum(
        bool(p["order_id"]) and p["order_id"] not in orders for p in clean["payments"]
    )
    missing = sum(not p["order_id"] for p in clean["payments"])
    if unknown:
        report["warnings"].append(
            f"{unknown} unknown order IDs preserved for DataDNA. Exact bounds may be unavailable."
        )
    if missing:
        report["warnings"].append(
            f"{missing} unlinked payments preserved for analysis."
        )
    # A compact CSV can encode millions of overlapping pairs or repeated conflict IDs.
    index = defaultdict(list)
    for o in clean["orders"]:
        index[o["merchant"], o["amount"]].append(datetime.fromisoformat(o["stamp"]))
    for group in index.values():
        group.sort()
    count = 0
    repeats = Counter()
    for p in clean["payments"]:
        group = index[p["merchant"], p["amount"]]
        when = datetime.fromisoformat(p["stamp"])
        count += bisect_right(group, when) - bisect_left(
            group, when - timedelta(minutes=30)
        )
        repeats["ref", p["merchant"], p["ref"]] += 1
        if p["order_id"]:
            repeats["order", p["order_id"]] += 1
    if count > 50000 or max(repeats.values(), default=0) > 256:
        issue(
            "Too many overlapping links. Use at most 50,000 local pairs and 256 captures per order or merchant reference."
        )
    return report, clean
