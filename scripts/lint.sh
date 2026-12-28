#!/usr/bin/env bash
# Static analysis for Vynax.
#
#   scripts/lint.sh [--baseline] [--build-dir <dir>]
#
# This codebase is from 2010 and has never been linted. Running clang-tidy and
# cppcheck over it cold produces hundreds of findings; failing CI on all of them
# would mean the lint gate is permanently red, which is the same as having no
# gate at all, with more CI minutes spent.
#
# So: pre-existing findings are recorded in a baseline file and ignored. New
# findings fail. --baseline regenerates the file, which should happen only when
# a pull request deliberately accepts or fixes findings, and the diff to the
# baseline should be reviewed like any other.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

BUILD_DIR=${BUILD_DIR:-build/cmake}
REGEN=0

while [ $# -gt 0 ]; do
    case "$1" in
        --baseline)  REGEN=1 ;;
        --build-dir) BUILD_DIR="$2"; shift ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

BASELINE_TIDY=.lint-baseline-clang-tidy.txt
BASELINE_CPPCHECK=.lint-baseline-cppcheck.txt
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

have() { command -v "$1" >/dev/null 2>&1; }
status=0

SOURCES=$(git ls-files 'src/lib/*.cpp' 'src/main/*.cpp' 'src/split/*.cpp')

# Findings are normalised to `file:check: message` — line numbers are dropped
# deliberately, so that adding a line to a file does not resurrect every
# finding below it as "new".
normalise() { sed -E 's/:[0-9]+:[0-9]+:/:/' | sed -E 's/^.*\/(src\/)/\1/' | sort -u; }

compare() { # name current baseline
    local name=$1 current=$2 baseline=$3
    if [ ! -f "$baseline" ]; then
        echo "  no baseline yet — recording $(wc -l < "$current") finding(s)"
        cp "$current" "$baseline"
        return 0
    fi
    local new
    new=$(comm -23 "$current" "$baseline" || true)
    local fixed
    fixed=$(comm -13 "$current" "$baseline" || true)

    if [ -n "$fixed" ]; then
        printf '  %s finding(s) no longer reported — run `make lint-baseline` to record that\n' \
            "$(printf '%s\n' "$fixed" | wc -l)"
    fi
    if [ -n "$new" ]; then
        printf '\n  %s NEW %s finding(s):\n\n' "$(printf '%s\n' "$new" | wc -l)" "$name"
        printf '%s\n' "$new" | sed 's/^/    /'
        echo
        return 1
    fi
    echo "  no new findings ($(wc -l < "$baseline") baselined)"
    return 0
}

# ---- formatting -------------------------------------------------------------

echo "format"
bash scripts/format.sh --check | sed 's/^/  /' || status=1

# ---- clang-tidy -------------------------------------------------------------

echo
echo "clang-tidy"
if ! have clang-tidy; then
    echo "  not installed — skipping"
elif [ ! -f "$BUILD_DIR/compile_commands.json" ]; then
    echo "  $BUILD_DIR/compile_commands.json missing — run 'make build' first"
    status=1
else
    # shellcheck disable=SC2086
    clang-tidy -p "$BUILD_DIR" --quiet $SOURCES 2>/dev/null \
        | grep -E '\[[a-z0-9-]+,?[a-z0-9.-]*\]$' \
        | normalise > "$WORK/tidy.txt" || true
    if [ "$REGEN" = 1 ]; then
        cp "$WORK/tidy.txt" "$BASELINE_TIDY"
        echo "  baseline written: $(wc -l < "$BASELINE_TIDY") finding(s)"
    else
        compare clang-tidy "$WORK/tidy.txt" "$BASELINE_TIDY" || status=1
    fi
fi

# ---- cppcheck ---------------------------------------------------------------

echo
echo "cppcheck"
if ! have cppcheck; then
    echo "  not installed — skipping"
else
    cppcheck --enable=warning,performance,portability \
             --inline-suppr \
             --suppress=missingIncludeSystem \
             --suppress=unusedFunction \
             --suppress=unknownMacro \
             --suppress=unmatchedSuppression \
             --std=c++11 \
             --library=boost \
             --quiet \
             --template='{file}:{line}:{column}: [{id}] {message}' \
             -I src/lib \
             $SOURCES 2>&1 \
        | grep -E '^\S+:[0-9]+' \
        | normalise > "$WORK/cppcheck.txt" || true
    if [ "$REGEN" = 1 ]; then
        cp "$WORK/cppcheck.txt" "$BASELINE_CPPCHECK"
        echo "  baseline written: $(wc -l < "$BASELINE_CPPCHECK") finding(s)"
    else
        compare cppcheck "$WORK/cppcheck.txt" "$BASELINE_CPPCHECK" || status=1
    fi
fi

echo
if [ "$status" -ne 0 ]; then
    echo "lint: FAILED"
else
    echo "lint: ok"
fi
exit $status
