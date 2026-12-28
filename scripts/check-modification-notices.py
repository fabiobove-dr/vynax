#!/usr/bin/env python3
"""Fail when a file inherited from AutoDock Vina was changed without saying so.

Apache-2.0 §4(b) requires a derivative work to carry prominent notices stating
that files were changed. `NOTICE`, `UPSTREAM.md` and `AGENTS.md` all describe
the obligation; this makes something enforce it, because the failure mode is
forgetting exactly once and then shipping the omission in every release after.

    scripts/check-modification-notices.py          # check, exit 1 on offenders
    scripts/check-modification-notices.py --fix    # insert the missing notices

A file is in scope when it exists in the frozen baseline and differs from it.
A file Vynax deleted is out of scope: there is nothing left to carry a notice,
and `UPSTREAM.md` records removals instead.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# The frozen baseline. Read from UPSTREAM.md rather than hardcoded, so moving
# the baseline updates this check for free -- and so the two cannot disagree.
UPSTREAM_DOC = REPO_ROOT / "UPSTREAM.md"
FALLBACK_BASELINE = "8eb40404f4f45608acb3b01427587ac049f27c1f"

NOTICE_PATTERN = re.compile(r"Modified by the Vynax project", re.IGNORECASE)

# How far into a file the notice must appear. A notice below the fold is not
# "prominent" in the sense §4(b) means.
HEAD_LINES = 40

# Files where a notice is checked by a different mechanism, each with the
# reason. This list is deliberately short: every entry is a hole in the check.
EXEMPT = {
    # Rewritten wholesale for Vynax rather than modified; it opens by saying
    # what it is and what it derives from, which is the notice's purpose.
    "README.md",
}

COMMENT_STYLES = {
    ".py": "#",
    ".sh": "#",
    ".cmake": "#",
    ".yml": "#",
    ".yaml": "#",
    ".txt": "#",
    ".cfg": "#",
    ".toml": "#",
    ".cpp": "block",
    ".h": "block",
    ".hpp": "block",
    ".c": "block",
    ".i": "block",
}

NOTICE_LINES = [
    "Modified by the Vynax project, 2026.",
    "https://github.com/fabiobove-dr/vynax",
    "Changes: see UPSTREAM.md for the divergence table.",
]


def run(*args: str) -> str:
    return subprocess.run(args, cwd=REPO_ROOT, capture_output=True, text=True, check=False).stdout


def baseline_sha() -> str:
    """The baseline commit, as UPSTREAM.md records it."""
    if UPSTREAM_DOC.is_file():
        match = re.search(r"\b([0-9a-f]{40})\b", UPSTREAM_DOC.read_text())
        if match:
            return match.group(1)
    return FALLBACK_BASELINE


def modified_inherited_files(baseline: str) -> list[str]:
    """Tracked files that exist in the baseline and differ from it.

    --diff-filter=M excludes files Vynax added (nothing to attribute) and files
    Vynax deleted (nothing left to carry the notice).
    """
    out = run("git", "diff", "--diff-filter=M", "--name-only", f"{baseline}..HEAD")
    return [line for line in out.splitlines() if line]


def is_binary(path: Path) -> bool:
    try:
        chunk = path.read_bytes()[:8192]
    except OSError:
        return True
    return b"\0" in chunk


def has_notice(path: Path) -> bool:
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            head = [next(handle, "") for _ in range(HEAD_LINES)]
    except OSError:
        return False
    return any(NOTICE_PATTERN.search(line) for line in head)


def notice_block(suffix: str) -> str:
    style = COMMENT_STYLES.get(suffix, "#")
    if style == "block":
        body = "\n".join(f"   {line}" for line in NOTICE_LINES)
        return f"/*\n{body}\n*/\n"
    return "\n".join(f"# {line}" for line in NOTICE_LINES) + "\n"


def insert_notice(path: Path) -> None:
    """Add the notice below any existing header, never replacing it.

    AGENTS.md §8 is explicit that the original Scripps copyright header stays
    exactly as it is. Placing the notice after the first comment block, and
    after a shebang, keeps that true.
    """
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    block = notice_block(path.suffix)

    at = 0
    if lines and lines[0].startswith("#!"):
        at = 1

    # Step past an existing C-style header comment so the notice lands below it.
    if path.suffix in {".cpp", ".h", ".hpp", ".c", ".i"}:
        rest = "".join(lines[at:])
        if rest.lstrip().startswith("/*"):
            end = rest.find("*/")
            if end != -1:
                consumed = rest[: end + 2].count("\n") + 1
                at += consumed
                block = "\n" + block

    path.write_text("".join(lines[:at]) + block + "".join(lines[at:]), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fix", action="store_true", help="insert missing notices")
    args = parser.parse_args()

    baseline = baseline_sha()
    print(f"baseline {baseline[:7]} (from UPSTREAM.md)")

    candidates = modified_inherited_files(baseline)
    if not candidates:
        print("no inherited file has been modified")
        return 0

    offenders: list[str] = []
    for name in candidates:
        path = REPO_ROOT / name
        if not path.is_file():
            continue
        if name in EXEMPT:
            print(f"  exempt   {name}")
            continue
        if is_binary(path):
            print(f"  binary   {name}  (skipped, a notice is not expressible)")
            continue
        if has_notice(path):
            print(f"  ok       {name}")
            continue
        if args.fix:
            insert_notice(path)
            print(f"  fixed    {name}")
        else:
            print(f"  MISSING  {name}")
            offenders.append(name)

    if offenders:
        print()
        print(f"{len(offenders)} inherited file(s) modified without a Vynax notice.")
        print("Apache-2.0 §4(b) requires one. Run with --fix, or add by hand:")
        print()
        for line in NOTICE_LINES:
            print(f"    {line}")
        print()
        print("Leave the original Scripps copyright header exactly as it is.")
        return 1

    print()
    print("every modified inherited file carries a notice")
    return 0


if __name__ == "__main__":
    sys.exit(main())
