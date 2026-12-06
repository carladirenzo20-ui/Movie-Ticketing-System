from collections import defaultdict
from contextlib import contextmanager
from datetime import date, time, timedelta
from decimal import Decimal
from html import escape
import logging
from pathlib import Path
from typing import NamedTuple

import pandas as pd
import streamlit as st
from mysql.connector import Error

from admin import revenue_by_movie_query, schedule_screening
from client import (
    BookingError,
    add_pay_met_query,
    book_tickets,
    del_pay_met_query,
    prev_purch_query,
    priced_screening_row,
    src_mov_screens_query,
    view_pay_met_query,
)
from database import authenticate, connector
from presentation import LIVE_APP, current_section, render_section


logger = logging.getLogger(__name__)
POSTERS = {
    "Inception": "inception",
    "Interstellar": "interstellar",
    "Parasite": "parasite",
    "Avatar: The Way of Water": "avatar",
    "Oppenheimer": "oppenheimer",
    "Dune: Part Two": "dune",
    "Amélie": "amelie",
    "The Last Lantern": "lantern",
}
FEATURED_TITLE = "Dune: Part Two"


class Screening(NamedTuple):
    title: str
    room: int
    day: date
    starts: timedelta
    language: str
    price: Decimal
    available: int
    is_3d: bool
    enhanced_sound: bool
    movie_id: int
    runtime: int
    release_date: date
    description: str | None
    capacity: int
    sold: int

    @property
    def year(self):
        return self.release_date.year

    @property
    def key(self):
        return self.room, self.day, self.starts


@contextmanager
def database():
    db = connector()
    if db is None:
        st.error("Could not connect to MySQL. Check the database setup and connection settings.")
        st.stop()
    try:
        yield db
    except Error:
        logger.exception("MySQL operation failed")
        st.error("The database operation failed. Refresh to check the latest data.")
    finally:
        db.close()


def fetch_rows(db, query, params=None):
    try:
        with db.cursor(buffered=True) as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()
    finally:
        db.rollback()


def write_rows(db, query, params):
    try:
        with db.cursor(buffered=True) as cursor:
            cursor.execute(query, params)
            affected = cursor.rowcount
        db.commit()
        return affected
    except Exception:
        db.rollback()
        raise


def screenings(db, title=None, genre=None, language=None, day=None, starts=None):
    query = src_mov_screens_query(title, genre, language, day, starts, include_movie_details=True)
    params = {"t": f"%{title}%", "g": genre, "l": language, "sd": day, "st": starts}
    return [Screening(*priced_screening_row(row)) for row in fetch_rows(db, query, params)]


def genres_by_movie(db):
    genres = defaultdict(list)
    for movie_id, genre in fetch_rows(db, "SELECT movie_id, genre FROM Movie_Genres ORDER BY genre"):
        if genre == "Science Fiction":
            genre = "Sci-Fi"
        if genre not in genres[movie_id]:
            genres[movie_id].append(genre)
    return genres


def show_table(rows, columns):
    if not rows:
        st.info("No results.")
        return
    st.dataframe(pd.DataFrame(rows, columns=columns), hide_index=True, width="stretch")


def short_date(day):
    return f"{day:%a, %b} {day.day}"


def clock(starts):
    hours, seconds = divmod(int(starts.total_seconds()), 3600)
    minutes, seconds = divmod(seconds, 60)
    if seconds:
        return f"{hours:02}:{minutes:02}:{seconds:02}"
    return f"{hours:02}:{minutes:02}"


def duration(minutes):
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02}m" if hours else f"{minutes}m"


def euros(amount):
    return f"€{amount:,.2f}"


def payment_label(method):
    method_id, kind, reference, _, _ = method
    masked = f" · •••• {reference[-4:]}" if len(reference) > 4 else f" · method #{method_id}"
    return f"{kind}{masked}"


def notify_success(message):
    st.session_state["notice"] = message
    st.rerun()


def navigate(page):
    st.session_state["page"] = page


def sign_out():
    st.session_state.clear()


def clear_filters():
    st.session_state["filter_revision"] = st.session_state.get("filter_revision", 0) + 1


def navigation(account, page):
    with st.container(key="topbar"):
        brand, links, actions = st.columns([1.25, 2, 1.25], vertical_alignment="center")
        with brand:
            st.html("""
                <div class="brand"><span class="brand-mark" aria-hidden="true"></span>
                MOVIE<span>&nbsp;THEATER</span></div>
            """)
        with links:
            with st.container(horizontal=True, horizontal_alignment="center", key="main-nav"):
                st.button(
                    "Now showing", key="nav-films", type="primary" if page == "films" else "tertiary",
                    on_click=navigate, args=("films",),
                )
                if account and account[2] == "admin":
                    st.button(
                        "Manage cinema", key="nav-admin", type="primary" if page == "admin" else "tertiary",
                        on_click=navigate, args=("admin",),
                    )
                elif account:
                    st.button(
                        "My tickets", key="nav-tickets", type="primary" if page == "tickets" else "tertiary",
                        on_click=navigate, args=("tickets",),
                    )
        with actions:
            with st.container(horizontal=True, horizontal_alignment="right", key="nav-account"):
                if account:
                    st.button("Sign out", key="nav-exit", on_click=sign_out)
                else:
                    st.button(
                        "Sign in", key="nav-login", icon=":material/person:",
                        on_click=navigate, args=("signin",),
                    )


def sign_in(db, *, resume=None):
    with st.form("checkout_sign_in" if resume else "sign_in", clear_on_submit=True):
        email = st.text_input("Email", autocomplete="username")
        password = st.text_input("Password", type="password", autocomplete="current-password")
        submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
    if submitted:
        account = authenticate(db, email, password)
        if account is None:
            st.error("Wrong email or password.")
            return
        st.session_state["account"] = account
        if resume and account[2] == "user":
            st.session_state["resume_screening"] = resume
            navigate("films")
        else:
            navigate("admin" if account[2] == "admin" else "films")
        st.rerun()


def feature(film, genres):
    genre = "Sci-Fi" if "Sci-Fi" in genres else next(iter(genres), "")
    metadata = " · ".join(filter(None, (genre, duration(film.runtime), str(film.year))))
    description = film.description or ""
    if film.title == FEATURED_TITLE:
        title = "DUNE<span>PART TWO</span>"
        description = "On Arrakis, Paul Atreides joins the Fremen and confronts a future only he can see."
        css_class = "feature dune-feature"
    else:
        title = escape(film.title)
        css_class = "feature"
    with st.container(key="feature"):
        st.html(f"""
            <section class="{css_class}">
                <div class="feature-content">
                    <div class="feature-label"><span></span> Featured film</div>
                    <h1>{title}</h1>
                    <p class="feature-meta">{escape(metadata)}</p>
                    <p class="feature-description">{escape(description)}</p>
                </div>
            </section>
        """)
        if st.button("See showtimes", type="primary", icon=":material/confirmation_number:", key="hero-showtimes"):
            showtimes_dialog(film.movie_id)


def poster_card(films, genres):
    film = films[0]
    poster = POSTERS.get(film.title)
    genre = "Sci-Fi" if "Sci-Fi" in genres else next(iter(genres), "")
    metadata = " · ".join(filter(None, (genre, duration(film.runtime))))
    first_day = films[0].day
    first_times = sorted({show.starts for show in films if show.day == first_day})
    dates = f"{short_date(first_day)} · {', '.join(map(clock, first_times[:2]))}"
    if len(first_times) > 2:
        dates += " + more"
    image = f'<img src="app/static/{poster}.webp" alt="" loading="lazy">' if poster else ""
    if poster == "lantern" or not poster:
        image += f'<span class="poster-title">{escape(film.title)}</span>'
    with st.container(key=f"poster-{film.movie_id}"):
        st.html(f"""
            <div class="poster-image">
                {image}
                <span class="poster-price">From {euros(min(show.price for show in films))}</span>
            </div>
            <div class="poster-info">
                <h3>{escape(film.title)}</h3>
                <p>{escape(metadata)}</p>
                <p class="poster-date">{escape(dates)}</p>
            </div>
        """)
        if st.button("Showtimes", key=f"showtimes-{film.movie_id}", width="stretch"):
            showtimes_dialog(film.movie_id, tuple(show.key for show in films))


def catalog(db):
    all_films = screenings(db)
    if not all_films:
        st.markdown("## Now showing")
        st.info("The schedule is empty.")
        return
    genres = genres_by_movie(db)
    featured = next((film for film in all_films if film.title == FEATURED_TITLE), all_films[0])
    feature(featured, genres[featured.movie_id])

    with st.container(key="catalog"):
        revision = st.session_state.get("filter_revision", 0)
        heading, search = st.columns([2, 1], vertical_alignment="bottom")
        heading.markdown("## Now showing")
        title = search.text_input("Search films", placeholder="Search films",
                                  label_visibility="collapsed", key=f"catalog-search-{revision}")
        with st.container(key="filters"):
            dates, refinements = st.columns([2.8, 1.3], vertical_alignment="top")
            days = sorted({film.day for film in all_films})
            selected_day = dates.pills(
                "Screening dates", ["All dates", *days], default="All dates",
                format_func=lambda day: short_date(day) if isinstance(day, date) else day,
                label_visibility="collapsed", key=f"catalog-day-{revision}",
            )
            with refinements:
                genre_filter, language_filter, time_filter = st.columns([1.25, 1.3, .8])
                genre_options = sorted({genre for values in genres.values() for genre in values})
                genre = genre_filter.selectbox(
                    "Genre", genre_options, index=None, placeholder="All genres",
                    key=f"catalog-genre-{revision}", label_visibility="collapsed",
                )
                language = language_filter.selectbox(
                    "Language", sorted({film.language for film in all_films}), index=None,
                    placeholder="All languages", key=f"catalog-language-{revision}",
                    label_visibility="collapsed",
                )
                time_key = f"catalog-time-{revision}"
                active_time = st.session_state.get(time_key)
                with time_filter.popover(active_time.strftime("%H:%M") if active_time else "Time",
                                         width="stretch"):
                    starts = st.time_input("Start time", value=None, step=60, key=time_key)
        day = selected_day if isinstance(selected_day, date) else None
        filtered = screenings(db, title.strip(), genre, language, day, starts) if any(
            (title.strip(), genre, language, day, starts)
        ) else all_films

        films = defaultdict(list)
        for show in filtered:
            films[show.movie_id].append(show)
        if not films:
            st.info("No screenings match these filters.")
            st.button("Clear filters", on_click=clear_filters)
            return
        st.caption(f"{len(films)} {'film' if len(films) == 1 else 'films'}")
        poster_order = {title: position for position, title in enumerate(POSTERS)}
        groups = sorted(films.values(), key=lambda shows: poster_order.get(shows[0].title, len(POSTERS)))
        with st.container(key="poster-grid"):
            for start in range(0, len(groups), 5):
                for column, shows in zip(st.columns(5), groups[start:start + 5]):
                    with column:
                        poster_card(shows, genres[shows[0].movie_id])


@st.dialog("Showtimes", width="medium")
def showtimes_dialog(movie_id, visible_keys=None, initial_key=None):
    with database() as db:
        shows = {
            show.key: show for show in screenings(db)
            if show.movie_id == movie_id and (visible_keys is None or show.key in visible_keys)
        }
        if not shows:
            st.info("These screenings are no longer available.")
            return
        film = next(iter(shows.values()))
        st.subheader(film.title)
        st.caption(f"{film.year} · {duration(film.runtime)}")
        if film.description:
            st.write(film.description)

        def showtime_label(key):
            show = shows[key]
            formats = [format_name for enabled, format_name in
                       ((show.is_3d, "3D"), (show.enhanced_sound, "Enhanced sound")) if enabled]
            seats = "Sold out"
            if show.available:
                seats = f"{show.available} {'seat' if show.available == 1 else 'seats'} left"
            return " · ".join([f"{short_date(show.day)} at {clock(show.starts)}", f"Room {show.room}",
                               show.language, *formats, euros(show.price), seats])

        options = list(shows)
        default_key = initial_key or next((key for key, show in shows.items() if show.available), options[0])
        key = st.radio(
            "Choose a screening", options, index=options.index(default_key) if default_key in shows else 0,
            format_func=showtime_label, key=f"selected-show-{movie_id}",
        )
        show = shows[key]
        if not show.available:
            st.info("This screening is sold out. Choose another showtime to book.")
            return
        account = st.session_state.get("account")
        if account is None:
            st.markdown("#### Sign in to book")
            sign_in(db, resume=(movie_id, visible_keys, key))
            return
        if account[2] == "admin":
            st.info("Use a client account to book tickets.")
            return

        client_id = account[1]
        methods = fetch_rows(db, view_pay_met_query, {"i": client_id})
        labels = {None: "Cash", **{method[0]: payment_label(method) for method in methods}}
        left, right = st.columns(2)
        quantity = left.number_input("Tickets", min_value=1, max_value=int(show.available), step=1,
                                     key=f"ticket-quantity-{key}")
        payment = right.selectbox("Payment method", list(labels), format_func=labels.get)
        st.markdown(f"**Total {euros(show.price * quantity)}**")
        if st.button("Confirm purchase", type="primary", width="stretch"):
            try:
                purchase_id, total = book_tickets(db, client_id, *key, quantity, payment)
            except BookingError as err:
                st.warning(str(err))
            else:
                notify_success(
                    f"Purchase #{purchase_id} confirmed for {show.title}. "
                    f"{quantity} {'ticket' if quantity == 1 else 'tickets'} · {euros(total)}."
                )


def payment_methods(db, client_id):
    methods = fetch_rows(db, view_pay_met_query, {"i": client_id})
    if not methods:
        st.info("You have no saved payment methods.")
    for method in methods:
        method_id, _, _, address, expiry = method
        with st.container(border=True):
            info, action = st.columns([3, 1], vertical_alignment="center")
            info.text(payment_label(method))
            info.caption(f"Expires {expiry:%b %Y}" + (f" · {address}" if address else ""))
            if action.button("Remove", key=f"remove-payment-{method_id}", width="stretch"):
                try:
                    removed = write_rows(db, del_pay_met_query, {"i": client_id, "pmi": method_id})
                except Error as err:
                    if err.errno != 1451:
                        raise
                    st.warning("This payment method was used in a previous purchase.")
                else:
                    if removed:
                        notify_success("Payment method removed.")
                    st.warning("Payment method could not be found.")
    with st.expander("Add a payment method", expanded=not methods, icon=":material/add:"):
        with st.form("add_payment"):
            left, right = st.columns(2)
            kind = left.text_input("Payment type", max_chars=50)
            expiry = right.date_input("Expiry date", value=None)
            reference = left.text_input("Demo card or account reference", max_chars=50, type="password")
            address = right.text_input("Billing address (optional)", max_chars=100)
            if st.form_submit_button("Save payment method", type="primary"):
                if kind.strip() and reference.strip() and expiry is not None:
                    write_rows(
                        db, add_pay_met_query,
                        (client_id, kind.strip(), reference.strip(), address.strip() or None, expiry),
                    )
                    notify_success("Payment method added.")
                st.warning("Enter a payment type, reference, and expiry date.")


def tickets_page(db, client_id):
    st.markdown("# My tickets")
    page = st.segmented_control("Account section", ["Purchases", "Payment methods"],
                                default="Purchases", label_visibility="collapsed")
    if page == "Payment methods":
        payment_methods(db, client_id)
        return
    rows = fetch_rows(db, prev_purch_query, {"i": client_id})
    if not rows:
        st.info("You haven’t booked any tickets yet.")
        st.button("Browse screenings", type="primary", on_click=navigate, args=("films",))
        return
    for total, quantity, payment, day, starts, title, room, purchase_id in rows:
        with st.container(border=True):
            details, price = st.columns([3, 1], vertical_alignment="center")
            details.text(title)
            details.caption(f"{short_date(day)} {day.year} · {clock(starts)} · Room {room}")
            price.metric(f"Booking #{purchase_id}", euros(total))
            price.caption(f"{quantity} {'ticket' if quantity == 1 else 'tickets'} · {payment}")


@st.dialog("Add screening")
def add_screening():
    with database() as db:
        movies = dict(fetch_rows(db, "SELECT movie_id, title FROM Movies ORDER BY title, movie_id"))
        rooms = [row[0] for row in fetch_rows(db, "SELECT room_id FROM Theaters ORDER BY room_id")]
        if not movies or not rooms:
            st.info("Add movies and theaters to the database before scheduling screenings.")
            return
        movie_id = st.selectbox("Movie", list(movies), format_func=movies.get)
        languages = [
            row[0] for row in fetch_rows(
                db, "SELECT available_language FROM Movie_Languages WHERE movie_id = %s "
                    "ORDER BY available_language", (movie_id,)
            )
        ]
        if not languages:
            st.info("This movie has no available languages.")
            return
        with st.form("schedule_screening"):
            left, right = st.columns(2)
            room = left.selectbox("Room", rooms)
            language = right.selectbox("Language", languages)
            day = left.date_input("Screening date")
            starts = right.time_input("Start time", value=time(10), step=60)
            if st.form_submit_button("Add screening", type="primary", width="stretch"):
                if schedule_screening(db, room, movie_id, language, day, starts):
                    notify_success("Screening added.")
                st.warning("The screening must fit between 10:00 and 23:59 without overlapping another show.")


def admin_page(db):
    shows = screenings(db)
    revenue = fetch_rows(db, revenue_by_movie_query)
    heading, action = st.columns([3, 1], vertical_alignment="center")
    heading.markdown("# Manage cinema")
    with action:
        with st.container(horizontal=True, horizontal_alignment="right"):
            if st.button("Add screening", type="primary", icon=":material/add:"):
                add_screening()
    with st.container(key="admin-metrics"):
        schedule, tickets, sales = st.columns(3)
        schedule.metric("Scheduled screenings", len(shows), border=True)
        tickets.metric("Tickets sold", sum(show.sold for show in shows), border=True)
        sales.metric("Total revenue", euros(sum(row[2] for row in revenue)), border=True)

    page = st.segmented_control(
        "Management section", ["Screenings and seats", "Sales by film"],
        default="Screenings and seats", label_visibility="collapsed",
    )
    if page == "Sales by film":
        if revenue:
            chart = pd.DataFrame(
                [(title, float(amount)) for title, _, amount in revenue],
                columns=("Movie", "Revenue (€)"),
            )
            st.bar_chart(chart, x="Movie", y="Revenue (€)", horizontal=True, sort="-Revenue (€)")
        show_table([(title, count, euros(amount)) for title, count, amount in revenue],
                   ("Movie", "Purchases", "Revenue"))
    else:
        show_table(
            [(show.title, show.day, clock(show.starts), show.room, show.language,
              show.capacity, show.sold, show.available, euros(show.price)) for show in shows],
            ("Movie", "Date", "Time", "Room", "Language", "Capacity", "Sold", "Available", "Price"),
        )


def main():
    st.set_page_config(page_title="Movie Theater", page_icon="🎟️", layout="wide",
                       initial_sidebar_state="collapsed")
    st.html(Path(__file__).with_name("cinema.css"))
    section = current_section()
    if section != LIVE_APP:
        render_section(section)
        return
    account = st.session_state.get("account")
    page = st.session_state.get("page", "films")
    navigation(account, page)
    with database() as db:
        notice = st.session_state.pop("notice", None)
        if notice:
            st.success(notice)
        if page == "signin" and account is None:
            with st.container(key="auth-page"):
                st.markdown("# Sign in")
                st.caption("Use your client or administrator account.")
                sign_in(db)
        elif account and account[2] == "admin" and page == "admin":
            admin_page(db)
        elif account and account[2] == "user" and page == "tickets":
            tickets_page(db, account[1])
        else:
            catalog(db)
            resume = st.session_state.pop("resume_screening", None)
            if resume:
                showtimes_dialog(*resume)


if __name__ == "__main__":
    main()
