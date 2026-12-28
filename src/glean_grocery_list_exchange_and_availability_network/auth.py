"""Bearer-token authentication and role capability checks."""
from __future__ import annotations

import hmac
from dataclasses import dataclass

from .errors import AuthenticationError, AuthorizationError, ConfigurationError


@dataclass(frozen=True)
class Principal:
    """Authenticated application identity."""

    subject: str
    role: str


class Authenticator:
    """Authenticate configured bearer tokens without logging or returning secrets."""

    ALLOWED_ROLES = {"member", "store_manager", "admin"}

    def __init__(self, tokens: dict[str, dict[str, str]]) -> None:
        if not isinstance(tokens, dict):
            raise ConfigurationError("API token configuration must be an object")
        self._principals: list[tuple[str, Principal]] = []
        for token, details in tokens.items():
            if not isinstance(token, str) or len(token) < 24:
                raise ConfigurationError("each API token must contain at least 24 characters")
            if not isinstance(details, dict):
                raise ConfigurationError("each API token must map to an identity object")
            subject = details.get("subject")
            role = details.get("role")
            if not isinstance(subject, str) or not subject.strip():
                raise ConfigurationError("each API token needs a non-empty subject")
            if role not in self.ALLOWED_ROLES:
                raise ConfigurationError("API token role must be member, store_manager or admin")
            self._principals.append((token, Principal(subject.strip(), role)))

    def authenticate(self, token: str | None) -> Principal:
        if not token:
            raise AuthenticationError("valid bearer authentication is required")
        matched: Principal | None = None
        for known_token, principal in self._principals:
            if hmac.compare_digest(token, known_token):
                matched = principal
        if matched is None:
            raise AuthenticationError("valid bearer authentication is required")
        return matched

    @staticmethod
    def require_role(principal: Principal, *roles: str) -> None:
        if principal.role != "admin" and principal.role not in roles:
            raise AuthorizationError("the authenticated role cannot perform this operation")
