from unittest import TestCase
from apps.api.neurodb.csv_data import read_csv, convert


class CSVTests(TestCase):
    def test_bounds(self):
        for data in [
            "id\n" + "x\n" * 5001,
            "x" * 1048577,
            "id,Id\na,b",
            "id\n @formula",
            "x\n\t=value",
            "a\nx,y",
        ]:
            with self.assertRaises(ValueError):
                read_csv(data)
        self.assertEqual(len(read_csv("id\n" + "x\n" * 5000)[1]), 5000)

    def test_dense_input(self):
        from apps.api.neurodb.csv_data import inspect

        orders = "order_id,merchant,city,ordered_at,amount,currency\n" + "".join(
            f"O{i},M,Pune,2025-01-01T01:01:00Z,10,INR\n" for i in range(225)
        )
        payments = "payment_id,merchant,ref,captured_at,amount,currency\n" + "".join(
            f"P{i},M,R{i},2025-01-01T01:02:00Z,10,INR\n" for i in range(225)
        )
        report, _ = inspect(dict(orders=orders, payments=payments), {})
        self.assertIn("overlapping", report["errors"][0])

    def test_amount(self):
        self.assertEqual(convert("amount", "21.05", False), 2105)
        for v in ("0", "1e3", "12.000", "NaN"):
            with self.assertRaises(ValueError):
                convert("amount", v, False)
