from pathlib import Path
import os
from datetime import datetime, timedelta, timezone
import psycopg2
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / "Backend" / ".env")

conn = psycopg2.connect(os.environ["DATABASE_URL"])

try:
    cur = conn.cursor()

    # ---------------------------------------------------------
    # Get existing airplanes
    # ---------------------------------------------------------
    cur.execute("""
        SELECT airplane_id, model_id
        FROM airplane
        WHERE status = 'active'
        ORDER BY airplane_id
    """)

    airplanes = cur.fetchall()

    if not airplanes:
        raise RuntimeError("No active airplanes were found.")

    # ---------------------------------------------------------
    # Get existing airports
    # ---------------------------------------------------------
    cur.execute("""
        SELECT airport_code
        FROM airport
        ORDER BY airport_code
    """)

    airports = [row[0] for row in cur.fetchall()]

    if len(airports) < 2:
        raise RuntimeError("At least two airports are required.")

    # ---------------------------------------------------------
    # Existing flight numbers
    # ---------------------------------------------------------
    cur.execute("""
        SELECT flight_number
        FROM flight
    """)

    existing_flight_numbers = {
        row[0] for row in cur.fetchall()
    }

    # ---------------------------------------------------------
    # Routes using your existing airports
    # ---------------------------------------------------------
    routes = [
        ("KHI", "JFK", 850),
        ("JFK", "KHI", 820),
        ("KHI", "DXB", 220),
        ("DXB", "KHI", 220),
        ("DXB", "SIN", 350),
        ("SIN", "DXB", 340),
        ("SIN", "HKG", 280),
        ("HKG", "SIN", 270),
        ("JFK", "LHR", 700),
        ("LHR", "JFK", 680),
        ("DXB", "LHR", 550),
        ("LHR", "DXB", 530),
        ("JFK", "HKG", 900),
        ("HKG", "JFK", 880),
        ("SIN", "JFK", 950),
        ("JFK", "SIN", 930),
    ]

    # Make sure every route uses an airport that actually exists.
    valid_routes = [
        route for route in routes
        if route[0] in airports and route[1] in airports
    ]

    if not valid_routes:
        raise RuntimeError("No valid routes were found.")

    # ---------------------------------------------------------
    # Generate 50 future flights
    # ---------------------------------------------------------
    flights_to_add = []

    # Start tomorrow at 08:00 UTC.
    start_time = datetime.now(timezone.utc).replace(
        hour=8,
        minute=0,
        second=0,
        microsecond=0
    ) + timedelta(days=1)

    for i in range(50):

        departure_airport, arrival_airport, base_price = valid_routes[
            i % len(valid_routes)
        ]

        airplane_id, model_id = airplanes[
            i % len(airplanes)
        ]

        # Spread flights across future days.
        departure = start_time + timedelta(
            days=i // 3,
            hours=(i % 3) * 4
        )

        # Flight duration between 2 and 14 hours.
        duration_hours = 2 + (i % 7) * 2

        arrival = departure + timedelta(
            hours=duration_hours
        )

        # Generate a unique flight number.
        flight_number = f"SR{100 + i}"

        while flight_number in existing_flight_numbers:
            flight_number = f"SR{1000 + i}"

        existing_flight_numbers.add(flight_number)

        # Slightly vary prices.
        price = base_price + ((i % 5) * 25)

        flights_to_add.append((
            flight_number,
            airplane_id,
            departure_airport,
            arrival_airport,
            departure,
            arrival,
            price,
            "scheduled"
        ))

    # ---------------------------------------------------------
    # Insert flights
    # ---------------------------------------------------------
    for flight in flights_to_add:

        cur.execute("""
            INSERT INTO flight (
                flight_number,
                airplane_id,
                departure_airport,
                arrival_airport,
                scheduled_departure,
                scheduled_arrival,
                base_price,
                status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, flight)

    conn.commit()

    print()
    print("=" * 60)
    print("SUCCESS")
    print("=" * 60)
    print(f"New flights added: {len(flights_to_add)}")

except Exception:
    conn.rollback()
    print()
    print("=" * 60)
    print("ERROR")
    print("=" * 60)
    print("Nothing was saved because the transaction was rolled back.")
    raise

finally:
    conn.close()


