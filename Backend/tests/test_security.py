from airline_api.security import (
    csrf_value,
    hash_password,
    new_token,
    otp_digest,
    token_digest,
    valid_csrf_value,
    verify_password,
)
from flask import Flask


def test_password_is_argon_hash_and_verifies():
    plain = "a-long-test-password-123!"
    stored = hash_password(plain)
    assert stored != plain
    assert stored.startswith("$argon2id$")
    assert verify_password(stored, plain)
    assert not verify_password(stored, "wrong-password")


def test_opaque_tokens_are_random_and_only_digest_is_stored():
    first = new_token()
    second = new_token()
    assert first != second
    assert len(first) >= 40
    assert token_digest(first) != first
    assert len(token_digest(first)) == 64


def test_verification_code_hash_is_bound_to_account_and_purpose():
    app = Flask(__name__)
    app.config["OTP_PEPPER"] = "p" * 48
    with app.app_context():
        original = otp_digest(12, "email_verification", "123456")
        assert original != otp_digest(13, "email_verification", "123456")
        assert original != otp_digest(12, "password_reset", "123456")
        assert original == otp_digest(12, "email_verification", "123456")


def test_csrf_cookie_value_is_signed_and_tamper_evident():
    app = Flask(__name__)
    app.config["APP_SECRET_KEY"] = "s" * 48
    with app.app_context():
        value = csrf_value()
        assert valid_csrf_value(value)
        nonce, signature = value.rsplit(".", 1)
        assert not valid_csrf_value(
            nonce + "." + signature[:-1] + ("0" if signature[-1] != "0" else "1")
        )
