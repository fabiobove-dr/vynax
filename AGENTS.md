# AGENTS.md

Operating instructions for AI coding agents working in this repository. Human
contributors will find it useful too, but it is written for an agent that has
just been dropped into the codebase with no context.

Read this before the first edit. If something here contradicts a task
description, this file wins, and say so in the pull request.

---

## 1. What this project is

Vynax is a **fork of AutoDock Vina 1.2.7**, a molecular docking engine written
in C++ with Python bindings. Docking predicts how a small molecule (ligand)
binds to a protein (receptor): a search algorithm explores poses, a scoring
function rates them, and the best-scoring poses are written out.

The project's purpose is not "make Vina faster". It is **make claims about
Vina that can be checked**. Measurement comes before optimisation, and
optimisation comes before new science.

**Current state: the engine is byte-for-byte identical to AutoDock Vina
1.2.7.** If your change makes `vina` produce a different number, that is a
scientific change and the rules in section 7 apply, however small the diff.

## 2. The rule that matters most

> **A pull request does exactly one kind of thing.**

| Kind | Branch prefix | May change behaviour? |
|---|---|---|
| Refactor | `refactor/` | No — bit-identical output required |
| Optimisation | `perf/` | No — bit-identical output required |
| Scientific | `science/` | Yes — with evidence |
| Feature | `feature/` | Only in new, opt-in code paths |
| Fix | `fix/` | Yes if the old behaviour was wrong — say so |
| Benchmark | `benchmark/` | Never touches `src/` |
| Docs | `docs/` | Never touches `src/` |

Mixing them makes the benchmark unable to attribute the effect, which destroys
the only thing this project has to offer. If a task seems to require mixing
them, split it into two pull requests and say why.

## 3. Repository layout

```
CMakeLists.txt  The build
Makefile        Command surface; a dispatcher, not build logic
cmake/          CMake modules: options, compiler flags, guard rails
scripts/        doctor, setup, smoke
src/lib/        Engine: scoring, search, model, I/O.          ← the core
src/main/       vina CLI entry point
src/split/      vina_split utility
build/          Upstream makefiles, kept until CMake is trusted
build/python/   Python bindings (SWIG) and packaging
build/cmake/    CMake build tree (generated, ignored)
docs/           Sphinx documentation (upstream)
example/        Example receptor/ligand inputs
data/           Scoring function parameter data
tests/          Test suites                                    ← being built, M1/M3
benchmarks/     Independent benchmark framework                ← being built, M2
docker/         Development and CI containers                  ← being built, M1
```

Key files in `src/lib/`, in rough order of how often they matter:

| File | What it is |
|---|---|
| `vina.cpp` / `vina.h` | Top-level engine API. Start here. |
| `model.cpp` / `model.h` | Molecular system: atoms, coordinates, torsions |
| `monte_carlo.cpp` | Global search |
| `quasi_newton.cpp`, `bfgs.h` | Local optimisation |
| `cache.cpp`, `ad4cache.cpp` | Precomputed grid maps — hot in profiles, and the **least covered** code in the engine (31% and 56%) |
| `non_cache.cpp` | Grid-free scoring path |
| `conf.h`, `coords.cpp` | Pose representation |
| `parse_pdbqt.cpp` | Input parsing — the attack surface |
| `parallel_mc.cpp`, `parallel.h` | Threading |
| `random.cpp` | RNG — **touch with extreme care**, see section 7 |
| `potentials.h`, `precalculate.h` | Scoring terms |

## 4. Build and run

The build is CMake + Ninja, driven through a top-level `Makefile`. It is C++11
(`-std=c++11`) and will migrate to C++20 progressively; **do not assume a newer
standard is available** — CI will reject it.

```bash
make setup      # install dependencies (asks before touching your system)
make doctor     # check the toolchain; exits non-zero if something required is missing
make build      # configure and build, Release, into build/cmake/
make smoke      # dock a known complex and check the answer is sane
```

Behind `make build` is just:

```bash
cmake -S . -B build/cmake -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/cmake --parallel "$(nproc)"
```

Useful variables: `BUILD_TYPE`, `BUILD_DIR`, `GENERATOR`, `JOBS`, `CMAKE_ARGS`.

**Prefer the container** when a result has to be comparable to anyone else's:

```bash
make docker-build       # build the pinned development image
make docker-shell       # interactive shell
make docker-run CMD="make build smoke"
make docker-toolchain   # the exact compiler, Boost and CMake versions
```

The base image is pinned by digest and records its own toolchain at
`/etc/vynax-toolchain`, which the benchmark framework reads for the provenance
block. A host build and a container build use different build directories on
purpose; a shared CMake cache across the two produces failures that look like
compiler problems.

CMake options, all defaulting to the configuration that reproduces upstream's
numerical output:

| Option | Default | Notes |
|---|---|---|
| `VYNAX_STATIC` | `OFF` | Reproduces upstream's `-static` release link |
| `VYNAX_SANITIZER` | `none` | `address`, `undefined`, `address+undefined`, `thread`, `memory` |
| `VYNAX_LTO` | `OFF` | Verify output is unchanged before trusting it |
| `VYNAX_COVERAGE` | `OFF` | Never benchmark a coverage build |
| `VYNAX_WARNINGS` | `OFF` | Inherited code is noisy; on by default would bury real findings |

`-ffast-math`, `-Ofast` and friends are **rejected at configure time**. They
reassociate floating-point arithmetic and silently change docking results.

The upstream makefiles under `build/linux/`, `build/mac/` and `build/windows/`
still work and produce bit-identical binaries. They are kept until CI has run
on CMake long enough to trust it, then removed.

Python bindings (unchanged from upstream for now):

```bash
cd build/python
python setup.py build install
```

The full command surface:

```bash
make setup      # dependencies and environment
make doctor     # check the environment is sane
make build      # default build
make debug      # debug build
make release    # optimised build
make clean

make test               # everything
make test-unit
make test-integration
make test-regression    # numerical regression against the baseline
make test-scientific    # pose accuracy, validity, ranking

make format             # clang-format on CHANGED LINES, ruff on Vynax Python
make format-all         # reformat the whole C++ tree -- its own commit, never mixed in
make lint               # formatting + clang-tidy + cppcheck, against the baseline
make lint-baseline      # re-record the accepted findings
make check-licences     # licence allowlist and Apache-2.0 modification notices
make check-upstream     # upstream commits since the frozen baseline; never merges
make sanitize           # ASan+UBSan and TSan
make coverage           # reported, never gated; -O1, never benchmark it

make benchmark-smoke    # exercise the runner end to end (not a benchmark)
make benchmark-engines  # what the runner can drive, and what is built
make benchmark-datasets # registered datasets, their licences and their state
make benchmark-verify   # verify fetched datasets; an unverified one fails
make benchmark-quick    # fast signal, PR-sized
make benchmark-full     # release-grade, dedicated runner only
make benchmark-vina     # upstream reference
make benchmark-ad4      # AutoDock4 reference, external GPL binaries on the host
make benchmark-compare
make benchmark-performance
make benchmark-accuracy
make benchmark-metrics  # check the metric layer's conformance tests
make benchmark-reproducibility

make profile
make profile-memory

make docs               # MkDocs + Doxygen; --strict, broken links fail
make docs-serve
make dist               # assemble a release, dry run; refuses one it cannot justify
make report             # JSON, CSV, HTML and the dashboard from a results directory
```

Every one of these targets exists. The ones whose milestone has not landed
fail with a message naming that milestone and its issue, so `make test-unit`
tells you it is waiting on #13 rather than failing obscurely or, worse,
succeeding silently.

## 5. C++ conventions

- C++11 today. Do not introduce C++14/17/20 constructs until the standard is
  raised project-wide — the build will fail and CI will catch it, but slowly.
- Follow the surrounding code's style. `make format` is the arbiter, and it
  formats **changed lines only** (`git clang-format`). The inherited sources
  have never been machine-formatted; reformatting them would produce a
  ~7000-line diff, destroy `git blame` and make every upstream merge harder.
  Never reformat a file you did not otherwise change.
- Static analysis runs against a **baseline** of findings that already existed
  in the inherited code. `make lint` fails on what you add, not on 15 years of
  history. Every baselined finding has a recorded verdict in
  `.lint-baseline-notes.md`; if you fix one, run `make lint-baseline` and say
  so in the pull request.
- Boost is already a dependency: `system`, `thread`, `serialization`,
  `filesystem`, `program_options`. Prefer it or the standard library over a new
  dependency. A new third-party dependency needs its own issue, a licence
  review, and an entry in `THIRD_PARTY_NOTICES.md`.
- `fl` is the project's floating-point typedef. Use it rather than `double`
  directly in engine code; changing precision changes results.
- Upstream headers stay intact. See section 8.

### Tests

Four layers, doing different jobs. Mixing them is how a suite becomes slow and
uninformative at the same time:

| Layer | Asserts | Lives in | Speed |
|---|---|---|---|
| unit | what a function computes | `tests/unit/` (GoogleTest) | seconds |
| integration | the workflow runs and its output is well-formed | `tests/integration/` (pytest) | ~2 min |
| regression | the numbers match the frozen baseline, bit-exact | `tests/regression/` | minutes |
| scientific | the poses are accurate and physically valid | `tests/scientific/` | long |

A test asserting an energy belongs in regression, where its provenance is
recorded — not in a unit test. A test asserting that a flag is still plumbed
through three layers belongs in integration.

Integration tests take their inputs from `example/`, referenced in place. That
directory is 113 MB, so a fixture copying any of it would make the repository
unpleasant to clone for no gain. `tests/integration/pdbqt.py` is a deliberately
minimal reader: it knows only what the assertions need and raises rather than
skipping a line it cannot parse, because a reader that quietly parses nothing
makes every test pass.

To add a unit test, put it in an existing `tests/unit/test_*.cpp` or add a file
and list it in `tests/CMakeLists.txt`. Two rules specific to this codebase:

- **Expected values are produced by the implementation, not derived by hand.**
  These are characterisation tests: they assert that behaviour has not changed,
  not that it is correct. Print the value with 17 significant digits and paste
  it in.
- **When a test pins behaviour that is wrong, say so in the test.** The suite
  already contains one — `XsAtomTyping.MacrocycleRadiiAreMisassigned` — which
  asserts an inherited bug (#70) so that it cannot change unnoticed in either
  direction. Fixing it is a scientific change with its own pull request; the
  test is not the place to express an opinion about it, the comment is.

Unit tests are off by default (`VYNAX_BUILD_TESTS=OFF`) so an ordinary build
needs neither the network nor the compile time. `make test-unit` turns them on.

## 6. Python conventions

- Python 3.10+ for tooling. The shipped bindings target what upstream targets.
- Ruff for both lint and format.
- Type hints on new code.
- pytest for scientific and integration tests, with no network access in the
  test run — datasets are fetched by the benchmark runner, not by tests.
- Polars (not pandas) and Plotly for benchmark analysis and reports.

## 7. Scientific rules

These are the ones that cause real damage when broken.

**Determinism.** Vina is deterministic given a seed. `make check-determinism`
asserts this on every push: identical output across repeated runs, and across
1, 2, 4 and 8 threads. `make check-parity` asserts that this build matches the
upstream makefile build. Neither is a regression suite — they compare binaries
against each other, not against stored baselines, which is #14's job.
 Every test, benchmark and
reproduction must set `--seed` explicitly. Never change the RNG, the order in
which random numbers are drawn, or the iteration order of anything that feeds
it — doing so changes every result in the project's history without changing
any physics. If a refactor would reorder RNG consumption, it is not a refactor.

**Floating-point.** Reassociating arithmetic, changing accumulation order,
enabling `-ffast-math`, or switching precision all change results. `-ffast-math`
is **banned** in any configuration whose output is compared against the
baseline. SIMD work must either produce bit-identical results or be gated
behind an explicit opt-in flag with its own benchmark.

**Parallelism.** Results must not depend on thread count or scheduling. If a
change makes output vary with `--cpu`, that is a bug, not a trade-off.

**The baseline is frozen.** `v1.2.7` / `8eb4040` never moves except through a
deliberate, benchmarked `upstream/` pull request. Do not "update to latest
upstream" as a side effect of anything.

**Legacy mode is the default.** New behaviour is opt-in. A user who upgrades
Vynax without changing their command line gets the same science they got
before, or a release note explaining precisely why not.

**Datasets have splits, and freezing them inside one dataset is not enough.**
Different archives hold the same structure under different identifiers.
`benchmarks/datasets/leakage.py` audits overlap across datasets against a
policy declared in advance in `benchmarks/datasets/split-policy.yaml`
(`make benchmark-policy`); zero is the default, allowances are counts, and no
rule may involve holdout. Its publishable report carries counts, never
identifiers. See [`docs/split-audit.md`](docs/split-audit.md).

**Datasets have splits.** Regression / development / validation / holdout.
Tune on development, select on validation, report on holdout. Touching the
holdout set during development invalidates the result, and no amount of good
faith repairs it afterwards.

**Report failures.** A run that crashed, timed out or produced no pose is a
data point, not a row to drop. Silently excluding failures is the most common
way docking benchmarks lie.

**Never report accuracy without validity.** A pose can have an excellent RMSD
and be physically impossible, and reporting RMSD alone is how an engine gets
credit for poses no chemist would accept. The headline number is
`accurate_and_valid` in `benchmarks/scientific/validity.py`, and the two must
hold on the **same** pose — a complex whose best-ranked pose is accurate but
impossible, and whose next is valid but wrong, is not a hit. If an optimisation
improves RMSD while degrading validity, that is a regression.

## 8. Licensing rules

Vynax is Apache-2.0 and must stay that way.

AutoDock4 is driven by `benchmarks/engines/autodock4.py` as two separately
timed external processes (`maps`, `docking`). It reports
`adapter_validated: false` until somebody reproduces a published AutoDock4
result with it; see [`docs/autodock4.md`](docs/autodock4.md), which also
records why Vina's `--exhaustiveness` is deliberately not translated into
AutoDock4's GA parameters.

**Never copy GPL-licensed source into this repository.** AutoDock4, AutoGrid4,
Open Babel and the GPL tooling are invoked as **separate executables** over
documented interfaces. That boundary is what keeps the engine Apache-2.0. An
agent that "helpfully" ports an AutoDock4 routine into `src/` has created a
licensing incident, not a feature.

**When you modify a file inherited from upstream:**

1. Leave the original Scripps copyright header exactly as it is.
2. Add a Vynax modification notice below it:

```cpp
/*
   Modified by the Vynax project, 2026.
   https://github.com/fabiobove-dr/vynax
   Changes: <one line>
*/
```

3. If the change affects behaviour, add a row to the divergence table in
   `UPSTREAM.md`.

**New dependencies** need: an issue, a licence check (permissive only for
anything linked in), an entry in `THIRD_PARTY_NOTICES.md`, and a reason why
Boost or the standard library will not do.

**Benchmark datasets** are not redistributed. Add them to the registry with
source, checksum, licence and commercial-use status. Several are
academic-use-only.

## 9. Benchmarking

The framework lives in `benchmarks/` and is deliberately independent of the
Vynax engine: it drives any docking executable through an adapter, so a
comparison does not depend on Vynax's own code being correct.

Any comparison that will be quoted anywhere must record:

- Hardware and operating system.
- Compiler version and the exact compilation flags.
- The full SHA of every engine compared.
- Dataset version and configuration version.
- Repeated runs with fixed, listed seeds.
- 95% confidence intervals.
- Paired analysis over identical complexes.
- Failure counts.
- Comparison at equal time **and** at equal accuracy.

Separate the timings: preparation, map generation, docking, rescoring, I/O.
A 2× speed-up in docking that doubles map generation is not a speed-up.

`make benchmark-performance OUTPUT=…` reports them separately and as p50/p95/
p99, never as a mean — the mean docking time sits between the fast body of the
distribution and its long tail and describes neither. CPU time and peak RSS
come from the kernel's `rusage` for that child, so a slower engine can be told
from a busier machine. Parallel efficiency needs `cpu: [1, 2, 4, 8]` in the
configuration and is paired per complex. See the performance section of
[`docs/metrics.md`](docs/metrics.md).

Distinguish a regression from noise. If the confidence intervals overlap, you
have not measured a difference — say so rather than reporting the midpoint.

Do not do that arithmetic by hand. `benchmarks/analysis/compare.py` is the
layer that decides, and `make benchmark-compare REFERENCE=… CANDIDATE=…` is
how you ask it: paired bootstrap intervals, Wilcoxon, Benjamini-Hochberg
across the metrics, and a verdict that is `indistinguishable` unless both the
interval and the corrected p-value agree. It also counts the discordant
failures and marks a comparison `CONFOUNDED` when pairing has quietly removed
the hard cases from one engine and not the other.

"Is there a difference" is not the question a release asks. A release asks
whether the candidate is **acceptable**, which needs a margin and a rule fixed
before the numbers are read. `benchmarks/analysis/decision.py` is that layer:
`make benchmark-compare REFERENCE=… CANDIDATE=… MARGIN=affinity=0.2` declares
the protocol and returns `superior`, `non-inferior`, `equivalent`, `inferior`
or `inconclusive`. Two rules it enforces that are easy to get wrong by hand:

- **Repeated seeds are not extra complexes.** The bootstrap resamples whole
  complexes, with all their seeds attached, and reports `effective_n` in
  units rather than rows. Pass a target-to-complex mapping when the claim is
  about generalising to new targets.
- **`inconclusive` is not `equivalent`.** A wide interval around zero is
  absence of evidence. Reporting it as equivalence claims a measurement
  nobody made.

Neither answers "which engine is faster", which is not a question until you
say at what quality. `benchmarks/analysis/frontier.py` compares at matched
cost and at matched quality, and refuses to extrapolate beyond the budget grid
that was actually run; an engine that never reached the target does not win by
being quick. Long timing campaigns should set `order_seed` in the
configuration so drift does not land on whatever ran late. See
[`docs/matched-comparison.md`](docs/matched-comparison.md).

There is no default margin, and there will not be one: it is a judgement
about the endpoint. Declare it in the pull request before running the
comparison, not after seeing it.

See [`docs/statistics.md`](docs/statistics.md) for the protocol and its
assumptions.

A result nobody can read is a result nobody will check.
`make report RESULTS=… OUTPUT=…` turns a results directory into
`report.json`, `results.csv`, a self-contained `report.html` and the
`history.html` dashboard. Three things it does that are easy to get wrong by
hand, described in [`docs/reports.md`](docs/reports.md):

- **The CSV repeats its provenance on every row.** A `#` preamble does not
  survive a spreadsheet or a copy-paste; a column does. A row that has escaped
  its file still names the engine binary, the dataset version and the seed.
- **Plotly is inlined, not loaded from a CDN.** A report that needs the network
  to render is not evidence of anything once the CDN moves.
- **The dashboard draws no trend line below three runs**, and with none says
  so rather than showing an empty chart. A line between two dots looks like a
  direction; it is not one. Runs are keyed by the engine binary's SHA-256, not
  its version string, because two builds of the same tag are not the same
  engine.

The dashboard is built with the site from `benchmarks/history.jsonl`, which is
committed when a real run is published. It is deliberately not seeded with a
smoke run: a dashboard showing one as though it were a benchmark is worse than
one showing nothing.

`make benchmark-quick` is for pull requests. `make benchmark-full` runs on
dedicated, isolated runners only: never run code from an unverified public
pull request on private infrastructure.

## 10. Issues

Issues are written so that an agent can pick one up and finish it without
asking a question. Use this structure:

```markdown
## Objective
## Motivation
## Current behaviour
## Expected behaviour
## Scope
## Relevant source files
## Implementation considerations
## Scientific considerations
## Acceptance criteria
## Validation commands
## Benchmark requirements
## Compatibility requirements
## Documentation requirements
## Definition of Done
```

Work that may not be feasible starts as a `research` issue. It becomes an
implementation issue only once feasibility has been demonstrated, and the
research issue stays as the record — including when the answer is no.

## 11. Definition of done

A change is done when **all** of these hold:

- [ ] It does exactly one kind of thing (section 2).
- [ ] It builds with GCC and Clang, Debug and Release (CI matrix: `build.yml`).
- [ ] `make test` passes.
- [ ] `make test-regression` passes — bit-exact unless the PR is `science/`.
- [ ] `make lint` and `make format` are clean.
- [ ] Sanitizers are clean for anything touching memory or threads.
- [ ] Performance claims carry benchmark output with confidence intervals.
- [ ] Scientific claims carry dataset, split, paired analysis and failure counts.
- [ ] Upstream files modified carry the notice; `UPSTREAM.md` is updated if
      behaviour changed.
- [ ] `CHANGELOG.md` has an entry.
- [ ] Documentation is updated, including the limitations.
- [ ] The pull request template is filled in honestly, weaknesses included.

## 12. When to stop and ask

Stop and ask a human rather than guessing when:

- A change would alter numerical output and the task did not say it should.
- A task would require copying GPL code, or adding a dependency that is not
  permissively licensed.
- The baseline tag or the frozen reference would have to move.
- A benchmark result contradicts the task's premise. Report the result; do not
  tune until it agrees.
- A dataset's licence does not clearly permit the intended use.
- Acceptance criteria cannot be verified with a command.

Reporting "the benchmark says this change does not help" is a successful
outcome. Reporting an improvement that the benchmark does not support is the
only real failure mode available here.
