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
    "seat",
    "airport",
    "flight"
]

for table in tables:
    print()
    print("=" * 60)
    print(f"TABLE: {table}")
    print("=" * 60)

    cur.execute("""
        SELECT
            column_name,
            data_type,
            is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = %s
        ORDER BY ordinal_position
    """, (table,))

    for column in cur.fetchall():
        print(f"{column[0]:30} {column[1]:20} nullable={column[2]}")

cur.close()
conn.close()


