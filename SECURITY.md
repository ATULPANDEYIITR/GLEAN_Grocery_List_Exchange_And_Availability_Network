# Security Policy

## Supported security reporting

Please do not publish credentials, tokens, personal data or exploitable vulnerabilities in a public issue. Report a suspected vulnerability privately to the repository owner through GitHub's private vulnerability reporting feature when available. Include affected commit, reproduction steps, impact and a proposed mitigation where possible.

## Current safeguards

- API credentials are external configuration and are not stored in the repository.
- Bearer credentials are compared using constant-time comparison and are not included in responses.
- Application roles gate store management and audit access.
- Grocery-list reads and writes are scoped to the authenticated owner.
- Store offer publishing verifies store ownership.
- JSON payloads and decimal domain inputs are validated.
- HTTP request bodies have a configurable size limit.
- SQLite writes use transactions and optimistic record versions.
- Container runs as a non-root user with a read-only root filesystem and dropped Linux capabilities.

## Deployment responsibilities

Use HTTPS, a managed secret store, token rotation, host and reverse-proxy patching, protected backups and least-privilege runtime access. Never commit .env, database files, tokens, customer records or backup artifacts. The audit trail is application-level operational history, not a tamper-proof compliance ledger.

## Scope limitations

The application does not implement an external identity provider, MFA, automated abuse detection, payment processing, retailer integrations or a formally audited privacy control framework. Complete a deployment-specific threat model and security review before handling real customer or payment data.
