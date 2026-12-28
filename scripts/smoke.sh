#!/usr/bin/env bash
# Dock one known complex and check the engine produced a sane answer.
#
# This is a liveness check, not a measurement. It asserts that the binary runs
# and lands in the right energy range for 1IEP (imatinib / ABL kinase); it says
# nothing about accuracy. Real measurement is the benchmark framework's job.
set -euo pipefail

VINA=${1:-build/cmake/vina}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT

[ -x "$VINA" ] || { echo "no such executable: $VINA — run 'make build' first"; exit 1; }

echo "engine: $("$VINA" --version | head -1)"

"$VINA" \
    --receptor "$ROOT/example/python_scripting/1iep_receptor.pdbqt" \
    --ligand   "$ROOT/example/python_scripting/1iep_ligand.pdbqt" \
    --center_x 15.190 --center_y 53.903 --center_z 16.917 \
    --size_x 20 --size_y 20 --size_z 20 \
    --exhaustiveness 8 --seed 42 --cpu 4 \
    --out "$OUT/docked.pdbqt" > "$OUT/log.txt" 2>&1 || {
        echo "docking failed:"; cat "$OUT/log.txt"; exit 1; }

best=$(awk '/^ *1 /{print $2; exit}' "$OUT/log.txt")
[ -n "$best" ] || { echo "no pose reported:"; cat "$OUT/log.txt"; exit 1; }

echo "best pose: $best kcal/mol"

# Baseline at seed 42 is -13.22. A window this wide passes on any correct build
# and fails loudly on a broken scoring function; it is not a regression test.
awk -v b="$best" 'BEGIN { exit !(b < -11.0 && b > -16.0) }' || {
    echo "FAIL: $best kcal/mol is outside the expected range for 1IEP (-11 to -16)"
    echo "      the engine ran but is not scoring correctly"
    exit 1
}

grep -q "^MODEL" "$OUT/docked.pdbqt" || { echo "FAIL: output file has no poses"; exit 1; }

echo "ok"
