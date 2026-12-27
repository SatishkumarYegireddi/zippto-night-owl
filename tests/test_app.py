"""Opens every dashboard page the way a visitor would, and tries awkward filters."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "dashboard.py")
PAGES = ["overview", "economics", "experiment", "answers", "bonus"]


def page_script(name):
    """Runs one page with its filtered data ready, as dashboard.py does."""
    import streamlit as st
    import views
    from metrics import filter_orders, load_orders
    s = st.session_state
    s["filtered"] = filter_orders(load_orders(), s.get("cities"), s.get("bands"), s.get("weeks", (9, 16)), s.get("groups"))
    getattr(views, name)()


def open_page(name, **filters):
    at = AppTest.from_function(page_script, args=(name,), default_timeout=60)
    for key, value in filters.items():
        at.session_state[key] = value
    return at.run()


def test_home_page_and_filters():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    numbers = {m.label: m.value for m in at.metric}
    assert numbers["Orders"] == "173,726"
    at.multiselect(key="bands").set_value(["Night, 12 to 4 AM"]).run()
    numbers = {m.label: m.value for m in at.metric}
    assert numbers["Orders"] == "29,343" and numbers["Margin per order"] == "−₹21.52" and numbers["Repeat rate"] == "85.7%"


@pytest.mark.parametrize("name", PAGES)
def test_every_page_opens(name):
    assert not open_page(name).exception


@pytest.mark.parametrize("name", ["overview", "economics"])
@pytest.mark.parametrize("filters", [
    {"bands": ["Night, 12 to 4 AM"], "weeks": (1, 8)},            # nothing matches
    {"weeks": (1, 1)}, {"cities": ["Hyderabad"], "groups": ["Free delivery"], "weeks": (16, 16)},
    {"bands": ["Morning, 8 AM to 12 PM"]}, {"weeks": (1, 16)},
])
def test_awkward_filters(name, filters):
    at = open_page(name, **filters)
    assert not at.exception
    if filters.get("weeks") == (1, 8):
        assert "No orders match" in at.info[0].value


def test_drill_down_to_one_store():
    at = open_page("overview")
    at.selectbox(key="drill_city").set_value("Gurugram").run()
    at.selectbox(key="drill_store").set_value("SGUR00").run()
    assert not at.exception


@pytest.mark.parametrize("question", ["Which city is losing the most money at night?", "Why are night margins negative?", "Is free delivery profitable?"])
def test_chat_examples(question):
    at = open_page("bonus", example=question)
    assert not at.exception and any("See the query" in e.label for e in at.expander)
