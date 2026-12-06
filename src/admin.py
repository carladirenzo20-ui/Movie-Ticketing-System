from datetime import datetime, timedelta
from mysql.connector import Error

def schedule_screening(db, room_id, movie_id, movie_language, screening_date, screening_time):
    if db.in_transaction:
        db.rollback()
    db.start_transaction(isolation_level="READ COMMITTED")
    try:
        with db.cursor(buffered=True) as cursor:
            # Serialize scheduling requests for the same theater before checking overlaps.
            cursor.execute("SELECT room_id FROM Theaters WHERE room_id = %s FOR UPDATE", (room_id,))
            if cursor.fetchone() is None:
                return False
            cursor.execute("SELECT running_time FROM Movies WHERE movie_id = %s FOR SHARE", (movie_id,))
            movie = cursor.fetchone()
            if movie is None:
                return False

            midnight = datetime.combine(screening_date, datetime.min.time())
            start = datetime.combine(screening_date, screening_time) - midnight
            end = start + timedelta(minutes=movie[0])
            if start < timedelta(hours=10) or end > timedelta(hours=23, minutes=59):
                return False

            cursor.execute("""
                SELECT s.screening_time, m.running_time
                FROM Schedule s
                JOIN Movies m ON m.movie_id = s.movie_id
                WHERE s.room_id = %s AND s.screening_date = %s
            """, (room_id, screening_date))
            for existing_start, runtime in cursor:
                if existing_start < end and start < existing_start + timedelta(minutes=runtime):
                    return False

            cursor.execute(add_mov_screen_query, {
                "ri": room_id, "sd": screening_date, "st": screening_time,
                "ml": movie_language, "mi": movie_id,
            })
            if cursor.rowcount == 0:
                return False
        db.commit()
        return True
    finally:
        if db.in_transaction:
            db.rollback()

class Admin:
    def __init__(self, id, connector):
        self.id = id
        self.connector = connector

    def add_mov_screen(self):
        try:
            room_id = int(input("Room id: "))
            movie_id = int(input("Movie id: "))
            movie_language = input("Language: ").strip()
            screening_date = datetime.strptime(
                input("Date (YYYY-MM-DD): ").strip(), "%Y-%m-%d"
            ).date()
            screening_time = datetime.strptime(
                input("Time (HH:MM): ").strip(), "%H:%M"
            ).time()
            if not schedule_screening(
                self.connector, room_id, movie_id, movie_language, screening_date, screening_time
            ):
                print("Screening rejected. Check the movie ID, theater ID, and available language. "
                      "Screenings must fit between 10:00 and 23:59 and cannot overlap in the same theater.")
                return False
            print("Screening added.")
            return True
        except ValueError:
            print("Invalid input: use numeric IDs, date YYYY-MM-DD and time HH:MM.")
            return False
        except Error as err:
            print("Could not add screening:", err)
            return False
    def screen_sched(self):
        cursor = None
        try:
            cursor = self.connector.cursor()
            cursor.execute(screen_sched_query)
            rows = cursor.fetchall()
            return rows
        except Error as err:
            print("Could not load screening schedule:", err)
            return []
        finally:
            if cursor is not None:
                self.connector.rollback()
                cursor.close()

    def remain_cap(self):
        cursor = None
        try:
            cursor = self.connector.cursor()
            cursor.execute(remain_cap_query)
            rows = cursor.fetchall()
            return rows
        except Error as err:
            print("Could not load remaining capacity:", err)
            return []
        finally:
            if cursor is not None:
                self.connector.rollback()
                cursor.close()

    def view_anal(self):
        cursor = None
        try:
            cursor = self.connector.cursor()
            cursor.execute(revenue_by_movie_query)
            rows = cursor.fetchall()
            print("Movie | Purchases | Revenue (EUR)")
            for title, purchases, revenue in rows:
                print(f"{title} | {purchases} | {revenue:.2f}")
            return rows
        except Error as err:
            print("Could not load analytics:", err)
            return []
        finally:
            if cursor is not None:
                self.connector.rollback()
                cursor.close()

def admin_menu(admin):
    while True:
        try:
            function_menu = int(input("Select one of the following functions:\n1. Add a movie screening\n2. View the screening schedule\n3. View remaining capacity\n4. View analytics\n5. Exit\n"))
        except ValueError:
            print("Choose a number from 1 to 5.")
            continue
        if function_menu not in range(1, 6):
            print("Choose a number from 1 to 5.")
            continue
        if function_menu == 1:
            admin.add_mov_screen()
        if function_menu == 2:
            rows = admin.screen_sched()
            print("Movie | Theater | Date | Time | Language | Tickets sold")
            for row in rows:
                print(" | ".join(str(value) for value in row))
        if function_menu == 3:
            rows = admin.remain_cap()
            print("Movie | Theater | Date | Time | Capacity | Tickets sold | Available seats")
            for row in rows:
                print(" | ".join(str(value) for value in row))
        if function_menu == 4:
            admin.view_anal()
        if function_menu == 5:
            break

screen_sched_query = """
SELECT m.title, s.room_id, s.screening_date, s.screening_time,
       s.movie_language,
       CASE WHEN sales.tickets_sold IS NULL THEN 0 ELSE sales.tickets_sold END AS tickets_sold
FROM Schedule s
JOIN Movies m ON m.movie_id = s.movie_id
LEFT JOIN Screening_Sales sales USING (room_id, screening_date, screening_time)
ORDER BY s.screening_date, s.screening_time, s.room_id;
"""

remain_cap_query = """
SELECT m.title, s.room_id, s.screening_date, s.screening_time,
       t.max_capacity,
       CASE WHEN sales.tickets_sold IS NULL THEN 0 ELSE sales.tickets_sold END AS tickets_sold,
       CASE WHEN sales.tickets_sold IS NULL THEN t.max_capacity
            ELSE t.max_capacity - sales.tickets_sold END AS remaining_capacity
FROM Schedule s
JOIN Movies m ON m.movie_id = s.movie_id
JOIN Theaters t ON t.room_id = s.room_id
LEFT JOIN Screening_Sales sales
  ON sales.room_id = s.room_id AND sales.screening_date = s.screening_date
 AND sales.screening_time = s.screening_time
ORDER BY s.screening_date, s.screening_time, s.room_id;
"""

revenue_by_movie_query = """
SELECT M.title, COUNT(P.purchase_id) AS purchases,
       SUM(CASE WHEN P.tot_amount IS NULL THEN 0 ELSE P.tot_amount END) AS revenue
FROM Movies M
LEFT JOIN Schedule S ON M.movie_id = S.movie_id
LEFT JOIN Ticket_Purchase P
    ON S.room_id = P.room_id
    AND S.screening_date = P.screening_date
    AND S.screening_time = P.screening_time
GROUP BY M.movie_id, M.title
ORDER BY revenue DESC;
"""

add_mov_screen_query = """
INSERT INTO Schedule (room_id, screening_date, screening_time, movie_language, movie_id)
SELECT t.room_id, %(sd)s, %(st)s, ml.available_language, m.movie_id
FROM Movies m
JOIN Movie_Languages ml ON ml.movie_id = m.movie_id AND ml.available_language = %(ml)s
JOIN Theaters t ON t.room_id = %(ri)s
WHERE m.movie_id = %(mi)s
"""
