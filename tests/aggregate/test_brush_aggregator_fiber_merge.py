"""A brush is one row per fiber; the catalog default fiber goes unlabelled."""

from typing import Any, Dict

from sotd.aggregate.aggregators.brush_specialized.fiber_aggregator import aggregate_fibers
from sotd.aggregate.aggregators.core.brush_aggregator import aggregate_brushes
from sotd.aggregate.aggregators.users.brush_fiber_user_aggregator import (
    aggregate_brush_fiber_users,
)


def _record(author, matched_fiber=None, user_fiber=None, default: Any = "Boar"):
    matched: Dict[str, Any] = {"brand": "Zenith", "model": "MOAR BOAR"}
    if default:
        matched["default_fiber"] = default
    if matched_fiber:
        matched["knot"] = {"fiber": matched_fiber}
    brush: Dict[str, Any] = {"matched": matched}
    if user_fiber:
        brush["enriched"] = {"fiber": user_fiber}
    return {"author": author, "brush": brush}


def _rows(records):
    return [(r["name"], r["shaves"], r["fiber"]) for r in aggregate_brushes(records)]


def test_missing_and_default_fiber_merge_into_one_row():
    rows = _rows([_record("a"), _record("b", "Boar"), _record("a", user_fiber="Boar")])

    assert rows == [("Zenith MOAR BOAR", 3, "Boar")]


def test_user_wording_overrides_and_gets_its_own_labelled_row():
    rows = _rows([_record("a", "Boar"), _record("b", "Boar"), _record("c", "Boar", "Badger")])

    assert rows == [
        ("Zenith MOAR BOAR", 2, "Boar"),
        ("Zenith MOAR BOAR (Badger)", 1, "Badger"),
    ]


def test_label_does_not_depend_on_which_fiber_is_most_used():
    rows = _rows([_record("c", "Boar", "Badger")])

    assert rows == [("Zenith MOAR BOAR (Badger)", 1, "Badger")]


def test_without_a_catalog_default_the_name_is_not_split():
    rows = _rows(
        [
            _record("a", "Boar", default=None),
            _record("b", "Boar", default=None),
            _record("c", "Badger", default=None),
        ]
    )

    assert rows == [("Zenith MOAR BOAR", 3, "Boar")]


def test_fiber_stats_prefer_user_wording():
    records = [_record("a", "Boar", "Badger")]

    assert [r["fiber"] for r in aggregate_fibers(records)] == ["Badger"]
    assert [r["fiber"] for r in aggregate_brush_fiber_users(records)] == ["Badger"]
