"""Tests for the enrich phase runner (sotd/enrich/run.py)."""

import json
from pathlib import Path

import pytest

from sotd.enrich.run import _process_month


def _snapshot_enricher_state():
    """Snapshot the global enricher state.

    Covers everything _process_month can change through setup_enrichers():
    the _enrichers_setup flag, the current override manager, the registry
    contents, and each registered enricher's data-path state (the
    BrushEnricher's CatalogLoader path, the SoapMashupEnricher's soaps
    path) and override manager.
    """
    import sotd.enrich.enrich as enrich_mod
    from sotd.enrich.registry import enricher_registry

    enrichers = enricher_registry.get_all_enrichers()
    return {
        "setup": enrich_mod._enrichers_setup,
        "manager": enrich_mod._current_override_manager,
        "enrichers": enrichers,
        "by_field": {
            field: list(members) for field, members in enricher_registry._enrichers_by_field.items()
        },
        "loader_paths": {
            id(enricher): enricher.catalog_loader.data_path
            for enricher in enrichers
            if getattr(enricher, "catalog_loader", None) is not None
        },
        "soaps_paths": {
            id(enricher): Path(enricher.soaps_path)
            for enricher in enrichers
            if hasattr(enricher, "soaps_path")
        },
        "override_managers": {
            id(enricher): enricher.override_manager
            for enricher in enrichers
            if hasattr(enricher, "override_manager")
        },
    }


def _restore_enricher_state(snapshot):
    """Put the global enricher state back the way _snapshot_enricher_state
    found it: drop enrichers registered during the test, restore the prior
    ones, and re-point their loaders at the pre-test data dir (set_data_path
    drops the caches loaded from tmp_path)."""
    import sotd.enrich.enrich as enrich_mod
    from sotd.enrich.registry import enricher_registry

    enricher_registry._enrichers = list(snapshot["enrichers"])
    enricher_registry._enrichers_by_field = {
        field: list(members) for field, members in snapshot["by_field"].items()
    }
    for enricher in snapshot["enrichers"]:
        loader = getattr(enricher, "catalog_loader", None)
        if loader is not None:
            loader.set_data_path(snapshot["loader_paths"][id(enricher)])
        if hasattr(enricher, "soaps_path"):
            enricher.set_data_path(snapshot["soaps_paths"][id(enricher)].parent)
        if id(enricher) in snapshot["override_managers"]:
            enricher.override_manager = snapshot["override_managers"][id(enricher)]
    enrich_mod._enrichers_setup = snapshot["setup"]
    enrich_mod._current_override_manager = snapshot["manager"]


@pytest.fixture(autouse=True)
def _isolate_global_enricher_state():
    """Save/restore the global enricher registry around each test.

    _process_month registers the global enricher registry and points the
    BrushEnricher's CatalogLoader (and the SoapMashupEnricher's soaps
    catalog) at the test's tmp_path. Without this, the registry stays set
    up after the test with loaders pointed at a tmp dir holding no
    catalogs, and any later test calling setup_enrichers() with no args
    gets empty handle/knot pattern lists — an order-dependent failure
    under pytest-xdist (nmrs review on PR #43).
    """
    snapshot = _snapshot_enricher_state()
    yield
    _restore_enricher_state(snapshot)


# Global enricher state before the first _process_month call in this
# module, recorded by _record_state_before_first_process_month so the
# restore test below can compare the post-module state against it. It
# must run after the _process_month tests (pytest runs tests in
# definition order within a module).
_state_before_first_process_month = {}


def _record_state_before_first_process_month():
    if not _state_before_first_process_month:
        _state_before_first_process_month.update(_snapshot_enricher_state())


def _write_matched_month(base_path, record):
    matched_dir = base_path / "matched"
    matched_dir.mkdir(parents=True, exist_ok=True)
    (matched_dir / "2026-01.json").write_text(
        json.dumps({"meta": {"month": "2026-01"}, "data": [record]})
    )


def _read_saved_record(base_path):
    saved = json.loads((base_path / "enriched" / "2026-01.json").read_text())
    assert len(saved["data"]) == 1
    return saved["data"][0]


def test_process_month_strips_month_stamp_from_saved_records(tmp_path):
    """_month is stamped for override lookups and must not leak into the
    saved enriched file."""
    _record_state_before_first_process_month()
    record = {
        "id": "t1",
        "author": "tester",
        "created_utc": "2026-01-05T12:00:00",
        "razor": {"brand": "Test", "model": "Razor", "original": "Test Razor"},
        "razor_extracted": "Test Razor",
    }
    _write_matched_month(tmp_path, record)

    result = _process_month(2026, 1, tmp_path, debug=False, force=True)

    assert result["status"] == "completed"
    saved = _read_saved_record(tmp_path)
    assert "_month" not in saved
    # Everything else survives unchanged.
    assert saved["id"] == "t1"
    assert saved["razor"]["original"] == "Test Razor"


def test_process_month_override_still_sees_month_during_enrichment(tmp_path):
    """Guard against over-stripping: the _month stamp must still be present
    while enrichers run, so a month-scoped override applies."""
    _record_state_before_first_process_month()
    (tmp_path / "enrichment_overrides.yaml").write_text("""
2026-01:
  m99b8f9:
    brush:
      fiber: "Mixed Badger/Horse"
      knot_size_mm: 28.0
""")
    record = {
        "id": "m99b8f9",
        "_month": "2026-01",
        "brush": {
            "matched": {
                "brand": "Vie-Long",
                "model": "Mixed Badger & Horse",
                "knot": {
                    "brand": "Vie-Long",
                    "model": "Mixed Badger & Horse",
                    "fiber": "Mixed Badger/Horse",
                    "knot_size_mm": 21.0,
                },
            }
        },
        "brush_extracted": "Vielong Mixed Hair BADGER",
    }
    _write_matched_month(tmp_path, record)

    result = _process_month(2026, 1, tmp_path, debug=False, force=True)

    assert result["status"] == "completed"
    saved = _read_saved_record(tmp_path)
    assert "_month" not in saved
    # The month-scoped override fired during enrichment.
    assert saved["brush"]["enriched"]["fiber"] == "Mixed Badger/Horse"
    assert saved["brush"]["enriched"]["knot_size_mm"] == 28.0


def test_enricher_state_restored_after_process_month_tests():
    """nmrs review on PR #43: _process_month must not leak its tmp_path
    registry into later tests. Runs after the _process_month tests above
    and asserts the global enricher state is exactly what it was before
    the first of them."""
    import sotd.enrich.enrich as enrich_mod
    from sotd.enrich.registry import enricher_registry

    assert _state_before_first_process_month, "the _process_month tests must run before this test"
    before = _state_before_first_process_month
    assert enrich_mod._enrichers_setup is before["setup"]
    assert enrich_mod._current_override_manager is before["manager"]
    assert enricher_registry.get_all_enrichers() == before["enrichers"]
    current_by_field = {
        field: list(members) for field, members in enricher_registry._enrichers_by_field.items()
    }
    assert current_by_field == before["by_field"]
    for enricher in before["enrichers"]:
        loader = getattr(enricher, "catalog_loader", None)
        if loader is not None:
            assert loader.data_path == before["loader_paths"][id(enricher)]
        if hasattr(enricher, "soaps_path"):
            assert Path(enricher.soaps_path) == before["soaps_paths"][id(enricher)]
