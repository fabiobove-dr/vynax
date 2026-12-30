"""AutoDock4 and AutoGrid4, driven as external executables.

AutoDock4 is the independent reference point. Without it every comparison is
Vina against itself, and the benchmark can only measure drift rather than
quality.

**No AutoDock4 source is in this repository and none ever will be.** AutoDock4
and AutoGrid4 are GPL-2.0; they are located on the host and run as separate
processes over their documented file interface. That process boundary is what
keeps the Vynax engine Apache-2.0, and porting a routine out of AutoDock4 into
`src/` would be a licensing incident rather than a feature.

Three things here are not obvious
─────────────────────────────────

**Two processes, timed separately.** AutoGrid4 builds the maps, AutoDock4
docks against them. Reporting one figure would hide the trade: a docking
speed-up that doubles map generation is not a speed-up. They appear as `maps`
and `docking` in every result row.

**Exhaustiveness is not translated, on purpose.** Vina searches with Monte
Carlo and `--exhaustiveness`; AutoDock4 uses a genetic algorithm parameterised
by population size, generations and energy evaluations. There is no principled
conversion between them, and inventing one would bury a judgement inside a
constant. Each engine runs at its own published defaults, and equal-effort
comparison is done where it can be seen -- at equal wall-clock time, by the
comparison layer. The defaults used are written into the DPF, so every run
carries the settings it was produced with.

**The adapter declares that it has never been validated.** The issue asks for
a published AutoDock4 result to be reproduced before any comparison from this
adapter is trusted. That has not been done -- the binaries are not present on
the machine this was written on -- so `describe()` reports
`adapter_validated: false`, which lands in the manifest and in every report.
A parser that has only ever seen a constructed fixture is a plausible source
of wrong numbers, and the way that bites is silently.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from runner.adapter import Adapter, Job, Outcome, Pose, Result
from runner.provenance import binary_identity

#: AutoDock4's own default grid spacing, in angstroms.
DEFAULT_SPACING = 0.375

#: AutoGrid4 refuses more than this many points along an axis.
MAX_POINTS = 126

#: AutoDock4's published Lamarckian GA defaults. Written into the DPF rather
#: than left implicit, so a run records the search it actually performed.
GA_DEFAULTS = {
    "ga_pop_size": 150,
    "ga_num_evals": 2500000,
    "ga_num_generations": 27000,
    "ga_elitism": 1,
    "ga_mutation_rate": 0.02,
    "ga_crossover_rate": 0.8,
    "ga_window_size": 10,
    "sw_max_its": 300,
    "sw_max_succ": 4,
    "sw_max_fail": 4,
    "sw_rho": 1.0,
    "sw_lb_rho": 0.01,
    "ls_search_freq": 0.06,
    "ga_run": 10,
}

#: AutoDock4 prints its ranked results with this trailing token precisely so
#: they can be extracted. Using it rather than inventing a parse of the
#: surrounding ASCII table is the difference between reading the output and
#: guessing at it.
#:   rank | sub-rank | run | binding energy | cluster RMSD | reference RMSD |RANKING
RANKING_ROW = re.compile(
    r"^\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(-?\d+\.\d+)\s*\|"
    r"\s*(-?\d+\.\d+)\s*\|\s*(-?\d+\.\d+)\s*\|\s*RANKING\s*$"
)


def atom_types(pdbqt: Path) -> list[str]:
    """The distinct AutoDock atom types in a PDBQT file, in order of first use.

    Columns 78-79, as the PDBQT format defines them. Order is preserved
    because the GPF's `ligand_types` and its `map` lines must correspond
    positionally, and a set would reorder them differently on different runs.
    """
    seen: list[str] = []
    for line in pdbqt.read_text(errors="replace").splitlines():
        if not line.startswith(("ATOM", "HETATM")):
            continue
        kind = line[77:79].strip()
        if kind and kind not in seen:
            seen.append(kind)
    return seen


def torsional_freedom(pdbqt: Path) -> int:
    """The ligand's torsional degrees of freedom, from its TORSDOF record.

    AutoDock4's scoring function has a torsional term, so omitting this
    silently changes every energy it reports. The record is written by the
    ligand preparation step; if it is absent the file was not prepared for
    AutoDock4 and guessing a value would produce plausible, wrong energies.
    """
    for line in pdbqt.read_text(errors="replace").splitlines():
        if line.startswith("TORSDOF"):
            return int(line.split()[1])
    raise ValueError(
        f"{pdbqt.name} has no TORSDOF record. AutoDock4 scores a torsional "
        f"term from it, so a default would produce plausible but wrong "
        f"energies. Prepare the ligand for AutoDock4 first."
    )


def grid_points(size: float, spacing: float) -> int:
    """Points along one axis: even, and within AutoGrid4's limit.

    AutoGrid4 requires an even number, because it builds the grid outwards
    from a centre point, and refuses more than `MAX_POINTS`.

    A box too large to express is **refused, not clamped**. Clamping a 60 A
    box to 47 A would dock a smaller volume than the configuration asked for
    and report the result as though the request had been honoured -- the
    search would miss poses and nothing in the output would say why.
    """
    points = round(size / spacing)
    if points % 2:
        points += 1
    if points > MAX_POINTS:
        raise ValueError(
            f"a {size:g} A box needs {points} grid points at {spacing} A spacing, "
            f"and AutoGrid4 allows {MAX_POINTS} ({MAX_POINTS * spacing:g} A). "
            f"Use a coarser spacing or a smaller box; silently shrinking the box "
            f"would dock a different volume than the one configured."
        )
    return points


class AutoDock4Adapter(Adapter):
    """AutoGrid4 then AutoDock4, as two timed steps."""

    def __init__(
        self,
        name: str = "autodock4",
        autodock: Path | str = "autodock4",
        autogrid: Path | str = "autogrid4",
        spacing: float = DEFAULT_SPACING,
    ) -> None:
        self.name = name
        self.autodock = Path(shutil.which(str(autodock)) or autodock)
        self.autogrid = Path(shutil.which(str(autogrid)) or autogrid)
        self.spacing = spacing

    # ── availability ──────────────────────────────────────────────────────────

    def available(self) -> bool:
        return self.autodock.is_file() and self.autogrid.is_file()

    def why_unavailable(self) -> str:
        absent = [str(binary) for binary in (self.autogrid, self.autodock) if not binary.is_file()]
        return (
            f"AutoDock4 needs both executables on PATH and neither is bundled: "
            f"missing {', '.join(absent)}. They are GPL-2.0 and are run as "
            f"separate processes, never incorporated. Install them from "
            f"https://autodock.scripps.edu/ and re-run."
        )

    def describe(self) -> dict[str, Any]:
        return {
            "engine": self.name,
            "scoring": "ad4",
            "search": "lamarckian genetic algorithm",
            "spacing": self.spacing,
            "ga_defaults": dict(GA_DEFAULTS),
            # See this module's docstring. False until somebody reproduces a
            # published AutoDock4 result with it.
            "adapter_validated": False,
            "autogrid": binary_identity(self.autogrid),
            "autodock": binary_identity(self.autodock),
        }

    # ── parameter files ───────────────────────────────────────────────────────

    def _names(self, job: Job, workdir: Path) -> dict[str, Path]:
        stem = job.slug
        return {
            "gpf": workdir / f"{stem}.gpf",
            "dpf": workdir / f"{stem}.dpf",
            "glg": workdir / f"{stem}.glg",
            "dlg": workdir / f"{stem}.dlg",
            "fld": workdir / f"{job.receptor.stem}.maps.fld",
        }

    def write_gpf(self, job: Job, workdir: Path) -> Path:
        paths = self._names(job, workdir)
        ligand_types = atom_types(job.ligand)
        receptor_types = atom_types(job.receptor)
        points = [grid_points(side, self.spacing) for side in job.size]

        lines = [
            f"npts {points[0]} {points[1]} {points[2]}",
            f"gridfld {paths['fld'].name}",
            f"spacing {self.spacing}",
            f"receptor_types {' '.join(receptor_types)}",
            f"ligand_types {' '.join(ligand_types)}",
            f"receptor {job.receptor.resolve()}",
            f"gridcenter {job.center[0]:.3f} {job.center[1]:.3f} {job.center[2]:.3f}",
            "smooth 0.5",
        ]
        lines += [f"map {job.receptor.stem}.{kind}.map" for kind in ligand_types]
        lines += [
            f"elecmap {job.receptor.stem}.e.map",
            f"dsolvmap {job.receptor.stem}.d.map",
            "dielectric -0.1465",
        ]
        paths["gpf"].write_text("\n".join(lines) + "\n")
        return paths["gpf"]

    def write_dpf(self, job: Job, workdir: Path) -> Path:
        paths = self._names(job, workdir)
        ligand_types = atom_types(job.ligand)
        overrides = {key: job.extra[key] for key in GA_DEFAULTS if key in job.extra}
        settings = {**GA_DEFAULTS, **overrides}

        lines = [
            "autodock_parameter_version 4.2",
            "outlev 1",
            "intelec",
            # Both of AutoDock4's seeds fixed. Its default is `seed pid time`,
            # which makes every run irreproducible; this project's whole
            # premise is that a result can be reproduced from its record.
            f"seed {job.seed} {job.seed}",
            f"ligand_types {' '.join(ligand_types)}",
            f"fld {paths['fld'].name}",
        ]
        lines += [f"map {job.receptor.stem}.{kind}.map" for kind in ligand_types]
        lines += [
            f"elecmap {job.receptor.stem}.e.map",
            f"desolvmap {job.receptor.stem}.d.map",
            f"move {job.ligand.resolve()}",
            f"about {job.center[0]:.3f} {job.center[1]:.3f} {job.center[2]:.3f}",
            "tran0 random",
            "quaternion0 random",
            "dihe0 random",
            f"torsdof {torsional_freedom(job.ligand)}",
        ]
        lines += [f"{key} {settings[key]}" for key in GA_DEFAULTS if key not in ("ga_run",)]
        lines += [
            "set_ga",
            "set_psw1",
            f"ga_run {settings['ga_run']}",
            "analysis",
        ]
        paths["dpf"].write_text("\n".join(lines) + "\n")
        return paths["dpf"]

    def prepare(self, job: Job, workdir: Path) -> None:
        self.write_gpf(job, workdir)
        self.write_dpf(job, workdir)

    # ── execution ─────────────────────────────────────────────────────────────

    def steps(self, job: Job, workdir: Path) -> list[tuple[str, list[str]]]:
        paths = self._names(job, workdir)
        return [
            ("maps", [str(self.autogrid), "-p", paths["gpf"].name, "-l", paths["glg"].name]),
            ("docking", [str(self.autodock), "-p", paths["dpf"].name, "-l", paths["dlg"].name]),
        ]

    def command(self, job: Job, workdir: Path) -> list[str]:
        """The docking step alone. `steps` is what the runner uses."""
        return self.steps(job, workdir)[1][1]

    # ── output ────────────────────────────────────────────────────────────────

    def parse(self, job: Job, workdir: Path, returncode: int, stdout: str, stderr: str) -> Result:
        dlg = self._names(job, workdir)["dlg"]
        if not dlg.is_file():
            return Result(
                outcome=Outcome.NO_POSE,
                returncode=returncode,
                detail=f"AutoDock4 exited {returncode} and wrote no {dlg.name}",
            )

        text = dlg.read_text(errors="replace")
        poses = [
            Pose(
                rank=int(match.group(1)),
                affinity=float(match.group(4)),
                # AutoDock4's two RMSD columns are cluster RMSD and RMSD to
                # its own reference, which is not the crystal pose. They are
                # carried through under the names the common format already
                # uses for Vina's equally self-referential bounds, and are
                # never the accuracy measurement: that is rmsd.py's job,
                # against a reference structure.
                rmsd_lb=float(match.group(5)),
                rmsd_ub=float(match.group(6)),
            )
            for match in (RANKING_ROW.match(line) for line in text.splitlines())
            if match
        ]

        if not poses:
            return Result(
                outcome=Outcome.PARSE_ERROR if returncode == 0 else Outcome.NO_POSE,
                returncode=returncode,
                detail=(
                    f"{dlg.name} has no RANKING rows. AutoDock4 writes them when "
                    f"the DPF ends with `analysis`; without them the docking "
                    f"either failed or was configured not to report."
                ),
            )

        return Result(
            outcome=Outcome.OK,
            poses=sorted(poses, key=lambda pose: pose.rank),
            returncode=returncode,
            engine_phases={"computed_maps": True, "performed_docking": True},
        )
