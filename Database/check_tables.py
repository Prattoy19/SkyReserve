from pathlib import Path
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / "Backend" / ".env")

conn = psycopg2.connect(os.environ["DATABASE_URL"])
cur = conn.cursor()

cur.execute("""
    SELECT table_name
    FROM information_schema.tables
    WHERE table_schema = 'public'
    ORDER BY table_name
""")

print("--- TABLES IN SKYRESERVE DATABASE ---")

for row in cur.fetchall():
    print(row[0])

cur.close()
conn.close()


