"""A minimal PDBQT reader, for asserting that output is well-formed.

Deliberately not a general parser. It knows only what these tests need to
check, and it is strict: a field that cannot be read is an error rather than a
silently skipped line, because a test that quietly parses nothing passes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Vina writes its scores as `REMARK VINA RESULT:  -12.345  0.000  0.000`
_RESULT = re.compile(
    r"^REMARK\s+VINA\s+RESULT:\s+"
    r"(?P<affinity>-?\d+\.\d+)\s+"
    r"(?P<rmsd_lb>-?\d+\.\d+)\s+"
    r"(?P<rmsd_ub>-?\d+\.\d+)"
)


@dataclass
class Pose:
    """One MODEL block."""

    number: int
    affinity: float | None = None
    rmsd_lower: float | None = None
    rmsd_upper: float | None = None
    atoms: list[tuple[str, float, float, float]] = field(default_factory=list)

    @property
    def atom_count(self) -> int:
        return len(self.atoms)


def parse(path: Path) -> list[Pose]:
    """Read every MODEL block from a PDBQT file.

    A file with no MODEL records is treated as a single implicit pose, which
    is what the engine writes for `--score_only` and for single-pose output.
    """
    text = path.read_text()
    poses: list[Pose] = []
    current: Pose | None = None
    implicit = Pose(number=1)

    for line in text.splitlines():
        if line.startswith("MODEL"):
            parts = line.split()
            number = int(parts[1]) if len(parts) > 1 else len(poses) + 1
            current = Pose(number=number)
        elif line.startswith("ENDMDL"):
            if current is None:
                raise ValueError(f"{path}: ENDMDL without MODEL")
            poses.append(current)
            current = None
        else:
            target = current if current is not None else implicit

            match = _RESULT.match(line)
            if match:
                target.affinity = float(match["affinity"])
                target.rmsd_lower = float(match["rmsd_lb"])
                target.rmsd_upper = float(match["rmsd_ub"])
            elif line.startswith(("ATOM", "HETATM")):
                # Columns are fixed-width in PDB; PDBQT keeps the same layout.
                name = line[12:16].strip()
                x = float(line[30:38])
                y = float(line[38:46])
                z = float(line[46:54])
                target.atoms.append((name, x, y, z))

    if current is not None:
        raise ValueError(f"{path}: MODEL without ENDMDL")

    if not poses and implicit.atoms:
        poses.append(implicit)

    return poses


def assert_well_formed(path: Path, *, min_poses: int = 1) -> list[Pose]:
    """Assert the structural invariants every Vina output must satisfy."""
    assert path.is_file(), f"{path} was not written"
    assert path.stat().st_size > 0, f"{path} is empty"

    poses = parse(path)
    assert len(poses) >= min_poses, (
        f"{path}: expected at least {min_poses} pose(s), got {len(poses)}"
    )

    for pose in poses:
        assert pose.atom_count > 0, f"{path}: pose {pose.number} has no atoms"

        # Every pose must carry coordinates that are real numbers. NaN is the
        # failure this catches: it propagates silently through scoring and
        # writes out as 'nan', which a less strict reader would accept.
        for name, x, y, z in pose.atoms:
            for value, axis in ((x, "x"), (y, "y"), (z, "z")):
                assert value == value, f"{path}: pose {pose.number} atom {name} has NaN {axis}"
                assert abs(value) < 1e6, (
                    f"{path}: pose {pose.number} atom {name} has absurd {axis}={value}"
                )

    # Every pose must have the same atoms: a search that changes the molecule
    # is a bug, not a pose.
    counts = {pose.atom_count for pose in poses}
    assert len(counts) == 1, f"{path}: poses have differing atom counts {sorted(counts)}"

    return poses


def assert_ranked_by_affinity(poses: list[Pose]) -> None:
    """Poses must be written best-first.

    Structural, not numerical: it asserts the ordering the output format
    promises, never a particular energy.
    """
    affinities = [p.affinity for p in poses if p.affinity is not None]
    assert affinities, "no pose carried a VINA RESULT remark"
    assert affinities == sorted(affinities), f"poses are not ranked best-first: {affinities}"
