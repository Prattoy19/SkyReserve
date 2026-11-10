from pathlib import Path
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / "Backend" / ".env")

conn = psycopg2.connect(os.environ["DATABASE_URL"])
cur = conn.cursor()

print("=" * 80)
print("FLIGHT CONSTRAINTS")
print("=" * 80)

cur.execute("""
    SELECT
        tc.constraint_name,
        tc.constraint_type,
        kcu.column_name,
        ccu.table_name AS referenced_table,
        ccu.column_name AS referenced_column
    FROM information_schema.table_constraints tc
    LEFT JOIN information_schema.key_column_usage kcu
        ON tc.constraint_name = kcu.constraint_name
        AND tc.table_schema = kcu.table_schema
    LEFT JOIN information_schema.constraint_column_usage ccu
        ON tc.constraint_name = ccu.constraint_name
        AND tc.table_schema = ccu.table_schema
    WHERE tc.table_schema = 'public'
      AND tc.table_name = 'flight'
    ORDER BY tc.constraint_type, tc.constraint_name
""")

for row in cur.fetchall():
    print(row)

print()
print("=" * 80)
print("FLIGHT CHECK CONSTRAINTS")
print("=" * 80)

cur.execute("""
    SELECT
        conname,
        pg_get_constraintdef(oid)
    FROM pg_constraint
    WHERE conrelid = 'public.flight'::regclass
      AND contype = 'c'
    ORDER BY conname
""")

for row in cur.fetchall():
    print(row[0], ":", row[1])

cur.close()
conn.close()


