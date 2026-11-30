"""Deterministic farm economics. All arithmetic for financial reporting lives here,
never in the LLM.

Formulas (as specified):
    Total Cost        = sum of recorded (actual) expenses
    Gross Revenue     = sum(actual sale quantity x actual selling price)
    Net Profit        = Gross Revenue - Total Cost
    Profit per Acre   = Net Profit / Area (acres)
    Break-even Price  = Total Cost / Actual Sale Quantity
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from app.domain.units import UnitError, convert_mass, to_acres, to_hectares

COST_BUCKETS = {
    "input": {"seed", "fertilizer", "pesticide"},
    "labour": {"labour"},
    "irrigation": {"irrigation"},
    "machinery": {"machinery"},
    "transport": {"transport"},
    "storage": {"storage"},
}


@dataclass
class ExpenseLine:
    category: str
    amount: float
    kind: str = "actual"  # actual | planned


@dataclass
class SaleLine:
    quantity: float
    unit: str
    price_per_unit: float  # price per ``unit``


@dataclass
class HarvestLine:
    quantity: float
    unit: str


@dataclass
class EconomicsInput:
    area: float | None
    area_unit: str | None
    expenses: list[ExpenseLine] = field(default_factory=list)
    sales: list[SaleLine] = field(default_factory=list)
    harvests: list[HarvestLine] = field(default_factory=list)
    estimated_yield: float | None = None
    estimated_yield_unit: str | None = None
    expected_price_per_unit: float | None = None
    expected_price_unit: str | None = None
    report_unit: str = "quintal"


def _round(v: float | None, nd: int = 2) -> float | None:
    return None if v is None else round(v, nd)


def _safe_div(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def bucket_for(category: str) -> str:
    for bucket, cats in COST_BUCKETS.items():
        if category in cats:
            return bucket
    return "other"


def calculate(data: EconomicsInput) -> dict:
    """Return a fully separated actual-vs-estimated economics summary.

    Values that cannot be computed are returned as ``None`` together with a reason in
    ``missing`` so the UI can display "Not available" rather than an invented zero.
    """
    missing: list[str] = []
    warnings: list[str] = []
    ru = data.report_unit

    actual = [e for e in data.expenses if e.kind == "actual"]
    planned = [e for e in data.expenses if e.kind == "planned"]

    by_category: dict[str, float] = {}
    by_bucket: dict[str, float] = {k: 0.0 for k in [*COST_BUCKETS, "other"]}
    for e in actual:
        by_category[e.category] = by_category.get(e.category, 0.0) + float(e.amount)
        by_bucket[bucket_for(e.category)] += float(e.amount)
    total_cost = sum(float(e.amount) for e in actual)
    planned_cost = sum(float(e.amount) for e in planned) if planned else None
    if not actual:
        missing.append("No actual expenses recorded; total cost is 0 only because nothing has been recorded.")

    # Revenue from actual sales
    sale_qty = 0.0
    gross_revenue = 0.0
    for s in data.sales:
        try:
            qty_ru = convert_mass(s.quantity, s.unit, ru)
        except UnitError:
            warnings.append(f"Sale in unsupported unit '{s.unit}' was skipped.")
            continue
        sale_qty += qty_ru
        gross_revenue += float(s.quantity) * float(s.price_per_unit)
    has_sales = bool(data.sales)
    if not has_sales:
        missing.append("No actual sales recorded; revenue, net profit and break-even price are not available.")

    harvest_qty = None
    if data.harvests:
        harvest_qty = 0.0
        for h in data.harvests:
            try:
                harvest_qty += convert_mass(h.quantity, h.unit, ru)
            except UnitError:
                warnings.append(f"Harvest in unsupported unit '{h.unit}' was skipped.")
    else:
        missing.append("No harvest recorded; actual yield is not available.")

    area_acres = area_ha = None
    if data.area and data.area_unit:
        try:
            area_acres = to_acres(data.area, data.area_unit)
            area_ha = to_hectares(data.area, data.area_unit)
        except UnitError:
            warnings.append(f"Unsupported area unit '{data.area_unit}'.")
    else:
        missing.append("Area not provided; per-acre figures are not available.")

    net_profit = (gross_revenue - total_cost) if has_sales else None
    average_price = _safe_div(gross_revenue, sale_qty) if has_sales else None
    break_even = _safe_div(total_cost, sale_qty) if has_sales else None

    # Estimates (clearly separated)
    est_yield = expected_revenue = None
    if data.estimated_yield is not None and data.estimated_yield_unit:
        try:
            est_yield = convert_mass(data.estimated_yield, data.estimated_yield_unit, ru)
        except UnitError:
            warnings.append("Estimated yield unit is unsupported.")
    if est_yield is not None and data.expected_price_per_unit is not None and data.expected_price_unit:
        try:
            price_ru = data.expected_price_per_unit * convert_mass(1, ru, data.expected_price_unit)
            expected_revenue = est_yield * price_ru
        except UnitError:
            warnings.append("Expected price unit is unsupported.")

    return {
        "report_unit": ru,
        "actual": {
            "total_cost": _round(total_cost),
            "cost_by_category": {k: _round(v) for k, v in sorted(by_category.items())},
            "cost_by_bucket": {k: _round(v) for k, v in by_bucket.items()},
            "harvested_quantity": _round(harvest_qty, 3),
            "sold_quantity": _round(sale_qty, 3) if has_sales else None,
            "gross_revenue": _round(gross_revenue) if has_sales else None,
            "average_selling_price": _round(average_price),
            "net_profit": _round(net_profit),
            "profit_per_acre": _round(_safe_div(net_profit, area_acres)),
            "profit_per_hectare": _round(_safe_div(net_profit, area_ha)),
            "break_even_price": _round(break_even),
            "yield_per_acre": _round(_safe_div(harvest_qty, area_acres), 3),
        },
        "estimated": {
            "planned_cost": _round(planned_cost),
            "estimated_yield": _round(est_yield, 3),
            "expected_revenue": _round(expected_revenue),
            "expected_profit": _round(expected_revenue - planned_cost)
            if expected_revenue is not None and planned_cost is not None
            else None,
        },
        "comparison": {
            "cost_variance": _round(total_cost - planned_cost) if planned_cost is not None and actual else None,
            "yield_variance": _round(harvest_qty - est_yield, 3)
            if harvest_qty is not None and est_yield is not None
            else None,
            "revenue_variance": _round(gross_revenue - expected_revenue)
            if has_sales and expected_revenue is not None
            else None,
        },
        "area": {"value": data.area, "unit": data.area_unit, "acres": _round(area_acres, 4)},
        "missing": missing,
        "warnings": warnings,
        "labels": {
            "actual": "Calculated from records you entered.",
            "estimated": "Estimates you entered; not actual financial records.",
        },
    }


def simple_calculator(
    expenses: Iterable[float], sale_quantity: float | None, sale_price: float | None, area_acres: float | None
) -> dict:
    """Stateless calculator used by POST /api/economics/calculate when no crop cycle is selected."""
    total_cost = float(sum(expenses))
    revenue = None if sale_quantity is None or sale_price is None else float(sale_quantity) * float(sale_price)
    net = None if revenue is None else revenue - total_cost
    return {
        "total_cost": _round(total_cost),
        "gross_revenue": _round(revenue),
        "net_profit": _round(net),
        "profit_per_acre": _round(_safe_div(net, area_acres)),
        "break_even_price": _round(_safe_div(total_cost, sale_quantity)),
    }
