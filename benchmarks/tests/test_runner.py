"""Tests for the benchmark runner.

None of these build or run a docking engine. That is deliberate: the runner
must work with the Vynax engine deleted, and a test suite that needs the engine
to pass would quietly make that false.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

BENCHMARKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCHMARKS))

from runner.adapter import Job, Outcome, Pose, Result  # noqa: E402
from runner.config import Experiment  # noqa: E402
from runner.results import ResultStore  # noqa: E402

REPO_ROOT = BENCHMARKS.parent


def write_config(tmp_path: Path, **overrides) -> Path:
    config = {
        "name": "unit",
        "version": 1,
        "dataset": "none",
        "dataset_version": "0",
        "seeds": [1, 2],
        "exhaustiveness": 4,
        "cpu": 1,
        "complexes": [
            {
                "id": "a",
                "receptor": "r.pdbqt",
                "ligand": "l.pdbqt",
                "center": [1.0, 2.0, 3.0],
                "size": [20.0, 20.0, 20.0],
            }
        ],
    }
    config.update(overrides)
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config))
    return path


class TestConfiguration:
    def test_jobs_are_the_cross_product_of_complexes_and_seeds(self, tmp_path):
        experiment = Experiment.load(write_config(tmp_path), tmp_path)
        jobs = experiment.jobs()
        assert len(jobs) == 2
        assert {job.seed for job in jobs} == {1, 2}

    def test_job_order_is_fixed(self, tmp_path):
        """A run that reorders between invocations cannot be compared with itself."""
        experiment = Experiment.load(write_config(tmp_path), tmp_path)
        assert [j.key for j in experiment.jobs()] == [j.key for j in experiment.jobs()]

    def test_empty_seeds_is_rejected(self, tmp_path):
        """A run without an explicit seed is not reproducible, so it is not allowed."""
        with pytest.raises(SystemExit, match="seeds"):
            Experiment.load(write_config(tmp_path, seeds=[]), tmp_path)

    def test_missing_required_key_is_rejected(self, tmp_path):
        path = tmp_path / "bad.yaml"
        path.write_text(yaml.safe_dump({"name": "x", "version": 1}))
        with pytest.raises(SystemExit, match="missing required key"):
            Experiment.load(path, tmp_path)

    def test_malformed_box_is_rejected_before_anything_runs(self, tmp_path):
        bad = {
            "id": "a",
            "receptor": "r",
            "ligand": "l",
            "center": [1.0, 2.0],
            "size": [20.0, 20.0, 20.0],
        }
        with pytest.raises(SystemExit, match="three"):
            Experiment.load(write_config(tmp_path, complexes=[bad]), tmp_path)

    def test_missing_inputs_are_listed(self, tmp_path):
        experiment = Experiment.load(write_config(tmp_path), tmp_path)
        assert len(experiment.missing_inputs()) == 2  # receptor and ligand


class TestJobIdentity:
    def test_seed_is_part_of_the_key(self):
        """Two seeds are two jobs; collapsing them would drop half a repeat."""
        common = {
            "complex_id": "a",
            "receptor": Path("r"),
            "ligand": Path("l"),
            "center": (0.0, 0.0, 0.0),
            "size": (1.0, 1.0, 1.0),
            "exhaustiveness": 4,
            "cpu": 1,
        }
        assert Job(seed=1, **common).key != Job(seed=2, **common).key


class TestResultStore:
    def test_completed_keys_drive_resumption(self, tmp_path):
        store = ResultStore(tmp_path)
        job = Job("a", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 42, 4, 1)
        assert store.completed_keys() == set()
        store.append(job, Result(outcome=Outcome.OK, poses=[Pose(1, -9.0)]), {"engine": 1.0})
        assert store.completed_keys() == {job.key}

    def test_a_truncated_final_line_is_ignored(self, tmp_path):
        """An interrupted run loses at most the job that was in flight."""
        store = ResultStore(tmp_path)
        job = Job("a", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 42, 4, 1)
        store.append(job, Result(outcome=Outcome.OK), {})
        with store.results_path.open("a") as handle:
            handle.write('{"job": {"key": "hal')
        assert store.completed_keys() == {job.key}

    def test_failures_are_counted_not_dropped(self, tmp_path):
        """Silently excluding failures is the commonest way these benchmarks lie."""
        store = ResultStore(tmp_path)
        for index, outcome in enumerate(
            [Outcome.OK, Outcome.CRASH, Outcome.TIMEOUT, Outcome.NO_POSE]
        ):
            job = Job(f"c{index}", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 1, 4, 1)
            store.append(job, Result(outcome=outcome), {})
        assert store.summary() == {"ok": 1, "crash": 1, "timeout": 1, "no_pose": 1}

    def test_poses_and_timings_survive_the_round_trip(self, tmp_path):
        store = ResultStore(tmp_path)
        job = Job("a", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 42, 4, 1)
        store.append(
            job,
            Result(outcome=Outcome.OK, poses=[Pose(1, -13.22, 0.0, 0.0)]),
            {"engine": 2.5},
        )
        record = next(store.records())
        assert record["poses"][0]["affinity"] == -13.22
        assert record["timings_seconds"]["engine"] == 2.5


class TestVinaAdapter:
    """Output parsing, against real engine output rather than an invented shape."""

    LOG = """\
Computing Vina grid ... done.
Performing docking (random seed: 42) ...

mode |   affinity | dist from best mode
     | (kcal/mol) | rmsd l.b.| rmsd u.b.
-----+------------+----------+----------
   1      -13.22          0          0
   2      -12.93      2.045      3.141
   3      -12.11      3.927      7.665
"""

    def adapter(self, tmp_path):
        from engines.vina import VinaAdapter

        return VinaAdapter("test", tmp_path / "vina")

    def test_parses_the_result_table(self, tmp_path):
        poses = self.adapter(tmp_path)._poses(self.LOG)
        assert [p.rank for p in poses] == [1, 2, 3]
        assert poses[0].affinity == -13.22
        assert poses[2].rmsd_ub == 7.665

    def test_parses_scientific_notation(self, tmp_path):
        """A run with a bad box produces affinities like 1.372e+08.

        Those are meaningless as chemistry, but failing to parse them would
        turn a recorded bad result into a parse error, which says something
        different and loses the evidence.
        """
        log = self.LOG.replace("-13.22", "1.372e+08")
        poses = self.adapter(tmp_path)._poses(log)
        assert poses[0].affinity == pytest.approx(1.372e08)

    def test_a_clean_exit_with_no_table_is_no_pose_not_a_crash(self, tmp_path):
        job = Job("a", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 1, 4, 1)
        result = self.adapter(tmp_path).parse(job, tmp_path, 0, "nothing here", "")
        assert result.outcome is Outcome.NO_POSE

    def test_a_signal_is_a_crash(self, tmp_path):
        job = Job("a", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 1, 4, 1)
        for code in (-11, 139, 134):
            result = self.adapter(tmp_path).parse(job, tmp_path, code, "", "boom")
            assert result.outcome is Outcome.CRASH, code

    def test_a_nonzero_exit_that_is_not_a_signal_is_not_a_crash(self, tmp_path):
        """The engine declining bad input is a different thing from crashing."""
        job = Job("a", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 1, 4, 1)
        result = self.adapter(tmp_path).parse(job, tmp_path, 1, "", "bad input")
        assert result.outcome is Outcome.NO_POSE

    def test_poses_without_an_output_file_are_a_parse_error(self, tmp_path):
        job = Job("a", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 1, 4, 1)
        result = self.adapter(tmp_path).parse(job, tmp_path, 0, self.LOG, "")
        assert result.outcome is Outcome.PARSE_ERROR

    def test_the_command_always_sets_the_seed(self, tmp_path):
        job = Job("a", Path("r"), Path("l"), (0, 0, 0), (1, 1, 1), 99, 4, 2)
        command = self.adapter(tmp_path).command(job, tmp_path)
        assert "--seed" in command
        assert command[command.index("--seed") + 1] == "99"

    def test_an_absent_binary_is_reported_unavailable(self, tmp_path):
        assert not self.adapter(tmp_path).available()


class TestIndependence:
    def test_the_runner_imports_nothing_from_the_engine(self):
        """The runner must work with the Vynax engine deleted.

        If the benchmark depended on Vynax's own code, a Vynax bug and a Vynax
        improvement would look the same, and the benchmark would be evidence
        of nothing.
        """
        for module in ("runner.config", "runner.results", "runner.run", "runner.adapter"):
            source = (BENCHMARKS / module.replace(".", "/")).with_suffix(".py").read_text()
            assert "src/lib" not in source
            assert "import vina" not in source
