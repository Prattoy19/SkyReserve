from pathlib import Path
from dotenv import dotenv_values
from urllib.parse import urlparse, unquote
from getpass import getpass
import psycopg2
from psycopg2 import sql

config = dotenv_values(Path(__file__).resolve().parents[1] / "Backend" / ".env")
url = urlparse(config["DATABASE_URL"])
app_user = url.username
app_password = unquote(url.password or "")

admin_password = getpass("Enter PostgreSQL postgres password: ")

conn = psycopg2.connect(
    dbname="postgres",
    user="postgres",
    password=admin_password,
    host="127.0.0.1",
    port=5432
)
conn.autocommit = True

try:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (app_user,))
        if cur.fetchone():
            cur.execute(
                sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD %s").format(
                    sql.Identifier(app_user)
                ),
                (app_password,)
            )
        else:
            cur.execute(
                sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD %s").format(
                    sql.Identifier(app_user)
                ),
                (app_password,)
            )

        cur.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier("airline_reservation_v2"),
                sql.Identifier(app_user)
            )
        )

    print("SUCCESS: Application role created or updated.")
    print("SUCCESS: Database CONNECT permission granted.")
finally:
    conn.close()


