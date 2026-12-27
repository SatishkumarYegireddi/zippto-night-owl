"""The five dashboard pages. Each function draws one page."""
import pandas as pd
import streamlit as st

import ask
import charts
from metrics import GROUPS, load, load_answers, load_orders, p_text, rupees, short_rupees, summarise

GROUP_NAMES = list(GROUPS)
NO_TOOLBAR = {"displayModeBar": False}
NICE = {"orders": "Orders", "gmv": "GMV (₹)", "net_gmv": "Net GMV (₹)", "aov": "Average order value (₹)",
        "margin_per_order": "Margin per order (₹)", "repeat_rate": "Repeat rate (%)", "on_time": "On-time (%)"}


def plot(fig, key):
    st.plotly_chart(fig, width="stretch", config=NO_TOOLBAR, key=key)


def metric_table(t, first):
    """The same metric columns, formatted the same way, wherever a table is shown."""
    t = t[list(NICE)].reset_index()
    t.columns = [first] + list(NICE.values())
    money = {NICE[k]: st.column_config.NumberColumn(format="%.2f") for k in ("aov", "margin_per_order", "repeat_rate", "on_time")}
    whole = {NICE[k]: st.column_config.NumberColumn(format="localized") for k in ("orders", "gmv", "net_gmv")}
    for k in ("gmv", "net_gmv"):
        t[NICE[k]] = t[NICE[k]].round(0)
    st.dataframe(t, hide_index=True, width="stretch", column_config={**money, **whole})


def text_table(t, whole=()):
    """A plain table whose long text wraps. Columns in `whole` get thousands separators."""
    t = t.copy()
    for c in whole:
        t[c] = t[c].map("{:,.0f}".format)
    st.table(t.astype(str), hide_index=True)


def nothing_here(df):
    if df.empty:
        st.info("No orders match these filters. Night delivery only exists from week 9, "
                "and no orders are ever placed from 4 to 6 AM.")
        return True
    return False


def headline():
    """The overall answer. It always covers all orders since launch, whatever the filters say."""
    df = load_orders()
    t = summarise(df[df.since_launch], "period")
    p = load("policy_by_city.csv").set_index("city")
    st.markdown(
        f"**Losing: {rupees(t.margin_per_order['Night'])} an order, or {short_rupees(t.margin['Night'])} in the 8 weeks since launch.** "
        f"Day orders make {rupees(t.margin_per_order['Day'])}. If everyone paid the ₹25 delivery fee, Bengaluru would make money "
        f"({short_rupees(p.paid_result['Bengaluru'])}), Mumbai would roughly break even, and Gurugram and Hyderabad would still lose.")


# ---------- Page 1 ----------
def overview():
    df = st.session_state["filtered"]
    if nothing_here(df):
        return
    total = summarise(df).iloc[0]
    row = st.columns(4)
    row[0].metric("Orders", f"{total.orders:,.0f}")
    row[1].metric("GMV", short_rupees(total.gmv), help="Before refunds")
    row[2].metric("Net GMV", short_rupees(total.net_gmv), help="GMV minus refunds")
    row[3].metric("Average order value", rupees(total.aov), help="GMV ÷ orders")
    row = st.columns(4)
    row[0].metric("Margin per order", rupees(total.margin_per_order),
                  help="22% of (GMV − discount) + delivery fee − rider − packaging − share of night store cost")
    row[1].metric("Total margin", short_rupees(total.margin))
    row[2].metric("Repeat rate", f"{total.repeat_rate:.1f}%", help="Customers with 2 or more orders in this selection")
    row[3].metric("On time", f"{total.on_time:.1f}%", help="Nights promise 15 minutes, days promise 10")

    st.subheader("Night against day")
    metric_table(summarise(df, "period").sort_index(ascending=False), "Period")

    st.subheader("Week by week")
    choice = st.selectbox("Metric", list(NICE), index=4, format_func=NICE.get, key="trend_metric")
    parts = [summarise(part, "week_no").assign(period=name) for name, part in df.groupby("period")]
    weekly = pd.concat(parts).reset_index()
    fmt = ",.0f" if choice in ("orders", "gmv", "net_gmv") else ",.2f"
    plot(charts.lines(weekly, "week_no", choice, "period", NICE[choice], "Week", fmt), "trend")

    st.subheader("Drill down")
    st.caption("Pick a city to see its stores, then a store to see each date.")
    a, b = st.columns(2)
    city = a.selectbox("City", ["All cities"] + sorted(df.city.unique()), key="drill_city")
    inside = df if city == "All cities" else df[df.city == city]
    store = "All stores"
    if city != "All cities":
        store = b.selectbox("Store", ["All stores"] + sorted(inside.store_id.unique()), key="drill_store")
    if city == "All cities":
        by, first = "city", "City"
    elif store == "All stores":
        by, first = "store_id", "Store"
    else:
        inside, by, first = inside[inside.store_id == store], "order_date", "Date"
    table = summarise(inside, by)
    if by != "order_date":
        table = table.sort_values("margin_per_order", ascending=False)
        plot(charts.bars(table.index, table.margin_per_order, "Margin per order (₹)", rupees, signed=True), "drill_chart")
    metric_table(table, first)


# ---------- Page 2 ----------
def economics():
    df = st.session_state["filtered"]
    if nothing_here(df):
        return
    periods = [p for p in ("Night", "Day") if (df.period == p).any()]
    period = st.segmented_control("Show", periods, default=periods[0], key="econ_period") or periods[0]
    part = df[df.period == period]
    t = summarise(part).iloc[0]
    n = t.orders

    if period == "Night":
        text = (f"In this selection, a night order earns {rupees((t.margin + t.store_cost) / n)} before store cost. "
                f"The store cost is {rupees(t.store_cost / n)} an order, which leaves **{rupees(t.margin_per_order)}**.")
    else:
        text = f"In this selection, a day order leaves **{rupees(t.margin_per_order)}** after all costs."
    st.markdown(text)

    st.subheader(f"Where the money goes, per {period.lower()} order")
    names = ["22% of GMV", "Discounts", "Delivery fee", "Rider", "Packaging", "Night store", "Margin"]
    values = [0.22 * t.gmv / n, -0.22 * part.discount.sum() / n, part.delivery_fee.sum() / n, -t.rider / n,
              -t.packaging / n, -t.store_cost / n, t.margin_per_order]
    if period == "Day":
        del names[5], values[5]
    plot(charts.waterfall(names, values, rupees), "waterfall")

    a, b = st.columns(2)
    with a:
        st.subheader("Margin per order by city")
        c = summarise(part, "city").sort_values("margin_per_order", ascending=False)
        plot(charts.bars(c.index, c.margin_per_order, "₹ per order", rupees, signed=True), "city_margin")
    with b:
        st.subheader("Margin per order by hour band")
        c = summarise(df, "hour_band")
        plot(charts.bars(c.index, c.margin_per_order, "₹ per order", rupees, signed=True), "band_margin")

    st.subheader("Hour band and city together")
    grid = df.groupby(["hour_band", "city"], observed=True).margin.agg(["sum", "size"])
    grid = (grid["sum"] / grid["size"]).unstack()
    st.dataframe(grid.rename_axis("Margin per order (₹)").reset_index(), hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.2f") for c in grid.columns})

    st.subheader("Orders each store needs to break even at night")
    st.caption("All 8 weeks since launch, both experiment groups. City is the only filter used here.")
    nights, policy = load("store_nights.parquet"), load("policy_by_city.csv")
    chosen = st.session_state.get("cities") or sorted(nights.city.unique())
    s = nights[nights.city.isin(chosen)]
    per_store = s.groupby("store_id").night_orders.mean().sort_values(ascending=False)
    need = policy.breakeven_orders.mean()
    fig = charts.bars(per_store.index, per_store.values, "Average orders per night", lambda v: f"{v:.1f}")
    fig.add_vline(x=need, line=dict(color=charts.INK, width=1),
                  annotation_text=f"Break-even if everyone pays ₹25: about {need:.0f}", annotation_position="top")
    fig.update_layout(margin_t=36)
    plot(fig, "store_need")
    empty = int((s.night_orders == 0).sum())
    st.caption(f"Store cost is charged for all {len(s):,} store-nights ({short_rupees(s.store_cost.sum())}). "
               f"Store-nights with no orders: {empty}.")

    st.subheader("What if everyone paid the ₹25 fee?")
    p = policy[policy.city.isin(chosen)]
    st.dataframe(pd.DataFrame({
        "City": p.city, "8-week result now": p.now_result.map(short_rupees),
        "If everyone pays": p.paid_result.map(short_rupees),
        "95% range": [f"{short_rupees(l)} to {short_rupees(h)}" for l, h in zip(p.paid_low, p.paid_high)],
        "Paid orders per store-night": p.paid_orders_per_store_night.round(1),
        "Needed to break even": p.breakeven_orders.round(1)}), hide_index=True, width="stretch")
    st.caption("Uses the control group, who already pay the fee, scaled up to all users in the city.")


# ---------- Page 3 ----------
def experiment():
    st.title("Experiment: did free night delivery work?")
    st.caption("Everyone assigned to a group is counted, for all 8 weeks since launch.")
    e, summary, weekly = load("exp_effects.csv").set_index("metric"), load("exp_summary.json"), load("exp_weekly.csv")
    split, novelty = summary["split"], summary["novelty"]
    main = e.loc["Night orders per assigned user"]
    margin = e.loc["Night margin per assigned user, before store cost (₹)"]
    conversion = e.loc["Conversion: placed at least 1 night order"]

    st.markdown(f"**It raised orders but lost money, and the effect faded.** Free delivery lifted night orders by "
                f"{main.lift_pct:.1f}%, but each user brought in {rupees(-margin['diff'])} less margin.")
    row = st.columns(4)
    row[0].metric("Night orders per user", f"{main.free:.3f}", f"{main.lift_pct:+.1f}% against control")
    row[1].metric("Users who tried nights", f"{100 * conversion.free:.1f}%", f"{100 * conversion['diff']:+.1f} points, not significant",
                  delta_color="off", delta_arrow="off")
    row[2].metric("Night margin per user", rupees(margin.free), f"{rupees(margin['diff'])} against control", delta_color="red", delta_arrow="down")
    row[3].metric("Lift in the last week", f"{abs(round(weekly.lift_pct.iloc[-1], 1)):.1f}%", f"from {weekly.lift_pct.iloc[0]:.0f}% in the first week",
                  delta_color="off", delta_arrow="off")

    st.subheader("The extra orders fade week by week")
    plot(charts.with_range(weekly.week_since_launch, weekly["diff"], weekly.low, weekly.high, charts.BLUE,
                           "Extra night orders per user", "Extra orders per user", "Week since launch", ".3f"), "novelty")
    st.caption(f"Free delivery minus control. The gap shrinks by {-novelty['trend_diff_per_week']:.4f} orders per user each week "
               f"(p {p_text(novelty['trend_p'])}). By the last 2 weeks it is {novelty['last2']['lift_pct']:.1f}%, "
               f"which could be zero (p {p_text(novelty['last2']['p'])}).")

    st.subheader("Night orders per user in each group")
    long = weekly.melt("week_since_launch", ["free", "control"], "g", "orders_per_user")
    long["group"] = long.g.map({"free": GROUP_NAMES[0], "control": GROUP_NAMES[1]})
    plot(charts.lines(long, "week_since_launch", "orders_per_user", "group", "Orders per user", "Week since launch", ".3f"), "groups")

    st.subheader("Every metric")
    t = e.reset_index()
    text_table(pd.DataFrame({
        "Metric": t.metric, "Role": t.role.str.capitalize(), "Free": t.free.map("{:.3f}".format), "Control": t.control.map("{:.3f}".format),
        "Difference (95% range)": [f"{d:+.3f} ({a:.3f} to {b:.3f})" for d, a, b in zip(t["diff"], t.low, t.high)],
        "Lift": t.lift_pct.map("{:+.1f}%".format), "p": t.p.map(p_text),
        "p, corrected": t.p_holm.map(lambda v: "" if pd.isna(v) else p_text(v)), "Test": t.method}))
    st.caption("Conversion and repeat rate are shares (0.215 = 21.5%). The two descriptive rows only include people who chose to order at "
               "night, so they are not a fair test. The corrected p-value allows for testing six secondary metrics at once.")

    st.subheader("Was the split fair?")
    st.markdown(f"- **Group sizes:** {split['free_users']:,} free delivery and {split['control_users']:,} control, "
                f"which fits a 50/50 split (p {split['split_p']:.2f}).\n"
                f"- **Right fee charged:** {split['wrong_fee_orders']} night orders had the wrong fee for their group.\n"
                "- **Before launch:** the groups ordered and spent the same. Account age differs by 3 days in about 255. That is "
                "statistically detectable but tiny (standardised difference 0.03, where 0.1 is the usual concern).\n"
                f"- **Allowing for those differences:** the effect stays at {summary['adjusted']['diff']:.3f} extra orders per user.")
    b = load("exp_balance.csv")
    with st.expander("See the balance table"):
        st.dataframe(pd.DataFrame({"Check": b.check, "Free delivery": b.free.round(3), "Control": b.control.round(3),
                                   "Standardised difference": b.smd.round(3), "p-value": b.p.map(p_text)}),
                     hide_index=True, width="stretch")

    st.subheader("Could this result be wrong?")
    st.markdown("- **Friends and family:** if users in different groups share a home or talk, the groups are not fully separate.\n"
                "- **Only 8 weeks:** a slower habit could still appear later.\n"
                "- **Losing a perk is different from never having it:** people who had free delivery may order less than control when it ends.\n"
                "- **Store cost:** both groups use the same stores, so the experiment cannot say who caused that cost.")


# ---------- Page 4 ----------
def answers():
    st.title("Answers and data quality")
    questions, quality = st.tabs(["The 12 answers", "Data quality"])
    with questions:
        t = load_answers()
        st.caption("Each answer was calculated twice: in SQL and separately in pandas. "
                   f"{(t.checked == 'Match').sum()} of {len(t)} match.")
        text_table(t[["no", "question", "answer", "checked"]].set_axis(["No.", "Question", "Answer", "Second check"], axis=1))
        st.download_button("Download the answer table (CSV)", t.to_csv(index=False).encode("utf-8-sig"), "answer_table.csv", "text/csv")
        st.subheader("The queries")
        for r in t.itertuples():
            with st.expander(f"Q{r.no}. {r.question}"):
                st.markdown(f"**{r.answer}**" + (f"\n\n{r.note}" if r.note else ""))
                st.code(r.query, language="sql")
    with quality:
        w = load("waterfall.csv")
        st.subheader("From raw rows to clean orders")
        st.dataframe(w.iloc[:-1], hide_index=True, width="stretch", column_config={
            "step": "Step", "change": st.column_config.NumberColumn("Change", format="localized"),
            "rows_left": st.column_config.NumberColumn("Rows left", format="localized")})
        q = load("quality_log.csv")
        st.subheader("Issues found and fixed")
        found = q[q.rows_affected > 0]
        names = ["Issue", "Rows affected", "Fix", "Before", "After", "Why it matters"]
        text_table(found.set_axis(names, axis=1), whole=["Rows affected", "Before", "After"])
        st.subheader("Checked and found clean")
        st.markdown("\n".join(f"- {i}" for i in q[q.rows_affected == 0].issue))
        st.download_button("Download the data quality log (CSV)", q.to_csv(index=False).encode("utf-8-sig"), "quality_log.csv", "text/csv")


# ---------- Page 5 ----------
def bonus():
    st.title("Habit, forecast and chat")
    habit, forecast, chat = st.tabs(["Do nights build a habit?", "Next 4 weeks", "Ask the data"])
    with habit:
        habit_tab()
    with forecast:
        forecast_tab()
    with chat:
        chat_tab()


def habit_tab():
    t, s = load("habit_table.csv"), load("habit_summary.json")
    fair, adjusted = s["experiment_day_orders"], s["adjusted"]
    st.markdown("**No sign of a daytime habit so far.** Night orders came on top of day orders, but did not lead to more of them.")
    names = t.night_user.map({True: "Night users", False: "Everyone else"})
    st.subheader("Day orders per user, 8 weeks before and after launch")
    st.dataframe(pd.DataFrame({"Customers": names, "Users": t.users, "Before launch": t.day_orders_before, "After launch": t.day_orders_after,
                               "Change": t.change, "Night orders": t.night_orders, "Day order value before (₹)": t.aov_before,
                               "Day order value after (₹)": t.aov_after}), hide_index=True, width="stretch",
                 column_config={"Users": st.column_config.NumberColumn(format="localized"), **{
                     c: st.column_config.NumberColumn(format="%.2f") for c in
                     ("Before launch", "After launch", "Change", "Night orders", "Day order value before (₹)", "Day order value after (₹)")}})
    st.markdown(
        f"- **Night users against everyone else:** the gap is {adjusted['diff']:+.3f} day orders per user after allowing for earlier ordering, "
        f"city and account age. It could be zero (95% range {adjusted['low']:.3f} to {adjusted['high']:.3f}). "
        "People chose to order at night, so this shows a link, not a cause.\n"
        f"- **The fair test, free delivery against control:** {fair['free']:.3f} and {fair['control']:.3f} day orders per user. The difference is "
        f"{fair['diff']:+.3f} (95% range {fair['low']:.3f} to {fair['high']:.3f}), so also not clearly different from zero.\n"
        f"- **Still ordering by day in the last 4 weeks:** {100 * s['experiment_day_retention']['free']:.1f}% and "
        f"{100 * s['experiment_day_retention']['control']:.1f}%.")
    st.caption("Limit: free delivery added only about 0.1 night orders per user, so a small habit effect would be hard to see.")


def forecast_tab():
    s, weeks, days, past = (load(f) for f in ("forecast_summary.json", "forecast_weekly.csv", "forecast_daily.csv", "forecast_history.csv"))
    st.markdown(f"**About {s['total']:,.0f} night orders in the 4 weeks from 23 November to 20 December 2026** "
                f"(90% range {s['low']:,.0f} to {s['high']:,.0f}), if nothing changes. If everyone paid the fee, about {s['paid_total']:,.0f}.")
    fig = charts.with_range(days.date, days.forecast, days.low, days.high, charts.ORANGE, "Forecast", "Night orders", "", ",.0f", "90% range",
                            dots=False)
    fig.add_scatter(x=past.date, y=past.orders, name="Actual", mode="lines", line=dict(color=charts.BLUE, width=2),
                    hovertemplate="%{x}: %{y:,.0f}<extra></extra>")
    fig.update_yaxes(rangemode="tozero")
    plot(fig, "forecast")
    a, b = st.columns(2)
    with a:
        st.subheader("By week")
        st.dataframe(pd.DataFrame({"Week starting": weeks.week_starting, "Forecast": weeks.forecast.round(0), "Low": weeks.low.round(0),
                                   "High": weeks.high.round(0), "If everyone pays": weeks.if_everyone_pays.round(0)}),
                     hide_index=True, width="stretch")
        c = load("forecast_city.csv")
        st.subheader("By city, all 4 weeks")
        st.dataframe(pd.DataFrame({"City": c.city, "Forecast": c.forecast_4_weeks.round(0)}), hide_index=True, width="stretch")
    with b:
        st.subheader("How the model was chosen")
        m = load("forecast_backtest.csv")
        text_table(pd.DataFrame({"Model": m.model, "Average miss (orders a night)": m.mae.round(1), "Miss (%)": m.wape_pct.round(1)}))
        st.caption("Each model predicted 14 nights it had not seen, from 15 different starting points. A plain average won. With only 56 nights, "
                   "this cannot capture festivals, seasons or long-term growth.")


EXAMPLES = ["Which city is losing the most money at night?", "Is free delivery profitable?", "Why are night margins negative?",
            "Compare night and day refund rates", "Night orders by week", "Show the forecast for the next 4 weeks"]


@st.cache_resource(show_spinner="Preparing the data")
def chat_database():
    load_orders()
    return ask.open_database()


def chat_tab():
    key = ask.get_key(st.secrets)
    st.caption("AI model connected. It writes the query, and the numbers come from the database." if key else
               "Running on built-in rules, without an AI model. It understands common questions about orders, margin, refunds, "
               "repeat rate, on-time delivery, the experiment and the forecast.")
    pick = st.pills("Try one", EXAMPLES, key="example")
    typed = st.chat_input("Ask about nights, cities, margins or the experiment")
    question = typed or pick
    if not question:
        return
    used = st.session_state.get("ai_calls", 0)
    if key and used >= 20:                 # the live link is public, so protect the key's quota
        key = None
        st.caption("The limit of 20 AI questions per visit is reached, so built-in rules are used now.")
    elif key:
        st.session_state["ai_calls"] = used + 1
    st.markdown(f"**{question}**")
    try:
        r = ask.answer(chat_database(), question, key)
    except ask.NotAllowed as e:
        st.warning(str(e))
        return
    if r["note"]:
        st.caption(r["note"])
    if r["status"] == "unknown":
        st.info("The built-in rules don't cover that question. Try one of the examples above." if "not available" in r["note"] or "key" in r["note"]
                else "I can't answer that from this data. Try one of the examples above.")
        return
    st.caption(f"{r['source']}. Understood as: {r['title']}")
    t = r["table"]
    if t.empty or t.isna().all(axis=None):
        st.info("The query worked, but no orders match it.")
    elif t.shape == (1, 1):
        value = t.iloc[0, 0]
        st.metric(t.columns[0].replace("_", " ").capitalize(), f"{value:,.2f}" if isinstance(value, float) else f"{value:,}")
    else:
        numbers = t.select_dtypes("number").columns
        if t.shape[1] == 2 and t.columns[1] in numbers and 2 <= len(t) <= 24:
            plot(charts.bars(t.iloc[:, 0], t.iloc[:, 1], t.columns[1].replace("_", " "), lambda v: f"{v:,.2f}".removesuffix(".00"),
                             signed=bool((t.iloc[:, 1] < 0).any())), "chat_chart")
        shown = t.copy()
        shown.columns = [c.replace("_", " ").capitalize() for c in t.columns]
        st.dataframe(shown.round(2) if t.shape[1] == 2 else shown.round(3), hide_index=True, width="stretch")
    with st.expander("See the query"):
        st.code(r["sql"], language="sql")
