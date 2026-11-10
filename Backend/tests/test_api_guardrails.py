from contextlib import nullcontext

import pytest

import airline_api.app as app_module


@pytest.fixture
def client(monkeypatch):
    # This suite exercises request guards only; database integration is separate.
    monkeypatch.setattr(app_module.db, "init_app", lambda app: None)
    app = app_module.create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "postgresql://unused",
            "APP_SECRET_KEY": "a" * 48,
            "OTP_PEPPER": "b" * 48,
            "RATELIMIT_STORAGE_URI": "memory://",
            "CORS_ORIGINS": ("http://localhost:5173",),
        }
    )
    return app.test_client()


def test_bookings_require_authentication(client):
    response = client.get("/api/bookings")
    assert response.status_code == 401
    assert response.json == {"error": "Authentication required."}


def test_admin_reports_require_authentication(client):
    response = client.get("/api/admin/occupancy")
    assert response.status_code == 401


def test_refresh_requires_csrf_before_using_cookie(client):
    response = client.post("/api/auth/refresh")
    assert response.status_code == 403
    assert "CSRF" in response.json["error"]


def test_flight_search_rejects_bad_airport_codes_before_database_access(client):
    response = client.get("/api/flights/search?from=K&to=JFK")
    assert response.status_code == 400


def test_security_headers_are_set(client):
    response = client.post("/api/auth/refresh")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"

def test_public_flight_search_allows_guests(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_all",
        lambda conn, sql, params=(): [
            {"flight_id": 101, "flight_number": "SR101"}
        ],
    )

    response = client.get("/api/flights/search?from=JFK&to=LHR")

    assert response.status_code == 200
    assert response.json == [
        {"flight_id": 101, "flight_number": "SR101"}
    ]

def test_public_flight_search_rejects_invalid_token(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): None,
    )

    response = client.get(
        "/api/flights/search?from=JFK&to=LHR",
        headers={
            "Authorization": "Bearer definitely-not-a-real-token"
        },
    )

    assert response.status_code == 401
    assert response.json == {
        "error": "Invalid or expired access token."
    }

def test_ai_discount_requires_admin_authentication(client):
    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json={
            "previous_bookings": 3,
            "searches_last_30_days": 8,
            "days_before_departure": 14,
            "base_fare": 500,
            "route_popularity": 0.8,
            "previous_offer_acceptance_rate": 0.5,
        },
    )

    assert response.status_code == 401
    assert response.json == {"error": "Authentication required."}


def test_ai_discount_rejects_negative_previous_bookings(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": -1,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 500,
        "route_popularity": 0.8,
        "previous_offer_acceptance_rate": 0.5,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "previous_bookings must be between 0 and 10000."
    }


def test_ai_discount_rejects_decimal_previous_bookings(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3.5,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 500,
        "route_popularity": 0.8,
        "previous_offer_acceptance_rate": 0.5,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "previous_bookings must be a whole number."
    }

def test_ai_discount_rejects_zero_base_fare(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 0,
        "route_popularity": 0.8,
        "previous_offer_acceptance_rate": 0.5,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "base_fare must be greater than 0 and at most 1000000."
    }

def test_ai_discount_rejects_route_popularity_above_one(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 500,
        "route_popularity": 1.1,
        "previous_offer_acceptance_rate": 0.5,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "route_popularity must be between 0 and 1."
    }

def test_ai_discount_rejects_negative_offer_acceptance_rate(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 500,
        "route_popularity": 0.8,
        "previous_offer_acceptance_rate": -0.1,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "previous_offer_acceptance_rate must be between 0 and 1."
    }

def test_ai_discount_rejects_missing_required_fields(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 500,
        "route_popularity": 0.8,
        # previous_offer_acceptance_rate is intentionally missing
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert "Missing required fields:" in response.json["error"]
    assert "previous_offer_acceptance_rate" in response.json["error"]

def test_ai_discount_rejects_unexpected_fields(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 500,
        "route_popularity": 0.8,
        "previous_offer_acceptance_rate": 0.5,
        "unexpected_field": "not allowed",
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "Unexpected fields: unexpected_field"
    }


def test_ai_discount_rejects_boolean_previous_bookings(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": True,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 500,
        "route_popularity": 0.8,
        "previous_offer_acceptance_rate": 0.5,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "previous_bookings must be a whole number."
    }


def test_ai_discount_rejects_boolean_base_fare(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": True,
        "route_popularity": 0.8,
        "previous_offer_acceptance_rate": 0.5,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
    "error": "base_fare must be a number."
}


def test_ai_discount_rejects_boolean_route_popularity(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": 500,
        "route_popularity": True,
        "previous_offer_acceptance_rate": 0.5,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "route_popularity must be a number."
    }


def test_ai_discount_rejects_infinite_base_fare(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    monkeypatch.setattr(
        app_module.db,
        "fetch_one",
        lambda conn, sql, params=(): {
            "user_id": 1,
            "username": "test_admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
            "family_id": "test-family",
            "token_hash": "test-hash",
        },
    )

    payload = {
        "previous_bookings": 3,
        "searches_last_30_days": 8,
        "days_before_departure": 14,
        "base_fare": float("inf"),
        "route_popularity": 0.8,
        "previous_offer_acceptance_rate": 0.5,
    }

    response = client.post(
        "/api/admin/ai/discount-recommendation",
        json=payload,
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 400
    assert response.json == {
        "error": "base_fare must be a finite number."
    }




def test_admin_airplanes_requires_authentication(client):
    response = client.get("/api/admin/airplanes")

    assert response.status_code == 401
    assert response.json == {
        "error": "Authentication required."
    }


def test_admin_airplanes_returns_airplane_data(client, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(
        app_module.db,
        "get_db",
        lambda: nullcontext(object()),
    )

    def fake_fetch_one(conn, sql, params=()):
        if "FROM api_token t" in sql:
            return {
                "user_id": 1,
                "username": "test_admin",
                "email": "admin@example.com",
                "role": "admin",
                "is_active": True,
                "family_id": "test-family",
                "token_hash": "test-hash",
            }
        return None

    monkeypatch.setattr(app_module.db, "fetch_one", fake_fetch_one)

    expected_airplanes = [
        {
            "airplane_id": 1,
            "registration_no": "TEST-001",
            "model_name": "Test Aircraft",
            "seat_capacity": 180,
        }
    ]

    monkeypatch.setattr(
        app_module.db,
        "fetch_all",
        lambda conn, sql, params=(): expected_airplanes,
    )

    response = client.get(
        "/api/admin/airplanes",
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 200
    assert response.json == expected_airplanes
