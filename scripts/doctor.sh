#!/usr/bin/env bash
# Report whether this machine can build, test and benchmark Vynax.
# Exits non-zero if something required is missing.
set -uo pipefail

red()  { printf '\033[31m%s\033[0m' "$1"; }
grn()  { printf '\033[32m%s\033[0m' "$1"; }
yel()  { printf '\033[33m%s\033[0m' "$1"; }

missing=0

row() { # name status detail
    printf '  %-18s %s %s\n' "$1" "$2" "${3:-}"
}

check_required() { # label command version-cmd
    local label=$1 cmd=$2 vcmd=${3:-}
    if command -v "$cmd" >/dev/null 2>&1; then
        row "$label" "$(grn ok)" "$( [ -n "$vcmd" ] && eval "$vcmd" 2>/dev/null | head -1 )"
    else
        row "$label" "$(red MISSING)" "required"
        missing=$((missing + 1))
    fi
}

check_optional() { # label command purpose version-cmd
    local label=$1 cmd=$2 purpose=$3 vcmd=${4:-}
    if command -v "$cmd" >/dev/null 2>&1; then
        row "$label" "$(grn ok)" "$( [ -n "$vcmd" ] && eval "$vcmd" 2>/dev/null | head -1 )"
    else
        row "$label" "$(yel '  --')" "optional — $purpose"
    fi
}

printf '\n\033[1mVynax environment\033[0m\n\n'
printf '  %s %s\n\n' "$(uname -s)" "$(uname -m)"

printf '\033[1mBuild\033[0m\n'
check_required "C++ compiler" "${CXX:-c++}" '${CXX:-c++} --version'
check_required "cmake"        cmake         'cmake --version'
check_optional "ninja"        ninja         'faster builds; set GENERATOR="Unix Makefiles" without it' 'ninja --version'
check_optional "ccache"       ccache        'much faster rebuilds' 'ccache --version'
check_required "git"          git           'git --version'

printf '\n\033[1mBoost\033[0m\n'
boost_hdr=""
for d in /usr/include /usr/local/include "${BOOST_ROOT:-}/include" \
         "$( (brew --prefix 2>/dev/null || true) )/include"; do
    [ -n "$d" ] && [ -f "$d/boost/version.hpp" ] && { boost_hdr="$d/boost/version.hpp"; break; }
done
if [ -n "$boost_hdr" ]; then
    v=$(sed -n 's/.*BOOST_LIB_VERSION "\(.*\)".*/\1/p' "$boost_hdr" | tr '_' '.')
    row "headers" "$(grn ok)" "$v  ($boost_hdr)"
    if [ "$(printf '%s\n1.74\n' "$v" | sort -V | head -1)" != "1.74" ]; then
        row "version" "$(red TOO OLD)" "need >= 1.74"
        missing=$((missing + 1))
    fi
else
    row "headers" "$(red MISSING)" "install libboost-all-dev (Debian) or boost (brew)"
    missing=$((missing + 1))
fi

printf '\n\033[1mPython\033[0m\n'
check_required "python3" python3 'python3 --version'
check_optional "swig"    swig    'Python bindings' 'swig -version | sed -n 2p'
check_optional "ruff"    ruff    'Python lint and format' 'ruff --version'

printf '\n\033[1mAnalysis and benchmarking\033[0m\n'
check_optional "clang-format" clang-format 'make format' 'clang-format --version'
check_optional "clang-tidy"   clang-tidy   'make lint'   'clang-tidy --version | head -1'
check_optional "cppcheck"     cppcheck     'make lint'   'cppcheck --version'
check_optional "perf"         perf         'make profile'
check_optional "valgrind"     valgrind     'make profile-memory' 'valgrind --version'
check_optional "docker"       docker       'reproducible builds' 'docker --version'

printf '\n'
if [ "$missing" -gt 0 ]; then
    printf '  %s %d required component(s) missing. Try: make setup\n\n' "$(red '✗')" "$missing"
    exit 1
fi
printf '  %s ready to build\n\n' "$(grn '✓')"
