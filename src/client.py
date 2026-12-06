from datetime import datetime
from decimal import Decimal
from mysql.connector import Error

tickets_sold_expression = """
    CASE WHEN sales.tickets_sold IS NULL THEN 0 ELSE sales.tickets_sold END
"""

def ticket_price(screening_date, release_date, is_3d, enhanced_sound):
    years = screening_date.year - release_date.year
    anniversary = (release_date.month, release_date.day)
    if anniversary == (2, 29):
        anniversary = (2, 28)
    discounted = (years, screening_date.month, screening_date.day) > (2, *anniversary)
    base_price = 15 + 5 * is_3d + 3 * enhanced_sound
    return base_price * Decimal("0.80" if discounted else "1.00")


def priced_screening_row(row):
    price = ticket_price(row[2], row[5], row[7], row[8])
    return (*row[:5], price, *row[6:])


class BookingError(ValueError):
    """A purchase rejected because its details or available capacity are invalid."""

def book_tickets(db, client_id, room_id, screening_date, screening_time,
                 quantity, payment_method_id):
    """Return (purchase_id, total). Pass None for cash and use an idle connection."""
    if type(quantity) is not int or quantity <= 0:
        raise BookingError("The number of tickets must be a positive integer.")

    # Keep the transaction short: collect all user input before calling this function.
    db.start_transaction(isolation_level="READ COMMITTED")
    cursor = None
    try:
        cursor = db.cursor(dictionary=True, buffered=True)
        screening_key = (room_id, screening_date, screening_time)

        # Always acquire the theater lock before the screening lock.
        cursor.execute("SELECT max_capacity FROM Theaters WHERE room_id = %s FOR UPDATE", (room_id,))
        theater = cursor.fetchone()
        if theater is None:
            raise BookingError("Screening not found.")

        # Serialize bookings for this screening before reading its committed sales.
        cursor.execute("""
            SELECT 1
            FROM Schedule
            WHERE room_id = %s AND screening_date = %s AND screening_time = %s
            FOR UPDATE
        """, screening_key)
        if cursor.fetchone() is None:
            raise BookingError("Screening not found.")

        cursor.execute(f"""
            SELECT s.screening_date, m.release_date, t.is_3D, t.premium_sound,
                   {tickets_sold_expression} AS tickets_sold
            FROM Schedule s
            JOIN Theaters t ON t.room_id = s.room_id
            JOIN Movies m ON m.movie_id = s.movie_id
            LEFT JOIN Screening_Sales sales
              ON sales.room_id = s.room_id AND sales.screening_date = s.screening_date
             AND sales.screening_time = s.screening_time
            WHERE s.room_id = %s AND s.screening_date = %s AND s.screening_time = %s
        """, screening_key)
        details = cursor.fetchone()
        available = theater["max_capacity"] - details["tickets_sold"]
        if quantity > available:
            raise BookingError(f"Not enough seats: {available} remaining.")

        # A registered method must belong to the buyer.
        if payment_method_id is not None:
            cursor.execute("""
                SELECT p_method_id
                FROM Payment_Method
                WHERE p_method_id = %s AND client_id = %s
                FOR SHARE
            """, (payment_method_id, client_id))
            if cursor.fetchone() is None:
                raise BookingError("Invalid payment method for this client.")

        price = ticket_price(
            details["screening_date"], details["release_date"],
            details["is_3D"], details["premium_sound"],
        )
        total = price * quantity
        cursor.execute("""
            INSERT INTO Ticket_Purchase
                (tot_amount, ticket_sold, client_id,
                 room_id, screening_date, screening_time, p_method_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (total, quantity, client_id, *screening_key, payment_method_id))
        purchase_id = cursor.lastrowid

        db.commit()
        return purchase_id, total
    except Exception:
        db.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()

def display_rows(headers, rows):
    print(" | ".join(headers))
    if not rows:
        print("No results.")
    for row in rows:
        print(" | ".join(str(value) for value in row))

class Client:
    def __init__(self, id, connector):
        self.id = id
        self.connector = connector

    def src_mov_screens(self):
        cursor = None
        try:
            print("Search screenings. Press Enter to skip any filter.")
            title = input("Movie title: ").strip()
            genre = input("Genre: ").strip()
            language = input("Language: ").strip()
            date = input("Date (YYYY-MM-DD): ").strip()
            time = input("Time (HH:MM): ").strip()
            if date:
                date = datetime.strptime(date, "%Y-%m-%d").date()
            if time:
                time = datetime.strptime(time, "%H:%M").time()
            cursor = self.connector.cursor(buffered=True)
            cursor.execute(src_mov_screens_query(title, genre, language, date, time),
                           {"t": f"%{title}%", "g": genre, "l": language, "sd": date, "st": time})
            rows = [priced_screening_row(row) for row in cursor.fetchall()]
            display_rows(("Movie", "Theater", "Date", "Time", "Language", "Price (EUR)",
                          "Available seats", "3D", "Enhanced sound"), rows)
            return rows
        except ValueError:
            print("Invalid date or time. Use YYYY-MM-DD and HH:MM.")
            return []
        except Error as err:
            print("Could not search screenings:", err)
            return []
        finally:
            if cursor is not None:
                self.connector.rollback()
                cursor.close()

    def buy_tickets(self):
        try:
            room_id = int(input("Theater ID: "))
            screening_date = datetime.strptime(input("Date (YYYY-MM-DD): "), "%Y-%m-%d").date()
            screening_time = datetime.strptime(input("Time (HH:MM): "), "%H:%M").time()
            quantity = int(input("Number of tickets: "))
            try:
                with self.connector.cursor(buffered=True) as cursor:
                    cursor.execute(
                        "SELECT p_method_id, payment_type FROM Payment_Method "
                        "WHERE client_id = %s ORDER BY p_method_id",
                        (self.id,),
                    )
                    methods = cursor.fetchall()
            finally:
                self.connector.rollback()
            for method_id, payment_type in methods:
                print(f"{method_id}: {payment_type}")
            payment_input = input("Payment method ID (Enter for cash): ").strip()
            payment_method_id = int(payment_input) if payment_input else None
            purchase_id, total = book_tickets(
                self.connector, self.id, room_id, screening_date,
                screening_time, quantity, payment_method_id,
            )
            print(f"Purchase {purchase_id} confirmed: {quantity} ticket(s), EUR {total:.2f}.")
        except ValueError as err:
            print(f"Purchase rejected: {err}")
        except Error as err:
            print(f"Purchase failed: {err}")

    def prev_purch(self):
        cursor = None
        try:
            cursor = self.connector.cursor(buffered=True)
            cursor.execute(prev_purch_query, {"i": self.id})
            rows = [row[:5] for row in cursor.fetchall()]
            display_rows(("Total (EUR)", "Tickets", "Payment type", "Date", "Time"), rows)
            return rows
        except Error as err:
            print("Could not load purchase history:", err)
            return []
        finally:
            if cursor is not None:
                self.connector.rollback()
                cursor.close()

    def pay_met(self):
        while True:
            try:
                choice = int(input("1. View payment methods\n2. Delete payment method\n"
                                   "3. Add payment method\n4. Go back\n"))
                if choice in (1, 2, 3, 4):
                    break
            except ValueError:
                pass
            print("Choose a number from 1 to 4.")
        if choice == 4:
            return []
        cursor = None
        try:
            cursor = self.connector.cursor(buffered=True)
            if choice == 1:
                cursor.execute(view_pay_met_query, {"i": self.id})
                rows = cursor.fetchall()
                display_rows(("ID", "Payment type", "Card/account", "Billing address", "Expiry"), rows)
                return rows
            if choice == 2:
                method_id = int(input("Payment method ID to delete: "))
                cursor.execute(del_pay_met_query, {"i": self.id, "pmi": method_id})
                if cursor.rowcount == 0:
                    print("Payment method not found for this client.")
                    return []
                self.connector.commit()
                print("Payment method deleted successfully.")
            if choice == 3:
                payment_type = input("Payment type: ").strip()
                card_number = input("Card number or account reference: ").strip()
                billing_address = input("Billing address (Enter if not applicable): ").strip()
                expiry = datetime.strptime(input("Expiry date (YYYY-MM-DD): ").strip(), "%Y-%m-%d").date()
                if not payment_type or not card_number:
                    raise ValueError("Payment type and card/account reference are required.")
                cursor.execute(add_pay_met_query,
                               (self.id, payment_type, card_number, billing_address or None, expiry))
                method_id = cursor.lastrowid
                self.connector.commit()
                print(f"Payment method {method_id} added successfully.")
            return []
        except ValueError as err:
            print("Invalid payment details:", err)
            return []
        except Error as err:
            if err.errno == 1451:
                print("Cannot delete a payment method used by a previous purchase.")
            else:
                print("Payment operation failed:", err)
            return []
        finally:
            if self.connector.in_transaction:
                self.connector.rollback()
            if cursor is not None:
                cursor.close()

def client_menu(client):
    while True:
        try:
            choice = int(input("1. Search movie screenings\n2. Buy tickets\n"
                               "3. View previous purchases\n4. Manage payment methods\n5. Exit\n"))
        except ValueError:
            print("Choose a number from 1 to 5.")
            continue
        if choice == 1:
            client.src_mov_screens()
        elif choice == 2:
            client.buy_tickets()
        elif choice == 3:
            client.prev_purch()
        elif choice == 4:
            client.pay_met()
        elif choice == 5:
            break
        else:
            print("Choose a number from 1 to 5.")

prev_purch_query = """
SELECT p.tot_amount, p.ticket_sold,
       CASE WHEN pm.payment_type IS NULL THEN 'Cash' ELSE pm.payment_type END AS payment_type,
       p.screening_date, p.screening_time, m.title, p.room_id, p.purchase_id
FROM Ticket_Purchase p
LEFT JOIN Payment_Method pm ON pm.p_method_id = p.p_method_id
JOIN Schedule s USING (room_id, screening_date, screening_time)
JOIN Movies m ON m.movie_id = s.movie_id
WHERE p.client_id = %(i)s
ORDER BY p.screening_date DESC, p.screening_time DESC
"""

view_pay_met_query = """
SELECT p_method_id, payment_type, card_number, billing_address, expiring_date
FROM Payment_Method WHERE client_id = %(i)s ORDER BY p_method_id
"""

del_pay_met_query = """
DELETE FROM Payment_Method WHERE client_id = %(i)s AND p_method_id = %(pmi)s
"""

add_pay_met_query = """
INSERT INTO Payment_Method (client_id, payment_type, card_number, billing_address, expiring_date)
VALUES (%s, %s, %s, %s, %s)
"""

def src_mov_screens_query(mov_tit, genre, language, date, time, *, include_movie_details=False):
    details = f"""
               , m.movie_id, m.running_time, m.release_date, m.description,
                 t.max_capacity, {tickets_sold_expression}
    """ if include_movie_details else ""
    query = f"""
        SELECT m.title, s.room_id, s.screening_date, s.screening_time, s.movie_language,
               m.release_date,
               t.max_capacity - ({tickets_sold_expression}) AS available_seats,
               t.is_3D, t.premium_sound {details}
        FROM Movies m JOIN Schedule s ON m.movie_id = s.movie_id
        JOIN Theaters t ON s.room_id = t.room_id
        LEFT JOIN Screening_Sales sales
          ON sales.room_id = s.room_id AND sales.screening_date = s.screening_date
         AND sales.screening_time = s.screening_time
        WHERE 1 = 1
    """
    if mov_tit:
        query += " AND m.title LIKE %(t)s"
    if genre:
        query += """
            AND EXISTS (
                SELECT 1
                FROM Movie_Genres g
                WHERE g.movie_id = m.movie_id
                  AND (
                      g.genre = %(g)s
                      OR (
                          g.genre IN ('Science Fiction', 'Sci-Fi')
                          AND %(g)s IN ('Science Fiction', 'Sci-Fi')
                      )
                  )
            )
        """
    if language:
        query += " AND s.movie_language = %(l)s"
    if date:
        query += " AND s.screening_date = %(sd)s"
    if time:
        query += " AND s.screening_time = %(st)s"
    return query + " ORDER BY s.screening_date, s.screening_time, s.room_id"
