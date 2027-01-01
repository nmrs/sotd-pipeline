"""Regression tests for survey #29(d): tz-aware fromtimestamp in JSON parsers."""

import warnings

from sotd.fetch_via_json.comments import parse_comment_from_json
from sotd.fetch_via_json.parser import parse_thread_from_json


def test_parse_thread_created_utc_tz_aware_no_deprecation():
    """parse_thread_from_json emits no DeprecationWarning and keeps the ISO output."""
    payload = {
        "data": {
            "id": "t1",
            "title": "SOTD",
            "author": "a",
            "created_utc": 1700000000.0,
            "num_comments": 1,
            "permalink": "/r/wetshaving/comments/t1/",
            "link_flair_text": "SOTD",
        }
    }

    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        result = parse_thread_from_json(payload)

    assert result is not None
    assert result["created_utc"] == "2023-11-14T22:13:20Z"


def test_parse_comment_created_utc_tz_aware_no_deprecation():
    """parse_comment_from_json emits no DeprecationWarning and keeps the ISO output."""
    payload = {
        "data": {
            "id": "c1",
            "author": "a",
            "created_utc": 1700000000.0,
            "body": "x",
            "permalink": "/r/wetshaving/comments/t1/c1/",
        }
    }

    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        result = parse_comment_from_json(payload)

    assert result is not None
    assert result["created_utc"] == "2023-11-14T22:13:20Z"
