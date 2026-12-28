"""Typed application errors used by the GLEAN domain and API layers."""

class GleanError(Exception):
    """Base class for expected application failures."""


class ValidationError(GleanError):
    """A supplied value violates a domain rule."""


class NotFoundError(GleanError):
    """A requested resource does not exist or is not visible to the actor."""


class ConflictError(GleanError):
    """A resource changed concurrently or conflicts with an existing record."""


class AuthorizationError(GleanError):
    """The authenticated actor is not allowed to perform the operation."""


class AuthenticationError(AuthorizationError):
    """Credentials are missing or invalid."""


class ConfigurationError(GleanError):
    """The application has invalid or incomplete runtime configuration."""
