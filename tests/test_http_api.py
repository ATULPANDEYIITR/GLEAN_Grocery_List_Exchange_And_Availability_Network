import io
import json

from glean_grocery_list_exchange_and_availability_network.http_api import create_app
from glean_grocery_list_exchange_and_availability_network.repository import SQLiteRepository
from glean_grocery_list_exchange_and_availability_network.service import GleanService

TOKENS = {
    "member-token-012345678901234567890": {"subject": "member-1", "role": "member"},
    "manager-token-012345678901234567890": {"subject": "merchant-1", "role": "store_manager"},
    "admin-token-012345678901234567890": {"subject": "admin-1", "role": "admin"},
}


def request(app, path, method="GET", payload=None, token=None, content_type="application/json", headers=None):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": content_type,
        "wsgi.input": io.BytesIO(body),
    }
    if token:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    for key, value in (headers or {}).items():
        environ[key] = value
    captured = {}
    response = b"".join(app(environ, lambda status, response_headers: captured.update(
        status=status, headers=dict(response_headers)
    )))
    return int(captured["status"].split()[0]), json.loads(response), captured["headers"]


def build_app(max_bytes=1_048_576):
    service = GleanService(SQLiteRepository())
    app = create_app(service, tokens=TOKENS)
    app.max_request_bytes = max_bytes
    return app


def test_health_is_public_and_protected_routes_require_authentication():
    app = build_app()
    assert request(app, "/health")[0] == 200
    assert request(app, "/api/v1/grocery-lists")[0] == 401
    assert request(app, "/api/v1/grocery-lists", token="invalid")[0] == 401


def test_grocery_list_lifecycle_and_owner_isolation():
    app = build_app()
    status, created, headers = request(
        app, "/api/v1/grocery-lists", "POST",
        {"title": "Weekly", "items": [{"product_name": "Rice", "quantity": 2, "unit": "kg"}]},
        TOKENS_KEY := "member-token-012345678901234567890",
    )
    assert status == 201
    assert headers["Cache-Control"] == "no-store"
    identifier = created["data"]["id"]
    assert request(app, f"/api/v1/grocery-lists/{identifier}", token=TOKENS_KEY)[0] == 200
    assert request(app, f"/api/v1/grocery-lists/{identifier}", token="manager-token-012345678901234567890")[0] == 404
    status, updated, _ = request(
        app, f"/api/v1/grocery-lists/{identifier}/items", "POST",
        {"product_name": "Milk", "quantity": 1}, TOKENS_KEY, headers={"HTTP_IF_MATCH": '"1"'},
    )
    assert status == 200
    assert len(updated["data"]["items"]) == 2


def test_store_manager_role_and_savings_api():
    app = build_app()
    member_token = "member-token-012345678901234567890"
    manager_token = "manager-token-012345678901234567890"
    assert request(app, "/api/v1/stores", "POST", {"name": "Shop", "area": "A"},
                   member_token)[0] == 403
    status, store, _ = request(app, "/api/v1/stores", "POST",
                               {"name": "Shop", "area": "A"}, manager_token)
    assert status == 201
    request(app, "/api/v1/availability", "POST", {
        "store_id": store["data"]["id"], "product_name": "Rice",
        "quantity_available": 10, "unit": "kg", "unit_price": "50",
    }, manager_token)
    status, result, _ = request(app, "/api/v1/analytics/savings", "POST", {
        "items": [{"product_name": "Rice", "quantity": 2, "unit": "kg"}],
    }, member_token)
    assert status == 200
    assert result["data"]["estimated_total"] == "100.00"


def test_request_size_and_media_type_limits():
    app = build_app(max_bytes=1024)
    token = "member-token-012345678901234567890"
    assert request(app, "/api/v1/grocery-lists", "POST",
                   {"title": "x" * 2000}, token)[0] == 413
    assert request(app, "/api/v1/grocery-lists", "POST",
                   {"title": "List"}, token, content_type="text/plain")[0] == 415


def test_admin_only_audit_endpoint():
    app = build_app()
    assert request(app, "/api/v1/audit-events", token="member-token-012345678901234567890")[0] == 403
    assert request(app, "/api/v1/audit-events", token="admin-token-012345678901234567890")[0] == 200
