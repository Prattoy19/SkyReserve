"""Authenticated API routes for passenger flight recovery."""

import secrets
from datetime import datetime, timedelta, timezone

import psycopg2
from flask import g, jsonify, request

from . import db
from .travel_document_service import issue_boarding_passes


def _one(sql, params=()):
    with db.get_db() as conn:
        return db.fetch_one(conn, sql, params)


def _all(sql, params=()):
    with db.get_db() as conn:
        return db.fetch_all(conn, sql, params)


def _positive_id(value):
    if isinstance(value, bool):
        raise ValueError
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError
    if parsed <= 0 or str(parsed) != str(value).strip():
        raise ValueError
    return parsed


def _score(candidate_arrival, original_arrival):
    hours_late = max(0.0, (candidate_arrival - original_arrival).total_seconds() / 3600.0)
    return max(0, min(100, int(round(100 - hours_late * 5))))


def register_disruption_routes(app, auth_required, ApiError):
    """Register customer and administrator recovery endpoints."""

    @app.get("/api/customer/disruptions")
    @auth_required()
    def customer_disruptions():
        rows = _all(
            """
            SELECT dp.disruption_passenger_id, dp.status AS passenger_status,
                   dp.booking_id, b.booking_reference, d.disruption_id,
                   d.disruption_type, d.message, d.status AS disruption_status,
                   d.estimated_delay_minutes, d.created_at,
                   f.flight_id, f.flight_number, f.departure_airport,
                   f.arrival_airport, f.scheduled_departure, f.scheduled_arrival,
                   dp.replacement_ticket_id
            FROM flight_disruption_passenger dp
            JOIN flight_disruption d ON d.disruption_id = dp.disruption_id
            JOIN flight f ON f.flight_id = d.flight_id
            JOIN booking b ON b.booking_id = dp.booking_id
            WHERE dp.recipient_user_id = %s
            ORDER BY d.created_at DESC, dp.disruption_passenger_id DESC
            LIMIT 100
            """,
            (g.current_user["user_id"],),
        )
        return jsonify({"disruptions": rows})

    @app.get("/api/customer/disruptions/<int:case_id>/options")
    @auth_required()
    def customer_disruption_options(case_id):
        record = _one(
            """
            SELECT dp.status AS passenger_status, d.status AS disruption_status,
                   f.flight_id AS original_flight_id, f.departure_airport,
                   f.arrival_airport, f.scheduled_departure AS original_departure,
                   f.scheduled_arrival AS original_arrival, t.fare_class, t.price
            FROM flight_disruption_passenger dp
            JOIN flight_disruption d ON d.disruption_id = dp.disruption_id
            JOIN flight f ON f.flight_id = d.flight_id
            JOIN ticket t ON t.ticket_id = dp.ticket_id
            WHERE dp.disruption_passenger_id = %s
              AND dp.recipient_user_id = %s
            """,
            (case_id, g.current_user["user_id"]),
        )
        if not record:
            raise ApiError("Recovery case not found.", 404)
        if record["passenger_status"] != "affected" or record["disruption_status"] != "open":
            return jsonify({"options": [], "message": "This recovery case is no longer open."})

        options = _all(
            """
            SELECT f.flight_id, f.flight_number, f.departure_airport,
                   f.arrival_airport, f.scheduled_departure, f.scheduled_arrival,
                   f.status, s.seat_id, s.seat_number, s.seat_class
            FROM flight f
            JOIN airplane a ON a.airplane_id = f.airplane_id AND a.status = 'active'
            JOIN seat s ON s.airplane_id = f.airplane_id
            WHERE f.flight_id <> %s
              AND f.departure_airport = %s AND f.arrival_airport = %s
              AND f.status IN ('scheduled', 'delayed')
              AND f.scheduled_departure > CURRENT_TIMESTAMP
              AND f.scheduled_departure <= %s + INTERVAL '7 days'
              AND s.seat_class = %s
              AND NOT EXISTS (
                  SELECT 1 FROM ticket t
                  WHERE t.flight_id = f.flight_id AND t.seat_id = s.seat_id
                    AND t.status <> 'cancelled'
              )
            ORDER BY f.scheduled_arrival, f.scheduled_departure, s.seat_number
            LIMIT 80
            """,
            (
                record["original_flight_id"], record["departure_airport"],
                record["arrival_airport"], record["original_departure"],
                record["fare_class"],
            ),
        )
        for option in options:
            option["recovery_score"] = _score(option["scheduled_arrival"], record["original_arrival"])
            option["fare_class"] = record["fare_class"]
            option["protected_fare"] = record["price"]
        options.sort(key=lambda x: (-x["recovery_score"], x["scheduled_arrival"], x["scheduled_departure"]))
        return jsonify({
            "options": options,
            "ranking": "Score prioritizes arrival time against the original scheduled arrival.",
            "fare_class": record["fare_class"],
        })

    @app.post("/api/customer/disruptions/<int:case_id>/rebook")
    @auth_required()
    def customer_rebook_disruption(case_id):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ApiError("Send a JSON object.", 400)
        try:
            flight_id = _positive_id(data.get("flight_id"))
            seat_id = _positive_id(data.get("seat_id"))
        except ValueError:
            raise ApiError("flight_id and seat_id must be positive integers.", 400)

        user_id = g.current_user["user_id"]
        try:
            with db.get_db() as conn:
                record = db.fetch_one(
                    conn,
                    """
                    SELECT dp.status AS passenger_status, dp.ticket_id, dp.booking_id,
                           dp.passenger_id, d.disruption_id, d.status AS disruption_status,
                           f.flight_id AS original_flight_id, f.departure_airport,
                           f.arrival_airport, f.scheduled_departure AS original_departure,
                           t.fare_class, t.price, b.booking_reference
                    FROM flight_disruption_passenger dp
                    JOIN flight_disruption d ON d.disruption_id = dp.disruption_id
                    JOIN flight f ON f.flight_id = d.flight_id
                    JOIN ticket t ON t.ticket_id = dp.ticket_id
                    JOIN booking b ON b.booking_id = dp.booking_id
                    WHERE dp.disruption_passenger_id = %s
                      AND dp.recipient_user_id = %s
                    FOR UPDATE OF dp, b, t, f
                    """,
                    (case_id, user_id),
                )
                if not record:
                    raise ApiError("Recovery case not found.", 404)
                if record["passenger_status"] != "affected" or record["disruption_status"] != "open":
                    raise ApiError("This recovery case is no longer available.", 409)

                candidate = db.fetch_one(
                    conn,
                    """
                    SELECT f.flight_id, f.flight_number, f.airplane_id, f.departure_airport,
                           f.arrival_airport, f.scheduled_departure, f.scheduled_arrival,
                           f.status, a.status AS airplane_status
                    FROM flight f
                    JOIN airplane a ON a.airplane_id = f.airplane_id
                    WHERE f.flight_id = %s FOR UPDATE OF f
                    """,
                    (flight_id,),
                )
                if not candidate:
                    raise ApiError("Alternative flight not found.", 404)
                if (
                    candidate["flight_id"] == record["original_flight_id"]
                    or candidate["departure_airport"] != record["departure_airport"]
                    or candidate["arrival_airport"] != record["arrival_airport"]
                    or candidate["status"] not in ("scheduled", "delayed")
                    or candidate["airplane_status"] != "active"
                    or candidate["scheduled_departure"] <= datetime.now(timezone.utc)
                    or candidate["scheduled_departure"] > record["original_departure"] + timedelta(days=7)
                ):
                    raise ApiError("This flight is not a valid recovery alternative.", 409)

                seat = db.fetch_one(
                    conn,
                    """
                    SELECT seat_id, seat_number, seat_class
                    FROM seat WHERE seat_id = %s AND airplane_id = %s FOR UPDATE
                    """,
                    (seat_id, candidate["airplane_id"]),
                )
                if not seat or seat["seat_class"] != record["fare_class"]:
                    raise ApiError("The selected seat does not match the original fare class.", 409)
                occupied = db.fetch_one(
                    conn,
                    """
                    SELECT ticket_id FROM ticket
                    WHERE flight_id = %s AND seat_id = %s AND status <> 'cancelled'
                    """,
                    (flight_id, seat_id),
                )
                if occupied:
                    raise ApiError("That seat has just been taken. Choose another seat.", 409)

                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE ticket SET status = 'cancelled' WHERE ticket_id = %s AND status <> 'cancelled'",
                        (record["ticket_id"],),
                    )

                refunded_demo = db.fetch_one(
                    conn,
                    """
                    SELECT payment_id FROM payment
                    WHERE booking_id = %s AND payment_method = 'demo' AND status = 'refunded'
                    LIMIT 1
                    """,
                    (record["booking_id"],),
                )
                if refunded_demo:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO payment
                                (booking_id, amount, payment_method, status, transaction_ref)
                            VALUES (%s, %s, 'demo', 'completed', %s)
                            """,
                            (record["booking_id"], record["price"], "R-" + secrets.token_hex(16).upper()),
                        )

                replacement = db.fetch_one(
                    conn,
                    """
                    INSERT INTO ticket
                        (booking_id, flight_id, passenger_id, seat_id, fare_class, price)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING ticket_id
                    """,
                    (
                        record["booking_id"], flight_id, record["passenger_id"],
                        seat_id, record["fare_class"], record["price"],
                    ),
                )
                paid_demo = db.fetch_one(
                    conn,
                    "SELECT payment_id FROM payment WHERE booking_id=%s AND status='completed' LIMIT 1",
                    (record["booking_id"],),
                )
                if paid_demo:
                    issue_boarding_passes(conn, record["booking_id"])
                with conn.cursor() as cur:
                    cur.execute("UPDATE booking SET status = 'confirmed' WHERE booking_id = %s", (record["booking_id"],))
                    cur.execute(
                        """
                        UPDATE flight_disruption_passenger
                        SET status = 'rebooked', replacement_ticket_id = %s,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE disruption_passenger_id = %s
                        """,
                        (replacement["ticket_id"], case_id),
                    )
                    cur.execute(
                        """
                        INSERT INTO audit_log(table_name, operation, record_id, details)
                        VALUES ('flight_disruption_passenger', 'UPDATE', %s, %s)
                        """,
                        (str(case_id), f"rebooked booking={record['booking_reference']} to flight={flight_id} seat={seat['seat_number']}"),
                    )
                    cur.execute(
                        """
                        INSERT INTO notification(recipient_user_id, notification_type, disruption_passenger_id)
                        VALUES (%s, 'flight_disruption', %s)
                        """,
                        (user_id, case_id),
                    )
                    cur.execute(
                        """
                        UPDATE flight_disruption
                        SET status = 'resolved', resolved_at = CURRENT_TIMESTAMP
                        WHERE disruption_id = %s
                          AND NOT EXISTS (
                              SELECT 1 FROM flight_disruption_passenger
                              WHERE disruption_id = %s AND status = 'affected'
                          )
                        """,
                        (record["disruption_id"], record["disruption_id"]),
                    )
                result = {
                    "message": "Recovery rebooking completed.",
                    "booking_reference": record["booking_reference"],
                    "flight_number": candidate["flight_number"],
                    "flight_id": flight_id,
                    "seat_number": seat["seat_number"],
                    "fare_class": record["fare_class"],
                    "ticket_id": replacement["ticket_id"],
                }
        except psycopg2.errors.UniqueViolation:
            raise ApiError("That seat was booked by another customer. Please choose another seat.", 409)
        return jsonify(result), 201

    @app.get("/api/admin/disruptions")
    @auth_required(admin=True)
    def admin_disruptions():
        rows = _all(
            """
            SELECT d.disruption_id, d.disruption_type, d.status, d.message,
                   d.estimated_delay_minutes, d.created_at, d.resolved_at,
                   f.flight_id, f.flight_number, f.departure_airport, f.arrival_airport,
                   COUNT(dp.disruption_passenger_id) AS affected_passengers,
                   COUNT(dp.disruption_passenger_id) FILTER (WHERE dp.status = 'rebooked') AS rebooked_passengers,
                   COUNT(dp.disruption_passenger_id) FILTER (WHERE dp.status = 'affected') AS awaiting_action
            FROM flight_disruption d
            JOIN flight f ON f.flight_id = d.flight_id
            LEFT JOIN flight_disruption_passenger dp ON dp.disruption_id = d.disruption_id
            GROUP BY d.disruption_id, f.flight_id
            ORDER BY d.created_at DESC
            LIMIT 100
            """
        )
        return jsonify({"disruptions": rows})

    @app.get("/api/admin/disruptions/<int:disruption_id>")
    @auth_required(admin=True)
    def admin_disruption_detail(disruption_id):
        incident = _one(
            """
            SELECT d.*, f.flight_number, f.departure_airport, f.arrival_airport
            FROM flight_disruption d JOIN flight f ON f.flight_id = d.flight_id
            WHERE d.disruption_id = %s
            """,
            (disruption_id,),
        )
        if not incident:
            raise ApiError("Disruption not found.", 404)
        passengers = _all(
            """
            SELECT dp.disruption_passenger_id, dp.status, dp.booking_id,
                   b.booking_reference, p.first_name, p.last_name, p.email,
                   dp.replacement_ticket_id
            FROM flight_disruption_passenger dp
            JOIN booking b ON b.booking_id = dp.booking_id
            JOIN passenger p ON p.passenger_id = dp.passenger_id
            WHERE dp.disruption_id = %s
            ORDER BY dp.disruption_passenger_id
            """,
            (disruption_id,),
        )
        return jsonify({"disruption": incident, "passengers": passengers})
