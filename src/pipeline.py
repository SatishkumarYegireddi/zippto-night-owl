"""Step 1 of 4: raw files -> clean tables -> the 12 answers.

Run:  python src/pipeline.py
Reads  data/raw/*            (the competition files, never changed)
Writes data/*.parquet, data/quality_log.csv, data/waterfall.csv, reports/answer_table.csv
"""
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data"
REPORTS = ROOT / "reports"


def build(raw_dir=RAW):
    """Run the three SQL files in order and return the DuckDB connection."""
    con = duckdb.connect()
    for name in ["01_load.sql", "02_clean.sql", "03_margin.sql"]:
        sql = (ROOT / "sql" / name).read_text(encoding="utf-8")
        con.execute(sql.replace("{raw}", str(raw_dir).replace("'", "''")))
    return con


def one(con, sql):
    """Return a single number from a query."""
    return con.execute(sql).fetchone()[0]


def waterfall(con):
    """Row counts from the raw file down to clean delivered orders."""
    raw = one(con, "SELECT count(*) FROM raw_orders")
    refunds = one(con, "SELECT count(*) FROM raw_orders WHERE status = 'REFUNDED'")
    dedup = one(con, "SELECT count(*) FROM orders_dedup")
    tests = one(con, "SELECT count(*) FROM orders_dedup WHERE is_test")
    undelivered = one(con, "SELECT count(*) FROM orders_dedup WHERE NOT is_test AND status <> 'DELIVERED'")
    final = one(con, "SELECT count(*) FROM fact_orders")
    steps = [
        ("Raw rows in orders.csv", raw, raw),
        ("Move refund rows to their own table", -refunds, raw - refunds),
        ("Remove duplicate order rows", dedup - (raw - refunds), dedup),
        ("Remove test orders", -tests, dedup - tests),
        ("Remove cancelled orders", -undelivered, dedup - tests - undelivered),
        ("Clean delivered orders", final, final),
    ]
    return pd.DataFrame(steps, columns=["step", "change", "rows_left"])


def quality_log(con):
    """Every issue we looked for, including the ones that turned out to be clean."""
    def n(sql):
        return int(one(con, sql))

    raw = n("SELECT count(*) FROM raw_orders")
    refunds_raw = n("SELECT count(*) FROM raw_orders WHERE status='REFUNDED'")
    refunds_clean = n("SELECT coalesce(sum(refund_rows),0) FROM refunds")
    orders_raw = raw - refunds_raw
    dedup = n("SELECT count(*) FROM orders_dedup")
    tests = n("SELECT count(*) FROM orders_dedup WHERE is_test")
    not_delivered = n("SELECT count(*) FROM orders_dedup WHERE NOT is_test AND status<>'DELIVERED'")
    exact = n("""SELECT count(*) - (SELECT count(*) FROM (SELECT DISTINCT * FROM raw_orders WHERE status<>'REFUNDED'))
                 FROM raw_orders WHERE status<>'REFUNDED'""")
    utc = n("SELECT count(*) FROM orders_ist WHERE is_utc")
    spell = n("SELECT count(*) FROM orders_ist WHERE raw_city IS DISTINCT FROM city")
    spellings = n("SELECT count(DISTINCT city) FROM raw_orders")
    naive_night = n("""SELECT count(*) FROM orders_dedup
                       WHERE NOT is_test AND status='DELIVERED'
                         AND CAST(substr(raw_created_at,1,10) AS DATE) >= DATE '2026-09-28'
                         AND CAST(substr(raw_created_at,12,2) AS INT) < 4""")
    true_night = n("SELECT count(*) FROM fact_orders WHERE is_night AND since_launch")
    flips = n("""SELECT count(*) FROM fact_orders
                 WHERE refund_amount > 0 AND is_night <> (hour(placed_at + INTERVAL 6 HOUR) < 4)""")

    # issue, rows affected, fix, count before, count after, why it matters
    rows = [
        ("Refunds stored as negative rows", refunds_raw,
         "Moved to a refunds table and joined back to the original order (id without '-R')",
         raw, orders_raw, "Would add fake orders and pull down average order value"),
        ("Duplicate order rows", orders_raw - dedup,
         f"Kept one row per order_id. Only {exact:,} are exact copies; the rest differ in city spelling or time format",
         orders_raw, dedup, "Would count the same order twice"),
        ("Duplicate refund rows", refunds_raw - refunds_clean,
         "Kept one row per refund id", refunds_raw, refunds_clean, "Would subtract the same refund twice"),
        ("Test orders", n("SELECT count(*) FROM raw_orders WHERE is_test"),
         f"Removed using is_test. {tests:,} were left after removing duplicates",
         dedup, dedup - tests, "₹1 orders by a QA account are not real sales"),
        ("Cancelled orders", n("SELECT count(*) FROM raw_orders WHERE status='CANCELLED'"),
         f"Removed, because the questions use delivered orders. {not_delivered:,} real ones after removing duplicates",
         dedup - tests, dedup - tests - not_delivered, "No sale and no delivery cost"),
        ("Timestamps in UTC", utc, "Added 5h30m to rows ending in 'Z'. Other rows were already IST",
         utc, 0, f"Without this, {naive_night:,} night orders would be counted instead of {true_night:,}"),
        ("City spelling variants", spell, f"Mapped {spellings} spellings to 4 official names",
         spellings, n("SELECT count(DISTINCT city) FROM fact_orders"), "City totals would be split"),
        ("Refund time differs from order time", flips,
         "Refund counted in the period of its ORDER, not its own timestamp (always 6 hours later)",
         flips, 0, "These refunds would switch between night and day"),
        # Checks that found nothing. We keep them so new data is checked too.
        ("Unknown city spelling", n("SELECT count(*) FROM orders_ist WHERE city IS NULL"), "None found", 0, 0, "Check only"),
        ("Unreadable timestamp", n("SELECT count(*) FROM orders_ist WHERE placed_at IS NULL"), "None found", 0, 0, "Check only"),
        ("Copies of one order that disagree on money, status or time",
         n("""SELECT count(*) FROM (SELECT order_id FROM orders_ist WHERE status<>'REFUNDED' GROUP BY order_id
              HAVING count(DISTINCT (gmv, discount, delivery_fee, status, placed_at, store_id, customer_id,
                                     promised_minutes, coalesce(delivered_minutes,-1))) > 1)"""),
         "None found", 0, 0, "Check only"),
        ("Order city differs from store city",
         n("SELECT count(*) FROM fact_orders f JOIN stores s USING (store_id) WHERE s.city<>f.city"), "None found", 0, 0, "Check only"),
        ("Unknown customer, store or rider",
         n("""SELECT count(*) FROM fact_orders f WHERE customer_id NOT IN (SELECT customer_id FROM customers)
              OR store_id NOT IN (SELECT store_id FROM stores) OR rider_id NOT IN (SELECT rider_id FROM riders)"""),
         "None found", 0, 0, "Check only"),
        ("Refund with no matching clean order",
         n("SELECT count(*) FROM refunds WHERE original_order_id NOT IN (SELECT order_id FROM fact_orders)"), "None found", 0, 0, "Check only"),
        ("Refund larger than the order", n("SELECT count(*) FROM fact_orders WHERE refund_amount > gmv + 0.01"), "None found", 0, 0, "Check only"),
        ("Delivered order with no delivery time", n("SELECT count(*) FROM fact_orders WHERE delivered_minutes IS NULL"), "None found", 0, 0, "Check only"),
        ("Zero or negative GMV or delivery time", n("SELECT count(*) FROM fact_orders WHERE gmv<=0 OR delivered_minutes<=0"), "None found", 0, 0, "Check only"),
        ("Customer missing from the experiment, or assigned twice",
         n("""SELECT (SELECT count(*) FROM customers WHERE customer_id NOT IN (SELECT customer_id FROM experiment))
                   + (SELECT count(*) - count(DISTINCT customer_id) FROM experiment)"""), "None found", 0, 0, "Check only"),
        ("Night order before launch or at a store closed at night",
         n("""SELECT count(*) FROM fact_orders f JOIN stores s USING (store_id)
              WHERE is_night AND (NOT since_launch OR NOT night_enabled)"""), "None found", 0, 0, "Check only"),
        ("Open store-nights with no orders", n("SELECT count(*) FROM store_nights WHERE night_orders=0"),
         "None found, but the cost table would still charge them", 0, 0, "Check only"),
    ]
    return pd.DataFrame(rows, columns=["issue", "rows_affected", "fix", "before", "after", "why_it_matters"])


# How each answer is written out in words, from its query result.
ANSWER_TEXT = {
    1: lambda d: f"{d.delivered_orders[0]:,}",
    2: lambda d: "; ".join(f"({r.city_rank}) {r.city} ₹{r.net_gmv:,.0f}" for r in d.itertuples()),
    3: lambda d: f"{d.night_share_pct[0]:.2f}%",
    4: lambda d: "; ".join(f"{r.period} ₹{r.avg_order_value:,.2f}" for r in d.itertuples()),
    5: lambda d: "; ".join(f"{r.period} {r.on_time_pct:.2f}%" for r in d.itertuples()),
    6: lambda d: "; ".join(f"{r.period} {money(r.margin_per_order)}" for r in d.itertuples()),
    7: lambda d: f"{d.city[0]} ({money(d.margin_per_night_order[0])} per night order)",
    8: lambda d: f"{d.night_repeat_rate_pct[0]:.2f}%",
    9: lambda d: "; ".join(f"{r.period} {r.refund_rate_pct:.2f}%" for r in d.itertuples()),
    10: lambda d: f"{d.duplicate_order_rows[0]:,}",
    11: lambda d: f"{d.utc_rows[0]:,}",
    12: lambda d: (f"Free delivery {d.free_orders_per_user[0]:.4f}; control "
                   f"{d.control_orders_per_user[0]:.4f}; lift {d.lift_pct[0]:+.2f}%"),
}
NOTES = {
    5: "Night promises 15 minutes and day promises 10, so the two are not like for like.",
    6: "Follows the cost sheet, which does not deduct refunds. Includes the full night store bill.",
    10: lambda d: (f"Order rows only. {d.duplicate_refund_rows[0]:,} repeated refund rows were also removed "
                   f"({d.duplicate_order_rows[0] + d.duplicate_refund_rows[0]:,} rows in total)."),
    11: "Counted on the raw file before any cleaning.",
    12: "Divided by all assigned users, including those with no night orders.",
}


def money(x):
    return f"-₹{abs(x):,.2f}" if x < 0 else f"₹{x:,.2f}"


def answer_questions(con):
    """Run q01..q12 and return ({number: result table}, answer table)."""
    results, rows = {}, []
    for i in range(1, 13):
        sql = (ROOT / "sql" / "questions" / f"q{i:02d}.sql").read_text(encoding="utf-8").strip()
        df = con.execute(sql).df()
        results[i] = df
        question = sql.splitlines()[0].split(". ", 1)[1]
        note = NOTES.get(i, "")
        if callable(note):
            note = note(df)
        rows.append({"no": i, "question": question, "answer": ANSWER_TEXT[i](df),
                     "note": note, "query": sql})
    return results, pd.DataFrame(rows)


def main():
    con = build()
    waterfall(con).to_csv(DATA / "waterfall.csv", index=False)
    log = quality_log(con)
    log.to_csv(DATA / "quality_log.csv", index=False)

    results, table = answer_questions(con)
    from check_answers import compare        # the independent pandas version
    table["checked"] = compare(results)
    table.to_csv(REPORTS / "answer_table.csv", index=False)

    # Small files for the live app. rider_id, promo code etc. are not needed there.
    con.execute(f"""COPY (SELECT order_id, customer_id, store_id, city, placed_at, order_date, order_hour, week_no,
                          is_night, since_launch, experiment_group, gmv, discount, delivery_fee, refund_amount,
                          on_time, net_revenue, rider_cost, packaging_cost, variable_margin,
                          store_cost_share, margin
                   FROM fact_orders ORDER BY placed_at, order_id)
                   TO '{DATA}/fact_orders.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"COPY (SELECT * FROM store_nights ORDER BY night, store_id) TO '{DATA}/store_nights.parquet' (FORMAT parquet)")
    con.execute(f"""COPY (SELECT c.customer_id, c.city, c.signup_date, e.experiment_group
                   FROM customers c JOIN experiment e USING (customer_id) ORDER BY 1)
                   TO '{DATA}/users.parquet' (FORMAT parquet, COMPRESSION zstd)""")

    print(waterfall(con).to_string(index=False))
    print(log[["issue", "rows_affected"]].to_string(index=False))
    print(table[["no", "answer", "checked"]].to_string(index=False))


if __name__ == "__main__":
    main()
