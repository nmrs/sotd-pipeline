"""The fiber a shave was made with."""

from typing import Any, Dict

from .field_validation import get_field_value


def effective_fiber(brush: Dict[str, Any]) -> str:
    """Return the enriched fiber (user wording wins there), else the matched one."""
    matched = brush.get("matched") or {}
    return (
        get_field_value(brush.get("enriched") or {}, "fiber")
        or get_field_value(matched.get("knot") or {}, "fiber")
        or get_field_value(matched, "fiber")
    )
