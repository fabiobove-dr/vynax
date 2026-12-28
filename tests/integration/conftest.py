"""Shared fixtures for the Vynax integration suite.

These tests assert that workflows *run* and that their output is structurally
sound. They deliberately assert no energies: a test asserting a number belongs
in the regression suite (#14), where the number's provenance is recorded. A
numerical assertion here would duplicate that badly — it would fail for two
quite different reasons and tell you neither.

Inputs come from `example/`, which ships prepared PDBQT files and precomputed
maps for every documented workflow. They are referenced in place rather than
copied: `example/` is 113 MB, and a fixture directory duplicating any of it
would make the repository unpleasant to clone for no gain.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "example"

# Low on purpose. These tests exercise code paths, they do not dock well, and
# the suite has a ten-minute budget. Anything that depends on search quality
# belongs in the scientific suite (#15).
EXHAUSTIVENESS = "1"
SEED = "42"
CPU = "2"


def _find_binary(name: str) -> Path | None:
    """Locate a built binary, preferring an explicit override.

    The host and the container use different build directories on purpose (a
    shared CMake cache across the two produces failures that look like
    compiler problems), so both are searched.
    """
    override = os.environ.get(f"VYNAX_{name.upper()}")
    if override:
        return Path(override)

    for build_dir in ("build/cmake", "build/cmake-docker", "build/cmake-test"):
        candidate = REPO_ROOT / build_dir / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate

    found = shutil.which(name)
    return Path(found) if found else None


@pytest.fixture(scope="session")
def vina() -> Path:
    binary = _find_binary("vina")
    if binary is None:
        pytest.skip("vina is not built — run `make build` first")
    return binary


@pytest.fixture(scope="session")
def vina_split() -> Path:
    binary = _find_binary("vina_split")
    if binary is None:
        pytest.skip("vina_split is not built — run `make build` first")
    return binary


@dataclass(frozen=True)
class Result:
    """The outcome of one engine invocation, successful or not."""

    returncode: int
    stdout: str
    stderr: str
    args: list[str]

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def output(self) -> str:
        """Both streams, for when a message could be on either."""
        return self.stdout + self.stderr

    def __str__(self) -> str:  # shown by pytest on failure
        return (
            f"command: vina {' '.join(self.args)}\n"
            f"exit:    {self.returncode}\n"
            f"stdout:\n{self.stdout}\n"
            f"stderr:\n{self.stderr}"
        )


@pytest.fixture
def run_vina(vina: Path):
    """Run the engine and return the result, without asserting success.

    Deliberately does not raise on a non-zero exit. A run that fails is a
    result to assert about, not an exception to swallow — several tests here
    are specifically about what happens when the input is wrong.
    """

    def _run(*args: str | Path, timeout: int = 600) -> Result:
        argv = [str(vina), *(str(a) for a in args)]
        completed = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=REPO_ROOT,
        )
        return Result(
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            args=[str(a) for a in args],
        )

    return _run


@pytest.fixture
def standard_args() -> list[str]:
    """Arguments every docking run in this suite shares."""
    return [
        "--exhaustiveness",
        EXHAUSTIVENESS,
        "--seed",
        SEED,
        "--cpu",
        CPU,
    ]


def box_from_file(path: Path) -> list[str]:
    """Read one of `example/`'s `*.box.txt` files into CLI arguments.

    The file is already in Vina's own `--config` format, but passing the
    arguments explicitly keeps each test's search space visible in its failure
    output rather than hidden behind a path.
    """
    args: list[str] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        args += [f"--{key.strip()}", value.strip()]
    return args
