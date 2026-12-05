"""Unit tests for the cleaning functions (small hand-made inputs with known answers)."""
import numpy as np
import pandas as pd
import pytest

from src.preprocessing import cleaning as c


def s(values):
    return pd.Series(values, dtype="string")


def test_parse_dates_handles_three_formats_and_invalid():
    out = c.parse_dates(s(["2024-03-05", "05/03/2024", "05-Mar-2024", "31/02/2024", "N/A", None]))
    assert list(out[:3]) == [pd.Timestamp("2024-03-05")] * 3          # day-first, all the same date
    assert out[3:].isna().all()                                         # impossible / junk -> NaT


def test_to_number_strips_symbols():
    out = c.to_number(s(["₹1,234.50", " 99 ", "-12.5", "abc", None]))
    assert out.iloc[0] == 1234.5 and out.iloc[1] == 99 and out.iloc[2] == -12.5
    assert out.iloc[3:].isna().all()


def test_normalize_discount_converts_percentages():
    out = c.normalize_discount(s(["0.2", "20", "0", "100", "150"]))
    assert out.iloc[0] == 0.2 and out.iloc[1] == 0.2 and out.iloc[2] == 0 and out.iloc[3] == 1.0
    assert out.iloc[4] == 150          # still invalid -> rejected later


def test_normalize_payment_and_status_and_state():
    pay = c.normalize_payment_method(s(["upi", "CREDITCARD", " Cash on Delivery ", None, "bitcoin"]),
                                     ["UPI", "Credit Card", "Cash on Delivery"])
    assert list(pay) == ["UPI", "Credit Card", "Cash on Delivery", "Unknown", "Unknown"]
    st = c.normalize_status(s(["completed", "CANCELED", "Cancelled", "weird"]))
    assert list(st[:3]) == ["Completed", "Cancelled", "Cancelled"] and pd.isna(st.iloc[3])
    assert list(c.normalize_state(s(["Tamilnadu", "orissa", "maharashtra"]))) == ["Tamil Nadu", "Odisha", "Maharashtra"]


def test_clean_text_collapses_whitespace_and_blanks():
    out = c.clean_text(s(["  a   b ", "", "  "]))
    assert out.iloc[0] == "a b" and out.iloc[1:].isna().all()


def test_remove_duplicates():
    df = pd.DataFrame({"order_id": ["A", "A", "B", "B"], "product_id": ["P", "P", "P", "P"], "v": [1, 1, 2, 3]})
    exact, n = c.remove_exact_duplicates(df)
    assert n == 1 and len(exact) == 3
    keyed, n2 = c.remove_key_duplicates(exact)
    assert n2 == 1 and len(keyed) == 2


def _base_row(**over):
    row = dict(order_id="O1", customer_id="C1", product_id="P1", order_date=pd.Timestamp("2024-05-01"),
               quantity=2.0, unit_price=100.0, discount=0.1, sales=180.0, cost=120.0, profit=60.0,
               order_status="Completed")
    row.update(over)
    return row


def test_recompute_financials_fixes_bad_sales_and_profit():
    df = pd.DataFrame([_base_row(sales=250.0, profit=999.0), _base_row()])
    out, n = c.recompute_financials(df, tolerance=1.0)
    assert n == 1
    assert out["sales"].tolist() == [180.0, 180.0] and out["profit"].tolist() == [60.0, 60.0]


def test_split_invalid_assigns_reason(cfg):
    df = pd.DataFrame([
        _base_row(),
        _base_row(order_id="O2", quantity=0.0),
        _base_row(order_id="O3", quantity=500.0),
        _base_row(order_id="O4", unit_price=-5.0),
        _base_row(order_id="O5", order_date=pd.NaT),
        _base_row(order_id="O6", discount=1.5),
        _base_row(order_id="O7", order_status="Weird"),
    ])
    valid, rejected = c.split_invalid(df, cfg)
    assert list(valid["order_id"]) == ["O1"]
    reasons = dict(zip(rejected["order_id"], rejected["reject_reason"]))
    assert reasons == {"O2": "non_positive_quantity", "O3": "extreme_quantity", "O4": "non_positive_price",
                       "O5": "invalid_date", "O6": "invalid_discount", "O7": "invalid_status"}


def test_fill_missing_values_uses_customer_and_sales_logic():
    df = pd.DataFrame({
        "customer_id": ["C1", "C1", "C2"], "customer_name": ["Asha", pd.NA, pd.NA],
        "state": ["Delhi", pd.NA, "Kerala"], "city": ["New Delhi", pd.NA, "Kochi"], "region": ["North", "North", "South"],
        "product_id": ["P1", "P1", "P2"], "product_name": ["Pen", pd.NA, "Ink"], "category": ["Office", "Office", "Office"],
        "subcategory": ["Paper", "Paper", "Paper"],
        "quantity": [2.0, 2.0, 1.0], "unit_price": [100.0, 100.0, 50.0],
        "discount": [0.1, np.nan, 0.0], "sales": [180.0, 160.0, np.nan], "cost": [100.0, np.nan, 30.0], "profit": [80.0, 60.0, 20.0],
    })
    out, filled = c.fill_missing_values(df)
    assert out.loc[1, "customer_name"] == "Asha" and out.loc[1, "city"] == "New Delhi" and out.loc[1, "product_name"] == "Pen"
    assert out.loc[2, "customer_name"] == "Unknown"                    # unrecoverable -> explicit Unknown
    assert out.loc[1, "discount"] == pytest.approx(0.2)                # implied by 160 / (2 x 100)
    assert out.loc[2, "sales"] == pytest.approx(50.0)                  # qty x price x (1 - 0)
    assert out.loc[1, "cost"] == pytest.approx(100.0)                  # sales - profit
    assert filled["discount_implied"] == 1


def test_flag_outliers_flags_not_removes():
    df = pd.DataFrame({"subcategory": ["A"] * 20, "sales": [10.0] * 19 + [10_000.0]})
    out = c.flag_outliers(df, multiplier=3.0)
    assert len(out) == 20 and out["is_outlier"].sum() == 1 and out["is_outlier"].iloc[-1]


def test_schema_validation_rejects_bad_input():
    with pytest.raises(c.SchemaError):
        c.validate_raw_schema(pd.DataFrame({"Order ID": ["1"]}))
    with pytest.raises(c.SchemaError):
        c.validate_raw_schema(pd.DataFrame(columns=c.REQUIRED_RAW_COLUMNS))


def test_clean_transactions_end_to_end_accounting(pipeline_outputs, small_cfg):
    steps = pipeline_outputs["summary"]["cleaning_steps"]
    raw = steps["raw_rows"]
    assert raw - steps["exact_duplicates_removed"] - pipeline_outputs["summary"]["rejected_rows"] \
        - steps["key_duplicates_removed"] == steps["clean_rows"]
    assert steps["exact_duplicates_removed"] > 0 and steps["financial_mismatch_recomputed"] > 0
