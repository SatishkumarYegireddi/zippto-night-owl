"""Step 3 of 4 (bonus): do night users order more during the day too?

Two ways to look at it:
1. Compare night users with everyone else. Easy, but unfair: people CHOOSE to order at night.
2. Compare the two experiment groups. Fair: a coin toss decided who got free delivery, and
   that raised night orders. If nights built a day habit, day orders should be higher too.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from experiment import CONTROL, FREE, compare_means, compare_shares, per_user_table

DATA = Path(__file__).resolve().parents[1] / "data"


def main():
    orders = pd.read_parquet(DATA / "fact_orders.parquet")
    u = per_user_table(orders, pd.read_parquet(DATA / "users.parquet"))
    day = orders[~orders.is_night]
    u["day_gmv"] = day[day.since_launch].groupby("customer_id").gmv.sum()
    u["day_gmv"] = u.day_gmv.fillna(0)
    u["night_user"] = u.night_orders > 0

    # 1. Before and after launch. Both windows are 8 weeks and had no night orders before launch.
    table = u.groupby("night_user").agg(users=("pre_orders", "size"), day_orders_before=("pre_orders", "mean"),
                                        day_orders_after=("day_orders", "mean"), night_orders=("night_orders", "mean"),
                                        gmv_before=("pre_gmv", "sum"), orders_before=("pre_orders", "sum"),
                                        gmv_after=("day_gmv", "sum"), orders_after=("day_orders", "sum"))
    table["aov_before"] = table.gmv_before / table.orders_before
    table["aov_after"] = table.gmv_after / table.orders_after
    table["change"] = table.day_orders_after - table.day_orders_before
    table = table.drop(columns=["gmv_before", "gmv_after", "orders_before", "orders_after"]).reset_index()

    change = u.day_orders - u.pre_orders
    gap = compare_means(change[u.night_user], change[~u.night_user])

    # Same comparison, holding earlier ordering, city and account age equal.
    u["night_flag"] = u.night_user.astype(int)
    fit = smf.ols("day_orders ~ night_flag + pre_orders + C(city) + tenure_days", data=u).fit(cov_type="HC1")
    low, high = fit.conf_int().loc["night_flag"]
    adjusted = {"diff": fit.params["night_flag"], "low": low, "high": high, "p": fit.pvalues["night_flag"]}

    # 2. The fair test: day orders by experiment group.
    f, c = u[u.experiment_group == FREE], u[u.experiment_group == CONTROL]
    fair = compare_means(f.day_orders, c.day_orders)
    late = set(day[day.week_no >= 13].customer_id)          # still ordering by day in the last 4 weeks
    keep = compare_shares(f.index.isin(late).sum(), len(f), c.index.isin(late).sum(), len(c))

    table.to_csv(DATA / "habit_table.csv", index=False)
    out = {"change_gap": gap, "adjusted": adjusted, "experiment_day_orders": fair, "experiment_day_retention": keep}
    (DATA / "habit_summary.json").write_text(json.dumps(out, indent=1, default=float))
    print(table.T, "\n", json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
