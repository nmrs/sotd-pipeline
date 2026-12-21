"""Tests for match/run.py process_month."""

import json
import shutil
import warnings
from datetime import datetime
from pathlib import Path

from sotd.match.run import process_month

CATALOG_FILES = (
    "blades.yaml",
    "razors.yaml",
    "soaps.yaml",
    "brushes.yaml",
    "handles.yaml",
    "knots.yaml",
    "brush_scoring_config.yaml",
    "brush_splits.yaml",
)


def test_process_month_matched_at_is_tz_aware_utc(tmp_path):
    """process_month must stamp matched_at as tz-aware UTC, not via deprecated utcnow()."""
    repo_root = Path(__file__).resolve().parents[2]
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    for name in CATALOG_FILES:
        shutil.copy(repo_root / "data" / name, data_dir / name)
    shutil.copytree(repo_root / "data" / "correct_matches", data_dir / "correct_matches")

    (data_dir / "extracted").mkdir()
    extracted = {
        "meta": {"month": "2026-01", "extracted_at": "2026-01-01T00:00:00+00:00"},
        "data": [{"comment_id": "c1", "author": "user1"}],
    }
    with (data_dir / "extracted" / "2026-01.json").open("w") as f:
        json.dump(extracted, f)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", DeprecationWarning)
        result = process_month("2026-01", data_dir)

    assert not [
        w for w in caught if "utcnow" in str(w.message)
    ], "process_month still calls deprecated datetime.utcnow()"

    assert result["status"] == "completed"
    assert result["records_processed"] == 1

    matched_path = data_dir / "matched" / "2026-01.json"
    assert matched_path.exists()
    with matched_path.open("r") as f:
        saved = json.load(f)
    matched_at = saved["metadata"]["matched_at"]
    assert matched_at.endswith("+00:00")
    assert datetime.fromisoformat(matched_at).tzinfo is not None
