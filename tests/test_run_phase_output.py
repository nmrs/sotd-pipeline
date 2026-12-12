"""Tests for run.py's phase output handling (real-time vs buffered)."""

import json
import sys

import run as run_module
import sotd.aggregate.run as aggregate_run
import sotd.fetch.community as community
from sotd.pipeline_supervisor.metrics import (
    parse_phase_durations,
    parse_phase_records,
)


class TestRealtimePhaseOutput:
    def test_community_stdout_is_teered_during_phase(self, monkeypatch, capsys):
        seen = {}

        def fake_main(argv):
            seen["stdout_class"] = type(sys.stdout).__name__
            print("progress: hello", flush=True)
            seen["reached_terminal_during_phase"] = capsys.readouterr().out
            return 0

        monkeypatch.setattr(community, "main", fake_main)
        code, captured = run_module.run_phase("community", ["--month", "2026-08"], debug=False)
        assert code == 0
        # output still lands in the capture buffer for the final summary...
        assert "progress: hello" in captured
        # ...and it reached the real stdout while the phase was running
        assert seen["stdout_class"] == "TeeStdout"
        assert "progress: hello" in seen["reached_terminal_during_phase"]

    def test_aggregate_stdout_stays_buffered(self, monkeypatch, capsys):
        seen = {}

        def fake_main(argv):
            print("aggregate output", flush=True)
            seen["reached_terminal_during_phase"] = capsys.readouterr().out
            return 0

        monkeypatch.setattr(aggregate_run, "main", fake_main)
        code, captured = run_module.run_phase("aggregate", ["--month", "2026-08"], debug=False)
        assert code == 0
        assert "aggregate output" in captured
        # buffered phases print nothing live; output arrives at the end
        assert seen["reached_terminal_during_phase"] == ""


class TestPipelineSummaryJsonLine:
    def test_summary_emits_machine_readable_json_line(self, capsys):
        results = [
            {
                "name": "fetch",
                "duration": 12.34,
                "exit_code": 0,
                "records_processed": 1234,
                "records_per_second": 100.0,
            },
            {
                "name": "extract",
                "duration": 0.56,
                "exit_code": 0,
                "records_processed": None,
                "records_per_second": None,
            },
            {
                "name": "match",
                "duration": 3.21,
                "exit_code": 1,
                "records_processed": 5,
                "records_per_second": None,
            },
        ]
        run_module.print_pipeline_summary(
            results, 16.11, ["--month", "2026-01"], phases_failed=True
        )
        out = capsys.readouterr().out
        # Human breakdown unchanged.
        assert "Phase 1 (fetch):" in out
        assert "Phase 3 (match):" in out and "✗" in out
        lines = [ln for ln in out.splitlines() if ln.startswith("SOTD_PHASE_SUMMARY:")]
        assert len(lines) == 1
        payload = json.loads(lines[0].split(":", 1)[1])
        assert payload == {
            "phases": [
                {"name": "fetch", "duration": 12.34, "ok": True, "records": 1234},
                {"name": "extract", "duration": 0.56, "ok": True, "records": None},
                {"name": "match", "duration": 3.21, "ok": False, "records": 5},
            ]
        }
        # Round trip: the supervisor's parsers read the emitted summary.
        assert parse_phase_durations(out) == {"fetch": 12.34, "extract": 0.56}
        assert parse_phase_records(out) == {"fetch": 1234}
