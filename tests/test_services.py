from datetime import datetime, timedelta, timezone

import pytest

from glean_grocery_list_exchange_and_availability_network.errors import (
    AuthorizationError, ConflictError,
)
from glean_grocery_list_exchange_and_availability_network.repository import SQLiteRepository
from glean_grocery_list_exchange_and_availability_network.service import GleanService


def setup_service():
    repository = SQLiteRepository()
    return GleanService(repository), repository


def test_grocery_lists_are_owner_scoped_and_audited():
    service, repository = setup_service()
    created = service.create_grocery_list(
        "alice", "Weekly", [{"product_name": "Rice", "quantity": 2, "unit": "kg"}]
    )
    assert created["status"] == "active"
    assert len(service.list_grocery_lists("alice")) == 1
    assert service.list_grocery_lists("bob") == []
    updated = service.add_grocery_item("alice", created["id"], {"product_name": "Milk", "quantity": 1})
    assert len(updated["items"]) == 2
    assert repository.list_audit_events(actor_id="alice")


def test_store_ownership_availability_and_basket_comparison():
    service, _ = setup_service()
    first = service.create_store("merchant-a", "Fresh Mart", "Hazratganj")
    second = service.create_store("merchant-b", "Daily Needs", "Hazratganj")
    service.publish_offer("merchant-a", first["id"], "Rice", 20, "kg", "60")
    service.publish_offer("merchant-b", second["id"], "Rice", 10, "kg", "55")
    with pytest.raises(AuthorizationError):
        service.publish_offer("intruder", first["id"], "Rice", 10, "kg", "50")

    comparison = service.compare_basket(
        "alice", [{"product_name": "Rice", "quantity": 2, "unit": "kg"}], area="Hazratganj"
    )
    assert comparison["estimated_total"] == "110.00"
    assert comparison["potential_savings_vs_highest_observed_offer"] == "10.00"
    assert comparison["lines"][0]["best_offer"]["store"]["name"] == "Daily Needs"


def test_expired_offers_and_substitution_matching():
    service, _ = setup_service()
    store = service.create_store("merchant", "Green Basket", "Gomti Nagar")
    expired_at = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    service.publish_offer("merchant", store["id"], "Expired Beans", 5, "kg", "90",
                          category="pulses", expires_at=expired_at)
    service.publish_offer("merchant", store["id"], "Red Lentils", 5, "kg", "90",
                          category="pulses", tags=["vegan"])
    service.publish_offer("merchant", store["id"], "Yellow Lentils", 5, "kg", "85",
                          category="pulses", tags=["vegan", "gluten-free"])
    offers = service.search_offers(area="Gomti Nagar")
    assert {offer["product_name"] for offer in offers} == {"Red Lentils", "Yellow Lentils"}
    allowed = service.suggest_substitutions(
        "alice", category="pulses", unit="kg", original_product="Red Lentils",
        area="Gomti Nagar",
    )
    assert allowed[0]["product_name"] == "Yellow Lentils"
    excluded = service.suggest_substitutions(
        "alice", category="pulses", unit="kg", original_product="Red Lentils",
        excluded_tags=["gluten-free"], area="Gomti Nagar",
    )
    assert excluded == []


def test_shared_order_membership_and_version_conflict():
    service, _ = setup_service()
    order = service.create_shared_order(
        "alice", "Apartment bulk order", [{"product_name": "Oil", "quantity": 2, "unit": "l"}]
    )
    joined = service.join_shared_order(
        "bob", order["id"], [{"product_name": "Rice", "quantity": 5, "unit": "kg"}]
    )
    assert len(joined["participants"]) == 2
    assert len(service.list_shared_orders()) == 1
    with pytest.raises(ConflictError):
        service.repository.update_entity(
            "shared_order", order["id"], "alice", order, expected_version=1
        )


def test_savings_does_not_mix_currency_without_conversion():
    service, _ = setup_service()
    store = service.create_store("merchant", "Shop", "Aliganj", currency="USD")
    service.publish_offer("merchant", store["id"], "Beans", 10, "kg", "2.50")
    result = service.compare_basket(
        "alice", [{"product_name": "Beans", "quantity": 1, "unit": "kg"}], currency="INR"
    )
    assert result["unavailable_items"] == 1
