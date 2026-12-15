import json
import tempfile
from pathlib import Path

from sotd.extract.analyze import (
    analyze_common_prefixes,
    analyze_garbage_leading_chars,
    analyze_pattern_usage,
    analyze_skipped_patterns,
)
from sotd.extract.fields import PATTERN_DESCRIPTIONS, get_patterns
from sotd.utils.aliases import FIELD_ALIASES


def _write_extracted_file(tmpdir, data, name="2025-04.json"):
    path = Path(tmpdir) / name
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


def test_pattern_descriptions_match_get_patterns():
    """PATTERN_DESCRIPTIONS stays parallel to get_patterns() for every alias.

    The old numbering skipped 4 and used 0b/14a/14b suffixes, so analyze.py's
    separate 0-13 description dict mislabelled every pattern from index 1 on
    and had no labels for 14-16. The descriptions now live next to the
    patterns and this test pins the two lists together.
    """
    assert len(PATTERN_DESCRIPTIONS) == 17
    for aliases in FIELD_ALIASES.values():
        for alias in aliases:
            assert len(get_patterns(alias)) == len(PATTERN_DESCRIPTIONS), alias
    assert all(isinstance(d, str) and d for d in PATTERN_DESCRIPTIONS)
    # Spot-check the positions the old drift got wrong.
    assert "narrative" in PATTERN_DESCRIPTIONS[1]
    assert PATTERN_DESCRIPTIONS[2].startswith("Simple explicit: Field: Value")
    assert PATTERN_DESCRIPTIONS[16].startswith("Ambiguous")


def test_analyze_pattern_usage_mirrors_production_order(capsys):
    """Line-major order: an earlier line's pattern wins, like parse_comment."""
    from sotd.extract.comment import parse_comment

    body = "Razor: Rockwell 6S\nSome narrative here\n* **Razor:** Blackbird Brass"
    # Production picks the earlier line (pattern 2), not the bold list (pattern 0).
    assert parse_comment({"body": body, "id": "x"})["razor"]["original"] == "Rockwell 6S"

    data = {
        "meta": {"month": "2025-04"},
        "data": [
            {"id": "1", "body": body},
            {"id": "2", "body": "* **Razor:** Blackbird Brass"},
            {"id": "3", "body": "Razor Game Changer"},
        ],
        "skipped": [],
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        path = _write_extracted_file(tmpdir, data)
        analyze_pattern_usage([path])
        out = capsys.readouterr().out

    rows = {}
    for line in out.splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 4 and parts[0].isdigit():
            rows[int(parts[0])] = (parts[1], int(parts[2].replace(",", "")))
    assert rows[2][0].startswith("Simple explicit: Field: Value"), rows
    assert rows[2][1] == 1  # comment 1: line 1 wins (pattern 2)
    assert rows[0][1] == 1  # comment 2: bold list (pattern 0)
    assert rows[16][1] == 1  # comment 3: ambiguous (pattern 16)
    assert "Total razor extractions: 3" in out


def test_analyze_garbage_leading_chars_dict_values(capsys):
    """Extracted fields are dicts; leading garbage in them is counted."""
    data = {
        "meta": {"month": "2025-04"},
        "data": [
            {"id": "1", "razor": {"original": "**Rockwell 6S", "normalized": "rockwell 6s"}},
            {"id": "2", "soap": {"original": "-- Tabac", "normalized": "tabac"}},
            {"id": "3", "blade": ">> Feather"},  # plain string still works
            {"id": "4", "razor": {"original": "Rockwell 6S", "normalized": "rockwell 6s"}},
        ],
        "skipped": [],
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        path = _write_extracted_file(tmpdir, data)
        analyze_garbage_leading_chars([path])
        out = capsys.readouterr().out

    assert "'**': 1 occurrences" in out
    assert "'-- ': 1 occurrences" in out
    assert "'>> ': 1 occurrences" in out


def test_analyze_cli_pattern_mode(capsys, tmp_path):
    """--mode pattern is accepted and dispatches to analyze_pattern_usage."""
    from sotd.extract.analyze_cli import get_parser, run

    data = {
        "meta": {"month": "2025-04"},
        "data": [{"id": "1", "body": "Razor: Rockwell 6S"}],
        "skipped": [],
    }
    extracted = tmp_path / "extracted"
    extracted.mkdir()
    (extracted / "2025-04.json").write_text(json.dumps(data), encoding="utf-8")

    args = get_parser().parse_args(
        ["--month", "2025-04", "--data-dir", str(tmp_path), "--mode", "pattern"]
    )
    run(args)
    out = capsys.readouterr().out
    assert "Pattern Usage Analysis for Razor Field" in out
    assert "Total razor extractions: 1" in out


def test_analyze_skipped_patterns_outputs_expected(capsys):
    data = {
        "meta": {"month": "2025-04"},
        "data": [],
        "skipped": [
            {"id": "1", "body": "* Razor: Blackbird\n* Blade: Feather"},
            {"id": "2", "body": "Brush: Simpson"},
            {"id": "3", "body": ""},
            {"id": "4", "body": "Soap - Tabac"},
            {"id": "5", "body": "Random comment with no formatting"},
        ],
    }

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "2025-04.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

        analyze_skipped_patterns([path], top_n=5, show_examples=1)
        out = capsys.readouterr().out

        assert "* markdown" in out
        assert "TitleCase colon" in out
        assert "generic colon line" in out or "contains dash" in out or "<other>" in out
        assert "—" in out


def test_analyze_common_prefixes_outputs_expected(capsys):
    data = {
        "meta": {"month": "2025-04"},
        "data": [],
        "skipped": [
            {"id": "1", "body": "* Razor: Blackbird\n* Blade: Feather"},
            {"id": "2", "body": "* Razor: Game Changer"},
            {"id": "3", "body": "* Brush: Simpson"},
            {"id": "4", "body": "* Brush: Zenith"},
            {"id": "5", "body": "* Soap: Tabac"},
            {"id": "6", "body": "* Soap: Arko"},
        ],
    }

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "2025-04.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

        analyze_common_prefixes([path], show_examples=2)
        out = capsys.readouterr().out

        # Confirm expected full lines appear
        assert "* Razor: Blackbird" in out
        assert "* Brush: Simpson" in out
        assert "* Soap: Arko" in out

        # Extract only prefix summary lines for validation
        prefix_lines = [
            line for line in out.splitlines() if line.startswith("Prefix:") and "—" in line
        ]
        bucket_sizes = []
        for line in prefix_lines:
            parts = line.split("—")
            if len(parts) < 2:
                continue
            try:
                count = int(parts[1].strip().split()[0])
                bucket_sizes.append(count)
            except (IndexError, ValueError):
                continue

        # Validate sorting by: contains alias (True > False), then bucket size, then prefix length

        def sort_key(line):
            prefix = line.split("—")[0].replace("Prefix:", "").strip().lower()
            contains_alias = any(alias in prefix for alias in FIELD_ALIASES)
            length = len(prefix)
            try:
                count = int(line.split("—")[1].strip().split()[0])
            except (IndexError, ValueError):
                count = 0
            return (not contains_alias, -count, -length)

        sorted_prefix_lines = sorted(prefix_lines, key=sort_key)
        assert prefix_lines == sorted_prefix_lines
