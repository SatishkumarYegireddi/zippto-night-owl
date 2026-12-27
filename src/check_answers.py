"""A second, separate calculation of all 12 answers, in pandas.

It starts again from the raw CSV files and shares no code with the SQL. If both
versions give the same number, a mistake would have to be made twice to go unseen.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
LAUNCH = pd.Timestamp("2026-09-28")


def pandas_answers(raw=RAW):
    o = pd.read_csv(raw / "orders.csv", dtype={"created_at": str})
    stores = pd.read_csv(raw / "stores.csv")
    groups = pd.read_csv(raw / "experiment_assignment.csv").set_index("customer_id").experiment_group
    rider = pd.read_csv(raw / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
    cost = json.loads((raw / "cost_sheet.json").read_text())
    ans = {}

    # Time: let pandas' own time zone conversion do the work (the SQL adds 330 minutes).
    is_utc = o.created_at.str.endswith("Z")
    ans[11] = [int(is_utc.sum())]
    utc = pd.to_datetime(o.created_at[is_utc], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    ist = pd.to_datetime(o.created_at[~is_utc])
    o["placed_at"] = pd.concat([utc, ist]).sort_index()

    is_refund = o.gmv < 0                               # the SQL uses status instead
    orders, refunds = o[~is_refund], o[is_refund]
    ans[10] = [int(orders.order_id.duplicated().sum()), int(refunds.order_id.duplicated().sum())]

    refund_by_order = refunds.drop_duplicates("order_id")
    refund_by_order = (-refund_by_order.gmv).groupby(refund_by_order.order_id.str.removesuffix("-R")).sum()
    f = orders.drop_duplicates("order_id")
    f = f[(~f.is_test) & (f.status == "DELIVERED")].drop(columns="city")
    f = f.merge(stores, on="store_id")                  # city comes from the store here
    f["refund"] = f.order_id.map(refund_by_order).fillna(0)
    ans[1] = [len(f)]

    f = f[f.placed_at >= LAUNCH].copy()
    f["night"] = f.placed_at.dt.hour.isin([0, 1, 2, 3])
    night, day = f[f.night], f[~f.night]
    both = [night, day]

    net = (f.gmv - f.refund).groupby(f.city).sum().sort_values(ascending=False)
    ans[2] = list(net.values)
    ans[3] = [100 * len(night) / len(f)]
    ans[4] = [x.gmv.mean() for x in both]
    ans[5] = [100 * (x.delivered_minutes <= x.promised_minutes).mean() for x in both]

    margin = (cost["gross_margin_on_goods"] * (f.gmv - f.discount) + f.delivery_fee
              - f.placed_at.dt.hour.map(rider) - cost["packaging_cost_per_order"])
    nights = (f.placed_at.max().normalize() - LAUNCH).days + 1
    bill = cost["night_store_cost_per_store_per_night_inr"] * nights
    open_stores = stores[stores.night_enabled].groupby("city").size()
    ans[6] = [(margin[f.night].sum() - bill * open_stores.sum()) / len(night), margin[~f.night].mean()]

    by_city = margin[f.night].groupby(night.city).agg(["sum", "size"])
    ans[7] = list(((by_city["sum"] - bill * open_stores) / by_city["size"]).sort_values().values)

    per_customer = night.customer_id.value_counts()
    ans[8] = [100 * (per_customer >= 2).mean()]
    ans[9] = [100 * x.refund.sum() / x.gmv.sum() for x in both]

    per_user = groups.index.to_series().map(per_customer).fillna(0).groupby(groups).mean()
    ans[12] = [per_user["free_delivery"], per_user["control"],
               100 * (per_user["free_delivery"] / per_user["control"] - 1)]
    return ans


# Which columns of each SQL result hold the numbers to compare.
SQL_COLUMNS = {1: ["delivered_orders"], 2: ["net_gmv"], 3: ["night_share_pct"], 4: ["avg_order_value"],
               5: ["on_time_pct"], 6: ["margin_per_order"], 7: ["margin_per_night_order"],
               8: ["night_repeat_rate_pct"], 9: ["refund_rate_pct"],
               10: ["duplicate_order_rows", "duplicate_refund_rows"], 11: ["utc_rows"],
               12: ["free_orders_per_user", "control_orders_per_user", "lift_pct"]}


def compare(sql_results, raw=RAW):
    """Return 'Match' or 'MISMATCH' for each question."""
    second = pandas_answers(raw)
    out = []
    for i in range(1, 13):
        first = sql_results[i][SQL_COLUMNS[i]].to_numpy(dtype=float).flatten()
        same = len(first) == len(second[i]) and np.allclose(first, second[i], rtol=1e-9, atol=1e-6)
        out.append("Match" if same else "MISMATCH")
    return out
