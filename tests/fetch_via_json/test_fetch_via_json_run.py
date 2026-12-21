"""Tests for fetch_via_json/run.py _process_month."""

import argparse
import json
import warnings
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from sotd.fetch_via_json.run import _process_month


def _make_args(tmp_path: Path) -> argparse.Namespace:
    args = argparse.Namespace()
    args.data_dir = str(tmp_path)
    args.debug = False
    args.force = False
    args.verbose = False
    args.skip_unchanged = False
    args.parallel_comments = False
    args.max_workers = 1
    return args


@patch("sotd.fetch_via_json.run.get_reddit_cookies", return_value={})
@patch("sotd.fetch_via_json.run.get_reddit_session", return_value=Mock())
@patch("sotd.fetch_via_json.run.search_threads_json")
@patch("sotd.fetch_via_json.run.fetch_comments_for_threads_json")
def test_process_month_extracted_at_is_tz_aware_utc(
    mock_fetch_comments,
    mock_search,
    _mock_session,
    _mock_cookies,
    tmp_path,
):
    """_process_month must stamp extracted_at as tz-aware UTC, not via deprecated utcnow()."""
    mock_search.return_value = [
        {
            "id": "thread1",
            "title": "SOTD Thread May 01, 2025",
            "url": "https://www.reddit.com/r/wetshaving/comments/thread1/",
            "author": "test_user",
            "created_utc": "2025-05-01T12:00:00+00:00",
            "num_comments": 1,
        },
    ]
    mock_fetch_comments.return_value = [
        {
            "id": "c1",
            "thread_id": "thread1",
            "thread_title": "SOTD Thread May 01, 2025",
            "url": "https://www.reddit.com/r/wetshaving/comments/thread1/comment/c1/",
            "author": "test_user",
            "created_utc": "2025-05-01T12:05:00+00:00",
            "body": "Great shave",
        },
    ]

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", DeprecationWarning)
        result = _process_month(2025, 5, _make_args(tmp_path))

    assert not [
        w for w in caught if "utcnow" in str(w.message)
    ], "_process_month still calls deprecated datetime.utcnow()"

    assert result["threads"] == 1
    assert result["comments"] == 1

    threads_path = tmp_path / "threads" / "2025-05.json"
    assert threads_path.exists()
    with threads_path.open("r") as f:
        saved = json.load(f)
    extracted_at = saved["meta"]["extracted_at"]
    assert extracted_at.endswith("+00:00")
    assert datetime.fromisoformat(extracted_at).tzinfo is not None
