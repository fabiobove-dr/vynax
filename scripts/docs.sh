#!/usr/bin/env bash
# Build the documentation site.
#
#   scripts/docs.sh [--serve] [--strict]
#
# The CLI reference is generated from the built binary rather than written by
# hand, so it cannot drift from the binary it documents. The C++ API reference
# comes from Doxygen and is folded into the site under /api/.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

SERVE=0
STRICT=1

while [ $# -gt 0 ]; do
    case "$1" in
        --serve)    SERVE=1 ;;
        --no-strict) STRICT=0 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

have() { command -v "$1" >/dev/null 2>&1; }

if ! have mkdocs; then
    echo "mkdocs is not installed — pip install -r requirements-dev.txt" >&2
    exit 1
fi

echo "═══ command line reference ═══"
if python3 scripts/gen-cli-docs.py; then
    :
else
    echo "  vina is not built, so cli.md was not regenerated"
    if [ ! -f docs/cli.md ]; then
        echo "  and there is no previous copy — run 'make build' first" >&2
        exit 1
    fi
fi

echo
echo "═══ C++ API reference ═══"
if have doxygen; then
    doxygen Doxyfile > /dev/null
    rm -rf docs/api
    cp -r build/doxygen/html docs/api
    echo "  generated $(find docs/api -name '*.html' | wc -l) pages"
else
    echo "  doxygen is not installed — the C++ API section will be missing"
    mkdir -p docs/api
    cat > docs/api/index.html <<'HTML'
<!DOCTYPE html>
<meta charset="utf-8">
<title>C++ API reference — not built</title>
<h1>C++ API reference</h1>
<p>This copy of the site was built without Doxygen, so the API reference is
missing. Install Doxygen and rebuild, or use the published site.</p>
HTML
fi

echo
echo "═══ benchmark dashboard ═══"
# Generated from the recorded history, not from whatever happens to be in a
# results directory. With no history it renders an empty page that says so:
# a dashboard showing a smoke run as though it were a benchmark would be
# worse than one showing nothing.
mkdir -p docs/benchmarks
python3 - <<'DASH'
import sys
from pathlib import Path

sys.path.insert(0, "benchmarks")
from reports import history

entries = history.read(Path("benchmarks/history.jsonl"))
history.write(entries, Path("docs/benchmarks/index.html"))
print(f"dashboard: {len(entries)} recorded run(s)")
DASH

echo
echo "═══ site ═══"
# --strict turns a broken internal link into a build failure. A documentation
# site whose own links are wrong undermines the thing it exists to support.
ARGS=()
[ "$STRICT" = 1 ] && ARGS+=(--strict)

if [ "$SERVE" = 1 ]; then
    mkdocs serve "${ARGS[@]}"
else
    mkdocs build "${ARGS[@]}"
    echo
    echo "site: site/index.html"
fi
