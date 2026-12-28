"""Minimal versioned JSON HTTP API implemented as a WSGI application."""
from __future__ import annotations

import json
from http import HTTPStatus
from typing import Any, Callable
from urllib.parse import parse_qs

from .auth import Authenticator, Principal
from .config import Settings
from .errors import (
    AuthenticationError, AuthorizationError, ConflictError, GleanError, NotFoundError,
    ValidationError,
)
from .repository import SQLiteRepository
from .service import GleanService


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def _single_query(environ: dict[str, Any], name: str) -> str | None:
    values = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=False).get(name)
    return values[0] if values else None


def _integer(value: str | None, field: str, default: int) -> int:
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError:
        raise ValidationError(f"{field} must be an integer") from None
    return parsed


def _body(environ: dict[str, Any], max_bytes: int) -> dict[str, Any]:
    raw_length = environ.get("CONTENT_LENGTH") or "0"
    try:
        length = int(raw_length)
    except ValueError:
        raise ValidationError("Content-Length must be an integer") from None
    if length < 0:
        raise ValidationError("Content-Length cannot be negative")
    if length > max_bytes:
        raise RequestTooLarge()
    if length == 0:
        return {}
    if environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower() != "application/json":
        raise UnsupportedMediaType()
    raw = environ["wsgi.input"].read(length)
    if len(raw) != length:
        raise ValidationError("request body ended before Content-Length bytes were read")
    try:
        parsed = json.loads(raw.decode("utf-8"), parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise ValidationError("request body must be valid UTF-8 JSON") from None
    if not isinstance(parsed, dict):
        raise ValidationError("request body must be a JSON object")
    return parsed


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant: {value}")


class RequestTooLarge(GleanError):
    """Request body exceeds the configured maximum."""


class UnsupportedMediaType(GleanError):
    """The endpoint requires an application/json request body."""


class GleanWSGIApplication:
    """WSGI entry point; framework-free so it can be run behind a WSGI server."""

    def __init__(
        self,
        service: GleanService,
        authenticator: Authenticator,
        *,
        max_request_bytes: int = 1_048_576,
        authentication_configured: bool = True,
    ) -> None:
        self.service = service
        self.authenticator = authenticator
        self.max_request_bytes = max_request_bytes
        self.authentication_configured = authentication_configured

    def _respond(self, start_response: Callable, status: HTTPStatus, payload: dict[str, Any]) -> list[bytes]:
        body = _json_bytes(payload)
        start_response(
            f"{status.value} {status.phrase}",
            [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [body]

    def __call__(self, environ: dict[str, Any], start_response: Callable) -> list[bytes]:
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "/").rstrip("/") or "/"
        if path == "/health" and method == "GET":
            return self._respond(start_response, HTTPStatus.OK, {"status": "ok", "service": "glean"})
        if path == "/":
            return self._respond(start_response, HTTPStatus.OK, {
                "service": "GLEAN", "api_version": "v1", "health": "/health",
            })
        if not self.authentication_configured:
            return self._respond(start_response, HTTPStatus.SERVICE_UNAVAILABLE, {
                "error": "authentication_not_configured",
                "message": "Configure GLEAN_API_TOKENS before using protected endpoints.",
            })
        try:
            authorization = environ.get("HTTP_AUTHORIZATION", "")
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() != "bearer" or not token:
                raise AuthenticationError("valid bearer authentication is required")
            principal = self.authenticator.authenticate(token)
            payload = _body(environ, self.max_request_bytes) if method in {"POST", "PATCH", "PUT"} else {}
            status, result = self._dispatch(method, path, payload, principal, environ)
            return self._respond(start_response, status, {"data": result})
        except RequestTooLarge:
            return self._respond(start_response, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {
                "error": "request_too_large", "message": "Request body exceeds the configured limit.",
            })
        except UnsupportedMediaType:
            return self._respond(start_response, HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {
                "error": "unsupported_media_type", "message": "Send the request as application/json.",
            })
        except AuthenticationError as exc:
            return self._respond(start_response, HTTPStatus.UNAUTHORIZED, {
                "error": "authentication_error", "message": str(exc),
            })
        except AuthorizationError as exc:
            return self._respond(start_response, HTTPStatus.FORBIDDEN, {
                "error": "authorization_error", "message": str(exc),
            })
        except ValidationError as exc:
            return self._respond(start_response, HTTPStatus.BAD_REQUEST, {
                "error": "validation_error", "message": str(exc),
            })
        except NotFoundError as exc:
            return self._respond(start_response, HTTPStatus.NOT_FOUND, {
                "error": "not_found", "message": str(exc),
            })
        except ConflictError as exc:
            return self._respond(start_response, HTTPStatus.CONFLICT, {
                "error": "conflict", "message": str(exc),
            })
        except GleanError as exc:
            return self._respond(start_response, HTTPStatus.BAD_REQUEST, {
                "error": "request_error", "message": str(exc),
            })
        except Exception:
            return self._respond(start_response, HTTPStatus.INTERNAL_SERVER_ERROR, {
                "error": "internal_error", "message": "An unexpected server error occurred.",
            })

    def _dispatch(
        self, method: str, path: str, body: dict[str, Any], principal: Principal,
        environ: dict[str, Any],
    ) -> tuple[HTTPStatus, Any]:
        actor = principal.subject
        if path == "/api/v1/grocery-lists":
            if method == "POST":
                return HTTPStatus.CREATED, self.service.create_grocery_list(
                    actor, body.get("title"), body.get("items")
                )
            if method == "GET":
                return HTTPStatus.OK, self.service.list_grocery_lists(
                    actor, limit=_integer(_single_query(environ, "limit"), "limit", 100),
                    offset=_integer(_single_query(environ, "offset"), "offset", 0),
                )
        if path.startswith("/api/v1/grocery-lists/"):
            parts = path.split("/")
            if len(parts) == 6 and parts[5] == "items" and method == "POST":
                return HTTPStatus.OK, self.service.add_grocery_item(
                    actor, parts[4], body, expected_version=self._if_match_version(environ)
                )
            if len(parts) == 6 and parts[5] == "archive" and method == "POST":
                return HTTPStatus.OK, self.service.archive_grocery_list(
                    actor, parts[4], expected_version=self._if_match_version(environ)
                )
            if len(parts) == 5 and method == "GET":
                return HTTPStatus.OK, self.service.get_grocery_list(actor, parts[4])
        if path == "/api/v1/stores":
            if method == "POST":
                self.authenticator.require_role(principal, "store_manager")
                return HTTPStatus.CREATED, self.service.create_store(
                    actor, body.get("name"), body.get("area"), body.get("currency", "INR")
                )
            if method == "GET":
                return HTTPStatus.OK, self.service.list_stores(
                    area=_single_query(environ, "area"),
                    limit=_integer(_single_query(environ, "limit"), "limit", 100),
                )
        if path == "/api/v1/availability":
            if method == "POST":
                self.authenticator.require_role(principal, "store_manager")
                return HTTPStatus.CREATED, self.service.publish_offer(
                    actor, body.get("store_id"), body.get("product_name"),
                    body.get("quantity_available"), body.get("unit", "each"),
                    body.get("unit_price"), category=body.get("category"),
                    tags=body.get("tags"), expires_at=body.get("expires_at"),
                )
            if method == "GET":
                return HTTPStatus.OK, self.service.search_offers(
                    product_name=_single_query(environ, "product_name"),
                    area=_single_query(environ, "area"),
                    store_id=_single_query(environ, "store_id"),
                    currency=_single_query(environ, "currency"),
                    limit=_integer(_single_query(environ, "limit"), "limit", 100),
                )
        if path == "/api/v1/shared-orders":
            if method == "POST":
                return HTTPStatus.CREATED, self.service.create_shared_order(
                    actor, body.get("title"), body.get("items")
                )
            if method == "GET":
                return HTTPStatus.OK, self.service.list_shared_orders(
                    limit=_integer(_single_query(environ, "limit"), "limit", 100)
                )
        if path.startswith("/api/v1/shared-orders/") and path.endswith("/join") and method == "POST":
            parts = path.split("/")
            if len(parts) == 5:
                return HTTPStatus.OK, self.service.join_shared_order(actor, parts[3], body.get("items"))
        if path == "/api/v1/analytics/savings" and method == "POST":
            return HTTPStatus.OK, self.service.compare_basket(
                actor, body.get("items"), area=body.get("area"),
                currency=body.get("currency", "INR"),
            )
        if path == "/api/v1/substitutions" and method == "POST":
            return HTTPStatus.OK, self.service.suggest_substitutions(
                actor, category=body.get("category"), unit=body.get("unit"),
                original_product=body.get("original_product"),
                excluded_tags=body.get("excluded_tags"), area=body.get("area"),
                currency=body.get("currency", "INR"), limit=body.get("limit", 10),
            )
        if path == "/api/v1/audit-events" and method == "GET":
            self.authenticator.require_role(principal, "admin")
            return HTTPStatus.OK, self.service.list_audit_events(
                actor_id=_single_query(environ, "actor_id"),
                limit=_integer(_single_query(environ, "limit"), "limit", 100),
            )
        raise NotFoundError("API route was not found")

    @staticmethod
    def _if_match_version(environ: dict[str, Any]) -> int | None:
        header = environ.get("HTTP_IF_MATCH")
        if not header:
            return None
        value = header.strip().strip('"')
        try:
            version = int(value)
        except ValueError:
            raise ValidationError("If-Match must contain a numeric resource version") from None
        if version < 1:
            raise ValidationError("If-Match must be a positive resource version")
        return version


def create_app(
    service: GleanService | None = None,
    *,
    tokens: dict[str, dict[str, str]] | None = None,
    settings: Settings | None = None,
) -> GleanWSGIApplication:
    """Build the application with explicit dependency injection for tests and deployments."""
    runtime = settings or Settings.from_env()
    configured_tokens = runtime.tokens if tokens is None else tokens
    repository = SQLiteRepository(runtime.database_path) if service is None else None
    application_service = service or GleanService(repository)
    return GleanWSGIApplication(
        application_service,
        Authenticator(configured_tokens),
        max_request_bytes=runtime.max_request_bytes,
        authentication_configured=bool(configured_tokens),
    )
