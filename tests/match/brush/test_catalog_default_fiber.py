"""Matched brushes carry the catalog's default fiber."""

from sotd.match.brush.catalog_fiber import apply_default_fiber

CATALOG = {
    "known_brushes": {
        "Semogue": {"fiber": "Boar", "SOC": {}},
        "Zenith": {"MOAR BOAR": {"knot": {"fiber": "Boar"}}},
    },
    "known_knot_based_brushes": {"AP Shave Co": {"G5C": {"fiber": "Synthetic"}}},
    "other_brushes": {"Maggard": {"default": "Synthetic"}, "Yaqi": {"default": "Synthetic"}},
}


def _apply(matched):
    apply_default_fiber(matched, CATALOG, {})
    return matched


def test_brand_level_fiber_is_inherited():
    matched = _apply({"brand": "Semogue", "model": "SOC"})

    assert matched["fiber"] == matched["default_fiber"] == "Boar"


def test_nested_knot_fiber_and_knot_based_entries():
    assert _apply({"brand": "Zenith", "model": "MOAR BOAR"})["default_fiber"] == "Boar"
    assert _apply({"brand": "AP Shave Co", "model": "G5C"})["default_fiber"] == "Synthetic"


def test_fiber_named_model_beats_brand_default():
    matched = _apply({"brand": "Maggard", "model": "Badger", "knot": {"fiber": None}})

    assert matched["knot"]["fiber"] == matched["default_fiber"] == "Badger"


def test_other_brush_brand_default():
    assert _apply({"brand": "Yaqi", "model": "Sagrada"})["fiber"] == "Synthetic"


def test_recorded_fiber_is_kept():
    matched = _apply({"brand": "Semogue", "model": "SOC", "knot": {"fiber": "Badger"}})

    assert matched["knot"]["fiber"] == "Badger"
    assert matched["default_fiber"] == "Boar"


def test_unknown_brush_and_composite_are_untouched():
    assert _apply({"brand": "Homemade", "model": "Unspecified"}) == {
        "brand": "Homemade",
        "model": "Unspecified",
    }
    assert _apply({"brand": None, "model": None}) == {"brand": None, "model": None}
