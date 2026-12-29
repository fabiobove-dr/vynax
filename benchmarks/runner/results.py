"""Where raw results go, and how a run resumes after being interrupted.

One JSON object per line, appended as each job finishes. That choice does the
resumption work for free: what has been done is what is in the file, and an
interrupted run loses at most the job that was in flight.

A CASF-2016 run is hours long and will be interrupted. A runner that cannot
resume gets run with fewer complexes instead, which is how a benchmark quietly
becomes less informative than it claims.

What was asked for is recorded too
──────────────────────────────────

`requested.jsonl` is written before the first job starts, and holds one row
per engine, complex, configuration and seed. Without it the only record of
what a run was meant to do is the record of what it managed, and those differ
in exactly the cases worth knowing about: the run that died at complex 300 of
400 and the run that was quietly configured for 300 produce identical results
files and very different claims.

`reconcile()` puts the two side by side afterwards. It names three things no
outcome count can:

  missing     requested, never recorded -- the run did not finish
  unexpected  recorded, never requested -- these results came from elsewhere
  duplicate   recorded more than once -- one attempt counted twice

`unexpected` is the dangerous one. It is what a results file looks like after
a second experiment, or a second engine, has been run into the same output
directory: two engines' numbers in one file, with nothing in any summary
saying so.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from runner.adapter import Job, Result

#: Fields of a stored manifest that must match before a run may be resumed
#: into an existing output directory. Each one, if it differs, means the rows
#: already in the file were produced by something other than this run.
RESUME_IDENTITY = (
    ("experiment", "name"),
    ("experiment", "version"),
    ("experiment", "dataset"),
    ("experiment", "dataset_version"),
    ("engine", "engine"),
    ("engine", "sha256"),
)


@dataclass(frozen=True)
class Reconciliation:
    """What was asked for, against what is on disk."""

    requested: int
    recorded: int
    outcomes: dict[str, int] = field(default_factory=dict)
    missing: tuple[str, ...] = ()
    unexpected: tuple[str, ...] = ()
    duplicate: tuple[str, ...] = ()

    @property
    def successful(self) -> int:
        return self.outcomes.get("ok", 0)

    @property
    def complete(self) -> bool:
        return not (self.missing or self.unexpected or self.duplicate)

    def __str__(self) -> str:
        lines = [
            f"requested  {self.requested}",
            f"recorded   {self.recorded}",
            # Attempted and successful are reported separately and always.
            # One number for both is how a run that failed two thirds of the
            # way through comes to be quoted as a complete result.
            f"successful {self.successful}"
            + (
                f"  ({100 * self.successful / self.requested:.1f}% of requested)"
                if self.requested
                else ""
            ),
        ]
        for outcome, count in sorted(self.outcomes.items()):
            lines.append(f"  {outcome:14s} {count}")

        for label, keys, note in (
            ("missing", self.missing, "requested but never recorded: the run did not finish"),
            (
                "unexpected",
                self.unexpected,
                "recorded but never requested: these rows came from another run",
            ),
            ("duplicate", self.duplicate, "recorded more than once: one attempt counted twice"),
        ):
            if keys:
                lines.append("")
                lines.append(f"{label.upper()}  {len(keys)} -- {note}")
                lines.extend(f"  {key}" for key in keys[:10])
                if len(keys) > 10:
                    lines.append(f"  ... and {len(keys) - 10} more")
        return "\n".join(lines)


class ResultStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.results_path = directory / "results.jsonl"
        self.requested_path = directory / "requested.jsonl"
        self.manifest_path = directory / "manifest.json"

    # ── resumption ────────────────────────────────────────────────────────────

    def completed_keys(self) -> set[str]:
        """Jobs already recorded. A partly written final line is discarded."""
        return set(self._recorded_keys())

    def _recorded_keys(self) -> list[str]:
        """Every recorded key in order, duplicates included.

        `completed_keys` collapses them into a set, which is right for
        deciding what still has to run and wrong for noticing that something
        ran twice -- so the list survives separately.
        """
        keys: list[str] = []
        if not self.results_path.is_file():
            return keys
        with self.results_path.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    keys.append(json.loads(line)["job"]["key"])
                except (json.JSONDecodeError, KeyError):
                    continue
        return keys

    def resume_conflict(self, manifest: dict[str, Any]) -> str | None:
        """Why this run must not be resumed into this directory, or None.

        Resumption trusts the rows already in `results.jsonl` and never runs
        those jobs again. That trust is only warranted if they came from this
        experiment and this engine binary. Pointing a second engine at an
        existing output directory otherwise produces one results file holding
        two engines' numbers, and every statistic computed from it afterwards
        is meaningless in a way nothing in the output reveals.

        Checked against the stored manifest rather than inferred, because the
        binary's SHA-256 is the one field that cannot be argued with.
        """
        if not self.results_path.is_file() or not self.manifest_path.is_file():
            return None
        try:
            stored = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            return f"the manifest in {self.directory} cannot be read ({error})"

        for section, key in RESUME_IDENTITY:
            was = stored.get(section, {}).get(key)
            now = manifest.get(section, {}).get(key)
            if was != now:
                return f"{section}.{key} was {was!r} in {self.results_path.name} and is {now!r} now"
        return None

    # ── writing ───────────────────────────────────────────────────────────────

    def write_manifest(self, manifest: dict[str, Any]) -> None:
        self.manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    def write_requested(self, jobs: list[Job]) -> None:
        """One row per job, before any of them runs.

        Rewritten in full on every launch rather than appended to, so that a
        resumed run records the jobs it was asked for this time. A run asked
        for less than the last one is then visible as `unexpected` rows rather
        than passing silently.
        """
        with self.requested_path.open("w", encoding="utf-8") as handle:
            for job in jobs:
                handle.write(
                    json.dumps(
                        {
                            "key": job.key,
                            "complex_id": job.complex_id,
                            "seed": job.seed,
                            "exhaustiveness": job.exhaustiveness,
                            "cpu": job.cpu,
                            # The attempt's own directory, so a human reading
                            # this file can find the artefacts of one row.
                            "attempt": job.slug,
                        }
                    )
                    + "\n"
                )

    def append(
        self,
        job: Job,
        result: Result,
        timings: dict[str, float],
        resources: dict[str, float] | None = None,
    ) -> None:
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
            # What the kernel says the engine cost: CPU time, peak RSS,
            # faults and context switches, plus perf counters when they
            # were asked for and were available.
            "resources": resources or {},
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

    def discard_results(self) -> int:
        """Throw away the recorded rows, returning how many there were.

        What `--no-resume` has to mean. Leaving the file in place and merely
        ignoring it would append a second attempt at every job to the first
        attempt's rows, and nothing downstream could tell the two apart --
        `completed_keys` collapses them, and every rate would be computed over
        a denominator counted twice.
        """
        count = len(self._recorded_keys())
        self.results_path.unlink(missing_ok=True)
        return count

    def requested_keys(self) -> list[str]:
        if not self.requested_path.is_file():
            return []
        keys: list[str] = []
        with self.requested_path.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    keys.append(json.loads(line)["key"])
                except (json.JSONDecodeError, KeyError):
                    continue
        return keys

    def reconcile(self) -> Reconciliation:
        """What was asked for, against what is on disk.

        An interrupted run and a clean one produce the same logical rows here:
        the requested list is written before anything starts, so interruption
        shows up as `missing` rather than as a smaller, healthier-looking set
        of results.
        """
        requested = self.requested_keys()
        recorded = self._recorded_keys()
        requested_set, recorded_set = set(requested), set(recorded)

        duplicate = sorted(key for key, count in Counter(recorded).items() if count > 1)

        return Reconciliation(
            requested=len(requested),
            recorded=len(recorded),
            outcomes=self.summary(),
            missing=tuple(sorted(requested_set - recorded_set)),
            unexpected=tuple(sorted(recorded_set - requested_set)) if requested else (),
            duplicate=tuple(duplicate),
        )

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
