from collections import Counter, defaultdict
from typing import Any, Dict, List

import pandas as pd

from ...utils.brush_fiber import effective_fiber
from ...utils.field_validation import get_field_value, has_required_fields
from ..base_aggregator import BaseAggregator


class BrushAggregator(BaseAggregator):
    """Aggregator for brush data from enriched records."""

    @property
    def IDENTIFIER_FIELDS(self) -> List[str]:
        """Fields used for matching/grouping."""
        return ["name"]

    @property
    def METRIC_FIELDS(self) -> List[str]:
        """Calculated/metric fields."""
        return ["shaves", "unique_users"]

    @property
    def RANKING_FIELDS(self) -> List[str]:
        """Fields used for sorting/ranking."""
        return ["shaves", "unique_users"]

    def _extract_data(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Extract brush data from records for aggregation.

        Args:
            records: List of enriched comment records

        Returns:
            List of dictionaries with extracted brush data fields
        """
        brush_data = []
        for record in records:
            brush = record.get("brush") or {}
            matched = brush.get("matched", {})

            # Skip if no matched brush data or missing required fields
            # Note: Empty strings are valid values, only None is invalid
            if not matched or not has_required_fields(matched, "brand", "model"):
                continue

            brand = get_field_value(matched, "brand")
            model = get_field_value(matched, "model")
            default = get_field_value(matched, "default_fiber")
            fiber = effective_fiber(brush) or default
            author = get_field_value(record, "author")

            if brand and author:  # model and fiber can be empty strings, which is valid
                differs = fiber and default and fiber.lower() != default.lower()
                brush_data.append(
                    {
                        "brand": brand,
                        "model": model,
                        "fiber": fiber,
                        "variant": fiber if differs else "",
                        "author": author,
                    }
                )

        return brush_data

    def _create_composite_name(self, df: pd.DataFrame) -> pd.Series:
        """Create composite name from brand, model and any non-default fiber.

        Args:
            df: DataFrame with extracted brush data

        Returns:
            Series with composite names in "Brand Model" or "Brand Model (Fiber)" format
        """
        # Handle None values by converting to empty strings and concatenate properly
        brand = df["brand"].fillna("")
        model = df["model"].fillna("")
        # Use pandas string concatenation to avoid Series ambiguity
        label = df["variant"].map(lambda v: f" ({v})" if v else "")
        return brand.astype(str) + " " + model.astype(str) + label

    def _group_and_aggregate(self, df: pd.DataFrame) -> pd.DataFrame:
        """Group by brush name, then record each row's usual fiber.

        A fiber differing from the catalog default is already part of the name.
        Brushes with no catalog default are not split by fiber.

        Args:
            df: DataFrame with extracted brush data and composite name

        Returns:
            DataFrame with one row per brush name
        """
        grouped = super()._group_and_aggregate(df)
        known = df[df["fiber"].fillna("").astype(bool)]
        counts: Dict[str, Counter] = defaultdict(Counter)
        for name, fiber in zip(known["name"], known["fiber"]):
            counts[name][fiber] += 1
        fibers = {name: c.most_common(1)[0][0] for name, c in counts.items()}
        grouped["fiber"] = [fibers.get(name, "") for name in grouped["name"]]
        return grouped


# Legacy function interface for backward compatibility
def aggregate_brushes(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Aggregate brush data from enriched records.

    Returns a list of brush aggregations sorted by shaves desc, unique_users desc.
    Each item includes position field for delta calculations.

    Args:
        records: List of enriched comment records

    Returns:
        List of brush aggregations with position, name, shaves, and unique_users fields
    """
    aggregator = BrushAggregator()
    return aggregator.aggregate(records)
