import json
import sqlite3
import unittest
from pathlib import Path
from starter.demo import read_data, analyze

ROOT=Path(__file__).resolve().parents[1]/"contracts"


class ContractTests(unittest.TestCase):
    def test_reference_snapshot(self):
        self.assertEqual(analyze(read_data()),json.loads((ROOT/"golden.json").read_text()))

    def test_api_refs(self):
        doc=json.loads((ROOT/"openapi.json").read_text())
        self.assertEqual(len(doc["paths"]),14)
        self.assertEqual(set(doc["paths"]["/runs/{run_id}/scenarios"]), {"get","post"})
        def visit(x):
            if isinstance(x,list):
                for v in x: visit(v)
            if isinstance(x,dict):
                if "$ref" in x:
                    ref=doc
                    for k in x["$ref"].split("/")[1:]:
                        ref=ref[k]
                for v in x.values(): visit(v)
        visit(doc)

    def test_query_templates_in_memory(self):
        """Portable projection check only. Test PostgreSQL migrations separately."""
        import datetime as dt
        d=sqlite3.connect(":memory:")
        self.addCleanup(d.close)
        d.executescript("""
        CREATE TABLE capture(dataset_id, payment_id, observed_order_id, merchant, amount_paise, captured_at);
        CREATE TABLE store_order(dataset_id, order_id,city);
        CREATE TABLE resolution(dataset_id, payment_id,version_no,assigned_order_id,excluded);
        """)
        raw=read_data()
        for o in raw["orders"]:
            d.execute("INSERT INTO store_order VALUES (1,?,?)",(o["id"],o["city"]))
        t=dt.datetime(2026,11,12,tzinfo=dt.timezone.utc)
        for p in raw["payments"]:
            d.execute("INSERT INTO capture VALUES (1,?,?,?,?,?)",
                      (p["id"],p["order_id"],p["merchant"],p["amount"],
                       (t+dt.timedelta(minutes=p["minute"])).isoformat()))
        cte,queries=(ROOT/"queries.sql").read_text().split("-- Q1.")
        one,two,three,_=queries.split(";")
        one=one.split("\n",1)[1]
        args={"version_no":0,"dataset_id":1,"city":"Pune","merchant":"M1",
              "start_utc":t.isoformat(),"end_utc":(t+dt.timedelta(days=1)).isoformat()}
        def rows(q):
            return list(d.execute(cte+q,args))
        self.assertEqual(rows(one),[(1000000,)])
        self.assertEqual(rows(two),[("Bengaluru",2,80000),("Pune",1,1000000)])
        self.assertEqual([r[0] for r in rows(three)],["P1","P4","P5"])
        d.executescript("""INSERT INTO resolution VALUES (1,'P3',1,'O4',false);
        INSERT INTO resolution VALUES (1,'P3',2,'O4',false),(1,'P2',2,'O2',false),(1,'P5',2,NULL,true);""")
        args["version_no"]=1
        self.assertEqual(rows(one),[(1060000,)])
        args["version_no"]=2
        self.assertEqual(rows(two),[("Bengaluru",1,40000),("Pune",3,1160000)])
