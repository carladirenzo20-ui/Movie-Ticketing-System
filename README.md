# Movie Ticketing System

**[Open Movie Theater](http://localhost:8501)** once the local server is running.

After creating and populating the local MySQL database as described in [Setup](#1-setup), run these commands from the project folder in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:MYSQL_USER = 'root'
$env:MYSQL_PASSWORD = Read-Host 'MySQL password'
.\.venv\Scripts\python.exe -m streamlit run src/streamlit_app.py --server.address localhost --server.port 8501
```

Open the left sidebar to step through the final presentation. **Live Web App** returns to the booking demo. The presentation tables and analytics show recorded results from the original sample data.

Sign in with a client or administrator account from [Demo accounts](#demo-accounts). Use synthetic payment references with the demo database.

Film posters come from [TMDB](https://www.themoviedb.org/) and [Landmark Theatres](https://www.landmarktheatres.com/movies/27063-amelie-le-fabuleux-destin-damelie-poulain/). The featured banner and artwork for the fictional *The Last Lantern* were generated for this demo.

A cinema ticketing system built with **Python** and **MySQL**.

| Clients | Administrators |
| --- | --- |
| Search screenings, buy tickets, view purchase history, and manage payment methods. | Schedule screenings, check available seats, and view revenue by movie. |

[1. Setup](#1-setup) · [2. Database design](#2-er-model-and-assumptions) · [3. Analytics](#3-sql-queries-and-analytics) · [4. Booking and tests](#4-booking-transaction) · [5. Contributions](#5-group-contributions)

## 1. Setup

### 1.1 Install the Python dependency

Use MySQL 8.0.16 or later and Python 3. From the project folder, install MySQL Connector/Python.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install mysql-connector-python
```

### 1.2 Create and populate the database

Open the MySQL command-line client from the same folder. Adjust the executable path for your installation.

```powershell
& 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe' -u root -p --default-character-set=utf8mb4
```

At the MySQL prompt, create an empty database and load the schema and sample data in order.

```sql
CREATE DATABASE cinema_db CHARACTER SET utf8mb4;
USE cinema_db;
SOURCE schema.sql;
SOURCE data.sql;
```

To run the five example queries, enter `SOURCE queries.sql;` at the MySQL prompt.

### 1.3 Run the application

In PowerShell, set the MySQL credentials and run the app.

```powershell
$env:MYSQL_USER = 'root'
$env:MYSQL_PASSWORD = Read-Host 'MySQL password'
.\.venv\Scripts\python.exe src/main.py
```

The connection uses `localhost:3306` and `cinema_db` by default. To use a different installation, set `MYSQL_HOST`, `MYSQL_PORT` or `MYSQL_DATABASE`.

### Demo accounts

| Demo role | Email | Password |
| --- | --- | --- |
| Client | `carla.direnzo@email.it` | `Girasole84` |
| Client | `yara.messina@email.it` | `Mareblu27` |
| Administrator | `admin@cinema.it` | `Sala99Admin!` |

These are synthetic accounts. The demo passwords are literal and case-sensitive. The role comes from MySQL after login.

## 2. ER model and assumptions

The conceptual model is in [ER_diagram.pdf](ER_diagram.pdf). The SQL schema implements `Users` with `Client` and `Administrator` subtypes. Each account has one role and a unique email, and each client has an address.

- A screening is identified by its room, date and start time. A purchase can include multiple tickets for that screening. Seats are sold by quantity.
- Each sample movie has at least one genre and one available language. `Movie_Genres` and `Movie_Languages` hold those values. The diagram's screening language maps to `Schedule.movie_language`, which must be among the selected film's available languages.
- The app checks that a screening fits between 10:00 and 23:59, including the film's runtime. Two screenings in the same room can touch at the start and end times. When two administrators add screenings to the same room, the room lock makes the overlap checks run in order.
- Each purchase stores its quantity in `Ticket_Purchase.ticket_sold`. `Screening_Sales` sums those quantities per screening. Available seats are room capacity minus that sum. A booking updates the derived total by recording its purchase.
- The ER allows purchases without a registered payment method. A null method ID represents cash. A registered method must belong to the buyer. A method linked to a previous purchase cannot be deleted.
- The price starts at EUR 15, with EUR 5 for 3D and EUR 3 for enhanced sound. The full price gets a 20% discount if the film was released more than two years before the screening. The order total is stored with the purchase.

## 3. SQL queries and analytics

`queries.sql` demonstrates screening search, parameterized purchase history, revenue by movie, remaining seats from a selected date, and clients who bought more than one ticket. The date filter uses the fixed sample dates so the query works whenever the project is demonstrated.

Administrator menu option 4 runs the revenue query. It joins movies, screenings and purchases, then uses `COUNT` and `SUM` to report purchases and revenue per film, including films with zero sales. With the original sample data, Dune: Part Two shows one purchase and EUR 144.00, and the total revenue across all films is EUR 339.20.

## 4. Booking transaction

Python collects the screening, quantity and payment choice before opening a MySQL transaction.

1. Lock the theater row and the selected screening with `SELECT ... FOR UPDATE`.
2. Read committed purchases to calculate how many seats remain. Verify the chosen registered payment method, if applicable, and calculate the total.
3. If there are enough seats, insert the purchase and commit. Roll back if the booking fails.

The lock lasts from the capacity check through commit or rollback. The second buyer waits, then reads the latest purchase total under `READ COMMITTED`. With one seat left, only one purchase can succeed.

### Last-seat demonstration

Use a fresh sample database. Room **99**, on **2026-11-25 at 21:00**, starts with **9 of 10** seats sold.

1. Run the application in two terminals and log in as Carla and Yara.
2. Choose **Buy tickets** in both terminals. Enter room `99`, date `2026-11-25`, time `21:00` and quantity `1`.
3. Submit payment method `1` for Carla and `3` for Yara close together.
4. Check for one confirmation and one capacity rejection. The administrator's capacity report should show 10 tickets sold and 0 available. The screening should have two purchase rows, including the original sample purchase.

### Test results

The following checks were run on MySQL 8.0.46 with isolated sample databases.

| Check | Observed result |
| --- | --- |
| Invalid credentials | The app rejected the login and prompted again. |
| Unknown payment method or a method owned by another client | The app rejected the purchase and availability stayed the same. |
| Two tickets requested with one seat left | The app rejected the purchase. |
| Invalid film, room, language, hours or overlapping screening | The app rejected the screening. |
| Simulated error before committing a purchase | Rollback removed the inserted purchase and preserved availability. |
| Two connections competing for the last seat | One purchase succeeded and one was rejected. The screening ended with 10 tickets sold, 0 seats available, and exactly two purchase rows, including the original sample purchase. |
| Revenue by movie | The administrator report matched the sample purchases and included films with zero revenue. |

## 5. Group contributions

| Group member | Assignment steps | Contribution |
| --- | --- | --- |
| Gabriele Agosta | **1** | Designed and revised the conceptual ER diagram for the cinema ticketing system. |
| Carla Direnzo | **2–4** (shared with Yara) | Translated the ER model into the relational schema, prepared the synthetic dataset, wrote the five SQL queries, and reviewed the final SQL files with Yara. |
| Yara Messina | **2–4** (shared with Carla) | Worked with Carla on the relational schema, synthetic dataset, five SQL queries, and final review of the schema, data, and queries. |
| Alessandro Vertunni | **4–5** | Contributed SQL queries and built the Python command-line application, including login and the client and administrator menus. |
| Simone Prezioso | **6–7** | Implemented the booking transaction, verified concurrent booking, and integrated the administrator revenue report. |
