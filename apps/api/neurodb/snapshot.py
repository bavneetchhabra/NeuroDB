"""Read the rows of a dataset as they were at one reviewed version."""

from sqlalchemy import text

from .quality import WINDOW, Order, Payment

PAYMENTS = """
    SELECT c.payment_id, c.merchant, c.provider_ref, c.amount_paise, c.captured_at,
           c.observed_order_id, r.assigned_order_id
    FROM capture c LEFT JOIN resolution r ON c.dataset_id=r.dataset_id
         AND c.payment_id=r.payment_id AND r.version_no=:version_no
"""
ORDERS = """
    SELECT o.order_id, o.merchant, o.city, o.total_paise, o.ordered_at FROM store_order o
"""
IN_DATASET = " WHERE c.dataset_id=:dataset_id AND NOT coalesce(r.excluded,false)"
SPANS = """
    JOIN unnest(CAST(:merchants AS text[]), CAST(:amounts AS bigint[]),
                CAST(:lows AS timestamptz[]), CAST(:highs AS timestamptz[]))
         AS s(merchant, amount, low, high)
"""


class Snapshot:
    """One dataset at one reviewed version. Its rows never change."""

    def __init__(self, db, dataset_id, version_no):
        self.db = db
        self.key = dict(dataset_id=dataset_id, version_no=version_no)

    def payments(self, join="", where="", **values):
        query = text(PAYMENTS + join + IN_DATASET + where)
        rows = self.db.execute(query, self.key | values)
        return {r[0]: Payment(*r) for r in rows}

    def orders(self, join="", where="", **values):
        query = text(ORDERS + join + " WHERE o.dataset_id=:dataset_id" + where)
        rows = self.db.execute(query, self.key | values)
        return {r[0]: Order(*r) for r in rows}

    def everything(self):
        return self.orders(), self.payments()

    def window(self, low, high, merchant):
        def only(table, when):
            named = f" AND {table}.merchant=:merchant" if merchant is not None else ""
            return f" AND {table}.{when} BETWEEN :low AND :high{named}"

        values = dict(high=high) | ({} if merchant is None else dict(merchant=merchant))
        return (
            self.orders(where=only("o", "ordered_at"), low=low - WINDOW, **values),
            self.payments(where=only("c", "captured_at"), low=low, **values),
        )

    def spans(self, ranges):
        merchants, amounts, lows, highs = map(list, zip(*ranges))
        values = dict(merchants=merchants, amounts=amounts, highs=highs)
        return (
            self.orders(
                SPANS + " ON o.merchant=s.merchant AND o.total_paise=s.amount"
                " AND o.ordered_at BETWEEN s.low AND s.high",
                lows=[low - WINDOW for low in lows],
                **values,
            ),
            self.payments(
                SPANS + " ON c.merchant=s.merchant AND c.amount_paise=s.amount"
                " AND c.captured_at BETWEEN s.low AND s.high",
                lows=lows,
                **values,
            ),
        )

    def related(self, references, links, missing):
        found = {}
        if references:
            merchants, refs = map(list, zip(*references))
            found |= self.payments(
                " JOIN unnest(CAST(:merchants AS text[]), CAST(:refs AS text[]))"
                " AS s(merchant, ref) ON c.merchant=s.merchant AND c.provider_ref=s.ref",
                merchants=merchants,
                refs=refs,
            )
        if links:
            found |= self.payments(
                where=" AND (c.observed_order_id=ANY(:links) OR r.assigned_order_id=ANY(:links))",
                links=list(links),
            )
        orders = (
            self.orders(where=" AND o.order_id=ANY(:ids)", ids=list(missing))
            if missing
            else {}
        )
        return orders, found
