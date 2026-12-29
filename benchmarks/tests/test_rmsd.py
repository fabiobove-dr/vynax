"""Conformance tests for pose RMSD (#22, #56).

These are not tests that the arithmetic works. They are tests that the metric
answers the question docking actually asks -- is the pose in the right place --
and keeps answering it when the obvious implementation would not.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

rdkit = pytest.importorskip("rdkit", reason="RMSD needs RDKit")

from rdkit import Chem  # noqa: E402
from rdkit.Chem import rdMolAlign  # noqa: E402
from scientific.rmsd import RmsdFailure, pose_rmsd  # noqa: E402


def with_coordinates(smiles: str, coordinates: list[tuple[float, float, float]]) -> Chem.Mol:
    molecule = Chem.MolFromSmiles(smiles)
    molecule.AddConformer(Chem.Conformer(molecule.GetNumAtoms()))
    for index, position in enumerate(coordinates):
        molecule.GetConformer().SetAtomPosition(index, position)
    return molecule


ACETATE = "CC(=O)[O-]"
ACETATE_COORDINATES = [(0.0, 0.0, 0.0), (1.5, 0.0, 0.0), (2.2, 1.1, 0.0), (2.2, -1.1, 0.0)]


@pytest.fixture
def acetate() -> Chem.Mol:
    return with_coordinates(ACETATE, ACETATE_COORDINATES)


def shifted(molecule: Chem.Mol, dx: float) -> Chem.Mol:
    moved = Chem.Mol(molecule)
    for index in range(molecule.GetNumAtoms()):
        x, y, z = molecule.GetConformer().GetAtomPosition(index)
        moved.GetConformer().SetAtomPosition(index, (x + dx, y, z))
    return moved


class TestSymmetry:
    """A pose that swaps chemically equivalent atoms is the same pose."""

    def test_swapped_carboxylate_oxygens_are_the_same_pose(self, acetate):
        swapped = with_coordinates(
            ACETATE,
            [
                ACETATE_COORDINATES[0],
                ACETATE_COORDINATES[1],
                ACETATE_COORDINATES[3],
                ACETATE_COORDINATES[2],
            ],
        )
        result = pose_rmsd(swapped, acetate)
        assert result.ok
        assert result.value == pytest.approx(0.0, abs=1e-9)

    def test_without_symmetry_the_same_pose_would_look_wrong(self, acetate):
        """What the naive index-wise RMSD would have reported: 1.56 Å, i.e.
        a correct pose scored as a near-miss. Symmetric groups are present in
        most ligands, so this is not a corner case."""
        swapped = with_coordinates(
            ACETATE,
            [
                ACETATE_COORDINATES[0],
                ACETATE_COORDINATES[1],
                ACETATE_COORDINATES[3],
                ACETATE_COORDINATES[2],
            ],
        )
        naive = rdMolAlign.CalcRMS(
            Chem.RemoveHs(swapped),
            Chem.RemoveHs(acetate),
            map=[[(0, 0), (1, 1), (2, 2), (3, 3)]],
        )
        assert naive > 1.5

    def test_benzene_ring_rotation_is_the_same_pose(self):
        """A six-fold symmetric ring rotated onto itself."""
        import math

        positions = [
            (1.4 * math.cos(i * math.pi / 3), 1.4 * math.sin(i * math.pi / 3), 0.0)
            for i in range(6)
        ]
        benzene = with_coordinates("c1ccccc1", positions)
        rotated = with_coordinates("c1ccccc1", positions[1:] + positions[:1])
        assert pose_rmsd(rotated, benzene).value == pytest.approx(0.0, abs=1e-9)


class TestFixedFrame:
    """#56: the metric must not align the pose onto the reference.

    Aligning answers a question about shape. Docking asks about position.
    """

    def test_a_displaced_pose_is_not_forgiven(self, acetate):
        assert pose_rmsd(shifted(acetate, 5.0), acetate).value == pytest.approx(5.0)

    def test_GetBestRMS_would_have_scored_that_pose_perfect(self, acetate):
        """The failure this module exists to prevent, asserted so that nobody
        'simplifies' pose_rmsd into GetBestRMS later.

        A pose 5 Å from the reference -- a different pocket -- scores zero
        to within numerical noise."""
        displaced = shifted(acetate, 5.0)
        wrong = rdMolAlign.GetBestRMS(Chem.Mol(displaced), Chem.Mol(acetate))
        assert wrong < 1e-6
        assert pose_rmsd(displaced, acetate).value == pytest.approx(5.0)

    def test_GetBestRMS_mutates_its_probe(self, acetate):
        """The second half of #56, and the more insidious half: after one
        GetBestRMS call the molecule itself has moved, so every later
        measurement of it is wrong too."""
        displaced = shifted(acetate, 5.0)
        before = rdMolAlign.CalcRMS(displaced, acetate)
        rdMolAlign.GetBestRMS(displaced, acetate)
        after = rdMolAlign.CalcRMS(displaced, acetate)

        assert before == pytest.approx(5.0)
        assert after < 1e-6
        assert before != after

    def test_pose_rmsd_does_not_mutate_its_arguments(self, acetate):
        displaced = shifted(acetate, 5.0)
        first = pose_rmsd(displaced, acetate).value
        second = pose_rmsd(displaced, acetate).value
        assert first == second == pytest.approx(5.0)


class TestFailuresAreReported:
    def test_an_unreadable_pose_is_a_named_failure(self, acetate):
        result = pose_rmsd(None, acetate)
        assert result.failure is RmsdFailure.UNREADABLE_POSE
        assert not result.ok

    def test_a_different_molecule_is_not_measured(self, acetate):
        result = pose_rmsd(Chem.MolFromSmiles("CCO"), acetate)
        assert result.failure is RmsdFailure.DIFFERENT_MOLECULE

    def test_hydrogens_are_excluded(self, acetate):
        """Most crystal structures do not determine hydrogen positions, so
        including them measures atoms the reference does not know about."""
        with_hydrogens = Chem.AddHs(acetate, addCoords=True)
        assert pose_rmsd(with_hydrogens, acetate).value == pytest.approx(0.0, abs=1e-9)
