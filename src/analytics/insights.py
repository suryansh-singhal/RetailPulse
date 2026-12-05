"""Data-driven business insights and recommendations.

Every sentence is assembled from numbers computed here from the sales table -
nothing is hard-coded. Re-run the pipeline on new data and the narrative changes.
Assumptions are stated next to each estimate.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.analytics.data_access import completed
from src.analytics.rfm import compute_rfm


@dataclass
class Insight:
    area: str
    headline: str
    evidence: str
    recommendation: str
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)


def inr(x: float) -> str:
    """Format rupees in Indian style (lakh / crore)."""
    ax = abs(x)
    sign = "-" if x < 0 else ""
    if ax >= 1e7:
        return f"{sign}₹{ax / 1e7:.2f} crore"
    if ax >= 1e5:
        return f"{sign}₹{ax / 1e5:.2f} lakh"
    return f"{sign}₹{ax:,.0f}"


def _windows(c: pd.DataFrame):
    """Latest 12 months vs the 12 months before (anchored on the last order date)."""
    end = c["order_date"].max()
    recent = c[c["order_date"] > end - pd.DateOffset(years=1)]
    prior = c[(c["order_date"] > end - pd.DateOffset(years=2)) & (c["order_date"] <= end - pd.DateOffset(years=1))]
    return recent, prior


def headline_kpis(c: pd.DataFrame) -> dict:
    return {
        "revenue": c["sales"].sum(), "profit": c["profit"].sum(),
        "margin_pct": 100 * c["profit"].sum() / c["sales"].sum(),
        "orders": c["order_id"].nunique(), "customers": c["customer_key"].nunique(),
        "aov": c["sales"].sum() / c["order_id"].nunique(),
        "start": c["order_date"].min(), "end": c["order_date"].max(),
    }


def discount_insight(c: pd.DataFrame) -> Insight:
    bands = pd.cut(c["discount"], [-0.01, 0, 0.10, 0.20, 0.30, 1.0],
                   labels=["0%", "1-10%", "11-20%", "21-30%", ">30%"])
    t = c.groupby(bands, observed=True).agg(lines=("sales", "size"), revenue=("sales", "sum"), profit=("profit", "sum"))
    t["margin_pct"] = 100 * t["profit"] / t["revenue"]
    deep = c[c["discount"] > 0.20]
    losers = c[c["profit"] < 0]
    # What-if: cap discounts at 20 % with unchanged volume (an upper bound - demand may fall).
    cap = 0.20
    capped_sales = c["quantity"] * c["unit_price"] * (1 - c["discount"].clip(upper=cap))
    uplift = (capped_sales - c["sales"]).sum()
    cat = deep.groupby("category").agg(profit=("profit", "sum"), revenue=("sales", "sum"))
    worst_cat = cat["profit"].idxmin()
    ev = (f"Lines discounted above 20% generated {inr(deep['sales'].sum())} revenue but {inr(deep['profit'].sum())} profit "
          f"(margin {100 * deep['profit'].sum() / deep['sales'].sum():.1f}%). {100 * len(losers) / len(c):.1f}% of all lines "
          f"lose money, destroying {inr(-losers['profit'].sum())}. Worst category for deep discounts: {worst_cat}.")
    rec = (f"Cap discounts at {int(cap * 100)}% (approval needed above it), starting with {worst_cat}. If volumes held "
           f"(optimistic upper bound), profit would rise by about {inr(uplift)} "
           f"({100 * uplift / c['profit'].sum():.0f}% of current profit).")
    return Insight("Discount strategy", "Deep discounts turn profitable sales into losses", ev, rec,
                   {"discount_band_summary": t.reset_index().rename(columns={"discount": "band"})})


def pricing_insight(c: pd.DataFrame, target_margin: float = 0.15, min_revenue_share: float = 0.02) -> Insight:
    sub = c.groupby(["category", "subcategory"]).agg(revenue=("sales", "sum"), cost=("cost", "sum"), profit=("profit", "sum")).reset_index()
    sub["margin_pct"] = 100 * sub["profit"] / sub["revenue"]
    sub["revenue_share_pct"] = 100 * sub["revenue"] / sub["revenue"].sum()
    # price rise so that margin hits the target on unchanged volume & cost
    sub["price_rise_needed_pct"] = (100 * (sub["cost"] / (1 - target_margin) / sub["revenue"] - 1)).clip(lower=0)
    weak = sub[(sub["margin_pct"] < 5) & (sub["revenue_share_pct"] >= min_revenue_share * 100)].sort_values("revenue", ascending=False)
    if weak.empty:
        return Insight("Pricing", "No large sub-category has a margin below 5%", "-", "No pricing action needed.", {"subcategories": sub})
    names = ", ".join(f"{r.subcategory} ({r.margin_pct:.1f}% margin, {r.revenue_share_pct:.0f}% of revenue)" for r in weak.itertuples())
    rise = ", ".join(f"{r.subcategory} +{r.price_rise_needed_pct:.0f}%" for r in weak.itertuples())
    return Insight("Pricing", "Several high-revenue sub-categories earn almost no profit",
                   f"Sub-categories under 5% margin: {names}.",
                   f"Review price lists and discount floors. Net price rise needed to reach a {int(target_margin * 100)}% margin "
                   f"on unchanged volume: {rise}. Phase gradually and test elasticity.",
                   {"subcategories": sub.sort_values("margin_pct")})


def region_insight(c: pd.DataFrame) -> Insight:
    recent, prior = _windows(c)
    r = recent.groupby("region").agg(rev_recent=("sales", "sum"), profit_recent=("profit", "sum"))
    p = prior.groupby("region").agg(rev_prior=("sales", "sum"), profit_prior=("profit", "sum"))
    t = p.join(r, how="outer").fillna(0)
    t["revenue_growth_pct"] = 100 * (t["rev_recent"] / t["rev_prior"] - 1)
    t["profit_growth_pct"] = 100 * (t["profit_recent"] / t["profit_prior"] - 1)
    t["margin_recent_pct"] = 100 * t["profit_recent"] / t["rev_recent"]
    t["margin_prior_pct"] = 100 * t["profit_prior"] / t["rev_prior"]
    t["margin_change_pp"] = t["margin_recent_pct"] - t["margin_prior_pct"]
    t = t.reset_index().sort_values("revenue_growth_pct")
    worst = t.iloc[0]
    decl = t[t["revenue_growth_pct"] < 0]
    if len(decl):
        ev = (f"{', '.join(decl['region'])} fell in the last 12 months vs the prior 12: "
              + "; ".join(f"{r.region} revenue {r.revenue_growth_pct:+.1f}%, profit {r.profit_growth_pct:+.1f}%" for r in decl.itertuples())
              + f". Fastest-growing region: {t.iloc[-1]['region']} ({t.iloc[-1]['revenue_growth_pct']:+.1f}%).")
        rec = (f"Run a regional diagnosis for {worst['region']} (competition, stock availability, sales coverage, local pricing) "
               f"and set a recovery target; consider moving marketing budget toward {t.iloc[-1]['region']}.")
    else:
        ev = "All regions grew over the last 12 months."
        rec = f"Watch {worst['region']}, the slowest region ({worst['revenue_growth_pct']:+.1f}%)."
    margin_drop = t.sort_values("margin_change_pp").iloc[0]
    ev += f" Largest margin erosion: {margin_drop['region']} ({margin_drop['margin_change_pp']:+.1f} pp)."
    return Insight("Regions", "Regional momentum and profitability diverge", ev, rec, {"region_growth": t})


def customer_insight(c: pd.DataFrame, rfm: pd.DataFrame) -> Insight:
    at_risk = rfm[rfm["segment"] == "At Risk"]
    champs = rfm[rfm["segment"] == "Champions"]
    total = rfm["monetary"].sum()
    top = at_risk.sort_values("monetary", ascending=False).head(10)
    names = c.drop_duplicates("customer_key").set_index("customer_key")["customer_name"]
    top = top.assign(customer_name=top["customer_key"].map(names))
    ev = (f"{len(at_risk)} At Risk customers ({100 * len(at_risk) / len(rfm):.0f}% of the base) hold {inr(at_risk['monetary'].sum())} "
          f"of historical revenue ({100 * at_risk['monetary'].sum() / total:.0f}%) and have been silent for "
          f"{at_risk['recency_days'].mean():.0f} days on average. Champions ({len(champs)} customers) contribute "
          f"{100 * champs['monetary'].sum() / total:.0f}% of revenue.")
    rec = ("Launch a win-back campaign for At Risk customers, starting with the 10 highest-value accounts (list in "
           "reports/at_risk_customers.csv). Use service-led outreach rather than blanket discounts.")
    return Insight("Customers", "A large, valuable group of once-loyal customers has gone quiet", ev, rec, {"top_at_risk": top})


def growth_insight(c: pd.DataFrame) -> Insight:
    recent, prior = _windows(c)
    g = pd.concat({"recent": recent.groupby("subcategory")["sales"].sum(),
                   "prior": prior.groupby("subcategory")["sales"].sum()}, axis=1).fillna(0)
    prof = c.groupby("subcategory").agg(profit=("profit", "sum"), revenue=("sales", "sum"))
    g["growth_pct"] = 100 * (g["recent"] / g["prior"] - 1)
    g["margin_pct"] = 100 * prof["profit"] / prof["revenue"]
    overall = 100 * (g["recent"].sum() / g["prior"].sum() - 1)
    pick = g[(g["growth_pct"] > overall) & (g["margin_pct"] >= g["margin_pct"].median())].sort_values("growth_pct", ascending=False)
    pick = pick.reset_index()
    if pick.empty:
        return Insight("Growth", "No sub-category beats the overall growth rate with an above-median margin", "-", "-", {"growth": g.reset_index()})
    top = pick.head(3)
    ev = (f"Overall revenue grew {overall:.1f}% (latest 12 months vs prior). Sub-categories growing faster with above-median margin: "
          + "; ".join(f"{r.subcategory} ({r.growth_pct:+.0f}% growth, {r.margin_pct:.0f}% margin)" for r in top.itertuples()) + ".")
    rec = "Prioritise range extension, stock depth and marketing for these sub-categories - they grow and keep their margin."
    return Insight("Growth", "Profitable growth pockets", ev, rec, {"growth": g.reset_index()})


def seasonality_insight(c: pd.DataFrame) -> Insight:
    full_years = c.groupby(c["order_date"].dt.year)["order_date"].apply(lambda s: s.dt.month.nunique())
    years = full_years[full_years == 12].index
    d = c[c["order_date"].dt.year.isin(years)]
    festive = d[d["order_date"].dt.month.isin([10, 11])]["sales"].sum() / d["sales"].sum() * 100
    by_month = d.groupby(d["order_date"].dt.month)["sales"].sum()
    low = by_month.idxmin()
    ev = (f"October-November (2 of 12 months) deliver {festive:.0f}% of revenue in complete years "
          f"(an even spread would be 17%). The weakest month is {pd.Timestamp(2000, int(low), 1).strftime('%B')}.")
    rec = "Secure inventory, staffing and logistics capacity before October; schedule promotions in the weakest month instead of the peak."
    return Insight("Seasonality", "Festive season concentration", ev, rec, {})


def returns_insight(all_lines: pd.DataFrame) -> Insight:
    t = all_lines.groupby("category")["order_status"].value_counts(normalize=True).unstack(fill_value=0) * 100
    worst = t["Returned"].idxmax() if "Returned" in t else None
    overall = 100 * (all_lines["order_status"] == "Returned").mean()
    lost = all_lines.loc[all_lines["order_status"] == "Returned", "sales"].sum()
    spread = t["Returned"].max() - t["Returned"].min()
    ev = f"{overall:.1f}% of order lines are returned (value {inr(lost)}); highest category: {worst} ({t.loc[worst, 'Returned']:.1f}%)."
    if spread < 2:
        ev += f" Category rates differ by only {spread:.1f} pp, so returns look systemic rather than category-specific."
    rec = "Record return reasons by product (not captured in this dataset) before changing policy; the category split alone is not discriminating." if spread < 2 else "Track return reasons by product; fix listing accuracy/packaging for the worst category before changing policy."
    return Insight("Returns", "Returns leak revenue", ev, rec, {"status_mix_pct": t.reset_index()})


def concentration_insight(rfm: pd.DataFrame) -> Insight:
    s = rfm.sort_values("monetary", ascending=False)["monetary"]
    top20 = int(np.ceil(0.2 * len(s)))
    share = 100 * s.iloc[:top20].sum() / s.sum()
    ev = f"The top 20% of customers ({top20}) generate {share:.0f}% of revenue."
    rec = "Assign account managers to the top tier and monitor their order cadence weekly."
    return Insight("Concentration", "Revenue depends on a minority of customers", ev, rec, {})


def build_insights(all_lines: pd.DataFrame) -> tuple[list[Insight], dict]:
    c = completed(all_lines)
    rfm = compute_rfm(c)
    insights = [discount_insight(c), pricing_insight(c), region_insight(c), customer_insight(c, rfm),
                growth_insight(c), seasonality_insight(c), concentration_insight(rfm), returns_insight(all_lines)]
    return insights, headline_kpis(c)
