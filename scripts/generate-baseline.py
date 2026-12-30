#!/usr/bin/env python3
"""Record, or re-check, the numbers the regression suite compares against.

A baseline without provenance is not a baseline: the same source compiled by a
different compiler, or linked against a different Boost, is a different engine,
and a file of numbers with no record of which binary produced them cannot tell
anyone whether a later difference is a regression or a different machine.

Usage:
    generate-baseline.py                 # record, refusing to overwrite
    generate-baseline.py --force         # record over an existing baseline
    generate-baseline.py --verify        # re-run and compare, changing nothing
    generate-baseline.py --case ID ...   # a subset, for a quick check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests" / "regression"))

from cases import BASELINE_FILE, REPO_ROOT, load, run


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _command(argv: list[str]) -> str:
    try:
        return (
            subprocess.run(argv, capture_output=True, text=True, timeout=30)
            .stdout.strip()
            .splitlines()[0]
        )
    except Exception:
        return "unknown"


def provenance(vina: Path) -> dict:
    """Everything needed to decide whether a later difference is a regression.

    The binary is identified by its SHA-256 rather than by the version string:
    two builds of the same tag are not the same engine.
    """
    toolchain = Path("/etc/vynax-toolchain")
    return {
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "engine_path": str(vina),
        "engine_sha256": _sha256(vina),
        "engine_version": _command([str(vina), "--version"]),
        "compiler": _command(["c++", "--version"]),
        "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
        "python": platform.python_version(),
        "container_toolchain": (toolchain.read_text().strip() if toolchain.exists() else None),
        "source_commit": _command(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"]),
        # The binary's own `git describe` records whether IT was built from a
        # modified tree. A clean tree now does not make a binary built from a
        # dirty one reproducible, and the two disagreeing is exactly the case
        # a single flag would hide.
        "source_dirty": bool(
            subprocess.run(
                ["git", "-C", str(REPO_ROOT), "status", "--porcelain"],
                capture_output=True,
                text=True,
            ).stdout.strip()
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=REPO_ROOT / "build/cmake/vina")
    parser.add_argument("--force", action="store_true", help="overwrite an existing baseline")
    parser.add_argument("--verify", action="store_true", help="re-run and compare only")
    parser.add_argument("--case", action="append", default=[], help="record only these")
    args = parser.parse_args()

    if not args.engine.exists():
        print(f"no engine at {args.engine}; run `make build` first", file=sys.stderr)
        return 2

    cases = [c for c in load() if not args.case or c.id in args.case]
    if not cases:
        print("no cases matched", file=sys.stderr)
        return 2

    if args.verify:
        return _verify(cases, args.engine)

    if BASELINE_FILE.exists() and not args.force:
        print(
            f"{BASELINE_FILE.name} already exists.\n\n"
            "Re-recording a baseline is how a regression becomes the new normal,\n"
            "so it is never the automatic answer to a failure. Pass --force only\n"
            "when the change that moved these numbers is deliberate, is a\n"
            "`science/` or `fix/` pull request, and says in its description what\n"
            "moved and why.",
            file=sys.stderr,
        )
        return 2

    recorded = {}
    for case in cases:
        started = time.monotonic()
        observation = run(case, args.engine)
        elapsed = time.monotonic() - started
        if observation.returncode != 0:
            print(f"  {case.id}: FAILED, exit {observation.returncode}", file=sys.stderr)
            return 1
        if not observation.poses and not observation.reported:
            print(f"  {case.id}: produced no numbers to record", file=sys.stderr)
            return 1
        recorded[case.id] = observation.to_dict()
        print(f"  {case.id:<24s} {len(observation.poses):2d} pose(s)  {elapsed:5.1f}s")

    BASELINE_FILE.write_text(
        json.dumps(
            {"provenance": provenance(args.engine), "cases": recorded},
            indent=1,
            sort_keys=True,
        )
        + "\n"
    )
    print(f"\nwrote {BASELINE_FILE.relative_to(REPO_ROOT)} ({len(recorded)} cases)")
    return 0


def _verify(cases, engine: Path) -> int:
    if not BASELINE_FILE.exists():
        print("no baseline to verify against", file=sys.stderr)
        return 2
    stored = json.loads(BASELINE_FILE.read_text())
    failures = 0
    for case in cases:
        expected = stored["cases"].get(case.id)
        if expected is None:
            print(f"  {case.id:<24s} NOT IN BASELINE")
            failures += 1
            continue
        actual = run(case, engine).to_dict()
        if actual == expected:
            print(f"  {case.id:<24s} ok")
        else:
            print(f"  {case.id:<24s} DIFFERS")
            failures += 1
    print()
    if failures:
        print(f"{failures} of {len(cases)} case(s) differ from the baseline")
        print(
            f"recorded by {stored['provenance']['engine_sha256'][:12]} "
            f"on {stored['provenance']['recorded_at']}"
        )
        return 1
    print(f"{len(cases)} case(s) match the baseline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
