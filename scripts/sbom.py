#!/usr/bin/env python3
"""Generate a CycloneDX 1.5 SBOM for a Vynax build.

Reads what the binary is actually linked against (`ldd`) and asks dpkg which
package each library came from, so the SBOM describes the build that happened
rather than what the build files say should happen. The two differ more often
than is comfortable.

A static build has no `ldd` output to read; for that case the Boost components
the build requires are recorded from CMakeLists.txt, with versions from dpkg.

Deliberately not using syft or cyclonedx-cli: this project's dependency set is
Boost plus the C++ runtime, and discovering it is a dozen lines. A new
third-party tool in the release path would need its own issue, a licence review
and an entry in THIRD_PARTY_NOTICES.md, per AGENTS.md section 8.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# Licences for things dpkg describes only loosely. Checked by hand against the
# package's own copyright file; a wrong licence in an SBOM is worse than none,
# because it is the field people act on without re-checking.
KNOWN_LICENCES = {
    "libboost": "BSL-1.0",
    "libstdc++": "GPL-3.0-with-GCC-exception",
    "libgcc": "GPL-3.0-with-GCC-exception",
    "libc6": "LGPL-2.1-or-later",
    "glibc": "LGPL-2.1-or-later",
}


def run(*args: str) -> str:
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    return result.stdout if result.returncode == 0 else ""


def licence_for(package: str) -> str | None:
    for prefix, licence in KNOWN_LICENCES.items():
        if package.startswith(prefix):
            return licence
    return None


def dpkg_version(package: str) -> str | None:
    out = run("dpkg-query", "-W", "-f=${Version}", package).strip()
    return out or None


def linked_libraries(binary: Path) -> list[tuple[str, str]]:
    """Return (library soname, absolute path) for each dynamically linked library."""
    found = []
    for line in run("ldd", str(binary)).splitlines():
        match = re.search(r"(\S+)\s+=>\s+(/\S+)", line)
        if match:
            found.append((match.group(1), match.group(2)))
    return found


def owning_package(path: str) -> str | None:
    # Debian merged /lib into /usr/lib, and packages disagree about which path
    # they record: glibc's file list says /lib/..., Boost's says /usr/lib/....
    # Ask with the path as linked, then with it resolved; either alone leaves
    # half the dependencies looking unowned.
    out = run("dpkg", "-S", path) or run("dpkg", "-S", str(Path(path).resolve()))
    if not out:
        return None
    # "libboost-thread1.74.0:amd64: /usr/lib/..." -- drop the architecture.
    return out.split(":")[0].strip()


def boost_components() -> list[str]:
    """The Boost components the build requires.

    CMakeLists.txt passes them through a variable, so read where it is set
    rather than the find_package call.
    """
    text = (REPO_ROOT / "CMakeLists.txt").read_text()
    match = re.search(r"set\(VYNAX_BOOST_COMPONENTS([^)]*)\)", text)
    return match.group(1).split() if match else []


def component(name: str, version: str, licence: str | None, description: str) -> dict:
    entry = {
        "type": "library",
        "name": name,
        "version": version,
        "description": description,
        "purl": f"pkg:deb/debian/{name}@{version}",
    }
    if licence:
        entry["licenses"] = [{"license": {"id": licence}}]
    return entry


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, help="the built vina binary")
    parser.add_argument("--version", required=True, help="the Vynax version being released")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    components: list[dict] = []
    seen: set[str] = set()

    # AutoDock Vina is not a package dependency but it is the single largest
    # input to this artifact, and an SBOM that omits it describes the wrong
    # software. Recorded with the frozen baseline commit.
    components.append(
        {
            "type": "library",
            "name": "AutoDock-Vina",
            "version": "1.2.7",
            "description": "Upstream engine; Vynax is a fork. Baseline commit 8eb40404f4f45608acb3b01427587ac049f27c1f",
            "licenses": [{"license": {"id": "Apache-2.0"}}],
            "purl": "pkg:github/ccsb-scripps/AutoDock-Vina@v1.2.7",
            "externalReferences": [
                {"type": "vcs", "url": "https://github.com/ccsb-scripps/AutoDock-Vina"}
            ],
        }
    )

    if args.binary and args.binary.is_file():
        for soname, path in linked_libraries(args.binary):
            package = owning_package(path)
            if not package or package in seen:
                continue
            seen.add(package)
            version = dpkg_version(package) or "unknown"
            components.append(
                component(package, version, licence_for(package), f"linked as {soname}")
            )

    # A static binary links no shared Boost, so record what the build requires.
    if not any(c["name"].startswith("libboost") for c in components):
        for comp in boost_components():
            package = f"libboost-{comp}-dev"
            version = dpkg_version(package) or dpkg_version("libboost-dev") or "unknown"
            if package in seen:
                continue
            seen.add(package)
            components.append(
                component(package, version, "BSL-1.0", f"Boost.{comp}, linked statically")
            )

    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tools": [{"vendor": "Vynax", "name": "scripts/sbom.py", "version": "1"}],
            "component": {
                "type": "application",
                "name": "vynax",
                "version": args.version,
                "description": "Molecular docking engine, forked from AutoDock Vina 1.2.7",
                "licenses": [{"license": {"id": "Apache-2.0"}}],
                "purl": f"pkg:github/fabiobove-dr/vynax@{args.version}",
            },
        },
        "components": components,
    }

    args.output.write_text(json.dumps(sbom, indent=2) + "\n")
    print(f"wrote {args.output} with {len(components)} components")
    return 0


if __name__ == "__main__":
    sys.exit(main())
