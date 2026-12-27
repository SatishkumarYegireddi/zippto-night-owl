"""Zippto Night Owl dashboard.   Run:  streamlit run app/dashboard.py"""
import streamlit as st

import views
from metrics import HOUR_BANDS, REPORTS, filter_orders, load_orders

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")

overview = st.Page(views.overview, title="Overview", icon=":material/dashboard:", default=True)
economics = st.Page(views.economics, title="Unit economics", icon=":material/payments:", url_path="unit-economics")
experiment = st.Page(views.experiment, title="Experiment", icon=":material/science:", url_path="experiment")
answers = st.Page(views.answers, title="Answers and data quality", icon=":material/fact_check:", url_path="answers")
bonus = st.Page(views.bonus, title="Habit, forecast and chat", icon=":material/forum:", url_path="bonus")
page = st.navigation([overview, economics, experiment, answers, bonus])

with st.sidebar:
    st.caption("Reports")
    for label, name in [("CFO memo (PDF)", "cfo_memo.pdf"), ("Full report (PDF)", "report.pdf")]:
        if (REPORTS / name).exists():
            st.download_button(label, (REPORTS / name).read_bytes(), name, "application/pdf", width="stretch")

# Streamlit forgets a filter when its page is left. Writing the value back keeps it.
for key in ("cities", "bands", "weeks", "groups"):
    if key in st.session_state:
        st.session_state[key] = st.session_state[key]

if page in (overview, economics):
    st.title("Are late-night orders making or losing money?" if page == overview else page.title)
    if page == overview:
        views.headline()
    orders = load_orders()
    a, b, c, d = st.columns(4)
    cities = a.multiselect("City", sorted(orders.city.unique()), placeholder="All cities", key="cities")
    bands = b.multiselect("Hour band (IST)", list(HOUR_BANDS), placeholder="All hours", key="bands")
    groups = c.multiselect("Experiment group", views.GROUP_NAMES, placeholder="Both groups", key="groups")
    if "weeks" not in st.session_state:
        st.session_state["weeks"] = (9, 16)
    weeks = d.slider("Weeks (night delivery launched in week 9)", 1, 16, key="weeks")
    st.session_state["filtered"] = filter_orders(orders, cities, bands, weeks, groups)

page.run()
