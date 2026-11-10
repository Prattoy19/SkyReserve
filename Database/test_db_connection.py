from pathlib import Path
from dotenv import dotenv_values
import psycopg2

config = dotenv_values(Path(__file__).resolve().parents[1] / "Backend" / ".env")
conn = psycopg2.connect(config["DATABASE_URL"])

try:
    with conn.cursor() as cur:
        cur.execute("SELECT current_database(), current_user")
        database, user = cur.fetchone()
        print("Database connection: SUCCESS")
        print("Database:", database)
        print("Application user:", user)
finally:
    conn.close()


