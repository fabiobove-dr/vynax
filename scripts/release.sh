#!/usr/bin/env bash
# Assemble a Vynax release.
#
#   scripts/release.sh [--version vX.Y.Z] [--publish]
#
# Dry run by default: it builds everything and checks everything, and writes
# nothing to GitHub. --publish is only for the release workflow.
#
# The preflight checks are the point of this script. Assembling tarballs is
# easy; refusing to ship something that cannot be reproduced is the part that
# has to be automated, because it is the part a human under deadline skips.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

VERSION=""
PUBLISH=0
OUT="dist"

while [ $# -gt 0 ]; do
    case "$1" in
        --version) VERSION="$2"; shift ;;
        --publish) PUBLISH=1 ;;
        --out)     OUT="$2"; shift ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

[ -n "$VERSION" ] || VERSION="$(git describe --tags --exact-match 2>/dev/null || true)"

if [ -z "$VERSION" ]; then
    echo "no version: pass --version vX.Y.Z, or run on a tagged commit" >&2
    exit 2
fi

# A pre-release is allowed to ship without a benchmark report. A release is not.
case "$VERSION" in
    v[0-9]*.[0-9]*.[0-9]*-*) PRERELEASE=1 ;;
    v[0-9]*.[0-9]*.[0-9]*)   PRERELEASE=0 ;;
    *) echo "version '$VERSION' is not vX.Y.Z or vX.Y.Z-suffix" >&2; exit 2 ;;
esac

BENCHMARK_REPORT="benchmarks/reports/${VERSION}/report.md"
FAILED=0

note() { printf '  %s\n' "$*"; }
fail() { printf '  FAIL  %s\n' "$*"; FAILED=1; }
pass() { printf '  ok    %s\n' "$*"; }

echo "═══════════════════════════════════════════════════════════"
echo "  Vynax $VERSION"
[ "$PRERELEASE" = 1 ] && echo "  pre-release"
[ "$PUBLISH" = 1 ] && echo "  PUBLISHING" || echo "  dry run — nothing will be published"
echo "═══════════════════════════════════════════════════════════"
echo
echo "─── preflight ───"

# ── the tree is what it says it is ────────────────────────────────────────────
if [ -n "$(git status --porcelain)" ]; then
    fail "working tree is dirty — a release must be reproducible from a commit"
else
    pass "working tree clean"
fi

# ── the changelog has something to say about this version ─────────────────────
if grep -q "^## \[${VERSION#v}\]" CHANGELOG.md; then
    pass "CHANGELOG.md has a section for ${VERSION#v}"
else
    fail "CHANGELOG.md has no '## [${VERSION#v}]' section"
fi

# ── the binary does not lie about what it is (#77) ────────────────────────────
# git describe follows Vynax's tags. Before #77 the version string prefixed
# upstream's name to it, so tagging v0.1.0 made the binary announce itself as
# "AutoDock Vina v0.1.0" -- a release upstream has never made. That string goes
# into the header of every log and every output file, which is exactly what a
# reader uses to attribute a result, so it is checked before anything ships.
if [ -x "build/cmake/vina" ] || [ -x "build/cmake-docker/vina" ]; then
    VINA="build/cmake/vina"; [ -x "$VINA" ] || VINA="build/cmake-docker/vina"
    REPORTED="$("$VINA" --version 2>/dev/null | head -1)"
    if ! printf '%s' "$REPORTED" | grep -q "^Vynax "; then
        fail "the binary reports '$REPORTED' — it must name Vynax (#77)"
    elif ! printf '%s' "$REPORTED" | grep -q "(AutoDock Vina "; then
        fail "the binary reports '$REPORTED' — it must record its upstream baseline (#77)"
    else
        pass "version string: $REPORTED"
    fi
else
    note "vina is not built yet — the version string is checked after the build"
fi

# ── the result can be reproduced ──────────────────────────────────────────────
if [ -f "$BENCHMARK_REPORT" ]; then
    pass "benchmark report: $BENCHMARK_REPORT"
elif [ "$PRERELEASE" = 1 ]; then
    note "WARNING  no benchmark report at $BENCHMARK_REPORT"
    note "         allowed because this is a pre-release; the release notes will say so"
else
    fail "no benchmark report at $BENCHMARK_REPORT"
    fail "a release without reproducible benchmarks does not ship — see ROADMAP.md"
fi

echo
if [ "$FAILED" = 1 ]; then
    echo "preflight failed — nothing assembled" >&2
    exit 1
fi
pass "preflight"

# ── build ─────────────────────────────────────────────────────────────────────
echo
echo "─── build ───"
rm -rf "$OUT"
mkdir -p "$OUT"

# Static, so the binary runs on a machine that is not this one. Upstream's
# release link does the same.
cmake -S . -B build/release -G Ninja \
      -DCMAKE_BUILD_TYPE=Release -DVYNAX_STATIC=ON > /dev/null
cmake --build build/release --parallel "$(nproc)" > /dev/null
note "built vina and vina_split, static"

# Asserted on the artifact that is about to be shipped, not on some other build
# of the same commit. Positive assertions: the old check only caught the exact
# version being tagged, so a wrong string in any other shape passed it.
REPORTED="$(build/release/vina --version | head -1)"
if ! printf '%s' "$REPORTED" | grep -q "^Vynax .*(AutoDock Vina "; then
    echo "  FAIL  the binary reports '$REPORTED' — it must name Vynax and its upstream baseline (#77)" >&2
    exit 1
fi
note "version string: $REPORTED"

# ── the checks that make the artifact worth shipping ──────────────────────────
#
# These run against the binary that is about to be shipped, not against some
# other build of the same commit. They are hard gates: `cmd && pass` was the
# first version and it silently assembled a release whose verification had
# failed, because a command on the left of && is a tested command and set -e
# does not fire. The explicit if/exit is the whole point of this block.
echo
echo "─── verification ───"

if bash scripts/check-determinism.sh build/release/vina > /dev/null 2>&1; then
    pass "deterministic across thread counts"
else
    echo "  FAIL  the release binary is not deterministic" >&2
    exit 1
fi

# Build upstream's makefile binary and compare against the one being shipped.
# CI proves parity on every push, but a release assembled on a laptop has had
# no CI, and this is the project's central claim about the artifact.
note "building the upstream makefile binary to compare against"
make -s -C build/linux/release clean > /dev/null 2>&1 || true
if make -s -C build/linux/release -j "$(nproc)" > /dev/null 2>&1 \
   && bash scripts/compare-engines.sh build/release/vina build/linux/release/vina > /dev/null 2>&1; then
    pass "byte-identical to the upstream makefile build"
else
    echo "  FAIL  the release binary does not match the makefile build" >&2
    exit 1
fi

# ── assemble ──────────────────────────────────────────────────────────────────
echo
echo "─── artifacts ───"

git archive --format=tar.gz --prefix="vynax-${VERSION#v}/" -o "$OUT/vynax-${VERSION#v}-source.tar.gz" HEAD
note "source archive"

install -m 755 build/release/vina       "$OUT/vina-${VERSION}-linux-x86_64"
install -m 755 build/release/vina_split "$OUT/vina_split-${VERSION}-linux-x86_64"
note "static binaries"

python3 scripts/sbom.py --binary build/release/vina --version "$VERSION" \
        --output "$OUT/vynax-${VERSION}-sbom.cdx.json" > /dev/null
note "CycloneDX SBOM"

cp docs/limitations.md "$OUT/KNOWN-LIMITATIONS.md"
note "known limitations"

[ -f "$BENCHMARK_REPORT" ] && cp "$BENCHMARK_REPORT" "$OUT/BENCHMARK-REPORT.md" && note "benchmark report"

# The changelog section for this version, from its heading to the next one.
awk -v v="## [${VERSION#v}]" '
    $0 ~ "^## \\[" { if (found) exit; if (index($0, v) == 1) found = 1 }
    found { print }
' CHANGELOG.md > "$OUT/RELEASE-NOTES.md"

# What this release corresponds to upstream. Without it a reader cannot tell
# which AutoDock Vina a Vynax version number means.
cat >> "$OUT/RELEASE-NOTES.md" <<EOF

## Provenance

| | |
|---|---|
| Vynax version | \`$VERSION\` |
| Commit | \`$(git rev-parse HEAD)\` |
| Upstream baseline | AutoDock Vina \`v1.2.7\` (\`8eb40404f4f45608acb3b01427587ac049f27c1f\`) |
| Binary reports | \`$REPORTED\` |
| Built | $(date -u +%Y-%m-%dT%H:%M:%SZ) |

Verified for this release: deterministic across 1, 2, 4 and 8 threads, and
byte-identical to the upstream makefile build.
EOF

if [ ! -f "$BENCHMARK_REPORT" ]; then
    cat >> "$OUT/RELEASE-NOTES.md" <<'EOF'

## No benchmark report

**This pre-release ships without one.** No performance or accuracy measurement
has been made, so nothing here is a claim about either. Do not quote this
release as evidence of anything.

A final release cannot be built in this state: `scripts/release.sh` refuses it.
EOF
    note "release notes (with the missing-benchmark warning)"
else
    note "release notes"
fi

( cd "$OUT" && sha256sum ./* > SHA256SUMS )
note "SHA256SUMS"

echo
echo "─── $OUT ───"
ls -1sh "$OUT" | tail -n +2

if [ "$PUBLISH" = 0 ]; then
    echo
    echo "dry run — nothing published. Pass --publish to create the GitHub release."
    exit 0
fi

echo
echo "─── publishing ───"
ARGS=(--title "Vynax $VERSION" --notes-file "$OUT/RELEASE-NOTES.md")
[ "$PRERELEASE" = 1 ] && ARGS+=(--prerelease)
gh release create "$VERSION" "${ARGS[@]}" "$OUT"/*
echo "published: $VERSION"
