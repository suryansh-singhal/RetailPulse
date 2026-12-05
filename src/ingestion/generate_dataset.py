"""Synthetic Indian retail transaction generator.

Why synthetic? The classic Superstore file is US-centric, over-used in
portfolios and cannot be redistributed freely. This generator produces a
Superstore-style dataset (same columns) for an Indian omnichannel retailer,
with *deliberate, documented* business patterns so the analysis has real
signal to find:

* A fast-growing customer base (acquisition ramps up over the years) plus a strong
  Oct-Nov festive-season peak. Customers behave like small businesses/offices, so
  repeat-purchase rates are high.
* Heavy discounts (> 20 %) destroy margin, especially on Tables, Bookcases,
  Phones and Machines (high cost ratio).
* The East region declines from 2024 onwards while the West region grows.
* Customers have different purchase frequencies and some churn, so RFM
  segmentation and cohort retention are meaningful.

The raw output is then *deliberately dirtied* (mixed date formats, duplicates,
missing values, text-case drift, invalid rows, typo outliers) so the ETL
pipeline has real cleaning work to do. The patterns are inputs to the
generator; every number reported in the docs is *computed from the data*, never
hard-coded.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.config import get_path, load_config
from src.utils.logger import get_logger

log = get_logger("generator")

RAW_COLUMNS = [
    "Order ID", "Order Date", "Customer ID", "Customer Name", "Product ID",
    "Product Name", "Category", "Subcategory", "Quantity", "Unit Price",
    "Sales", "Discount", "Cost", "Profit", "Region", "State", "City",
    "Payment Method", "Order Status",
]


@dataclass(frozen=True)
class SubcategorySpec:
    category: str
    subcategory: str
    code: str
    price_lo: float
    price_hi: float
    cost_ratio: float      # unit cost as a share of list price
    popularity: float      # relative share of order lines
    n_products: int
    max_qty: int
    discount_heavy: float = 0.0  # extra probability mass on deep discounts


SUBCATEGORIES = [
    SubcategorySpec("Furniture", "Chairs", "CH", 2500, 18000, 0.70, 5, 8, 4),
    SubcategorySpec("Furniture", "Tables", "TA", 4000, 30000, 0.84, 3, 6, 3, 0.15),
    SubcategorySpec("Furniture", "Bookcases", "BO", 3000, 15000, 0.82, 3, 6, 3, 0.10),
    SubcategorySpec("Furniture", "Furnishings", "FU", 300, 3000, 0.60, 6, 8, 6),
    SubcategorySpec("Office Supplies", "Binders", "BI", 80, 900, 0.55, 10, 8, 10),
    SubcategorySpec("Office Supplies", "Paper", "PA", 100, 700, 0.60, 10, 8, 12),
    SubcategorySpec("Office Supplies", "Storage", "ST", 400, 5000, 0.62, 7, 8, 6),
    SubcategorySpec("Office Supplies", "Art", "AR", 50, 600, 0.55, 6, 6, 8),
    SubcategorySpec("Office Supplies", "Appliances", "AP", 1500, 12000, 0.66, 4, 7, 3),
    SubcategorySpec("Office Supplies", "Labels", "LA", 40, 300, 0.50, 4, 5, 12),
    SubcategorySpec("Office Supplies", "Envelopes", "EN", 60, 400, 0.52, 3, 5, 12),
    SubcategorySpec("Office Supplies", "Fasteners", "FA", 30, 250, 0.50, 3, 5, 15),
    SubcategorySpec("Office Supplies", "Supplies", "SU", 150, 2500, 0.58, 5, 6, 8),
    SubcategorySpec("Technology", "Phones", "PH", 8000, 70000, 0.80, 6, 9, 3, 0.10),
    SubcategorySpec("Technology", "Accessories", "AC", 400, 6000, 0.62, 8, 9, 6),
    SubcategorySpec("Technology", "Machines", "MA", 15000, 120000, 0.78, 2, 6, 2, 0.12),
    SubcategorySpec("Technology", "Copiers", "CO", 30000, 200000, 0.60, 1, 4, 2),
]

BRANDS = ["Nexa", "Urbano", "Kraftly", "Zenix", "Pavo", "Aurelia", "Vedic",
          "Brightly", "Trident", "Oakridge", "Meridian", "Solis", "Tessera"]
SERIES = ["Pro", "Lite", "Max", "Plus", "Prime", "Classic", "Elite", "One", "Neo"]
NOUNS = {
    "Chairs": ["Ergonomic Chair", "Mesh Office Chair", "Executive Chair", "Visitor Chair"],
    "Tables": ["Work Desk", "Conference Table", "Standing Desk", "Study Table"],
    "Bookcases": ["Bookshelf", "Display Cabinet", "Wall Rack", "Library Shelf"],
    "Furnishings": ["Desk Lamp", "Wall Clock", "Photo Frame", "Floor Mat"],
    "Binders": ["Ring Binder", "Lever Arch File", "Clip Binder", "Presentation Binder"],
    "Paper": ["A4 Copier Paper", "Notebook", "Sticky Notes", "Legal Pad"],
    "Storage": ["Filing Cabinet", "Storage Box", "Desk Organizer", "Shelf Unit"],
    "Art": ["Marker Set", "Colour Pencils", "Sketch Pad", "Highlighter Pack"],
    "Appliances": ["Air Purifier", "Paper Shredder", "Water Dispenser", "Room Heater"],
    "Labels": ["Label Roll", "Address Labels", "Barcode Labels"],
    "Envelopes": ["Document Envelope", "Padded Envelope", "Window Envelope"],
    "Fasteners": ["Stapler Pins", "Paper Clips", "Rubber Bands", "Push Pins"],
    "Supplies": ["Scissors", "Tape Dispenser", "Whiteboard Kit", "Letter Opener"],
    "Phones": ["Smartphone", "Business Phone", "Conference Phone", "Tablet"],
    "Accessories": ["Wireless Mouse", "Keyboard", "USB Hub", "Headset", "Webcam"],
    "Machines": ["Laser Printer", "Label Printer", "Barcode Scanner", "Fax Machine"],
    "Copiers": ["Digital Copier", "Multifunction Copier", "Colour Copier"],
}

REGIONS = {
    "North": {"Delhi": ["New Delhi", "Dwarka"], "Uttar Pradesh": ["Lucknow", "Noida", "Kanpur"],
              "Haryana": ["Gurugram", "Faridabad"], "Punjab": ["Ludhiana", "Amritsar"]},
    "South": {"Karnataka": ["Bengaluru", "Mysuru"], "Tamil Nadu": ["Chennai", "Coimbatore"],
              "Telangana": ["Hyderabad", "Warangal"], "Kerala": ["Kochi", "Thiruvananthapuram"]},
    "West": {"Maharashtra": ["Mumbai", "Pune", "Nagpur"], "Gujarat": ["Ahmedabad", "Surat"],
             "Rajasthan": ["Jaipur", "Jodhpur"]},
    "East": {"West Bengal": ["Kolkata", "Howrah"], "Odisha": ["Bhubaneswar", "Cuttack"],
             "Bihar": ["Patna", "Gaya"]},
    "Central": {"Madhya Pradesh": ["Bhopal", "Indore"], "Chhattisgarh": ["Raipur", "Bilaspur"]},
}
REGION_WEIGHTS = {"North": 0.27, "South": 0.27, "West": 0.24, "East": 0.14, "Central": 0.08}
# Multiplier on purchase propensity by region and calendar year (documented pattern).
REGION_YEAR_TREND = {
    "East": {2022: 1.0, 2023: 1.0, 2024: 0.85, 2025: 0.65, 2026: 0.50},
    "West": {2022: 1.0, 2023: 1.05, 2024: 1.15, 2025: 1.25, 2026: 1.35},
}
SEASONALITY = {1: 0.95, 2: 0.85, 3: 0.95, 4: 0.90, 5: 0.90, 6: 0.85,
               7: 0.90, 8: 1.00, 9: 1.05, 10: 1.35, 11: 1.45, 12: 1.15}

PAYMENT_METHODS = ["UPI", "Credit Card", "Debit Card", "Net Banking", "Cash on Delivery", "Wallet"]
PAYMENT_WEIGHTS = [0.38, 0.20, 0.17, 0.08, 0.12, 0.05]

FIRST_NAMES = ["Aarav", "Vivaan", "Aditya", "Arjun", "Rohan", "Ishaan", "Kabir", "Rahul",
               "Ananya", "Diya", "Isha", "Kavya", "Meera", "Neha", "Priya", "Riya",
               "Sneha", "Tanvi", "Vikram", "Siddharth", "Pooja", "Nikhil", "Anjali", "Karan"]
LAST_NAMES = ["Sharma", "Verma", "Gupta", "Singh", "Patel", "Iyer", "Reddy", "Nair",
              "Das", "Banerjee", "Mehta", "Joshi", "Khan", "Kapoor", "Malhotra", "Chopra",
              "Rao", "Pillai", "Bose", "Shah"]

DISCOUNT_LEVELS = np.array([0.0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50])
DISCOUNT_BASE_P = np.array([0.30, 0.12, 0.15, 0.12, 0.14, 0.08, 0.06, 0.03])


def _build_products(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for spec in SUBCATEGORIES:
        used: set[str] = set()
        for i in range(1, spec.n_products + 1):
            price = float(np.exp(rng.uniform(np.log(spec.price_lo), np.log(spec.price_hi))))
            price = round(price / 10) * 10 if price > 200 else round(price / 5) * 5
            while True:
                name = f"{rng.choice(BRANDS)} {rng.choice(NOUNS[spec.subcategory])} {rng.choice(SERIES)}"
                if name not in used:
                    used.add(name)
                    break
            rows.append({
                "product_id": f"{spec.category[:3].upper()}-{spec.code}-{i:04d}",
                "product_name": name, "category": spec.category,
                "subcategory": spec.subcategory, "list_price": max(price, 20.0),
                "cost_ratio": spec.cost_ratio, "popularity": spec.popularity,
                "max_qty": spec.max_qty, "discount_heavy": spec.discount_heavy,
            })
    return pd.DataFrame(rows)


def _build_customers(rng: np.random.Generator, n: int, n_months: int) -> pd.DataFrame:
    regions = list(REGION_WEIGHTS)
    region = rng.choice(regions, size=n, p=list(REGION_WEIGHTS.values()))
    states, cities = [], []
    for r in region:
        st = rng.choice(list(REGIONS[r]))
        states.append(st)
        cities.append(rng.choice(REGIONS[r][st]))
    # Acquisition grows over time; the first quarter holds the "existing base".
    w = 1 + 0.025 * np.arange(n_months)
    w[:3] *= 4
    acq = rng.choice(n_months, size=n, p=w / w.sum())
    lifetime = np.where(rng.random(n) < 0.25, 10_000, 3 + rng.exponential(30, n)).astype(int)
    return pd.DataFrame({
        "customer_id": [f"CU-{i:05d}" for i in range(1, n + 1)],
        "customer_name": [f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}" for _ in range(n)],
        "region": region, "state": states, "city": cities,
        "acq_month": acq, "lifetime": lifetime,
        "freq": rng.gamma(1.4, 1.5, n) + 0.4,                    # orders / year
        "affinity": list(rng.dirichlet([2, 4, 2], size=n)),     # Furn / Office / Tech
    })


def _generate_clean(cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    ds = cfg["dataset"]
    months = pd.period_range(ds["start_date"], ds["end_date"], freq="M")
    n_months = len(months)
    products = _build_products(rng)
    customers = _build_customers(rng, ds["n_customers"], n_months)

    def region_mult(region: str, year: int) -> float:
        return REGION_YEAR_TREND.get(region, {}).get(year, 1.0)

    # Expected orders per customer-month -> calibrate to the order target.
    lam_grid = np.zeros((len(customers), n_months))
    for ci, c in enumerate(customers.itertuples()):
        for mi, p in enumerate(months):
            if c.acq_month <= mi < c.acq_month + c.lifetime:
                lam_grid[ci, mi] = (c.freq / 12) * SEASONALITY[p.month] * region_mult(c.region, p.year) \
                                   * (1 + 0.02 * (mi // 12))
    lam_grid *= ds["target_orders"] / lam_grid.sum()
    counts = rng.poisson(lam_grid)

    cat_index = {"Furniture": 0, "Office Supplies": 1, "Technology": 2}
    prod_cat_idx = products["category"].map(cat_index).to_numpy()
    base_pop = products["popularity"].to_numpy() / products.groupby("subcategory")["popularity"].transform("count").to_numpy()

    records = []
    order_seq = []
    for ci, c in enumerate(customers.itertuples()):
        aff = np.array(c.affinity)
        p_prod = base_pop * aff[prod_cat_idx]
        p_prod = p_prod / p_prod.sum()
        for mi in np.nonzero(counts[ci])[0]:
            period = months[mi]
            for _ in range(counts[ci, mi]):
                day = int(rng.integers(1, period.days_in_month + 1))
                order_date = pd.Timestamp(period.year, period.month, day)
                order_seq.append((order_date, ci))
                n_lines = min(1 + rng.poisson(0.9), 5)
                picks = rng.choice(len(products), size=n_lines, replace=False, p=p_prod)
                status = rng.choice(["Completed", "Returned", "Cancelled"], p=[0.90, 0.06, 0.04])
                pay = rng.choice(PAYMENT_METHODS, p=PAYMENT_WEIGHTS)
                festive = period.month in (10, 11) or period.month == 1
                records.append((order_date, ci, picks, status, pay, festive))

    records.sort(key=lambda r: (r[0], r[1]))
    rows = []
    for seq, (order_date, ci, picks, status, pay, festive) in enumerate(records, start=1):
        c = customers.iloc[ci]
        order_id = f"ORD-{order_date.year}-{seq:06d}"
        years_since = (order_date - pd.Timestamp(ds["start_date"])).days / 365.25
        for pi in picks:
            p = products.iloc[pi]
            probs = DISCOUNT_BASE_P.copy()
            probs[4:] *= 1.5 if festive else 1.0           # deeper discounts in sale season
            probs[4:] += p["discount_heavy"] / 4
            probs /= probs.sum()
            discount = float(rng.choice(DISCOUNT_LEVELS, p=probs))
            price = round(p["list_price"] * (1.035 ** years_since) * rng.uniform(0.97, 1.03), 2)
            unit_cost = p["list_price"] * p["cost_ratio"] * (1.045 ** years_since) * rng.uniform(0.98, 1.02)
            qty = int(min(rng.geometric(0.30 if price < 1000 else 0.75), p["max_qty"]))
            sales = round(qty * price * (1 - discount), 2)
            cost = round(qty * unit_cost, 2)
            rows.append({
                "Order ID": order_id, "Order Date": order_date, "Customer ID": c["customer_id"],
                "Customer Name": c["customer_name"], "Product ID": p["product_id"],
                "Product Name": p["product_name"], "Category": p["category"],
                "Subcategory": p["subcategory"], "Quantity": qty, "Unit Price": price,
                "Sales": sales, "Discount": discount, "Cost": cost,
                "Profit": round(sales - cost, 2), "Region": c["region"], "State": c["state"],
                "City": c["city"], "Payment Method": pay, "Order Status": status,
            })
    return pd.DataFrame(rows, columns=RAW_COLUMNS)


def _dirty(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Apply realistic data-quality problems; returns an all-string frame."""
    df = df.copy()
    n = len(df)
    chance = lambda p: rng.random(n) < p  # noqa: E731

    # --- dates in three formats, plus a few invalid/out-of-range values
    fmt = rng.choice(["iso", "dmy_slash", "dmy_mon"], size=n, p=[0.60, 0.25, 0.15])
    dates = pd.to_datetime(df["Order Date"])
    out = dates.dt.strftime("%Y-%m-%d")
    out = out.where(fmt != "dmy_slash", dates.dt.strftime("%d/%m/%Y"))
    out = out.where(fmt != "dmy_mon", dates.dt.strftime("%d-%b-%Y"))
    bad = np.nonzero(chance(0.002))[0]
    bad_values = np.array(["N/A", "31/02/2024", "1900-01-01", "2031-05-01", ""])
    out = out.astype(object)
    out.iloc[bad] = rng.choice(bad_values, size=len(bad))
    df["Order Date"] = out

    # --- numeric columns as strings, some with thousands separators / currency symbols
    for col in ["Unit Price", "Sales", "Cost", "Profit"]:
        s = df[col].astype(float).map(lambda v: f"{v:.2f}").astype(object)
        comma = chance(0.01)
        s[comma] = df.loc[comma, col].astype(float).map(lambda v: f"{v:,.2f}")
        rupee = chance(0.004)
        s[rupee] = "₹" + s[rupee]
        df[col] = s
    df["Quantity"] = df["Quantity"].astype(int).astype(str).astype(object)
    df["Discount"] = df["Discount"].astype(float).map(lambda v: f"{v:.2f}").astype(object)
    df["Order Status"] = df["Order Status"].astype(object)

    # --- discounts expressed as percentages (e.g. "20" instead of "0.20")
    pct = chance(0.003)
    df.loc[pct, "Discount"] = (df.loc[pct, "Discount"].astype(float) * 100).round(0).astype(int).astype(str)

    # --- sales that do not reconcile with qty x price x (1 - discount)
    drift = chance(0.02)
    df.loc[drift, "Sales"] = (df.loc[drift, "Sales"].str.replace(r"[,₹]", "", regex=True).astype(float)
                              * rng.uniform(1.08, 1.4, drift.sum())).round(2).map(lambda v: f"{v:.2f}")

    # --- missing values
    for col, p in [("Customer Name", 0.010), ("City", 0.008), ("Discount", 0.006),
                   ("Payment Method", 0.008), ("Cost", 0.005), ("Sales", 0.003),
                   ("State", 0.003)]:
        df.loc[chance(p), col] = np.nan

    # --- text drift (case, whitespace, aliases)
    def drift_text(col, variants):
        m = chance(0.06)
        df.loc[m, col] = df.loc[m, col].map(lambda v: variants(v) if isinstance(v, str) else v)
    drift_text("Category", lambda v: rng.choice([v.upper(), v.lower(), f" {v} ", v + " "]))
    drift_text("Region", lambda v: rng.choice([v.upper(), v.lower(), f" {v}"]))
    drift_text("Payment Method", lambda v: rng.choice([v.upper(), v.lower(), v.replace(" ", "")]))
    drift_text("Order Status", lambda v: rng.choice([v.lower(), v.upper(), v.replace("Cancelled", "Canceled")]))
    drift_text("Product Name", lambda v: f"  {v}  ")
    drift_text("Customer ID", lambda v: v.lower())
    m = chance(0.01)
    df.loc[m & (df["State"] == "Tamil Nadu"), "State"] = "Tamilnadu"
    df.loc[m & (df["State"] == "Odisha"), "State"] = "Orissa"

    # --- invalid transactions and typo outliers
    q = chance(0.003)
    df.loc[q, "Quantity"] = rng.choice(["0", "-1", "-3"], size=q.sum())
    p_ = chance(0.001)
    df.loc[p_, "Unit Price"] = "-" + df.loc[p_, "Unit Price"].str.lstrip("-₹")
    o = chance(0.0015)
    df.loc[o, "Quantity"] = (df.loc[o, "Quantity"].astype(int).abs() * 100).astype(str)

    # --- exact duplicate rows (re-sent records)
    dups = df.sample(frac=0.02, random_state=int(rng.integers(0, 1_000_000)))
    df = pd.concat([df, dups], ignore_index=True)
    return df.sample(frac=1.0, random_state=7).reset_index(drop=True)


def generate_dataset(config: dict | None = None, write: bool = True) -> pd.DataFrame:
    """Generate the raw (dirty) dataset and optionally write it to data/raw."""
    cfg = config or load_config()
    rng = np.random.default_rng(cfg["dataset"]["seed"])
    clean = _generate_clean(cfg, rng)
    log.info("Generated %d clean line items across %d orders", len(clean), clean["Order ID"].nunique())
    raw = _dirty(clean, rng)
    log.info("After dirt injection: %d raw rows", len(raw))
    if write:
        path = get_path("raw_file", cfg)
        path.parent.mkdir(parents=True, exist_ok=True)
        raw.to_csv(path, index=False)
        log.info("Wrote raw dataset to %s", path)
    return raw


if __name__ == "__main__":
    generate_dataset()
