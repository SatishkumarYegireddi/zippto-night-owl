"""Step 2 of 4: did free night delivery work?

Rules used throughout:
- Everyone who was ASSIGNED is counted, even with no night orders ("intention to treat").
- The unit is the USER, not the order, because one person's orders are related.
- Money is shown BEFORE the night store cost: both groups share the same stores,
  so the experiment cannot tell us who "caused" that cost.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

DATA = Path(__file__).resolve().parents[1] / "data"
FREE, CONTROL = "free_delivery", "control"
Z95 = 1.959964


def per_user_table(orders, users):
    """One row per assigned user, with zeros for people who ordered nothing."""
    night = orders[orders.since_launch & orders.is_night].groupby("customer_id")
    day = orders[orders.since_launch & ~orders.is_night].groupby("customer_id")
    before = orders[~orders.since_launch].groupby("customer_id")
    u = users.set_index("customer_id").copy()
    u["night_orders"] = night.size()
    u["night_gmv"] = night.gmv.sum()
    u["night_margin"] = night.variable_margin.sum()
    u["night_refund"] = night.refund_amount.sum()
    u["day_orders"] = day.size()
    u["day_margin"] = day.variable_margin.sum()
    u["pre_orders"] = before.size()
    u["pre_gmv"] = before.gmv.sum()
    numbers = u.columns[3:]
    u[numbers] = u[numbers].fillna(0.0)
    u["converted"] = (u.night_orders > 0).astype(float)
    u["total_margin"] = u.night_margin + u.day_margin
    u["tenure_days"] = (pd.Timestamp("2026-09-28") - pd.to_datetime(u.signup_date)).dt.days
    return u


def compare_means(a, b):
    """Difference in averages (a - b) with a 95% interval and p-value (Welch t-test).

    Welch allows the two groups to have different spreads. With about 21,000 users in
    each group, averages behave normally even though single users are very skewed.
    """
    a, b = np.asarray(a, float), np.asarray(b, float)
    diff = a.mean() - b.mean()
    test = stats.ttest_ind(a, b, equal_var=False)
    ci = test.confidence_interval(0.95)
    return {"free": a.mean(), "control": b.mean(), "diff": diff, "low": ci.low, "high": ci.high,
            "lift_pct": 100 * diff / b.mean() if b.mean() else np.nan, "p": float(test.pvalue)}


def compare_shares(x1, n1, x2, n2):
    """Two-proportion z-test: is the share of users who converted different?"""
    p1, p2 = x1 / n1, x2 / n2
    pooled = (x1 + x2) / (n1 + n2)
    z = (p1 - p2) / np.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    se = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    return {"free": p1, "control": p2, "diff": p1 - p2, "low": p1 - p2 - Z95 * se, "high": p1 - p2 + Z95 * se,
            "lift_pct": 100 * (p1 / p2 - 1), "p": float(2 * stats.norm.sf(abs(z)))}


def compare_ratios(top_a, bottom_a, top_b, bottom_b, reps=2000, seed=42):
    """Difference in a per-ORDER average, such as order value, using a user bootstrap.

    We redraw whole users (with all their orders) 2,000 times and see how much the
    answer moves. Drawing single orders would pretend one person's orders are unrelated.
    """
    rng = np.random.default_rng(seed)

    def redraw(top, bottom):
        keep = np.asarray(bottom) > 0                 # users without orders add nothing to a ratio
        top, bottom = np.asarray(top, float)[keep], np.asarray(bottom, float)[keep]
        out = np.empty(reps)
        for i in range(reps):
            pick = rng.integers(0, len(top), len(top))
            out[i] = top[pick].sum() / bottom[pick].sum()
        return top.sum() / bottom.sum(), out

    a, boot_a = redraw(top_a, bottom_a)
    b, boot_b = redraw(top_b, bottom_b)
    boot = boot_a - boot_b
    low, high = np.percentile(boot, [2.5, 97.5])
    p = 2 * stats.norm.sf(abs(a - b) / boot.std(ddof=1))
    return {"free": a, "control": b, "diff": a - b, "low": low, "high": high,
            "lift_pct": 100 * (a / b - 1), "p": float(p)}


def randomisation_checks(u, orders):
    """Were the two groups the same before the experiment started?"""
    free, control = u[u.experiment_group == FREE], u[u.experiment_group == CONTROL]
    n1, n2 = len(free), len(control)
    split_p = stats.chisquare([n1, n2]).pvalue                      # expected split is 50/50
    rows = []
    for col, label in [("pre_orders", "Orders per user, 8 weeks before launch"),
                       ("pre_gmv", "GMV per user, 8 weeks before launch (₹)"),
                       ("tenure_days", "Days since sign-up")]:
        r = compare_means(free[col], control[col])
        spread = np.sqrt((free[col].var() + control[col].var()) / 2)
        rows.append({"check": label, "free": r["free"], "control": r["control"], "smd": r["diff"] / spread, "p": r["p"]})
    for city in sorted(u.city.unique()):
        r = compare_shares((free.city == city).sum(), n1, (control.city == city).sum(), n2)
        spread = np.sqrt((r["free"] * (1 - r["free"]) + r["control"] * (1 - r["control"])) / 2)
        rows.append({"check": f"Share of users in {city}", "free": r["free"], "control": r["control"],
                     "smd": r["diff"] / spread, "p": r["p"]})
    night = orders[orders.since_launch & orders.is_night]
    wrong_fee = int(((night.experiment_group == FREE) & (night.delivery_fee != 0)).sum()
                    + ((night.experiment_group == CONTROL) & (night.delivery_fee == 0)).sum())
    return {"free_users": n1, "control_users": n2, "split_p": float(split_p), "wrong_fee_orders": wrong_fee}, pd.DataFrame(rows)


def main_effects(u):
    """The effect on every metric. Night orders per assigned user is the primary one."""
    f, c = u[u.experiment_group == FREE], u[u.experiment_group == CONTROL]
    n1, n2 = len(f), len(c)
    fn, cn = f[f.converted == 1], c[c.converted == 1]
    rows = [
        ("Night orders per assigned user", "primary", "Welch t-test", compare_means(f.night_orders, c.night_orders)),
        ("Conversion: placed at least 1 night order", "secondary", "Two-proportion z-test",
         compare_shares(f.converted.sum(), n1, c.converted.sum(), n2)),
        ("Average night order value (₹)", "secondary", "User bootstrap",
         compare_ratios(f.night_gmv, f.night_orders, c.night_gmv, c.night_orders)),
        ("Margin per night order, before store cost (₹)", "secondary", "User bootstrap",
         compare_ratios(f.night_margin, f.night_orders, c.night_margin, c.night_orders)),
        ("Night margin per assigned user, before store cost (₹)", "secondary", "Welch t-test",
         compare_means(f.night_margin, c.night_margin)),
        ("Day orders per assigned user", "secondary", "Welch t-test", compare_means(f.day_orders, c.day_orders)),
        ("Day + night margin per assigned user, before store cost (₹)", "secondary", "Welch t-test",
         compare_means(f.total_margin, c.total_margin)),
        # These two only look at people who chose to order at night, so they are descriptive.
        ("Night orders per converted user", "descriptive", "Welch t-test", compare_means(fn.night_orders, cn.night_orders)),
        ("Night repeat rate (2+ orders, of converted users)", "descriptive", "Two-proportion z-test",
         compare_shares((fn.night_orders >= 2).sum(), len(fn), (cn.night_orders >= 2).sum(), len(cn))),
    ]
    t = pd.DataFrame([{"metric": m, "role": role, "method": how, **r} for m, role, how, r in rows])
    # Testing many metrics makes a lucky result more likely, so raise the p-values (Holm method).
    second = t[t.role == "secondary"].sort_values("p")
    adjusted = np.minimum(1, np.maximum.accumulate(second.p.values * np.arange(len(second), 0, -1)))
    t["p_holm"] = np.nan
    t.loc[second.index, "p_holm"] = adjusted
    return t


def adjusted_effect(u):
    """The primary effect again, holding pre-launch orders, account age and city equal.

    If the small differences between the groups mattered, this number would move.
    """
    d = u.assign(free=(u.experiment_group == FREE).astype(int))
    fit = smf.ols("night_orders ~ free + pre_orders + tenure_days + C(city)", data=d).fit(cov_type="HC1")
    low, high = fit.conf_int().loc["free"]
    return {"diff": fit.params["free"], "low": low, "high": high, "p": fit.pvalues["free"]}


def weekly_effect(orders, u):
    """The effect week by week, and a test of whether it shrinks (novelty)."""
    night = orders[orders.since_launch & orders.is_night]
    grid = (night.groupby(["customer_id", "week_no"]).size().unstack(fill_value=0)
            .reindex(index=u.index, columns=range(9, 17), fill_value=0))
    free = (u.experiment_group == FREE).values
    rows = []
    for week in grid.columns:
        r = compare_means(grid[week][free], grid[week][~free])
        conv = compare_shares((grid[week][free] > 0).sum(), free.sum(), (grid[week][~free] > 0).sum(), (~free).sum())
        rows.append({"week_no": week, "week_since_launch": week - 8, **r, "conversion_free": conv["free"],
                     "conversion_control": conv["control"], "conversion_lift_pct": conv["lift_pct"], "conversion_p": conv["p"]})
    # Trend test: fit a straight line through each user's 8 weekly counts, then compare
    # the average slope in the two groups. A negative gap means the effect is fading.
    w = np.arange(8) - 3.5
    slope = grid.values @ w / (w @ w)
    trend = compare_means(slope[free], slope[~free])
    first, last = grid[[9, 10]].sum(axis=1), grid[[15, 16]].sum(axis=1)
    change = last - first
    novelty = {"trend_diff_per_week": trend["diff"], "trend_low": trend["low"], "trend_high": trend["high"], "trend_p": trend["p"],
               "first2": compare_means(first[free], first[~free]), "last2": compare_means(last[free], last[~free]),
               "change": compare_means(change[free], change[~free])}
    return pd.DataFrame(rows), novelty


def policy_by_city(u, store_nights, orders):
    """What would 8 weeks look like in each city if EVERYONE paid the fee?

    Control users already show us that world. We take their average night margin per user,
    apply it to all users in the city, and subtract the full store bill.
    """
    night = orders[orders.since_launch & orders.is_night]
    rows = []
    for city, bill in store_nights.groupby("city").store_cost.sum().items():
        everyone = u[u.city == city]
        paying = everyone[everyone.experiment_group == CONTROL]
        n = len(everyone)
        opened = len(store_nights[store_nights.city == city])
        margin = n * paying.night_margin.mean()
        error = Z95 * n * paying.night_margin.std() / np.sqrt(len(paying))
        paid_orders = n * paying.night_orders.mean()
        per_order = paying.night_margin.sum() / paying.night_orders.sum()
        now = night[night.city == city]
        rows.append({"city": city, "store_bill": bill, "now_orders_per_store_night": len(now) / opened,
                     "now_result": now.variable_margin.sum() - bill,
                     "paid_orders_per_store_night": paid_orders / opened, "paid_margin_per_order": per_order,
                     "breakeven_orders": store_nights.store_cost.iloc[0] / per_order,
                     "paid_result": margin - bill, "paid_low": margin - bill - error, "paid_high": margin - bill + error,
                     # The cost sheet ignores refunds. This shows the result if we lose our 22% on them too.
                     "paid_after_refunds": margin - bill - 0.22 * n * paying.night_refund.mean(),
                     # With half the stores, what share of these orders must be kept to break even?
                     "two_store_result": margin - bill / 2, "two_store_keep_pct": 100 * (bill / 2) / margin})
    return pd.DataFrame(rows).sort_values("paid_result", ascending=False)


def main():
    orders = pd.read_parquet(DATA / "fact_orders.parquet")
    users = pd.read_parquet(DATA / "users.parquet")
    store_nights = pd.read_parquet(DATA / "store_nights.parquet")
    u = per_user_table(orders, users)

    split, balance = randomisation_checks(u, orders)
    effects = main_effects(u)
    weekly, novelty = weekly_effect(orders, u)
    policy = policy_by_city(u, store_nights, orders)

    balance.to_csv(DATA / "exp_balance.csv", index=False)
    effects.to_csv(DATA / "exp_effects.csv", index=False)
    weekly.to_csv(DATA / "exp_weekly.csv", index=False)
    policy.to_csv(DATA / "policy_by_city.csv", index=False)
    (DATA / "exp_summary.json").write_text(json.dumps(
        {"split": split, "novelty": novelty, "adjusted": adjusted_effect(u)}, indent=1, default=float))
    pd.set_option("display.width", 250, "display.max_columns", 30)
    for part in (split, balance, effects, weekly, novelty, policy.T):
        print(part, "\n")


if __name__ == "__main__":
    main()
