#!/usr/bin/env bash
# Check that docking output depends on the seed and on nothing else.
#
#   scripts/check-determinism.sh [binary]
#
# Two properties, both preconditions for bit-exact regression testing (#14):
#
#   1. The same seed, run repeatedly, gives identical output.
#   2. The same seed gives identical output regardless of --cpu.
#
# If (2) were false, every multithreaded benchmark this project produces would
# be unreproducible, and no amount of care elsewhere would fix it. Checking it
# on every push is cheap; discovering it is false during M3 would not be.
set -euo pipefail

VINA=${1:-build/cmake/vina}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

R="$ROOT/example/python_scripting/1iep_receptor.pdbqt"
L="$ROOT/example/python_scripting/1iep_ligand.pdbqt"
BOX=(--center_x 15.190 --center_y 53.903 --center_z 16.917
     --size_x 20 --size_y 20 --size_z 20)
SEED=42

run() { # label cpu
    "$VINA" --receptor "$R" --ligand "$L" "${BOX[@]}" \
            --exhaustiveness 8 --seed "$SEED" --cpu "$2" \
            --out "$WORK/$1.pdbqt" > "$WORK/$1.log" 2>&1
    sha256sum < "$WORK/$1.pdbqt" | cut -d' ' -f1
}

echo "engine: $("$VINA" --version | head -1)"
echo

echo "repeated runs, --seed $SEED --cpu 4"
r1=$(run rep1 4); r2=$(run rep2 4); r3=$(run rep3 4)
for h in "$r1" "$r2" "$r3"; do printf '  %s\n' "${h:0:16}"; done
if [ "$r1" != "$r2" ] || [ "$r2" != "$r3" ]; then
    echo "FAIL: the same seed does not reproduce"
    exit 1
fi
echo "  identical"
echo

echo "thread counts, --seed $SEED"
ref=""
for n in 1 2 4 8; do
    h=$(run "t$n" "$n")
    best=$(awk '/^ *1 /{print $2; exit}' "$WORK/t$n.log")
    printf '  cpu=%-2s best=%-8s %s\n' "$n" "$best" "${h:0:16}"
    [ -z "$ref" ] && ref=$h
    if [ "$h" != "$ref" ]; then
        echo
        echo "FAIL: output depends on --cpu."
        echo "      Results must not depend on thread count. This invalidates"
        echo "      every multithreaded benchmark until it is fixed."
        exit 1
    fi
done
echo "  identical"
echo
echo "ok"
