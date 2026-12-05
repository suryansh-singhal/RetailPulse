"""RetailPulse command-line entry point.

Usage:
    python main.py generate     # create the synthetic raw dataset
    python main.py etl          # clean + build star schema (CSV outputs)
    python main.py load-db      # create PostgreSQL schema and load tables
    python main.py analyze      # charts, forecast, insights, reports
    python main.py all          # generate -> etl -> load-db (if reachable) -> analyze
"""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from src.config import get_path, load_config
from src.utils.logger import get_logger

log = get_logger("main", log_file=get_path("log_file"))


def cmd_generate(_args) -> None:
    from src.ingestion.generate_dataset import generate_dataset
    generate_dataset()


def cmd_etl(_args) -> None:
    from src.etl import run_etl
    summary = run_etl()
    log.info("Rows by table: %s", summary["table_rows"])


def cmd_load_db(_args) -> None:
    from src.database.connection import Database, DatabaseError
    from src.database.loader import rebuild_database
    db = Database()
    if not db.is_available():
        raise DatabaseError("Cannot reach PostgreSQL. Check DB_* variables in .env and that the server is running.")
    processed = get_path("processed_dir")
    expected = {t: len(pd.read_csv(processed / f"{t}.csv"))
                for t in ["dim_date", "dim_region", "dim_customer", "dim_product", "fact_sales"]}
    counts = rebuild_database(db, expected)
    log.info("Database loaded and verified: %s", counts)


def cmd_analyze(args) -> None:
    from src.analytics import eda, reporting
    from src.analytics.data_access import load_sales_flat, monthly_revenue
    from src.analytics.insights import build_insights
    from src.forecasting.evaluate import make_forecast

    cfg = load_config()
    df = load_sales_flat(args.source)
    fcfg = cfg["forecasting"]
    forecast = make_forecast(monthly_revenue(df), fcfg["horizon_months"], fcfg["min_train_months"], fcfg["confidence_level"])
    log.info("Best forecasting model: %s", forecast["best_model"])
    charts = eda.generate_all(df, get_path("visualizations_dir"), forecast)
    log.info("Saved %d charts", len(charts))
    insights, kpis = build_insights(df)
    docs, reports = get_path("docs_dir"), get_path("reports_dir")
    reporting.write_business_insights(docs / "business_insights.md", df, insights, kpis, forecast)
    reporting.write_sql_catalog(docs / "sql_query_catalog.md")
    reporting.write_report_csvs(reports, df, forecast, insights)
    log.info("Reports written to %s and %s", docs, reports)


def cmd_all(args) -> None:
    from src.database.connection import Database
    cmd_generate(args)
    cmd_etl(args)
    try:
        if Database().is_available():
            cmd_load_db(args)
        else:
            log.warning("PostgreSQL not reachable - skipping load-db (analytics will use the CSV outputs)")
    except Exception as exc:  # noqa: BLE001
        log.warning("Skipping database load: %s", exc)
    cmd_analyze(args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RetailPulse pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn in [("generate", cmd_generate), ("etl", cmd_etl), ("load-db", cmd_load_db),
                     ("analyze", cmd_analyze), ("all", cmd_all)]:
        p = sub.add_parser(name)
        p.set_defaults(func=fn)
        if name in ("analyze", "all"):
            p.add_argument("--source", choices=["auto", "db", "csv"], default="auto")
    args = parser.parse_args(argv)
    if not hasattr(args, "source"):
        args.source = "auto"
    try:
        args.func(args)
    except Exception as exc:  # noqa: BLE001 - top-level handler: log and exit non-zero
        log.error("%s failed: %s", args.command, exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
