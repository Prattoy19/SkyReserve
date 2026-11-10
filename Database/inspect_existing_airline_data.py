from pathlib import Path
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / "Backend" / ".env")

conn = psycopg2.connect(os.environ["DATABASE_URL"])
cur = conn.cursor()

queries = {
    "AIRCRAFT MODELS": """
        SELECT model_id, model_name, manufacturer,
               seat_capacity, business_seats, first_seats
        FROM aircraft_model
        ORDER BY model_id
    """,

    "AIRPLANES": """
        SELECT airplane_id, model_id, registration_no,
               manufacture_year, status
        FROM airplane
        ORDER BY airplane_id
    """,

    "AIRPORTS": """
        SELECT airport_code, name, city, country, timezone
        FROM airport
        ORDER BY airport_code
    """,

    "FLIGHTS": """
        SELECT flight_id, flight_number, airplane_id,
               departure_airport, arrival_airport,
               scheduled_departure, scheduled_arrival,
               base_price, status
        FROM flight
        ORDER BY flight_id
    """
}

for title, query in queries.items():
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)

    cur.execute(query)

    columns = [description[0] for description in cur.description]
    print(" | ".join(columns))
    print("-" * 80)

    for row in cur.fetchall():
        print(" | ".join(str(value) for value in row))

cur.close()
conn.close()


