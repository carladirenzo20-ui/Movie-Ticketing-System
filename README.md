# Movie Ticketing System

## Cinema Studio — app web

Con Python 3 e MySQL Server 8 installati, esegui dalla cartella del progetto.

```powershell
python -m pip install "mysql-connector-python>=9.2"
python src/web_server.py --demo
```

Apri [Cinema Studio](http://127.0.0.1:8765). Scegli **Cliente** e usa Carla o Yara, oppure scegli **Amministratore** e usa Admin. I pulsanti demo compilano le credenziali originali.

La modalità demo avvia un’istanza locale di MySQL sulla porta 3307, isolata dal servizio MySQL esistente. Al primo avvio importa `schema.sql` e `data.sql` in `instance/web-mysql/`. Le date del programma e gli acquisti preesistenti sono quelli del dataset originale. I cambiamenti persistono tra i riavvii. Se `mysqld` non viene trovato automaticamente, imposta `CINEMA_MYSQLD` al percorso del suo eseguibile.

Il cliente può consultare gli spettacoli, prenotare, rivedere i propri acquisti e gestire riferimenti di pagamento dimostrativi. L’amministratore può aggiungere spettacoli, controllare la disponibilità e consultare gli incassi per film. Le prenotazioni usano la stessa transazione MySQL della CLI. L’app non elabora addebiti.

Per collegare un database `cinema_db` già inizializzato, imposta `MYSQL_USER` e `MYSQL_PASSWORD` come indicato sotto e avvia `python src/web_server.py` senza `--demo`. Puoi configurare `MYSQL_HOST`, `MYSQL_PORT` e `MYSQL_DATABASE`. Il server web ascolta su loopback. `--port` cambia la porta web, mentre `--demo-mysql-port` cambia la porta dell’istanza demo.

Locandine da [The Movie Database](https://www.themoviedb.org/) e [Posteritati](https://posteritati.com/film/330/amelie). Il fotogramma di *Dune: Part Two* è ripreso da [Kotaku](https://kotaku.com/dune-part-2-review-1851275251). I font Inter e Barlow Condensed sono distribuiti con licenza SIL Open Font License.

## CLI originale

A MySQL database and Python command-line application for a cinema. Clients can search screenings, buy tickets, view their purchases and manage payment methods. Administrators can schedule screenings, check available seats and view revenue by movie.

## Setup

Use MySQL 8.0.16 or later and Python 3. From the project folder, install MySQL Connector/Python.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install mysql-connector-python
```

Open the MySQL command-line client from the same folder. Adjust the executable path for your installation.

```powershell
& 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe' -u root -p --default-character-set=utf8mb4
```

At the MySQL prompt, create an empty database, load the schema and sample data, and run the five example queries.

```sql
CREATE DATABASE cinema_db CHARACTER SET utf8mb4;
USE cinema_db;
SOURCE schema.sql;
SOURCE data.sql;
SOURCE queries.sql;
```

In PowerShell, set the MySQL credentials and run the app.

```powershell
$env:MYSQL_USER = 'root'
$env:MYSQL_PASSWORD = Read-Host 'MySQL password'
.\.venv\Scripts\python.exe src/main.py
```

The connection uses `localhost:3306` and `cinema_db` by default. To use a different installation, set `MYSQL_HOST`, `MYSQL_PORT` or `MYSQL_DATABASE`.

| Demo role | Email | Password |
| --- | --- | --- |
| Client | `carla.direnzo@email.it` | `hash_pwd_1` |
| Client | `yara.messina@email.it` | `hash_pwd_2` |
| Administrator | `admin@cinema.it` | `hash_pwd_admin` |

These are synthetic accounts. The demo passwords are literal and case-sensitive. The role comes from MySQL after login.

## ER model and assumptions

The conceptual model is in [ER_diagram.pdf](ER_diagram.pdf). The SQL schema implements `Users` with `Client` and `Administrator` subtypes. Each account has one role and a unique email, and each client has an address.

- A screening is identified by its room, date and start time. A purchase can include multiple tickets for that screening. Seats are sold by quantity.
- Each sample movie has at least one genre and one available language. `Movie_Genres` and `Movie_Languages` hold those values. The diagram's screening language maps to `Schedule.movie_language`, which must be among the selected film's available languages.
- The app checks that a screening fits between 10:00 and 23:59, including the film's runtime. Two screenings in the same room can touch at the start and end times. When two administrators add screenings to the same room, the room lock makes the overlap checks run in order.
- Each purchase stores its quantity in `Ticket_Purchase.ticket_sold`. `Screening_Sales` sums those quantities per screening. Available seats are room capacity minus that sum. A booking updates the derived total by recording its purchase.
- The ER allows purchases without a registered payment method. A null method ID represents cash. A registered method must belong to the buyer. A method linked to a previous purchase cannot be deleted.
- The price starts at EUR 15, with EUR 5 for 3D and EUR 3 for enhanced sound. The full price gets a 20% discount if the film was released more than two years before the screening. The order total is stored with the purchase.

## SQL queries and analytics

`queries.sql` demonstrates screening search, parameterized purchase history, revenue by movie, remaining seats from a selected date, and clients who bought more than one ticket. The date filter uses the fixed sample dates so the query works whenever the project is demonstrated.

Administrator menu option 4 runs the revenue query. It joins movies, screenings and purchases, then uses `COUNT` and `SUM` to report purchases and revenue per film, including films with zero sales. With the original sample data, Dune: Part Two shows one purchase and EUR 144.00, and the total revenue across all films is EUR 339.20.

## Booking transaction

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
| Two connections competing for the last seat | One confirmed, one was rejected, and the sold total reached 10. |
| Revenue by movie | The administrator report matched the sample purchases and included films with zero revenue. |

## Group contributions

| Member | Work recorded in the repository |
| --- | --- |
| Carla Direnzo | Initial relational schema and sample data. |
| Gabriele Agosta | ER diagram design and revisions. |
| Alessandro Vertunni | Python application, login, client and administrator menus, and SQL queries. |
| Simone Prezioso | Booking transaction, concurrency checks, reporting integration and updates for the final ER. |
