"""Record what produced a result, so somebody else can reproduce it.

A benchmark number without its provenance is not a result, it is an anecdote.
Everything here is collected automatically, because a field a human fills in by
hand is a field that is wrong by the third run.
"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Written by the pinned development container. Its absence is itself worth
# recording: it means the run happened on an unpinned toolchain.
TOOLCHAIN_FILE = Path("/etc/vynax-toolchain")


def _run(*args: str) -> str:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def _cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def _memory_gb() -> float | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) / 1024 / 1024, 1)
    except (OSError, ValueError, IndexError):
        pass
    return None


def _governor() -> str | None:
    """The CPU frequency governor.

    This belongs in provenance because it silently changes timings: a laptop on
    `powersave` and a server on `performance` produce different numbers from
    identical code, and the difference looks like an optimisation.
    """
    path = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    try:
        return path.read_text().strip()
    except OSError:
        return None


@dataclass
class Hardware:
    cpu_model: str
    cpu_count: int
    memory_gb: float | None
    governor: str | None
    platform: str
    kernel: str

    @classmethod
    def collect(cls) -> Hardware:
        import os

        return cls(
            cpu_model=_cpu_model(),
            cpu_count=os.cpu_count() or 0,
            memory_gb=_memory_gb(),
            governor=_governor(),
            platform=platform.platform(),
            kernel=platform.release(),
        )


@dataclass
class Toolchain:
    """What the container pins, when running in one."""

    source: str
    entries: dict[str, str] = field(default_factory=dict)

    @classmethod
    def collect(cls) -> Toolchain:
        if TOOLCHAIN_FILE.is_file():
            entries = {}
            for line in TOOLCHAIN_FILE.read_text().splitlines():
                if "=" in line and not line.startswith("#"):
                    key, value = line.split("=", 1)
                    entries[key.strip()] = value.strip().strip('"')
            return cls(source=str(TOOLCHAIN_FILE), entries=entries)

        # Not in the container. Record what is actually here, and say so --
        # a result from an unpinned toolchain is comparable to nothing.
        entries = {}
        for tool, args in (("cc", ("--version",)), ("cmake", ("--version",))):
            if shutil.which(tool):
                out = _run(tool, *args).splitlines()
                if out:
                    entries[tool] = out[0]
        return cls(source="host (NOT the pinned container)", entries=entries)


@dataclass
class Provenance:
    recorded_at: str
    hardware: Hardware
    toolchain: Toolchain
    runner_version: str
    vynax_commit: str | None

    @classmethod
    def collect(cls, repo_root: Path | None = None) -> Provenance:
        commit = None
        if repo_root and (repo_root / ".git").exists():
            commit = _run("git", "-C", str(repo_root), "rev-parse", "HEAD") or None
        return cls(
            recorded_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            hardware=Hardware.collect(),
            toolchain=Toolchain.collect(),
            runner_version="1",
            vynax_commit=commit,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def binary_identity(path: Path) -> dict[str, str | None]:
    """Identify a docking binary well enough to attribute a result to it.

    The SHA-256 is the part that cannot be argued with. A version string can be
    stale, a path means nothing on another machine, but two runs with the same
    binary hash ran the same code.
    """
    import hashlib

    digest = None
    if path.is_file():
        hasher = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                hasher.update(chunk)
        digest = hasher.hexdigest()

    reported = _run(str(path), "--version").splitlines()
    return {
        "path": str(path),
        "sha256": digest,
        "version_string": reported[0] if reported else None,
    }


def parse_engine_phases(log: str) -> dict[str, float | None]:
    """Phases the engine's own output reveals.

    AutoDock Vina does not timestamp its phases, so this reports which phases
    ran rather than how long each took. Separating map generation from docking
    for real needs the two-step `--write_maps` then `--maps` workflow, which
    the runner supports as an option.

    Reporting an invented breakdown would be worse than reporting none: a 2x
    speed-up in docking that doubles map generation is not a speed-up, and that
    is exactly the mistake a fabricated split would hide.
    """
    return {
        "computed_maps": bool(re.search(r"Computing .* grid", log)),
        "performed_docking": "Performing docking" in log,
    }
