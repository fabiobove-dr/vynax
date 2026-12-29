# What is verified

This page exists so that nothing on this site has to be taken on trust. Every
row says what is checked, how, and how often. Where something is **not**
checked, it says that instead.

Everything here runs in continuous integration on every pull request unless
the table says otherwise. The commands are the same ones a reader can run.

!!! warning "Vynax is pre-alpha"

    The engine is currently **byte-for-byte identical to AutoDock Vina 1.2.7**.
    Nothing on this page is a claim that Vynax is faster, more accurate, or
    better in any way. It is a claim about what the project can currently
    demonstrate about itself — which at this stage is infrastructure, not
    science.

## The engine produces upstream's numbers

| | |
|---|---|
| **Checked** | A CMake build and a build from upstream's own makefile are run on four configurations and compared byte for byte — the results table *and* the pose file. |
| **Result** | Identical on all four. |
| **How often** | Every push and every pull request. |
| **Command** | `make check-parity` |

The four configurations vary exhaustiveness, seed and thread count, because a
difference that appears only at one thread count is exactly the difference a
single configuration would miss.

## Results do not depend on thread count

| | |
|---|---|
| **Checked** | The same docking is run three times at a fixed seed, then once each at 1, 2, 4 and 8 threads. All seven outputs are compared by hash. |
| **Result** | All identical. |
| **How often** | Every push and every pull request. |
| **Command** | `make check-determinism` |

A result that varies with `--cpu` is a bug, not a trade-off. This check is the
precondition for every bit-exact comparison the project makes.

## Memory and threading

| | |
|---|---|
| **Checked** | A full docking run under AddressSanitizer + UndefinedBehaviorSanitizer, and under ThreadSanitizer. |
| **Result** | **Clean.** No findings from either. |
| **How often** | Every push and every pull request. |
| **Command** | `make sanitize` |

Worth stating plainly: this is 2010-era C++ that parses untrusted structure
files and runs them through a multithreaded search, and the sanitizers report
nothing. That is a better result than the codebase's age would suggest.

**But they do not catch everything.** Neither detects a read of uninitialised
stack memory — that is MemorySanitizer's territory, and MSan needs an
instrumented libc++ and Boost to avoid drowning in false positives, so it is
not in CI. Valgrind found exactly such a bug that ASan and UBSan missed
entirely; see [limitations](limitations.md#fixed-omitting-the-search-space-read-uninitialised-memory).

## Static analysis

| | |
|---|---|
| **Checked** | clang-tidy and cppcheck against a reviewed baseline of findings that already existed in the inherited code. |
| **Result** | Nine baselined findings, each with a written verdict. New findings fail the build. |
| **How often** | Every push and every pull request, inside the pinned container. |
| **Command** | `make lint` |

The verdicts are in
[`.lint-baseline-notes.md`](https://github.com/fabiobove-dr/vynax/blob/develop/.lint-baseline-notes.md).
A baseline is only honest if somebody looked at every entry, so every entry has
one — including the two that are false positives and the one that is real and
deliberately unfixed.

The analysis runs inside the pinned development container rather than against
whatever the CI runner ships. clang-tidy's findings change between its own
releases, so a baseline recorded with one version reports phantom findings
under another.

## Tests

| | | |
|---|---|---|
| **Unit** | 41 tests, 0.16 s | Scoring terms, quaternions, matrix indexing, atom typing. Exact floating-point values, run in every compiler and optimisation combination. |
| **Integration** | 37 tests, ~2 min | Every documented workflow end to end, both entry points, and eleven cases of input the engine cannot use. Structural assertions only. |
| **Regression** | not yet | Bit-exact comparison against a stored baseline. Milestone M3. |
| **Scientific** | not yet | Pose accuracy and physical validity. Milestone M3. |

```bash
make test-unit          # seconds
make test-integration   # about two minutes
```

The unit tests assert exact values because the point is to catch a change in
the last bit. They pass identically on GCC and Clang, in Debug and Release, and
in an instrumented `-O0` coverage build — which is itself evidence that the
scoring values do not depend on optimisation level.

## Coverage

| | |
|---|---|
| **Measured** | Lines **76.7%**, functions **89.4%**, branches **55.3%**. |
| **How often** | Every push and every pull request, reported as a comment. |
| **Command** | `make coverage` |

There is **no coverage threshold and no gate**. A threshold imposed before the
test suite is grown produces tests written for the metric.

The useful part is not the percentage:

| File | Line coverage | |
|---|---|---|
| `src/lib/cache.cpp` | **30.7%** | precomputed grid maps — the hottest code in profiles |
| `src/lib/ad4cache.cpp` | **55.9%** | contains the unchecked map-file parsing described in [limitations](limitations.md) |
| `src/lib/model.cpp` | 73.1% | |
| `src/lib/vina.cpp` | 74.5% | |

The least-covered file in the engine is the one most likely to be optimised.
An optimisation to `cache.cpp` today could not be verified even in principle,
and closing that gap comes before any performance work.

## What is *not* verified

Stated explicitly, because an absence is easy to miss:

- **No accuracy claim.** No pose-prediction accuracy has been measured. The
  benchmark framework is milestone M2 and does not exist yet.
- **No performance claim.** No timing has been published, and the project has
  made no optimisation.
- **No regression baseline.** Numbers are compared between builds, not against
  a stored reference. That is milestone M3.
- **Zinc metalloprotein docking and `--write_maps`** are not covered by any
  test.
- **Branch coverage is 55.3%**, and branches are where untested error paths
  hide — including the map-parsing failures above.
- **Windows and macOS are untested in CI.** Upstream's makefiles for both are
  present and unmodified, but nothing checks them.

## Reproducing all of it

```bash
git clone https://github.com/fabiobove-dr/vynax
cd vynax
make docker-build
make docker-run CMD="make doctor build test-unit test-integration lint"
make docker-run CMD="make check-parity check-determinism"
make docker-run CMD="make coverage"
```

The container pins its base image by digest and records its own toolchain at
`/etc/vynax-toolchain`. Use it whenever a result has to be comparable to
someone else's: `debian:bookworm` moves, and a number produced under a
different compiler is not the same number.
