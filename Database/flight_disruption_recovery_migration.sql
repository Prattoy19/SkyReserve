BEGIN;

CREATE TABLE IF NOT EXISTS flight_disruption (
    disruption_id BIGSERIAL PRIMARY KEY,
    flight_id BIGINT NOT NULL REFERENCES flight(flight_id) ON DELETE RESTRICT,
    disruption_type VARCHAR(12) NOT NULL
        CHECK (disruption_type IN ('delay', 'cancelled')),
    previous_status VARCHAR(12) NOT NULL,
    current_status VARCHAR(12) NOT NULL,
    estimated_delay_minutes INTEGER
        CHECK (estimated_delay_minutes BETWEEN 1 AND 1440),
    message VARCHAR(500) NOT NULL,
    status VARCHAR(12) NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'resolved')),
    created_by_user_id BIGINT NOT NULL REFERENCES app_user(user_id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMPTZ,
    CHECK (
        (disruption_type = 'delay' AND estimated_delay_minutes IS NOT NULL)
        OR
        (disruption_type = 'cancelled' AND estimated_delay_minutes IS NULL)
    )
);
CREATE INDEX IF NOT EXISTS idx_flight_disruption_flight
    ON flight_disruption(flight_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_flight_disruption_open
    ON flight_disruption(status, created_at DESC);

CREATE TABLE IF NOT EXISTS flight_disruption_passenger (
    disruption_passenger_id BIGSERIAL PRIMARY KEY,
    disruption_id BIGINT NOT NULL
        REFERENCES flight_disruption(disruption_id) ON DELETE RESTRICT,
    ticket_id BIGINT NOT NULL REFERENCES ticket(ticket_id) ON DELETE RESTRICT,
    booking_id BIGINT NOT NULL REFERENCES booking(booking_id) ON DELETE RESTRICT,
    passenger_id BIGINT NOT NULL REFERENCES passenger(passenger_id) ON DELETE RESTRICT,
    recipient_user_id BIGINT NOT NULL REFERENCES app_user(user_id) ON DELETE RESTRICT,
    status VARCHAR(12) NOT NULL DEFAULT 'affected'
        CHECK (status IN ('affected', 'rebooked', 'resolved', 'superseded', 'declined')),
    replacement_ticket_id BIGINT REFERENCES ticket(ticket_id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (disruption_id, ticket_id),
    CHECK (
        (status = 'rebooked' AND replacement_ticket_id IS NOT NULL)
        OR
        (status <> 'rebooked' AND replacement_ticket_id IS NULL)
    )
);
CREATE INDEX IF NOT EXISTS idx_disruption_passenger_user
    ON flight_disruption_passenger(recipient_user_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_disruption_passenger_disruption
    ON flight_disruption_passenger(disruption_id, status);

ALTER TABLE notification
    ADD COLUMN IF NOT EXISTS disruption_passenger_id BIGINT
        REFERENCES flight_disruption_passenger(disruption_passenger_id) ON DELETE RESTRICT;

ALTER TABLE notification
    DROP CONSTRAINT IF EXISTS notification_notification_type_check;
ALTER TABLE notification
    ADD CONSTRAINT notification_notification_type_check
    CHECK (
        notification_type IN (
            'support_request', 'customer_reply', 'support_reply',
            'admin_message', 'flight_disruption'
        )
    );

ALTER TABLE notification
    DROP CONSTRAINT IF EXISTS chk_notification_message_type;
ALTER TABLE notification
    ADD CONSTRAINT chk_notification_message_type
    CHECK (
        (
            notification_type IN ('support_request', 'customer_reply', 'support_reply')
            AND support_message_id IS NOT NULL
            AND admin_message_id IS NULL
            AND disruption_passenger_id IS NULL
        )
        OR
        (
            notification_type = 'admin_message'
            AND admin_message_id IS NOT NULL
            AND support_message_id IS NULL
            AND disruption_passenger_id IS NULL
        )
        OR
        (
            notification_type = 'flight_disruption'
            AND support_message_id IS NULL
            AND admin_message_id IS NULL
            AND disruption_passenger_id IS NOT NULL
        )
    );

CREATE INDEX IF NOT EXISTS idx_notification_disruption
    ON notification(disruption_passenger_id);

GRANT SELECT, INSERT, UPDATE ON flight_disruption TO airline_app;
GRANT SELECT, INSERT, UPDATE ON flight_disruption_passenger TO airline_app;
GRANT SELECT, INSERT, UPDATE ON notification TO airline_app;
GRANT USAGE, SELECT ON SEQUENCE
    flight_disruption_disruption_id_seq,
    flight_disruption_passenger_disruption_passenger_id_seq
TO airline_app;

COMMIT;
