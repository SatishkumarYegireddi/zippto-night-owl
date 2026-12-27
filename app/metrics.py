"""Loads the saved files and holds the ONE definition of every dashboard metric."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA, REPORTS = ROOT / "data", ROOT / "reports"

HOUR_BANDS = {
    "Night, 12 to 4 AM": range(0, 4),
    "Early morning, 4 to 8 AM": range(4, 8),
    "Morning, 8 AM to 12 PM": range(8, 12),
    "Afternoon, 12 to 5 PM": range(12, 17),
    "Evening, 5 to 10 PM": range(17, 22),
    "Late evening, 10 PM to 12 AM": range(22, 24),
}
GROUPS = {"Free delivery": "free_delivery", "Control (pays ₹25)": "control"}


@st.cache_data(show_spinner="Loading orders")
def load_orders():
    df = pd.read_parquet(DATA / "fact_orders.parquet")
    band = {hour: name for name, hours in HOUR_BANDS.items() for hour in hours}
    df["hour_band"] = pd.Categorical(df.order_hour.map(band), categories=list(HOUR_BANDS), ordered=True)
    df["period"] = df.is_night.map({True: "Night", False: "Day"})
    df["group"] = df.experiment_group.map({v: k for k, v in GROUPS.items()})
    return df


@st.cache_data
def load(name):
    """Read one of the small result files in data/."""
    path = DATA / name
    if name.endswith(".json"):
        return json.loads(path.read_text(encoding="utf-8"))
    return pd.read_parquet(path) if name.endswith(".parquet") else pd.read_csv(path)


@st.cache_data
def load_answers():
    return pd.read_csv(REPORTS / "answer_table.csv", keep_default_na=False)


def filter_orders(df, cities, bands, weeks, groups):
    """Apply the four dashboard filters. An empty choice means 'all'."""
    keep = df.week_no.between(*weeks)
    if cities:
        keep &= df.city.isin(cities)
    if bands:
        keep &= df.hour_band.isin(bands)
    if groups:
        keep &= df.group.isin(groups)
    return df[keep]


def summarise(df, by=None):
    """Every metric for each value of `by` (a column name), or one row for the whole selection.

    Averages are always total / total. We never average averages.
    """
    keys = by if by else (lambda _: "All")
    g = df.groupby(keys, observed=True)
    out = pd.DataFrame({
        "orders": g.size(), "gmv": g.gmv.sum(), "refunds": g.refund_amount.sum(),
        "net_revenue": g.net_revenue.sum(), "rider": g.rider_cost.sum(), "packaging": g.packaging_cost.sum(),
        "store_cost": g.store_cost_share.sum(), "margin": g.margin.sum(), "on_time": g.on_time.mean() * 100,
    })
    out["net_gmv"] = out.gmv - out.refunds
    out["aov"] = out.gmv / out.orders
    out["margin_per_order"] = out.margin / out.orders
    # Repeat rate: of customers with an order in this selection, what % have 2 or more?
    per_customer = df.groupby(([by] if by else []) + ["customer_id"], observed=True).size()
    repeat = (per_customer >= 2) * 100
    out["repeat_rate"] = repeat.groupby(level=0, observed=True).mean() if by else (repeat.mean() if len(repeat) else None)
    return out


def rupees(x, decimals=2):
    """₹1,234.50, with a proper minus sign in front."""
    return f"{'−' if x < 0 else ''}₹{abs(x):,.{decimals}f}"


def short_rupees(x):
    """Large amounts in lakh and crore."""
    sign, x = ("−" if x < 0 else ""), abs(x)
    if x >= 1e7:
        return f"{sign}₹{x / 1e7:,.2f} crore"
    if x >= 1e5:
        return f"{sign}₹{x / 1e5:,.2f} lakh"
    return f"{sign}₹{x:,.0f}"


def p_text(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}"
