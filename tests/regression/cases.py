"""The regression case set: loading it, and running one.

Shared by the pytest runner and the baseline generator, so a case can never be
run one way to record it and another way to check it. That failure mode is
silent and total: the suite passes forever while testing nothing.
"""

from __future__ import annotations

import hashlib
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_FILE = Path(__file__).parent / "cases.yaml"
BASELINE_FILE = Path(__file__).parent / "baseline.json"

#: Modes that write their result somewhere other than --out, or not at all.
NO_POSE_FILE = {"score_only"}


@dataclass(frozen=True)
class Case:
    id: str
    ligands: tuple[str, ...]
    seed: int
    cpu: int
    exhaustiveness: int
    scoring: str = "vina"
    mode: str | None = None
    receptor: str | None = None
    flex: str | None = None
    maps: str | None = None
    box: tuple[float, ...] | None = None
    #: --batch docks each ligand on its own, writing to --dir. Several
    #: --ligand arguments dock them together, into one --out. Different
    #: searches, so both are worth a case.
    batch: bool = False

    def command(self, vina: Path, out: Path) -> list[str]:
        argv = [str(vina), "--seed", str(self.seed), "--cpu", str(self.cpu)]
        if self.scoring != "vina":
            argv += ["--scoring", self.scoring]
        if self.maps:
            argv += ["--maps", str(REPO_ROOT / self.maps)]
        if self.receptor:
            argv += ["--receptor", str(REPO_ROOT / self.receptor)]
        if self.flex:
            argv += ["--flex", str(REPO_ROOT / self.flex)]
        flag = "--batch" if self.batch else "--ligand"
        argv += [flag] + [str(REPO_ROOT / lig) for lig in self.ligands]
        if self.box:
            names = ("center_x", "center_y", "center_z", "size_x", "size_y", "size_z")
            for name, value in zip(names, self.box, strict=True):
                argv += [f"--{name}", repr(value)]
        if self.mode:
            argv += [f"--{self.mode}"]
        else:
            argv += ["--exhaustiveness", str(self.exhaustiveness)]
        if self.mode not in NO_POSE_FILE:
            # --batch writes one file per ligand into a directory; everything
            # else, including several ligands docked together, writes one file.
            argv += ["--dir", str(out.parent)] if self.batch else ["--out", str(out)]
        return argv


def _box_from(path: Path) -> tuple[float, ...]:
    values = {}
    for line in path.read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = float(value)
    return tuple(
        values[k] for k in ("center_x", "center_y", "center_z", "size_x", "size_y", "size_z")
    )


def load(path: Path = CASES_FILE) -> list[Case]:
    raw = yaml.safe_load(path.read_text())
    defaults = raw.get("defaults", {})
    by_id: dict[str, dict] = {}
    cases = []
    for entry in raw["cases"]:
        merged = dict(defaults)
        if "like" in entry:
            merged.update(by_id[entry["like"]])
        merged.update({k: v for k, v in entry.items() if k != "like"})
        by_id[merged["id"]] = {k: v for k, v in merged.items() if k != "id"}

        ligands = merged.get("ligands") or [merged["ligand"]]
        box = merged.get("box")
        cases.append(
            Case(
                id=merged["id"],
                ligands=tuple(ligands),
                seed=int(merged["seed"]),
                cpu=int(merged["cpu"]),
                exhaustiveness=int(merged["exhaustiveness"]),
                scoring=merged.get("scoring", "vina"),
                mode=merged.get("mode"),
                receptor=merged.get("receptor"),
                flex=merged.get("flex"),
                maps=merged.get("maps"),
                box=_box_from(REPO_ROOT / box) if box else None,
                batch=bool(merged.get("batch", False)),
            )
        )
    return cases


@dataclass
class Pose:
    affinity: float
    rmsd_lower: float
    rmsd_upper: float
    #: Coordinates as written, digested. Storing 30 000 numbers per case would
    #: make the baseline unreadable; storing none would let a pose move without
    #: its energy changing, which is exactly the drift this suite exists for.
    coordinates: str = ""
    atoms: int = 0


@dataclass
class Observation:
    """What one case produced. Energies in full; geometry by digest."""

    returncode: int
    poses: list[Pose] = field(default_factory=list)
    #: `--score_only` and `--randomize_only` report on stdout rather than in a
    #: pose file, so their numbers are read from there.
    reported: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "returncode": self.returncode,
            "poses": [
                {
                    "affinity": pose.affinity,
                    "rmsd_lower": pose.rmsd_lower,
                    "rmsd_upper": pose.rmsd_upper,
                    "atoms": pose.atoms,
                    "coordinates": pose.coordinates,
                }
                for pose in self.poses
            ],
            "reported": self.reported,
        }


def _digest(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _parse_poses(text: str) -> list[Pose]:
    poses: list[Pose] = []
    current: Pose | None = None
    coords: list[str] = []
    for line in text.splitlines():
        if line.startswith("MODEL"):
            current, coords = Pose(0.0, 0.0, 0.0), []
        elif line.startswith("REMARK VINA RESULT:") and current is not None:
            values = [float(v) for v in line.split(":", 1)[1].split()]
            current.affinity, current.rmsd_lower, current.rmsd_upper = values[:3]
        elif line.startswith(("ATOM", "HETATM")) and current is not None:
            # Columns 31-54 are x, y and z, each to three decimals. This is
            # exactly as written: see the honesty note in test_regression.py.
            coords.append(line[30:54])
        elif line.startswith("ENDMDL") and current is not None:
            current.atoms = len(coords)
            current.coordinates = _digest(coords)
            poses.append(current)
            current = None

    if poses:
        return poses

    # `--randomize_only` writes a bare conformer: no MODEL wrapper, no
    # REMARK VINA RESULT, just atoms. Its geometry is the whole result, and
    # it is the output #92 fixed, so refusing to read it would leave that fix
    # unpinned -- which is how a fix quietly comes undone.
    bare = [line[30:54] for line in text.splitlines() if line.startswith(("ATOM", "HETATM"))]
    if bare:
        return [Pose(0.0, 0.0, 0.0, coordinates=_digest(bare), atoms=len(bare))]
    return []


#: Numbers Vina prints that are not in a pose file. The label is kept with the
#: value so a baseline diff says which number moved.
_REPORTED = (
    ("estimated_free_energy", "Estimated Free Energy of Binding"),
    ("final_intermolecular", "(1) Final Intermolecular Energy"),
    ("final_total_internal", "(2) Final Total Internal Energy"),
    ("torsional_free_energy", "(3) Torsional Free Energy"),
    ("unbound_system", "(4) Unbound System's Energy"),
)


def _parse_reported(text: str) -> dict[str, float]:
    found: dict[str, float] = {}
    for line in text.splitlines():
        for key, label in _REPORTED:
            if line.strip().startswith(label):
                tail = line.split(":", 1)[-1].split()
                if tail:
                    found[key] = float(tail[0])
    return found


def run(case: Case, vina: Path, timeout: int = 600) -> Observation:
    with tempfile.TemporaryDirectory() as workdir:
        out = Path(workdir) / "out.pdbqt"
        result = subprocess.run(
            case.command(vina, out),
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=workdir,
        )
        observation = Observation(returncode=result.returncode)
        observation.reported = _parse_reported(result.stdout)
        for produced in sorted(Path(workdir).glob("*.pdbqt")):
            observation.poses += _parse_poses(produced.read_text())
        return observation
