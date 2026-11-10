from airline_api.app import create_app
from airline_api.frontend import register_frontend

app = create_app()
register_frontend(app)

if __name__ == "__main__":
    # Local development only. For deployment use a production WSGI server
    # behind HTTPS (see wsgi.py).
    app.run(host="0.0.0.0", port=5000, debug=False)