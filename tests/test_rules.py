"""Edge cases, on a tiny made-up dataset where every right answer is known by hand."""
import json

import pytest

import pipeline

HEAD = ("order_id,customer_id,store_id,rider_id,city,created_at,source_system,status,gmv,discount,delivery_fee,"
        "promo_code,promised_minutes,delivered_minutes,is_test\n")


def order(oid, when, city="Mumbai", gmv=100, status="DELIVERED", store="S1", customer="C1", test=False, fee=25):
    source = "legacy_pos" if when.endswith("Z") else "app"
    minutes = 10.0 if status == "DELIVERED" else ""
    return f"{oid},{customer},{store},R1,{city},{when},{source},{status},{gmv},0,{fee},,10,{minutes},{test}\n"


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    d = tmp_path_factory.mktemp("raw")
    rows = [
        order("DAY_2359", "2026-09-28 23:59:59"),
        order("NIGHT_0000", "2026-09-29 00:00:00"),
        order("NIGHT_0359", "2026-09-29 03:59:59"),
        order("DAY_0400", "2026-09-29 04:00:00"),
        order("UTC_1830", "2026-09-28T18:30:00Z"),             # = 29 Sep 00:00 IST, night
        order("UTC_2230", "2026-09-28T22:30:00Z"),             # = 29 Sep 04:00 IST, day
        order("BEFORE_LAUNCH", "2026-09-27 23:59:59"),
        order("AT_LAUNCH", "2026-09-28 00:00:00"),
        # The same order from both systems, with a different spelling: one must stay.
        order("TWICE", "2026-09-30 12:00:00", city="Bombay"),
        order("TWICE", "2026-09-30T06:30:00Z", city="mumbai "),
        # Two real refunds for one order, one of them repeated in the file.
        order("REFUNDED_ORDER", "2026-09-30 01:00:00", gmv=500),
        order("REFUNDED_ORDER-R", "2026-09-30 07:00:00", gmv=-100, status="REFUNDED", fee=0),
        order("REFUNDED_ORDER-R", "2026-09-30T01:30:00Z", gmv=-100, status="REFUNDED", fee=0),
        order("ORPHAN-R", "2026-09-30 07:00:00", gmv=-50, status="REFUNDED", fee=0),
        order("TEST", "2026-09-30 12:00:00", gmv=1, test=True),
        order("CANCELLED", "2026-09-30 12:00:00", status="CANCELLED"),
    ]
    (d / "orders.csv").write_text(HEAD + "".join(rows))
    (d / "customers.csv").write_text("customer_id,city,signup_date\nC1,Mumbai,2026-01-01\nC2,Mumbai,2026-01-01\n")
    # S1 sells at night. S2 is open but sells nothing. S3 is closed at night.
    (d / "stores.csv").write_text("store_id,city,night_enabled\nS1,Mumbai,True\nS2,Mumbai,True\nS3,Mumbai,False\n")
    (d / "riders.csv").write_text("rider_id,city\nR1,Mumbai\n")
    (d / "experiment_assignment.csv").write_text(
        "customer_id,experiment_group,assigned_at\nC1,free_delivery,2026-09-28\nC2,control,2026-09-28\n")
    (d / "cost_rider_by_hour.csv").write_text("hour,rider_cost_per_order\n" + "".join(f"{h},{58 if h < 4 else 34}\n" for h in range(24)))
    (d / "cost_sheet.json").write_text(json.dumps({"gross_margin_on_goods": 0.22, "packaging_cost_per_order": 7.0,
                                                   "night_store_cost_per_store_per_night_inr": 2300.0, "notes": ""}))
    return pipeline.build(d)


def value(con, column, order_id):
    return con.execute(f"SELECT {column} FROM fact_orders WHERE order_id = ?", [order_id]).fetchone()[0]


@pytest.mark.parametrize("order_id, is_night", [("DAY_2359", False), ("NIGHT_0000", True), ("NIGHT_0359", True),
                                                ("DAY_0400", False), ("UTC_1830", True), ("UTC_2230", False)])
def test_night_boundaries(con, order_id, is_night):
    assert value(con, "is_night", order_id) is is_night


def test_utc_moves_to_the_next_date(con):
    assert str(value(con, "placed_at", "UTC_1830")) == "2026-09-29 00:00:00"


def test_launch_boundary(con):
    assert value(con, "since_launch", "BEFORE_LAUNCH") is False
    assert value(con, "since_launch", "AT_LAUNCH") is True
    assert value(con, "week_no", "BEFORE_LAUNCH") == 8 and value(con, "week_no", "AT_LAUNCH") == 9


def test_duplicate_kept_once_and_city_fixed(con):
    assert con.execute("SELECT count(*), min(city) FROM fact_orders WHERE order_id = 'TWICE'").fetchone() == (1, "Mumbai")


def test_repeated_refund_subtracted_once(con):
    assert value(con, "refund_amount", "REFUNDED_ORDER") == 100


def test_orphan_refund_does_not_become_an_order(con):
    assert con.execute("SELECT count(*) FROM fact_orders WHERE order_id LIKE 'ORPHAN%'").fetchone()[0] == 0
    log = pipeline.quality_log(con).set_index("issue")
    assert log.rows_affected["Refund with no matching clean order"] == 1


def test_test_and_cancelled_orders_removed(con):
    assert con.execute("SELECT count(*) FROM fact_orders WHERE order_id IN ('TEST', 'CANCELLED')").fetchone()[0] == 0


def test_store_with_no_orders_is_still_charged(con):
    # 28, 29 and 30 September x 2 open stores. S3 is closed at night, so it is not charged.
    nights, bill, idle = con.execute(
        "SELECT count(*), sum(store_cost), count(*) FILTER (WHERE night_orders = 0) FROM store_nights WHERE store_id <> 'S3'").fetchone()
    assert (nights, bill, idle) == (6, 13800, 3)
    assert con.execute("SELECT count(*) FROM store_nights WHERE store_id = 'S3'").fetchone()[0] == 0


def test_store_cost_is_shared_not_repeated(con):
    shared = con.execute("SELECT sum(store_cost_share) FROM fact_orders").fetchone()[0]
    assert shared == pytest.approx(3 * 2300)                # S1's three nights, each charged exactly once


def test_margin_by_hand(con):
    # 22% x 100 + 25 fee - 34 rider - 7 packaging = 6 for a day order
    assert value(con, "margin", "DAY_2359") == pytest.approx(6)


def test_assigned_user_with_no_orders_counts(con):
    row = con.execute((pipeline.ROOT / "sql/questions/q12.sql").read_text()).df().iloc[0]
    assert row.control_users == 1 and row.control_night_orders == 0
