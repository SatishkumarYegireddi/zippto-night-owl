"""Step 4 of 4 (bonus): how many night orders will come in the next 4 weeks?

We only have 56 nights, so we compare five simple models on nights they have not seen
and keep the one with the smallest error. A complex model would mostly learn noise.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing, SimpleExpSmoothing

DATA = Path(__file__).resolve().parents[1] / "data"
HORIZON = 28


# Every model takes past nights and returns the next h nights.
def seasonal_naive(y, h):
    """Same as this weekday last week (the baseline to beat)."""
    return np.tile(y[-7:], h // 7 + 1)[:h]


def last_7(y, h):
    return np.full(h, y[-7:].mean())


def last_14(y, h):
    return np.full(h, y[-14:].mean())


def smoothing(y, h):
    """An average that gives recent nights more weight."""
    return SimpleExpSmoothing(y, initialization_method="estimated").fit().forecast(h)


def smoothing_weekday(y, h):
    """The same, plus a fixed effect for each weekday."""
    return ExponentialSmoothing(y, seasonal="add", seasonal_periods=7, initialization_method="estimated").fit().forecast(h)


MODELS = {"Same weekday last week (baseline)": seasonal_naive, "Average of last 7 nights": last_7,
          "Average of last 14 nights": last_14, "Exponential smoothing": smoothing,
          "Smoothing + weekday pattern": smoothing_weekday}


def backtest(y, first=28, h=14):
    """Stand at night 28, 29, ... 42. Each time predict the next 14 using only the past."""
    errors = {}
    for name, model in MODELS.items():
        errors[name] = np.array([y[t:t + h] - model(y[:t], h) for t in range(first, len(y) - h + 1)])
    actual = np.array([y[t:t + h] for t in range(first, len(y) - h + 1)])
    table = pd.DataFrame([{"model": k, "mae": np.abs(e).mean(), "wape_pct": 100 * np.abs(e).sum() / actual.sum(),
                           "bias": e.mean()} for k, e in errors.items()]).sort_values("mae")
    return table, errors


def forecast(y, model, errors, h=HORIZON, paths=5000, seed=42):
    """Point forecast plus a 90% range from 5,000 simulated futures.

    Each future adds two kinds of error seen in the backtest: the whole level being off
    (shared by every night) and ordinary night-to-night noise.
    """
    rng = np.random.default_rng(seed)
    point = np.maximum(MODELS[model](y, h), 0)
    level_error = np.sqrt((errors[model].mean(axis=1) ** 2).mean())
    noise = (errors[model] - errors[model].mean(axis=1, keepdims=True)).flatten()
    sims = point + rng.normal(0, level_error, (paths, 1)) + rng.choice(noise, (paths, h))
    sims = np.maximum(sims, 0)                              # orders cannot be negative
    return point, sims


def main():
    orders = pd.read_parquet(DATA / "fact_orders.parquet")
    night = orders[orders.since_launch & orders.is_night]
    dates = pd.date_range("2026-09-28", pd.to_datetime(orders.order_date).max())
    daily = night.groupby(pd.to_datetime(night.order_date)).size().reindex(dates, fill_value=0)
    y = daily.values.astype(float)

    table, errors = backtest(y)
    best = table.model.iloc[0]
    point, sims = forecast(y, best, errors)

    # If free delivery ends, expect demand like the control group's last 4 weeks, scaled to all users.
    users = pd.read_parquet(DATA / "users.parquet")
    paying = night[(night.experiment_group == "control") & (night.week_no >= 13)]
    paid_per_night = len(paying) / 28 * len(users) / (users.experiment_group == "control").sum()

    future = pd.date_range(dates[-1] + pd.Timedelta(days=1), periods=HORIZON)
    days = pd.DataFrame({"date": future, "forecast": point, "low": np.percentile(sims, 5, axis=0),
                         "high": np.percentile(sims, 95, axis=0)})
    weekly = sims.reshape(len(sims), 4, 7).sum(axis=2)
    weeks = pd.DataFrame({"week_starting": future[::7], "forecast": point.reshape(4, 7).sum(axis=1),
                          "low": np.percentile(weekly, 5, axis=0), "high": np.percentile(weekly, 95, axis=0),
                          "if_everyone_pays": paid_per_night * 7})
    share = night[night.week_no >= 13].groupby("city").size() / (night.week_no >= 13).sum()
    city = pd.DataFrame({"city": share.index, "share_last_4_weeks": share.values, "forecast_4_weeks": share.values * point.sum()})

    daily.rename("orders").rename_axis("date").reset_index().to_csv(DATA / "forecast_history.csv", index=False)
    days.to_csv(DATA / "forecast_daily.csv", index=False)
    weeks.to_csv(DATA / "forecast_weekly.csv", index=False)
    city.to_csv(DATA / "forecast_city.csv", index=False)
    table.to_csv(DATA / "forecast_backtest.csv", index=False)
    total = sims.sum(axis=1)
    summary = {"model": best, "total": point.sum(), "low": np.percentile(total, 5), "high": np.percentile(total, 95),
               "paid_total": paid_per_night * HORIZON}
    (DATA / "forecast_summary.json").write_text(json.dumps(summary, indent=1, default=float))
    print(table, "\n", weeks, "\n", city, "\n", summary)


if __name__ == "__main__":
    main()
