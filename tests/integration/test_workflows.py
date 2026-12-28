"""Each documented docking workflow, run end to end.

Structural assertions only. These tests answer "does this still work", not
"does it still give the same answer" — the second is #14's job, and conflating
them produces a suite that fails for two reasons and explains neither.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pdbqt
import pytest
from conftest import EXAMPLE, box_from_file


@dataclass(frozen=True)
class Workflow:
    name: str
    directory: str
    receptor: str
    ligands: tuple[str, ...]
    box: str
    flex: str | None = None

    @property
    def root(self) -> Path:
        return EXAMPLE / self.directory / "solution"

    def args(self) -> list[str]:
        args = ["--receptor", str(self.root / self.receptor)]
        if self.flex:
            args += ["--flex", str(self.root / self.flex)]
        args.append("--ligand")
        args += [str(self.root / ligand) for ligand in self.ligands]
        args += box_from_file(self.root / self.box)
        return args


WORKFLOWS = [
    Workflow(
        name="rigid",
        directory="basic_docking",
        receptor="1iep_receptor.pdbqt",
        ligands=("1iep_ligand.pdbqt",),
        box="1iep_receptor.box.txt",
    ),
    Workflow(
        name="flexible",
        directory="flexible_docking",
        receptor="1fpu_receptor_rigid.pdbqt",
        flex="1fpu_receptor_flex.pdbqt",
        ligands=("1iep_ligand.pdbqt",),
        box="1fpu_receptor.box.txt",
    ),
    Workflow(
        name="macrocycle",
        directory="docking_with_macrocycles",
        receptor="BACE_1_receptor.pdbqt",
        ligands=("BACE_1_ligand.pdbqt",),
        box="BACE_1_receptor_vina_box.txt",
    ),
    Workflow(
        name="multi-ligand",
        directory="mulitple_ligands_docking",
        receptor="5x72_receptor.pdbqt",
        ligands=("5x72_ligand_p59.pdbqt", "5x72_ligand_p69.pdbqt"),
        box="5x72_receptor.box.txt",
    ),
]

IDS = [w.name for w in WORKFLOWS]


@pytest.mark.slow
@pytest.mark.requires_engine
@pytest.mark.parametrize("workflow", WORKFLOWS, ids=IDS)
def test_workflow_produces_well_formed_poses(workflow, run_vina, standard_args, tmp_path):
    out = tmp_path / f"{workflow.name}_out.pdbqt"

    result = run_vina(*workflow.args(), *standard_args, "--out", out)

    assert result.ok, f"{workflow.name} docking failed\n{result}"
    poses = pdbqt.assert_well_formed(out)
    pdbqt.assert_ranked_by_affinity(poses)


@pytest.mark.slow
@pytest.mark.requires_engine
@pytest.mark.parametrize("workflow", WORKFLOWS, ids=IDS)
def test_workflow_respects_num_modes(workflow, run_vina, standard_args, tmp_path):
    """An argument that stops being passed through is exactly what unit tests
    cannot see and the regression suite would report as a changed number."""
    out = tmp_path / f"{workflow.name}_modes.pdbqt"

    result = run_vina(
        *workflow.args(),
        *standard_args,
        "--num_modes",
        "3",
        "--energy_range",
        "100",  # wide, so the cap is what binds
        "--out",
        out,
    )

    assert result.ok, f"{workflow.name} docking failed\n{result}"
    poses = pdbqt.parse(out)
    assert 1 <= len(poses) <= 3, f"--num_modes 3 produced {len(poses)} poses"


@pytest.mark.slow
@pytest.mark.requires_engine
def test_multi_ligand_keeps_both_ligands(run_vina, standard_args, tmp_path):
    """Two ligands in, one combined pose set out, with every atom present."""
    workflow = next(w for w in WORKFLOWS if w.name == "multi-ligand")
    out = tmp_path / "multi_out.pdbqt"

    result = run_vina(*workflow.args(), *standard_args, "--out", out)
    assert result.ok, f"multi-ligand docking failed\n{result}"

    poses = pdbqt.assert_well_formed(out)

    single = pdbqt.parse(workflow.root / "5x72_ligand_p59.pdbqt")[0]
    assert poses[0].atom_count > single.atom_count, (
        "the combined output has no more atoms than one of its two ligands"
    )


@pytest.mark.slow
@pytest.mark.requires_engine
def test_flexible_output_contains_the_side_chains(run_vina, standard_args, tmp_path):
    """Flexible docking must write the moved side chains, not only the ligand."""
    workflow = next(w for w in WORKFLOWS if w.name == "flexible")
    out = tmp_path / "flex_out.pdbqt"

    result = run_vina(*workflow.args(), *standard_args, "--out", out)
    assert result.ok, f"flexible docking failed\n{result}"

    poses = pdbqt.assert_well_formed(out)
    ligand = pdbqt.parse(workflow.root / "1iep_ligand.pdbqt")[0]
    assert poses[0].atom_count > ligand.atom_count, (
        "flexible output has no more atoms than the ligand alone, so the "
        "flexible side chains were not written"
    )
