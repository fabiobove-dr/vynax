"""Where raw results go, and how a run resumes after being interrupted.

One JSON object per line, appended as each job finishes. That choice does the
resumption work for free: what has been done is what is in the file, and an
interrupted run loses at most the job that was in flight.

A CASF-2016 run is hours long and will be interrupted. A runner that cannot
resume gets run with fewer complexes instead, which is how a benchmark quietly
becomes less informative than it claims.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

from runner.adapter import Job, Result


class ResultStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.results_path = directory / "results.jsonl"
        self.manifest_path = directory / "manifest.json"

    # ── resumption ────────────────────────────────────────────────────────────

    def completed_keys(self) -> set[str]:
        """Jobs already recorded. A partly written final line is discarded."""
        done: set[str] = set()
        if not self.results_path.is_file():
            return done
        with self.results_path.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    done.add(json.loads(line)["job"]["key"])
                except (json.JSONDecodeError, KeyError):
                    continue
        return done

    # ── writing ───────────────────────────────────────────────────────────────

    def write_manifest(self, manifest: dict[str, Any]) -> None:
        self.manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    def append(self, job: Job, result: Result, timings: dict[str, float]) -> None:
        record = {
            "job": {
                "key": job.key,
                "complex_id": job.complex_id,
                "seed": job.seed,
                "exhaustiveness": job.exhaustiveness,
                "cpu": job.cpu,
                "receptor": str(job.receptor),
                "ligand": str(job.ligand),
                "center": list(job.center),
                "size": list(job.size),
            },
            "outcome": result.outcome.value,
            "returncode": result.returncode,
            "detail": result.detail,
            "poses": [asdict(pose) for pose in result.poses],
            "engine_phases": result.engine_phases,
            # Phases the runner can actually observe. The engine does not
            # timestamp its own, so these are the runner's wall clock around
            # each step rather than an invented breakdown.
            "timings_seconds": timings,
        }
        with self.results_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")

    # ── reading ───────────────────────────────────────────────────────────────

    def records(self) -> Iterator[dict[str, Any]]:
        if not self.results_path.is_file():
            return
        with self.results_path.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue

    def summary(self) -> dict[str, int]:
        """Counts by outcome.

        Every outcome is reported, including the failures. A run that crashed,
        timed out or produced no pose is a data point, not a row to drop:
        silently excluding failures is the commonest way docking benchmarks
        lie, and it flatters an engine precisely where it is weakest.
        """
        counts: dict[str, int] = {}
        for record in self.records():
            outcome = record.get("outcome", "unknown")
            counts[outcome] = counts.get(outcome, 0) + 1
        return counts
