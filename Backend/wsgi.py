from airline_api.app import create_app
from airline_api.frontend import register_frontend

app = create_app()
register_frontend(app)