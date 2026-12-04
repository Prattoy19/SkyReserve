from contextlib import nullcontext
from datetime import datetime, timezone

import pytest

import airline_api.app as app_module
from airline_api.disruption_routes import _score


@pytest.fixture
def recovery_client(monkeypatch):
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


@pytest.mark.parametrize(
    "path",
    [
        "/api/customer/disruptions",
        "/api/customer/disruptions/1/options",
        "/api/customer/disruptions/1/rebook",
        "/api/admin/disruptions",
        "/api/admin/disruptions/1",
    ],
)
def test_recovery_endpoints_require_authentication(recovery_client, path):
    response = recovery_client.get(path) if path.endswith("/options") or path == "/api/customer/disruptions" or path == "/api/admin/disruptions" or path == "/api/admin/disruptions/1" else recovery_client.post(path, json={})
    assert response.status_code == 401
    assert response.json == {"error": "Authentication required."}


def test_recovery_score_rewards_earlier_arrival():
    original = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
    earlier = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
    later = datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc)
    assert _score(earlier, original) == 100
    assert _score(later, original) == 80


def test_admin_delay_estimate_validation(recovery_client, monkeypatch):
    monkeypatch.setattr(app_module.db, "get_db", lambda: nullcontext(object()))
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
    response = recovery_client.patch(
        "/api/admin/flights/1/status",
        json={"status": "delayed", "estimated_delay_minutes": 10},
        headers={"Authorization": "Bearer test-token"},
    )
    assert response.status_code == 400
    assert "15 to 1440" in response.json["error"]
