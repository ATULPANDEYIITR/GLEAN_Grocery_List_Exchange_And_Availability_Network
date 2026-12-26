"""substitution_matching module for GLEAN_Grocery_List_Exchange_And_Availability_Network.

Project purpose: Helps neighbours coordinate grocery purchases, compare local shop availability and share bulk-buying opportunities without requiring a large marketplace.

This module is an extension point for the domain capability represented by
its filename. Keep business rules here and expose stable functions to the
service layer. Validate inputs at module boundaries.
"""
from __future__ import annotations

def validate_payload(payload: dict) -> dict:
    """Return a defensive copy of a non-empty mapping."""
    if not isinstance(payload, dict) or not payload:
        raise ValueError("payload must be a non-empty dictionary")
    return dict(payload)

def health_check() -> dict:
    """Return a minimal status response."""
    return {"module": "substitution_matching", "status": "ok"}
