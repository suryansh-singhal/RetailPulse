"""Database connectivity, schema constraints and SQL-vs-pandas reconciliation.

These need a running PostgreSQL with the data loaded (python main.py load-db) and are
skipped otherwise. They reconcile the *database* against the *processed CSVs*, which
proves the load is lossless, and the SQL against independent pandas calculations.
"""
import pandas as pd
import pytest

from src.analytics import kpis
from src.analytics.data_access import completed
from src.analytics.rfm import compute_rfm, summarize_segments
from src.analytics.sql_runner import QUERY_DIR, list_queries, parse_header, run_query
from src.config import db_settings, get_path
from src.database.connection import Database, DatabaseError

pytestmark = pytest.mark.db


def q(db, number: int) -> pd.DataFrame:
    path = next(QUERY_DIR.glob(f"q{number:02d}_*.sql"))
    return run_query(db, path)


# ------------------------- connectivity & schema ---------------------------- #
def test_connection_and_credentials_from_environment(db, monkeypatch):
    assert db.is_available()
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    monkeypatch.setattr("src.config.load_dotenv", None)               # do not re-read .env
    with pytest.raises(RuntimeError):
        db_settings()                                                  # never falls back to a default password


def test_bad_sql_raises_database_error(db):
    with pytest.raises(DatabaseError):
        db.query("SELECT * FROM table_that_does_not_exist")


def test_tables_row_counts_match_processed_csvs(db):
    for table in ["dim_date", "dim_customer", "dim_product", "dim_region", "fact_sales"]:
        n_db = int(db.query(f"SELECT COUNT(*) AS n FROM {table}")["n"].iat[0])
        assert n_db == len(pd.read_csv(get_path("processed_dir") / f"{table}.csv")), table


def test_keys_indexes_and_constraints_exist(db):
    pk = db.query("SELECT table_name FROM information_schema.table_constraints WHERE constraint_type='PRIMARY KEY' AND table_schema='public'")
    assert {"fact_sales", "dim_date", "dim_customer", "dim_product", "dim_region"} <= set(pk["table_name"])
    fk = db.query("SELECT COUNT(*) AS n FROM information_schema.table_constraints WHERE constraint_type='FOREIGN KEY' AND table_name='fact_sales'")
    assert fk["n"].iat[0] == 4
    idx = db.query("SELECT indexname FROM pg_indexes WHERE tablename='fact_sales'")
    assert {"idx_fact_date", "idx_fact_customer", "idx_fact_product", "idx_fact_region"} <= set(idx["indexname"])


@pytest.mark.parametrize("bad_row, constraint", [
    ("(999999, 'X', 1, 20240101, 1, 1, 1, -1, 10, 0, 10, 5, 5, 'UPI', 'Completed', false)", "quantity"),
    ("(999999, 'X', 1, 20240101, 1, 1, 1, 1, 10, 2, 10, 5, 5, 'UPI', 'Completed', false)", "discount"),
    ("(999999, 'X', 1, 20240101, 1, 1, 1, 1, 10, 0, 99, 5, 5, 'UPI', 'Completed', false)", "sales formula"),
    ("(999999, 'X', 1, 20240101, 1, 1, 1, 1, 10, 0, 10, 5, 5, 'Bitcoin', 'Completed', false)", "payment method"),
    ("(999999, 'X', 1, 20240101, 777777, 1, 1, 1, 10, 0, 10, 5, 5, 'UPI', 'Completed', false)", "foreign key"),
])
def test_constraints_reject_bad_rows(db, bad_row, constraint):
    sql = ("INSERT INTO fact_sales (sales_key, order_id, order_line_no, date_key, customer_key, product_key, region_key,"
           " quantity, unit_price, discount, sales, cost, profit, payment_method, order_status, is_outlier) VALUES " + bad_row)
    # psql runs each -c in its own transaction, so a rejected insert leaves no residue
    with pytest.raises(DatabaseError):
        db.query(sql + " RETURNING 1")


# ------------------------- query library ------------------------------------ #
def test_at_least_20_documented_queries():
    files = list_queries()
    assert len(files) >= 20
    for f in files:
        h = parse_header(f.read_text(encoding="utf-8"))
        assert h["id"] and h["title"] and h.get("business question") and h.get("why it matters") and h.get("techniques"), f.name


def test_every_query_runs_and_returns_rows(db):
    for path in list_queries():
        df = run_query(db, path)
        assert len(df) > 0, path.name


def test_sql_features_demonstrated():
    text = " ".join(p.read_text(encoding="utf-8").upper() for p in list_queries())
    for feature in ["WITH ", "OVER (", "LAG(", "NTILE(", "RANK()", "CASE WHEN", "ROLLUP", "GROUPING SETS", "DATE_TRUNC",
                    "PERCENTILE_CONT", "FILTER (WHERE", "ROWS BETWEEN", "UNION ALL", "JOIN"]:
        assert feature in text, feature


# ------------------------- SQL == pandas ------------------------------------ #
def test_q01_kpis_match_pandas(db, project_sales_flat):
    sql = q(db, 1).iloc[0]
    k = kpis.kpi_summary(completed(project_sales_flat))
    assert sql["total_revenue"] == pytest.approx(k["revenue"], abs=1)
    assert sql["total_profit"] == pytest.approx(k["profit"], abs=1)
    assert sql["total_orders"] == k["orders"] and sql["total_customers"] == k["customers"] and sql["units_sold"] == k["units"]
    assert sql["avg_order_value"] == pytest.approx(k["aov"], abs=0.01)


def test_q02_to_q04_trends_match_pandas(db, project_sales_flat):
    t = kpis.monthly_trend(completed(project_sales_flat))
    detail = q(db, 2)
    monthly = detail[detail["period"].str.match(r"^\d{4}-\d{2}$")]
    assert monthly["revenue"].tolist() == pytest.approx(t["revenue"].round(2).tolist(), abs=0.01)
    grand = detail[detail["period"] == "ALL YEARS"]["revenue"].iat[0]
    assert grand == pytest.approx(t["revenue"].sum(), abs=1)
    mom = q(db, 3)["mom_growth_pct"].dropna()
    assert mom.tolist() == pytest.approx(t["mom_growth_pct"].dropna().round(2).tolist(), abs=0.01)
    yoy = q(db, 4).dropna(subset=["yoy_growth_pct"])
    expected = 100 * (t["revenue"] / t["revenue"].shift(12) - 1).dropna()
    assert yoy["yoy_growth_pct"].tolist() == pytest.approx(expected.round(2).tolist(), abs=0.01)


def test_q05_q06_top_products_match_pandas(db, project_sales_flat):
    c = completed(project_sales_flat)
    by = c.groupby("product_id")[["sales", "profit"]].sum()
    assert set(q(db, 5)["product_id"]) == set(by["sales"].nlargest(10).index)
    assert set(q(db, 6)["product_id"]) == set(by["profit"].nlargest(10).index)


def test_q10_repeat_rate_and_q13_running_total(db, project_sales_flat):
    c = completed(project_sales_flat)
    orders = c.groupby("customer_key")["order_id"].nunique()
    overall = q(db, 10).query("acquisition_year == 'ALL'").iloc[0]
    assert overall["repeat_rate_pct"] == pytest.approx(100 * (orders >= 2).mean(), abs=0.01)
    run = q(db, 13)
    assert run["running_total_all_time"].iat[-1] == pytest.approx(c["sales"].sum(), abs=1)
    last_year = run[run["year"] == run["year"].max()]
    assert last_year["year_to_date"].iat[-1] == pytest.approx(last_year["revenue"].sum(), abs=1)


def test_q12_rfm_sql_equals_python(db, project_sales_flat):
    sql = q(db, 12).set_index("segment")
    py = summarize_segments(compute_rfm(completed(project_sales_flat))).set_index("segment")
    assert set(sql.index) == set(py.index)
    for seg in py.index:
        assert sql.loc[seg, "customers"] == py.loc[seg, "customers"], seg
        assert sql.loc[seg, "revenue"] == pytest.approx(py.loc[seg, "revenue"], abs=0.5), seg


def test_q16_q17_q18_internal_consistency(db, project_sales_flat):
    disc = q(db, 16)
    overall = disc[disc["category"] == "ALL CATEGORIES"]
    c = completed(project_sales_flat)
    assert overall["revenue"].sum() == pytest.approx(c["sales"].sum(), abs=1)
    assert overall.sort_values("discount_band")["margin_pct"].iat[0] > overall["margin_pct"].iat[-1]   # deeper discount, lower margin
    cohort = q(db, 17)
    assert (cohort[cohort["quarters_since_first"] == 0]["retention_pct"] == 100).all()
    abc = q(db, 18)
    assert abc["pct_of_revenue"].sum() == pytest.approx(100, abs=0.2) and abc["customers"].sum() == c["customer_key"].nunique()


def test_q22_status_mix_matches_pandas(db, project_sales_flat):
    row = q(db, 22).query("category == 'ALL CATEGORIES'").iloc[0]
    assert row["order_lines"] == len(project_sales_flat)
    assert row["returned_lines"] == (project_sales_flat["order_status"] == "Returned").sum()
