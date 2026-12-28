"""Adapter for AutoDock Vina and anything with its command line.

Vynax, upstream AutoDock Vina and QuickVina all take the same arguments and
produce the same output format, so one adapter serves them with a different
binary path. That is a property of those engines, not an assumption the runner
makes: an engine with a different interface gets its own adapter.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from runner.adapter import Adapter, Job, Outcome, Pose, Result
from runner.provenance import binary_identity, parse_engine_phases

# "   1      -13.22          0          0"
RESULT_ROW = re.compile(
    r"^\s*(\d+)\s+(-?\d+\.?\d*(?:e[+-]?\d+)?)\s+(-?\d+\.?\d*)\s+(-?\d+\.?\d*)\s*$",
    re.IGNORECASE,
)


class VinaAdapter(Adapter):
    def __init__(self, name: str, binary: Path, scoring: str = "vina") -> None:
        self.name = name
        self.binary = Path(binary)
        self.scoring = scoring

    def available(self) -> bool:
        return self.binary.is_file()

    def describe(self) -> dict[str, Any]:
        return {"engine": self.name, "scoring": self.scoring, **binary_identity(self.binary)}

    def command(self, job: Job, workdir: Path) -> list[str]:
        out = workdir / f"{job.complex_id}_out.pdbqt"
        return [
            str(self.binary),
            "--receptor",
            str(job.receptor),
            "--ligand",
            str(job.ligand),
            "--center_x",
            repr(job.center[0]),
            "--center_y",
            repr(job.center[1]),
            "--center_z",
            repr(job.center[2]),
            "--size_x",
            repr(job.size[0]),
            "--size_y",
            repr(job.size[1]),
            "--size_z",
            repr(job.size[2]),
            "--scoring",
            self.scoring,
            # Every run sets the seed explicitly. Without it the run is not
            # reproducible, and an unreproducible number is not a measurement.
            "--seed",
            str(job.seed),
            "--exhaustiveness",
            str(job.exhaustiveness),
            "--cpu",
            str(job.cpu),
            "--out",
            str(out),
        ]

    def parse(self, job: Job, workdir: Path, returncode: int, stdout: str, stderr: str) -> Result:
        phases = parse_engine_phases(stdout)

        if returncode != 0:
            # Negative codes are signals; 134 and 139 are abort and segfault
            # seen through a shell. Those are crashes, not an engine politely
            # declining the input, and the distinction is the whole point.
            crashed = returncode < 0 or returncode in {134, 139}
            return Result(
                outcome=Outcome.CRASH if crashed else Outcome.NO_POSE,
                returncode=returncode,
                detail=(stderr or stdout)[-2000:] or None,
                engine_phases=phases,
            )

        poses = self._poses(stdout)
        out_file = workdir / f"{job.complex_id}_out.pdbqt"

        if not poses:
            # Exited cleanly and produced nothing usable. Recorded as its own
            # outcome rather than as a crash, because the cause is different
            # and so is what it says about the engine.
            return Result(
                outcome=Outcome.NO_POSE,
                returncode=returncode,
                detail="no result table in the engine's output",
                engine_phases=phases,
            )

        if not out_file.is_file():
            return Result(
                outcome=Outcome.PARSE_ERROR,
                returncode=returncode,
                poses=poses,
                detail=f"reported {len(poses)} poses but wrote no {out_file.name}",
                engine_phases=phases,
            )

        return Result(outcome=Outcome.OK, poses=poses, returncode=returncode, engine_phases=phases)

    @staticmethod
    def _poses(stdout: str) -> list[Pose]:
        found: list[Pose] = []
        in_table = False
        for line in stdout.splitlines():
            if line.strip().startswith("-----+"):
                in_table = True
                continue
            if not in_table:
                continue
            match = RESULT_ROW.match(line)
            if match:
                found.append(
                    Pose(
                        rank=int(match.group(1)),
                        affinity=float(match.group(2)),
                        rmsd_lb=float(match.group(3)),
                        rmsd_ub=float(match.group(4)),
                    )
                )
            elif line.strip():
                # The table ends at the first line that is not a row.
                break
        return found
