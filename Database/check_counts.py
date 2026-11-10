from pathlib import Path
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / "Backend" / ".env")

conn = psycopg2.connect(os.environ["DATABASE_URL"])
cur = conn.cursor()

tables = [
    "aircraft_model",
    "airplane",
    "airport",
    "flight",
    "seat",
    "passenger",
    "booking",
    "ticket"
]

print("--- CURRENT SKYRESERVE DATA ---")

for table in tables:
    cur.execute(f"SELECT COUNT(*) FROM {table}")
    count = cur.fetchone()[0]
    print(f"{table:20} {count}")

cur.close()
conn.close()


