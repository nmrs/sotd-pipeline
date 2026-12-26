from typing import Any, Dict, List

import pandas as pd

from ...utils.brush_fiber import effective_fiber
from ..base_aggregator import BaseAggregator


class FiberAggregator(BaseAggregator):
    """Aggregator for brush fiber data from enriched records."""

    @property
    def IDENTIFIER_FIELDS(self) -> List[str]:
        """Fields used for matching/grouping."""
        return ["fiber"]

    @property
    def METRIC_FIELDS(self) -> List[str]:
        """Calculated/metric fields."""
        return ["shaves", "unique_users"]

    @property
    def RANKING_FIELDS(self) -> List[str]:
        """Fields used for sorting/ranking."""
        return ["shaves", "unique_users"]

    def _extract_data(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Extract fiber data from records."""
        fiber_data = []
        for record in records:
            brush = record.get("brush")

            # Skip if no brush data or brush is None
            if not brush:
                continue

            fiber = effective_fiber(brush)

            # Skip if no fiber data
            if not fiber:
                continue

            author = record.get("author", "").strip()

            if fiber and author:
                fiber_data.append({"fiber": fiber, "author": author})

        return fiber_data

    def _create_composite_name(self, df: pd.DataFrame) -> pd.Series:
        """Create composite name from fiber data."""
        # Ensure we get a Series, not DataFrame
        fiber_series: pd.Series = df["fiber"]  # type: ignore
        return fiber_series

    def _get_group_columns(self, df: pd.DataFrame) -> List[str]:
        """Get columns to use for grouping."""
        return ["fiber"]


# Legacy function interface for backward compatibility
def aggregate_fibers(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Legacy function interface for backward compatibility."""
    aggregator = FiberAggregator()
    return aggregator.aggregate(records)
