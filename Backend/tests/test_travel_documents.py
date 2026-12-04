from functools import wraps
from flask import Flask, jsonify

from airline_api.travel_document_routes import register_travel_document_routes
from datetime import date,datetime,timezone
import pytest
from airline_api.travel_document_service import boarding_pass_token,evaluate_visa_text,verify_boarding_pass_token

@pytest.mark.parametrize("airport,country,expiry,status",[
 ("LHR","UNITED KINGDOM","31 DEC 2030","valid"),
 ("JFK","UNITED STATES OF AMERICA","31 DEC 2025","expired"),
 ("DXB","UNITED KINGDOM","31 DEC 2030","destination_mismatch"),
])
def test_demo_visa_rule_evaluation(airport,country,expiry,status):
 text=f"DESTINATION: {country}\nVALID FROM: 01 JAN 2025\nEXPIRY DATE: {expiry}"
 result=evaluate_visa_text(text,airport,datetime(2026,12,10,tzinfo=timezone.utc))
 assert result["status"]==status

def test_missing_labeled_expiry_requires_review():
 result=evaluate_visa_text("UNITED KINGDOM VISA 31 DEC 2030","LHR",date(2026,12,10))
 assert result["status"]=="review_required"

def test_signed_boarding_pass_token_rejects_tampering():
 secret="demo-secret-at-least-32-characters"
 token=boarding_pass_token(42,1790000000,secret)
 assert verify_boarding_pass_token(token,secret)==(42,1790000000)
 assert verify_boarding_pass_token(token+"0",secret) is None

def test_visa_and_boarding_pass_routes_require_authentication():
    app = Flask(__name__)
    class ApiError(Exception):
        def __init__(self, message, status_code=400):
            self.message = message
            self.status_code = status_code
    def auth_required():
        def decorator(function):
            @wraps(function)
            def wrapped(*args, **kwargs):
                return jsonify({"error":"Authentication required."}), 401
            return wrapped
        return decorator
    register_travel_document_routes(app, auth_required, ApiError)
    client = app.test_client()
    visa = client.post("/api/bookings/DEMOREF/visa")
    passes = client.get("/api/bookings/DEMOREF/boarding-passes")
    assert visa.status_code == 401
    assert passes.status_code == 401
