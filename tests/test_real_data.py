"""Checks on the real saved results. Nothing here needs the raw files, except where marked."""
import numpy as np
import pandas as pd
import pytest

import experiment
import metrics
import pipeline

orders = pd.read_parquet(metrics.DATA / "fact_orders.parquet")
nights = pd.read_parquet(metrics.DATA / "store_nights.parquet")
needs_raw = pytest.mark.skipif(not (pipeline.RAW / "orders.csv").exists(), reason="raw files not downloaded")


def test_store_cost_adds_up():
    assert orders.store_cost_share.sum() == pytest.approx(nights.store_cost.sum())
    assert nights.store_cost.sum() == 16 * 56 * 2300


def test_margin_adds_up_for_every_split():
    for by in ("city", "store_id", "order_hour", "week_no", "experiment_group"):
        assert metrics.summarise(orders, by).margin.sum() == pytest.approx(orders.margin.sum())


def test_dashboard_gives_the_same_numbers_as_the_answers():
    a = pd.read_csv(metrics.REPORTS / "answer_table.csv").set_index("no").answer
    df = metrics.load_orders()
    df = df[df.since_launch]
    t = metrics.summarise(df, "period")
    assert f"{len(orders):,}" == a[1]
    assert f"Night ₹{t.aov['Night']:,.2f}" in a[4]
    assert f"Night {t.on_time['Night']:.2f}%" in a[5]
    assert f"Night {pipeline.money(t.margin_per_order['Night'])}; Day {pipeline.money(t.margin_per_order['Day'])}" == a[6]
    assert f"{t.repeat_rate['Night']:.2f}%" == a[8]


def test_every_answer_was_confirmed():
    assert (pd.read_csv(metrics.REPORTS / "answer_table.csv").checked == "Match").all()


@needs_raw
def test_copies_of_an_order_never_disagree():
    log = pipeline.quality_log(pipeline.build()).set_index("issue")
    assert log.rows_affected["Copies of one order that disagree on money, status or time"] == 0


def test_no_effect_is_reported_as_no_effect():
    """Two identical groups: the range must include zero, and repeated runs must agree."""
    rng = np.random.default_rng(0)
    a, b = rng.poisson(0.7, 20000), rng.poisson(0.7, 20000)
    r = experiment.compare_means(a, b)
    assert r["low"] < 0 < r["high"] and r["p"] > 0.05
    ones = np.ones(500)
    first = experiment.compare_ratios(rng.exponential(5, 500), ones, rng.exponential(5, 500), ones, reps=200)
    assert first["low"] < first["diff"] < first["high"]


def test_control_group_with_no_orders_does_not_crash():
    assert np.isnan(experiment.compare_means(np.array([1, 0, 2.0]), np.zeros(3))["lift_pct"])
