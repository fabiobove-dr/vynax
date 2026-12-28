#!/usr/bin/env python3
"""Turn gcovr's JSON summary into something a person will read.

The percentage at the top is the least interesting number here. What matters
is the table at the bottom: the files the tests never reach. On a codebase
about to be optimised, that list says which optimisations could not be
verified even in principle.

    scripts/coverage-report.py --summary "$GITHUB_STEP_SUMMARY"
    scripts/coverage-report.py --comment comment.md
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CURRENT = REPO_ROOT / "build" / "coverage" / "summary.json"
BASELINE = REPO_ROOT / "base-coverage" / "summary.json"

# Files below this are listed individually. Not a threshold to gate on — a
# cutoff for what is worth a reader's attention.
ATTENTION_BELOW = 80.0


def load(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def pct(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}%"


def delta(current: float | None, previous: float | None) -> str:
    if current is None or previous is None:
        return "—"
    difference = current - previous
    if abs(difference) < 0.05:
        return "unchanged"
    return f"{difference:+.1f} pt"


def headline(data: dict, base: dict | None) -> list[str]:
    rows = [
        ("Lines", data.get("line_percent"), (base or {}).get("line_percent")),
        ("Functions", data.get("function_percent"), (base or {}).get("function_percent")),
        ("Branches", data.get("branch_percent"), (base or {}).get("branch_percent")),
    ]

    lines = ["| | Covered | vs base |", "|---|---|---|"]
    for name, now, before in rows:
        lines.append(f"| {name} | {pct(now)} | {delta(now, before)} |")
    return lines


def least_covered(data: dict, limit: int = 10) -> list[str]:
    files = [f for f in data.get("files", []) if f.get("line_total")]
    files.sort(key=lambda f: f.get("line_percent") or 0.0)
    worst = [f for f in files if (f.get("line_percent") or 0.0) < ATTENTION_BELOW][:limit]

    if not worst:
        return [f"Every file is above {ATTENTION_BELOW:.0f}% line coverage."]

    lines = [
        "",
        f"### Least covered ({len(worst)} file(s) under {ATTENTION_BELOW:.0f}%)",
        "",
        "| File | Lines | Covered | Branches |",
        "|---|---|---|---|",
    ]
    for f in worst:
        lines.append(
            f"| `{f['filename']}` | {pct(f.get('line_percent'))} "
            f"| {f.get('line_covered')}/{f.get('line_total')} "
            f"| {pct(f.get('branch_percent'))} |"
        )
    return lines


def render(data: dict, base: dict | None) -> str:
    parts = ["## Coverage", ""]
    parts += headline(data, base)

    if base is None:
        parts += [
            "",
            "_No coverage run on the base branch to compare against yet, so the "
            "right-hand column is empty rather than zero._",
        ]

    parts += least_covered(data)
    parts += [
        "",
        "There is no coverage threshold and this check does not gate anything. "
        "A threshold imposed before the test suite is grown produces tests "
        "written for the metric.",
        "",
        "_Measured at `-O1` with instrumentation; never compare timings from a "
        "coverage build with anything._",
    ]
    return "\n".join(parts) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, help="append a GitHub step summary here")
    parser.add_argument("--comment", type=Path, help="write a pull request comment here")
    args = parser.parse_args()

    data = load(CURRENT)
    if data is None:
        message = (
            f"No coverage summary at {CURRENT.relative_to(REPO_ROOT)} — the run did not finish.\n"
        )
        if args.summary:
            with args.summary.open("a") as handle:
                handle.write(message)
        print(message, file=sys.stderr)
        return 0  # the measurement failing is not itself a build failure

    report = render(data, load(BASELINE))

    if args.summary:
        with args.summary.open("a") as handle:
            handle.write(report)
    if args.comment:
        args.comment.write_text(report)
    if not args.summary and not args.comment:
        print(report, end="")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
