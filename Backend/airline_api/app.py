import hmac
import logging
import math
import re
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import wraps

import psycopg2
from flask import Flask, g, jsonify, make_response, request
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from psycopg2.extras import RealDictCursor
from werkzeug.exceptions import HTTPException

from . import db
from .config import Config
from .discount_service import recommend_discount
from .mailer import send_email
from .security import (
    create_token_pair,
    csrf_value,
    hash_password,
    new_email_code,
    new_reset_token,
    otp_digest,
    token_digest,
    valid_csrf_value,
    verify_password,
)


class ApiError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class APIJSONProvider(DefaultJSONProvider):
    def default(self, value):
        if isinstance(value, Decimal):
            return format(value, "f")
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        return super().default(value)


def _json_object():
    if not request.is_json:
        raise ApiError(
            "Send a JSON request body with Content-Type: application/json.", 415
        )
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object.", 400)
    return data


def _required_text(data, key, *, min_length=1, max_length=255):
    value = data.get(key)
    if not isinstance(value, str):
        raise ApiError(f"'{key}' must be a string.", 400)
    value = value.strip()
    if not min_length <= len(value) <= max_length:
        raise ApiError(
            f"'{key}' must be between {min_length} and {max_length} characters.", 400
        )
    return value


def _positive_int(data, key):
    value = data.get(key)
    if isinstance(value, bool):
        raise ApiError(f"'{key}' must be a positive integer.", 400)
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
        parsed = int(value.strip())
    else:
        raise ApiError(f"'{key}' must be a positive integer.", 400)
    if parsed <= 0:
        raise ApiError(f"'{key}' must be a positive integer.", 400)
    return parsed


def _validate_password(password):
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        raise ApiError("Password must be between 12 and 128 characters.", 400)


def _clear_auth_cookies(response, secure, samesite):
    response.delete_cookie(
        "airline_refresh",
        path="/api/auth",
        secure=secure,
        httponly=True,
        samesite=samesite,
    )
    response.delete_cookie(
        "airline_csrf", path="/", secure=secure, httponly=False, samesite=samesite
    )
    return response


def _set_auth_cookies(response, refresh_token, app):
    secure = app.config["COOKIE_SECURE"]
    samesite = app.config["REFRESH_COOKIE_SAMESITE"]
    refresh_max_age = app.config["REFRESH_TOKEN_DAYS"] * 24 * 60 * 60
    response.set_cookie(
        "airline_refresh",
        refresh_token,
        max_age=refresh_max_age,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path="/api/auth",
    )
    response.set_cookie(
        "airline_csrf",
        csrf_value(),
        max_age=refresh_max_age,
        httponly=False,
        secure=secure,
        samesite=samesite,
        path="/",
    )
    return response


def create_app(test_config=None):
    app = Flask(__name__)
    app.json_provider_class = APIJSONProvider
    app.json = app.json_provider_class(app)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    if not app.config.get("DATABASE_URL"):
        raise RuntimeError(
            "DATABASE_URL is required. Copy .env.example to .env and configure it."
        )
    if len(app.config.get("APP_SECRET_KEY", "")) < 32:
        raise RuntimeError(
            "Set APP_SECRET_KEY to a random secret of at least 32 characters."
        )
    if len(app.config.get("OTP_PEPPER", "")) < 32:
        raise RuntimeError(
            "Set OTP_PEPPER to a separate random secret of at least 32 characters."
        )
    if app.config["APP_SECRET_KEY"] == app.config["OTP_PEPPER"]:
        raise RuntimeError("APP_SECRET_KEY and OTP_PEPPER must be different secrets.")
    if app.config["REFRESH_COOKIE_SAMESITE"] not in {"Strict", "Lax", "None"}:
        raise RuntimeError("REFRESH_COOKIE_SAMESITE must be Strict, Lax, or None.")
    if (
        app.config["REFRESH_COOKIE_SAMESITE"] == "None"
        and not app.config["COOKIE_SECURE"]
    ):
        raise RuntimeError("SameSite=None requires COOKIE_SECURE=true and HTTPS.")
    if (
        app.config["DB_POOL_MIN"] < 1
        or app.config["DB_POOL_MAX"] < app.config["DB_POOL_MIN"]
    ):
        raise RuntimeError(
            "DB_POOL_MAX must be at least DB_POOL_MIN, and DB_POOL_MIN must be positive."
        )
    if "*" in app.config["CORS_ORIGINS"]:
        raise RuntimeError(
            "CORS_ORIGINS must list trusted origins; wildcard CORS is not allowed."
        )
    if app.config["APP_ENV"] == "production":
        if not app.config["COOKIE_SECURE"]:
            raise RuntimeError(
                "COOKIE_SECURE=true is required in production (serve the site over HTTPS)."
            )
        if app.config["MAIL_MODE"] != "smtp":
            raise RuntimeError("MAIL_MODE=smtp is required in production.")
        if not app.config["SMTP_HOST"] or not app.config["SMTP_STARTTLS"]:
            raise RuntimeError("Production SMTP must be configured with STARTTLS.")
        if app.config["RATELIMIT_STORAGE_URI"].startswith("memory://"):
            raise RuntimeError(
                "Configure Redis or another shared rate-limit store in production."
            )

    logging.basicConfig(level=logging.INFO)
    db.init_app(app)
    CORS(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=True,
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
        methods=["GET", "POST", "PATCH", "OPTIONS"],
    )
    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=["300 per hour"],
        storage_uri=app.config["RATELIMIT_STORAGE_URI"],
    )
    limiter.init_app(app)
    dummy_password_hash = hash_password(secrets.token_urlsafe(32))

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(error):
        return jsonify({"error": error.message}), error.status_code

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        return jsonify({"error": error.description}), error.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        app.logger.exception("Unhandled API error")
        return jsonify({"error": "Internal server error."}), 500


    def authenticated_user_from_header(header, *, optional=False):
        """Validate an access token, optionally allowing guest requests."""
        if not header:
            if optional:
                return None
            raise ApiError("Authentication required.", 401)

        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token or not token.strip():
            raise ApiError("Authentication required.", 401)

        digest = token_digest(token.strip())

        with db.get_db() as conn:
            user = db.fetch_one(
                conn,
                """
                SELECT u.user_id, u.username, u.email, u.role, u.is_active,
                       t.family_id, t.token_hash
                FROM api_token t
                JOIN app_user u ON u.user_id = t.user_id
                WHERE t.token_hash = %s AND t.token_type = 'access'
                  AND t.revoked_at IS NULL
                  AND t.expires_at > CURRENT_TIMESTAMP
                """,
                (digest,),
            )

        if not user or not user["is_active"]:
            raise ApiError("Invalid or expired access token.", 401)

        return user

    def auth_required(*, admin=False):
        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                user = authenticated_user_from_header(
                    request.headers.get("Authorization", "")
                )

                if admin and user["role"] != "admin":
                    raise ApiError("Administrator access required.", 403)

                g.current_user = user
                g.auth_family_id = str(user["family_id"])
                g.access_token_hash = user["token_hash"]
                return view(*args, **kwargs)

            return wrapped

        return decorator

    def parse_aware_datetime(value, field_name):
        if not isinstance(value, str) or not value.strip():
            raise ApiError(
                f"'{field_name}' must be an ISO-8601 timestamp with a timezone.", 400
            )
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            raise ApiError(
                f"'{field_name}' must be an ISO-8601 timestamp with a timezone.", 400
            )
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ApiError(
                f"'{field_name}' must include a timezone offset, such as Z or -04:00.",
                400,
            )
        return parsed.astimezone(timezone.utc)

    def require_csrf_for_refresh():
        cookie_value = request.cookies.get("airline_csrf", "")
        header_value = request.headers.get("X-CSRF-Token", "")
        if not cookie_value or not header_value:
            raise ApiError("CSRF token required for refresh.", 403)
        if not hmac.compare_digest(cookie_value, header_value) or not valid_csrf_value(
            cookie_value
        ):
            raise ApiError("Invalid CSRF token.", 403)

    def issue_verification(user_id, email, conn):
        code = new_email_code()
        digest = otp_digest(user_id, "email_verification", code)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE email_verification SET consumed_at = CURRENT_TIMESTAMP "
                "WHERE user_id = %s AND consumed_at IS NULL",
                (user_id,),
            )
            cur.execute(
                """
                INSERT INTO email_verification(user_id, purpose, code_hash, expires_at)
                VALUES (%s, 'email_verification', %s, %s)
                """,
                (user_id, digest, expires_at),
            )
        return code

    @app.get("/api/health")
    def health():
        with db.get_db() as conn:
            db.fetch_one(conn, "SELECT 1 AS ok")
        return jsonify({"status": "ok", "database": "connected"})

    # ---------------- Authentication and account security ----------------

    @app.post("/api/auth/register")
    @limiter.limit("5 per minute")
    def register():
        data = _json_object()
        username = _required_text(data, "username", min_length=3, max_length=32)
        email = _required_text(data, "email", min_length=5, max_length=254).lower()
        password = data.get("password")
        _validate_password(password)
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
            raise ApiError(
                "Username may contain letters, numbers, dot, underscore, and hyphen.",
                400,
            )
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ApiError("Enter a valid email address.", 400)

        code = None
        try:
            with db.get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO app_user(username, email, password_hash)
                        VALUES (%s, %s, %s)
                        RETURNING user_id
                        """,
                        (username, email, hash_password(password)),
                    )
                    user_id = cur.fetchone()[0]
                code = issue_verification(user_id, email, conn)
        except psycopg2.errors.UniqueViolation:
            raise ApiError("That username or email is already registered.", 409)

        try:
            send_email(
                email,
                "Verify your airline account",
                f"Your verification code is {code}. It expires in 10 minutes.",
            )
        except Exception:
            app.logger.exception("Could not send verification email")
            raise ApiError(
                "Account created, but email delivery failed. Request a new verification code.",
                503,
            )
        return jsonify(
            {"message": "Account created. Verify your email before logging in."}
        ), 201

    @app.post("/api/auth/resend-verification")
    @limiter.limit("3 per 10 minutes")
    def resend_verification():
        data = _json_object()
        email = _required_text(data, "email", min_length=5, max_length=254).lower()
        code = None
        user_id = None
        with db.get_db() as conn:
            user = db.fetch_one(
                conn,
                "SELECT user_id, email, email_verified FROM app_user WHERE LOWER(email) = %s",
                (email,),
            )
            if user and not user["email_verified"]:
                user_id = user["user_id"]
                code = issue_verification(user_id, user["email"], conn)
        if code and user_id:
            try:
                send_email(
                    email,
                    "Verify your airline account",
                    f"Your verification code is {code}. It expires in 10 minutes.",
                )
            except Exception:
                app.logger.exception("Could not send verification email")
        # Same response whether the account exists or not.
        return jsonify(
            {"message": "If verification is needed, a new code has been sent."}
        ), 202

    @app.post("/api/auth/verify-email")
    @limiter.limit("10 per minute")
    def verify_email():
        data = _json_object()
        email = _required_text(data, "email", min_length=5, max_length=254).lower()
        code = _required_text(data, "code", min_length=6, max_length=6)
        if not code.isdigit():
            raise ApiError("Invalid or expired verification code.", 400)
        verified = False
        with db.get_db() as conn:
            user = db.fetch_one(
                conn, "SELECT user_id FROM app_user WHERE LOWER(email) = %s", (email,)
            )
            if user:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(
                        """
                        SELECT verification_id, code_hash, attempts_left, expires_at
                        FROM email_verification
                        WHERE user_id = %s AND purpose = 'email_verification'
                          AND consumed_at IS NULL
                        ORDER BY created_at DESC
                        LIMIT 1
                        FOR UPDATE
                        """,
                        (user["user_id"],),
                    )
                    record = cur.fetchone()
                    if (
                        record
                        and record["attempts_left"] > 0
                        and record["expires_at"] > datetime.now(timezone.utc)
                    ):
                        expected = otp_digest(
                            user["user_id"], "email_verification", code
                        )
                        if hmac.compare_digest(record["code_hash"].strip(), expected):
                            cur.execute(
                                "UPDATE email_verification SET consumed_at = CURRENT_TIMESTAMP WHERE verification_id = %s",
                                (record["verification_id"],),
                            )
                            cur.execute(
                                "UPDATE app_user SET email_verified = TRUE, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s",
                                (user["user_id"],),
                            )
                            verified = True
                        else:
                            cur.execute(
                                "UPDATE email_verification SET attempts_left = attempts_left - 1 WHERE verification_id = %s",
                                (record["verification_id"],),
                            )
        if not verified:
            raise ApiError("Invalid or expired verification code.", 400)
        return jsonify({"message": "Email verified. You can now sign in."})

    @app.post("/api/auth/login")
    @limiter.limit("5 per minute")
    def login():
        data = _json_object()
        identifier = _required_text(
            data, "identifier", min_length=3, max_length=254
        ).lower()
        password = data.get("password")
        if not isinstance(password, str) or not 1 <= len(password) <= 128:
            raise ApiError(
                "Password is required and must not exceed 128 characters.", 400
            )
        with db.get_db() as conn:
            user = db.fetch_one(
                conn,
                """
                SELECT user_id, username, email, password_hash, email_verified, role, is_active
                FROM app_user
                WHERE LOWER(username) = %s OR LOWER(email) = %s
                LIMIT 1
                """,
                (identifier, identifier),
            )
            password_ok = verify_password(
                user["password_hash"] if user else dummy_password_hash, password
            )
            if not user or not password_ok:
                raise ApiError("Invalid username/email or password.", 401)
            if not user["email_verified"]:
                raise ApiError("Verify your email before signing in.", 403)
            if not user["is_active"]:
                raise ApiError("This account is disabled.", 403)
            with conn.cursor() as cur:
                access_token, refresh_token, _family_id, access_expiry = (
                    create_token_pair(cur, user["user_id"])
                )

        response = make_response(
            jsonify(
                {
                    "access_token": access_token,
                    "token_type": "Bearer",  # nosec B105
                    "expires_at": access_expiry.isoformat(),
                    "user": {
                        "user_id": user["user_id"],
                        "username": user["username"],
                        "email": user["email"],
                        "role": user["role"],
                    },
                }
            )
        )
        _set_auth_cookies(response, refresh_token, app)
        return response

    @app.post("/api/auth/refresh")
    @limiter.limit("30 per hour")
    def refresh_access_token():
        require_csrf_for_refresh()
        refresh_token = request.cookies.get("airline_refresh", "")
        if not refresh_token:
            raise ApiError("Refresh session is missing or expired. Sign in again.", 401)
        digest = token_digest(refresh_token)
        error_message = None
        issued = None
        with db.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT t.token_hash, t.family_id, t.user_id, t.expires_at, t.revoked_at,
                           u.is_active
                    FROM api_token t JOIN app_user u ON u.user_id = t.user_id
                    WHERE t.token_hash = %s AND t.token_type = 'refresh'
                    FOR UPDATE OF t
                    """,
                    (digest,),
                )
                token_row = cur.fetchone()
                if not token_row:
                    error_message = "Refresh session is invalid. Sign in again."
                elif token_row["revoked_at"] is not None:
                    # A previously rotated token was replayed: revoke the whole family.
                    cur.execute(
                        "UPDATE api_token SET revoked_at = COALESCE(revoked_at, CURRENT_TIMESTAMP) WHERE family_id = %s",
                        (str(token_row["family_id"]),),
                    )
                    error_message = "Refresh session was already used. Sign in again."
                elif (
                    token_row["expires_at"] <= datetime.now(timezone.utc)
                    or not token_row["is_active"]
                ):
                    cur.execute(
                        "UPDATE api_token SET revoked_at = COALESCE(revoked_at, CURRENT_TIMESTAMP) WHERE family_id = %s",
                        (str(token_row["family_id"]),),
                    )
                    error_message = "Refresh session is expired. Sign in again."
                else:
                    access, new_refresh, _family_id, expiry = create_token_pair(
                        cur, token_row["user_id"], str(token_row["family_id"])
                    )
                    cur.execute(
                        "UPDATE api_token SET revoked_at = CURRENT_TIMESTAMP, replaced_by_hash = %s WHERE token_hash = %s",
                        (token_digest(new_refresh), digest),
                    )
                    issued = (access, new_refresh, expiry)
        if error_message:
            response = make_response(jsonify({"error": error_message}), 401)
            return _clear_auth_cookies(
                response,
                app.config["COOKIE_SECURE"],
                app.config["REFRESH_COOKIE_SAMESITE"],
            )
        access, new_refresh, expiry = issued
        response = make_response(
            jsonify(
                {
                    "access_token": access,
                    "token_type": "Bearer",  # nosec B105
                    "expires_at": expiry.isoformat(),
                }
            )
        )
        _set_auth_cookies(response, new_refresh, app)
        return response

    @app.post("/api/auth/logout")
    def logout():
        family_id = None
        header = request.headers.get("Authorization", "")
        scheme, _, access_token = header.partition(" ")
        refresh_token = request.cookies.get("airline_refresh", "")
        if scheme.lower() == "bearer" and access_token:
            with db.get_db() as conn:
                row = db.fetch_one(
                    conn,
                    "SELECT family_id FROM api_token WHERE token_hash = %s AND token_type = 'access'",
                    (token_digest(access_token),),
                )
                family_id = str(row["family_id"]) if row else None
        if family_id is None and refresh_token:
            require_csrf_for_refresh()
            with db.get_db() as conn:
                row = db.fetch_one(
                    conn,
                    "SELECT family_id FROM api_token WHERE token_hash = %s AND token_type = 'refresh'",
                    (token_digest(refresh_token),),
                )
                family_id = str(row["family_id"]) if row else None
        if family_id is not None:
            with db.get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE api_token SET revoked_at = COALESCE(revoked_at, CURRENT_TIMESTAMP) WHERE family_id = %s",
                        (family_id,),
                    )
        response = make_response(jsonify({"message": "Signed out."}))
        return _clear_auth_cookies(
            response, app.config["COOKIE_SECURE"], app.config["REFRESH_COOKIE_SAMESITE"]
        )

    @app.get("/api/auth/me")
    @auth_required()
    def me():
        return jsonify(
            {
                "user_id": g.current_user["user_id"],
                "username": g.current_user["username"],
                "email": g.current_user["email"],
                "role": g.current_user["role"],
            }
        )

    @app.post("/api/auth/password-reset/request")
    @limiter.limit("5 per hour")
    def request_password_reset():
        data = _json_object()
        email = _required_text(data, "email", min_length=5, max_length=254).lower()
        reset_token = None
        with db.get_db() as conn:
            user = db.fetch_one(
                conn,
                "SELECT user_id, email FROM app_user WHERE LOWER(email) = %s AND is_active = TRUE",
                (email,),
            )
            if user:
                reset_token = new_reset_token()
                expires = datetime.now(timezone.utc) + timedelta(minutes=30)
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE password_reset_token SET consumed_at = CURRENT_TIMESTAMP WHERE user_id = %s AND consumed_at IS NULL",
                        (user["user_id"],),
                    )
                    cur.execute(
                        "INSERT INTO password_reset_token(user_id, token_hash, expires_at) VALUES (%s, %s, %s)",
                        (user["user_id"], token_digest(reset_token), expires),
                    )
        if reset_token and user:
            try:
                send_email(
                    user["email"],
                    "Reset your airline account password",
                    f"Use this one-time reset token in the password reset form: {reset_token}\nIt expires in 30 minutes.",
                )
            except Exception:
                app.logger.exception("Could not send password reset email")
        return jsonify(
            {
                "message": "If an account exists for that email, password-reset instructions have been sent."
            }
        ), 202

    @app.post("/api/auth/password-reset/confirm")
    @limiter.limit("10 per hour")
    def confirm_password_reset():
        data = _json_object()
        raw_token = _required_text(data, "token", min_length=20, max_length=200)
        new_password_value = data.get("new_password")
        _validate_password(new_password_value)
        reset_hash = token_digest(raw_token)
        changed = False
        with db.get_db() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    "SELECT reset_id, user_id, expires_at, consumed_at FROM password_reset_token WHERE token_hash = %s FOR UPDATE",
                    (reset_hash,),
                )
                record = cur.fetchone()
                if (
                    record
                    and record["consumed_at"] is None
                    and record["expires_at"] > datetime.now(timezone.utc)
                ):
                    cur.execute(
                        "UPDATE app_user SET password_hash = %s, updated_at = CURRENT_TIMESTAMP WHERE user_id = %s",
                        (hash_password(new_password_value), record["user_id"]),
                    )
                    cur.execute(
                        "UPDATE password_reset_token SET consumed_at = CURRENT_TIMESTAMP WHERE reset_id = %s",
                        (record["reset_id"],),
                    )
                    cur.execute(
                        "UPDATE api_token SET revoked_at = COALESCE(revoked_at, CURRENT_TIMESTAMP) WHERE user_id = %s",
                        (record["user_id"],),
                    )
                    changed = True
        if not changed:
            raise ApiError("Reset token is invalid, expired, or already used.", 400)
        response = make_response(
            jsonify(
                {"message": "Password changed. Sign in again with your new password."}
            )
        )
        return _clear_auth_cookies(
            response, app.config["COOKIE_SECURE"], app.config["REFRESH_COOKIE_SAMESITE"]
        )

    # ---------------- Passenger profiles (always owner-scoped) ----------------

    @app.post("/api/passengers")
    @auth_required()
    def create_passenger():
        data = _json_object()
        first_name = _required_text(data, "first_name", max_length=50)
        last_name = _required_text(data, "last_name", max_length=50)
        passport_no = _required_text(
            data, "passport_no", min_length=4, max_length=32
        ).upper()
        dob_text = _required_text(data, "date_of_birth", min_length=10, max_length=10)
        try:
            dob = date.fromisoformat(dob_text)
        except ValueError:
            raise ApiError("date_of_birth must use YYYY-MM-DD format.", 400)
        if dob >= date.today():
            raise ApiError("Date of birth must be in the past.", 400)
        if dob < date(1900, 1, 1):
            raise ApiError("Date of birth must be on or after 1900-01-01.", 400)
        email = data.get("email")
        if email is not None:
            if not isinstance(email, str) or len(email) > 254:
                raise ApiError("Passenger email is invalid.", 400)
            email = email.strip().lower() or None
            if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                raise ApiError("Passenger email is invalid.", 400)
        phone = data.get("phone")
        if phone is not None and (not isinstance(phone, str) or len(phone) > 25):
            raise ApiError("Passenger phone is invalid.", 400)
        try:
            with db.get_db() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(
                        """
                        INSERT INTO passenger(owner_user_id, first_name, last_name, email, phone, passport_no, date_of_birth)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        RETURNING passenger_id, first_name, last_name, email, phone, passport_no, date_of_birth
                        """,
                        (
                            g.current_user["user_id"],
                            first_name,
                            last_name,
                            email,
                            phone,
                            passport_no,
                            dob,
                        ),
                    )
                    result = dict(cur.fetchone())
        except psycopg2.errors.UniqueViolation:
            raise ApiError("That passport number is already registered.", 409)
        return jsonify(result), 201

    @app.get("/api/passengers/me")
    @auth_required()
    def list_my_passengers():
        with db.get_db() as conn:
            rows = db.fetch_all(
                conn,
                """
                SELECT passenger_id, first_name, last_name, email, phone, passport_no, date_of_birth, created_at
                FROM passenger WHERE owner_user_id = %s ORDER BY passenger_id
                """,
                (g.current_user["user_id"],),
            )
        return jsonify(rows)

    # ---------------- Public flight search ----------------

    @app.get("/api/flights/search")
    @limiter.limit("30 per minute")
    def search_flights():
        departure = request.args.get("from", "").strip().upper()
        arrival = request.args.get("to", "").strip().upper()
        date_text = request.args.get("date")
        if not re.fullmatch(r"[A-Z]{3}", departure) or not re.fullmatch(
            r"[A-Z]{3}", arrival
        ):
            raise ApiError(
                "Provide valid three-letter 'from' and 'to' airport codes.", 400
            )
        if departure == arrival:
            raise ApiError("Departure and arrival airports must be different.", 400)
        if date_text:
            try:
                date.fromisoformat(date_text)
            except ValueError:
                raise ApiError("date must use YYYY-MM-DD format.", 400)
        # Guests are allowed, but any supplied token must be valid.
        user = authenticated_user_from_header(
            request.headers.get("Authorization", ""),
            optional=True,
        )
        params = (departure, arrival, date_text, date_text)
        query = """
            SELECT f.flight_id, f.flight_number,
                   dep.city AS origin_city, f.departure_airport,
                   arr.city AS destination_city, f.arrival_airport,
                   f.scheduled_departure, f.scheduled_arrival,
                   f.base_price, f.status, am.model_name,
                   COUNT(DISTINCT s.seat_id) AS seat_capacity,
                   COUNT(DISTINCT t.ticket_id) FILTER (WHERE t.status <> 'cancelled') AS seats_sold,
                   GREATEST(COUNT(DISTINCT s.seat_id) -
                     COUNT(DISTINCT t.ticket_id) FILTER (WHERE t.status <> 'cancelled'), 0) AS seats_left
            FROM flight f
            JOIN airport dep ON dep.airport_code = f.departure_airport
            JOIN airport arr ON arr.airport_code = f.arrival_airport
            JOIN airplane a ON a.airplane_id = f.airplane_id
            JOIN aircraft_model am ON am.model_id = a.model_id
            LEFT JOIN seat s ON s.airplane_id = a.airplane_id
            LEFT JOIN ticket t ON t.flight_id = f.flight_id AND t.seat_id = s.seat_id
            WHERE f.departure_airport = %s AND f.arrival_airport = %s
              AND f.status IN ('scheduled', 'delayed') AND f.scheduled_departure > CURRENT_TIMESTAMP
              AND a.status = 'active'
              AND (%s::date IS NULL OR (f.scheduled_departure AT TIME ZONE dep.timezone)::date = %s::date)
            GROUP BY f.flight_id, dep.city, arr.city, am.model_name
            ORDER BY f.scheduled_departure
        """
        with db.get_db() as conn:
            flights = db.fetch_all(conn, query, params)

        # Record one history row per returned flight for signed-in users.
        # History failures are logged but do not prevent flight searches.
        if user and flights:
            try:
                history_rows = [
                    (user["user_id"], flight["flight_id"])
                    for flight in flights
                ]

                with db.get_db() as conn:
                    with conn.cursor() as cursor:
                        cursor.executemany(
                            """
                            INSERT INTO flight_search_events
                                (user_id, flight_id)
                            VALUES (%s, %s)
                            """,
                            history_rows,
                        )

            except Exception:
                app.logger.exception(
                    "Could not record flight search history for user %s",
                    user["user_id"],
                )

        return jsonify(flights)

    @app.get("/api/flights/<int:flight_id>/seats")
    def available_seats(flight_id):
        with db.get_db() as conn:
            flight = db.fetch_one(
                conn,
                """
                SELECT f.flight_id FROM flight f JOIN airplane a ON a.airplane_id = f.airplane_id
                WHERE f.flight_id = %s AND f.status IN ('scheduled', 'delayed')
                  AND f.scheduled_departure > CURRENT_TIMESTAMP AND a.status = 'active'
                """,
                (flight_id,),
            )
            if not flight:
                raise ApiError("Flight not found or not open for booking.", 404)
            seats = db.fetch_all(
                conn,
                """
                SELECT s.seat_id, s.seat_number, s.seat_class,
                       ROUND(f.base_price * CASE s.seat_class
                         WHEN 'business' THEN 1.60::numeric
                         WHEN 'first' THEN 2.50::numeric
                         ELSE 1.00::numeric END, 2) AS price
                FROM seat s
                JOIN flight f ON f.airplane_id = s.airplane_id
                WHERE f.flight_id = %s
                  AND NOT EXISTS (
                    SELECT 1 FROM ticket t
                    WHERE t.flight_id = f.flight_id AND t.seat_id = s.seat_id
                      AND t.status <> 'cancelled'
                  )
                ORDER BY CASE s.seat_class WHEN 'first' THEN 1 WHEN 'business' THEN 2 ELSE 3 END,
                         s.seat_number
                """,
                (flight_id,),
            )
        return jsonify(seats)

    # ---------------- Customer AI discount offers ----------------

    @app.post("/api/discounts/recommendation")
    @auth_required()
    @limiter.limit("5 per minute")
    def customer_ai_discount_recommendation():
        data = _json_object()

        if set(data) != {"flight_id", "seat_class"}:
            raise ApiError(
                "Send only flight_id and seat_class.",
                400,
            )

        flight_id = _positive_int(data, "flight_id")
        seat_class = data["seat_class"]

        if not isinstance(seat_class, str) or seat_class not in {
            "economy", "business", "first"
        }:
            raise ApiError(
                "seat_class must be economy, business, or first.",
                400,
            )

        multiplier = {
            "economy": Decimal("1.00"),
            "business": Decimal("1.60"),
            "first": Decimal("2.50"),
        }
        user_id = g.current_user["user_id"]
        now = datetime.now(timezone.utc)

        with db.get_db() as conn:
            flight = db.fetch_one(
                conn,
                """
                SELECT f.flight_id, f.departure_airport, f.arrival_airport,
                       f.base_price, f.scheduled_departure, f.status,
                       a.status AS airplane_status
                FROM flight f
                JOIN airplane a ON a.airplane_id = f.airplane_id
                WHERE f.flight_id = %s
                """,
                (flight_id,),
            )

            if not flight:
                raise ApiError("Flight not found.", 404)
            if (
                flight["status"] not in ("scheduled", "delayed")
                or flight["scheduled_departure"] <= now
                or flight["airplane_status"] != "active"
            ):
                raise ApiError("Flight is not open for booking.", 409)

            fare = (
                Decimal(str(flight["base_price"])) * multiplier[seat_class]
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            history = db.fetch_one(
                conn,
                """
                SELECT
                    (SELECT COUNT(*)
                     FROM booking b
                     WHERE b.created_by_user_id = %s) AS previous_bookings,
                    (SELECT COUNT(*)
                     FROM flight_search_events e
                     WHERE e.user_id = %s
                       AND e.searched_at >= CURRENT_TIMESTAMP - INTERVAL '30 days')
                       AS searches_last_30_days,
                    (SELECT COUNT(*)
                     FROM flight_search_events e
                     JOIN flight sf ON sf.flight_id = e.flight_id
                     WHERE sf.departure_airport = %s
                       AND sf.arrival_airport = %s
                       AND e.searched_at >= CURRENT_TIMESTAMP - INTERVAL '30 days')
                       AS route_searches,
                    (SELECT COUNT(*)
                     FROM ai_discount_offers o
                     WHERE o.user_id = %s) AS total_offers,
                    (SELECT COUNT(*)
                     FROM ai_discount_offers o
                     WHERE o.user_id = %s
                       AND o.status IN ('accepted', 'redeemed'))
                       AS accepted_offers
                """,
                (
                    user_id, user_id,
                    flight["departure_airport"], flight["arrival_airport"],
                    user_id, user_id,
                ),
            )

            total_offers = int(history["total_offers"])
            acceptance_rate = (
                float(history["accepted_offers"]) / total_offers
                if total_offers else 0.0
            )
            days_before_departure = max(
                0,
                (flight["scheduled_departure"] - now).days,
            )

            recommendation = recommend_discount(
                previous_bookings=int(history["previous_bookings"]),
                searches_last_30_days=int(history["searches_last_30_days"]),
                days_before_departure=days_before_departure,
                base_fare=float(fare),
                route_popularity=min(
                    1.0, int(history["route_searches"]) / 100.0
                ),
                previous_offer_acceptance_rate=acceptance_rate,
            )

            try:
                discount_percent = int(
                    recommendation["recommended_discount_percent"]
                )
            except (KeyError, TypeError, ValueError):
                app.logger.error("AI discount service returned an unexpected result")
                raise ApiError(
                    "Could not calculate a discount right now.",
                    503,
                )

            if discount_percent not in (0, 5, 10, 15, 20):
                app.logger.error("AI discount service returned an invalid discount")
                raise ApiError(
                    "Could not calculate a valid discount right now.",
                    503,
                )

            offered_fare = (
                fare * (Decimal("100") - Decimal(discount_percent))
                / Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            offer_id = str(uuid.uuid4())
            expires_at = now + timedelta(minutes=30)

            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO ai_discount_offers (
                        offer_id, user_id, flight_id, seat_class,
                        discount_percent, original_fare, offered_fare,
                        status, created_at, expires_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s,
                            'offered', %s, %s)
                    """,
                    (
                        offer_id, user_id, flight_id, seat_class,
                        discount_percent, fare, offered_fare, now, expires_at,
                    ),
                )

        return jsonify({
            "offer_id": offer_id,
            "flight_id": flight_id,
            "seat_class": seat_class,
            "discount_percent": discount_percent,
            "original_fare": fare,
            "offered_fare": offered_fare,
            "expires_at": expires_at.isoformat(),
            "recommendation": recommendation,
        }), 201

    # ---------------- Owner-scoped booking operations ----------------

    @app.post("/api/bookings")
    @auth_required()
    @limiter.limit("30 per hour")
    def create_booking():
        data = _json_object()
        flight_id = _positive_int(data, "flight_id")
        passenger_id = _positive_int(data, "passenger_id")
        seat_id = _positive_int(data, "seat_id")
        multiplier = {
            "economy": Decimal("1.00"),
            "business": Decimal("1.60"),
            "first": Decimal("2.50"),
        }
        try:
            with db.get_db() as conn:
                flight = db.fetch_one(
                    conn,
                    """
                    SELECT f.flight_id, f.airplane_id, f.base_price, f.status, f.scheduled_departure,
                           a.status AS airplane_status
                    FROM flight f JOIN airplane a ON a.airplane_id = f.airplane_id
                    WHERE f.flight_id = %s
                    FOR UPDATE OF f
                    """,
                    (flight_id,),
                )
                if not flight:
                    raise ApiError("Flight not found.", 404)
                if flight["status"] not in ("scheduled", "delayed") or flight[
                    "scheduled_departure"
                ] <= datetime.now(timezone.utc):
                    raise ApiError("Flight is not open for booking.", 409)
                if flight["airplane_status"] != "active":
                    raise ApiError("The aircraft is not available for booking.", 409)

                passenger = db.fetch_one(
                    conn,
                    "SELECT passenger_id FROM passenger WHERE passenger_id = %s AND owner_user_id = %s",
                    (passenger_id, g.current_user["user_id"]),
                )
                if not passenger:
                    raise ApiError("Passenger profile not found for this account.", 404)

                seat = db.fetch_one(
                    conn,
                    "SELECT seat_id, seat_class FROM seat WHERE seat_id = %s AND airplane_id = %s",
                    (seat_id, flight["airplane_id"]),
                )
                if not seat:
                    raise ApiError(
                        "That seat does not belong to the aircraft on this flight.", 400
                    )
                already_booked = db.fetch_one(
                    conn,
                    "SELECT ticket_id FROM ticket WHERE flight_id = %s AND seat_id = %s AND status <> 'cancelled'",
                    (flight_id, seat_id),
                )
                if already_booked:
                    raise ApiError(
                        "That seat has just been booked. Please choose another seat.",
                        409,
                    )

                original_fare = (
                    Decimal(str(flight["base_price"])) * multiplier[seat["seat_class"]]
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

                offer_id = data.get("offer_id")
                discount_offer = None
                price = original_fare

                if offer_id is not None:
                    if not isinstance(offer_id, str):
                        raise ApiError("offer_id must be a valid offer ID.", 400)
                    try:
                        offer_id = str(uuid.UUID(offer_id))
                    except (ValueError, TypeError, AttributeError):
                        raise ApiError("offer_id must be a valid offer ID.", 400)

                    discount_offer = db.fetch_one(
                        conn,
                        """
                        SELECT offer_id, user_id, flight_id, seat_class,
                               discount_percent, original_fare, offered_fare,
                               status, expires_at
                        FROM ai_discount_offers
                        WHERE offer_id = %s
                        FOR UPDATE
                        """,
                        (offer_id,),
                    )

                    if not discount_offer:
                        raise ApiError("Discount offer not found.", 404)
                    if discount_offer["user_id"] != g.current_user["user_id"]:
                        raise ApiError("This discount offer does not belong to your account.", 403)
                    if discount_offer["flight_id"] != flight_id:
                        raise ApiError("This discount offer is for a different flight.", 409)
                    if discount_offer["seat_class"] != seat["seat_class"]:
                        raise ApiError("This discount offer is for a different seat class.", 409)
                    if discount_offer["status"] not in ("offered", "accepted"):
                        raise ApiError("This discount offer can no longer be used.", 409)
                    if discount_offer["expires_at"] <= datetime.now(timezone.utc):
                        raise ApiError("This discount offer has expired. Request a new one.", 409)

                    price = Decimal(str(discount_offer["offered_fare"]))

                reference = secrets.token_hex(16).upper()
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(
                        "INSERT INTO booking(booking_reference, created_by_user_id, status, total_amount) "
                        "VALUES (%s, %s, 'confirmed', 0) RETURNING booking_id, booking_reference, booking_date, status",
                        (reference, g.current_user["user_id"]),
                    )
                    booking = dict(cur.fetchone())
                    cur.execute(
                        """
                        INSERT INTO ticket(booking_id, flight_id, passenger_id, seat_id, fare_class, price)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        RETURNING ticket_id
                        """,
                        (
                            booking["booking_id"],
                            flight_id,
                            passenger_id,
                            seat_id,
                            seat["seat_class"],
                            price,
                        ),
                    )
                    ticket_id = cur.fetchone()["ticket_id"]

                if discount_offer:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            UPDATE ai_discount_offers
                            SET status = 'redeemed',
                                booking_id = %s,
                                redeemed_at = CURRENT_TIMESTAMP
                            WHERE offer_id = %s
                            """,
                            (booking["booking_id"], offer_id),
                        )
                        if cur.rowcount != 1:
                            raise ApiError("Could not apply this discount offer.", 409)

                booking["total_amount"] = price
                if discount_offer:
                    booking["offer_id"] = offer_id
                    booking["discount_percent"] = int(discount_offer["discount_percent"])
                    booking["original_fare"] = original_fare
                    booking["discounted_fare"] = price
                booking["ticket_id"] = ticket_id
                booking["flight_id"] = flight_id
                booking["seat_number"] = db.fetch_one(
                    conn, "SELECT seat_number FROM seat WHERE seat_id = %s", (seat_id,)
                )["seat_number"]
        except psycopg2.errors.UniqueViolation:
            raise ApiError(
                "That seat has just been booked. Please choose another seat.", 409
            )
        except psycopg2.errors.CheckViolation as exc:
            app.logger.info(
                "Booking rejected by database constraint: %s",
                exc.diag.message_primary if exc.diag else "constraint",
            )
            raise ApiError("That flight or seat is no longer available.", 409)
        return jsonify(booking), 201

    @app.get("/api/bookings")
    @auth_required()
    def list_bookings():
        with db.get_db() as conn:
            rows = db.fetch_all(
                conn,
                """
                SELECT b.booking_id, b.booking_reference, b.booking_date, b.status, b.total_amount,
                       COUNT(t.ticket_id) FILTER (WHERE t.status <> 'cancelled') AS ticket_count,
                       STRING_AGG(DISTINCT f.flight_number, ', ' ORDER BY f.flight_number) AS flights
                FROM booking b
                LEFT JOIN ticket t ON t.booking_id = b.booking_id
                LEFT JOIN flight f ON f.flight_id = t.flight_id
                WHERE b.created_by_user_id = %s
                GROUP BY b.booking_id
                ORDER BY b.booking_date DESC
                """,
                (g.current_user["user_id"],),
            )
        return jsonify(rows)

    @app.get("/api/bookings/<string:reference>")
    @auth_required()
    def get_booking(reference):
        with db.get_db() as conn:
            booking = db.fetch_one(
                conn,
                """
                SELECT booking_id, booking_reference, booking_date, status, total_amount
                FROM booking WHERE booking_reference = %s AND created_by_user_id = %s
                """,
                (reference, g.current_user["user_id"]),
            )
            if not booking:
                raise ApiError("Booking not found.", 404)
            booking["tickets"] = db.fetch_all(
                conn,
                """
                SELECT t.ticket_id, t.flight_id, f.flight_number, f.departure_airport, f.arrival_airport,
                       f.scheduled_departure, s.seat_number, t.fare_class, t.price, t.status,
                       p.first_name, p.last_name
                FROM ticket t
                JOIN flight f ON f.flight_id = t.flight_id
                JOIN seat s ON s.seat_id = t.seat_id
                JOIN passenger p ON p.passenger_id = t.passenger_id
                WHERE t.booking_id = %s
                ORDER BY t.ticket_id
                """,
                (booking["booking_id"],),
            )
        return jsonify(booking)

    @app.post("/api/bookings/<string:reference>/cancel")
    @auth_required()
    def cancel_booking(reference):
        with db.get_db() as conn:
            booking = db.fetch_one(
                conn,
                "SELECT booking_id, status FROM booking WHERE booking_reference = %s AND created_by_user_id = %s FOR UPDATE",
                (reference, g.current_user["user_id"]),
            )
            if not booking:
                raise ApiError("Booking not found.", 404)
            if booking["status"] == "cancelled":
                return jsonify({"booking_reference": reference, "status": "cancelled"})
            if booking["status"] != "confirmed":
                raise ApiError(
                    "This booking cannot be cancelled in its current state.", 409
                )
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ticket SET status = 'cancelled' WHERE booking_id = %s AND status <> 'cancelled'",
                    (booking["booking_id"],),
                )
                cur.execute(
                    "UPDATE booking SET status = 'cancelled' WHERE booking_id = %s",
                    (booking["booking_id"],),
                )
                # Payments in this demo are simulated, so mark them refunded in the demo ledger only.
                cur.execute(
                    "UPDATE payment SET status = 'refunded' WHERE booking_id = %s AND status = 'completed' AND payment_method = 'demo'",
                    (booking["booking_id"],),
                )
        return jsonify({"booking_reference": reference, "status": "cancelled"})

    @app.post("/api/bookings/<string:reference>/payments/demo")
    @auth_required()
    @limiter.limit("20 per hour")
    def simulate_payment(reference):
        if not app.config["SIMULATED_PAYMENTS"]:
            raise ApiError("Demo payments are disabled.", 404)
        payment_created = False
        with db.get_db() as conn:
            booking = db.fetch_one(
                conn,
                "SELECT booking_id, status, total_amount FROM booking WHERE booking_reference = %s AND created_by_user_id = %s FOR UPDATE",
                (reference, g.current_user["user_id"]),
            )
            if not booking:
                raise ApiError("Booking not found.", 404)
            if booking["status"] != "confirmed":
                raise ApiError(
                    "Only confirmed bookings can use the demo payment route.", 409
                )
            existing = db.fetch_one(
                conn,
                "SELECT payment_id, amount, payment_date, status, transaction_ref FROM payment WHERE booking_id = %s AND status = 'completed' LIMIT 1",
                (booking["booking_id"],),
            )
            if existing:
                result = existing
            else:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(
                        """
                        INSERT INTO payment(booking_id, amount, payment_method, status, transaction_ref)
                        VALUES (%s, %s, 'demo', 'completed', %s)
                        RETURNING payment_id, amount, payment_date, status, transaction_ref
                        """,
                        (
                            booking["booking_id"],
                            booking["total_amount"],
                            "DEMO-" + secrets.token_hex(12).upper(),
                        ),
                    )
                    result = dict(cur.fetchone())
                    payment_created = True
        result["notice"] = "Simulated payment only. No real money was processed."
        return jsonify(result), 201 if payment_created else 200

    # ---------------- Admin-only reports (role checked on every request) ----------------

    @app.get("/api/admin/airplanes")
    @auth_required(admin=True)
    def admin_list_airplanes():
        with db.get_db() as conn:
            rows = db.fetch_all(
                conn,
                """
                SELECT a.airplane_id,
                       a.registration_no,
                       am.model_name,
                       am.seat_capacity
                FROM airplane a
                JOIN aircraft_model am ON am.model_id = a.model_id
                WHERE a.status = 'active'
                ORDER BY a.airplane_id
                """,
            )
        return jsonify(rows)


    @app.get("/api/admin/flights")
    @auth_required(admin=True)
    def admin_list_flights():
        with db.get_db() as conn:
            rows = db.fetch_all(
                conn,
                """
                SELECT f.flight_id, f.flight_number, f.airplane_id, f.departure_airport,
                       f.arrival_airport, f.scheduled_departure, f.scheduled_arrival,
                       f.base_price, f.status
                FROM flight f ORDER BY f.scheduled_departure DESC
                """,
            )
        return jsonify(rows)

    @app.post("/api/admin/flights")
    @auth_required(admin=True)
    @limiter.limit("30 per hour")
    def admin_create_flight():
        data = _json_object()
        flight_number = _required_text(
            data, "flight_number", min_length=2, max_length=10
        ).upper()
        if not re.fullmatch(r"[A-Z0-9-]{2,10}", flight_number):
            raise ApiError(
                "flight_number may contain only letters, numbers, and hyphens.", 400
            )
        airplane_id = _positive_int(data, "airplane_id")
        departure_airport = _required_text(
            data, "departure_airport", min_length=3, max_length=3
        ).upper()
        arrival_airport = _required_text(
            data, "arrival_airport", min_length=3, max_length=3
        ).upper()
        if not re.fullmatch(r"[A-Z]{3}", departure_airport) or not re.fullmatch(
            r"[A-Z]{3}", arrival_airport
        ):
            raise ApiError("Airport codes must be three uppercase letters.", 400)
        if departure_airport == arrival_airport:
            raise ApiError("Departure and arrival airports must be different.", 400)
        departure = parse_aware_datetime(
            data.get("scheduled_departure"), "scheduled_departure"
        )
        arrival = parse_aware_datetime(
            data.get("scheduled_arrival"), "scheduled_arrival"
        )
        if departure <= datetime.now(timezone.utc):
            raise ApiError("scheduled_departure must be in the future.", 400)
        if arrival <= departure:
            raise ApiError("scheduled_arrival must be after scheduled_departure.", 400)
        try:
            base_price = Decimal(str(data.get("base_price"))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        except (InvalidOperation, ValueError, TypeError):
            raise ApiError("base_price must be a positive number.", 400)
        if (
            not base_price.is_finite()
            or base_price <= 0
            or base_price > Decimal("39999999.99")
        ):
            raise ApiError("base_price must be between 0.01 and 39,999,999.99.", 400)
        try:
            with db.get_db() as conn:
                airplane = db.fetch_one(
                    conn,
                    "SELECT status FROM airplane WHERE airplane_id = %s FOR UPDATE",
                    (airplane_id,),
                )
                if not airplane or airplane["status"] != "active":
                    raise ApiError("Active airplane not found.", 404)
                overlap = db.fetch_one(
                    conn,
                    """
                    SELECT flight_id FROM flight
                    WHERE airplane_id = %s AND status NOT IN ('cancelled', 'completed')
                      AND scheduled_departure < %s + INTERVAL '60 minutes'
                      AND scheduled_arrival > %s - INTERVAL '60 minutes'
                    LIMIT 1
                    """,
                    (airplane_id, arrival, departure),
                )
                if overlap:
                    raise ApiError(
                        "That airplane already has a flight during the requested time (including a one-hour turnaround).",
                        409,
                    )
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(
                        """
                        INSERT INTO flight(flight_number, airplane_id, departure_airport, arrival_airport,
                                           scheduled_departure, scheduled_arrival, base_price, status)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 'scheduled')
                        RETURNING flight_id, flight_number, airplane_id, departure_airport, arrival_airport,
                                  scheduled_departure, scheduled_arrival, base_price, status
                        """,
                        (
                            flight_number,
                            airplane_id,
                            departure_airport,
                            arrival_airport,
                            departure,
                            arrival,
                            base_price,
                        ),
                    )
                    result = dict(cur.fetchone())
                    cur.execute(
                        "INSERT INTO audit_log(table_name, operation, record_id, details) VALUES ('flight', 'INSERT', %s, %s)",
                        (
                            str(result["flight_id"]),
                            f"flight_number={flight_number} status=scheduled",
                        ),
                    )
        except psycopg2.errors.UniqueViolation:
            raise ApiError(
                "A flight with that number and departure time already exists.", 409
            )
        except psycopg2.errors.ForeignKeyViolation:
            raise ApiError("The selected airplane or airport does not exist.", 400)
        return jsonify(result), 201

    @app.patch("/api/admin/flights/<int:flight_id>/status")
    @auth_required(admin=True)
    def admin_update_flight_status(flight_id):
        data = _json_object()
        status = _required_text(data, "status", min_length=1, max_length=12).lower()
        transitions = {
            "scheduled": {"delayed", "boarding", "cancelled"},
            "delayed": {"scheduled", "boarding", "cancelled"},
            "boarding": {"departed", "cancelled"},
            "departed": {"completed"},
            "cancelled": set(),
            "completed": set(),
        }
        with db.get_db() as conn:
            flight = db.fetch_one(
                conn,
                "SELECT flight_id, status FROM flight WHERE flight_id = %s FOR UPDATE",
                (flight_id,),
            )
            if not flight:
                raise ApiError("Flight not found.", 404)
            if status not in transitions.get(flight["status"], set()):
                raise ApiError(
                    f"Status transition {flight['status']} -> {status} is not allowed.",
                    409,
                )
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE flight SET status = %s WHERE flight_id = %s",
                    (status, flight_id),
                )
                cur.execute(
                    "INSERT INTO audit_log(table_name, operation, record_id, details) VALUES ('flight', 'UPDATE', %s, %s)",
                    (str(flight_id), f"status={flight['status']}->{status}"),
                )
                if status == "cancelled":
                    cur.execute(
                        "UPDATE ticket SET status = 'cancelled' WHERE flight_id = %s AND status <> 'cancelled'",
                        (flight_id,),
                    )
                    cur.execute(
                        """
                        UPDATE booking b SET status = 'cancelled'
                        WHERE EXISTS (
                            SELECT 1 FROM ticket t WHERE t.booking_id = b.booking_id AND t.flight_id = %s
                        )
                        AND NOT EXISTS (
                            SELECT 1 FROM ticket t2 WHERE t2.booking_id = b.booking_id AND t2.status <> 'cancelled'
                        )
                        AND b.status = 'confirmed'
                        """,
                        (flight_id,),
                    )
                    cur.execute(
                        """
                        UPDATE payment p SET status = 'refunded'
                        WHERE p.status = 'completed' AND p.payment_method = 'demo'
                          AND EXISTS (SELECT 1 FROM booking b WHERE b.booking_id = p.booking_id AND b.status = 'cancelled')
                          AND EXISTS (SELECT 1 FROM ticket t WHERE t.booking_id = p.booking_id AND t.flight_id = %s)
                        """,
                        (flight_id,),
                    )
        return jsonify({"flight_id": flight_id, "status": status})

    @app.get("/api/admin/occupancy")
    @auth_required(admin=True)
    def admin_occupancy():
        with db.get_db() as conn:
            rows = db.fetch_all(
                conn, "SELECT * FROM v_flight_occupancy ORDER BY scheduled_departure"
            )
        return jsonify(rows)

    @app.get("/api/admin/revenue")
    @auth_required(admin=True)
    def admin_revenue():
        with db.get_db() as conn:
            rows = db.fetch_all(
                conn, "SELECT * FROM v_daily_revenue ORDER BY day DESC LIMIT 30"
            )
        return jsonify(rows)

    @app.get("/api/admin/flights/<int:flight_id>/manifest")
    @auth_required(admin=True)
    def admin_manifest(flight_id):
        with db.get_db() as conn:
            rows = db.fetch_all(
                conn,
                "SELECT * FROM v_passenger_manifest WHERE flight_id = %s AND status <> 'cancelled' ORDER BY seat_number",
                (flight_id,),
            )
        return jsonify(rows)

    @app.get("/api/admin/audit")
    @auth_required(admin=True)
    def admin_audit():
        raw_limit = request.args.get("limit", "50")
        try:
            limit = max(1, min(int(raw_limit), 200))
        except ValueError:
            raise ApiError("limit must be an integer between 1 and 200.", 400)
        with db.get_db() as conn:
            rows = db.fetch_all(
                conn,
                "SELECT log_id, table_name, operation, record_id, details, changed_at FROM audit_log ORDER BY changed_at DESC LIMIT %s",
                (limit,),
            )
        return jsonify(rows)


    @app.post("/api/admin/ai/discount-recommendation")
    @limiter.limit("10 per minute")
    @auth_required(admin=True)
    def admin_ai_discount_recommendation():


        data = _json_object()

        required_fields = {
            "previous_bookings",
            "searches_last_30_days",
            "days_before_departure",
            "base_fare",
            "route_popularity",
            "previous_offer_acceptance_rate",
        }

        missing_fields = required_fields - data.keys()
        unexpected_fields = data.keys() - required_fields

        if missing_fields:
            raise ApiError(
                "Missing required fields: "
                + ", ".join(sorted(missing_fields)),
                400,
            )

        if unexpected_fields:
            raise ApiError(
                "Unexpected fields: "
                + ", ".join(sorted(unexpected_fields)),
                400,
            )

        integer_limits = {
            "previous_bookings": (0, 10_000),
            "searches_last_30_days": (0, 100_000),
            "days_before_departure": (0, 3_650),
        }

        validated = {}

        for field, (minimum, maximum) in integer_limits.items():
            value = data[field]

            # Accept JSON integers only, not booleans or decimals.
            if isinstance(value, bool) or not isinstance(value, int):
                raise ApiError(
                    f"{field} must be a whole number.",
                    400,
                )

            if not minimum <= value <= maximum:
                raise ApiError(
                    f"{field} must be between {minimum} and {maximum}.",
                    400,
                )

            validated[field] = value

        decimal_limits = {
            "base_fare": (0, 1_000_000),
            "route_popularity": (0, 1),
            "previous_offer_acceptance_rate": (0, 1),
        }

        for field, (minimum, maximum) in decimal_limits.items():
            value = data[field]

            # Accept JSON numbers only; reject booleans and numeric strings.
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ApiError(
                    f"{field} must be a number.",
                    400,
                )

            if not math.isfinite(value):
                raise ApiError(
                    f"{field} must be a finite number.",
                    400,
                )

            if field == "base_fare":
                valid_range = minimum < value <= maximum
            else:
                valid_range = minimum <= value <= maximum

            if not valid_range:
                if field == "base_fare":
                    message = (
                        f"{field} must be greater than 0 "
                        f"and at most {maximum}."
                    )
                else:
                    message = (
                        f"{field} must be between {minimum} and {maximum}."
                    )

                raise ApiError(message, 400)

            validated[field] = float(value)


        result = recommend_discount(
            previous_bookings=validated["previous_bookings"],
            searches_last_30_days=validated["searches_last_30_days"],
            days_before_departure=validated["days_before_departure"],
            base_fare=validated["base_fare"],
            route_popularity=validated["route_popularity"],
            previous_offer_acceptance_rate=validated[
                "previous_offer_acceptance_rate"
            ],
        )

        return jsonify(result)


    return app


