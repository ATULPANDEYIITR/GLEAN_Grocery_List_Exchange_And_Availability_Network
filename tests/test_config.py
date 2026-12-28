import json

import pytest

from glean_grocery_list_exchange_and_availability_network.config import Settings
from glean_grocery_list_exchange_and_availability_network.errors import ConfigurationError


def test_settings_load_environment_values(monkeypatch):
    token = "configured-local-token-0123456789"
    monkeypatch.setenv("GLEAN_API_TOKENS", json.dumps({
        token: {"subject": "reader-1", "role": "member"}
    }))
    monkeypatch.setenv("GLEAN_DATABASE_PATH", "/tmp/glean-test.sqlite3")
    monkeypatch.setenv("GLEAN_PORT", "9090")
    settings = Settings.from_env()
    assert settings.tokens[token]["subject"] == "reader-1"
    assert settings.database_path == "/tmp/glean-test.sqlite3"
    assert settings.port == 9090


def test_settings_reject_malformed_json_and_invalid_limits(monkeypatch):
    monkeypatch.setenv("GLEAN_API_TOKENS", "{not-json")
    with pytest.raises(ConfigurationError):
        Settings.from_env()
    monkeypatch.setenv("GLEAN_API_TOKENS", "{}")
    monkeypatch.setenv("GLEAN_PORT", "70000")
    with pytest.raises(ConfigurationError):
        Settings.from_env()
