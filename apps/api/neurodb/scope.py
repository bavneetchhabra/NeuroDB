"""Load only the rows that can affect a report, instead of a whole snapshot.

A payment outside the report matters when it competes for an order, shares a
provider reference or holds an order with a payment inside. Follow those links
until nothing new appears. The result must equal an analysis of every row.
"""

from datetime import timedelta

from .quality import WINDOW, neighborhood

MARGIN = timedelta(hours=1)


def load(source, start, end, merchant, check):
    """Return the orders and payments connected to the report.

    Each merchant and amount has one loaded time span. Inside it all payments are
    known, with every order up to 30 minutes earlier. A dense chain doubles its
    step, so a span of any length needs few queries.
    """
    orders, payments = {}, {}

    def keep(rows):
        found_orders, found_payments = rows
        orders.update(found_orders)
        payments.update(found_payments)

    first, last = start - MARGIN, end + MARGIN
    keep(source.window(first, last, merchant))
    spans, steps = {}, {}
    seen_refs, seen_orders = set(), set()
    while True:
        check()
        part = neighborhood(orders, payments, start, end, check, merchant)
        needed = {}

        def need(key, low, high):
            a, b = needed.get(key, (low, high))
            needed[key] = min(a, low), max(b, high)

        for pid in part.payments:
            p = payments[pid]
            need((p.merchant, p.amount), p.time, p.time)
        for oid in part.orders & orders.keys():
            o = orders[oid]
            need((o.merchant, o.amount), o.time, o.time + WINDOW)

        ranges = []
        for key, (low, high) in needed.items():
            known = spans.get(key)
            if known is None and (merchant is None or key[0] == merchant):
                known = first, last
            if known is not None and known[0] <= low and high <= known[1]:
                spans[key] = known
                continue
            step = steps[key] = 2 * steps.get(key, MARGIN / 2)
            if known is None:
                spans[key] = low - step, high + step
                ranges.append((*key, *spans[key]))
                continue
            a, b = known
            if low < a:
                ranges.append((*key, low - step, a))
                a = low - step
            if high > b:
                ranges.append((*key, b, high + step))
                b = high + step
            spans[key] = a, b

        refs = part.references - seen_refs
        links = part.orders - seen_orders
        seen_refs |= refs
        seen_orders |= links
        size = len(orders), len(payments)
        if ranges:
            keep(source.spans(ranges))
        if refs or links:
            # Reused references and shared orders can appear at any time.
            keep(source.related(refs, links, links - orders.keys()))
        if size == (len(orders), len(payments)):
            # Every possible connection was checked and nothing new appeared.
            return (
                {oid: orders[oid] for oid in part.orders & orders.keys()},
                {pid: payments[pid] for pid in part.payments},
            )
