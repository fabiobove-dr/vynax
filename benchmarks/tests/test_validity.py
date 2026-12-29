"""Physical validity checking (#23).

The cases that matter are the ones where accuracy and validity disagree. A
pose with a perfect RMSD and a bond length no bond takes must not be a hit,
and a complex whose rank 1 is accurate-but-impossible and whose rank 2 is
valid-but-wrong must not be rescued by adding the two up.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCHMARKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCHMARKS))

pytest.importorskip("posebusters", reason="validity needs posebusters")
pytest.importorskip("rdkit", reason="validity needs RDKit")

from rdkit import Chem  # noqa: E402
from rdkit.Chem import AllChem  # noqa: E402
from scientific.validity import (  # noqa: E402
    AssessedPose,
    PoseValidity,
    ValidityChecker,
    accurate_and_valid,
    summarise,
)

REPO_ROOT = BENCHMARKS.parent
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"


def embed(smiles: str = ASPIRIN, shift: float = 0.0) -> Chem.Mol:
    molecule = Chem.AddHs(Chem.MolFromSmiles(smiles))
    AllChem.EmbedMolecule(molecule, randomSeed=42)
    AllChem.MMFFOptimizeMolecule(molecule)
    if shift:
        conformer = molecule.GetConformer()
        for index in range(molecule.GetNumAtoms()):
            point = conformer.GetAtomPosition(index)
            conformer.SetAtomPosition(index, (point.x + shift, point.y, point.z))
    return molecule


def stretched(factor: float = 3.0) -> Chem.Mol:
    """Aspirin with every atom pushed away from the centroid.

    Every bond then has a length no bond takes, which is a pose that is wrong
    in a way RMSD alone would not necessarily catch and a chemist would reject
    instantly.
    """
    molecule = embed()
    conformer = molecule.GetConformer()
    points = [conformer.GetAtomPosition(i) for i in range(molecule.GetNumAtoms())]
    cx = sum(p.x for p in points) / len(points)
    cy = sum(p.y for p in points) / len(points)
    cz = sum(p.z for p in points) / len(points)
    for index, point in enumerate(points):
        conformer.SetAtomPosition(
            index,
            (
                cx + (point.x - cx) * factor,
                cy + (point.y - cy) * factor,
                cz + (point.z - cz) * factor,
            ),
        )
    return molecule


def verdict(**checks: bool) -> PoseValidity:
    return PoseValidity(checks=checks)


class TestTheConfigurationThatIsRefused:
    """Two RMSD definitions reaching one report is the ambiguity to avoid."""

    def test_redock_is_refused_and_says_why(self):
        with pytest.raises(ValueError, match="second RMSD definition"):
            ValidityChecker(config="redock")

    def test_dock_and_mol_are_allowed(self):
        assert ValidityChecker(config="mol").config == "mol"
        assert ValidityChecker(config="dock").config == "dock"

    def test_dock_without_a_receptor_is_refused_rather_than_guessed(self):
        with pytest.raises(ValueError, match="needs the receptor"):
            ValidityChecker(config="dock").check([embed()])


class TestCheckingRealMolecules:
    def test_a_relaxed_conformer_is_valid(self):
        [result] = ValidityChecker(config="mol").check([embed()])
        assert result.valid, result.failures

    def test_impossible_geometry_is_caught(self):
        """Every bond three times too long."""
        [result] = ValidityChecker(config="mol").check([stretched()])
        assert not result.valid
        assert "bond_lengths" in result.failures

    def test_a_pose_far_from_the_protein_fails_the_pocket_checks(self):
        """Valid chemistry, impossible as a docked pose."""
        checker = ValidityChecker(config="dock")
        [result] = checker.check([embed()], receptor=embed("CCCCCCCCCC", shift=40.0))
        assert not result.valid
        assert "protein-ligand_maximum_distance" in result.failures

    def test_order_is_preserved(self):
        """The engine's ranking is part of what is being measured."""
        results = ValidityChecker(config="mol").check([embed(), stretched(), embed()])
        assert [r.valid for r in results] == [True, False, True]

    def test_no_poses_is_no_verdicts_not_an_error(self):
        assert ValidityChecker(config="mol").check([]) == []


class TestLoadingIsNotValidity:
    """A broken file is a parser problem, not an engine producing bad poses."""

    def test_a_pose_that_would_not_load_is_marked_unassessable(self):
        broken = verdict(mol_pred_loaded=False, sanitization=False, bond_lengths=True)
        assert not broken.loaded
        assert not broken.valid
        assert "not assessable" in str(broken)

    def test_a_loaded_pose_that_fails_a_geometry_check_is_invalid(self):
        bad = verdict(mol_pred_loaded=True, sanitization=True, bond_lengths=False)
        assert bad.loaded
        assert not bad.valid
        assert str(bad).startswith("invalid:")

    def test_an_empty_verdict_is_not_valid(self):
        """Nothing was checked, so nothing passed."""
        assert not verdict().valid


class TestSummary:
    def test_poses_with_no_verdict_stay_in_the_denominator(self):
        """An engine scored only on the poses it produced is scored on its own subset."""
        summary = summarise([verdict(a=True), verdict(a=True), None, None])
        assert summary.attempted == 4
        assert summary.assessed == 2
        assert summary.unassessable == 2
        assert summary.valid.value == pytest.approx(0.5)

    def test_a_crash_before_any_pose_still_counts(self):
        summary = summarise([verdict(a=True)], attempted=4)
        assert summary.valid.value == pytest.approx(0.25)

    def test_per_check_rates_are_worst_first(self):
        """Failures concentrated in one check are the useful finding."""
        summary = summarise(
            [
                verdict(internal_energy=False, bond_lengths=True),
                verdict(internal_energy=False, bond_lengths=True),
                verdict(internal_energy=False, bond_lengths=False),
            ]
        )
        assert next(iter(summary.failure_rates)) == "internal_energy"
        assert summary.failure_rates["internal_energy"].value == pytest.approx(1.0)
        assert summary.failure_rates["bond_lengths"].value == pytest.approx(1 / 3)

    def test_the_summary_names_the_failing_checks(self):
        text = str(summarise([verdict(internal_energy=False)]))
        assert "internal_energy" in text
        assert "worst first" in text

    def test_nothing_assessed_is_not_a_division_by_zero(self):
        summary = summarise([None, None])
        assert summary.assessed == 0
        assert summary.failure_rates == {}


class TestAccurateAndValid:
    """The headline number, and why it is not the product of two rates."""

    def good(self, rmsd: float) -> AssessedPose:
        return AssessedPose(rmsd=rmsd, validity=verdict(bond_lengths=True))

    def impossible(self, rmsd: float) -> AssessedPose:
        return AssessedPose(rmsd=rmsd, validity=verdict(bond_lengths=False))

    def test_an_accurate_valid_pose_is_a_hit(self):
        accuracy = accurate_and_valid([[self.good(0.8)]])
        assert accuracy.success[2.0].value == pytest.approx(1.0)

    def test_an_accurate_but_impossible_pose_is_not_a_hit(self):
        """The pose a chemist would refuse, with a perfect RMSD."""
        accuracy = accurate_and_valid([[self.impossible(0.3)]])
        assert accuracy.success[2.0].value == pytest.approx(0.0)
        assert accuracy.attempted == 1

    def test_a_valid_but_wrong_pose_is_not_a_hit(self):
        assert accurate_and_valid([[self.good(6.0)]]).success[2.0].value == pytest.approx(0.0)

    def test_both_must_hold_on_the_same_pose(self):
        """#56's open criterion, and the reason this function exists.

        Rank 1 is accurate and impossible; rank 2 is valid and 6 A away.
        Accuracy alone says 100%, validity alone says 100%, and there is no
        single pose anybody could be handed.
        """
        complex_poses = [self.impossible(0.3), self.good(6.0)]
        assert accurate_and_valid([complex_poses], n=2).success[2.0].value == pytest.approx(0.0)

    def test_an_invalid_rank_1_still_occupies_rank_1(self):
        """Masked, not filtered: a complex rescued by rank 3 fails top-1."""
        poses = [self.impossible(0.3), self.impossible(0.4), self.good(0.9)]
        assert accurate_and_valid([poses], n=1).success[2.0].value == pytest.approx(0.0)
        assert accurate_and_valid([poses], n=3).success[2.0].value == pytest.approx(1.0)

    def test_a_pose_with_no_verdict_cannot_be_a_hit(self):
        """An unassessed pose is not a valid one."""
        unknown = AssessedPose(rmsd=0.5, validity=None)
        assert accurate_and_valid([[unknown]]).success[2.0].value == pytest.approx(0.0)

    def test_failures_stay_in_the_denominator(self):
        accuracy = accurate_and_valid([[self.good(0.5)], []], attempted=4)
        assert accuracy.attempted == 4
        assert accuracy.success[2.0].value == pytest.approx(0.25)


class TestAgainstARealComplex:
    """One case that is not constructed, from the example inputs."""

    LIGAND = REPO_ROOT / "example" / "hydrated_docking" / "data" / "1uw6_ligand.sdf"
    RECEPTOR = REPO_ROOT / "example" / "hydrated_docking" / "data" / "1uw6_receptorH.pdb"

    @pytest.mark.skipif(not LIGAND.is_file(), reason="example inputs not present")
    def test_a_crystal_ligand_in_its_own_receptor_is_valid(self):
        """If this fails, the integration is wrong, not the crystal structure."""
        ligand = Chem.SDMolSupplier(str(self.LIGAND), removeHs=False)[0]
        receptor = Chem.MolFromPDBFile(str(self.RECEPTOR), removeHs=False, sanitize=False)
        assert ligand is not None and receptor is not None

        [result] = ValidityChecker(config="dock").check([ligand], receptor=receptor)
        assert result.valid, result.failures
