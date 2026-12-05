"""ETL pipeline, feature engineering, star schema and validation tests."""
import json

import numpy as np
import pandas as pd
import pytest

from src.etl import read_raw, run_etl
from src.ingestion.generate_dataset import RAW_COLUMNS, generate_dataset
from src.preprocessing.features import DISCOUNT_BANDS, add_features, discount_band
from src.preprocessing.star_schema import build_star_schema
from src.preprocessing.validation import DataValidationError, assert_valid, validate_star_schema

TABLES = ["dim_date", "dim_customer", "dim_product", "dim_region", "fact_sales"]


def test_generator_is_deterministic_and_dirty(small_cfg, pipeline_outputs):
    again = generate_dataset(small_cfg, write=False)
    pd.testing.assert_frame_equal(again, pipeline_outputs["raw"])
    raw = pipeline_outputs["raw"]
    assert list(raw.columns) == RAW_COLUMNS
    assert raw.duplicated().any() and raw["Customer Name"].isna().any()        # dirt present
    assert raw["Order Date"].str.contains("/", na=False).any()                 # mixed date formats


def test_etl_writes_separate_raw_interim_processed(pipeline_outputs):
    assert (pipeline_outputs["interim"] / "cleaned_transactions.csv").exists()
    assert (pipeline_outputs["interim"] / "rejected_records.csv").exists()
    for t in TABLES + ["sales_flat"]:
        assert (pipeline_outputs["processed"] / f"{t}.csv").exists()
    report = json.loads((pipeline_outputs["root"] / "reports" / "data_quality_report.json").read_text())
    assert report["clean_rows"] == pipeline_outputs["summary"]["clean_rows"]
    assert all(report["validation"].values())


def test_rejected_records_have_reasons(pipeline_outputs):
    rej = pd.read_csv(pipeline_outputs["interim"] / "rejected_records.csv")
    assert len(rej) > 0 and rej["reject_reason"].notna().all()


def test_etl_is_idempotent(pipeline_outputs, small_cfg, tmp_path):
    second = run_etl(small_cfg, pipeline_outputs["raw_path"], tmp_path / "i", tmp_path / "p", tmp_path / "r")
    first = pipeline_outputs["summary"]
    assert second["table_rows"] == first["table_rows"] and second["clean_rows"] == first["clean_rows"]
    a = pd.read_csv(pipeline_outputs["processed"] / "fact_sales.csv")
    b = pd.read_csv(tmp_path / "p" / "fact_sales.csv")
    pd.testing.assert_frame_equal(a, b)


def test_missing_raw_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_raw(tmp_path / "nope.csv")


def test_bad_raw_schema_stops_pipeline(small_cfg, tmp_path):
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"x": [1]}).to_csv(bad, index=False)
    with pytest.raises(ValueError):
        run_etl(small_cfg, bad, tmp_path / "i", tmp_path / "p", tmp_path / "r")


def test_cleaned_data_quality(pipeline_outputs):
    f = pd.read_csv(pipeline_outputs["processed"] / "fact_sales.csv")
    assert f.isna().sum().sum() == 0
    assert (f["quantity"] > 0).all() and f["discount"].between(0, 1).all()
    assert set(f["order_status"]) <= {"Completed", "Returned", "Cancelled"}
    assert np.allclose(f["sales"], (f["quantity"] * f["unit_price"] * (1 - f["discount"])).round(2), atol=0.011)
    assert np.allclose(f["profit"], f["sales"] - f["cost"], atol=0.011)


def test_discount_band_edges():
    out = discount_band(pd.Series([0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.31, 0.5]))
    assert list(out) == ["No discount", "1-10%", "1-10%", "11-20%", "11-20%", "21-30%", "21-30%", "Over 30%", "Over 30%"]
    assert set(out) <= set(DISCOUNT_BANDS)


def test_add_features_values():
    df = pd.DataFrame({"order_date": pd.to_datetime(["2024-11-02", "2024-03-09"]), "quantity": [2, 1],
                       "cost": [100.0, 50.0], "sales": [150.0, 40.0], "profit": [50.0, -10.0],
                       "discount": [0.0, 0.4], "order_status": ["Completed", "Returned"]})
    out = add_features(df)
    assert out["is_festive_season"].tolist() == [True, False]
    assert out["is_weekend"].tolist() == [True, True]
    assert out["unit_cost"].tolist() == [50.0, 50.0]
    assert out["profit_margin"].round(4).tolist() == [0.3333, -0.25]
    assert out["is_loss_making"].tolist() == [False, True] and out["is_revenue"].tolist() == [True, False]


def test_star_schema_structure(pipeline_outputs):
    t = {n: pd.read_csv(pipeline_outputs["processed"] / f"{n}.csv") for n in TABLES}
    d = t["dim_date"]
    dates = pd.to_datetime(d["full_date"])
    assert d["date_key"].is_unique
    assert dates.min().strftime("%m-%d") == "01-01" and dates.max().strftime("%m-%d") == "12-31"   # whole years
    assert dates.diff().dropna().eq(pd.Timedelta(days=1)).all()                                    # no gaps
    f = t["fact_sales"]
    assert f.groupby("order_id")["order_line_no"].max().ge(1).all()
    assert f["sales_key"].is_unique and not f.duplicated(["order_id", "product_key"]).any()


def test_validation_catches_broken_star_schema(pipeline_outputs):
    t = {n: pd.read_csv(pipeline_outputs["processed"] / f"{n}.csv") for n in TABLES}
    assert all(r.passed for r in validate_star_schema(t))
    broken = {k: v.copy() for k, v in t.items()}
    broken["fact_sales"].loc[0, "customer_key"] = 10 ** 9                 # orphan foreign key
    broken["fact_sales"].loc[1, "sales"] += 500                            # formula violation
    results = validate_star_schema(broken)
    failed = {r.name for r in results if not r.passed}
    assert {"fk_integrity_customer_key", "sales_formula"} <= failed
    with pytest.raises(DataValidationError):
        assert_valid(results)
