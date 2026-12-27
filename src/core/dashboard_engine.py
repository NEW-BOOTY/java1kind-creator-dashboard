# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""
JAVA1KIND™ Digital Creator Business Dashboard
Product ID: J1K-DCB-010
Version: 1.0.0

Unified sales analytics and business intelligence for digital sellers
on Gumroad, Payhip, and other marketplaces.

IMPORTANT: Dashboard analytics are derived only from imported/authorized
data. No marketplace analytics are fabricated or invented.
"""

import csv
import hashlib
import io
import json
import os
import time
from dataclasses import asdict, dataclass, field
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Optional


# ─────────────────────────────────────────────────────────────────── #
# DATA MODELS
# ─────────────────────────────────────────────────────────────────── #

@dataclass
class SaleRecord:
    id: str
    marketplace: str            # gumroad | payhip | manual | other
    product_name: str
    sale_date: str              # ISO date YYYY-MM-DD
    gross_amount: str           # Decimal string (customer paid)
    marketplace_fee: str        # Decimal string
    refunded_amount: str = "0.00"
    currency: str = "USD"
    buyer_country: str = ""
    referral_source: str = ""
    product_id: str = ""

    @property
    def net_amount(self) -> Decimal:
        return (Decimal(self.gross_amount) - Decimal(self.marketplace_fee) - Decimal(self.refunded_amount)).quantize(Decimal("0.01"))


@dataclass
class Expense:
    id: str
    description: str
    amount: str                 # Decimal string
    category: str = "general"
    date: str = ""
    is_recurring: bool = False


@dataclass
class Product:
    id: str
    name: str
    marketplace: str
    url: str = ""
    price: str = "0.00"
    category: str = ""
    created_date: str = ""


# ─────────────────────────────────────────────────────────────────── #
# GUMROAD CSV IMPORTER
# ─────────────────────────────────────────────────────────────────── #

GUMROAD_COLUMNS = {
    "product_name": ["Product Name", "Product name", "product_name"],
    "sale_date": ["Created At", "created_at", "Date"],
    "gross_amount": ["Price", "price", "Total"],
    "marketplace_fee": ["Gumroad Fee", "fee", "Platform Fee"],
    "referral_source": ["Referrer", "referrer", "Source"],
    "buyer_country": ["Country", "country"],
}

PAYHIP_COLUMNS = {
    "product_name": ["Product", "Product Name"],
    "sale_date": ["Date", "Sale Date"],
    "gross_amount": ["Price", "Amount", "Sale Price"],
    "marketplace_fee": ["Fee", "Payhip Fee", "Platform Fee"],
    "referral_source": ["Referral", "Source"],
    "buyer_country": ["Country"],
}


def _find_column(row: dict, candidates: list[str]) -> Optional[str]:
    """Case-insensitive column name lookup with aliases."""
    row_lower = {k.lower(): v for k, v in row.items()}
    for candidate in candidates:
        if candidate.lower() in row_lower:
            return row_lower[candidate.lower()]
    return None


def _safe_decimal(value: Optional[str]) -> str:
    """Convert value to decimal string, defaulting to "0.00"."""
    if not value:
        return "0.00"
    cleaned = str(value).replace("$", "").replace(",", "").strip()
    try:
        return str(Decimal(cleaned).quantize(Decimal("0.01")))
    except Exception:
        return "0.00"


def _stable_record_id(marketplace: str, fields: tuple, seen: dict) -> str:
    """Content-hash ID: re-importing the same file dedups, while a different
    file's sales never collide with an earlier import's row numbers.
    Identical rows within one file get an occurrence suffix."""
    digest = hashlib.sha256(repr(fields).encode()).hexdigest()[:20]
    occurrence = seen.get(digest, 0)
    seen[digest] = occurrence + 1
    return f"{marketplace}-{digest}-{occurrence}"


class GumroadImporter:
    """Imports Gumroad sales CSV exports."""

    def import_csv(self, csv_content: str, marketplace: str = "gumroad") -> list[SaleRecord]:
        records = []
        seen: dict = {}
        reader = csv.DictReader(io.StringIO(csv_content))
        for row in reader:
            fields = (
                _find_column(row, GUMROAD_COLUMNS["product_name"]) or "Unknown Product",
                _find_column(row, GUMROAD_COLUMNS["sale_date"]) or "",
                _safe_decimal(_find_column(row, GUMROAD_COLUMNS["gross_amount"])),
                _safe_decimal(_find_column(row, GUMROAD_COLUMNS["marketplace_fee"])),
                _find_column(row, GUMROAD_COLUMNS["buyer_country"]) or "",
                _find_column(row, GUMROAD_COLUMNS["referral_source"]) or "",
            )
            record = SaleRecord(
                id=_stable_record_id(marketplace, fields, seen),
                marketplace=marketplace,
                product_name=_find_column(row, GUMROAD_COLUMNS["product_name"]) or "Unknown Product",
                sale_date=_find_column(row, GUMROAD_COLUMNS["sale_date"]) or "",
                gross_amount=_safe_decimal(_find_column(row, GUMROAD_COLUMNS["gross_amount"])),
                marketplace_fee=_safe_decimal(_find_column(row, GUMROAD_COLUMNS["marketplace_fee"])),
                buyer_country=_find_column(row, GUMROAD_COLUMNS["buyer_country"]) or "",
                referral_source=_find_column(row, GUMROAD_COLUMNS["referral_source"]) or "",
            )
            records.append(record)
        return records

    def import_payhip_csv(self, csv_content: str) -> list[SaleRecord]:
        records = []
        seen: dict = {}
        reader = csv.DictReader(io.StringIO(csv_content))
        for row in reader:
            fields = (
                _find_column(row, PAYHIP_COLUMNS["product_name"]) or "Unknown Product",
                _find_column(row, PAYHIP_COLUMNS["sale_date"]) or "",
                _safe_decimal(_find_column(row, PAYHIP_COLUMNS["gross_amount"])),
                _safe_decimal(_find_column(row, PAYHIP_COLUMNS["marketplace_fee"])),
                _find_column(row, PAYHIP_COLUMNS["buyer_country"]) or "",
                _find_column(row, PAYHIP_COLUMNS["referral_source"]) or "",
            )
            record = SaleRecord(
                id=_stable_record_id("payhip", fields, seen),
                marketplace="payhip",
                product_name=_find_column(row, PAYHIP_COLUMNS["product_name"]) or "Unknown Product",
                sale_date=_find_column(row, PAYHIP_COLUMNS["sale_date"]) or "",
                gross_amount=_safe_decimal(_find_column(row, PAYHIP_COLUMNS["gross_amount"])),
                marketplace_fee=_safe_decimal(_find_column(row, PAYHIP_COLUMNS["marketplace_fee"])),
                buyer_country=_find_column(row, PAYHIP_COLUMNS["buyer_country"]) or "",
                referral_source=_find_column(row, PAYHIP_COLUMNS["referral_source"]) or "",
            )
            records.append(record)
        return records


# ─────────────────────────────────────────────────────────────────── #
# ANALYTICS ENGINE
# ─────────────────────────────────────────────────────────────────── #

class DashboardAnalytics:
    """
    Computes analytics from imported sales records.
    Only derives insights from actual imported/authorized data.
    Does NOT invent marketplace data not present in imports.
    """

    def revenue_summary(self, records: list[SaleRecord]) -> dict:
        total_gross = sum(Decimal(r.gross_amount) for r in records)
        total_fees = sum(Decimal(r.marketplace_fee) for r in records)
        total_refunded = sum(Decimal(r.refunded_amount) for r in records)
        net = total_gross - total_fees - total_refunded
        return {
            "total_gross": str(total_gross.quantize(Decimal("0.01"))),
            "total_marketplace_fees": str(total_fees.quantize(Decimal("0.01"))),
            "total_refunded": str(total_refunded.quantize(Decimal("0.01"))),
            "total_net_revenue": str(net.quantize(Decimal("0.01"))),
            "sale_count": len(records),
            "average_sale": str((total_gross / len(records)).quantize(Decimal("0.01"))) if records else "0.00",
        }

    def by_product(self, records: list[SaleRecord]) -> list[dict]:
        products: dict[str, dict] = {}
        for r in records:
            if r.product_name not in products:
                products[r.product_name] = {
                    "product_name": r.product_name,
                    "sale_count": 0,
                    "total_gross": Decimal("0.00"),
                    "total_net": Decimal("0.00"),
                }
            p = products[r.product_name]
            p["sale_count"] += 1
            p["total_gross"] += Decimal(r.gross_amount)
            p["total_net"] += r.net_amount
        return sorted(
            [{"product_name": k, "sale_count": v["sale_count"],
              "total_gross": str(v["total_gross"].quantize(Decimal("0.01"))),
              "total_net": str(v["total_net"].quantize(Decimal("0.01")))}
             for k, v in products.items()],
            key=lambda x: Decimal(x["total_net"]), reverse=True,
        )

    def by_marketplace(self, records: list[SaleRecord]) -> dict:
        result: dict[str, dict] = {}
        for r in records:
            m = r.marketplace
            if m not in result:
                result[m] = {"marketplace": m, "sale_count": 0, "total_net": Decimal("0.00")}
            result[m]["sale_count"] += 1
            result[m]["total_net"] += r.net_amount
        return {k: {"sale_count": v["sale_count"], "total_net": str(v["total_net"].quantize(Decimal("0.01")))}
                for k, v in result.items()}

    def by_country(self, records: list[SaleRecord]) -> dict:
        result: dict[str, int] = {}
        for r in records:
            country = r.buyer_country or "Unknown"
            result[country] = result.get(country, 0) + 1
        return dict(sorted(result.items(), key=lambda x: x[1], reverse=True))

    def monthly_trend(self, records: list[SaleRecord]) -> list[dict]:
        months: dict[str, dict] = {}
        for r in records:
            if not r.sale_date or len(r.sale_date) < 7:
                continue
            month_key = r.sale_date[:7]  # YYYY-MM
            if month_key not in months:
                months[month_key] = {"month": month_key, "sale_count": 0, "total_net": Decimal("0.00")}
            months[month_key]["sale_count"] += 1
            months[month_key]["total_net"] += r.net_amount
        return sorted(
            [{"month": k, "sale_count": v["sale_count"],
              "total_net": str(v["total_net"].quantize(Decimal("0.01")))}
             for k, v in months.items()],
            key=lambda x: x["month"],
        )

    def top_products(self, records: list[SaleRecord], n: int = 5) -> list[dict]:
        return self.by_product(records)[:n]

    def calculate_net_profit(self, records: list[SaleRecord], expenses: list[Expense]) -> dict:
        summary = self.revenue_summary(records)
        total_expenses = sum(Decimal(e.amount) for e in expenses)
        net_revenue = Decimal(summary["total_net_revenue"])
        net_profit = net_revenue - total_expenses
        margin = (net_profit / net_revenue * 100) if net_revenue > 0 else Decimal("0.00")
        return {
            "net_revenue": str(net_revenue),
            "total_expenses": str(total_expenses.quantize(Decimal("0.01"))),
            "net_profit": str(net_profit.quantize(Decimal("0.01"))),
            "profit_margin_pct": str(margin.quantize(Decimal("0.01"))),
        }

    def break_even_analysis(self, fixed_costs_monthly: str, avg_sale_net: str) -> dict:
        fixed = Decimal(fixed_costs_monthly)
        avg_net = Decimal(avg_sale_net)
        if avg_net <= 0:
            return {"break_even_sales": None, "error": "Average net sale must be greater than 0"}
        break_even = (fixed / avg_net).quantize(Decimal("1"), rounding=ROUND_CEILING)
        return {
            "fixed_costs_monthly": str(fixed),
            "avg_net_per_sale": str(avg_net),
            "break_even_sales_per_month": int(break_even),
        }


# ─────────────────────────────────────────────────────────────────── #
# DATA STORE
# ─────────────────────────────────────────────────────────────────── #

class DashboardStore:
    """Persistent local-first storage for dashboard data."""

    def __init__(self, data_path: str):
        self._path = Path(data_path)
        self._path.mkdir(parents=True, exist_ok=True)
        self._data_file = self._path / "dashboard_data.json"
        self._data = self._load()

    def _load(self) -> dict:
        if self._data_file.exists():
            try:
                return json.loads(self._data_file.read_text())
            except Exception:
                pass
        return {"sales": [], "expenses": [], "products": []}

    def _save(self):
        self._data_file.write_text(json.dumps(self._data, indent=2))

    def add_sales(self, records: list[SaleRecord]):
        existing_ids = {s["id"] for s in self._data["sales"]}
        for r in records:
            if r.id not in existing_ids:
                self._data["sales"].append(asdict(r))
        self._save()

    def get_sales(self) -> list[SaleRecord]:
        return [SaleRecord(**s) for s in self._data["sales"]]

    def add_expense(self, expense: Expense):
        self._data["expenses"].append(asdict(expense))
        self._save()

    def get_expenses(self) -> list[Expense]:
        return [Expense(**e) for e in self._data["expenses"]]

    def clear_sales(self):
        self._data["sales"] = []
        self._save()


# Copyright © 2026 Devin B. Royal. All Rights Reserved.
