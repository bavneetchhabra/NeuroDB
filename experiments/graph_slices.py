"""Bounded, event-time neighborhoods. All arguments come from observed projections."""

from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from math import log1p

TYPES = {
    "synthetic": ("customer", "merchant", "payment", "order"),
    "rel-f1": ("driver", "race", "entry", "constructor"),
}


def minute(r):
    return date.fromisoformat(r["day"]).toordinal() * 1440 + int(r.get("minute", 0))


class History:
    """Use only the most recent visible rows, keeping every tie at the boundary."""

    def __init__(self, rows, key):
        self.by_key = defaultdict(list)
        for row in sorted(rows, key=minute):
            self.by_key[row[key]].append((minute(row), row))

    def before(self, key, cutoff, limit):
        values = self.by_key[key]
        end = bisect_left(values, cutoff, key=lambda x: x[0])
        start = max(end - limit, 0)
        if start:
            start = bisect_left(values, values[start][0], key=lambda x: x[0])
        return [r for _, r in values[start:end]]


@dataclass
class Slice:
    source: str
    query: tuple
    candidates: list
    now: int
    features: dict = field(default_factory=dict)
    edges: list = field(default_factory=list)
    times: dict = field(default_factory=dict)

    def node(self, kind, key, when=None, amount=0):
        node = (kind, key)
        if node not in self.features:
            age = 0 if when is None else self.now - when
            if age < 0:
                raise ValueError("Future node in message graph")
            self.times[node] = when
            self.features[node] = (
                log1p(int(amount)) / 12,
                log1p(age) / 15,
                (when % 1440) / 1440 if when is not None else 0,
                0.0,
            )
        return node

    def connect(self, a, b):
        self.edges.extend(((a, b), (b, a)))

    def checked(self):
        # Validate the actual directed message paths, including reverse edges.
        _, context, event, target = TYPES[self.source]
        racing = self.source == "rel-f1"
        allowed = "driver" if racing else context
        if self.query not in self.features or any(
            c not in self.features or c[0] != target for c in self.candidates
        ):
            raise ValueError("Missing endpoint")
        links = Counter(self.edges)
        if any(links[b, a] != n for (a, b), n in links.items()):
            raise ValueError("Unpaired message edge")
        for a, b in links:
            if a == self.query and b[0] != allowed:
                raise ValueError("Hidden target or reverse edge")
            if a[0] == event and b[0] == target and not racing:
                if self.times[b] > self.times[a]:
                    raise ValueError("Future order attached to capture")
        degrees = Counter(a for a, _ in self.edges)
        if degrees[self.query] != 1:
            raise ValueError("Unknown event must only connect to its context")
        for node, when in self.times.items():
            if when is not None and (
                when > self.now or (racing and node != self.query and when >= self.now)
            ):
                raise ValueError("Ineligible timestamp")
            self.features[node] = (*self.features[node][:3], log1p(degrees[node]) / 5)
        return self


class Neighborhoods:
    def __init__(self, source, events, orders=()):
        self.source = source
        self.events = {r["event"]: r for r in events}
        if len(self.events) != len(events):
            raise ValueError("Duplicate query key")
        if source == "synthetic":
            self.orders = {r["link"]: r for r in orders}
            self.sales = History(orders, "merchant")
            self.captures = History(events, "merchant")
        elif source == "rel-f1":
            visible = [r for r in events if r["link"]]
            self.driver = History(visible, "driver")
            self.team = History(visible, "link")
        else:
            raise ValueError("Unsupported graph cohort")

    def build(self, row):
        q = self.events[row["event"]]
        if q["link"]:
            raise ValueError("Target must be masked before graph construction")
        _, _, event, target = TYPES[self.source]
        graph = Slice(
            self.source,
            (event, q["event"]),
            [(target, key) for key in row["candidates"]],
            minute(q),
        )
        if self.source == "synthetic":
            self.receipt(graph, q)
        else:
            self.race(graph, q)
        return graph.checked()

    def receipt(self, g, q):
        merchant = g.node("merchant", q["merchant"])
        query = g.node("payment", q["event"], g.now, q["amount"])
        g.connect(merchant, query)

        def add_order(o):
            key = ("order", o["link"])
            if key not in g.features:
                if o["merchant"] != q["merchant"]:
                    raise ValueError("Incompatible order")
                g.node("order", o["link"], minute(o), o["amount"])
                g.connect(merchant, key)
                g.connect(g.node("customer", o["customer"]), key)
            return key

        for _, key in g.candidates:
            order = self.orders[key]
            if order["amount"] != q["amount"] or not 0 <= g.now - minute(order) <= 30:
                raise ValueError("Ineligible candidate")
            add_order(order)
        for o in self.sales.before(q["merchant"], g.now + 1, 24):
            add_order(o)
        # References are used solely to suppress duplicate siblings. No IDs are features.
        seen = {q["reference"]}
        for p in self.captures.before(q["merchant"], g.now + 1, 24):
            if p["reference"] in seen or not p["link"]:
                continue
            seen.add(p["reference"])
            o = self.orders.get(p["link"])
            if o is None or minute(o) > minute(p):
                continue
            payment = g.node("payment", p["event"], minute(p), p["amount"])
            g.connect(merchant, payment)
            g.connect(payment, add_order(o))

    def race(self, g, q):
        # A constructor link belongs to an entry, never directly to a driver.
        driver = g.node("driver", q["driver"])
        g.connect(driver, g.node("entry", q["event"], g.now))
        past = self.driver.before(q["driver"], g.now, 8)
        for _, team in g.candidates:
            races = self.team.before(team, g.now, 3)
            if not races or g.now - minute(races[-1]) > 365 * 1440:
                raise ValueError("Constructor lacks recent visible history")
            past.extend(races)
        for r in past:
            if ("entry", r["event"]) in g.features:
                continue
            at = minute(r)
            entry = g.node("entry", r["event"], at)
            g.connect(g.node("driver", r["driver"]), entry)
            g.connect(g.node("race", r["race"], at), entry)
            g.connect(g.node("constructor", r["link"]), entry)
