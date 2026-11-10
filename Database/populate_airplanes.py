from pathlib import Path
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / "Backend" / ".env")

# New airplanes to add.
# model_id comes from your existing aircraft_model table.
new_airplanes = [
    (1, "AP-SR01", 2020, "active"),
    (1, "AP-SR02", 2021, "active"),
    (1, "AP-SR03", 2022, "active"),
    (2, "AP-SR04", 2019, "active"),
    (2, "AP-SR05", 2020, "active"),
    (2, "AP-SR06", 2021, "active"),
    (3, "AP-SR07", 2018, "active"),
    (3, "AP-SR08", 2019, "active"),
]

conn = psycopg2.connect(os.environ["DATABASE_URL"])

try:
    cur = conn.cursor()

    print("Checking existing airplanes...")

    cur.execute("SELECT registration_no FROM airplane")
    existing_registrations = {row[0] for row in cur.fetchall()}

    added_airplanes = 0
    added_seats = 0

    for model_id, registration, manufacture_year, status in new_airplanes:

        if registration in existing_registrations:
            print(f"SKIP: {registration} already exists")
            continue

        # Get the model's seat information.
        cur.execute("""
            SELECT seat_capacity, business_seats, first_seats
            FROM aircraft_model
            WHERE model_id = %s
        """, (model_id,))

        model = cur.fetchone()

        if model is None:
            raise RuntimeError(
                f"Aircraft model {model_id} does not exist."
            )

        seat_capacity, business_seats, first_seats = model

        # Insert airplane.
        cur.execute("""
            INSERT INTO airplane (
                model_id,
                registration_no,
                manufacture_year,
                status
            )
            VALUES (%s, %s, %s, %s)
            RETURNING airplane_id
        """, (
            model_id,
            registration,
            manufacture_year,
            status
        ))

        airplane_id = cur.fetchone()[0]

        print(
            f"Added airplane {registration} "
            f"(airplane_id={airplane_id}, model_id={model_id})"
        )

        # Create seats.
        # First seats come first, then business, then economy.
        seat_number = 1

        # First class
        for i in range(first_seats):
            cur.execute("""
                INSERT INTO seat (
                    airplane_id,
                    seat_number,
                    seat_class
                )
                VALUES (%s, %s, %s)
            """, (
                airplane_id,
                f"F{seat_number}",
                "first"
            ))
            seat_number += 1
            added_seats += 1

        # Business class
        for i in range(business_seats):
            cur.execute("""
                INSERT INTO seat (
                    airplane_id,
                    seat_number,
                    seat_class
                )
                VALUES (%s, %s, %s)
            """, (
                airplane_id,
                f"B{seat_number}",
                "business"
            ))
            seat_number += 1
            added_seats += 1

        # Economy
        economy_seats = seat_capacity - business_seats - first_seats

        for i in range(economy_seats):
            cur.execute("""
                INSERT INTO seat (
                    airplane_id,
                    seat_number,
                    seat_class
                )
                VALUES (%s, %s, %s)
            """, (
                airplane_id,
                f"E{seat_number}",
                "economy"
            ))
            seat_number += 1
            added_seats += 1

        added_airplanes += 1

    conn.commit()

    print()
    print("SUCCESS")
    print(f"New airplanes added: {added_airplanes}")
    print(f"New seats added:     {added_seats}")

except Exception:
    conn.rollback()
    print()
    print("ERROR: Nothing was saved because the transaction was rolled back.")
    raise

finally:
    conn.close()


