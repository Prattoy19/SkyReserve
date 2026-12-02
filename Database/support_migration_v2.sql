BEGIN;

-- 1. Composite unique indexes for customer ownership
CREATE UNIQUE INDEX uq_booking_id_owner
    ON booking(booking_id, created_by_user_id);

CREATE UNIQUE INDEX uq_passenger_id_owner
    ON passenger(passenger_id, owner_user_id);


-- 2. Customer support requests
CREATE TABLE support_request (
    support_request_id BIGSERIAL PRIMARY KEY,
    customer_user_id BIGINT NOT NULL
        REFERENCES app_user(user_id) ON DELETE RESTRICT,
    assigned_admin_id BIGINT
        REFERENCES app_user(user_id) ON DELETE RESTRICT,
    booking_id BIGINT,
    passenger_id BIGINT,
    category VARCHAR(20) NOT NULL
        CHECK (category IN (
            'booking', 'payment', 'flight',
            'passenger', 'account', 'other'
        )),
    subject VARCHAR(150) NOT NULL
        CHECK (BTRIM(subject) <> ''),
    description TEXT NOT NULL
        CHECK (BTRIM(description) <> ''),
    status VARCHAR(20) NOT NULL DEFAULT 'open'
        CHECK (status IN (
            'open', 'in_progress', 'resolved', 'closed'
        )),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_support_request_booking_owner
        FOREIGN KEY (booking_id, customer_user_id)
        REFERENCES booking(booking_id, created_by_user_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_support_request_passenger_owner
        FOREIGN KEY (passenger_id, customer_user_id)
        REFERENCES passenger(passenger_id, owner_user_id)
        ON DELETE RESTRICT
);

CREATE INDEX idx_support_request_customer
    ON support_request(customer_user_id, created_at DESC);

CREATE INDEX idx_support_request_status
    ON support_request(status, created_at DESC);

CREATE INDEX idx_support_request_admin
    ON support_request(assigned_admin_id, status);


-- 3. Messages belonging to customer support requests
CREATE TABLE support_message (
    support_message_id BIGSERIAL PRIMARY KEY,
    support_request_id BIGINT NOT NULL
        REFERENCES support_request(support_request_id) ON DELETE RESTRICT,
    sender_user_id BIGINT NOT NULL
        REFERENCES app_user(user_id) ON DELETE RESTRICT,
    sender_role VARCHAR(12) NOT NULL
        CHECK (sender_role IN ('customer', 'admin')),
    message TEXT NOT NULL
        CHECK (BTRIM(message) <> ''),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_support_message_request
    ON support_message(support_request_id, created_at);

CREATE INDEX idx_support_message_sender
    ON support_message(sender_user_id, created_at DESC);


-- 4. Private administrator conversations
CREATE TABLE admin_conversation (
    admin_conversation_id BIGSERIAL PRIMARY KEY,
    conversation_type VARCHAR(12) NOT NULL
        CHECK (conversation_type IN ('one_to_one', 'group')),
    title VARCHAR(120),
    created_by_admin_id BIGINT NOT NULL
        REFERENCES app_user(user_id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_admin_conversation_updated
    ON admin_conversation(updated_at DESC);


-- 5. Administrator conversation membership
CREATE TABLE admin_conversation_member (
    admin_conversation_id BIGINT NOT NULL
        REFERENCES admin_conversation(admin_conversation_id)
        ON DELETE RESTRICT,
    admin_user_id BIGINT NOT NULL
        REFERENCES app_user(user_id) ON DELETE RESTRICT,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_read_at TIMESTAMPTZ,
    PRIMARY KEY (admin_conversation_id, admin_user_id)
);

CREATE INDEX idx_admin_conversation_member_user
    ON admin_conversation_member(admin_user_id, admin_conversation_id);


-- 6. Administrator-to-administrator messages
CREATE TABLE admin_message (
    admin_message_id BIGSERIAL PRIMARY KEY,
    admin_conversation_id BIGINT NOT NULL,
    sender_admin_id BIGINT NOT NULL,
    message TEXT NOT NULL
        CHECK (BTRIM(message) <> ''),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_admin_message_sender_membership
        FOREIGN KEY (admin_conversation_id, sender_admin_id)
        REFERENCES admin_conversation_member(
            admin_conversation_id, admin_user_id
        )
        ON DELETE RESTRICT
);

CREATE INDEX idx_admin_message_conversation
    ON admin_message(admin_conversation_id, created_at DESC);

CREATE INDEX idx_admin_message_sender
    ON admin_message(sender_admin_id, created_at DESC);


-- 7. Notifications for support and administrator messages
CREATE TABLE notification (
    notification_id BIGSERIAL PRIMARY KEY,
    recipient_user_id BIGINT NOT NULL
        REFERENCES app_user(user_id) ON DELETE RESTRICT,
    notification_type VARCHAR(20) NOT NULL
        CHECK (notification_type IN ('support_reply', 'admin_message')),
    support_message_id BIGINT
        REFERENCES support_message(support_message_id) ON DELETE RESTRICT,
    admin_message_id BIGINT
        REFERENCES admin_message(admin_message_id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at TIMESTAMPTZ,

    CONSTRAINT chk_notification_message_type
        CHECK (
            (notification_type = 'support_reply'
                AND support_message_id IS NOT NULL
                AND admin_message_id IS NULL)
            OR
            (notification_type = 'admin_message'
                AND admin_message_id IS NOT NULL
                AND support_message_id IS NULL)
        )
);

CREATE INDEX idx_notification_recipient_unread
    ON notification(recipient_user_id, created_at DESC)
    WHERE read_at IS NULL;


-- 8. Minimum application permissions
GRANT SELECT, INSERT, UPDATE, DELETE ON support_request TO airline_app;
GRANT SELECT, INSERT, DELETE ON support_message TO airline_app;
GRANT SELECT, INSERT, UPDATE ON admin_conversation TO airline_app;
GRANT SELECT, INSERT, UPDATE ON admin_conversation_member TO airline_app;
GRANT SELECT, INSERT ON admin_message TO airline_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON notification TO airline_app;

GRANT USAGE, SELECT ON SEQUENCE
    support_request_support_request_id_seq,
    support_message_support_message_id_seq,
    admin_conversation_admin_conversation_id_seq,
    admin_message_admin_message_id_seq,
    notification_notification_id_seq
TO airline_app;

COMMIT;
