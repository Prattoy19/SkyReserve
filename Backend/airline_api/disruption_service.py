"""Database helpers for flight disruption and passenger recovery workflows."""

from . import db


def resolve_open_disruptions(conn, flight_id, *, passenger_state="resolved"):
    """Close active disruption records before a flight returns to normal."""
    rows = db.fetch_all(
        conn,
        """
        SELECT disruption_id
        FROM flight_disruption
        WHERE flight_id = %s AND status = 'open'
        FOR UPDATE
        """,
        (flight_id,),
    )
    for row in rows:
        disruption_id = row["disruption_id"]
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE flight_disruption
                SET status = 'resolved', resolved_at = CURRENT_TIMESTAMP
                WHERE disruption_id = %s AND status = 'open'
                """,
                (disruption_id,),
            )
            cur.execute(
                """
                UPDATE flight_disruption_passenger
                SET status = %s, updated_at = CURRENT_TIMESTAMP
                WHERE disruption_id = %s AND status = 'affected'
                """,
                (passenger_state, disruption_id),
            )


def create_disruption(conn, flight_id, status, admin_user_id, *, previous_status, delay_minutes=60):
    """Create an incident and notify each customer with an active ticket."""
    if status not in ("delayed", "cancelled"):
        return None

    flight = db.fetch_one(
        conn,
        """
        SELECT flight_id, flight_number, departure_airport, arrival_airport,
               scheduled_departure, scheduled_arrival
        FROM flight WHERE flight_id = %s
        """,
        (flight_id,),
    )
    if not flight:
        return None

    kind = "cancelled" if status == "cancelled" else "delay"
    if kind == "cancelled":
        message = "Your flight was cancelled. Review alternative flights in Flight Recovery."
        delay_value = None
    else:
        message = (
            f"Your flight is delayed by approximately {int(delay_minutes)} minutes. "
            "Review available alternatives in Flight Recovery."
        )
        delay_value = int(delay_minutes)

    incident = db.fetch_one(
        conn,
        """
        INSERT INTO flight_disruption
            (flight_id, disruption_type, previous_status, current_status,
             estimated_delay_minutes, message, created_by_user_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING disruption_id
        """,
        (
            flight_id, kind, previous_status,
            status, delay_value, message, admin_user_id,
        ),
    )
    disruption_id = incident["disruption_id"]

    affected = db.fetch_all(
        conn,
        """
        SELECT t.ticket_id, t.booking_id, t.passenger_id,
               b.created_by_user_id AS recipient_user_id
        FROM ticket t
        JOIN booking b ON b.booking_id = t.booking_id
        WHERE t.flight_id = %s
          AND t.status <> 'cancelled'
          AND b.status = 'confirmed'
        ORDER BY t.ticket_id
        """,
        (flight_id,),
    )

    for ticket in affected:
        passenger_record = db.fetch_one(
            conn,
            """
            INSERT INTO flight_disruption_passenger
                (disruption_id, ticket_id, booking_id, passenger_id, recipient_user_id)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING disruption_passenger_id
            """,
            (
                disruption_id, ticket["ticket_id"], ticket["booking_id"],
                ticket["passenger_id"], ticket["recipient_user_id"],
            ),
        )
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO notification
                    (recipient_user_id, notification_type, disruption_passenger_id)
                VALUES (%s, 'flight_disruption', %s)
                """,
                (
                    ticket["recipient_user_id"],
                    passenger_record["disruption_passenger_id"],
                ),
            )

    if not affected:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE flight_disruption
                SET status = 'resolved', resolved_at = CURRENT_TIMESTAMP
                WHERE disruption_id = %s
                """,
                (disruption_id,),
            )

    return disruption_id
