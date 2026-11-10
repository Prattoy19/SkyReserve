"""Small admin endpoints that the main API does not expose yet.

The frontend's "schedule a flight" form needs the list of active airplanes
(POST /api/admin/flights requires an airplane_id). The main app.py does not
provide a way to discover valid airplane IDs, so this blueprint adds
GET /api/admin/airplanes using the same opaque-token + admin-role check
that app.py uses internally (app.py's auth_required is a closure inside
create_app, so it cannot be imported; this local guard mirrors it).

Register together with frontend_bp in run.py / wsgi.py.
"""

from flask import Blueprint, jsonify, request

from . import db
from .security import token_digest

admin_extras_bp = Blueprint("admin_extras", __name__)


def _admin_user_or_error_response():
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None, (jsonify({"error": "Authentication required."}), 401)
    with db.get_db() as conn:
        user = db.fetch_one(
            conn,
            """
            SELECT u.user_id, u.username, u.role, u.is_active
            FROM api_token t
            JOIN app_user u ON u.user_id = t.user_id
            WHERE t.token_hash = %s AND t.token_type = 'access'
              AND t.revoked_at IS NULL AND t.expires_at > CURRENT_TIMESTAMP
            """,
            (token_digest(token),),
        )
    if not user or not user["is_active"]:
        return None, (jsonify({"error": "Invalid or expired access token."}), 401)
    if user["role"] != "admin":
        return None, (jsonify({"error": "Administrator access required."}), 403)
    return user, None


@admin_extras_bp.get("/api/admin/airplanes")
def list_airplanes():
    _user, error = _admin_user_or_error_response()
    if error:
        return error
    with db.get_db() as conn:
        rows = db.fetch_all(
            conn,
            """
            SELECT a.airplane_id, a.registration_no, a.status,
                   m.model_name, m.seat_capacity,
                   m.business_seats, m.first_seats
            FROM airplane a
            JOIN aircraft_model m ON m.model_id = a.model_id
            ORDER BY a.airplane_id
            """,
        )
    return jsonify(rows)