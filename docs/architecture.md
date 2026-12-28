# GLEAN Architecture

## Runtime layers

1. HTTP boundary: http_api.py implements a WSGI application, JSON decoding, body-size enforcement, status mapping and request routing.
2. Identity and policy: auth.py validates bearer tokens and applies role gates. Domain ownership checks remain in the service layer.
3. Application services: service.py coordinates grocery lists, stores, availability, shared orders, substitutions, basket analysis and audit events.
4. Validation: validation.py normalizes text, decimal quantities, money, currency codes, tags, timestamps and list items.
5. Persistence: repository.py stores JSON domain payloads in indexed SQLite entity records with owner scoping, explicit transactions and optimistic versions.
6. Schema evolution: numbered SQL migrations are applied once and recorded in schema_migrations.

## Persistence model

The entities table stores a typed entity key, identifier, owner, JSON payload, version and timestamps. The composite primary key is (kind, id). Indexes support entity-type/owner listings and recent-record scans. The audit_events table is append-oriented at the service boundary and indexed by actor and resource. The initial schema is migration 001_initial_schema.sql.

This JSON-payload model keeps the initial domain flexible while preserving entity ownership and version checks. It is not a substitute for relational constraints between every business attribute. A future PostgreSQL design should promote high-selectivity attributes and relationships into normalized columns and foreign keys.

## Ownership and roles

- Member: owns private grocery lists, creates and joins shared orders, and runs basket analysis.
- Store manager: all member functions plus store registration and availability publishing. The service verifies that an offer is published by the store owner.
- Admin: all supported operations plus audit-event access.

Authenticated list reads are owner-scoped. Missing and foreign-owned records both return not found to avoid exposing another account's resource identifiers.

## Consistency and transactions

Writes use BEGIN IMMEDIATE and commit or roll back as a unit. Updates compare the current version and increment it on success. An optional numeric If-Match header allows clients to reject stale list edits. SQLite WAL mode is enabled for file-backed databases, with a bounded busy timeout.

The current repository instance serializes access through a process-local re-entrant lock. SQLite still coordinates file locks across processes. Before increasing workers or write throughput, measure lock contention and move to a client/server database if necessary.

## Security boundaries

Secrets are supplied using GLEAN_API_TOKENS, not source files. API tokens are compared using constant-time comparison. The HTTP layer limits body size, accepts JSON objects only, rejects non-finite JSON constants and does not return internal exception details. Production traffic must use HTTPS via a trusted reverse proxy or ingress.

## Deliberate scope boundaries

No payment processor, live retailer integration, inventory reservation, identity provider, email/SMS delivery or geospatial routing is claimed. Availability is user-published data. Shared order records coordinate intent; they do not reserve stock or collect funds. Currency conversion and machine-learning substitutions are not implemented.
