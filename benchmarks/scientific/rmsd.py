"""Pose RMSD: fixed-frame, symmetry-aware, heavy atoms only.

The one rule this module exists to enforce
──────────────────────────────────────────

**Never align the pose to the reference before measuring it.**

Docking asks whether the predicted pose is in the right place. A metric that
superimposes the two molecules first has thrown that question away and is
answering a different one — whether the two have the same shape. A pose in
entirely the wrong pocket has the right shape.

RDKit's `GetBestRMS` aligns. It also mutates the probe it is given, so every
later measurement of the same molecule is wrong too. Reproduced here against
RDKit 2026.09.3, with a probe displaced 5 Å:

    CalcRMS before GetBestRMS : 5.0
    GetBestRMS                : 0.0     <- a 5 Å error, scored perfect
    CalcRMS after  GetBestRMS : 0.0     <- the probe is now mutated

Both numbers are catastrophic for a docking benchmark. The first turns every
wrong pose into a correct one; the second silently corrupts anything measured
afterwards. `CalcRMS` does symmetry correction without aligning and without
mutating, which is what pose accuracy needs.

Symmetry correction is still required: the two oxygens of a carboxylate are
chemically indistinguishable, so a pose that swaps them is the same pose.
Scoring it 1.56 Å instead of 0.0 Å would make a correct answer look wrong,
and symmetric groups are present in most ligands.

This module therefore does both, and neither more nor less: symmetry yes,
alignment no.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from rdkit import Chem, RDLogger
from rdkit.Chem import rdMolAlign

# RDKit narrates sanitisation to stderr. A benchmark run that buries its own
# output in chemistry warnings is harder to read, and the failures that matter
# are reported as values below, not as log lines.
RDLogger.DisableLog("rdApp.*")


class RmsdFailure(str, Enum):
    """Why an RMSD could not be computed.

    A pose that cannot be measured is a data point, not a row to drop. Each of
    these means something different about the engine or the inputs, and
    collapsing them into "no result" loses that.
    """

    UNREADABLE_POSE = "unreadable_pose"
    UNREADABLE_REFERENCE = "unreadable_reference"
    DIFFERENT_MOLECULE = "different_molecule"
    NO_HEAVY_ATOMS = "no_heavy_atoms"


@dataclass(frozen=True)
class RmsdResult:
    value: float | None
    failure: RmsdFailure | None = None
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.value is not None


def heavy_atoms_only(molecule: Chem.Mol) -> Chem.Mol:
    """Strip hydrogens.

    Hydrogen positions are not determined by most crystal structures, so
    including them measures the placement of atoms the reference does not
    actually know about.
    """
    return Chem.RemoveHs(molecule)


def pose_rmsd(pose: Chem.Mol | None, reference: Chem.Mol | None) -> RmsdResult:
    """Symmetry-aware heavy-atom RMSD in the fixed reference frame.

    Neither argument is modified.
    """
    if pose is None:
        return RmsdResult(None, RmsdFailure.UNREADABLE_POSE, "pose could not be read")
    if reference is None:
        return RmsdResult(None, RmsdFailure.UNREADABLE_REFERENCE, "reference could not be read")

    probe = heavy_atoms_only(pose)
    target = heavy_atoms_only(reference)

    if probe.GetNumAtoms() == 0 or target.GetNumAtoms() == 0:
        return RmsdResult(None, RmsdFailure.NO_HEAVY_ATOMS, "no heavy atoms")

    if probe.GetNumAtoms() != target.GetNumAtoms():
        return RmsdResult(
            None,
            RmsdFailure.DIFFERENT_MOLECULE,
            f"{probe.GetNumAtoms()} heavy atoms in the pose, "
            f"{target.GetNumAtoms()} in the reference",
        )

    try:
        # CalcRMS, never GetBestRMS. See this module's docstring: GetBestRMS
        # aligns the probe onto the reference, which answers a question about
        # shape rather than about position, and mutates the probe as well.
        #
        # Copies are passed anyway, so that a future RDKit change to CalcRMS
        # cannot quietly start modifying a caller's molecules.
        value = rdMolAlign.CalcRMS(Chem.Mol(probe), Chem.Mol(target))
    except RuntimeError as error:
        # Raised when no substructure match exists, i.e. the two are not the
        # same molecule however many atoms they have.
        return RmsdResult(None, RmsdFailure.DIFFERENT_MOLECULE, str(error))

    return RmsdResult(float(value))


def read_sdf(path) -> Chem.Mol | None:
    supplier = Chem.SDMolSupplier(str(path), removeHs=False, sanitize=True)
    for molecule in supplier:
        if molecule is not None:
            return molecule
    return None
