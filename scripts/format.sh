#!/usr/bin/env bash
# Format Vynax code.
#
#   scripts/format.sh [--check] [--staged] [--all] [--base <ref>]
#
# C++ is formatted on **changed lines only**, via git-clang-format. The
# inherited AutoDock Vina sources have never been machine-formatted, and
# reformatting them would produce a ~7000-line diff in files Vynax has no
# reason to touch — destroying `git blame` and making every future upstream
# merge harder, in exchange for nothing. --all exists for the day a wholesale
# reformat is decided deliberately; it is not the default and should be its
# own commit, recorded in .git-blame-ignore-revs.
#
# Python is formatted wholesale, because Vynax's own Python is new.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

CHECK=0
STAGED=0
ALL=0
BASE="${VYNAX_FORMAT_BASE:-}"

while [ $# -gt 0 ]; do
    case "$1" in
        --check)  CHECK=1 ;;
        --staged) STAGED=1 ;;
        --all)    ALL=1 ;;
        --base)   BASE="$2"; shift ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

have() { command -v "$1" >/dev/null 2>&1; }

status=0

# ---- C++ --------------------------------------------------------------------

if ! have clang-format; then
    echo "clang-format: not installed — skipping C++ (make setup, or use the container)"
else
    if [ "$ALL" = 1 ]; then
        echo "clang-format: ENTIRE TREE — this is not the usual thing to do"
        files=$(git ls-files 'src/**/*.cpp' 'src/**/*.h')
        if [ "$CHECK" = 1 ]; then
            if ! clang-format --dry-run --Werror $files 2>/dev/null; then status=1; fi
        else
            clang-format -i $files
        fi
    else
        gcf=$(command -v git-clang-format || echo "")
        if [ -z "$gcf" ]; then
            echo "git-clang-format: not installed — skipping C++"
        else
            if [ "$STAGED" = 1 ]; then
                range=""
            else
                if [ -z "$BASE" ]; then
                    BASE=$(git merge-base HEAD origin/develop 2>/dev/null \
                        || git merge-base HEAD develop 2>/dev/null \
                        || echo HEAD)
                fi
                range="$BASE"
            fi

            if [ "$CHECK" = 1 ]; then
                out=$(git clang-format --diff $range -- 'src/*' 2>/dev/null || true)
                case "$out" in
                    ""|*"no modified files"*|*"did not modify"*)
                        echo "clang-format: changed C++ lines are clean" ;;
                    *)
                        echo "clang-format: changed C++ lines need formatting"
                        echo "$out"
                        echo
                        echo "  fix with: make format"
                        status=1 ;;
                esac
            else
                git clang-format $range -- 'src/*' >/dev/null 2>&1 || true
                echo "clang-format: formatted changed C++ lines"
            fi
        fi
    fi
fi

# ---- Python -----------------------------------------------------------------

if ! have ruff; then
    echo "ruff: not installed — skipping Python (pip install -r requirements-dev.txt)"
else
    if [ "$CHECK" = 1 ]; then
        ruff format --check . || status=1
        ruff check . || status=1
    else
        ruff format .
        ruff check --fix .
    fi
fi

exit $status
