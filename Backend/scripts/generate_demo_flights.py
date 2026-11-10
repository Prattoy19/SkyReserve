import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import random
import argparse

from airline_api import db
from airline_api.app import create_app

# ============================================================
# SKYRESERVE - DEMO FLIGHT GENERATOR
# Preview only: DOES NOT INSERT INTO THE DATABASE
# ============================================================

TOTAL_NEW_FLIGHTS = 500
FLIGHT_NUMBER_START = 1001
TURNAROUND_HOURS = 3
RANDOM_SEED = 20261105

AIRPORTS = {
    "DXB": {"city": "Dubai", "timezone": "Asia/Dubai"},
    "HKG": {"city": "Hong Kong", "timezone": "Asia/Hong_Kong"},
    "JFK": {"city": "New York", "timezone": "America/New_York"},
    "KHI": {"city": "Karachi", "timezone": "Asia/Karachi"},
    "LHR": {"city": "London", "timezone": "Europe/London"},
    "SIN": {"city": "Singapore", "timezone": "Asia/Singapore"},
}

# Approximate demo flight durations in hours.
# These are simulated schedules, not real airline timetables.
ROUTE_HOURS = {
    ("DXB", "KHI"): 2.2,
    ("DXB", "HKG"): 7.5,
    ("DXB", "JFK"): 14.0,
    ("DXB", "LHR"): 7.5,
    ("DXB", "SIN"): 7.5,
    ("HKG", "JFK"): 15.0,
    ("HKG", "KHI"): 6.0,
    ("HKG", "LHR"): 12.5,
    ("HKG", "SIN"): 4.0,
    ("JFK", "KHI"): 14.0,
    ("JFK", "LHR"): 7.0,
    ("JFK", "SIN"): 19.0,
    ("KHI", "LHR"): 8.5,
    ("KHI", "SIN"): 5.5,
    ("LHR", "SIN"): 13.0,
}

# Add reverse routes with the same approximate durations.
for (origin, destination), hours in list(ROUTE_HOURS.items()):
    ROUTE_HOURS[(destination, origin)] = hours


def get_route_duration(origin, destination):
    return ROUTE_HOURS.get((origin, destination))


def main(insert=False):
    random.seed(RANDOM_SEED)

    app = create_app()

    with app.app_context():
        with db.get_db() as conn:

            print("\n========== LOADING AIRCRAFT ==========")

            aircraft = db.fetch_all(conn, """
                SELECT airplane_id, registration_no
                FROM airplane
                WHERE status = 'active'
                ORDER BY airplane_id
            """)

            if len(aircraft) < 2:
                raise RuntimeError(
                    "At least two active aircraft are required."
                )

            for plane in aircraft:
                print(plane)

            print("\n========== LOADING EXISTING FLIGHTS ==========")

            existing = db.fetch_all(conn, """
                SELECT airplane_id, flight_number,
                       departure_airport, arrival_airport,
                       scheduled_departure, scheduled_arrival
                FROM flight
                ORDER BY scheduled_departure
            """)

            for flight in existing:
                print(flight)

            print("\n========== CHECKING FLIGHT NUMBERS ==========")

            existing_numbers = {
                row["flight_number"]
                for row in db.fetch_all(
                    conn,
                    "SELECT flight_number FROM flight"
                )
            }

            proposed_numbers = {
                f"SR{number}"
                for number in range(
                    FLIGHT_NUMBER_START,
                    FLIGHT_NUMBER_START + TOTAL_NEW_FLIGHTS
                )
            }

            collisions = existing_numbers.intersection(proposed_numbers)

            if collisions:
                raise RuntimeError(
                    f"Flight number collisions found: {sorted(collisions)}"
                )

            print("No flight-number conflicts found.")

            print("\n========== PREPARING AIRCRAFT SCHEDULES ==========")

            schedules = {}

            for plane in aircraft:
                plane_id = plane["airplane_id"]

                plane_flights = [
                    flight for flight in existing
                    if flight["airplane_id"] == plane_id
                ]

                if plane_flights:
                    last_flight = max(
                        plane_flights,
                        key=lambda item: item["scheduled_arrival"]
                    )

                    schedules[plane_id] = {
                        "airport": last_flight["arrival_airport"],
                        "available": (
                            last_flight["scheduled_arrival"]
                            + timedelta(hours=TURNAROUND_HOURS)
                        ),
                        "registration": plane["registration_no"],
                    }
                else:
                    schedules[plane_id] = {
                        "airport": "KHI",
                        "available": datetime(
                            2026, 11, 10, 8, 0,
                            tzinfo=ZoneInfo("Asia/Karachi")
                        ),
                        "registration": plane["registration_no"],
                    }

                print(plane["registration_no"], schedules[plane_id])

            print("\n========== GENERATING FLIGHTS ==========")

            generated = []

            plane_ids = list(schedules.keys())

            for index in range(TOTAL_NEW_FLIGHTS):

                plane_id = plane_ids[index % len(plane_ids)]
                state = schedules[plane_id]

                origin = state["airport"]

                destinations = [
                    code for code in AIRPORTS
                    if code != origin
                    and get_route_duration(origin, code) is not None
                ]

                if not destinations:
                    raise RuntimeError(
                        f"No valid destination from {origin}"
                    )

                destination = random.choice(destinations)

                origin_tz = ZoneInfo(AIRPORTS[origin]["timezone"])
                departure = state["available"].astimezone(origin_tz)

                # Vary departure time slightly for demo realism.
                departure += timedelta(
                    minutes=random.choice([0, 15, 30, 45, 60])
                )

                duration = get_route_duration(origin, destination)
                duration += random.uniform(-0.25, 0.35)

                arrival = (
                    departure + timedelta(hours=duration)
                ).astimezone(
                    ZoneInfo(AIRPORTS[destination]["timezone"])
                )

                flight_number = f"SR{FLIGHT_NUMBER_START + index}"

                base_price = round(
                    random.uniform(180, 1250), 2
                )

                generated.append({
                    "flight_number": flight_number,
                    "airplane_id": plane_id,
                    "departure_airport": origin,
                    "arrival_airport": destination,
                    "scheduled_departure": departure,
                    "scheduled_arrival": arrival,
                    "base_price": base_price,
                    "status": "scheduled",
                })

                # The aircraft becomes available after arrival
                # plus its turnaround period.
                state["airport"] = destination
                state["available"] = (
                    arrival + timedelta(hours=TURNAROUND_HOURS)
                )

            print("\n========== SCHEDULE VALIDATION ==========")

            validation_errors = []

            for plane in aircraft:
                plane_id = plane["airplane_id"]

                timeline = [
                    flight for flight in existing
                    if flight["airplane_id"] == plane_id
                ]

                timeline.extend([
                    flight for flight in generated
                    if flight["airplane_id"] == plane_id
                ])

                timeline.sort(
                    key=lambda flight: flight["scheduled_departure"]
                )

                for previous, current in zip(timeline, timeline[1:]):

                    gap = (
                        current["scheduled_departure"]
                        - previous["scheduled_arrival"]
                    )

                    if gap < timedelta(hours=TURNAROUND_HOURS):
                        validation_errors.append(
                            f"{plane['registration_no']}: "
                            f"Insufficient turnaround between "
                            f"{previous['flight_number']} and "
                            f"{current['flight_number']}"
                        )

                    if (
                        previous["arrival_airport"]
                        != current["departure_airport"]
                    ):
                        validation_errors.append(
                            f"{plane['registration_no']}: "
                            f"Airport continuity error between "
                            f"{previous['flight_number']} and "
                            f"{current['flight_number']}"
                        )

            if validation_errors:
                print("VALIDATION FAILED:")
                for error in validation_errors:
                    print(error)
                raise RuntimeError(
                    "Schedule validation failed. Do not insert flights."
                )

            print("PASS: No aircraft schedule overlaps.")
            print("PASS: Minimum 3-hour turnaround maintained.")
            print("PASS: Aircraft airport continuity maintained.")
            print("PASS: All aircraft schedules validated.")
            print("\n========== PREVIEW SUMMARY ==========")
            print("Generated flights:", len(generated))
            print("Existing flights preserved:", len(existing))
            print("Expected total after insertion:", len(existing) + len(generated))

            print("\n========== AIRCRAFT DISTRIBUTION ==========")

            for plane in aircraft:
                count = sum(
                    1 for flight in generated
                    if flight["airplane_id"] == plane["airplane_id"]
                )
                print(
                    plane["registration_no"],
                    "->",
                    count,
                    "new flights"
                )

            print("\n========== ROUTE DISTRIBUTION ==========")

            route_counts = {}

            for flight in generated:
                route = (
                    flight["departure_airport"],
                    flight["arrival_airport"]
                )
                route_counts[route] = route_counts.get(route, 0) + 1

            for route, count in sorted(route_counts.items()):
                print(f"{route[0]} -> {route[1]}: {count}")

            print("\n========== FIRST 10 FLIGHTS ==========")

            for flight in generated[:10]:
                print(
                    flight["flight_number"],
                    "| Aircraft:", flight["airplane_id"],
                    "|", flight["departure_airport"],
                    "->", flight["arrival_airport"],
                    "| Departure:", flight["scheduled_departure"],
                    "| Arrival:", flight["scheduled_arrival"],
                    "| Price:", flight["base_price"]
                )

            print("\n========== LAST 5 FLIGHTS ==========")

            for flight in generated[-5:]:
                print(
                    flight["flight_number"],
                    "|", flight["departure_airport"],
                    "->", flight["arrival_airport"],
                    "| Departure:", flight["scheduled_departure"],
                    "| Arrival:", flight["scheduled_arrival"]
                )

            if not insert:
                print("\nPREVIEW COMPLETE.")
                print("No flights were inserted or changed.")
            if insert:
                print("\n========== INSERT CONFIRMATION ==========")
                print("You are about to insert", len(generated), "flights.")
                print("Existing flights will not be modified.")

                confirmation = input(
                    'Type INSERT 500 FLIGHTS to continue: '
                )

                if confirmation != "INSERT 500 FLIGHTS":
                    print("Insertion cancelled. No flights were inserted.")
                    return

                print("\n========== INSERTING FLIGHTS ==========")

                insert_sql = """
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
                    VALUES (
                        %(flight_number)s,
                        %(airplane_id)s,
                        %(departure_airport)s,
                        %(arrival_airport)s,
                        %(scheduled_departure)s,
                        %(scheduled_arrival)s,
                        %(base_price)s,
                        %(status)s
                    )
                    RETURNING flight_id, flight_number
                """

                inserted = []

                for flight in generated:
                    inserted.append(
                        db.fetch_one(conn, insert_sql, flight)
                    )

                expected_flight_numbers = {
                    f"SR{number}"
                    for number in range(
                        FLIGHT_NUMBER_START,
                        FLIGHT_NUMBER_START + TOTAL_NEW_FLIGHTS
                    )
                }

                inserted_flight_numbers = {
                    row["flight_number"]
                    for row in inserted
                }

                if (
                    len(inserted) != TOTAL_NEW_FLIGHTS
                    or inserted_flight_numbers != expected_flight_numbers
                ):
                    raise RuntimeError(
                        "Inserted flight verification failed. "
                        "Transaction will roll back."
                    )

                verification = db.fetch_one(
                    conn,
                    """
                    SELECT COUNT(*) AS total
                    FROM flight
                    WHERE flight_number = ANY(%s)
                    """,
                    (list(expected_flight_numbers),)
                )

                if verification["total"] != TOTAL_NEW_FLIGHTS:
                    raise RuntimeError(
                        "Database verification failed. "
                        "Transaction will roll back."
                    )

                print(
                    "Successfully inserted and verified:",
                    verification["total"],
                    "flights."
                )
                print(
                    "All flight numbers match the expected SR1001-SR1500 range."
                )
                print(
                    "The transaction will commit when the database context closes."
                )

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate SkyReserve demo flights."
    )

    parser.add_argument(
        "--insert",
        action="store_true",
        help="Insert generated flights after explicit confirmation."
    )

    args = parser.parse_args()

    main(insert=args.insert)
