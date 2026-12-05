import json
from pathlib import Path
import re

import pandas as pd
import streamlit as st


ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "src" / "static"
PAGES = (
    "ER Model",
    "Database Creation & Sample Data",
    "SQL Queries",
    "Client & Administrator Features",
    "Booking Transaction",
    "Concurrency Test",
    "Administrator Analytics",
    "Live Web App",
)
LIVE_APP = len(PAGES) - 1
PAGE_KEY = "presentation_section"
QUERY_TITLES = (
    "Search screenings",
    "Client purchase history",
    "Revenue by movie",
    "Remaining capacity",
    "Clients who bought more than one ticket",
)


def current_section():
    if PAGE_KEY not in st.session_state:
        go_to(LIVE_APP)
    with st.sidebar:
        st.markdown("### Presentation")
        return st.radio(
            "Presentation section", range(len(PAGES)), index=None, key=PAGE_KEY,
            format_func=lambda index: f"{index + 1}. {PAGES[index]}",
            label_visibility="collapsed",
        )


def go_to(section):
    st.session_state[PAGE_KEY] = section


def sample_data():
    return json.loads(Path(__file__).with_name("presentation_sample.json").read_text(encoding="utf-8"))


def sample_table(result):
    st.dataframe(pd.DataFrame(result["rows"], columns=result["columns"]), hide_index=True)


def query_source():
    source = (ROOT / "queries.sql").read_text(encoding="utf-8")
    return re.split(r"(?m)^-- QUERY \d+: ", source)[1:]


def er_model():
    st.image(str(ASSETS / "er-model.webp"), width="stretch")
    st.download_button(
        "Download ER diagram", (ROOT / "ER_diagram.pdf").read_bytes(),
        file_name="ER_diagram.pdf", mime="application/pdf", icon=":material/download:",
    )
    st.markdown("""
    - **Users** are clients or administrators. Clients can register payment methods and make purchases.
    - A **screening** connects one film to one room, date and start time. Its language must be available for that film.
    - Each **purchase** belongs to one client and one screening. It records the quantity, total and optional saved payment method.
    """)


def data_setup():
    st.code(
        "CREATE DATABASE cinema_db CHARACTER SET utf8mb4;\n"
        "USE cinema_db;\nSOURCE schema.sql;\nSOURCE data.sql;",
        language="sql",
    )
    sample = sample_data()
    counts = sample["counts"]
    for items in (("Movies", "Theaters", "Screenings"), ("Clients", "Payment methods", "Purchases")):
        for column, item in zip(st.columns(len(items)), items):
            column.metric(item, counts[item], border=True)
    st.caption("Sample data loaded into a clean MySQL database, with one administrator account.")
    previews = sample["previews"]
    for tab, label in zip(st.tabs(list(previews)), previews):
        with tab:
            sample_table(previews[label])


def sql_queries():
    selected = st.selectbox("Query", QUERY_TITLES)
    index = QUERY_TITLES.index(selected)
    source = query_source()[index]
    description, _, sql = source.partition("\n")
    st.write(description)
    st.code(sql.strip(), language="sql")
    st.subheader("Result")
    st.caption("Recorded from the original sample database.")
    sample_table(sample_data()["queries"][index])


def client_and_admin():
    client, admin = st.tabs(["Client", "Administrator"])
    with client:
        st.markdown("Browse films, filter screenings, book tickets, view purchases and manage saved payment methods.")
        st.image(str(ASSETS / "presentation-client.webp"), caption="Example checkout", width="content")
    with admin:
        st.markdown("Schedule screenings, check remaining seats and review sales by movie.")
        st.image(str(ASSETS / "presentation-admin.webp"), caption="Example admin dashboard", width="stretch")
    st.caption("MySQL determines the account role at sign-in.")


def booking_transaction():
    st.code(
        "START TRANSACTION;\n"
        "SELECT max_capacity FROM Theaters WHERE room_id = ? FOR UPDATE;\n"
        "SELECT 1 FROM Schedule\n"
        "WHERE room_id = ? AND screening_date = ? AND screening_time = ?\n"
        "FOR UPDATE;",
        language="sql",
    )
    st.markdown("""
    1. Lock the theater row, then the selected screening.
    2. Read committed sales and check capacity. Validate the saved payment method when one is selected.
    3. Calculate the price and insert the purchase. The sales view recalculates the total from committed purchases.
    4. **Commit** the purchase on success or **roll back** if any step fails.
    """)
    st.caption("The lock makes a second buyer wait until the first transaction finishes before checking capacity.")


def concurrency_test():
    capacity, before, after = st.columns(3)
    capacity.metric("Room capacity", 10, border=True)
    before.metric("Sold before", 9, border=True)
    after.metric("Sold after", 10, border=True)
    st.markdown("""
    **Dune: Part Two · Room 99 · 25 November 2026 at 21:00**

    Two independent browser sessions requested the last ticket. One purchase succeeded and the other was rejected.
    MySQL contained exactly two purchase rows afterwards, the original nine-ticket purchase and the new one-ticket purchase.
    """)
    with st.expander("Reproduce the test"):
        st.markdown("""
        1. Load `schema.sql` and `data.sql` into a fresh demo database.
        2. Open Movie Theater in two independent browser sessions and sign in as Carla and Yara.
        3. Select the same screening in both sessions and confirm one ticket in each.
        4. Check the two outcomes and open the admin capacity report to verify that Room 99 has no seats left.
        """)
    st.caption("Recorded result from the isolated concurrency test.")


def analytics():
    result = sample_data()["queries"][2]
    data = pd.DataFrame(result["rows"], columns=["Movie", "Purchases", "Revenue (€)"])
    st.caption("Revenue from the original sample database. Open Sales by film in the live administrator panel for current totals.")
    st.metric("Total sample revenue", f"€{data['Revenue (€)'].sum():,.2f}", border=True)
    st.bar_chart(data, x="Movie", y="Revenue (€)", horizontal=True, sort="-Revenue (€)")
    st.dataframe(data, hide_index=True)
    with st.expander("SQL behind the report"):
        st.code(query_source()[2].partition("\n")[2].strip(), language="sql")


def render_section(section):
    content = (er_model, data_setup, sql_queries, client_and_admin, booking_transaction,
               concurrency_test, analytics)
    with st.container(key="presentation-slide"):
        st.caption(f"FINAL PRESENTATION · {section + 1} / {len(PAGES)}")
        st.title(PAGES[section])
        content[section]()
        st.divider()
        previous, following = st.columns(2)
        if section:
            previous.button("Previous", icon=":material/arrow_back:", on_click=go_to, args=(section - 1,))
        with following:
            with st.container(horizontal=True, horizontal_alignment="right"):
                st.button(
                    "Open live web app" if section + 1 == LIVE_APP else "Next",
                    icon=":material/arrow_forward:", type="primary",
                    on_click=go_to, args=(section + 1,),
                )
