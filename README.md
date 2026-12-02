# Movie Ticketing System

MySQL database and Python command-line application for cinema scheduling, ticket purchases, client payment methods and administrator analytics.

## Setup

Requirements: MySQL 8.0.16 or later, Python 3 and the package in `requirements.txt`. Run these commands from the project folder in PowerShell. If `.venv` already exists, skip its creation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start the MySQL command-line client from the project folder with an account that can create a database.

```powershell
& 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe' -u root -p --default-character-set=utf8mb4
```

Adjust the executable path if MySQL is installed elsewhere. At the MySQL prompt, create and populate a fresh database.

```sql
CREATE DATABASE cinema_db CHARACTER SET utf8mb4;
USE cinema_db;
SOURCE schema.sql;
SOURCE data.sql;
SOURCE queries.sql;
```

`queries.sql` runs five demonstration queries. Its example input values can be changed before execution. For an existing installation of the previous schema, use the migration below.

The schema generates purchase and payment-method IDs automatically.

### Migrate a database from the previous ER

Pause writes to the old `cinema_db` during migration. From PowerShell in the project folder, create a separate database and copy the existing records. The migration reads from `cinema_db` and writes to the database selected on the command line.

```powershell
$mysql = 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe'
& $mysql -u root -p --execute='CREATE DATABASE cinema_db_er CHARACTER SET utf8mb4'
& $mysql -u root -p --default-character-set=utf8mb4 --database=cinema_db_er --execute='SOURCE schema.sql'
& $mysql -u root -p --default-character-set=utf8mb4 --database=cinema_db_er --execute='SOURCE migrate_er.sql'
```

Run each command after the preceding one succeeds. The migration copies the existing IDs, films and genres, users, screenings, payment methods and purchases in one transaction. It reports screenings whose old sold counter differs from the purchase totals. Review any discrepancies before switching the app, since the new availability uses the recorded purchases. After checking the copy, set `$env:MYSQL_DATABASE = 'cinema_db_er'` in the session that runs the app.

## Run the application

Configure the connection for your local MySQL account in the same PowerShell session, then run the application:

```powershell
$env:MYSQL_USER = 'root'
$env:MYSQL_PASSWORD = Read-Host 'MySQL password'
.\.venv\Scripts\python.exe src/main.py
```

The available connection variables and defaults are:

| Variable | Default |
| --- | --- |
| `MYSQL_HOST` | `localhost` |
| `MYSQL_PORT` | `3306` |
| `MYSQL_USER` | `root` |
| `MYSQL_PASSWORD` | `root` |
| `MYSQL_DATABASE` | `cinema_db` |

Set only the variables that differ on your computer. These settings select an existing MySQL account; they do not change its password.

Use these demonstration application accounts after loading `data.sql`:

| Role | Email | Password |
| --- | --- | --- |
| Client | `carla.direnzo@email.it` | `hash_pwd_1` |
| Client | `yara.messina@email.it` | `hash_pwd_2` |
| Administrator | `admin@cinema.it` | `hash_pwd_admin` |

The application retrieves each account's role from the database. Clients can search screenings, buy tickets, view purchases and manage payment methods. Administrators can add screenings, view the schedule and remaining capacity, and display revenue by movie.

## Design assumptions

- A cinema has multiple theaters. Each screening is identified by theater, date and start time; seats are sold as quantities without assigned seat numbers.
- `Users.user_id` is a surrogate identifier. Email remains unique. Each user has one account role. A client must have an address, and the client and administrator subtype rows must match the stored role.
- Every movie has a description. `Movie_Genres` stores the multivalued genre attribute as one row per movie and genre. `Movies.original_language` stores the original language, and `Movie_Languages` lists the available versions. The diagram's `movie_language` and `screening_language` labels map to the same screening language, which must be available for the film.
- The administrator's SQL query adds a screening only if the movie and theater exist, the movie is available in the selected language, the screening fits between 10:00 and 23:59, and it does not overlap another screening in the same theater. A screening may start exactly when the previous one ends.
- `Screening_Sales` sums purchased ticket quantities by screening. Availability is theater capacity minus that sum, with zero tickets sold for screenings without purchases.
- Each payment method belongs to one client. A purchase can reference a registered method belonging to that client or have a null method ID for cash. Purchase history displays the type from the linked method. Methods referenced by purchases cannot be deleted.
- Card number, billing address and expiry date are single values per payment method. Payment records are for the classroom simulation.
- Ticket price is EUR 15, plus EUR 5 for 3D and EUR 3 for enhanced sound. A movie released more than two calendar years before the screening gets a 20% discount on the complete ticket price; exactly two years does not qualify. Purchases store the total charged at purchase time.
- Data and credentials are synthetic classroom examples. Values such as `hash_pwd_1` are literal, case-sensitive demonstration passwords.

The application checks operating hours, overlapping screenings and booking capacity. Direct SQL writes can bypass those checks, and concurrent administrator scheduling requests can bypass the overlap check. The schema enforces foreign keys and CHECK constraints, including the screening's movie-language pairing and positive ticket quantities.

## SQL queries

`queries.sql` contains screening search, a client's purchase history, movie revenue, remaining seats and clients who bought multiple tickets. Together they cover joins, filters, ordering, aggregation and `HAVING`. The purchase-history query includes its parameterized Python form and an executable MySQL prepared-statement demonstration.

## Booking and testing

The transaction and last-seat demonstration are explained below.

Run the automated checks against a running MySQL server using the connection variables above:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests create and remove uniquely named test databases. The test account needs permission to create and drop those databases and create their tables, views and test-only triggers. The suite covers authentication, required records, screening validation, payment management, pricing, booking rollback, concurrent writes and analytics.

## Part 6: booking transaction

Client menu option 2 collects the screening, ticket quantity and optional payment-method ID. Enter a method belonging to the logged-in client or press Enter at the payment prompt for cash.

The booking transaction runs in `book_tickets` in `src/client.py`.

1. Start a MySQL transaction at `READ COMMITTED`.
2. Lock the theater row, then the selected `Schedule` row, with `SELECT ... FOR UPDATE`.
3. Read committed purchases to check remaining capacity, check ownership of the chosen method when applicable and calculate the total.
4. Insert the purchase.
5. Use `COMMIT` to record the purchase or `ROLLBACK` to undo it on failure.

The function expects no existing transaction; the client interface ends its earlier read transaction before calling it. User input is collected before the booking transaction starts so the lock is held only while checking and recording the purchase.

The ticket price starts at EUR 15, adds EUR 5 for 3D and EUR 3 for enhanced sound, then applies a 20% discount to the complete price when the release date is strictly earlier than the screening date minus two calendar years. Exactly two years does not qualify. The total is the ticket price multiplied by quantity.

The theater lock keeps capacity stable during the booking. Each booking acquires the theater lock before the screening lock. A second buyer reads the sum of purchases after the first transaction commits or rolls back.

### Manual last-seat demonstration

Use a fresh copy of the seed database. Room 99 on **2026-11-25 at 21:00** has capacity 10 and 9 tickets sold.

1. Start two application instances in separate terminals using the connection settings above.
2. Log in as `carla.direnzo@email.it` / `hash_pwd_1` in one, and `yara.messina@email.it` / `hash_pwd_2` in the other.
3. In each instance, choose **Buy tickets**, room `99`, date `2026-11-25`, time `21:00`, quantity `1`.
4. Use payment ID `1` for Carla and `3` for Yara. Submit the final inputs close together.
5. Verify one confirmation, one capacity rejection, `Screening_Sales.tickets_sold = 10`, and two purchase rows for this screening, including the original seed purchase.

Use a fresh test copy before repeating the demonstration; the successful purchase consumes the final seat. The automated test provides a repeatable alternative with two independent connections and a temporary database.

## Part 7: analytics and application tests

Administrator menu option 4 displays revenue and purchase counts by movie. Its query joins `Movies`, `Schedule` and `Ticket_Purchase`, groups by movie, and uses `COUNT` and `SUM`. `LEFT JOIN` and `COALESCE` include movies with no purchases and display zero revenue.

On untouched seed data, the movies with purchases have these results:

| Movie | Purchases | Revenue (EUR) |
| --- | ---: | ---: |
| Dune: Part Two | 1 | 144.00 |
| Parasite | 2 | 100.80 |
| Inception | 3 | 50.40 |
| Avatar: The Way of Water | 1 | 32.00 |
| Interstellar | 1 | 12.00 |

All other movies, including the recent synthetic movie **The Last Lantern**, have zero purchases and zero revenue. Total seed revenue is **EUR 339.20**. New bookings change these results. The Last Lantern screening in room 1 on **2026-11-23 at 16:00** costs EUR 15 per ticket and demonstrates undiscounted pricing.

The required cases and their expected outcomes are:

| Check | Expected result |
| --- | --- |
| Wrong login credentials | Login rejected; credentials requested again. |
| Unknown payment ID, or another client's ID | Purchase rejected; no purchase or sold-count change. |
| Request two tickets when one remains | Purchase rejected; no purchase or sold-count change. |
| Add a screening with an unknown movie/room, unavailable language, or outside 10:00-23:59 including runtime | Screening rejected; no added schedule row. |
| Add an overlapping screening in the same theater | Screening rejected; no added schedule row. |
| Database failure before committing a purchase | Insert rolled back and availability unchanged. |
| Two clients buy the last seat | One succeeds, one is rejected; final sold count 10 and only one added purchase. |

The rollback test simulates a commit failure after verifying the inserted purchase inside the transaction. It checks that rollback removes the purchase. The concurrency test uses two database connections and verifies the purchase count and total ticket quantity.

Record the automated output and manual demonstration results for the final presentation. Be prepared to explain why the lock covers both the capacity check and the purchase insert.

## Group contributions

The allocation below records the division of work provided for this project.

| Work allocation | Contribution |
| --- | --- |
| Earlier group work | Parts 1-5: ER model, relational schema, data, SQL queries and initial application |
| Alessandro Vertunni | Part 5: Initial application (main.py, admin.py, client.py, database.py); login; client menu; administrator menu |
| This contribution | Parts 6-7: booking transaction, concurrency demonstration, analytics and testing; integration and fixes to the earlier application |

## Project files

[`ER.pdf`](ER.pdf) is the group's supplied ER diagram. `schema.sql`, `data.sql` and `queries.sql` are the database deliverables. `migrate_er.sql` copies records from the previous schema. `src/admin.py` contains administrator scheduling and reports, and `src/client.py` contains the client menu and booking transaction. `src/main.py` starts the application and `src/database.py` handles database connections and login. `tests/` contains the automated checks.
