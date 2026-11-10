import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from flask import current_app

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return bool(_password_hasher.verify(stored_hash, password))
    except (VerifyMismatchError, InvalidHashError, VerificationError, TypeError):
        return False


def new_token() -> str:
    # 32 random bytes (256 bits); this is an opaque bearer token, not a JWT.
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def otp_digest(user_id: int, purpose: str, code: str) -> str:
    message = f"{user_id}:{purpose}:{code}".encode()
    return hmac.new(
        current_app.config["OTP_PEPPER"].encode("utf-8"), message, hashlib.sha256
    ).hexdigest()


def new_email_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def new_reset_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_value() -> str:
    nonce = secrets.token_urlsafe(32)
    signature = hmac.new(
        current_app.config["APP_SECRET_KEY"].encode("utf-8"),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{nonce}.{signature}"


def valid_csrf_value(value: str) -> bool:
    try:
        nonce, signature = value.rsplit(".", 1)
    except (AttributeError, ValueError):
        return False
    expected = hmac.new(
        current_app.config["APP_SECRET_KEY"].encode("utf-8"),
        nonce.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(signature, expected)


def create_token_pair(cur, user_id: int, family_id=None):
    from flask import current_app

    family_id = str(family_id or uuid.uuid4())
    access_token = new_token()
    refresh_token = new_token()
    now = datetime.now(timezone.utc)
    access_expiry = now + timedelta(minutes=current_app.config["ACCESS_TOKEN_MINUTES"])
    refresh_expiry = now + timedelta(days=current_app.config["REFRESH_TOKEN_DAYS"])
    cur.execute(
        """
        INSERT INTO api_token(token_hash, family_id, user_id, token_type, expires_at)
        VALUES (%s, %s, %s, 'access', %s), (%s, %s, %s, 'refresh', %s)
        """,
        (
            token_digest(access_token),
            family_id,
            user_id,
            access_expiry,
            token_digest(refresh_token),
            family_id,
            user_id,
            refresh_expiry,
        ),
    )
    return access_token, refresh_token, str(family_id), access_expiry
