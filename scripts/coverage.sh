#!/usr/bin/env bash
# Measure how much of the engine the tests actually execute.
#
#   scripts/coverage.sh [--build-dir <dir>] [--output <dir>]
#
# Coverage will not tell you whether the tests are good. It tells you which
# parts of the engine no test has ever run, which on a codebase about to be
# optimised aggressively is the list worth having: an optimisation to code
# nothing exercises is an optimisation nothing can verify.
#
# There is deliberately NO threshold. Imposing one before the suite is grown
# produces tests written for the metric, and a number defended rather than a
# number reported.
#
# A coverage build is -O0 with instrumentation. Never benchmark one, and never
# compare its timings with anything.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

BUILD_DIR=${BUILD_DIR:-build/cmake-coverage}
OUTPUT=${OUTPUT:-build/coverage}

while [ $# -gt 0 ]; do
    case "$1" in
        --build-dir) BUILD_DIR="$2"; shift ;;
        --output)    OUTPUT="$2"; shift ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

have() { command -v "$1" >/dev/null 2>&1; }

if ! have gcovr; then
    echo "gcovr is not installed — pip install -r requirements-dev.txt" >&2
    exit 1
fi

rm -rf "$OUTPUT"
mkdir -p "$OUTPUT"

echo "═══ building with coverage instrumentation ═══"
# -O1 rather than Debug's -O0. Measured: the integration suite takes over half
# an hour at -O0 under gcov instrumentation, which is long enough that nobody
# runs it and CI stops being able to afford it. At -O1 the line attribution is
# marginally fuzzier where the optimiser merges a line, and the suite finishes
# in a few minutes. For a number that is reported rather than gated, that is
# the right side of the trade.
#
# -fno-inline keeps functions separable, which is what would otherwise be lost.
cmake -S . -B "$BUILD_DIR" -G Ninja \
    -DCMAKE_BUILD_TYPE=Debug \
    -DCMAKE_CXX_FLAGS_DEBUG="-g -O1 -fno-inline" \
    -DVYNAX_COVERAGE=ON \
    -DVYNAX_BUILD_TESTS=ON > /dev/null
cmake --build "$BUILD_DIR" --parallel "$(nproc)" > /dev/null

echo
echo "═══ unit tests ═══"
# The unit suite asserts exact floating-point values. Running it here is not
# only about coverage: an instrumented -O0 build that still produces the same
# scoring values is evidence those values do not depend on optimisation.
ctest --test-dir "$BUILD_DIR" --output-on-failure -L unit

echo
echo "═══ integration tests ═══"
# The integration suite drives the engine as a subprocess, so the C++ data is
# written on each exit regardless. The Python layer is measured only when the
# bindings have been built — they are what the suite's Python actually
# exercises, the rest of Vynax's Python being the tests themselves.
run_integration() {
    VYNAX_VINA="$PWD/$BUILD_DIR/vina" \
    VYNAX_VINA_SPLIT="$PWD/$BUILD_DIR/vina_split" \
    "$@"
}

BINDINGS_BUILT=0
compgen -G "build/python/build/lib.*/vina" > /dev/null && BINDINGS_BUILT=1

if have coverage && [ "$BINDINGS_BUILT" = 1 ]; then
    run_integration coverage run \
        --data-file "$PWD/$OUTPUT/.coverage" \
        --source vina \
        -m pytest tests/integration -q
else
    [ "$BINDINGS_BUILT" = 1 ] || echo "  (bindings not built — Python not measured)"
    run_integration python3 -m pytest tests/integration -q
fi

echo
echo "═══ C++ report ═══"
# Excluded: the tests themselves, GoogleTest, and the duplicate of src/lib that
# setup.py leaves under build/python. Measuring a test's own coverage inflates
# the number and tells you nothing.
# --gcov-ignore-parse-errors is not papering over a bug. gcovr treats a hit
# count above 2^32 as evidence that its own parser has gone wrong, and the
# engine genuinely exceeds that: one run of this suite executes the three-line
# vec constructor in common.h about 3.1e10 times. The count is real, and it is
# worth knowing on its own — it says where the engine spends itself.
gcovr \
    --root . \
    --filter 'src/lib/' --filter 'src/main/' --filter 'src/split/' \
    --exclude 'tests/' \
    --exclude 'build/' \
    --gcov-ignore-parse-errors suspicious_hits.warn_once_per_file \
    --exclude-unreachable-branches \
    --exclude-throw-branches \
    --html-details "$OUTPUT/index.html" \
    --lcov "$OUTPUT/coverage.lcov" \
    --json-summary "$OUTPUT/summary.json" \
    --print-summary \
    "$BUILD_DIR" 2>/dev/null | tee "$OUTPUT/summary.txt"

if [ -f "$OUTPUT/.coverage" ]; then
    echo
    echo "═══ Python report ═══"
    coverage report --data-file "$OUTPUT/.coverage" | tee "$OUTPUT/python-summary.txt" || true
    coverage html --data-file "$OUTPUT/.coverage" -d "$OUTPUT/python" >/dev/null 2>&1 || true
fi

echo
echo "report: $OUTPUT/index.html"
