#!/usr/bin/env bash
# Build and exercise Vynax under the sanitizers.
#
#   scripts/sanitize.sh [address+undefined|thread|address|undefined] [...]
#
# The engine parses untrusted structure files in C++11 and runs them through a
# multithreaded search. Those are the two places where a memory or threading
# bug produces a wrong scientific answer rather than an obvious crash, which is
# the worst possible failure mode for this project.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

SANITIZERS=("$@")
[ ${#SANITIZERS[@]} -eq 0 ] && SANITIZERS=("address+undefined" "thread")

R=example/python_scripting/1iep_receptor.pdbqt
L=example/python_scripting/1iep_ligand.pdbqt
BOX=(--center_x 15.190 --center_y 53.903 --center_z 16.917
     --size_x 20 --size_y 20 --size_z 20)

# Stop at the first finding. The permissive settings these replace produced a
# 17 GB log of repeated `AddressSanitizer:DEADLYSIGNAL` in one run: with
# abort_on_error=0, a sanitizer that dies inside its own error handler loops
# forever. The output is also hard-capped below, because getting this wrong
# fills the disk rather than failing the build.
export ASAN_OPTIONS="detect_leaks=1:abort_on_error=1:print_stacktrace=1:max_redzone=256"
export UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1"
export TSAN_OPTIONS="halt_on_error=1:second_deadlock_stack=1:history_size=4"

# Belt and braces. A sanitized run of this workload takes well under this.
RUN_TIMEOUT=${VYNAX_SANITIZE_TIMEOUT:-900}
MAX_LOG_BYTES=${VYNAX_SANITIZE_MAX_LOG:-$((8 * 1024 * 1024))}
[ -f scripts/sanitizer-suppressions.txt ] && \
    export LSAN_OPTIONS="suppressions=$PWD/scripts/sanitizer-suppressions.txt"

status=0

for san in "${SANITIZERS[@]}"; do
    dir="build/cmake-san-${san//+/-}"
    echo
    echo "═══ $san ═══"

    cmake -S . -B "$dir" -G Ninja \
        -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        -DVYNAX_SANITIZER="$san" > /dev/null
    cmake --build "$dir" --parallel "$(nproc)" > /dev/null

    # Exhaustiveness is kept low: a sanitized build is 2-20x slower, and the
    # point is to exercise the code paths, not to dock well. Thread count is
    # above one for TSan, which sees nothing in a single-threaded run.
    log="$dir/sanitizer.log"
    # head closes the pipe once the cap is reached, which kills a looping
    # reporter instead of letting it write until the disk is full.
    if timeout --signal=KILL "$RUN_TIMEOUT" \
         "$dir/vina" --receptor "$R" --ligand "$L" "${BOX[@]}" \
         --exhaustiveness 2 --seed 42 --cpu 4 \
         --out "$dir/out.pdbqt" 2>&1 | head -c "$MAX_LOG_BYTES" > "$log"; then
        rc=${PIPESTATUS[0]}
    else
        rc=${PIPESTATUS[0]}
    fi

    # ThreadSanitizer refuses to start when the kernel randomises mmap over
    # more bits than its shadow-memory layout allows. Ubuntu 24.04 and other
    # recent kernels default vm.mmap_rnd_bits to 32, and TSan needs <= 28.
    # This is an environment problem, not a finding, and saying so saves the
    # next person an afternoon.
    if grep -q "unexpected memory mapping" "$log" 2>/dev/null; then
        echo "  ThreadSanitizer could not start: the kernel's mmap randomisation is too wide."
        echo
        echo "    current: vm.mmap_rnd_bits = $(sysctl -n vm.mmap_rnd_bits 2>/dev/null || echo unknown)"
        echo "    needed : 28 or fewer"
        echo
        echo "  On the host:    sudo sysctl -w vm.mmap_rnd_bits=28"
        echo "  In a container: it also needs --security-opt seccomp=unconfined,"
        echo "                  because setarch -R uses personality(), which"
        echo "                  Docker's default profile blocks."
        echo
        echo "  This is an environment limitation, not a code finding."
        status=1
        continue
    fi

    if [ "$rc" = 137 ]; then
        echo "  TIMED OUT after ${RUN_TIMEOUT}s — killed"
        tail -20 "$log" | sed "s/^/    /"
        status=1
        continue
    fi
    if [ "$(stat -c %s "$log")" -ge "$MAX_LOG_BYTES" ]; then
        echo "  log hit the ${MAX_LOG_BYTES}-byte cap: the sanitizer is looping"
        head -20 "$log" | sed "s/^/    /"
        status=1
        continue
    fi

    # Sanitizers do not necessarily fail the process; grep for the report.
    if grep -qE "(ERROR|WARNING): (AddressSanitizer|ThreadSanitizer|LeakSanitizer)|runtime error:" "$log"; then
        echo "  FINDINGS:"
        grep -E -A5 "(ERROR|WARNING): (AddressSanitizer|ThreadSanitizer|LeakSanitizer)|runtime error:" "$log" \
            | head -60 | sed 's/^/    /'
        status=1
    elif [ "$rc" -ne 0 ]; then
        echo "  the engine exited $rc with no sanitizer report:"
        tail -20 "$log" | sed 's/^/    /'
        status=1
    else
        echo "  clean"
    fi
done

echo
[ "$status" -ne 0 ] && echo "sanitize: FINDINGS — see above" || echo "sanitize: clean"
exit $status
