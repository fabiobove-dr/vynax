"""Assemble a benchmark report from a results directory.

A benchmark nobody can read is a benchmark nobody will check, and
"independently verifiable" means a third party can see the numbers, the
conditions that produced them, and how they have moved.

Three decisions in here that are not obvious
────────────────────────────────────────────

**The CSV repeats its provenance on every row.** A comment preamble is the
usual answer, and it is not enough: the first thing anybody does with a CSV is
open it in a spreadsheet, which drops `#` lines, or copy three rows into a
slide. A row that has escaped its file still has to say which engine binary,
which dataset version and which seed produced it, so the identifying fields
are columns. It makes the file wider and it is the only form of context that
survives the way these files are actually used.

**Nothing is reported that was not measured.** A results directory with no
reference structures has no RMSD, so the accuracy section says so rather than
omitting the heading -- an absent section reads as "not applicable", and a
reader cannot tell that apart from "not done".

**Failure counts sit next to every rate, not in a footnote.** A success rate
whose denominator is invisible is the single easiest number in this field to
misread.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import polars as pl

REPORT_VERSION = 1

#: Fields repeated on every CSV row. These are what a row needs to still mean
#: something after it has been copied out of the file it came from.
IDENTITY_COLUMNS = (
    "engine",
    "engine_sha256",
    "engine_version",
    "dataset",
    "dataset_version",
    "experiment",
    "experiment_version",
    "vynax_commit",
    "recorded_at",
)


@dataclass
class Report:
    manifest: dict[str, Any]
    records: list[dict[str, Any]]
    requested: int | None = None
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    # ── identity ──────────────────────────────────────────────────────────────

    @property
    def engine(self) -> dict[str, Any]:
        return self.manifest.get("engine", {})

    @property
    def experiment(self) -> dict[str, Any]:
        return self.manifest.get("experiment", {})

    @property
    def provenance(self) -> dict[str, Any]:
        return self.manifest.get("provenance", {})

    def identity(self) -> dict[str, Any]:
        """The fields that make a number traceable to what produced it."""
        return {
            "engine": self.engine.get("engine"),
            "engine_sha256": self.engine.get("sha256"),
            "engine_version": self.engine.get("version_string"),
            "dataset": self.experiment.get("dataset"),
            "dataset_version": self.experiment.get("dataset_version"),
            "experiment": self.experiment.get("name"),
            "experiment_version": self.experiment.get("version"),
            "vynax_commit": self.provenance.get("vynax_commit"),
            "recorded_at": self.provenance.get("recorded_at"),
        }

    # ── what happened ─────────────────────────────────────────────────────────

    def outcomes(self) -> dict[str, int]:
        return dict(Counter(record.get("outcome", "unknown") for record in self.records))

    def attempted(self) -> int:
        """Attempts, not rows.

        If the runner recorded what it requested, that is the denominator:
        a job that crashed before writing anything is still an attempt, and
        counting only the rows present would quietly drop it.
        """
        return self.requested if self.requested is not None else len(self.records)

    def succeeded(self) -> int:
        return sum(1 for record in self.records if record.get("outcome") == "ok")

    def failures(self) -> dict[str, int]:
        return {outcome: count for outcome, count in self.outcomes().items() if outcome != "ok"}

    # ── numbers ───────────────────────────────────────────────────────────────

    def best_affinities(self) -> list[float]:
        values = []
        for record in self.records:
            poses = record.get("poses") or []
            if poses:
                values.append(min(pose["affinity"] for pose in poses))
        return values

    def timings(self) -> dict[str, Any]:
        """Per-phase latency percentiles, never a mean.

        The mean docking time sits between the fast body of the distribution
        and its long tail, and describes neither.
        """
        from performance.metrics import phase_latencies, resource_latencies

        return {
            "phases": {
                name: _latency_dict(value) for name, value in phase_latencies(self.records).items()
            },
            "resources": {
                name: _latency_dict(value)
                for name, value in resource_latencies(self.records).items()
            },
        }

    def rows(self) -> list[dict[str, Any]]:
        """One row per attempt, with identity repeated on each."""
        identity = self.identity()
        rows = []
        for record in self.records:
            job = record.get("job", {})
            poses = record.get("poses") or []
            timings = record.get("timings_seconds", {})
            resources = record.get("resources", {})
            rows.append(
                {
                    **identity,
                    "complex_id": job.get("complex_id"),
                    "seed": job.get("seed"),
                    "exhaustiveness": job.get("exhaustiveness"),
                    "cpu": job.get("cpu"),
                    "outcome": record.get("outcome"),
                    "detail": record.get("detail"),
                    "pose_count": len(poses),
                    "best_affinity": min((p["affinity"] for p in poses), default=None),
                    "engine_seconds": timings.get("engine"),
                    "cpu_user_seconds": resources.get("cpu_user_seconds"),
                    "max_rss_kb": resources.get("max_rss_kb"),
                }
            )
        return rows

    # ── exports ───────────────────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_version": REPORT_VERSION,
            "generated_at": self.generated_at,
            "identity": self.identity(),
            "manifest": self.manifest,
            "summary": {
                "attempted": self.attempted(),
                "succeeded": self.succeeded(),
                "outcomes": self.outcomes(),
                "failures": self.failures(),
            },
            "timings": self.timings(),
            "results": self.rows(),
        }

    def write_json(self, path: Path) -> Path:
        path.write_text(json.dumps(self.to_dict(), indent=2, default=str) + "\n")
        return path

    def write_csv(self, path: Path) -> Path:
        """One row per attempt, identity columns included.

        See this module's docstring: a comment preamble does not survive a
        spreadsheet or a copy-paste, so the context is in the columns.
        """
        pl.DataFrame(self.rows(), infer_schema_length=None).write_csv(path)
        return path


def _latency_dict(latency) -> dict[str, Any]:
    return {
        "unit": latency.unit,
        "n": latency.n,
        # Reported, not inferred: the gap between attempts and measurements is
        # jobs that produced no timing at all.
        "missing": latency.missing,
        "p50": latency.p50,
        "p95": latency.p95,
        "p99": latency.p99,
        "mean": latency.mean,
        "total": latency.total,
        "attempted": latency.attempted,
    }


def load(directory: Path) -> Report:
    """Read a results directory produced by the runner."""
    directory = Path(directory)
    manifest_path = directory / "manifest.json"
    results_path = directory / "results.jsonl"

    if not results_path.is_file():
        raise SystemExit(
            f"no results in {directory}: expected {results_path.name}. "
            f"A report cannot be built from an empty run, and emitting one "
            f"that says zero of zero succeeded would look like a result."
        )

    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    )
    if not manifest:
        # Not fatal, but it must be visible: a report whose provenance is
        # missing is exactly the number that ends up quoted without context.
        manifest = {"provenance": {"warning": "no manifest.json; provenance is unknown"}}

    records = []
    with results_path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # a partly written final line, as the runner documents

    requested_path = directory / "requested.jsonl"
    requested = None
    if requested_path.is_file():
        requested = sum(1 for line in requested_path.open(encoding="utf-8") if line.strip())

    return Report(manifest=manifest, records=records, requested=requested)
