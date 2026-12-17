from typing import Any, Dict, List

# Product fields in an enriched record. Each is a dict holding the match
# result under "matched": a dict when the field matched, None when it did
# not. A record may legitimately omit a field entirely (the poster did not
# mention that product), and a field may legitimately lack "matched" (e.g.
# the matcher was disabled for it) — only the types are structural.
PRODUCT_FIELDS = ("razor", "blade", "brush", "soap")


def validate_enriched_structure(records: List[Dict[str, Any]], source: str = "records") -> None:
    """Validate that enriched records have the expected structure.

    Every record must be a dict; every present product field must be a dict;
    a present ``matched`` value must be a dict or None. Raises ValueError
    naming the record index and field on the first malformed record, so a
    bad month file fails at load time instead of surfacing as an opaque
    AttributeError deep in an aggregator — or, on the annual path, silently
    dropping the whole month.
    """
    if not isinstance(records, list):
        raise ValueError(f"Expected a list of records in {source}")

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(
                f"Malformed record at index {index} in {source}: "
                f"expected a dict, got {type(record).__name__}"
            )
        for field in PRODUCT_FIELDS:
            if field not in record:
                continue
            value = record[field]
            if not isinstance(value, dict):
                raise ValueError(
                    f"Malformed record at index {index} in {source}: "
                    f"field '{field}' must be a dict, got {type(value).__name__}"
                )
            matched = value.get("matched")
            if matched is not None and not isinstance(matched, dict):
                raise ValueError(
                    f"Malformed record at index {index} in {source}: "
                    f"field '{field}.matched' must be a dict or None, "
                    f"got {type(matched).__name__}"
                )


def check_required_fields(records: List[Dict[str, Any]]) -> None:
    """Check that records contain required fields for aggregation."""
    # TODO: implement required field validation
    pass


def validate_data_quality(records: List[Dict[str, Any]]) -> None:
    """Perform comprehensive data quality checks."""
    # TODO: implement data quality validation
    pass
