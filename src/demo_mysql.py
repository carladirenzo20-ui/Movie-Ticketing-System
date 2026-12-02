"""Run a private MySQL instance for the browser demo."""

import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from contextlib import contextmanager

import mysql.connector


ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / "instance" / "web-mysql"


def find_mysqld():
    from shutil import which

    if path := os.environ.get("CINEMA_MYSQLD"):
        return Path(path).resolve()
    if path := which("mysqld"):
        return Path(path).resolve()
    if os.name == "nt":
        server = Path(os.environ["ProgramFiles"]) / "MySQL"
        if matches := sorted(server.glob("MySQL Server */bin/mysqld.exe"), reverse=True):
            return matches[0]
    raise RuntimeError("mysqld non trovato. Imposta CINEMA_MYSQLD al percorso di mysqld.")


def configure_server(path, data):
    base = path.parent.parent
    return [str(path), "--no-defaults", f"--basedir={base}", f"--datadir={data}"]


def ensure_database(db):
    with db.cursor() as cursor:
        cursor.execute("SHOW DATABASES LIKE 'cinema_db'")
        if cursor.fetchone() is not None:
            return
        cursor.execute("CREATE DATABASE cinema_db CHARACTER SET utf8mb4")
        cursor.execute("USE cinema_db")
        try:
            for name in ("schema.sql", "data.sql"):
                cursor.execute((ROOT / name).read_text(encoding="utf-8-sig"))
                while cursor.nextset():
                    pass
            db.commit()
        except Exception:
            db.rollback()
            cursor.execute("DROP DATABASE cinema_db")
            raise


def wait_for_mysql(process, settings, log):
    for _ in range(90):
        if process.poll() is not None:
            break
        try:
            return mysql.connector.connect(**settings)
        except mysql.connector.Error as error:
            if error.errno == 1045:
                raise RuntimeError(f"MySQL demo non accetta le credenziali locali. Consulta {log}.") from error
            time.sleep(0.5)
    raise RuntimeError(f"MySQL demo non si è avviato. Consulta {log}.")


@contextmanager
def demo_database(port):
    path = find_mysqld()
    data = DEMO_DIR / "data"
    password_file = DEMO_DIR / "passwords"
    log = DEMO_DIR / "mysql.log"
    init_file = DEMO_DIR / "bootstrap.sql"
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    with socket.socket() as test_socket:
        test_socket.bind(("127.0.0.1", port))
    command = configure_server(path, data)
    if not (data / "mysql").exists():
        print("Inizializzo il database MySQL demo…", flush=True)
        subprocess.run(
            [*command, "--initialize-insecure", f"--log-error={log}"],
            check=True,
        )
    if not password_file.exists():
        password_file.touch(mode=0o600, exist_ok=False)
        password_file.write_text(secrets.token_hex(24) + "\n" + secrets.token_hex(24), encoding="ascii")
    root_password, app_password = password_file.read_text(encoding="ascii").splitlines()
    init_file.write_text(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{root_password}';\n", encoding="ascii")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    process = subprocess.Popen(
        [*command, f"--port={port}", "--bind-address=127.0.0.1", "--mysqlx=OFF",
         f"--log-error={log}", f"--init-file={init_file}"],
        creationflags=flags,
        start_new_session=os.name != "nt",
    )
    settings = {"host": "127.0.0.1", "port": port, "user": "root", "password": root_password, "connection_timeout": 2}
    try:
        with wait_for_mysql(process, settings, log) as db:
            init_file.unlink(missing_ok=True)
            ensure_database(db)
            with db.cursor() as cursor:
                cursor.execute("CREATE USER IF NOT EXISTS 'cinema_web'@'localhost' IDENTIFIED BY %s", (app_password,))
                cursor.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON cinema_db.* TO 'cinema_web'@'localhost'")
        yield {**settings, "user": "cinema_web", "password": app_password, "database": "cinema_db"}
    finally:
        init_file.unlink(missing_ok=True)
        if process.poll() is None:
            try:
                with mysql.connector.connect(**settings) as db:
                    with db.cursor() as cursor:
                        cursor.execute("SHUTDOWN")
            except mysql.connector.Error:
                process.terminate()
            process.wait(timeout=30)
