"""Tests for the report layer (#26).

The ones that matter are about what a report must not let a reader conclude.
"""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("plotly", reason="reports need plotly")
pytest.importorskip("polars", reason="reports need polars")

from reports import history, html
from reports.build import IDENTITY_COLUMNS, Report, load

MANIFEST = {
    "experiment": {"name": "demo", "version": 2, "dataset": "set", "dataset_version": "v9"},
    "engine": {"engine": "vynax", "sha256": "a" * 64, "version_string": "Vina v1.2.7-x"},
    "provenance": {
        "recorded_at": "2026-12-30T00:00:00+00:00",
        "vynax_commit": "c" * 40,
        "hardware": {"governor": "performance"},
        "toolchain": {"source": "/etc/vynax-toolchain"},
    },
}


def record(key: str, outcome: str = "ok", affinity: float | None = -9.0, seconds: float = 3.0):
    return {
        "job": {"key": key, "complex_id": key, "seed": 1, "exhaustiveness": 8, "cpu": 2},
        "outcome": outcome,
        "poses": [{"rank": 1, "affinity": affinity}] if affinity is not None else [],
        "timings_seconds": {"engine": seconds},
        "resources": {"max_rss_kb": 1000.0},
    }


@pytest.fixture
def report() -> Report:
    return Report(
        manifest=MANIFEST,
        records=[record("a"), record("b", "crash", None), record("c", "timeout", None)],
        requested=5,
    )


class TestDenominator:
    def test_attempts_not_rows(self, report):
        """Two jobs produced no row at all. They are still attempts."""
        assert report.attempted() == 5
        assert report.succeeded() == 1

    def test_falls_back_to_rows_when_requests_were_not_recorded(self):
        assert Report(manifest=MANIFEST, records=[record("a")]).attempted() == 1

    def test_failures_are_broken_out_by_kind(self, report):
        assert report.failures() == {"crash": 1, "timeout": 1}


class TestCsvSurvivesLeavingItsFile:
    """A comment preamble does not survive a spreadsheet or a copy-paste."""

    def test_identity_is_on_every_row(self, report, tmp_path):
        path = report.write_csv(tmp_path / "r.csv")
        rows = list(csv.DictReader(path.open()))
        assert rows
        for row in rows:
            for column in IDENTITY_COLUMNS:
                assert row[column], f"{column} missing from a row"

    def test_a_single_row_still_names_the_binary_and_dataset(self, report, tmp_path):
        row = next(iter(csv.DictReader(report.write_csv(tmp_path / "r.csv").open())))
        assert row["engine_sha256"] == "a" * 64
        assert row["dataset_version"] == "v9"
        assert row["vynax_commit"] == "c" * 40


class TestJson:
    def test_carries_the_whole_manifest(self, report, tmp_path):
        data = json.loads(report.write_json(tmp_path / "r.json").read_text())
        assert data["manifest"] == MANIFEST
        assert data["summary"]["attempted"] == 5
        assert data["summary"]["failures"] == {"crash": 1, "timeout": 1}


class TestHtml:
    def test_is_self_contained(self, report):
        """A report that needs a CDN to render is not evidence of anything
        once the CDN moves."""
        import re

        rendered = html.render(report)
        assert not re.findall(r"<script[^>]*\ssrc=", rendered)
        assert not re.findall(r"<link[^>]*\shref=", rendered)

    def test_shows_failures_next_to_the_rate(self, report):
        rendered = html.render(report)
        assert "crash" in rendered and "timeout" in rendered
        assert "attempted" in rendered

    def test_names_the_accuracy_section_it_could_not_fill(self, report):
        """An absent section reads as 'not applicable', which a reader cannot
        tell apart from 'not done'."""
        assert "Pose accuracy and validity" in html.render(report)

    def test_warns_when_the_governor_makes_timings_meaningless(self):
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["provenance"]["hardware"]["governor"] = "powersave"
        rendered = html.render(Report(manifest=manifest, records=[record("a")]))
        assert "powersave" in rendered

    def test_warns_when_the_run_was_not_in_the_pinned_container(self):
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["provenance"]["toolchain"]["source"] = "host"
        rendered = html.render(Report(manifest=manifest, records=[record("a")]))
        assert "comparable with nothing else" in rendered

    def test_escapes_values_from_the_manifest(self):
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["engine"]["version_string"] = "<script>alert(1)</script>"
        assert "<script>alert(1)</script>" not in html.render(
            Report(manifest=manifest, records=[record("a")])
        )


class TestHistory:
    def test_a_run_is_not_recorded_twice(self, report, tmp_path):
        """Re-running the generator over the same results must not make one
        run look like two points."""
        path = tmp_path / "history.jsonl"
        entry = history.entry_from(report)
        assert history.append(entry, path) is True
        assert history.append(entry, path) is False
        assert len(history.read(path)) == 1

    def test_keyed_by_binary_sha_not_version_string(self, report, tmp_path):
        """Two builds of the same tag are not the same engine."""
        path = tmp_path / "history.jsonl"
        entry = history.entry_from(report)
        history.append(entry, path)
        rebuilt = replace(entry, engine_sha256="b" * 64)
        assert history.append(rebuilt, path) is True
        assert len(history.read(path)) == 2

    @pytest.mark.parametrize(("runs", "line"), [(1, False), (2, False), (3, True), (6, True)])
    def test_no_trend_line_until_there_is_a_trend(self, report, runs, line):
        """A line between two dots looks like a direction. It is not one."""
        entry = history.entry_from(report)
        entries = [
            replace(entry, recorded_at=f"2026-12-{10 + i:02d}T00:00:00") for i in range(runs)
        ]
        figure = history._series(entries, "t", lambda e: e.success_rate, "u", None)
        assert ("lines" in figure.data[0].mode) is line

    def test_too_few_runs_says_so_in_words(self, report):
        entry = history.entry_from(report)
        assert "is not a trend" in history.render([entry])

    def test_an_empty_dashboard_says_it_is_not_a_result(self):
        rendered = history.render([])
        assert "not a result" in rendered

    def test_a_corrupt_line_is_skipped_not_fatal(self, report, tmp_path):
        path = tmp_path / "history.jsonl"
        history.append(history.entry_from(report), path)
        with path.open("a") as handle:
            handle.write("{not json\n")
        assert len(history.read(path)) == 1


class TestLoading:
    def test_an_empty_results_directory_is_refused(self, tmp_path):
        """Emitting a report that says zero of zero succeeded would look
        like a result."""
        with pytest.raises(SystemExit, match="no results"):
            load(tmp_path)

    def test_a_missing_manifest_is_recorded_as_unknown_provenance(self, tmp_path):
        (tmp_path / "results.jsonl").write_text(json.dumps(record("a")) + "\n")
        loaded = load(tmp_path)
        assert "warning" in loaded.provenance

    def test_a_truncated_final_line_is_discarded(self, tmp_path):
        (tmp_path / "results.jsonl").write_text(json.dumps(record("a")) + "\n" + '{"job": {"key"')
        assert len(load(tmp_path).records) == 1
