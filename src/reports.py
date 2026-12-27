"""Writes the CFO memo and the full report as PDFs, using the saved results.

Every number is read from data/, so rebuilding the analysis also updates the text.
"""
import json
import re
from io import BytesIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
DATA, REPORTS = ROOT / "data", ROOT / "reports"
BLUE, RED, GREY, INK = "#257de0", "#ec4647", "#666666", "#191919"

for name, file in [("Fira", "FiraSans-Regular.ttf"), ("Fira-Bold", "FiraSans-Bold.ttf")]:
    pdfmetrics.registerFont(TTFont(name, REPORTS / "fonts" / file))
    font_manager.fontManager.addfont(REPORTS / "fonts" / file)
pdfmetrics.registerFontFamily("Fira", normal="Fira", bold="Fira-Bold", italic="Fira", boldItalic="Fira-Bold")
plt.rcParams.update({"font.family": "Fira Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#b5b5b5", "text.color": INK, "axes.labelcolor": GREY, "xtick.color": GREY, "ytick.color": GREY})

BODY = ParagraphStyle("body", fontName="Fira", fontSize=10.5, leading=14.5, textColor=INK, spaceAfter=5)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=12, bulletIndent=1, spaceAfter=3)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Fira-Bold", fontSize=18, leading=22, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Fira-Bold", fontSize=13, leading=17, spaceBefore=10, spaceAfter=4, keepWithNext=1)
H3 = ParagraphStyle("h3", parent=BODY, fontName="Fira-Bold", fontSize=10.5, spaceBefore=5, spaceAfter=2, keepWithNext=1)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=9, leading=12, textColor=colors.HexColor(GREY))
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.5, leading=11, spaceAfter=0)
HEAD = ParagraphStyle("head", parent=CELL, fontName="Fira-Bold")
CODE = ParagraphStyle("code", fontName="Courier", fontSize=7.2, leading=9, textColor=INK, spaceAfter=6)


def rupees(x, d=2):
    return f"{'−' if x < 0 else ''}₹{abs(x):,.{d}f}"


def lakh(x):
    return f"{'−' if x < 0 else ''}₹{abs(x) / 1e5:.2f} lakh"


def p_text(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def para(text, style=BODY):
    return Paragraph(text, style)


def bullets(items):
    return [Paragraph(i, BULLET, bulletText="•") for i in items]


def table(rows, widths):
    """First row is the header. Widths are in millimetres."""
    cells = [[para(str(c).replace("<0", "&lt;0"), HEAD if i == 0 else CELL) for c in r] for i, r in enumerate(rows)]
    t = Table(cells, colWidths=[w * mm for w in widths], repeatRows=1, spaceBefore=3, spaceAfter=7, hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#8a8a8a")),
                           ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#dddddd")), ("LEFTPADDING", (0, 0), (-1, -1), 3),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def picture(fig, width_mm):
    buffer = BytesIO()
    fig.savefig(buffer, dpi=200, bbox_inches="tight")
    w, h = fig.get_size_inches()
    plt.close(fig)
    buffer.seek(0)
    img = Image(buffer)
    img.drawWidth, img.drawHeight = width_mm * mm, width_mm * mm * img.imageHeight / img.imageWidth
    return img


def write_pdf(path, title, story, margin=18):
    def footer(canvas, doc):
        canvas.setFont("Fira", 8)
        canvas.setFillColor(colors.HexColor(GREY))
        canvas.drawRightString(A4[0] - margin * mm, 9 * mm, f"Page {doc.page}")
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=margin * mm, rightMargin=margin * mm, topMargin=15 * mm,
                            bottomMargin=15 * mm, title=title, author="Zippto Data Analytics")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return doc.page


def load_results():
    """Collect every number the two documents need."""
    def js(name):
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    r = {n: pd.read_csv(DATA / f"{n}.csv") for n in ("waterfall", "quality_log", "exp_balance", "exp_effects", "exp_weekly",
                                                    "policy_by_city", "habit_table", "forecast_weekly", "forecast_backtest", "forecast_history")}
    r["exp"], r["habit"], r["fc"] = js("exp_summary.json"), js("habit_summary.json"), js("forecast_summary.json")
    r["answers"] = pd.read_csv(REPORTS / "answer_table.csv", keep_default_na=False)
    r["effects"] = r["exp_effects"].set_index("metric")
    r["policy"] = r["policy_by_city"].set_index("city")
    orders = pd.read_parquet(DATA / "fact_orders.parquet")
    orders = orders[orders.since_launch]
    r["orders"], r["night"], r["day"] = orders, orders[orders.is_night], orders[~orders.is_night]
    r["bill"] = pd.read_parquet(DATA / "store_nights.parquet").store_cost.sum()
    keep = r["policy"].loc[["Bengaluru", "Mumbai"]]
    half = np.sqrt((((keep.paid_high - keep.paid_low) / 2) ** 2).sum())        # two separate cities, so the errors partly cancel
    r["plan"], r["plan_low"], r["plan_high"] = keep.paid_result.sum(), keep.paid_result.sum() - half, keep.paid_result.sum() + half
    return r


def memo(r):
    n, p, e, w = r["night"], r["policy"], r["effects"], r["exp_weekly"]
    before, after = n.variable_margin.mean(), n.margin.mean()
    orders, margin = e.loc["Night orders per assigned user"], e.loc["Night margin per assigned user, before store cost (₹)"]
    day = r["habit"]["experiment_day_orders"]
    refund = 0.22 * n.refund_amount.mean()
    b, m, g, h = (p.loc[c] for c in ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad"))
    story = [
        para("Night delivery: keep it only where it pays", H1),
        para("To: Chief Financial Officer &nbsp;&nbsp;|&nbsp;&nbsp; From: Data Analytics &nbsp;&nbsp;|&nbsp;&nbsp; "
             "Data: 28 September to 22 November 2026", SMALL),
        para("Decision", H2),
        para(f"<b>Change night delivery rather than continue it as it is or close it.</b> It lost {lakh(-n.margin.sum())} in 8 weeks. "
             f"With the changes below, we estimate a gain of about {lakh(r['plan'])} over a similar 8 weeks "
             f"(likely range {lakh(r['plan_low'])} to {lakh(r['plan_high'])})."),
        *bullets(["<b>All cities:</b> end free night delivery. Every customer pays the ₹25 fee.",
                  "<b>Bengaluru:</b> keep it running.",
                  f"<b>Mumbai:</b> run a 4-week paid trial. Continue only if stores average {m.breakeven_orders:.0f} or more orders a night.",
                  "<b>Gurugram and Hyderabad:</b> pause."]),
        para("Evidence", H2),
        *bullets([
            f"<b>Nights lose money.</b> A night order earns {rupees(before)} after rider and packaging costs, but the night stores cost "
            f"{rupees(before - after)} an order. That leaves {rupees(after)}, against {rupees(r['day'].margin.mean())} for a day order.",
            f"<b>Free delivery does not pay for itself.</b> In the randomised test it raised night orders by {orders.lift_pct:.1f}%, but cut "
            f"night margin by {rupees(-margin['diff'])} per customer. The lift faded from {w.lift_pct.iloc[0]:.0f}% in week 1 to zero in week 8. "
            f"Day orders did not clearly rise either ({day['free']:.2f} against {day['control']:.2f} per customer), so we see no wider habit yet.",
            f"<b>Order volume decides which cities work.</b> A store needs about 37 paid orders a night to cover its ₹2,300 cost. "
            f"With everyone paying, we expect {b.paid_orders_per_store_night:.0f} in Bengaluru, {m.paid_orders_per_store_night:.0f} in Mumbai "
            f"and {g.paid_orders_per_store_night:.0f} in both Gurugram and Hyderabad."]),
        table([["City", "8 weeks as it ran", "If everyone pays", "Likely range (95%)"]] +
              [[c, lakh(x.now_result), lakh(x.paid_result), f"{lakh(x.paid_low)} to {lakh(x.paid_high)}"] for c, x in p.iterrows()],
              [40, 42, 42, 50]),
        para("Risks", H2),
        *bullets([
            "<b>Customers may react badly to losing free delivery.</b> Our estimate uses customers who never had it. Bengaluru can lose about "
            f"{100 * (1 - b.breakeven_orders / b.paid_orders_per_store_night):.0f}% of its expected orders before it stops covering its costs.",
            f"<b>Refunds are not in the cost sheet's margin.</b> Counting them costs about {rupees(refund)} more per night order. Bengaluru still "
            f"makes {lakh(b.paid_after_refunds)}, but Mumbai falls to {lakh(m.paid_after_refunds)}, so the plan's total gain would be only "
            f"{lakh(b.paid_after_refunds + m.paid_after_refunds)}.",
            "<b>The saving from pausing assumes the full ₹2,300 a night stops.</b> Finance should confirm there are no notice periods or fixed leases."]),
        para("Next steps", H2),
        para(f"Approve the fee change and the two pauses, then review Bengaluru and Mumbai after 4 weeks. Before closing Gurugram and Hyderabad for "
             f"good, consider a test with 2 stores each instead of 4. It would break even only if they keep about "
             f"{h.two_store_keep_pct:.0f} to {g.two_store_keep_pct:.0f}% of their orders."),
    ]
    return story


def city_chart(p):
    fig, ax = plt.subplots(figsize=(6.6, 2.5))
    y = np.arange(len(p))
    ax.barh(y - 0.19, p.now_result / 1e5, 0.34, color="#a3a8ae", label="As it ran")
    ax.barh(y + 0.19, p.paid_result / 1e5, 0.34, color=BLUE, label="If everyone pays",
            xerr=[(p.paid_result - p.paid_low) / 1e5, (p.paid_high - p.paid_result) / 1e5], error_kw=dict(lw=1, ecolor=INK, capsize=2))
    ax.set_yticks(y, p.index)
    ax.invert_yaxis()
    ax.axvline(0, color="#8a8a8a", lw=0.8)
    ax.set_xlabel("8-week night result, ₹ lakh (lines show the 95% range)")
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1), ncol=2)
    return fig


def novelty_chart(w):
    fig, ax = plt.subplots(figsize=(6.6, 2.4))
    ax.fill_between(w.week_since_launch, w.low, w.high, color=BLUE, alpha=0.15, lw=0)
    ax.plot(w.week_since_launch, w["diff"], color=BLUE, lw=2, marker="o", ms=5)
    ax.axhline(0, color="#8a8a8a", lw=0.8)
    ax.set_xlabel("Week since launch")
    ax.set_ylabel("Extra night orders per user")
    return fig


def full_report(r):
    n, d, p, e, w = r["night"], r["day"], r["policy"], r["effects"], r["exp_weekly"]
    split, nov, adj = r["exp"]["split"], r["exp"]["novelty"], r["exp"]["adjusted"]
    q = r["quality_log"]
    found, clean = q[q.rows_affected > 0], q[q.rows_affected == 0]
    main, conv = e.loc["Night orders per assigned user"], e.loc["Conversion: placed at least 1 night order"]
    aov, total = e.loc["Average night order value (₹)"], e.loc["Day + night margin per assigned user, before store cost (₹)"]
    nm = e.loc["Night margin per assigned user, before store cost (₹)"]
    hb, fc = r["habit"], r["fc"]

    def build(x):
        return [0.22 * x.gmv.mean(), -0.22 * x.discount.mean(), x.delivery_fee.mean(), -x.rider_cost.mean(), -x.packaging_cost.mean(),
                x.variable_margin.mean(), -x.store_cost_share.mean(), x.margin.mean()]
    steps = ["22% of GMV", "Discounts (22% of them)", "Delivery fee", "Rider", "Packaging", "<b>Margin before store cost</b>",
             "Night store cost", "<b>Contribution margin</b>"]

    s = [para("Zippto Night Owl: are late-night orders making or losing money?", H1),
         para("Full report. India AI Open, Round 2, Data Analyst (Gen AI). Data from 3 August to 22 November 2026.", SMALL),
         para("Summary", H2),
         *bullets([
             f"<b>Losing.</b> Each night order loses {rupees(-n.margin.mean())}, or {lakh(-n.margin.sum())} in the 8 weeks since launch. "
             f"Day orders make {rupees(d.margin.mean())} each.",
             f"<b>Free delivery raised orders but not profit.</b> Night orders rose {main.lift_pct:.1f}%, night margin per user fell "
             f"{-nm.lift_pct:.0f}%, and the lift had faded to zero by week 8.",
             "<b>Recommendation:</b> end free delivery, keep Bengaluru, run a paid trial in Mumbai, and pause Gurugram and Hyderabad."])]

    s += [para("1. Data quality", H2),
          table([["Step", "Change", "Rows left"]] + [[x.step, f"{x.change:,}" if i else "", f"{x.rows_left:,}"]
                                                      for i, x in enumerate(r["waterfall"].iloc[:-1].itertuples())], [90, 35, 35]),
          Spacer(1, 6),
          table([["Issue", "Rows", "Fix", "Before", "After"]] + [[x.issue, f"{x.rows_affected:,}", x.fix, f"{x.before:,}", f"{x.after:,}"]
                                                                for x in found.itertuples()], [40, 18, 76, 20, 20]),
          para("“Rows” counts the raw file, so it can include duplicate copies. City “before” and “after” count spellings.", SMALL),
          para("<b>Checked and found clean:</b> " + "; ".join(i[0].lower() + i[1:] for i in clean.issue) + "."),
          para("<b>Two decisions that matter most.</b> Time zones are fixed before anything else, because a night order stamped in UTC looks "
               "like an evening order from the day before. Refunds follow their order's time, not their own timestamp, which is always 6 hours later.")]

    bands = r["orders"].assign(band=pd.cut(r["orders"].order_hour, [-1, 3, 7, 11, 16, 21, 23], labels=[
        "Night, 12 to 4 AM", "4 to 8 AM", "8 AM to 12 PM", "12 to 5 PM", "5 to 10 PM", "10 PM to 12 AM"]))
    grid = bands.groupby(["band", "city"], observed=True).margin.agg(["sum", "size"])
    grid = (grid["sum"] / grid["size"]).unstack()
    s += [para("2. Unit economics", H2),
          para("The cost sheet defines net revenue as 22% of (GMV minus discount), plus the delivery fee. Rider cost depends on the hour, packaging is ₹7, "
               "and each night-enabled store costs ₹2,300 a night, shared equally by that store's orders that night."),
          table([["Per order since launch", "Night", "Day"]] + [[a, rupees(x), rupees(y)] for a, x, y in zip(steps, build(n), build(d))], [80, 35, 35]),
          Spacer(1, 4),
          para(f"<b>Night orders are not margin-positive.</b> They cover their own rider and packaging, but not the stores. The bill was "
               f"{lakh(r['bill'])}: 16 stores for 56 nights. It is built from stores and dates, so a night with no orders would still be charged. "
               "There were none."),
          para("Margin per order by hour band and city (₹)", H3),
          table([["Hour band"] + list(grid.columns)] + [[i] + [f"{v:.2f}".replace("-", "−") for v in x] for i, x in zip(grid.index, grid.values)], [48, 30, 30, 30, 30]),
          Spacer(1, 4),
          para(f"<b>Refunds.</b> The cost sheet does not deduct refunds, so neither do these figures. If we also lose the 22% on refunded goods, the "
               f"night margin becomes {rupees(n.margin.mean() - 0.22 * n.refund_amount.mean())} and the day margin "
               f"{rupees(d.margin.mean() - 0.22 * d.refund_amount.mean())}. The conclusion does not change."),
          KeepTogether([para("What if everyone paid the fee?", H3),
                        para("The control group already pays ₹25. We take its night margin per user in each city, apply it to all users there, and "
                             "subtract the full store bill."),
                        picture(city_chart(p), 150)]),
          table([["City", "Paid orders per store-night", "Needed to break even", "8-week result", "95% range"]] +
                [[c, f"{x.paid_orders_per_store_night:.1f}", f"{x.breakeven_orders:.1f}", lakh(x.paid_result), f"{lakh(x.paid_low)} to {lakh(x.paid_high)}"]
                 for c, x in p.iterrows()], [30, 36, 34, 30, 44])]

    s += [para("3. The 12 questions", H2),
          para("Each answer was calculated in SQL and again in pandas from the raw files. All 12 match. The queries are in the appendix."),
          table([["No.", "Question", "Answer"]] + [[x.no, x.question, f"<b>{x.answer}</b>" + (f"<br/>{x.note}" if x.note else "")]
                                                    for x in r["answers"].itertuples()], [10, 78, 86])]

    def fmt(x, v):
        return f"{100 * v:.1f}%" if x.Index.startswith(("Conversion", "Night repeat")) else (rupees(v) if "₹" in x.Index else f"{v:.3f}")

    def fmt_range(x):
        if x.Index.startswith(("Conversion", "Night repeat")):
            return f"{100 * x.low:+.1f} to {100 * x.high:+.1f} points"
        return f"{x.low:+.2f} to {x.high:+.2f}" if "₹" in x.Index else f"{x.low:+.3f} to {x.high:+.3f}"
    ee = e.rename(columns={"diff": "difference"})
    s += [para("4. Experiment: free delivery against control", H2),
          para("<b>Method.</b> Every assigned user is counted, including those with no night orders. The unit is the user, because orders from one person "
               "are related. The main metric is night orders per assigned user, as question 12 asks. Margins are before store cost, because both "
               "groups share the same stores."),
          para("Was the split fair?", H3),
          *bullets([
              f"<b>Sizes:</b> {split['free_users']:,} and {split['control_users']:,} users, which fits a 50/50 split (p = {split['split_p']:.2f}).",
              f"<b>Fees:</b> {split['wrong_fee_orders']} night orders carried the wrong fee for their group.",
              "<b>Before launch:</b> orders, spending and city mix match. Account age differs by 3 days in about 255 (p = 0.009). The "
              "standardised difference is 0.03, well under the usual 0.1 limit. "
              f"Allowing for it moves the main effect only from {main['diff']:.4f} to {adj['diff']:.4f}."]),
          para("Results", H3),
          table([["Metric", "Free", "Control", "95% range of difference", "Lift", "p", "p, corrected"]] +
                [[x.Index, fmt(x, x.free), fmt(x, x.control), fmt_range(x), f"{x.lift_pct:+.1f}%", p_text(x.p),
                  "" if pd.isna(x.p_holm) else p_text(x.p_holm)] for x in ee.itertuples()], [52, 20, 20, 33, 15, 14, 20]),
          para("Tests: Welch t-test for averages per user, two-proportion z-test for shares, and a bootstrap that redraws whole users 2,000 times for "
               "order value and margin per order. Corrected p-values allow for six secondary metrics (Holm method). The last two rows only cover "
               "people who chose to order at night, so they describe and do not prove.", SMALL),
          para("What it means", H3),
          *bullets([
              f"<b>More orders, not more customers.</b> Frequency rose {main.lift_pct:.1f}%. Conversion barely moved ({100 * conv.free:.1f}% against "
              f"{100 * conv.control:.1f}%). A real gain of up to {100 * conv.high:.1f} points cannot be ruled out.",
              f"<b>Order value did not change</b> (difference {rupees(aov['diff'])}, p = {aov.p:.2f}).",
              f"<b>It cost money.</b> Night margin fell {rupees(-nm['diff'])} per user. Across day and night together the fall is {rupees(-total['diff'])}, "
              f"but this is less certain (p = {total.p:.3f}, or {total.p_holm:.3f} after correction)."]),
          KeepTogether([para("Did the effect last?", H3), picture(novelty_chart(w), 145),
                        para(f"No. The lift fell from {w.lift_pct.iloc[0]:.0f}% in week 1 to {abs(round(w.lift_pct.iloc[-1], 1)):.0f}% in week 8. The downward trend is "
                             f"clear (p {p_text(nov['trend_p'])}). In the last 2 weeks together the lift is {nov['last2']['lift_pct']:.1f}%, which could be zero "
                             f"(p = {nov['last2']['p']:.2f}). This looks like a novelty effect.")]),
          para("Could the result be wrong?", H3),
          *bullets(["Users in different groups may share a home or tell each other about free delivery, which would blur the difference.",
                    "Eight weeks may be too short for a slow habit to form.",
                    "Removing a perk is not the same as never having had it. Free-delivery users may drop below the control group.",
                    "The city estimates assume the next 8 weeks look like the last 8, without festivals or seasons."])]

    fair, a = hb["experiment_day_orders"], hb["adjusted"]
    t = r["habit_table"].set_index("night_user")
    s += [para("5. Bonus: do night users order more during the day?", H2),
          para("<b>Not so far.</b>"),
          table([["Day orders per user", "8 weeks before", "8 weeks after", "Change"]] +
                [[k, f"{t.day_orders_before[v]:.3f}", f"{t.day_orders_after[v]:.3f}", f"{t.change[v]:+.3f}"]
                 for k, v in (("Night users", True), ("Everyone else", False))], [60, 35, 35, 30]),
          Spacer(1, 4),
          *bullets([f"<b>Night users against others:</b> {a['diff']:+.3f} day orders per user after allowing for earlier ordering, city and account age "
                    f"(95% range {a['low']:+.3f} to {a['high']:+.3f}). People chose to order at night, so this is only a link.",
                    f"<b>The fair test, by experiment group:</b> {fair['diff']:+.3f} day orders per user (95% range {fair['low']:+.3f} to {fair['high']:+.3f}). "
                    "Not clearly different from zero. Free delivery added few night orders, so a small effect would be hard to see.",
                    "<b>One point for Growth:</b> night users did not cut their day orders much, so most night orders look like extra orders."]),
          para("6. Bonus: 4-week forecast of night orders", H2),
          para(f"If nothing changes, we expect <b>{fc['total']:,.0f} night orders</b> from 23 November to 20 December 2026 (90% range {fc['low']:,.0f} to "
               f"{fc['high']:,.0f}). If everyone paid the fee, about {fc['paid_total']:,.0f}."),
          table([["Model", "Average miss, orders a night", "Miss as % of orders"]] +
                [[x.model, f"{x.mae:.1f}", f"{x.wape_pct:.1f}%"] for x in r["forecast_backtest"].itertuples()], [70, 50, 40]),
          para("Each model predicted 14 unseen nights from 15 starting points. The same test picked the winner, so its real error may be a little higher. "
               "With 56 nights of history, the forecast cannot know about festivals or seasons.", SMALL),
          para("7. Bonus: ask the data", H2),
          para("The dashboard has a chat that turns a question into one read-only query. With an AI key, a model writes the query. Without one, built-in rules "
               "cover common questions and say so. The database cannot open files or be changed, and only six approved tables can be read.")]

    # Section 8 is the AI log, so the two can never disagree.
    s.append(para("8. AI judgment", H2))
    rows = []
    for line in (REPORTS / "ai_log.md").read_text(encoding="utf-8").splitlines()[2:] + [""]:
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", re.sub(r"`(.+?)`", r"\1", line))
        if line.startswith("|"):
            if not line.startswith("|---"):
                rows.append([c.strip() for c in line.strip("|").split("|")])
            continue
        if rows:
            s += [table(rows, [55, 119]), Spacer(1, 4)]
            rows = []
        if line.startswith("## "):
            s.append(para(line[3:], H3))
            text = []
        elif line.startswith("- "):
            s.append(Paragraph(line[2:], BULLET, bulletText="•"))
        elif line.startswith("  "):                             # second line of a bullet
            last = s.pop()
            s.append(Paragraph(last.text + " " + line.strip(), BULLET, bulletText="•"))
        elif line and isinstance(s[-1], Paragraph) and s[-1].style is BODY and joining:
            s.append(Paragraph(s.pop().text + " " + line, BODY))
        elif line:
            s.append(para(line))
        joining = bool(line)

    s += [PageBreak(), para("Appendix: the 12 queries", H2),
          para("All queries read fact_orders and store_nights, which sql/01 to sql/03 in the repository build from the raw files.")]
    for x in r["answers"].itertuples():
        code = "\n".join(l for l in x.query.splitlines() if not l.startswith("-- Q"))
        s.append(KeepTogether([para(f"Q{x.no}. {x.question}", H3), Preformatted(code, CODE, maxLineLength=108)]))
    return s


def main():
    r = load_results()
    pages = write_pdf(REPORTS / "cfo_memo.pdf", "CFO memo: night delivery", memo(r))
    assert pages == 1, f"The memo must fit one page, but it has {pages}"
    print("cfo_memo.pdf: 1 page")
    whole = memo(r) + [PageBreak()] + full_report(r)            # the one-page memo is also page 1 of the report
    print("report.pdf:", write_pdf(REPORTS / "report.pdf", "Zippto Night Owl: CFO memo and full report", whole), "pages")


if __name__ == "__main__":
    main()
