"""Post-transformation data validation (the quality gate before loading)."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.utils.logger import get_logger

log = get_logger("validation")


class DataValidationError(RuntimeError):
    """Raised when a blocking data-quality check fails."""


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


def _check(name: str, passed: bool, detail: str = "") -> CheckResult:
    (log.info if passed else log.error)("check %-34s %s %s", name, "PASS" if passed else "FAIL", detail)
    return CheckResult(name, bool(passed), detail)


def validate_star_schema(tables: dict[str, pd.DataFrame], tolerance: float = 0.05) -> list[CheckResult]:
    """Run integrity and business-rule checks on the star-schema tables."""
    fact = tables["fact_sales"]
    results: list[CheckResult] = []

    results.append(_check("fact_not_empty", len(fact) > 0, f"{len(fact)} rows"))

    pk_cols = {"dim_date": "date_key", "dim_customer": "customer_key", "dim_product": "product_key",
               "dim_region": "region_key", "fact_sales": "sales_key"}
    for table, pk in pk_cols.items():
        dup = int(tables[table][pk].duplicated().sum())
        nulls = int(tables[table][pk].isna().sum())
        results.append(_check(f"pk_unique_{table}", dup == 0 and nulls == 0, f"dups={dup} nulls={nulls}"))

    fks = {"date_key": "dim_date", "customer_key": "dim_customer",
           "product_key": "dim_product", "region_key": "dim_region"}
    for fk, table in fks.items():
        orphans = int((~fact[fk].isin(tables[table][fk])).sum())
        results.append(_check(f"fk_integrity_{fk}", orphans == 0, f"orphans={orphans}"))

    dup_lines = int(fact.duplicated(["order_id", "product_key"]).sum())
    results.append(_check("unique_order_product", dup_lines == 0, f"dups={dup_lines}"))

    results.append(_check("positive_quantity_price", bool(((fact["quantity"] > 0) & (fact["unit_price"] > 0)).all())))
    results.append(_check("discount_in_range", bool(fact["discount"].between(0, 1).all())))

    expected_sales = fact["quantity"] * fact["unit_price"] * (1 - fact["discount"])
    results.append(_check("sales_formula", bool(((fact["sales"] - expected_sales).abs() <= tolerance).all())))
    results.append(_check("profit_formula", bool((((fact["sales"] - fact["cost"]) - fact["profit"]).abs() <= tolerance).all())))
    results.append(_check("no_nulls_in_fact", int(fact.isna().sum().sum()) == 0))
    return results


def assert_valid(results: list[CheckResult]) -> None:
    """Raise :class:`DataValidationError` listing every failed check."""
    failed = [r for r in results if not r.passed]
    if failed:
        raise DataValidationError("; ".join(f"{r.name} ({r.detail})" for r in failed))
