# GLEAN API Reference

Base path: /api/v1. Responses use JSON. Except for / and /health, requests require an Authorization: Bearer token header. Requests with a body must use Content-Type: application/json.

Configure tokens through the JSON-valued GLEAN_API_TOKENS environment variable. Each mapping value contains a non-empty subject and one role: member, store_manager or admin. Secrets must contain at least 24 characters. Tokens are never returned by the API.

## Grocery lists

- GET /grocery-lists?limit=100&offset=0 returns only the authenticated subject's lists.
- POST /grocery-lists creates a list. Example body: {"title":"Weekly","items":[{"product_name":"Rice","quantity":2,"unit":"kg"}]}.
- GET /grocery-lists/{id} retrieves an owned list.
- POST /grocery-lists/{id}/items adds one item. Example body: {"product_name":"Milk","quantity":1,"unit":"each"}.
- POST /grocery-lists/{id}/archive archives the list.

A numeric If-Match: 3 header can be supplied when adding an item or archiving a list. A mismatch returns 409 Conflict. Quantities must be positive decimal values; an omitted item unit defaults to each.

## Stores and availability

- GET /stores?area=Hazratganj&limit=100 searches active stores.
- POST /stores is store-manager only. Example body: {"name":"Fresh Mart","area":"Hazratganj","currency":"INR"}.
- GET /availability?product_name=rice&area=Hazratganj&currency=INR searches active, unexpired, positive-stock offers.
- POST /availability is store-manager only. It accepts a store identifier, product name, available quantity, unit, unit price and optional category, tags and expiry timestamp.

Only the owner of a registered store can publish offers for it. Price must be non-negative and use at most two decimal places. Expiry timestamps must include a timezone. Currency is inherited from the store.

## Shared orders

- GET /shared-orders?limit=100 lists open shared orders.
- POST /shared-orders creates an order with a title and non-empty item list.
- POST /shared-orders/{id}/join joins an open order with the participant's item list.

Joining again as the same subject replaces that participant's contribution. A closed order cannot be joined; order closing and payment collection are not currently implemented.

## Analytics and substitutions

- POST /analytics/savings compares a basket using an optional area and currency.
- POST /substitutions finds alternative offers using a product category, unit, original product and optional excluded tags.

Basket analysis selects the lowest matching unit price for each item. The reported observed price spread compares the highest and lowest currently matching offer. The service does not infer exchange rates, taxes, delivery charges, stock reservation or final checkout totals. Substitution ranking is deterministic and price-based.

## Audit events

GET /audit-events?limit=100&actor_id=member-1 is administrator only.

Audit records are stored for list creation, item additions, archive actions, store creation, offer publication, shared-order creation/joining and basket comparisons. Metadata is intentionally limited to operational context.

## Error responses

Errors use a JSON object with error and message fields and do not include exception traces.

| HTTP status | Meaning |
|---:|---|
| 400 | Invalid JSON, malformed query value or domain validation failure |
| 401 | Missing or invalid bearer token |
| 403 | Authenticated identity lacks the required role or ownership |
| 404 | Unknown route or resource outside the caller's ownership |
| 409 | Stale entity version or incompatible workflow state |
| 413 | Request body exceeds GLEAN_MAX_REQUEST_BYTES |
| 415 | Non-empty request body is not application/json |
| 503 | Protected routes unavailable because token configuration is missing |
| 500 | Unexpected server failure; internal details are not exposed |

## Pagination and versioning

List endpoints currently use bounded limit and offset query parameters. Limits are capped at 500. This is offset pagination, not a stable cursor protocol. The API version is encoded in the path. Resource versions are numeric and increment after successful updates.
