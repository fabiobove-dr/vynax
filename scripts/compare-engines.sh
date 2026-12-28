#!/usr/bin/env bash
# Compare two vina binaries byte for byte on identical input.
#
#   scripts/compare-engines.sh <binary-a> <binary-b>
#
# Used to prove that a change which must not alter results did not alter them:
# the CMake migration, a refactor, an LTO build. It is not a regression suite —
# it compares two binaries against each other, not against stored baselines.
# That is #14's job.
set -euo pipefail

A=${1:?usage: compare-engines.sh <binary-a> <binary-b>}
B=${2:?usage: compare-engines.sh <binary-a> <binary-b>}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

R="$ROOT/example/python_scripting/1iep_receptor.pdbqt"
L="$ROOT/example/python_scripting/1iep_ligand.pdbqt"
BOX=(--center_x 15.190 --center_y 53.903 --center_z 16.917
     --size_x 20 --size_y 20 --size_z 20)

# exhaustiveness, seed, cpu — varied so a difference that only shows under
# one scheduling pattern is not missed.
CONFIGS=(
    "8 42 4"
    "16 7 2"
    "8 12345 1"
    "4 999 8"
)

printf 'A: %s\n   %s\n' "$A" "$("$A" --version | head -1)"
printf 'B: %s\n   %s\n\n' "$B" "$("$B" --version | head -1)"

failed=0

for cfg in "${CONFIGS[@]}"; do
    read -r exh seed cpu <<< "$cfg"

    for side in A B; do
        bin=$([ "$side" = A ] && echo "$A" || echo "$B")
        "$bin" --receptor "$R" --ligand "$L" "${BOX[@]}" \
               --exhaustiveness "$exh" --seed "$seed" --cpu "$cpu" \
               --out "$WORK/$side.pdbqt" > "$WORK/$side.log" 2>&1
    done

    # The log carries a progress bar and timing-dependent lines; compare the
    # reported results table and the pose file, which are what must match.
    for side in A B; do
        grep -E '^ +[0-9]+ ' "$WORK/$side.log" > "$WORK/$side.table" || true
    done

    best=$(awk '/^ *1 /{print $2; exit}' "$WORK/A.log")

    if diff -q "$WORK/A.table" "$WORK/B.table" >/dev/null \
       && diff -q "$WORK/A.pdbqt" "$WORK/B.pdbqt" >/dev/null; then
        printf '  exhaustiveness=%-3s seed=%-6s cpu=%-2s  identical   best %s\n' \
            "$exh" "$seed" "$cpu" "$best"
    else
        printf '  exhaustiveness=%-3s seed=%-6s cpu=%-2s  DIFFERS\n' "$exh" "$seed" "$cpu"
        diff "$WORK/A.table" "$WORK/B.table" | head -20 || true
        diff "$WORK/A.pdbqt" "$WORK/B.pdbqt" | head -20 || true
        failed=1
    fi
done

echo
if [ "$failed" -ne 0 ]; then
    echo "FAIL: the two binaries do not produce identical output"
    exit 1
fi
echo "ok: identical on ${#CONFIGS[@]} configurations"
