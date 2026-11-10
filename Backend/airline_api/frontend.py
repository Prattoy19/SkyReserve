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
        return render_template("index.html")