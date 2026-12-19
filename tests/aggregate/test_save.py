#!/usr/bin/env python3
"""Tests for aggregate save: tz-aware timestamps, dead stub removed."""

import json
from datetime import datetime, timedelta

import pytest

import sotd.aggregate.save as save_module
from sotd.aggregate.save import save_product_usage_data, save_user_analysis_data


def _assert_generated_at_is_utc(value):
    parsed = datetime.fromisoformat(value)
    assert parsed.tzinfo is not None, "generated_at must carry a timezone"
    assert parsed.utcoffset() == timedelta(0), "generated_at must be UTC"


@pytest.mark.filterwarnings("error::DeprecationWarning")
def test_save_user_analysis_data_generated_at_is_tz_aware(tmp_path):
    """generated_at is a tz-aware UTC timestamp (was naive utcnow() + "Z")."""
    save_user_analysis_data({"alice": {"shaves": 3}}, "2025-01", tmp_path)
    data = json.loads(
        (tmp_path / "aggregated" / "user_analysis" / "2025-01.json").read_text()
    )
    assert data["meta"]["month"] == "2025-01"
    assert data["meta"]["total_users"] == 1
    assert data["users"] == {"alice": {"shaves": 3}}
    _assert_generated_at_is_utc(data["meta"]["generated_at"])


@pytest.mark.filterwarnings("error::DeprecationWarning")
def test_save_product_usage_data_generated_at_is_tz_aware(tmp_path):
    """generated_at is a tz-aware UTC timestamp (was naive utcnow() + "Z")."""
    save_product_usage_data({"razors": {"Gillette Tech": 5}}, "2025-01", tmp_path)
    data = json.loads(
        (tmp_path / "aggregated" / "product_usage" / "2025-01.json").read_text()
    )
    assert data["meta"]["month"] == "2025-01"
    assert data["razors"] == {"Gillette Tech": 5}
    _assert_generated_at_is_utc(data["meta"]["generated_at"])


def test_generate_metadata_stub_removed():
    """The dead TODO stub returned unique_shavers=0 / avg=0.0 for any input;
    real metadata comes from metrics.calculate_metadata. Nothing imported it."""
    assert not hasattr(save_module, "generate_metadata")
