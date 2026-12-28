# Operations Runbook

## Configuration

Required for protected API operations:

- GLEAN_API_TOKENS: JSON object mapping long bearer secrets to subject and role fields.
- GLEAN_DATABASE_PATH: SQLite file path. The container example uses /data/glean.sqlite3.
- GLEAN_HOST and GLEAN_PORT: bind host and development-server port.
- GLEAN_MAX_REQUEST_BYTES: body limit between 1 KiB and 10 MiB.

Use a secret manager or protected process environment for real credentials. Do not put tokens in Docker image layers, command-line arguments, repository files or logs. Rotate tokens by replacing the environment mapping and restarting the service.

## Local run

Install the editable package and development dependencies, set GLEAN_API_TOKENS, then run:

    python -m glean_grocery_list_exchange_and_availability_network.run_server

The standard-library WSGI server is for local development. The container uses Gunicorn through wsgi.py.

## Container run

    cp .env.example .env
    # Replace the example tokens in .env.
    docker compose up --build -d
    docker compose logs -f glean-api
    docker compose ps

The service binds to loopback on the host by default. Configure TLS termination, request timeouts and access logging at a trusted reverse proxy before remote exposure. Ensure proxy body-size limits do not exceed the application limit.

## Database backup and restore

The database is stored in the glean-data named volume when using Compose. Use SQLite's online backup API to take a consistent copy while the service is running:

    docker compose exec glean-api python -c "import sqlite3; source=sqlite3.connect('/data/glean.sqlite3'); target=sqlite3.connect('/tmp/glean-backup.sqlite3'); source.backup(target); target.close(); source.close()"
    docker compose cp glean-api:/tmp/glean-backup.sqlite3 ./glean-backup.sqlite3

Protect backup files as sensitive application data. Test restore procedures on a separate instance before relying on them. The Compose volume is not itself a backup strategy.

## Health and diagnostics

- GET /health reports process-level HTTP availability and does not require authentication.
- Gunicorn writes its standard process output to the container log stream.
- CI runs compilation, Ruff, pytest with coverage, pip-audit and a Docker build.
- Audit events are queryable by administrators through GET /api/v1/audit-events.

The health endpoint does not prove that credentials, downstream integrations or backup jobs are healthy.

## Scaling and recovery limits

The initial persistence layer is SQLite with WAL and a process-local connection lock. This is a single-host baseline. Before adding significant Gunicorn workers or replicas, load-test concurrent writes and define a PostgreSQL migration with relational constraints, connection pooling, backup/restore, retention and operational metrics. No retailer API, payment or external notification integration is enabled by this release.
