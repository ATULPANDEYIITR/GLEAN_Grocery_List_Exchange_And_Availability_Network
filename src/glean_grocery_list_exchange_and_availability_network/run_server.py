"""Run GLEAN's WSGI API using Python's standard-library development server."""
from __future__ import annotations

from wsgiref.simple_server import make_server

from .config import Settings
from .http_api import create_app


def main() -> None:
    settings = Settings.from_env()
    if not settings.tokens:
        raise SystemExit("GLEAN_API_TOKENS must be configured before starting the API")
    application = create_app(settings=settings)
    with make_server(settings.host, settings.port, application) as server:
        print(f"GLEAN API listening on http://{settings.host}:{settings.port}")
        server.serve_forever()


if __name__ == "__main__":
    main()
