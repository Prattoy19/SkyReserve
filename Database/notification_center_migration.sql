BEGIN;

-- Allow notifications for newly created customer support requests.
ALTER TABLE notification
    DROP CONSTRAINT chk_notification_message_type;

ALTER TABLE notification
    DROP CONSTRAINT notification_notification_type_check;

ALTER TABLE notification
    ADD CONSTRAINT notification_notification_type_check
    CHECK (
        notification_type IN (
            'support_request',
            'support_reply',
            'admin_message'
        )
    );

ALTER TABLE notification
    ADD CONSTRAINT chk_notification_message_type
    CHECK (
        (
            notification_type IN ('support_request', 'support_reply')
            AND support_message_id IS NOT NULL
            AND admin_message_id IS NULL
        )
        OR
        (
            notification_type = 'admin_message'
            AND admin_message_id IS NOT NULL
            AND support_message_id IS NULL
        )
    );

CREATE INDEX IF NOT EXISTS idx_notification_support_message
    ON notification(support_message_id);

COMMIT;
