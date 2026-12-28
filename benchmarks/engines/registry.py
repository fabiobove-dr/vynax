"""Which engines the runner knows about, and where their binaries are.

Deliberately a plain dictionary built at call time rather than a plugin system.
There are two engines today and adding one is three lines; a discovery
mechanism would be more code than the thing it discovers.
"""

from __future__ import annotations

from pathlib import Path

from runner.adapter import Adapter

from engines.vina import VinaAdapter

# Where a built binary might be, in the order worth trying. The runner works
# with the Vynax engine deleted: an engine whose binary is absent reports
# itself unavailable instead of producing failures that look like bad results.
VYNAX_BUILD_DIRS = ("build/cmake", "build/cmake-docker", "build/release")


def _first_existing(repo_root: Path, *candidates: str) -> Path:
    for candidate in candidates:
        path = repo_root / candidate
        if path.is_file():
            return path
    return repo_root / candidates[0]


def build(engine: str, repo_root: Path, binary: Path | None = None) -> Adapter:
    """An adapter for `engine`, optionally with an explicit binary path."""
    if engine.startswith("vynax") or engine.startswith("vina"):
        scoring = "vinardo" if engine.endswith("vinardo") else "vina"
        if binary is None:
            if engine.startswith("vynax"):
                binary = _first_existing(repo_root, *(f"{d}/vina" for d in VYNAX_BUILD_DIRS))
            else:
                # Upstream's own makefile build, kept for parity checking.
                binary = _first_existing(
                    repo_root, "build/linux/release/vina", *(f"{d}/vina" for d in VYNAX_BUILD_DIRS)
                )
        return VinaAdapter(name=engine, binary=binary, scoring=scoring)

    raise SystemExit(
        f"no adapter for engine '{engine}'. Known prefixes: vynax, vina. "
        f"Adding one means writing an adapter in benchmarks/engines/."
    )
