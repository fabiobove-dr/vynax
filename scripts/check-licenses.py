#!/usr/bin/env python3
"""Check that nothing with the wrong licence has been linked into the engine.

    scripts/check-licenses.py [--sbom path]

THIRD_PARTY_NOTICES.md is a promise. Without something enforcing it, it becomes
a historical document the first time someone adds a dependency in a hurry, and
a copyleft dependency linked into the engine would relicense the whole project.

Three checks, in increasing order of how much work they save:

  1. Every declared linked dependency's licence is permitted.
  2. Every component the binary is ACTUALLY linked against was declared.
     This is the one with teeth: it reads the SBOM, which is generated from
     `ldd` output, so adding a library without declaring it fails here rather
     than being discovered at release.
  3. Every declared component appears in THIRD_PARTY_NOTICES.md.

Deliberately not a licence scanner. The linked dependency set is Boost plus the
C++ runtime; a declared manifest checked against the real build is both smaller
and more honest than a scanner guessing at makefiles, which is the approach
issue #3 asked for.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = REPO_ROOT / ".github" / "licenses-allowed.yml"
NOTICES = REPO_ROOT / "THIRD_PARTY_NOTICES.md"


def load_sbom(path: Path | None) -> list[dict] | None:
    """The SBOM for the current build, generated if not supplied."""
    if path and path.is_file():
        return json.loads(path.read_text())["components"]

    for build_dir in ("build/cmake", "build/cmake-docker", "build/release"):
        binary = REPO_ROOT / build_dir / "vina"
        if binary.is_file():
            out = REPO_ROOT / "build" / "licence-check-sbom.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "sbom.py"),
                    "--binary",
                    str(binary),
                    "--version",
                    "licence-check",
                    "--output",
                    str(out),
                ],
                check=True,
                capture_output=True,
            )
            return json.loads(out.read_text())["components"]
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sbom", type=Path, help="an existing CycloneDX SBOM")
    args = parser.parse_args()

    manifest = yaml.safe_load(MANIFEST.read_text())
    declared = {entry["name"]: entry for entry in manifest["linked"]}
    failures: list[str] = []

    # ── 1. declared licences are permitted ────────────────────────────────────
    print("─── linked dependencies ───")
    for name, entry in declared.items():
        licence = entry["licence"]
        if licence in manifest["allowed"]:
            print(f"  ok         {name}  {licence}")
        elif licence in manifest.get("allowed_with_exception", {}):
            print(f"  exception  {name}  {licence}")
        else:
            print(f"  REJECTED   {name}  {licence}")
            failures.append(
                f"{name} is linked under {licence}, which is not permitted. "
                f"A copyleft licence on a linked dependency relicenses Vynax."
            )

    # ── 2. the build matches what was declared ────────────────────────────────
    print()
    print("─── against the real build ───")
    components = load_sbom(args.sbom)
    if components is None:
        print("  vina is not built — skipping, build it to run this check")
    else:
        for component in components:
            name = component["name"]
            if name in declared:
                print(f"  declared   {name}")
            else:
                print(f"  UNDECLARED {name}")
                failures.append(
                    f"{name} is linked into the binary but is not in "
                    f"{MANIFEST.relative_to(REPO_ROOT)}. Every linked dependency "
                    f"needs an issue, a licence review, and an entry there and "
                    f"in THIRD_PARTY_NOTICES.md."
                )

    # ── 3. the human-readable notices were updated too ────────────────────────
    print()
    print("─── THIRD_PARTY_NOTICES.md ───")
    notices = NOTICES.read_text()
    for entry in manifest["linked"] + manifest["separate_process"]:
        name = entry["name"]
        # The notices document is written for people ("Boost"), this manifest
        # tracks packages ("libboost-thread1.74.0"). Deriving one from the
        # other with string surgery reported two false failures on its first
        # run, so the mapping is declared instead.
        wanted = entry.get("notices_as", name)
        if wanted.lower() in notices.lower():
            print(f"  present    {name}  (as '{wanted}')")
        else:
            print(f"  MISSING    {name}")
            failures.append(
                f"{name} is declared but does not appear in {NOTICES.relative_to(REPO_ROOT)}."
            )

    print()
    if failures:
        print(f"{len(failures)} licence problem(s):")
        print()
        for failure in failures:
            print(f"  - {failure}")
        print()
        print("See AGENTS.md section 8. A new linked dependency needs an issue,")
        print("a licence review, and permissive licensing.")
        return 1

    print("licence compliance ok")
    print(f"  {len(declared)} linked, all permissively licensed or exempted")
    print(f"  {len(manifest['separate_process'])} invoked as separate processes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
