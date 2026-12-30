"""The adapter interface: how the runner talks to a docking engine.

The runner knows nothing about what any engine means. It knows how to ask an
adapter for a command line, run it under limits, and hand the output back for
parsing. Adding an engine is writing an adapter, never touching the runner.

That separation is not tidiness. If the runner only worked with Vynax, a Vynax
bug and a Vynax improvement would look the same, and the benchmark would be
evidence of nothing. The runner must work with the Vynax engine deleted.

Four methods, and the reason each exists:

    describe()  identify the engine well enough to attribute a result
    prepare()   per-job setup, if the engine needs it (maps, format conversion)
    command()   the argument vector to run
    parse()     turn its output into poses, or into a recorded failure
"""

from __future__ import annotations

import abc
import hashlib
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class Outcome(str, Enum):
    """How a job ended.

    A crash, a timeout and an empty result are three different things and the
    difference matters: silently collapsing them into "failed" is how docking
    benchmarks come to flatter an engine exactly where it is weakest.
    """

    OK = "ok"
    CRASH = "crash"
    TIMEOUT = "timeout"
    NO_POSE = "no_pose"  # ran, exited cleanly, produced nothing usable
    PARSE_ERROR = "parse_error"  # produced output the adapter cannot read
    MISSING_INPUT = "missing_input"


@dataclass
class Pose:
    rank: int
    affinity: float
    rmsd_lb: float | None = None
    rmsd_ub: float | None = None


@dataclass
class Job:
    """One docking to run: a complex, a seed, and the box."""

    complex_id: str
    receptor: Path
    ligand: Path
    center: tuple[float, float, float]
    size: tuple[float, float, float]
    seed: int
    exhaustiveness: int
    cpu: int
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        """Identity of this job, for resumption.

        The seed is part of it: the same complex at two seeds is two jobs, and
        treating them as one would silently drop half a repeated measurement.
        """
        return f"{self.complex_id}::seed={self.seed}::exh={self.exhaustiveness}::cpu={self.cpu}"

    @property
    def slug(self) -> str:
        """A filesystem-safe directory name that no other job can collide with.

        Every attempt gets its own directory named this way, created empty.
        That is what stops the oldest silent lie in batch docking: an attempt
        that crashed before writing anything, sitting in a shared directory
        next to the previous attempt's pose file, and being credited with it.

        The hash is not decoration. Complex ids `4w9f/lig` and `4w9f_lig`
        sanitise to the same string, and two attempts sharing a directory is
        precisely the thing this property exists to prevent -- so identity
        comes from the key, and the readable part is only for a human
        looking at the directory listing.
        """
        readable = re.sub(r"[^A-Za-z0-9._-]+", "_", self.key)[:80]
        return f"{readable}-{hashlib.sha256(self.key.encode()).hexdigest()[:12]}"


@dataclass
class Result:
    outcome: Outcome
    poses: list[Pose] = field(default_factory=list)
    returncode: int | None = None
    detail: str | None = None
    engine_phases: dict[str, Any] = field(default_factory=dict)


class Adapter(abc.ABC):
    """What the runner needs from an engine. Nothing more."""

    #: Short stable name used in configurations and output, e.g. "vina-1.2.7".
    name: str

    @abc.abstractmethod
    def describe(self) -> dict[str, Any]:
        """Identify the engine: path, binary hash, reported version.

        Enough for a reader to tell whether two results came from the same
        code. The binary hash is the part that cannot be argued with.
        """

    def steps(self, job: Job, workdir: Path) -> list[tuple[str, list[str]]]:
        """The processes this engine needs, in order, each timed separately.

        Most engines are one process and inherit this. AutoDock4 is not: it
        needs AutoGrid4 to build its maps first, and folding that into the
        docking time would make the comparison meaningless -- a 2x speed-up in
        docking that doubles map generation is not a speed-up.

        The name of each step becomes a timing key, so `maps` and `docking`
        appear beside `prepare` and `parse` in every result row rather than
        being summed into one figure nobody can decompose afterwards.
        """
        return [("engine", self.command(job, workdir))]

    @abc.abstractmethod
    def command(self, job: Job, workdir: Path) -> list[str]:
        """The argument vector to run for this job."""

    @abc.abstractmethod
    def parse(self, job: Job, workdir: Path, returncode: int, stdout: str, stderr: str) -> Result:
        """Turn the run into poses, or into a recorded failure."""

    def prepare(self, job: Job, workdir: Path) -> None:
        """Optional per-job setup. Default: nothing to do."""
        return

    def available(self) -> bool:
        """Whether this engine can run here at all.

        An engine that is not installed is reported as unavailable rather than
        producing a run of failures that look like the engine performing badly.
        """
        return True
