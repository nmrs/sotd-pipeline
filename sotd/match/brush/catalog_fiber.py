"""Catalog default fiber for a matched brush."""

from typing import Any, Dict, Optional

_FIBER_MODELS = ("Synthetic", "Badger", "Boar", "Horse", "Mixed Badger/Boar")


def default_fiber(brand: str, model: str, brushes: dict, knots: dict) -> Optional[str]:
    """Return the fiber the catalogs give this brush, most specific entry first."""
    known_brand = (brushes.get("known_brushes") or {}).get(brand) or {}
    for entry in (
        known_brand.get(model),
        ((brushes.get("known_knot_based_brushes") or {}).get(brand) or {}).get(model),
    ):
        if isinstance(entry, dict):
            fiber = (entry.get("knot") or {}).get("fiber") or entry.get("fiber")
            if fiber:
                return fiber

    # "Maggard Badger": the model is the fiber, whatever the brand usually uses
    if model in _FIBER_MODELS:
        return model

    fiber = known_brand.get("fiber") or ((brushes.get("other_brushes") or {}).get(brand) or {}).get(
        "default"
    )
    if fiber:
        return fiber

    knot_brand = (knots.get("known_knots") or {}).get(brand) or {}
    return (knot_brand.get(model) or {}).get("fiber") or knot_brand.get("fiber")


def apply_default_fiber(matched: Dict[str, Any], brushes: dict, knots: dict) -> None:
    """Record the catalog default on a matched brush, filling a missing fiber with it.

    A fiber already on the match (from the user's wording or the catalog) is kept;
    ``default_fiber`` lets aggregation tell when it differs from the catalog's.
    """
    brand, model = matched.get("brand"), matched.get("model")
    if not brand or not model:
        return
    fiber = default_fiber(brand, model, brushes, knots)
    if not fiber:
        return
    matched["default_fiber"] = fiber

    knot = matched.get("knot")
    if isinstance(knot, dict):
        knot["fiber"] = knot.get("fiber") or matched.get("fiber") or fiber
    else:
        matched["fiber"] = matched.get("fiber") or fiber
