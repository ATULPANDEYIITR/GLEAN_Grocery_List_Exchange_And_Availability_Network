"""Production WSGI application entry point."""
from .http_api import create_app

application = create_app()
