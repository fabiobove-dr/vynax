"""Tests for the AutoDock4 adapter (#20).

**These never run AutoDock4.** The binaries are GPL-2.0, are not bundled, and
are not present on CI. What is tested here is everything up to and after the
process boundary: the parameter files written, the steps declared, the DLG
parsed, and the refusals.

That leaves a real gap, stated rather than papered over: the DLG parser has
only ever seen the fixture below, written from AutoDock4's documented output
format. Until somebody runs the adapter against the real binaries and
reproduces a published result, `describe()` reports
`adapter_validated: false`, and a test asserts that it does.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engines.autodock4 import (
    GA_DEFAULTS,
    MAX_POINTS,
    AutoDock4Adapter,
    atom_types,
    grid_points,
    torsional_freedom,
)
from engines.registry import build
from runner.adapter import Job, Outcome

REPO = Path(__file__).resolve().parents[2]
RECEPTOR = REPO / "example/python_scripting/1iep_receptor.pdbqt"
LIGAND = REPO / "example/python_scripting/1iep_ligand.pdbqt"

#: AutoDock4's ranked output. The trailing RANKING token is AutoDock4's own,
#: printed precisely so these rows can be extracted.
DLG = """\
AutoDock 4.2.6

DOCKED: USER    Estimated Free Energy of Binding    =  -11.62 kcal/mol

_____________________________________________________________________
     |      |      |           |         |
Rank | Sub- | Run  | Binding   | Cluster | Reference    | Grep
     | Rank |      | Energy    | RMSD    | RMSD         | Pattern
_____|______|______|___________|_________|______________|___________
   1 |   1  |   5  |   -11.62  |    0.00 |       1.23   |RANKING
   2 |   1  |   3  |   -10.04  |    0.00 |       4.56   |RANKING
   3 |   1  |   9  |    -8.71  |    0.00 |      11.02   |RANKING
_____|______|______|___________|_________|______________|___________
"""


@pytest.fixture
def job() -> Job:
    return Job(
        complex_id="1iep",
        receptor=RECEPTOR,
        ligand=LIGAND,
        center=(15.19, 53.903, 16.917),
        size=(20.0, 20.0, 20.0),
        seed=42,
        exhaustiveness=8,
        cpu=2,
    )


@pytest.fixture
def adapter() -> AutoDock4Adapter:
    return AutoDock4Adapter()


class TestTheLicenceBoundary:
    """The process boundary is what keeps the Vynax engine Apache-2.0."""

    def test_no_autodock4_source_is_in_the_repository(self):
        """An agent that 'helpfully' ports an AutoDock4 routine into src/ has
        created a licensing incident, not a feature."""
        suspicious = [
            path
            for path in (REPO / "src").rglob("*")
            if path.is_file() and "autodock4" in path.name.lower()
        ]
        assert not suspicious

    def test_the_adapter_only_ever_names_executables(self, adapter, job, tmp_path):
        """Every step is a command line, never an import."""
        adapter.prepare(job, tmp_path)
        for _name, command in adapter.steps(job, tmp_path):
            assert isinstance(command, list)
            assert command[0].endswith(("autogrid4", "autodock4"))


class TestUnavailability:
    def test_absent_binaries_are_not_available(self, adapter):
        assert adapter.available() is False

    def test_the_message_names_both_binaries_and_where_to_get_them(self, adapter):
        """'no binary at ?' tells somebody looking at a failed run nothing."""
        message = adapter.why_unavailable()
        assert "autogrid4" in message and "autodock4" in message
        assert "autodock.scripps.edu" in message
        assert "GPL" in message

    def test_the_registry_builds_it(self):
        assert isinstance(build("autodock4", REPO), AutoDock4Adapter)
        assert isinstance(build("ad4", REPO), AutoDock4Adapter)


class TestTwoTimedSteps:
    """Reporting one figure would hide the trade: a docking speed-up that
    doubles map generation is not a speed-up."""

    def test_maps_and_docking_are_separate_steps(self, adapter, job, tmp_path):
        adapter.prepare(job, tmp_path)
        assert [name for name, _ in adapter.steps(job, tmp_path)] == ["maps", "docking"]

    def test_maps_run_first(self, adapter, job, tmp_path):
        adapter.prepare(job, tmp_path)
        steps = adapter.steps(job, tmp_path)
        assert "autogrid4" in steps[0][1][0]
        assert "autodock4" in steps[1][1][0]

    def test_a_single_process_engine_still_declares_one_step(self):
        """The contract change must not disturb the engines that had no use
        for it."""
        from engines.vina import VinaAdapter

        vina = VinaAdapter("vynax", Path("/nonexistent/vina"))
        job = Job(
            complex_id="x",
            receptor=RECEPTOR,
            ligand=LIGAND,
            center=(0, 0, 0),
            size=(10, 10, 10),
            seed=1,
            exhaustiveness=8,
            cpu=1,
        )
        steps = vina.steps(job, Path("/tmp"))
        assert len(steps) == 1
        assert steps[0][0] == "engine"


class TestParameterFiles:
    def test_the_gpf_lists_the_ligand_types_it_maps(self, adapter, job, tmp_path):
        gpf = adapter.write_gpf(job, tmp_path).read_text()
        types = atom_types(LIGAND)
        declared = next(
            line.split()[1:] for line in gpf.splitlines() if line.startswith("ligand_types")
        )
        assert declared == types
        for kind in types:
            assert f".{kind}.map" in gpf

    def test_paths_are_absolute(self, adapter, job, tmp_path):
        """AutoGrid4 runs with the attempt directory as its cwd, so a
        relative receptor path resolves to nothing."""
        gpf = adapter.write_gpf(job, tmp_path).read_text()
        receptor = next(line for line in gpf.splitlines() if line.startswith("receptor "))
        assert Path(receptor.split(maxsplit=1)[1]).is_absolute()

    def test_both_autodock4_seeds_are_fixed(self, adapter, job, tmp_path):
        """AutoDock4's default is `seed pid time`, which makes every run
        irreproducible. This project's premise is that a result can be
        reproduced from its record."""
        dpf = adapter.write_dpf(job, tmp_path).read_text()
        assert "seed 42 42" in dpf
        assert "pid" not in dpf and "time" not in dpf

    def test_torsdof_comes_from_the_ligand(self, adapter, job, tmp_path):
        """AutoDock4 scores a torsional term from it, so a default would
        produce plausible but wrong energies."""
        dpf = adapter.write_dpf(job, tmp_path).read_text()
        assert f"torsdof {torsional_freedom(LIGAND)}" in dpf

    def test_a_ligand_without_torsdof_is_refused(self, tmp_path):
        bare = tmp_path / "bare.pdbqt"
        bare.write_text("ATOM      1  C   LIG A   1       0.0   0.0   0.0  0.00  0.00     0.0 C\n")
        with pytest.raises(ValueError, match="TORSDOF"):
            torsional_freedom(bare)

    def test_the_search_settings_are_written_not_implied(self, adapter, job, tmp_path):
        """A run records the search it actually performed."""
        dpf = adapter.write_dpf(job, tmp_path).read_text()
        for key, value in GA_DEFAULTS.items():
            assert f"{key} {value}" in dpf

    def test_settings_can_be_overridden_per_job(self, adapter, tmp_path):
        job = Job(
            complex_id="x",
            receptor=RECEPTOR,
            ligand=LIGAND,
            center=(0, 0, 0),
            size=(10, 10, 10),
            seed=1,
            exhaustiveness=8,
            cpu=1,
            extra={"ga_run": 50},
        )
        assert "ga_run 50" in adapter.write_dpf(job, tmp_path).read_text()

    def test_the_dpf_ends_with_analysis(self, adapter, job, tmp_path):
        """Without it AutoDock4 writes no RANKING rows, and the parser has
        nothing to read."""
        assert adapter.write_dpf(job, tmp_path).read_text().rstrip().endswith("analysis")


class TestGridPoints:
    def test_points_are_even(self):
        """AutoGrid4 builds the grid outwards from a centre point."""
        for size in (10.0, 11.0, 15.5, 20.0):
            assert grid_points(size, 0.375) % 2 == 0

    def test_an_oversized_box_is_refused_not_clamped(self):
        """Clamping would dock a smaller volume than configured and report
        it as though the request had been honoured."""
        with pytest.raises(ValueError, match=str(MAX_POINTS)):
            grid_points(60.0, 0.375)

    def test_a_coarser_spacing_makes_the_same_box_expressible(self):
        assert grid_points(60.0, 0.6) <= MAX_POINTS


class TestDlgParsing:
    def _parse(self, adapter, job, workdir, text, returncode=0):
        (workdir / f"{job.slug}.dlg").write_text(text)
        return adapter.parse(job, workdir, returncode, "", "")

    def test_ranked_poses_are_read_in_order(self, adapter, job, tmp_path):
        result = self._parse(adapter, job, tmp_path, DLG)
        assert result.outcome is Outcome.OK
        assert [pose.rank for pose in result.poses] == [1, 2, 3]
        assert [pose.affinity for pose in result.poses] == [-11.62, -10.04, -8.71]

    def test_the_rmsd_columns_are_autodock4s_own_not_accuracy(self, adapter, job, tmp_path):
        """They are cluster RMSD and RMSD to AutoDock4's reference, which is
        not the crystal pose. Accuracy is rmsd.py's job."""
        result = self._parse(adapter, job, tmp_path, DLG)
        assert result.poses[0].rmsd_lb == 0.00
        assert result.poses[0].rmsd_ub == 1.23

    def test_a_missing_dlg_is_no_pose_not_a_crash(self, adapter, job, tmp_path):
        result = adapter.parse(job, tmp_path, 0, "", "")
        assert result.outcome is Outcome.NO_POSE
        assert ".dlg" in result.detail

    def test_a_dlg_without_ranking_rows_is_a_parse_error(self, adapter, job, tmp_path):
        result = self._parse(adapter, job, tmp_path, "AutoDock 4.2.6\nnothing here\n")
        assert result.outcome is Outcome.PARSE_ERROR
        assert "analysis" in result.detail

    def test_a_nonzero_exit_with_no_poses_is_not_called_a_parse_error(self, adapter, job, tmp_path):
        """The engine declining is a different event from output it cannot
        read."""
        result = self._parse(adapter, job, tmp_path, "failed\n", returncode=1)
        assert result.outcome is Outcome.NO_POSE

    def test_prose_mentioning_ranking_is_not_parsed_as_a_pose(self, adapter, job, tmp_path):
        text = DLG + "\nSee the RANKING table above for details.\n"
        assert len(self._parse(adapter, job, tmp_path, text).poses) == 3


class TestItSaysItIsUnvalidated:
    def test_describe_reports_adapter_validated_false(self, adapter):
        """The issue asks for a published AutoDock4 result to be reproduced
        before any comparison from this adapter is trusted. It has not been,
        so every manifest and every report carries that."""
        assert adapter.describe()["adapter_validated"] is False

    def test_describe_records_the_search_settings(self, adapter):
        assert adapter.describe()["ga_defaults"] == GA_DEFAULTS
        assert adapter.describe()["scoring"] == "ad4"
