# Contributing

## Development setup

Use Python 3.10 or newer:

    python -m venv .venv
    python -m pip install -e ".[dev]"
    python -m pytest
    ruff check src tests

## Engineering expectations

- Preserve the existing Python package and public service behavior.
- Add domain validation at application boundaries.
- Keep business logic in services, persistence logic in the repository and HTTP concerns in the WSGI layer.
- Use parameterized SQL and explicit transactions.
- Add a migration for every persisted schema change.
- Add tests for normal behavior, invalid input, ownership, concurrency and authorization.
- Do not commit credentials, personal data, generated databases or build artifacts.
- Update README and the relevant API, architecture or operations documentation.

## Pull request checklist

- Tests and lint pass locally.
- New behavior is covered by automated tests.
- Any schema change has an idempotent migration.
- API changes are documented with role requirements and response behavior.
- Security impact and operational rollback are described.
- CI has completed successfully before merge.
