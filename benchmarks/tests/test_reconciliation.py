"""Partial batch failures and stale artefacts (#59).

These are the tests for the lies a docking batch tells when nobody checks: an
attempt credited with the previous attempt's pose file, a run that died two
thirds of the way through and reports a clean success rate, two engines'
numbers in one results file.

The engine here is a shell stub. None of this needs a real one -- and a test
that needed one would quietly make it untrue that the runner works with the
Vynax engine deleted.
"""

from __future__ import annotations

import stat
import sys
from pathlib import Path
from typing import ClassVar

BENCHMARKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCHMARKS))

from engines.vina import VinaAdapter  # noqa: E402
from runner.adapter import Job, Outcome, Result  # noqa: E402
from runner.results import ResultStore  # noqa: E402
from runner.run import attempt_directory, run_experiment  # noqa: E402

LOG = """\
mode |   affinity | dist from best mode
     | (kcal/mol) | rmsd l.b.| rmsd u.b.
-----+------------+----------+----------
   1      -13.22          0          0
"""


def job(complex_id: str = "a", seed: int = 1, **kwargs) -> Job:
    defaults = {
        "receptor": Path("r.pdbqt"),
        "ligand": Path("l.pdbqt"),
        "center": (0.0, 0.0, 0.0),
        "size": (20.0, 20.0, 20.0),
        "exhaustiveness": 4,
        "cpu": 1,
    }
    return Job(complex_id=complex_id, seed=seed, **{**defaults, **kwargs})


def stub_engine(path: Path, script: str) -> Path:
    """A fake docking engine: whatever shell we are given, marked executable."""
    path.write_text(f"#!/bin/sh\n{script}\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return path


class TestAttemptDirectories:
    """One attempt, one empty directory. The whole class of staleness dies here."""

    def test_two_seeds_of_one_complex_do_not_share_a_directory(self, tmp_path):
        first = attempt_directory(tmp_path, job(seed=1))
        second = attempt_directory(tmp_path, job(seed=2))
        assert first != second

    def test_duplicate_basenames_do_not_collide(self, tmp_path):
        """`4w9f/lig` and `4w9f_lig` sanitise to the same readable string."""
        first = attempt_directory(tmp_path, job(complex_id="4w9f/lig"))
        second = attempt_directory(tmp_path, job(complex_id="4w9f_lig"))
        assert first != second
        assert first.is_dir() and second.is_dir()

    def test_an_existing_attempt_directory_is_emptied_first(self, tmp_path):
        """The artefacts in it belong to a run that did not finish."""
        stale = attempt_directory(tmp_path, job()) / "a_out.pdbqt"
        stale.write_text("a pose from the attempt that was interrupted")

        attempt_directory(tmp_path, job())
        assert not stale.exists()

    def test_the_slug_stays_inside_the_work_directory(self, tmp_path):
        """A complex id with slashes must not escape into the filesystem."""
        attempt = attempt_directory(tmp_path, job(complex_id="../../etc/passwd"))
        assert tmp_path in attempt.resolve().parents


class TestStalePoseFiles:
    """The oldest silent lie in batch docking."""

    def test_a_crashed_attempt_is_not_credited_with_an_earlier_pose_file(self, tmp_path):
        """Without per-attempt directories this is the bug, exactly.

        Seed 1 succeeds and writes `a_out.pdbqt`. Seed 2 crashes before
        writing anything. In a shared directory seed 1's file is still there,
        the adapter finds it, and seed 2 is recorded as a success.
        """
        adapter = VinaAdapter("stub", tmp_path / "vina")

        first = attempt_directory(tmp_path, job(seed=1))
        (first / "a_out.pdbqt").write_text("MODEL\nENDMDL\n")
        assert adapter.parse(job(seed=1), first, 0, LOG, "").outcome is Outcome.OK

        second = attempt_directory(tmp_path, job(seed=2))
        assert not (second / "a_out.pdbqt").exists()
        assert adapter.parse(job(seed=2), second, 0, LOG, "").outcome is Outcome.PARSE_ERROR

    def test_a_pre_existing_valid_output_in_the_work_root_is_not_reachable(self, tmp_path):
        """Somebody's earlier hand-run left a pose file in the work directory."""
        (tmp_path / "a_out.pdbqt").write_text("MODEL\nENDMDL\n")
        attempt = attempt_directory(tmp_path, job())
        assert not (attempt / "a_out.pdbqt").exists()


class TestEndToEndWithAStub:
    """A zero-exit engine that writes nothing is the case exit status misses."""

    def run(self, tmp_path, script: str, jobs: list[Job], resume: bool = True):
        binary = stub_engine(tmp_path / "stub.sh", script)
        adapter = VinaAdapter("stub", binary)
        store = ResultStore(tmp_path / "out")
        for path in ("r.pdbqt", "l.pdbqt"):
            (tmp_path / path).write_text("ATOM\n")
        here = [
            job(j.complex_id, j.seed, receptor=tmp_path / "r.pdbqt", ligand=tmp_path / "l.pdbqt")
            for j in jobs
        ]
        return store, run_experiment(
            adapter, here, store, workdir=tmp_path / "work", timeout=30, resume=resume
        )

    def test_a_zero_exit_that_writes_no_pose_is_not_a_success(self, tmp_path):
        _, reconciliation = self.run(tmp_path, f"cat <<'EOF'\n{LOG}EOF\nexit 0", [job("a", 1)])
        assert reconciliation.successful == 0
        assert reconciliation.outcomes == {"parse_error": 1}
        assert reconciliation.complete  # every requested row is accounted for

    def test_an_input_the_engine_declines_is_recorded_not_dropped(self, tmp_path):
        _, reconciliation = self.run(
            tmp_path, "echo 'cannot parse ligand' >&2\nexit 1", [job("a", 1)]
        )
        assert reconciliation.requested == 1
        assert reconciliation.successful == 0
        assert reconciliation.outcomes == {"no_pose": 1}

    def test_a_missing_input_is_an_attempt(self, tmp_path):
        binary = stub_engine(tmp_path / "stub.sh", "exit 0")
        store = ResultStore(tmp_path / "out")
        reconciliation = run_experiment(
            VinaAdapter("stub", binary),
            [job("gone", 1, receptor=tmp_path / "nope", ligand=tmp_path / "nope")],
            store,
            workdir=tmp_path / "work",
            timeout=30,
        )
        assert reconciliation.requested == 1
        assert reconciliation.outcomes == {"missing_input": 1}

    def test_requested_rows_are_written_before_anything_runs(self, tmp_path):
        store, _ = self.run(tmp_path, "exit 0", [job("a", 1), job("a", 2), job("b", 1)])
        assert len(store.requested_keys()) == 3


class TestReconciliation:
    def test_an_interrupted_run_shows_as_missing_not_as_fewer_jobs(self, tmp_path):
        """The case this whole file exists for.

        A run that died at two of four complexes must not report a tidy 100%.
        """
        store = ResultStore(tmp_path)
        jobs = [job(f"c{i}", 1) for i in range(4)]
        store.write_requested(jobs)
        for finished in jobs[:2]:
            store.append(finished, Result(outcome=Outcome.OK), {})

        reconciliation = store.reconcile()
        assert reconciliation.requested == 4
        assert reconciliation.successful == 2
        assert len(reconciliation.missing) == 2
        assert not reconciliation.complete
        assert "50.0% of requested" in str(reconciliation)

    def test_an_interrupted_run_and_a_clean_one_give_the_same_logical_rows(self, tmp_path):
        """Resumption must not change what the run means."""
        jobs = [job(f"c{i}", 1) for i in range(4)]

        interrupted = ResultStore(tmp_path / "interrupted")
        interrupted.write_requested(jobs)
        for finished in jobs[:2]:
            interrupted.append(finished, Result(outcome=Outcome.OK), {})
        # ... resumed: the same requested list, the rest of the jobs
        interrupted.write_requested(jobs)
        for finished in jobs[2:]:
            interrupted.append(finished, Result(outcome=Outcome.OK), {})

        clean = ResultStore(tmp_path / "clean")
        clean.write_requested(jobs)
        for finished in jobs:
            clean.append(finished, Result(outcome=Outcome.OK), {})

        assert interrupted.reconcile() == clean.reconcile()

    def test_rows_from_another_run_are_unexpected(self, tmp_path):
        store = ResultStore(tmp_path)
        store.write_requested([job("a", 1)])
        store.append(job("a", 1), Result(outcome=Outcome.OK), {})
        store.append(job("stranger", 7), Result(outcome=Outcome.OK), {})

        reconciliation = store.reconcile()
        assert len(reconciliation.unexpected) == 1
        assert not reconciliation.complete
        assert "came from another run" in str(reconciliation)

    def test_one_attempt_recorded_twice_is_a_duplicate(self, tmp_path):
        store = ResultStore(tmp_path)
        store.write_requested([job("a", 1)])
        for _ in range(2):
            store.append(job("a", 1), Result(outcome=Outcome.OK), {})

        reconciliation = store.reconcile()
        assert reconciliation.duplicate == ("a::seed=1::exh=4::cpu=1",)
        assert not reconciliation.complete

    def test_no_requested_file_means_no_unexpected_rows(self, tmp_path):
        """Results from before this existed are read, not condemned."""
        store = ResultStore(tmp_path)
        store.append(job("a", 1), Result(outcome=Outcome.OK), {})
        assert store.reconcile().unexpected == ()


class TestResumeGuard:
    """Resuming trusts the recorded rows. That trust needs checking."""

    MANIFEST: ClassVar[dict] = {
        "experiment": {"name": "x", "version": 1, "dataset": "d", "dataset_version": "1"},
        "engine": {"engine": "vynax", "sha256": "abc"},
    }

    def prepared(self, tmp_path):
        store = ResultStore(tmp_path)
        store.write_manifest(self.MANIFEST)
        store.append(job("a", 1), Result(outcome=Outcome.OK), {})
        return store

    def test_the_same_experiment_and_binary_may_resume(self, tmp_path):
        assert self.prepared(tmp_path).resume_conflict(self.MANIFEST) is None

    def test_a_different_engine_binary_may_not(self, tmp_path):
        """Two engines' numbers in one file, with nothing saying so."""
        other = {**self.MANIFEST, "engine": {"engine": "vynax", "sha256": "def"}}
        conflict = self.prepared(tmp_path).resume_conflict(other)
        assert conflict is not None
        assert "sha256" in conflict

    def test_a_different_dataset_version_may_not(self, tmp_path):
        other = {
            **self.MANIFEST,
            "experiment": {**self.MANIFEST["experiment"], "dataset_version": "2"},
        }
        assert self.prepared(tmp_path).resume_conflict(other) is not None

    def test_an_empty_directory_has_nothing_to_conflict_with(self, tmp_path):
        assert ResultStore(tmp_path).resume_conflict(self.MANIFEST) is None

    def test_an_unreadable_manifest_is_a_conflict_not_a_shrug(self, tmp_path):
        store = ResultStore(tmp_path)
        store.manifest_path.write_text("{ truncated")
        store.append(job("a", 1), Result(outcome=Outcome.OK), {})
        assert store.resume_conflict(self.MANIFEST) is not None


class TestStartingOver:
    def test_no_resume_discards_the_old_rows_rather_than_appending(self, tmp_path):
        """Otherwise every rate is computed over a denominator counted twice."""
        store = ResultStore(tmp_path)
        store.append(job("a", 1), Result(outcome=Outcome.OK), {})
        assert store.discard_results() == 1
        assert store.completed_keys() == set()
