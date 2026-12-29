#!/usr/bin/env python3
"""Generate the command-line reference from the engine itself.

Writing it by hand guarantees it will be wrong eventually: an option gets a new
default, nobody updates the page, and the documentation quietly starts lying.
This reads `--help_advanced` from the built binary instead, so the page cannot
drift from the binary it documents.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

HEADER = """# Command line

!!! info "Generated from the engine"

    This page is produced by `scripts/gen-cli-docs.py` from the built binary's
    own `--help_advanced` output, so it cannot drift from the binary it
    documents. Do not edit it by hand.

    Vynax {version}

Every option below is AutoDock Vina 1.2.7's. Vynax has added none and removed
none — see [Relationship to AutoDock Vina](upstream.md).

!!! warning "Always set `--seed`"

    The search is stochastic. Without a fixed seed a run is not reproducible,
    and an unreproducible number cannot be compared with anything. A run that
    omits `--seed` gets an automatic one that
    [may not be passable back](limitations.md#an-automatic-seed-can-be-negative-and-cannot-be-passed-back),
    so it cannot always be repeated from its own log.

"""


def find_binary() -> Path | None:
    for build_dir in ("build/cmake", "build/cmake-docker"):
        candidate = REPO_ROOT / build_dir / "vina"
        if candidate.is_file():
            return candidate
    return None


def sections(text: str) -> list[tuple[str, list[str]]]:
    """Split help output into (heading, lines) pairs."""
    found: list[tuple[str, list[str]]] = []
    current_name = "Options"
    current: list[str] = []

    for line in text.splitlines():
        heading = re.match(r"^([A-Z][A-Za-z0-9 .()/-]*):\s*$", line)
        if heading:
            if current:
                found.append((current_name, current))
            current_name = heading.group(1)
            current = []
        elif line.strip():
            current.append(line)

    if current:
        found.append((current_name, current))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "docs" / "cli.md")
    args = parser.parse_args()

    binary = find_binary()
    if binary is None:
        print("vina is not built — run `make build` first", file=sys.stderr)
        return 1

    version = (
        subprocess.run([str(binary), "--version"], capture_output=True, text=True, check=False)
        .stdout.strip()
        .splitlines()
    )
    version_line = version[0] if version else "unknown version"

    help_text = subprocess.run(
        [str(binary), "--help_advanced"], capture_output=True, text=True, check=False
    ).stdout

    parts = [HEADER.format(version=version_line)]
    for name, lines in sections(help_text):
        # The text before the first heading is the version banner, not
        # options. A section with no option in it is not a reference section.
        if not any(line.lstrip().startswith("--") for line in lines):
            continue
        parts.append(f"## {name}\n")
        parts.append("```\n" + "\n".join(lines) + "\n```\n")

    parts.append(
        "\n## Configuration files\n\n"
        "Any of the options above can go in a file passed with `--config`, one\n"
        "`key = value` per line. The box files shipped under `example/` are in\n"
        "exactly that format, and an integration test asserts that `--config`\n"
        "and the equivalent explicit flags produce the same answer.\n\n"
        "```\ncenter_x = 15.190\ncenter_y = 53.903\ncenter_z = 16.917\n"
        "size_x = 20.000\nsize_y = 20.000\nsize_z = 20.000\n```\n"
    )

    args.output.write_text("".join(parts))
    print(f"wrote {args.output.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
