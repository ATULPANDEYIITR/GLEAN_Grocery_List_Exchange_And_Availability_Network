"""GLEAN application services and the backward-compatible generic service."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from .errors import AuthorizationError, ConflictError
from .repository import SQLiteRepository
from .validation import (
    normalized_key,
    optional_text,
    require_aware_datetime,
    require_currency,
    require_items,
    require_money,
    require_quantity,
    require_tags,
    require_text,
    utc_now,
)


class ProjectService:
    """Backward-compatible in-memory service retained for existing consumers."""

    def __init__(self):
        self._records = {}

    def create(self, payload):
        from .models import ProjectRecord

        record = ProjectRecord(data=dict(payload))
        self._records[record.id] = record
        return {"id": record.id, **record.data}

    def get(self, record_id):
        record = self._records.get(record_id)
        if record is None:
            raise KeyError(f"Record not found: {record_id}")
        return {"id": record.id, **record.data}

    def list(self):
        return [{"id": record.id, **record.data} for record in self._records.values()]


class GleanService:
    """Use-case layer for lists, stores, availability, group orders and analytics."""

    def __init__(self, repository: SQLiteRepository | None = None) -> None:
        self.repository = repository or SQLiteRepository(":memory:")

    @staticmethod
    def _public(entity: dict[str, Any]) -> dict[str, Any]:
        return {**entity["data"], "id": entity["id"], "owner_id": entity["owner_id"],
                "version": entity["version"], "created_at": entity["created_at"],
                "updated_at": entity["updated_at"]}

    def _audit(self, actor_id: str, action: str, kind: str, entity_id: str,
               metadata: dict[str, Any] | None = None) -> None:
        self.repository.append_audit_event(actor_id, action, kind, entity_id, metadata)

    def create_grocery_list(
        self, owner_id: str, title: str, items: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        owner = require_text(owner_id, "owner_id", maximum=120)
        data = {"title": require_text(title, "title", maximum=120),
                "items": require_items(items or []), "status": "active"}
        entity = self.repository.create_entity("grocery_list", owner, data)
        self._audit(owner, "grocery_list.created", "grocery_list", entity["id"])
        return self._public(entity)

    def list_grocery_lists(self, owner_id: str, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        owner = require_text(owner_id, "owner_id", maximum=120)
        return [self._public(row) for row in self.repository.list_entities(
            "grocery_list", owner_id=owner, limit=limit, offset=offset
        )]

    def get_grocery_list(self, owner_id: str, list_id: str) -> dict[str, Any]:
        return self._public(self.repository.get_entity(
            "grocery_list", require_text(list_id, "list_id", maximum=120),
            owner_id=require_text(owner_id, "owner_id", maximum=120),
        ))

    def add_grocery_item(
        self, owner_id: str, list_id: str, item: dict[str, Any], *, expected_version: int | None = None
    ) -> dict[str, Any]:
        current = self.repository.get_entity("grocery_list", list_id, owner_id=owner_id)
        data = dict(current["data"])
        data["items"] = list(data["items"]) + require_items([item], allow_empty=False)
        updated = self.repository.update_entity(
            "grocery_list", list_id, owner_id, data,
            expected_version=expected_version if expected_version is not None else current["version"],
        )
        self._audit(owner_id, "grocery_list.item_added", "grocery_list", list_id)
        return self._public(updated)

    def archive_grocery_list(
        self, owner_id: str, list_id: str, *, expected_version: int | None = None
    ) -> dict[str, Any]:
        current = self.repository.get_entity("grocery_list", list_id, owner_id=owner_id)
        data = dict(current["data"])
        data["status"] = "archived"
        updated = self.repository.update_entity(
            "grocery_list", list_id, owner_id, data,
            expected_version=expected_version if expected_version is not None else current["version"],
        )
        self._audit(owner_id, "grocery_list.archived", "grocery_list", list_id)
        return self._public(updated)

    def create_store(self, owner_id: str, name: str, area: str, currency: str = "INR") -> dict[str, Any]:
        owner = require_text(owner_id, "owner_id", maximum=120)
        data = {"name": require_text(name, "name", maximum=120),
                "area": require_text(area, "area", maximum=120),
                "currency": require_currency(currency), "status": "active"}
        entity = self.repository.create_entity("store", owner, data)
        self._audit(owner, "store.created", "store", entity["id"])
        return self._public(entity)

    def list_stores(self, *, area: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        normalized_area = normalized_key(area) if area else None
        rows = self.repository.list_entities("store", limit=limit)
        return [self._public(row) for row in rows
                if row["data"].get("status") == "active"
                and (normalized_area is None or normalized_area in normalized_key(row["data"]["area"]))]

    def publish_offer(
        self, actor_id: str, store_id: str, product_name: str, quantity_available: Any,
        unit: str, unit_price: Any, *, category: str | None = None,
        tags: list[str] | None = None, expires_at: str | None = None,
    ) -> dict[str, Any]:
        actor = require_text(actor_id, "actor_id", maximum=120)
        store = self.repository.get_entity("store", store_id)
        if store["owner_id"] != actor:
            raise AuthorizationError("only the store owner can publish availability")
        data = {
            "store_id": store_id,
            "product_name": require_text(product_name, "product_name", maximum=120),
            "quantity_available": require_quantity(quantity_available, "quantity_available"),
            "unit": require_text(unit, "unit", maximum=24).casefold(),
            "unit_price": require_money(unit_price),
            "currency": store["data"]["currency"],
            "category": optional_text(category, "category", maximum=80),
            "tags": require_tags(tags),
            "expires_at": require_aware_datetime(expires_at),
        }
        entity = self.repository.create_entity("availability", actor, data)
        self._audit(actor, "availability.published", "availability", entity["id"],
                    {"store_id": store_id})
        return self._public(entity)

    def search_offers(
        self, *, product_name: str | None = None, area: str | None = None,
        store_id: str | None = None, currency: str | None = None, limit: int = 100,
    ) -> list[dict[str, Any]]:
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            from .errors import ValidationError
            raise ValidationError("limit must be an integer between 1 and 500")
        product_key = normalized_key(product_name) if product_name else None
        area_key = normalized_key(area) if area else None
        currency_code = require_currency(currency) if currency else None
        now = utc_now()
        stores = {row["id"]: self._public(row) for row in self.repository.list_entities("store", limit=500)}
        results: list[dict[str, Any]] = []
        for row in self.repository.list_entities("availability", limit=500):
            offer = self._public(row)
            store = stores.get(offer["store_id"])
            if not store or store["status"] != "active":
                continue
            expiry = offer.get("expires_at")
            if expiry and expiry <= now:
                continue
            if Decimal(offer["quantity_available"]) <= 0:
                continue
            if product_key and product_key not in normalized_key(offer["product_name"]):
                continue
            if area_key and area_key not in normalized_key(store["area"]):
                continue
            if store_id and offer["store_id"] != store_id:
                continue
            if currency_code and offer["currency"] != currency_code:
                continue
            results.append({**offer, "store": store})
            if len(results) >= limit:
                break
        return results

    def create_shared_order(
        self, owner_id: str, title: str, items: list[dict[str, Any]]
    ) -> dict[str, Any]:
        owner = require_text(owner_id, "owner_id", maximum=120)
        normalized_items = require_items(items, allow_empty=False)
        data = {"title": require_text(title, "title", maximum=120),
                "items": normalized_items, "status": "open",
                "participants": [{"actor_id": owner, "items": normalized_items, "joined_at": utc_now()}]}
        entity = self.repository.create_entity("shared_order", owner, data)
        self._audit(owner, "shared_order.created", "shared_order", entity["id"])
        return self._public(entity)

    def list_shared_orders(self, *, limit: int = 100) -> list[dict[str, Any]]:
        return [self._public(row) for row in self.repository.list_entities("shared_order", limit=limit)
                if row["data"].get("status") == "open"]

    def join_shared_order(
        self, actor_id: str, order_id: str, items: list[dict[str, Any]]
    ) -> dict[str, Any]:
        actor = require_text(actor_id, "actor_id", maximum=120)
        current = self.repository.get_entity("shared_order", order_id)
        data = dict(current["data"])
        if data["status"] != "open":
            raise ConflictError("shared order is no longer accepting participants")
        normalized_items = require_items(items, allow_empty=False)
        participants = list(data["participants"])
        existing = next((person for person in participants if person["actor_id"] == actor), None)
        participant = {"actor_id": actor, "items": normalized_items, "joined_at": utc_now()}
        if existing:
            participants[participants.index(existing)] = participant
        else:
            participants.append(participant)
        data["participants"] = participants
        updated = self.repository.update_entity(
            "shared_order", order_id, current["owner_id"], data,
            expected_version=current["version"],
        )
        self._audit(actor, "shared_order.joined", "shared_order", order_id)
        return self._public(updated)

    def compare_basket(
        self, actor_id: str, items: list[dict[str, Any]], *,
        area: str | None = None, currency: str = "INR",
    ) -> dict[str, Any]:
        actor = require_text(actor_id, "actor_id", maximum=120)
        currency_code = require_currency(currency)
        requested = require_items(items, allow_empty=False)
        lines: list[dict[str, Any]] = []
        totals = Decimal("0.00")
        potential_savings = Decimal("0.00")
        for item in requested:
            offers = [offer for offer in self.search_offers(
                product_name=item["product_name"], area=area, currency=currency_code, limit=500
            ) if offer["unit"] == item["unit"]]
            offers.sort(key=lambda offer: (Decimal(offer["unit_price"]), offer["store"]["name"].casefold()))
            if not offers:
                lines.append({"product_name": item["product_name"], "quantity": item["quantity"],
                              "unit": item["unit"], "status": "unavailable", "offers_found": 0})
                continue
            quantity = Decimal(item["quantity"])
            cheapest = Decimal(offers[0]["unit_price"])
            highest = Decimal(offers[-1]["unit_price"])
            line_total = cheapest * quantity
            line_savings = (highest - cheapest) * quantity
            totals += line_total
            potential_savings += line_savings
            lines.append({
                "product_name": item["product_name"], "quantity": item["quantity"],
                "unit": item["unit"], "status": "available", "offers_found": len(offers),
                "best_offer": offers[0], "estimated_line_total": format(line_total.quantize(Decimal("0.01")), "f"),
                "observed_price_spread": format(line_savings.quantize(Decimal("0.01")), "f"),
            })
        self._audit(actor, "analytics.basket_compared", "analytics", actor,
                    {"item_count": len(requested), "currency": currency_code})
        return {"currency": currency_code, "lines": lines,
                "estimated_total": format(totals.quantize(Decimal("0.01")), "f"),
                "potential_savings_vs_highest_observed_offer":
                    format(potential_savings.quantize(Decimal("0.01")), "f"),
                "unavailable_items": sum(line["status"] == "unavailable" for line in lines)}

    def suggest_substitutions(
        self, actor_id: str, *, category: str, unit: str, original_product: str,
        excluded_tags: list[str] | None = None, area: str | None = None,
        currency: str = "INR", limit: int = 10,
    ) -> list[dict[str, Any]]:
        require_text(actor_id, "actor_id", maximum=120)
        category_key = normalized_key(require_text(category, "category", maximum=80))
        original_key = normalized_key(require_text(original_product, "original_product", maximum=120))
        unit_key = require_text(unit, "unit", maximum=24).casefold()
        excluded = set(require_tags(excluded_tags, "excluded_tags"))
        results = []
        for offer in self.search_offers(area=area, currency=currency, limit=500):
            if normalized_key(offer.get("category") or "") != category_key:
                continue
            if normalized_key(offer["product_name"]) == original_key or offer["unit"] != unit_key:
                continue
            if excluded.intersection(offer["tags"]):
                continue
            results.append(offer)
        results.sort(key=lambda offer: (Decimal(offer["unit_price"]), offer["product_name"].casefold()))
        if not isinstance(limit, int) or isinstance(limit, bool):
            from .errors import ValidationError
            raise ValidationError("limit must be an integer")
        return results[:max(1, min(limit, 50))]

    def list_audit_events(self, *, actor_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        return self.repository.list_audit_events(actor_id=actor_id, limit=limit)
