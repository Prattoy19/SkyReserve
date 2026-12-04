"""Serve the SkyReserve frontend from the separate Frontend folder."""

from pathlib import Path

from flask import render_template

# Main SkyReserve project root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Separate frontend directory.
FRONTEND_DIR = PROJECT_ROOT / "Frontend"


def register_frontend(app):
    """Configure Flask to use the separate frontend folders."""

    app.static_folder = str(FRONTEND_DIR / "static")
    app.template_folder = str(FRONTEND_DIR / "templates")

    @app.get("/")
    def index():
        return render_template("home.html")

    @app.get("/customer/flights")
    def customer_flights():
        return render_template("flights.html")

    @app.get("/customer/bookings")
    def customer_bookings():
        return render_template("bookings.html")

    @app.get("/customer/recovery")
    def customer_flight_recovery():
        return render_template("recovery.html")

    @app.get("/customer/boarding-pass")
    def customer_boarding_pass():
        return render_template("boarding_pass.html")

    @app.get("/customer/manage-booking")
    def customer_manage_booking():
        return render_template("manage_booking.html")

    @app.get("/customer/profile")
    def customer_profile():
        return render_template("profile.html")

    @app.get("/customer/support")
    def customer_support():
        return render_template("support.html")

    @app.get("/admin")
    def admin_dashboard():
        return render_template("admin.html")