"""Environment-driven runtime configuration; secrets are never read from files by default."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

from .errors import ConfigurationError


@dataclass(frozen=True)
class Settings:
    database_path: str = "glean.sqlite3"
    host: str = "127.0.0.1"
    port: int = 8080
    max_request_bytes: int = 1_048_576
    tokens: dict[str, dict[str, str]] = field(default_factory=dict, repr=False)

    @classmethod
    def from_env(cls) -> "Settings":
        raw_tokens = os.getenv("GLEAN_API_TOKENS", "{}")
        try:
            tokens: Any = json.loads(raw_tokens)
        except json.JSONDecodeError:
            raise ConfigurationError("GLEAN_API_TOKENS must contain valid JSON") from None
        if not isinstance(tokens, dict):
            raise ConfigurationError("GLEAN_API_TOKENS must be a JSON object")
        try:
            port = int(os.getenv("GLEAN_PORT", "8080"))
            max_bytes = int(os.getenv("GLEAN_MAX_REQUEST_BYTES", str(1_048_576)))
        except ValueError:
            raise ConfigurationError("port and request-size settings must be integers") from None
        if not 1 <= port <= 65535:
            raise ConfigurationError("GLEAN_PORT must be between 1 and 65535")
        if not 1024 <= max_bytes <= 10_485_760:
            raise ConfigurationError("GLEAN_MAX_REQUEST_BYTES must be between 1024 and 10485760")
        return cls(
            database_path=os.getenv("GLEAN_DATABASE_PATH", "glean.sqlite3"),
            host=os.getenv("GLEAN_HOST", "127.0.0.1"),
            port=port,
            max_request_bytes=max_bytes,
            tokens=tokens,
        )
