import logging
from typing import Any, Dict, List

from .aggregators.brush_specialized import (
    aggregate_fibers,
    aggregate_handle_makers,
    aggregate_knot_makers,
    aggregate_knot_sizes,
)
from .aggregators.core import (
    aggregate_blade_usage_distribution,
    aggregate_blades,
    aggregate_brushes,
    aggregate_mashup_usage_metrics,
    aggregate_razors,
    aggregate_sample_usage_metrics,
    aggregate_soap_sample_brand_scents,
    aggregate_soap_sample_brands,
    aggregate_soaps,
)
from .aggregators.cross_product import (
    aggregate_highest_use_count_per_blade,
    aggregate_razor_blade_combos,
)
from .aggregators.formats import aggregate_razor_formats
from .aggregators.manufacturers import (
    aggregate_blade_manufacturers,
    aggregate_brand_diversity,
    aggregate_razor_manufacturers,
    aggregate_soap_makers,
)
from .aggregators.product_usage import aggregate_product_usage
from .aggregators.razor_specialized import (
    aggregate_blackbird_plates,
    aggregate_christopher_bradley_plates,
    aggregate_game_changer_plates,
    aggregate_straight_grinds,
    aggregate_straight_points,
    aggregate_straight_widths,
    aggregate_super_speed_variants,
)
from .aggregators.user_analysis import aggregate_user_analysis
from .aggregators.users import (
    aggregate_blade_diversity,
    aggregate_brush_diversity,
    aggregate_brush_fiber_users,
    aggregate_razor_diversity,
    aggregate_razor_format_users,
    aggregate_soap_brand_diversity,
    aggregate_soap_brand_scent_diversity,
    aggregate_soap_mashup_users,
    aggregate_soap_sample_users,
    aggregate_user_single_use_soaps,
    aggregate_users,
)
from .utils.metrics import calculate_metadata
from .utils.validation import validate_enriched_structure

logger = logging.getLogger(__name__)


def validate_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate and clean enriched records. Raise ValueError on data quality issues."""
    if not isinstance(records, list):
        raise ValueError("Records must be a list")

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each record must be a dictionary")

        # Check for required fields
        if "author" not in record:
            raise ValueError("Each record must have an 'author' field")

    # Structural check: every present product field must be a dict whose
    # "matched" is a dict or None (a malformed field otherwise reaches the
    # aggregators as an opaque AttributeError). The dict check above runs
    # first so its error message is unchanged.
    validate_enriched_structure(records)

    return records


def normalize_fields(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize fields (case, whitespace, etc.) in records."""
    normalized = []
    for record in records:
        normalized_record = record.copy()

        # Normalize author field
        if "author" in normalized_record and normalized_record["author"] is not None:
            author = normalized_record["author"]
            if isinstance(author, str) and author.strip():
                normalized_record["author"] = author.strip()

        # Normalize product fields
        for product_type in ["razor", "blade", "brush", "soap"]:
            if product_type in normalized_record:
                product = normalized_record[product_type]
                if isinstance(product, dict) and "matched" in product:
                    matched = product["matched"]
                    if matched is not None and isinstance(matched, dict):
                        for key, value in matched.items():
                            if isinstance(value, str) and value.strip():
                                matched[key] = value.strip()

        normalized.append(normalized_record)

    return normalized


def check_data_quality(records: list[dict[str, Any]]) -> None:
    """Perform data quality checks and raise ValueError if issues are found."""
    if not records:
        return

    # Check for reasonable data volume
    if len(records) < 1:
        raise ValueError("No records to process")

    # Check for reasonable number of unique authors
    authors = set()
    for record in records:
        author = record.get("author")
        if author and isinstance(author, str) and author.strip():
            authors.add(author.strip())

    if len(authors) < 1:
        raise ValueError("No valid authors found in records")


def aggregate_all(records: List[Dict[str, Any]], month: str, debug: bool = False) -> Dict[str, Any]:
    """Aggregate all categories from enriched records.

    Args:
        records: List of enriched comment records
        month: Month being processed (YYYY-MM format)
        debug: Whether to show verbose debug output

    Returns:
        Dictionary containing all aggregated data with metadata
    """
    # Validate and normalize records
    try:
        records = validate_records(records)
    except Exception as e:
        if debug:
            logger.debug(f"Record validation failed: {e}")
        raise

    try:
        records = normalize_fields(records)
    except Exception as e:
        if debug:
            logger.debug(f"Field normalization failed: {e}")
        raise

    try:
        check_data_quality(records)
    except Exception as e:
        if debug:
            logger.debug(f"Data quality check failed: {e}")
        raise

    # Generate metadata
    try:
        meta = calculate_metadata(records, month)
    except Exception as e:
        if debug:
            logger.debug(f"Metadata calculation failed: {e}")
        raise

    # Run all aggregators
    aggregated_data = {
        "meta": meta,
        "data": {},
    }

    # Core product aggregations
    try:
        aggregated_data["data"]["razors"] = aggregate_razors(records)
    except Exception as e:
        if debug:
            logger.debug(f"Razor aggregation failed: {e}")
        aggregated_data["data"]["razors"] = []

    try:
        aggregated_data["data"]["blades"] = aggregate_blades(records)
    except Exception as e:
        if debug:
            logger.debug(f"Blade aggregation failed: {e}")
        aggregated_data["data"]["blades"] = []

    try:
        aggregated_data["data"]["blade_usage_distribution"] = aggregate_blade_usage_distribution(
            records
        )
    except Exception as e:
        if debug:
            logger.debug(f"Blade usage distribution aggregation failed: {e}")
        aggregated_data["data"]["blade_usage_distribution"] = []

    try:
        aggregated_data["data"]["brushes"] = aggregate_brushes(records)
    except Exception as e:
        if debug:
            logger.debug(f"Brush aggregation failed: {e}")
        aggregated_data["data"]["brushes"] = []

    try:
        aggregated_data["data"]["soaps"] = aggregate_soaps(records)
    except Exception as e:
        if debug:
            logger.debug(f"Soap aggregation failed: {e}")
        aggregated_data["data"]["soaps"] = []

    # Sample aggregations
    aggregated_data["data"]["soap_sample_brands"] = aggregate_soap_sample_brands(records)
    aggregated_data["data"]["soap_sample_brand_scents"] = aggregate_soap_sample_brand_scents(
        records
    )
    aggregated_data["data"]["sample_usage_metrics"] = aggregate_sample_usage_metrics(records)
    aggregated_data["data"]["mashup_usage_metrics"] = aggregate_mashup_usage_metrics(records)

    # Manufacturer aggregations
    aggregated_data["data"]["razor_manufacturers"] = aggregate_razor_manufacturers(records)
    aggregated_data["data"]["blade_manufacturers"] = aggregate_blade_manufacturers(records)
    aggregated_data["data"]["soap_makers"] = aggregate_soap_makers(records)

    # Brand diversity aggregation (depends on soap_makers and soaps)
    aggregated_data["data"]["brand_diversity"] = aggregate_brand_diversity(
        aggregated_data["data"]["soap_makers"], aggregated_data["data"]["soaps"]
    )

    # Soap diversity aggregations
    aggregated_data["data"]["user_soap_brand_diversity"] = aggregate_soap_brand_diversity(records)
    aggregated_data["data"]["user_soap_brand_scent_diversity"] = (
        aggregate_soap_brand_scent_diversity(records)
    )
    aggregated_data["data"]["user_single_use_soaps"] = aggregate_user_single_use_soaps(records)

    # Format aggregations
    aggregated_data["data"]["razor_formats"] = aggregate_razor_formats(records)

    # Brush specialized aggregations
    aggregated_data["data"]["brush_handle_makers"] = aggregate_handle_makers(records)
    aggregated_data["data"]["brush_knot_makers"] = aggregate_knot_makers(records)
    aggregated_data["data"]["brush_fibers"] = aggregate_fibers(records)
    aggregated_data["data"]["brush_knot_sizes"] = aggregate_knot_sizes(records)

    # Razor specialized aggregations
    aggregated_data["data"]["blackbird_plates"] = aggregate_blackbird_plates(records)
    aggregated_data["data"]["christopher_bradley_plates"] = aggregate_christopher_bradley_plates(
        records
    )
    aggregated_data["data"]["game_changer_plates"] = aggregate_game_changer_plates(records)
    aggregated_data["data"]["super_speed_variants"] = aggregate_super_speed_variants(records)
    aggregated_data["data"]["straight_widths"] = aggregate_straight_widths(records)
    aggregated_data["data"]["straight_grinds"] = aggregate_straight_grinds(records)
    aggregated_data["data"]["straight_points"] = aggregate_straight_points(records)

    # User aggregations
    aggregated_data["data"]["users"] = aggregate_users(records)

    # User diversity aggregations
    aggregated_data["data"]["soap_sample_users"] = aggregate_soap_sample_users(records)
    aggregated_data["data"]["soap_mashup_users"] = aggregate_soap_mashup_users(records)
    aggregated_data["data"]["user_razor_diversity"] = aggregate_razor_diversity(records)
    aggregated_data["data"]["user_blade_diversity"] = aggregate_blade_diversity(records)
    aggregated_data["data"]["user_brush_diversity"] = aggregate_brush_diversity(records)
    aggregated_data["data"]["razor_format_users"] = aggregate_razor_format_users(records)
    aggregated_data["data"]["brush_fiber_users"] = aggregate_brush_fiber_users(records)

    # Cross-product aggregations
    aggregated_data["data"]["razor_blade_combinations"] = aggregate_razor_blade_combos(records)
    aggregated_data["data"]["highest_use_count_per_blade"] = aggregate_highest_use_count_per_blade(
        records
    )

    # Store specialized aggregations for API use (not in main aggregated data)
    # These are saved separately for performance optimization
    aggregated_data["_user_analysis"] = aggregate_user_analysis(records)
    aggregated_data["_product_usage"] = aggregate_product_usage(records)

    return aggregated_data
