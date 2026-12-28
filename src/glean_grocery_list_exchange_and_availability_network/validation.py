"""Centralized, dependency-free validation for GLEAN business inputs."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import ValidationError

_CURRENCY = re.compile(r"^[A-Z]{3}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


def require_text(value: Any, field: str, *, maximum: int = 160) -> str:
    """Validate and normalize a required human-readable string."""
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")
    normalized = " ".join(value.split()).strip()
    if not normalized:
        raise ValidationError(f"{field} is required")
    if len(normalized) > maximum:
        raise ValidationError(f"{field} must be at most {maximum} characters")
    if _CONTROL.search(normalized):
        raise ValidationError(f"{field} contains unsupported control characters")
    return normalized


def optional_text(value: Any, field: str, *, maximum: int = 160) -> str | None:
    """Validate an optional string, returning None for an empty value."""
    if value is None or value == "":
        return None
    return require_text(value, field, maximum=maximum)


def require_quantity(value: Any, field: str = "quantity") -> str:
    """Return a positive decimal quantity in a stable string representation."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError(f"{field} must be a valid number") from None
    if not amount.is_finite() or amount <= 0:
        raise ValidationError(f"{field} must be greater than zero")
    if amount > Decimal("1000000000"):
        raise ValidationError(f"{field} exceeds the supported maximum")
    return format(amount.normalize(), "f")


def require_money(value: Any, field: str = "unit_price") -> str:
    """Validate a non-negative amount with at most two decimal places."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError(f"{field} must be a valid monetary amount") from None
    if not amount.is_finite() or amount < 0:
        raise ValidationError(f"{field} must be zero or greater")
    if amount > Decimal("1000000000") or amount.as_tuple().exponent < -2:
        raise ValidationError(f"{field} must be within range and use at most 2 decimals")
    return format(amount.quantize(Decimal("0.01")), "f")


def require_currency(value: Any, field: str = "currency") -> str:
    """Validate an ISO-4217-style three-letter currency code."""
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a three-letter currency code")
    code = value.strip().upper()
    if not _CURRENCY.fullmatch(code):
        raise ValidationError(f"{field} must be a three-letter currency code")
    return code


def require_tags(value: Any, field: str = "tags") -> list[str]:
    """Normalize a bounded list of unique tags."""
    if value is None:
        return []
    if not isinstance(value, (list, tuple)) or len(value) > 40:
        raise ValidationError(f"{field} must be a list containing at most 40 values")
    tags: list[str] = []
    for entry in value:
        tag = require_text(entry, field, maximum=40).casefold()
        if tag not in tags:
            tags.append(tag)
    return tags


def require_items(value: Any, *, allow_empty: bool = True) -> list[dict[str, str]]:
    """Validate grocery line items without trusting caller-owned dictionaries."""
    if not isinstance(value, list) or len(value) > 100:
        raise ValidationError("items must be a list containing at most 100 entries")
    if not allow_empty and not value:
        raise ValidationError("at least one item is required")
    result: list[dict[str, str]] = []
    for index, entry in enumerate(value):
        field = f"items[{index}]"
        if not isinstance(entry, dict):
            raise ValidationError(f"{field} must be an object")
        result.append({
            "product_name": require_text(entry.get("product_name"), f"{field}.product_name", maximum=120),
            "quantity": require_quantity(entry.get("quantity"), f"{field}.quantity"),
            "unit": require_text(entry.get("unit", "each"), f"{field}.unit", maximum=24).casefold(),
        })
    return result


def require_aware_datetime(value: Any, field: str = "expires_at") -> str | None:
    """Validate an optional ISO-8601 timestamp and require an explicit timezone."""
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError(f"{field} must be an ISO-8601 timestamp") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValidationError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def normalized_key(value: str) -> str:
    """Build a stable key for case- and whitespace-insensitive comparison."""
    return " ".join(value.casefold().split())
