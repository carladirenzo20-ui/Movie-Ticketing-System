"""Serve Cinema Studio and expose the existing cinema database to the browser."""

import argparse
from contextlib import nullcontext
from datetime import date, time
from functools import partial
from http.cookies import CookieError, SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

import mysql.connector
from mysql.connector import IntegrityError, errorcode

from admin import revenue_by_movie_query, schedule_screening
from client import (
    BookingError, add_pay_met_query, book_tickets, del_pay_met_query,
    src_mov_screens_query,
)
from database import user_id_mail_query
from demo_mysql import demo_database


ROOT = Path(__file__).resolve().parents[1]
SESSION_AGE = 8 * 60 * 60
SESSION_COOKIE = "cinema_session"
PAYMENT_TYPES = ("Credit Card", "PayPal", "Apple Pay", "Google Pay")
DEMO_ACCOUNTS = (
    {"name": "Carla", "email": "carla.direnzo@email.it", "password": "hash_pwd_1", "role": "client"},
    {"name": "Yara", "email": "yara.messina@email.it", "password": "hash_pwd_2", "role": "client"},
    {"name": "Admin", "email": "admin@cinema.it", "password": "hash_pwd_admin", "role": "admin"},
)

HISTORY = """
    SELECT p.purchase_id, s.movie_id, m.title, p.room_id, p.screening_date,
           p.screening_time, p.ticket_sold, p.tot_amount, pm.payment_type
    FROM Ticket_Purchase p
    JOIN Schedule s USING (room_id, screening_date, screening_time)
    JOIN Movies m ON m.movie_id = s.movie_id
    LEFT JOIN Payment_Method pm ON pm.p_method_id = p.p_method_id
    WHERE p.client_id = %s
    ORDER BY p.screening_date DESC, p.screening_time DESC, p.purchase_id DESC
"""

METHODS = """
    SELECT pm.p_method_id, pm.payment_type, pm.card_number, pm.expiring_date,
           EXISTS(SELECT 1 FROM Ticket_Purchase p WHERE p.p_method_id = pm.p_method_id) AS used
    FROM Payment_Method pm
    WHERE pm.client_id = %s
    ORDER BY pm.p_method_id
"""


class APIError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def cents(amount):
    return int(amount * 100)


def screening_time(value):
    seconds = int(value.total_seconds())
    hhmm = f"{seconds // 3600:02}:{seconds // 60 % 60:02}"
    return f"{hhmm}:{seconds % 60:02}" if seconds % 60 else hhmm


def order_code(purchase_id):
    return f"CS-{purchase_id:05}"


def valid_id(body, key):
    value = body.get(key)
    if type(value) is not int or value < 1 or value > 2_147_483_647:
        raise APIError(400, "Controlla i dati inseriti.")
    return value


def iso_date(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise APIError(400, "Inserisci una data valida.")


def show_key(body):
    value = body.get("time")
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?", value):
        raise APIError(400, "Inserisci un orario valido.")
    return valid_id(body, "roomId"), iso_date(body.get("date")), time.fromisoformat(value)


def login(db, body):
    email, password, selected = body.get("email"), body.get("password"), body.get("role")
    if not isinstance(email, str) or not isinstance(password, str) or len(email) > 100 or len(password) > 255:
        raise APIError(400, "Inserisci email e password valide.")
    with db.cursor(buffered=True) as cursor:
        cursor.execute(user_id_mail_query, {"e": email.strip(), "p": password})
        account = cursor.fetchone()
        if not account or not account[1]:
            raise APIError(401, "Email o password non valide.")
        user_id, account_type = account
        role = "admin" if account_type == "admin" else "client"
        if role != selected:
            raise APIError(403, "Questo account appartiene a un altro profilo. Seleziona il ruolo corrispondente.")
        cursor.execute("SELECT name, email FROM Users WHERE user_id = %s", (user_id,))
        name, email = cursor.fetchone()
        return {"id": user_id, "name": name, "email": email, "role": role}


def catalog(db):
    with db.cursor(dictionary=True, buffered=True) as cursor:
        cursor.execute("SELECT * FROM Movies ORDER BY movie_id")
        movies = {
            row["movie_id"]: {
                "id": row["movie_id"], "title": row["title"], "minutes": row["running_time"],
                "description": row["description"], "released": row["release_date"].isoformat(),
                "genres": [], "languages": [],
            }
            for row in cursor.fetchall()
        }
        cursor.execute("SELECT movie_id, genre FROM Movie_Genres ORDER BY genre")
        for row in cursor:
            movies[row["movie_id"]]["genres"].append(row["genre"])
        cursor.execute("SELECT movie_id, available_language FROM Movie_Languages ORDER BY available_language")
        for row in cursor:
            movies[row["movie_id"]]["languages"].append(row["available_language"])
        cursor.execute("SELECT * FROM Theaters ORDER BY room_id")
        rooms = [
            {"id": row["room_id"], "capacity": row["max_capacity"],
             "is3D": bool(row["is_3D"]), "premiumSound": bool(row["premium_sound"])}
            for row in cursor
        ]
        cursor.execute(src_mov_screens_query("", "", "", "", "", include_movie_id=True))
        shows = [
            {"roomId": row["room_id"], "movieId": row["movie_id"], "date": row["screening_date"].isoformat(),
             "time": screening_time(row["screening_time"]), "language": row["movie_language"],
             "price": cents(row["ticket_price"]), "remaining": int(row["available_seats"])}
            for row in cursor
        ]
    return {"movies": list(movies.values()), "rooms": rooms, "shows": shows}


def account_details(db, user_id):
    with db.cursor(buffered=True) as cursor:
        cursor.execute(HISTORY, (user_id,))
        orders = [
            {"id": order_code(purchase_id), "movieId": movie_id, "title": title, "roomId": room,
             "date": day.isoformat(), "time": screening_time(at), "count": quantity,
             "total": cents(total), "payment": payment}
            for purchase_id, movie_id, title, room, day, at, quantity, total, payment in cursor
        ]
        cursor.execute(METHODS, (user_id,))
        methods = []
        for method_id, label, reference, expires, used in cursor:
            suffix = re.search(r"[0-9]{4}$", reference)
            methods.append(
                {"id": method_id, "type": label, "last4": suffix[0] if suffix else None,
                 "expires": expires.isoformat(), "used": bool(used)}
            )
    return {"orders": orders, "methods": methods}


def reports(db):
    with db.cursor(buffered=True) as cursor:
        cursor.execute(revenue_by_movie_query)
        films = [{"title": title, "orders": count, "total": cents(revenue)} for title, count, revenue in cursor]
        cursor.execute("SELECT COALESCE(SUM(ticket_sold), 0), COALESCE(SUM(tot_amount), 0) FROM Ticket_Purchase")
        quantity, total = cursor.fetchone()
    return {"films": films, "tickets": int(quantity), "total": cents(total)}


def book(db, user_id, body):
    room, day, at = show_key(body)
    count = valid_id(body, "count")
    payment = valid_id(body, "paymentId") if body.get("paymentId") is not None else None
    try:
        purchase_id, total = book_tickets(db, user_id, room, day, at, count, payment)
    except BookingError as error:
        message = str(error)
        if message.startswith("Not enough seats:"):
            message = f"Posti insufficienti. Disponibilità aggiornata: {message.split()[3]}."
        elif message.startswith("Invalid payment"):
            message = "Il metodo di pagamento selezionato non è disponibile per questo account."
        else:
            message = "Lo spettacolo selezionato non è disponibile."
        raise APIError(409, message) from error
    return {"id": order_code(purchase_id), "total": cents(total)}


def add_screening(db, body):
    room, day, at = show_key(body)
    movie, language = valid_id(body, "movieId"), body.get("language")
    if not isinstance(language, str) or not language.strip() or len(language) > 100:
        raise APIError(400, "Seleziona la lingua dello spettacolo.")
    if not schedule_screening(db, room, movie, language, day, at):
        raise APIError(409, "Verifica sala, film e lingua. Lo spettacolo deve rientrare tra le 10:00 e le 23:59 e non sovrapporsi a un altro nella stessa sala.")
    return {}


def add_method(db, user_id, body):
    label, last4 = body.get("type"), body.get("last4")
    expires = iso_date(body.get("expires"))
    if label not in PAYMENT_TYPES or not isinstance(last4, str) or not re.fullmatch(r"[0-9]{4}", last4):
        raise APIError(400, "Seleziona un metodo demo e inserisci quattro cifre fittizie.")
    with db.cursor() as cursor:
        cursor.execute(add_pay_met_query, (user_id, label, f"DEMO-{last4}", None, expires))
    db.commit()
    return {}


def delete_method(db, user_id, body):
    method = valid_id(body, "id")
    with db.cursor() as cursor:
        try:
            cursor.execute(del_pay_met_query, {"i": user_id, "pmi": method})
        except IntegrityError as error:
            if error.errno in (errorcode.ER_ROW_IS_REFERENCED, errorcode.ER_ROW_IS_REFERENCED_2):
                raise APIError(409, "Il metodo è associato a un acquisto e non può essere eliminato.") from error
            raise
        if cursor.rowcount == 0:
            raise APIError(404, "Metodo di pagamento non trovato.")
    db.commit()
    return {}


class Sessions:
    def __init__(self):
        self.active = {}
        self.lock = Lock()

    def create(self, user):
        token = secrets.token_urlsafe(32)
        now = monotonic()
        with self.lock:
            self.active = {key: item for key, item in self.active.items() if item[0] > now}
            self.active[token] = (now + SESSION_AGE, user)
        return token

    def get(self, token):
        with self.lock:
            entry = self.active.get(token)
            return entry[1] if entry and entry[0] > monotonic() else None

    def remove(self, token):
        with self.lock:
            self.active.pop(token, None)


class CinemaHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT / "dist", **kwargs)

    def do_GET(self):
        if urlsplit(self.path).path.startswith("/api/"):
            self.api("GET")
        else:
            super().do_GET()

    def do_POST(self):
        self.api("POST")

    def json_body(self):
        if self.headers.get_content_type() != "application/json":
            raise APIError(415, "Formato della richiesta non valido.")
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{self.headers.get('Host')}":
            raise APIError(403, "Origine della richiesta non valida.")
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 4096:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, UnicodeError) as error:
            raise APIError(400, "Formato della richiesta non valido.") from error
        return body

    def session_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return cookie[SESSION_COOKIE].value if SESSION_COOKIE in cookie else None

    def reply(self, status, data, cookie=None):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:
            age = SESSION_AGE if cookie else 0
            self.send_header("Set-Cookie", f"{SESSION_COOKIE}={cookie}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(body)

    def api(self, method):
        path = urlsplit(self.path).path
        token = self.session_token()
        sessions = self.server.sessions
        user = sessions.get(token)
        try:
            body = self.json_body() if method == "POST" else {}
            if (method, path) == ("GET", "/api/session"):
                return self.reply(200, {"user": user, "demos": self.server.demos})
            if (method, path) == ("POST", "/api/logout"):
                sessions.remove(token)
                return self.reply(200, {}, cookie="")
            if (method, path) == ("POST", "/api/login"):
                with self.server.database() as db:
                    signed_in = login(db, body)
                sessions.remove(token)
                return self.reply(200, {"user": signed_in}, cookie=sessions.create(signed_in))
            routes = {
                ("GET", "/api/catalog"): (None, lambda db: catalog(db)),
                ("GET", "/api/account"): ("client", lambda db: account_details(db, user["id"])),
                ("POST", "/api/bookings"): ("client", lambda db: book(db, user["id"], body)),
                ("POST", "/api/payments"): ("client", lambda db: add_method(db, user["id"], body)),
                ("POST", "/api/payments/delete"): ("client", lambda db: delete_method(db, user["id"], body)),
                ("GET", "/api/reports"): ("admin", lambda db: reports(db)),
                ("POST", "/api/screenings"): ("admin", lambda db: add_screening(db, body)),
            }
            if (method, path) not in routes:
                raise APIError(404, "Risorsa non trovata.")
            if not user:
                raise APIError(401, "Accedi per continuare.")
            role, action = routes[method, path]
            if role and user["role"] != role:
                raise APIError(403, "Questa operazione non è disponibile per il tuo profilo.")
            with self.server.database() as db:
                data = action(db)
            self.reply(200, data)
        except APIError as error:
            self.reply(error.status, {"error": str(error)})
        except mysql.connector.Error as error:
            self.log_error("MySQL errno=%s", error.errno)
            self.reply(503, {"error": "MySQL non è disponibile. Riprova tra poco."})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="use an isolated MySQL instance seeded from data.sql")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--demo-mysql-port", type=int, default=3307)
    args = parser.parse_args()
    existing = {
        "host": os.getenv("MYSQL_HOST", "127.0.0.1"), "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"), "password": os.getenv("MYSQL_PASSWORD", "root"),
        "database": os.getenv("MYSQL_DATABASE", "cinema_db"), "connection_timeout": 5,
    }
    database_context = demo_database(args.demo_mysql_port) if args.demo else nullcontext(existing)
    try:
        with ThreadingHTTPServer(("127.0.0.1", args.port), CinemaHandler) as server, database_context as settings:
            server.database = partial(mysql.connector.connect, **settings)
            server.sessions = Sessions()
            server.demos = DEMO_ACCOUNTS if args.demo else ()
            with server.database() as db:
                catalog(db)
            print(f"Cinema Studio: http://127.0.0.1:{args.port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    except (OSError, RuntimeError, mysql.connector.Error) as error:
        parser.exit(1, f"Avvio di Cinema Studio non riuscito: {error}\n")


if __name__ == "__main__":
    main()
