-- Airline Reservation API - PostgreSQL schema
-- Run once against a NEW, empty project database. See README.md before resetting data.
BEGIN;

CREATE TABLE app_user (
    user_id          BIGSERIAL PRIMARY KEY,
    username         VARCHAR(32) NOT NULL,
    email            VARCHAR(254) NOT NULL,
    password_hash    TEXT NOT NULL,
    email_verified   BOOLEAN NOT NULL DEFAULT FALSE,
    role             VARCHAR(12) NOT NULL DEFAULT 'customer'
                     CHECK (role IN ('customer', 'admin')),
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX uq_app_user_username_lower ON app_user (LOWER(username));
CREATE UNIQUE INDEX uq_app_user_email_lower ON app_user (LOWER(email));

CREATE TABLE email_verification (
    verification_id  BIGSERIAL PRIMARY KEY,
    user_id          BIGINT NOT NULL REFERENCES app_user(user_id) ON DELETE CASCADE,
    purpose          VARCHAR(24) NOT NULL CHECK (purpose IN ('email_verification')),
    code_hash        CHAR(64) NOT NULL,
    attempts_left    SMALLINT NOT NULL DEFAULT 5 CHECK (attempts_left >= 0),
    expires_at       TIMESTAMPTZ NOT NULL,
    consumed_at      TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_email_verification_user ON email_verification(user_id, created_at DESC);

CREATE TABLE password_reset_token (
    reset_id         BIGSERIAL PRIMARY KEY,
    user_id          BIGINT NOT NULL REFERENCES app_user(user_id) ON DELETE CASCADE,
    token_hash       CHAR(64) NOT NULL UNIQUE,
    expires_at       TIMESTAMPTZ NOT NULL,
    consumed_at      TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_password_reset_user ON password_reset_token(user_id, created_at DESC);

-- Opaque random tokens are stored only as SHA-256 hashes. No JWT is used.
CREATE TABLE api_token (
    token_hash       CHAR(64) PRIMARY KEY,
    family_id        UUID NOT NULL,
    user_id          BIGINT NOT NULL REFERENCES app_user(user_id) ON DELETE CASCADE,
    token_type       VARCHAR(8) NOT NULL CHECK (token_type IN ('access', 'refresh')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at       TIMESTAMPTZ NOT NULL,
    revoked_at       TIMESTAMPTZ,
    replaced_by_hash CHAR(64)
);
CREATE INDEX idx_api_token_user ON api_token(user_id, expires_at);
CREATE INDEX idx_api_token_family ON api_token(family_id);

CREATE TABLE airport (
    airport_code CHAR(3) PRIMARY KEY CHECK (airport_code ~ '^[A-Z]{3}$'),
    name         VARCHAR(100) NOT NULL,
    city         VARCHAR(60) NOT NULL,
    country      VARCHAR(60) NOT NULL,
    timezone     VARCHAR(64) NOT NULL
);

CREATE TABLE aircraft_model (
    model_id       BIGSERIAL PRIMARY KEY,
    model_name     VARCHAR(60) NOT NULL UNIQUE,
    manufacturer   VARCHAR(60) NOT NULL,
    seat_capacity  INTEGER NOT NULL CHECK (seat_capacity > 0),
    business_seats INTEGER NOT NULL DEFAULT 0 CHECK (business_seats >= 0),
    first_seats    INTEGER NOT NULL DEFAULT 0 CHECK (first_seats >= 0),
    CHECK (business_seats + first_seats <= seat_capacity)
);

CREATE TABLE airplane (
    airplane_id     BIGSERIAL PRIMARY KEY,
    model_id        BIGINT NOT NULL REFERENCES aircraft_model(model_id),
    registration_no VARCHAR(15) NOT NULL UNIQUE,
    manufacture_year INTEGER CHECK (manufacture_year BETWEEN 1950 AND 2100),
    status          VARCHAR(15) NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'maintenance', 'retired'))
);

CREATE TABLE flight (
    flight_id           BIGSERIAL PRIMARY KEY,
    flight_number       VARCHAR(10) NOT NULL,
    airplane_id         BIGINT NOT NULL REFERENCES airplane(airplane_id),
    departure_airport   CHAR(3) NOT NULL REFERENCES airport(airport_code),
    arrival_airport     CHAR(3) NOT NULL REFERENCES airport(airport_code),
    scheduled_departure TIMESTAMPTZ NOT NULL,
    scheduled_arrival   TIMESTAMPTZ NOT NULL,
    base_price          NUMERIC(10,2) NOT NULL CHECK (base_price > 0),
    status              VARCHAR(12) NOT NULL DEFAULT 'scheduled'
                        CHECK (status IN ('scheduled', 'boarding', 'departed', 'delayed', 'cancelled', 'completed')),
    CHECK (departure_airport <> arrival_airport),
    CHECK (scheduled_arrival > scheduled_departure),
    UNIQUE (flight_number, scheduled_departure)
);
CREATE INDEX idx_flight_route ON flight(departure_airport, arrival_airport, scheduled_departure);
CREATE INDEX idx_flight_departure ON flight(scheduled_departure);

CREATE TABLE seat (
    seat_id     BIGSERIAL PRIMARY KEY,
    airplane_id BIGINT NOT NULL REFERENCES airplane(airplane_id),
    seat_number VARCHAR(5) NOT NULL,
    seat_class  VARCHAR(10) NOT NULL CHECK (seat_class IN ('economy', 'business', 'first')),
    UNIQUE (airplane_id, seat_number)
);
CREATE INDEX idx_seat_airplane ON seat(airplane_id);

-- A passenger is a traveler profile owned by an account. An account may own
-- several traveler profiles (e.g. family members).
CREATE TABLE passenger (
    passenger_id  BIGSERIAL PRIMARY KEY,
    owner_user_id BIGINT NOT NULL REFERENCES app_user(user_id) ON DELETE RESTRICT,
    first_name    VARCHAR(50) NOT NULL,
    last_name     VARCHAR(50) NOT NULL,
    email         VARCHAR(254),
    phone         VARCHAR(25),
    passport_no   VARCHAR(32) NOT NULL UNIQUE,
    date_of_birth DATE NOT NULL CHECK (date_of_birth >= DATE '1900-01-01'),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_passenger_owner ON passenger(owner_user_id);

CREATE TABLE booking (
    booking_id         BIGSERIAL PRIMARY KEY,
    booking_reference  VARCHAR(40) NOT NULL UNIQUE,
    created_by_user_id BIGINT NOT NULL REFERENCES app_user(user_id) ON DELETE RESTRICT,
    booking_date       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status             VARCHAR(12) NOT NULL DEFAULT 'confirmed'
                       CHECK (status IN ('confirmed', 'cancelled', 'completed')),
    total_amount       NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (total_amount >= 0)
);
CREATE INDEX idx_booking_owner_date ON booking(created_by_user_id, booking_date DESC);

CREATE TABLE ticket (
    ticket_id    BIGSERIAL PRIMARY KEY,
    booking_id   BIGINT NOT NULL REFERENCES booking(booking_id) ON DELETE RESTRICT,
    flight_id    BIGINT NOT NULL REFERENCES flight(flight_id) ON DELETE RESTRICT,
    passenger_id BIGINT NOT NULL REFERENCES passenger(passenger_id) ON DELETE RESTRICT,
    seat_id      BIGINT NOT NULL REFERENCES seat(seat_id) ON DELETE RESTRICT,
    fare_class   VARCHAR(10) NOT NULL CHECK (fare_class IN ('economy', 'business', 'first')),
    price        NUMERIC(10,2) NOT NULL CHECK (price > 0),
    status       VARCHAR(12) NOT NULL DEFAULT 'booked'
                 CHECK (status IN ('booked', 'checked_in', 'cancelled')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- This database constraint is the final defense against concurrent double booking.
CREATE UNIQUE INDEX uq_active_seat_per_flight
    ON ticket(flight_id, seat_id)
    WHERE status <> 'cancelled';
CREATE INDEX idx_ticket_booking ON ticket(booking_id);
CREATE INDEX idx_ticket_flight ON ticket(flight_id);
CREATE INDEX idx_ticket_passenger ON ticket(passenger_id);

CREATE TABLE payment (
    payment_id      BIGSERIAL PRIMARY KEY,
    booking_id      BIGINT NOT NULL REFERENCES booking(booking_id) ON DELETE RESTRICT,
    amount          NUMERIC(10,2) NOT NULL CHECK (amount > 0),
    payment_method  VARCHAR(20) NOT NULL CHECK (payment_method IN ('demo', 'card', 'cash', 'mobile_wallet', 'bank_transfer')),
    payment_date    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status          VARCHAR(10) NOT NULL DEFAULT 'completed'
                    CHECK (status IN ('pending', 'completed', 'failed', 'refunded')),
    transaction_ref VARCHAR(40) NOT NULL UNIQUE
);
CREATE INDEX idx_payment_booking ON payment(booking_id);

CREATE TABLE baggage (
    baggage_id   BIGSERIAL PRIMARY KEY,
    ticket_id    BIGINT NOT NULL REFERENCES ticket(ticket_id) ON DELETE RESTRICT,
    baggage_type VARCHAR(15) NOT NULL DEFAULT 'checked' CHECK (baggage_type IN ('carry_on', 'checked')),
    weight_kg    NUMERIC(5,2) CHECK (weight_kg > 0),
    fee          NUMERIC(8,2) NOT NULL DEFAULT 0 CHECK (fee >= 0)
);

CREATE TABLE audit_log (
    log_id      BIGSERIAL PRIMARY KEY,
    table_name  VARCHAR(50) NOT NULL,
    operation   VARCHAR(10) NOT NULL,
    record_id   VARCHAR(30) NOT NULL,
    details     TEXT,
    changed_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_audit_changed_at ON audit_log(changed_at DESC);

CREATE OR REPLACE FUNCTION fn_validate_ticket() RETURNS TRIGGER AS $$
DECLARE
    v_airplane_id BIGINT;
    v_flight_status VARCHAR(12);
    v_airplane_status VARCHAR(15);
    v_departure TIMESTAMPTZ;
    v_seat_class VARCHAR(10);
    v_booking_owner BIGINT;
    v_passenger_owner BIGINT;
BEGIN
    SELECT f.airplane_id, f.status, f.scheduled_departure, a.status
      INTO v_airplane_id, v_flight_status, v_departure, v_airplane_status
      FROM flight f JOIN airplane a ON a.airplane_id = f.airplane_id
     WHERE f.flight_id = NEW.flight_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Flight does not exist' USING ERRCODE = '23503';
    END IF;

    SELECT s.seat_class INTO v_seat_class
      FROM seat s
     WHERE s.seat_id = NEW.seat_id AND s.airplane_id = v_airplane_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Seat does not belong to the aircraft assigned to this flight' USING ERRCODE = '23514';
    END IF;
    IF v_seat_class <> NEW.fare_class THEN
        RAISE EXCEPTION 'Ticket fare class must match the seat class' USING ERRCODE = '23514';
    END IF;
    SELECT b.created_by_user_id INTO v_booking_owner
      FROM booking b WHERE b.booking_id = NEW.booking_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Booking does not exist' USING ERRCODE = '23503';
    END IF;
    SELECT p.owner_user_id INTO v_passenger_owner
      FROM passenger p WHERE p.passenger_id = NEW.passenger_id;
    IF NOT FOUND OR v_passenger_owner <> v_booking_owner THEN
        RAISE EXCEPTION 'Passenger profile must belong to the booking owner' USING ERRCODE = '23514';
    END IF;
    IF NEW.status <> 'cancelled'
       AND (v_airplane_status <> 'active'
            OR v_flight_status NOT IN ('scheduled', 'delayed')
            OR v_departure <= clock_timestamp()) THEN
        RAISE EXCEPTION 'This flight or aircraft is not available for booking' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_validate_ticket
    BEFORE INSERT OR UPDATE OF booking_id, flight_id, passenger_id, seat_id, fare_class, status ON ticket
    FOR EACH ROW EXECUTE FUNCTION fn_validate_ticket();

CREATE OR REPLACE FUNCTION fn_update_booking_total() RETURNS TRIGGER AS $$
DECLARE
    v_old_booking_id BIGINT;
    v_new_booking_id BIGINT;
BEGIN
    IF TG_OP <> 'INSERT' THEN v_old_booking_id := OLD.booking_id; END IF;
    IF TG_OP <> 'DELETE' THEN v_new_booking_id := NEW.booking_id; END IF;

    IF v_old_booking_id IS NOT NULL THEN
        UPDATE booking b
           SET total_amount = COALESCE((
               SELECT SUM(t.price) FROM ticket t
                WHERE t.booking_id = v_old_booking_id AND t.status <> 'cancelled'
           ), 0)
         WHERE b.booking_id = v_old_booking_id;
    END IF;
    IF v_new_booking_id IS NOT NULL AND v_new_booking_id IS DISTINCT FROM v_old_booking_id THEN
        UPDATE booking b
           SET total_amount = COALESCE((
               SELECT SUM(t.price) FROM ticket t
                WHERE t.booking_id = v_new_booking_id AND t.status <> 'cancelled'
           ), 0)
         WHERE b.booking_id = v_new_booking_id;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_booking_total
    AFTER INSERT OR UPDATE OF price, status, booking_id OR DELETE ON ticket
    FOR EACH ROW EXECUTE FUNCTION fn_update_booking_total();

CREATE OR REPLACE FUNCTION fn_audit_booking() RETURNS TRIGGER AS $$
DECLARE
    v_id BIGINT;
    v_operation VARCHAR(10);
    v_details TEXT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_id := OLD.booking_id;
        v_operation := TG_OP;
        v_details := format('status=%s total=%s', OLD.status, OLD.total_amount);
    ELSIF TG_OP = 'INSERT' THEN
        v_id := NEW.booking_id;
        v_operation := TG_OP;
        v_details := format('status=%s total=%s', NEW.status, NEW.total_amount);
    ELSE
        v_id := NEW.booking_id;
        v_operation := TG_OP;
        v_details := format('status=%s->%s total=%s->%s', OLD.status, NEW.status, OLD.total_amount, NEW.total_amount);
    END IF;
    INSERT INTO audit_log(table_name, operation, record_id, details)
    VALUES ('booking', v_operation, v_id::TEXT, v_details);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_booking_insert
    AFTER INSERT ON booking FOR EACH ROW EXECUTE FUNCTION fn_audit_booking();
CREATE TRIGGER trg_audit_booking_update
    AFTER UPDATE ON booking FOR EACH ROW
    WHEN (OLD.status IS DISTINCT FROM NEW.status OR OLD.total_amount IS DISTINCT FROM NEW.total_amount)
    EXECUTE FUNCTION fn_audit_booking();
CREATE TRIGGER trg_audit_booking_delete
    AFTER DELETE ON booking FOR EACH ROW EXECUTE FUNCTION fn_audit_booking();

CREATE OR REPLACE VIEW v_flight_occupancy AS
SELECT f.flight_id,
       f.flight_number,
       dep.city || ' (' || f.departure_airport || ')' AS origin,
       arr.city || ' (' || f.arrival_airport || ')' AS destination,
       f.scheduled_departure,
       COUNT(DISTINCT s.seat_id) AS seat_capacity,
       COUNT(DISTINCT t.ticket_id) FILTER (WHERE t.status <> 'cancelled') AS seats_sold,
       GREATEST(
         COUNT(DISTINCT s.seat_id) - COUNT(DISTINCT t.ticket_id) FILTER (WHERE t.status <> 'cancelled'),
         0
       ) AS seats_available,
       COALESCE(ROUND(
         100.0 * COUNT(DISTINCT t.ticket_id) FILTER (WHERE t.status <> 'cancelled')
         / NULLIF(COUNT(DISTINCT s.seat_id), 0), 1
       ), 0) AS occupancy_pct,
       COALESCE(SUM(t.price) FILTER (WHERE t.status <> 'cancelled'), 0) AS revenue
FROM flight f
JOIN airplane a ON a.airplane_id = f.airplane_id
JOIN airport dep ON dep.airport_code = f.departure_airport
JOIN airport arr ON arr.airport_code = f.arrival_airport
LEFT JOIN seat s ON s.airplane_id = a.airplane_id
LEFT JOIN ticket t ON t.flight_id = f.flight_id AND t.seat_id = s.seat_id
GROUP BY f.flight_id, dep.city, arr.city;

CREATE OR REPLACE VIEW v_daily_revenue AS
SELECT (p.payment_date AT TIME ZONE 'UTC')::DATE AS day,
       COUNT(*) AS transactions,
       COALESCE(SUM(p.amount) FILTER (WHERE p.status = 'completed'), 0) AS collected,
       COALESCE(SUM(p.amount) FILTER (WHERE p.status = 'refunded'), 0) AS refunded
FROM payment p
GROUP BY (p.payment_date AT TIME ZONE 'UTC')::DATE;

CREATE OR REPLACE VIEW v_passenger_manifest AS
SELECT f.flight_id, f.flight_number, p.first_name, p.last_name,
       s.seat_number, t.fare_class, t.status, b.booking_reference
FROM ticket t
JOIN flight f ON f.flight_id = t.flight_id
JOIN seat s ON s.seat_id = t.seat_id
JOIN passenger p ON p.passenger_id = t.passenger_id
JOIN booking b ON b.booking_id = t.booking_id;

COMMIT;
