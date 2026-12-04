BEGIN;
CREATE TABLE IF NOT EXISTS visa_verification (
 visa_verification_id BIGSERIAL PRIMARY KEY,
 booking_id BIGINT NOT NULL UNIQUE REFERENCES booking(booking_id) ON DELETE CASCADE,
 ticket_id BIGINT NOT NULL UNIQUE REFERENCES ticket(ticket_id) ON DELETE CASCADE,
 status VARCHAR(24) NOT NULL CHECK (status IN ('valid','exempt','expired','not_yet_valid','destination_mismatch','review_required','manual_approved','manual_rejected')),
 visa_valid_from DATE, visa_valid_until DATE,
 target_country VARCHAR(80) NOT NULL, detected_country VARCHAR(80),
 notes VARCHAR(500) NOT NULL DEFAULT '',
 checked_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_visa_verification_status ON visa_verification(status, checked_at DESC);
CREATE TABLE IF NOT EXISTS electronic_boarding_pass (
 boarding_pass_id BIGSERIAL PRIMARY KEY,
 ticket_id BIGINT NOT NULL UNIQUE REFERENCES ticket(ticket_id) ON DELETE CASCADE,
 booking_id BIGINT NOT NULL REFERENCES booking(booking_id) ON DELETE CASCADE,
 issued_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 status VARCHAR(12) NOT NULL DEFAULT 'active' CHECK (status IN ('active','revoked'))
);
CREATE INDEX IF NOT EXISTS idx_boarding_pass_booking ON electronic_boarding_pass(booking_id,status);
COMMIT;
