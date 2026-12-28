# GLEAN: Grocery List Exchange and Availability Network

GLEAN is a neighbourhood grocery coordination service. Residents can maintain grocery lists, compare published store availability, participate in shared orders and identify price differences across local offers. Store managers publish availability; administrators can inspect the audit trail.

The repository began as a Python package scaffold. The current implementation preserves that package boundary and adds a SQLite-backed application service and a versioned JSON HTTP interface.

## Capabilities

- Owner-scoped grocery lists with item validation and an archive lifecycle.
- Store registration with store-manager ownership.
- Availability offers with quantity, unit, price, currency, category, tags and optional expiry.
- Offer search by product, store, area and currency.
- Shared orders with participant contributions.
- Basket estimates based on the lowest currently published offer per item.
- Rule-based substitutions using category, unit and excluded tags.
- Persistent audit events for key write and analytics actions.
- Bearer-token authentication and member, store-manager and administrator roles.
- SQLite migrations, indexed lookups, transaction boundaries and optimistic record versions.
- WSGI HTTP API, Docker image and automated quality pipeline.

## Technology

Python 3.10+, SQLite, WSGI and the standard library for application runtime logic. Development tools are pytest, Ruff, Coverage and pip-audit. Gunicorn is an optional production WSGI server dependency.

## Local setup

1. Create a Python virtual environment.
2. Activate it in your shell.
3. Install the editable package and development tools: python -m pip install -e ".[dev]".
4. Run the test suite: python -m pytest.
5. Run linting: ruff check src tests.

Set API credentials before starting a protected server. Tokens must be at least 24 characters long.

Windows PowerShell example:

    $env:GLEAN_API_TOKENS = '{"local-member-token-012345678901234567890":{"subject":"member-1","role":"member"}}'
    $env:GLEAN_DATABASE_PATH = ".\glean.sqlite3"
    python -m glean_grocery_list_exchange_and_availability_network.run_server

macOS/Linux example:

    export GLEAN_API_TOKENS='{"local-member-token-012345678901234567890":{"subject":"member-1","role":"member"}}'
    export GLEAN_DATABASE_PATH="./glean.sqlite3"
    python -m glean_grocery_list_exchange_and_availability_network.run_server

The standard-library server is intended for local development. Use the included Gunicorn WSGI entry point for a container deployment.

## Docker deployment

    cp .env.example .env
    # Edit .env and replace every example token with a secure random value.
    docker compose up --build -d
    docker compose ps

The Compose configuration binds the API to loopback by default, runs as a non-root user, drops Linux capabilities, uses a read-only container filesystem and persists SQLite data in a named volume. Place a TLS-terminating reverse proxy in front of the API before exposing it outside a trusted host network. Never commit .env.

## API overview

The API base path is /api/v1. /health is public; other endpoints require Authorization: Bearer token.

| Method | Path | Purpose |
|---|---|---|
| GET, POST | /api/v1/grocery-lists | List or create the caller's grocery lists |
| GET | /api/v1/grocery-lists/{id} | Retrieve an owned list |
| POST | /api/v1/grocery-lists/{id}/items | Add an item; optional If-Match version |
| POST | /api/v1/grocery-lists/{id}/archive | Archive an owned list |
| GET, POST | /api/v1/stores | Search stores or register an owned store |
| GET, POST | /api/v1/availability | Search offers or publish store availability |
| GET, POST | /api/v1/shared-orders | Browse open orders or create a shared order |
| POST | /api/v1/shared-orders/{id}/join | Join an open shared order |
| POST | /api/v1/analytics/savings | Compare a requested basket |
| POST | /api/v1/substitutions | Find category-compatible alternatives |
| GET | /api/v1/audit-events | Read audit events (administrator only) |

Request and response examples, role requirements and error codes are documented in docs/api.md.

## Architecture and operations

- Architecture and data model: docs/architecture.md
- API reference: docs/api.md
- Operations and deployment runbook: docs/operations.md
- Security policy: SECURITY.md
- Contribution guide: CONTRIBUTING.md

## Important calculation and deployment limits

Basket comparisons use offers that are currently published, unexpired, in stock and expressed in the requested currency and unit. The savings figure is the observed spread between the highest and lowest matching offer, not a guarantee of realized savings. Currency conversion is not performed. Substitution suggestions are deterministic category/tag matches, not AI recommendations.

SQLite is appropriate for a modest single-host deployment. High write concurrency, multi-region operation, distributed workers and large-scale marketplace traffic require a separately designed PostgreSQL-backed deployment and operational load testing. The included container setup is a hardened deployment baseline, not evidence of a production service-level objective.

The original root-level app directory contains generated extension-point modules. The installable and actively tested runtime package is under src/glean_grocery_list_exchange_and_availability_network.

## Development quality

GitHub Actions tests Python 3.10–3.13, compiles source, runs Ruff, pytest with coverage, audits dependencies and builds the Docker image.
