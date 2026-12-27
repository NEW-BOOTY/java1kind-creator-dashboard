# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""
JAVA1KIND™ Digital Creator Business Dashboard — Test Suite
Product ID: J1K-DCB-010

Financial calculations verified with independent reference values.
"""

import os
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from core.dashboard_engine import (
    DashboardAnalytics,
    DashboardStore,
    Expense,
    GumroadImporter,
    SaleRecord,
)


class TestGumroadImporter(unittest.TestCase):

    def _make_gumroad_csv(self):
        return """Product Name,Created At,Price,Gumroad Fee,Country,Referrer
My eBook,2026-01-15,29.00,2.90,US,google
My eBook,2026-01-20,29.00,2.90,UK,twitter
Python Course,2026-01-22,49.00,4.90,CA,
"""

    def test_imports_gumroad_csv(self):
        importer = GumroadImporter()
        records = importer.import_csv(self._make_gumroad_csv())
        self.assertEqual(len(records), 3)
        self.assertEqual(records[0].product_name, "My eBook")
        self.assertEqual(records[0].marketplace, "gumroad")

    def test_calculates_net_amount(self):
        importer = GumroadImporter()
        records = importer.import_csv(self._make_gumroad_csv())
        # Reference: 29.00 - 2.90 - 0.00 = 26.10
        self.assertEqual(records[0].net_amount, Decimal("26.10"))

    def test_handles_missing_fee_column(self):
        csv = "Product Name,Created At,Price\nProduct A,2026-01-01,19.00\n"
        importer = GumroadImporter()
        records = importer.import_csv(csv)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].marketplace_fee, "0.00")

    def _make_payhip_csv(self):
        return """Product,Date,Price,Fee,Country
Digital Guide,2026-02-10,19.00,1.90,US
Digital Guide,2026-02-15,19.00,1.90,UK
"""

    def test_imports_payhip_csv(self):
        importer = GumroadImporter()
        records = importer.import_payhip_csv(self._make_payhip_csv())
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].marketplace, "payhip")

    def test_payhip_net_amount(self):
        importer = GumroadImporter()
        records = importer.import_payhip_csv(self._make_payhip_csv())
        # Reference: 19.00 - 1.90 = 17.10
        self.assertEqual(records[0].net_amount, Decimal("17.10"))


class TestDashboardAnalytics(unittest.TestCase):

    def _make_records(self):
        return [
            SaleRecord(id="1", marketplace="gumroad", product_name="eBook A",
                       sale_date="2026-01-15", gross_amount="29.00", marketplace_fee="2.90", buyer_country="US"),
            SaleRecord(id="2", marketplace="gumroad", product_name="eBook A",
                       sale_date="2026-01-20", gross_amount="29.00", marketplace_fee="2.90", buyer_country="UK"),
            SaleRecord(id="3", marketplace="payhip", product_name="Course B",
                       sale_date="2026-02-01", gross_amount="49.00", marketplace_fee="4.90", buyer_country="CA"),
            SaleRecord(id="4", marketplace="payhip", product_name="Course B",
                       sale_date="2026-02-10", gross_amount="49.00", marketplace_fee="4.90",
                       refunded_amount="49.00", buyer_country="US"),
        ]

    def test_revenue_summary_calculates_correctly(self):
        analytics = DashboardAnalytics()
        records = self._make_records()
        summary = analytics.revenue_summary(records)
        # Reference:
        # gross = 29+29+49+49 = 156
        # fees = 2.90+2.90+4.90+4.90 = 15.60
        # refunded = 0+0+0+49 = 49.00
        # net = 156 - 15.60 - 49 = 91.40
        self.assertEqual(Decimal(summary["total_gross"]), Decimal("156.00"))
        self.assertEqual(Decimal(summary["total_marketplace_fees"]), Decimal("15.60"))
        self.assertEqual(Decimal(summary["total_refunded"]), Decimal("49.00"))
        self.assertEqual(Decimal(summary["total_net_revenue"]), Decimal("91.40"))
        self.assertEqual(summary["sale_count"], 4)

    def test_by_product_ranks_correctly(self):
        analytics = DashboardAnalytics()
        records = self._make_records()
        by_product = analytics.by_product(records)
        self.assertEqual(len(by_product), 2)
        # Course B: 2 sales. Net: (49-4.90) + (49-4.90-49) = 44.10 + (-4.90) = 39.20
        # eBook A: 2 sales. Net: 2 * (29-2.90) = 52.20
        # eBook A has higher net so should be first
        self.assertEqual(by_product[0]["product_name"], "eBook A")

    def test_by_marketplace(self):
        analytics = DashboardAnalytics()
        records = self._make_records()
        by_market = analytics.by_marketplace(records)
        self.assertIn("gumroad", by_market)
        self.assertIn("payhip", by_market)
        self.assertEqual(by_market["gumroad"]["sale_count"], 2)

    def test_monthly_trend(self):
        analytics = DashboardAnalytics()
        records = self._make_records()
        trend = analytics.monthly_trend(records)
        months = [t["month"] for t in trend]
        self.assertIn("2026-01", months)
        self.assertIn("2026-02", months)

    def test_top_products_limited(self):
        analytics = DashboardAnalytics()
        records = self._make_records()
        top = analytics.top_products(records, n=1)
        self.assertEqual(len(top), 1)

    def test_break_even_analysis(self):
        analytics = DashboardAnalytics()
        result = analytics.break_even_analysis("500.00", "25.00")
        # Reference: 500/25 = 20 sales needed
        self.assertEqual(result["break_even_sales_per_month"], 20)

    def test_break_even_zero_average_returns_error(self):
        analytics = DashboardAnalytics()
        result = analytics.break_even_analysis("500.00", "0.00")
        self.assertIn("error", result)

    def test_net_profit_calculation(self):
        analytics = DashboardAnalytics()
        records = [
            SaleRecord(id="1", marketplace="gumroad", product_name="Product",
                       sale_date="2026-01-01", gross_amount="100.00", marketplace_fee="10.00"),
        ]
        expenses = [Expense(id="e1", description="Tool", amount="30.00")]
        result = analytics.calculate_net_profit(records, expenses)
        # Reference: net_revenue=90, expenses=30, profit=60, margin=66.67%
        self.assertEqual(Decimal(result["net_revenue"]), Decimal("90.00"))
        self.assertEqual(Decimal(result["total_expenses"]), Decimal("30.00"))
        self.assertEqual(Decimal(result["net_profit"]), Decimal("60.00"))


class TestDashboardStore(unittest.TestCase):

    def test_save_and_retrieve_sales(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = DashboardStore(tmp)
            records = [
                SaleRecord(id="r1", marketplace="gumroad", product_name="Product A",
                           sale_date="2026-01-01", gross_amount="29.00", marketplace_fee="2.90"),
            ]
            store.add_sales(records)
            retrieved = store.get_sales()
            self.assertEqual(len(retrieved), 1)
            self.assertEqual(retrieved[0].product_name, "Product A")

    def test_deduplicates_sales_on_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = DashboardStore(tmp)
            records = [SaleRecord(id="r1", marketplace="gumroad", product_name="A",
                                  sale_date="2026-01-01", gross_amount="29.00", marketplace_fee="2.90")]
            store.add_sales(records)
            store.add_sales(records)  # import again — should deduplicate
            self.assertEqual(len(store.get_sales()), 1)

    def test_persists_data_across_instances(self):
        with tempfile.TemporaryDirectory() as tmp:
            store1 = DashboardStore(tmp)
            store1.add_sales([SaleRecord(id="r1", marketplace="gumroad", product_name="A",
                                         sale_date="2026-01-01", gross_amount="29.00", marketplace_fee="2.90")])
            store2 = DashboardStore(tmp)
            self.assertEqual(len(store2.get_sales()), 1)



class TestImportIdentityAndBreakEven(unittest.TestCase):
    """Regression: row-number IDs made every second import dedup to zero."""

    def test_different_files_do_not_collide(self):
        importer = GumroadImporter()
        a = importer.import_csv(
            "Product Name,Created At,Price,Gumroad Fee,Country,Referrer\n"
            "Book,2026-01-01,10.00,1.00,US,\n")
        b = importer.import_csv(
            "Product Name,Created At,Price,Gumroad Fee,Country,Referrer\n"
            "Course,2026-02-01,20.00,2.00,GB,\n")
        self.assertNotEqual(a[0].id, b[0].id)

    def test_same_file_reimport_is_stable(self):
        importer = GumroadImporter()
        csv_text = ("Product Name,Created At,Price,Gumroad Fee,Country,Referrer\n"
                    "Book,2026-01-01,10.00,1.00,US,\n")
        self.assertEqual(importer.import_csv(csv_text)[0].id,
                         importer.import_csv(csv_text)[0].id)

    def test_break_even_rounds_up(self):
        result = DashboardAnalytics().break_even_analysis("105", "50")
        self.assertEqual(result["break_even_sales_per_month"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)

# Copyright © 2026 Devin B. Royal. All Rights Reserved.
