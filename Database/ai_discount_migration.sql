BEGIN;

-- Record flight searches made by authenticated customers.
CREATE TABLE flight_search_events (
    search_event_id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL
        REFERENCES app_user(user_id) ON DELETE CASCADE,
    flight_id BIGINT NOT NULL
        REFERENCES flight(flight_id) ON DELETE RESTRICT,
    searched_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_flight_search_events_user_time
    ON flight_search_events(user_id, searched_at DESC);

CREATE INDEX idx_flight_search_events_user_flight_time
    ON flight_search_events(user_id, flight_id, searched_at DESC);


-- Store offers tied to one customer, flight, and cabin class.
CREATE TABLE ai_discount_offers (
    offer_id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL
        REFERENCES app_user(user_id) ON DELETE CASCADE,
    flight_id BIGINT NOT NULL
        REFERENCES flight(flight_id) ON DELETE RESTRICT,

    seat_class VARCHAR(10) NOT NULL
        CHECK (seat_class IN ('economy', 'business', 'first')),

    discount_percent NUMERIC(5,2) NOT NULL
        CHECK (discount_percent IN (0, 5, 10, 15, 20)),

    original_fare NUMERIC(10,2) NOT NULL
        CHECK (original_fare > 0),

    offered_fare NUMERIC(10,2) NOT NULL
        CHECK (offered_fare > 0 AND offered_fare <= original_fare),

    status VARCHAR(12) NOT NULL DEFAULT 'offered'
        CHECK (status IN ('offered', 'accepted', 'redeemed', 'expired', 'rejected')),

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ NOT NULL,
    accepted_at TIMESTAMPTZ,
    redeemed_at TIMESTAMPTZ,

    booking_id BIGINT UNIQUE
        REFERENCES booking(booking_id) ON DELETE RESTRICT,

    CHECK (expires_at > created_at),

    CHECK (
        (status = 'redeemed' AND booking_id IS NOT NULL AND redeemed_at IS NOT NULL)
        OR
        (status <> 'redeemed' AND booking_id IS NULL AND redeemed_at IS NULL)
    ),

    CHECK (
        (status = 'accepted' AND accepted_at IS NOT NULL)
        OR status <> 'accepted'
        OR accepted_at IS NOT NULL
    )
);

CREATE INDEX idx_ai_discount_offers_user_status
    ON ai_discount_offers(user_id, status, expires_at DESC);

CREATE INDEX idx_ai_discount_offers_flight
    ON ai_discount_offers(flight_id, created_at DESC);

-- The Flask application does not need permission to create tables.
GRANT SELECT, INSERT ON flight_search_events TO airline_app;
GRANT USAGE, SELECT ON SEQUENCE flight_search_events_search_event_id_seq
    TO airline_app;

GRANT SELECT, INSERT, UPDATE ON ai_discount_offers TO airline_app;

COMMIT;
